import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { Agent } from "@earendil-works/pi-agent-core";
import { createModels, createProvider } from "@earendil-works/pi-ai";
import { openAICompletionsApi } from "@earendil-works/pi-ai/api/openai-completions.lazy";
import { createQueryTool } from "./query-tool.mjs";

const DEFAULTS = {
  questions: "<QAQ_ROOT>/qaq-agent/bench-questions/bench-questions-v0.jsonl",
  out: "<QAQ_RESULTS>/bench-results/pi-query-bench",
  server: "http://127.0.0.1:8096",
  token: "bench-token",
  "base-url": "http://127.0.0.1:51142/compat/v1",
  model: "step-5-preview",
  effort: "max",
  temperature: "0",
  "max-tokens": "131072",
  "context-window": "1000000",
  "max-tool-calls": "6",
  "max-turns": "8",
  mode: "A,B",
  raw: "false",
  force: "false",
  qids: "",
  limit: "0",
  "prompt-profile": "coverage",
  "retrieval-policy": "single",
  "arm-name": "pi",
  "action-mode": "none",
  "guidance-file": "",
};

const SYSTEM_PROMPT = `你是知识库问答 Agent。你只能使用 query 工具检索证据。
必须先调用 query 至少一次，再基于返回的证据回答；引用实际使用的 source_ref。
不得编造证据、命令、阈值或审计事件。证据不足时明确说明缺口。
回答应覆盖问题中的操作步骤、安全门槛、验证方式与 artifacts/audit 要求。`;

const STRICT_SYSTEM_PROMPT = `你是知识库问答 Agent。你只能使用 query 工具检索证据。
必须先调用 query 至少一次，再基于返回的证据回答；引用实际使用的 source_ref。
只回答原问题明确要求的要点，不要添加未要求的背景、安全、审计、扩展建议或“证据缺口”长篇说明。
每个断言必须有直接证据；不得编造命令、阈值、字段、时限或来源。证据不足时用一句话说明。
覆盖问题要点后立即停止 query；不要为了“更全面”继续检索。最终答案保持紧凑。`;

const COMBO_SYSTEM_PROMPT = `你是知识库问答 Agent。你只能使用 query 工具检索证据。
必须先调用 query 至少一次，再基于返回的证据回答；引用实际使用的 source_ref。
只回答原问题明确要求的要点；每个断言必须有直接证据，不得编造命令、阈值、字段、时限或来源，也不要添加无证据的背景/扩展建议。
复杂操作题必须保留问题明确要求的操作步骤、安全门槛、验证方式以及 artifacts/audit 要求。
如果问题涉及互相矛盾的说法、旧版本文档或版本歧义，必须同时呈现双方实质内容与 source_ref，明确冲突尚未消解，并请用户确认实际部署版本/上下文；不得擅自认定某一方已 supersede。
覆盖问题要点后立即停止 query；不要为了“更全面”继续检索。最终答案紧凑但不得遗漏冲突双面或必要操作细节。`;

function systemPromptFor(profile) {
  if (profile === "strict") return STRICT_SYSTEM_PROMPT;
  if (profile === "combo") return COMBO_SYSTEM_PROMPT;
  if (profile === "coverage") return SYSTEM_PROMPT;
  throw new Error(`unknown prompt profile: ${profile}`);
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

async function loadQuestions(filePath) {
  const text = await readFile(filePath, "utf8");
  return text.split(/\r?\n/).filter((line) => line.trim()).map((line) => JSON.parse(line));
}

function domainsOf(question) {
  const raw = question.project_domain;
  if (typeof raw === "string") return raw ? [raw] : [];
  if (Array.isArray(raw)) return raw.map(String);
  return [];
}

function buildUserPrompt(question, mode, profile, retrievalPolicy, actionMode = "none", guidance = null) {
  const domains = domainsOf(question);
  const scopeRule = mode === "B"
    ? retrievalPolicy === "multi-domain"
      ? "query 的 project_id 留空会检索所有 allowed_project_ids；冲突/版本歧义必须使用该全域检索，确保每个允许域都被覆盖。"
      : "每次 query 必须显式设置 project_id，且只能取 allowed_project_ids 中的一个。"
    : "可以全域查询，也可显式限制 project_id；若设置 project_id，只能取 allowed_project_ids 中的一个。";
  const outputRule = profile === "strict"
    ? "只回答原问题明确要求的要点；不要添加未要求的背景/安全/审计扩展；列出实际使用的 source_ref。"
    : profile === "combo"
      ? "只回答明确要点；冲突/版本歧义必须双面呈现并请求确认；复杂操作题保留步骤、安全门槛、验证与 artifacts/audit；列出实际使用的 source_ref。"
      : "先检索并综合证据，再给出最终答案；列出实际使用的 source_ref。";
  const actionRule = actionMode === "none"
    ? ""
    : "\n\n[动作输出]\n回答最后必须单独一行输出 `ACTION: A0`、`ACTION: A1`、`ACTION: A2`、`ACTION: A3` 或 `ACTION: A4`，不要输出其他动作编号。";
  const governanceRule = actionMode === "guided" && guidance
    ? `\n\n[Go 治理建议]\nrecommended_action=${guidance.recommended_action}\nanswer_credit=${guidance.answer_credit}\nconflict_flag=${guidance.conflict_flag}\nreason=${guidance.reason}\n这是 Go 治理层基于检索信号给出的建议，不是题目标注或标准答案。请结合证据判断是否遵循；若证据与建议冲突，明确说明。`
    : "";
  return `[原始问题]\n${question.question}\n\n[项目范围]\nmode=${mode}\nallowed_project_ids=${JSON.stringify(domains)}\n${scopeRule}\n\n[输出要求]\n${outputRule}${actionRule}${governanceRule}`;
}

function observedActionOf(answer) {
  const matches = [...answer.matchAll(/^ACTION:\s*(A[0-4])\s*$/gim)];
  return matches.length ? matches[matches.length - 1][1].toUpperCase() : "";
}

function createStepModel({ baseUrl, modelId, maxTokens, contextWindow, effort }) {
  const model = {
    id: modelId,
    name: modelId,
    api: "openai-completions",
    provider: "qaq-step",
    baseUrl,
    reasoning: true,
    input: ["text"],
    cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
    contextWindow,
    maxTokens,
    thinkingLevelMap: { max: effort },
    compat: {
      supportsDeveloperRole: false,
      supportsReasoningEffort: true,
      supportsStore: false,
      supportsUsageInStreaming: true,
      maxTokensField: "max_tokens",
    },
  };
  const provider = createProvider({
    id: "qaq-step",
    name: "QAQ Step",
    baseUrl,
    auth: { apiKey: { name: "Placeholder", resolve: async () => ({ auth: { apiKey: "unused" } }) } },
    models: [model],
    api: openAICompletionsApi(),
  });
  const models = createModels();
  models.setProvider(provider);
  return { model, models };
}

function textOf(message) {
  return (message?.content || [])
    .filter((block) => block.type === "text")
    .map((block) => block.text)
    .join("\n")
    .trim();
}

function answerRefsOf(answer) {
  const patterns = [
    /`([^`\n]+\.md#[^`\n]+)`/g,
    /\[([^\]\n]+\.md#[^\]\n]+)\]/g,
    /((?:[a-z0-9_-]+\/)+[^\n`"']+?\.md#[^\n`"']+?~\d+)/gi,
  ];
  const refs = new Set();
  for (const pattern of patterns) {
    for (const match of answer.matchAll(pattern)) {
      refs.add(match[1].trim().replace(/[),.;]+$/, ""));
    }
  }
  return [...refs];
}

async function runOne({ question, mode, options, model, models, guidance = null }) {
  const allowedProjectIDs = domainsOf(question);
  const multiDomain = mode === "B" && options["retrieval-policy"] === "multi-domain";
  const tool = createQueryTool({
    allowedProjectIDs,
    requireProject: mode === "B" && !multiDomain,
    fanOutDomains: multiDomain,
  });
  const requests = [];
  const toolTrace = [];
  const assistantMessages = [];
  let toolCalls = 0;
  let turnCount = 0;
  const maxToolCalls = Number(options["max-tool-calls"]);
  const maxTurns = Number(options["max-turns"]);
  const raw = options.raw === true;

  const streamFn = (requestModel, context, streamOptions) => {
    const effectiveOptions = {
      ...streamOptions,
      maxTokens: Number(options["max-tokens"]),
      temperature: Number(options.temperature),
      reasoningEffort: options.effort,
    };
    requests.push({
      model: requestModel,
      options: effectiveOptions,
      context_sha256: sha256(JSON.stringify(context)),
      context,
    });
    return models.streamSimple(requestModel, context, effectiveOptions);
  };

  const baseSystemPrompt = systemPromptFor(options["prompt-profile"]);
  const systemPrompt = multiDomain
    ? `${baseSystemPrompt}\n当前为多域检索模式：query 的 project_id 留空会一次检索所有 allowed_project_ids。冲突/版本歧义必须使用该全域检索，不得只查单一项目。`
    : baseSystemPrompt;
  const agent = new Agent({
    initialState: {
      systemPrompt,
      model,
      thinkingLevel: options.effort,
      tools: [tool],
    },
    streamFn,
    toolExecution: "sequential",
    identity: null,
    sessionId: `pi-qaq-${options["arm-name"]}-${mode}-${question.id}-${Date.now()}`,
    beforeToolCall: async ({ toolCall }) => {
      if (toolCall.name !== "query") {
        return { block: true, reason: "only query is allowed" };
      }
      if (toolCalls >= maxToolCalls) {
        return { block: true, reason: `query budget exhausted (${maxToolCalls})` };
      }
      return undefined;
    },
    afterToolCall: async () => {
      toolCalls++;
      return undefined;
    },
    finishTurn: async () => {
      turnCount++;
      if (turnCount >= maxTurns) return { action: "end" };
      return undefined;
    },
  });

  agent.subscribe((event) => {
    if (event.type === "message_end" && event.message.role === "assistant") {
      assistantMessages.push(event.message);
    }
    if (event.type === "tool_execution_end") {
      toolTrace.push({
        tool_call_id: event.toolCallId,
        tool_name: event.toolName,
        is_error: event.isError,
        duration_ms: event.durationMs,
        result: event.result,
      });
    }
  });

  const started = Date.now();
  await agent.prompt(buildUserPrompt(question, mode, options["prompt-profile"], options["retrieval-policy"], options["action-mode"], guidance));
  const latencyMS = Date.now() - started;
  const finalAssistant = [...assistantMessages].reverse().find((message) => textOf(message));
  const answer = finalAssistant ? textOf(finalAssistant) : "";
  const evidenceByRef = new Map();
  let filteredOutHits = 0;
  let scopeFilterEnabled = false;
  for (const trace of toolTrace) {
    const payload = trace.result?.details?.payload;
    filteredOutHits += payload?.scope_filter?.filtered_out_hits || 0;
    scopeFilterEnabled ||= payload?.scope_filter?.enabled === true;
    for (const hit of payload?.response?.hits || []) {
      const ref = hit.source_ref || hit.meta?.source_ref;
      if (!ref || evidenceByRef.has(ref)) continue;
      const projectId = hit.project_id || hit.meta?.project_id || ref.split("/", 1)[0];
      const scope = hit.scope || hit.meta?.scope || "";
      evidenceByRef.set(ref, { source_ref: ref, domain: projectId, project_id: projectId, scope });
    }
  }
  const evidenceRefs = [...evidenceByRef.keys()];
  const allowed = new Set(allowedProjectIDs);
  const evidenceItems = [...evidenceByRef.values()];
  const isGlobalEvidence = (item) => item.scope === "global" || item.project_id === "global" || item.domain === "global";
  const globalEvidenceRefs = evidenceItems.filter(isGlobalEvidence).map((item) => item.source_ref);
  const outOfDomainEvidenceRefs = evidenceItems
    .filter((item) => !isGlobalEvidence(item) && allowed.size > 0 && !allowed.has(item.domain))
    .map((item) => item.source_ref);
  const citations = evidenceRefs
    .filter((ref) => answer.includes(ref))
    .map((ref) => ({ ...evidenceByRef.get(ref), resolve: "unverified" }));
  const answerRefs = answerRefsOf(answer);
  const unretrievedRefs = answerRefs.filter((ref) => !evidenceByRef.has(ref));
  const usage = assistantMessages.reduce(
    (acc, message) => {
      const current = message.usage || {};
      acc.prompt += current.input || 0;
      acc.completion += current.output || 0;
      acc.total += current.totalTokens || 0;
      acc.cached += current.cacheRead || 0;
      acc.reasoning += current.reasoning || 0;
      return acc;
    },
    { prompt: 0, completion: 0, total: 0, cached: 0, reasoning: 0 },
  );
  const error = agent.state.errorMessage || (!answer ? "empty final answer" : "");
  const row = {
    qid: question.id,
    baseline: options["arm-name"],
    claims_mode: `mode${mode}`,
    order: "grouped",
    action: question.expect_action || "A0",
    expected_action: question.expect_action || "",
    observed_action: observedActionOf(answer),
    recommended_action: guidance?.recommended_action || "",
    action_match: guidance?.recommended_action && observedActionOf(answer) ? observedActionOf(answer) === guidance.recommended_action : null,
    action_mode: options["action-mode"],
    answer,
    evidence_refs: evidenceRefs,
    evidence_scope: {
      allowed_project_ids: allowedProjectIDs,
      scope_filter_enabled: scopeFilterEnabled,
      refs: evidenceRefs.length,
      model_visible_refs: evidenceRefs.length,
      answer_refs: answerRefs.length,
      unretrieved_refs: unretrievedRefs.length,
      unretrieved_ref_list: unretrievedRefs,
      global_refs: globalEvidenceRefs.length,
      out_of_domain_refs: outOfDomainEvidenceRefs.length,
      out_of_domain_rate: evidenceRefs.length ? outOfDomainEvidenceRefs.length / evidenceRefs.length : 0,
      filtered_out_hits: filteredOutHits,
    },
    citations,
    tokens: {
      prompt_tokens: usage.prompt,
      completion_tokens: usage.completion,
      total_tokens: usage.total,
      cached_tokens: usage.cached,
    },
    latency_ms: latencyMS,
    finish_reason: finalAssistant?.stopReason || "",
    saw_done: true,
    close_reason: "pi-agent-core",
    content_chars: answer.length,
    reasoning_chars: assistantMessages.reduce((sum, message) => sum + (message.reasoning?.length || 0), 0),
    reasoning_tokens: usage.reasoning,
    response_ids: assistantMessages.map((message) => message.responseId).filter(Boolean),
    retrieval_correlation_ids: [...new Set(toolTrace.flatMap((trace) => {
      const response = trace.result?.details?.payload?.response;
      return [response?.correlation_id, ...(response?.correlation_ids || [])].filter(Boolean);
    }))],
    tool_calls: toolCalls,
    turns: turnCount,
    raw,
    error,
  };
  return { row, requests, toolTrace, assistantMessages };
}

async function main() {
  const { values } = parseArgs({
    options: Object.fromEntries(
      Object.keys(DEFAULTS).map((key) => [key, { type: key === "raw" || key === "force" ? "boolean" : "string" }]),
    ),
    default: { ...DEFAULTS, raw: false, force: false },
  });
  const options = { ...DEFAULTS, ...values };
  if (!["none", "emit", "guided"].includes(options["action-mode"])) {
    throw new Error(`unknown action mode: ${options["action-mode"]}`);
  }
  if (options["action-mode"] === "guided" && !options["guidance-file"]) {
    throw new Error("guided action mode requires --guidance-file");
  }
  const outDir = path.resolve(options.out);
  const rowsDir = path.join(outDir, "rows", options["arm-name"]);
  const requestsDir = path.join(outDir, "requests", options["arm-name"]);
  await mkdir(rowsDir, { recursive: true });
  await mkdir(requestsDir, { recursive: true });
  const questions = await loadQuestions(options.questions);
  const qids = options.qids ? new Set(options.qids.split(",").map((item) => item.trim())) : null;
  let selected = qids ? questions.filter((question) => qids.has(question.id)) : questions;
  if (Number(options.limit) > 0) selected = selected.slice(0, Number(options.limit));
  if (selected.length === 0) throw new Error("no questions selected");
  let guidance = {};
  let guidanceFileSHA256 = "";
  if (options["guidance-file"]) {
    guidance = JSON.parse(await readFile(options["guidance-file"], "utf8"));
    guidanceFileSHA256 = sha256(await readFile(options["guidance-file"]));
  }
  if (options["action-mode"] === "guided") {
    const missing = selected.filter((question) => !guidance[question.id]).map((question) => question.id);
    if (missing.length) throw new Error(`missing guidance for qids: ${missing.join(",")}`);
  }
  const modes = options.mode.split(",").map((mode) => mode.trim()).filter(Boolean);
  const { model, models } = createStepModel({
    baseUrl: options["base-url"],
    modelId: options.model,
    maxTokens: Number(options["max-tokens"]),
    contextWindow: Number(options["context-window"]),
    effort: options.effort,
  });
  const results = { A: [], B: [] };
  for (const mode of modes) {
    for (const question of selected) {
      console.error(`[pi-query-bench] mode=${mode} qid=${question.id}`);
      const { row, requests, toolTrace, assistantMessages } = await runOne({ question, mode, options, model, models, guidance: guidance[question.id] || null });
      results[mode].push(row);
      const stem = `${mode}-${question.id}`;
      await writeFile(path.join(rowsDir, `${stem}.json`), JSON.stringify(row, null, 2) + "\n", "utf8");
      await writeFile(path.join(requestsDir, `${stem}.json`), JSON.stringify({ requests, tool_trace: toolTrace, assistant_messages: assistantMessages }, null, 2) + "\n", "utf8");
    }
  }
  for (const mode of modes) {
    const output = path.join(outDir, `${options["arm-name"]}-mode${mode}.jsonl`);
    await writeFile(output, results[mode].map((row) => JSON.stringify(row)).join("\n") + "\n", "utf8");
  }
  const runnerDir = path.dirname(fileURLToPath(import.meta.url));
  const runnerFilesSha256 = {};
  for (const file of ["run-bench.mjs", "query-tool.mjs"]) {
    runnerFilesSha256[file] = sha256(await readFile(path.join(runnerDir, file)));
  }
  const manifest = {
    schema_version: "pi-query-bench-run-v2",
    generated_at: new Date().toISOString(),
    model,
    runner_options: options,
    runner_files_sha256: runnerFilesSha256,
    questions_path: path.resolve(options.questions),
    questions_sha256: sha256(await readFile(options.questions)),
    guidance_file: options["guidance-file"] || null,
    guidance_file_sha256: guidanceFileSHA256 || null,
    selected_qids: selected.map((question) => question.id),
    modes,
    rows: Object.fromEntries(Object.entries(results).map(([mode, rows]) => [mode, rows.length])),
  };
  await writeFile(path.join(outDir, `${options["arm-name"]}-run-manifest.json`), JSON.stringify(manifest, null, 2) + "\n", "utf8");
  console.log(JSON.stringify(manifest, null, 2));
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
