import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

async function loadJSONLines(filePath) {
  const text = await readFile(filePath, "utf8");
  return text.split(/\r?\n/).filter((line) => line.trim()).map((line) => JSON.parse(line));
}

function docPathOf(ref) {
  return String(ref || "").split("#", 1)[0];
}

function unique(values) {
  return [...new Set(values.filter(Boolean))];
}

function domainsOf(question) {
  const raw = question.project_domain;
  if (typeof raw === "string") return raw ? [raw] : [];
  if (Array.isArray(raw)) return raw.map(String).filter(Boolean);
  return [];
}

function filterOf(question) {
  const domains = domainsOf(question);
  if (domains.length === 1) return { project_id: domains[0] };
  return {};
}

function normalizeHit(hit) {
  const meta = hit.meta || {};
  const sourceRef = meta.source_ref || hit.source_ref || "";
  return {
    chunk_id: hit.chunk_id || "",
    entry_ids: hit.entry_ids || [],
    source_ref: sourceRef,
    doc_path: docPathOf(sourceRef),
    project_id: meta.project_id || docPathOf(sourceRef).split("/", 1)[0],
    scope: meta.scope || "",
    status: meta.status || "",
    source_type: meta.source_type || "",
    alias: meta.alias === true,
    anchor_state: meta.anchor_state || "",
    qualified: meta.qualified === true,
    matched_by: meta.matched_by || [],
    sim: hit.sim ?? null,
    rrf: meta.rrf ?? null,
    bm25: meta.bm25 ?? null,
    conflict: meta.conflict === true,
    conflict_with: meta.conflict_with || [],
    text_chars: String(hit.text || "").length,
  };
}

function ratio(numerator, denominator) {
  if (!denominator) return null;
  return numerator / denominator;
}

function clip(value, min = 0, max = 1) {
  return Math.min(max, Math.max(min, value));
}

function authFor(sourceType, alias) {
  const base = {
    formal: 1.0,
    project_doc: 0.9,
    meeting: 0.7,
    chat: 0.5,
  }[sourceType] ?? 0.5;
  return alias ? base * 0.9 : base;
}

function freshFor(status) {
  return {
    active: 1.0,
    pending: 0.6,
    historical: 0.25,
    deprecated: 0,
  }[status] ?? 0.6;
}

function anchorFor(state) {
  return {
    resolved: 1.0,
    drifted: 0.6,
    unknown: 0.6,
    unresolved: 0,
  }[state] ?? 0;
}

function scopeFitFor(scope, allowed) {
  if (scope === "global") return 0.7;
  for (const project of allowed) {
    if (scope === `project:${project}`) return 1.0;
  }
  return 0.4;
}

function scoreHits(hits, allowed, topK) {
  if (!hits.length) return [];
  const sims = hits.map((hit) => typeof hit.sim === "number" ? hit.sim : 0);
  const min = Math.min(...sims);
  const max = Math.max(...sims);
  const scored = hits.map((hit, index) => {
    const normSim = max - min < 1e-12 ? 0.5 : (sims[index] - min) / (max - min);
    const signal = {
      fresh: freshFor(hit.status),
      auth: authFor(hit.source_type, hit.alias),
      scope_fit: scopeFitFor(hit.scope, allowed),
      anchor: anchorFor(hit.anchor_state),
      conflict: hit.conflict ? 1 : 0,
    };
    const credit = clip(
      0.30 * signal.fresh
      + 0.30 * signal.auth
      + 0.25 * signal.scope_fit
      + 0.15 * signal.anchor
      - 0.30 * signal.conflict,
    );
    const fuse = 0.60 * normSim + 0.40 * credit;
    return { ...hit, norm_sim: normSim, signal, credit, fuse };
  });
  scored.sort((a, b) => b.fuse - a.fuse || a.source_ref.localeCompare(b.source_ref));
  return scored.slice(0, topK);
}

function evaluateQuestion(question, response, topK) {
  const hits = (response.hits || []).map(normalizeHit);
  const expectedRefs = unique(question.expect_refs || []);
  const expectedDocs = unique(expectedRefs.map(docPathOf));
  const hitDocs = unique(hits.map((hit) => hit.doc_path));
  const qualifiedDocs = unique(hits.filter((hit) => hit.qualified).map((hit) => hit.doc_path));
  const topDocs = unique(hits.slice(0, topK).map((hit) => hit.doc_path));
  const allowed = new Set(domainsOf(question));
  const creditTop = scoreHits(hits, allowed, topK);
  const creditTopDocs = unique(creditTop.map((hit) => hit.doc_path));
  const hitSet = new Set(hitDocs);
  const qualifiedSet = new Set(qualifiedDocs);
  const topSet = new Set(topDocs);
  const creditTopSet = new Set(creditTopDocs);

  const poolHits = expectedDocs.filter((doc) => hitSet.has(doc));
  const qualifiedHits = expectedDocs.filter((doc) => qualifiedSet.has(doc));
  const topHits = expectedDocs.filter((doc) => topSet.has(doc));
  const creditTopHits = expectedDocs.filter((doc) => creditTopSet.has(doc));

  const channelDocs = {};
  for (const channel of ["dense", "bm25", "entity", "title", "time"]) {
    const docs = unique(
      hits.filter((hit) => hit.matched_by.includes(channel)).map((hit) => hit.doc_path),
    );
    channelDocs[channel] = expectedDocs.filter((doc) => docs.includes(doc));
  }

  const outOfDomain = allowed.size
    ? hits.filter((hit) => {
        const global = hit.scope === "global" || hit.project_id === "global" || hit.doc_path.startsWith("global/");
        return !global && !allowed.has(hit.project_id);
      })
    : [];
  const stale = hits.filter((hit) => ["historical", "deprecated"].includes(hit.status));

  const isConflictQuestion = String(question.type || "").includes("conflict") || question.expect_action === "A3";
  const conflictExpected = expectedDocs.length >= 2;
  const conflictDual = isConflictQuestion && conflictExpected
    ? expectedDocs.every((doc) => hitSet.has(doc))
    : null;

  return {
    qid: question.id,
    type: question.type,
    expect_action: question.expect_action || null,
    allowed_project_ids: [...allowed],
    expected_docs: expectedDocs,
    expected_refs: expectedRefs,
    hit_count: hits.length,
    pool_size: response.pool_size ?? null,
    folded: response.folded ?? null,
    gt_doc_recall_pool: ratio(poolHits.length, expectedDocs.length),
    gt_doc_recall_qualified: ratio(qualifiedHits.length, expectedDocs.length),
    gt_doc_recall_topk: ratio(topHits.length, expectedDocs.length),
    gt_doc_recall_credit_topk: ratio(creditTopHits.length, expectedDocs.length),
    gt_docs_in_pool: poolHits,
    gt_docs_in_qualified: qualifiedHits,
    gt_docs_in_topk: topHits,
    gt_docs_in_credit_topk: creditTopHits,
    missing_gt_docs: expectedDocs.filter((doc) => !hitSet.has(doc)),
    channel_gt_docs: channelDocs,
    out_of_domain_hits: outOfDomain.length,
    out_of_domain_rate: ratio(outOfDomain.length, hits.length),
    stale_hits: stale.length,
    stale_admission_rate: ratio(stale.length, hits.length),
    conflict_dual_recall: conflictDual,
    credit_topk: creditTop.map((hit) => ({
      source_ref: hit.source_ref,
      doc_path: hit.doc_path,
      project_id: hit.project_id,
      status: hit.status,
      source_type: hit.source_type,
      qualified: hit.qualified,
      norm_sim: hit.norm_sim,
      credit: hit.credit,
      fuse: hit.fuse,
      signal: hit.signal,
    })),
    hits,
  };
}

function mean(values) {
  const filtered = values.filter((value) => typeof value === "number" && Number.isFinite(value));
  if (!filtered.length) return null;
  return filtered.reduce((sum, value) => sum + value, 0) / filtered.length;
}

function summarize(rows) {
  const withGT = rows.filter((row) => row.expected_docs.length > 0);
  const conflictRows = rows.filter((row) => row.conflict_dual_recall !== null);
  const channelTotals = {};
  for (const channel of ["dense", "bm25", "entity", "title", "time"]) {
    let hit = 0;
    let total = 0;
    for (const row of withGT) {
      hit += row.channel_gt_docs[channel].length;
      total += row.expected_docs.length;
    }
    channelTotals[channel] = ratio(hit, total);
  }

  const byType = {};
  for (const row of rows) {
    const key = row.type || "unknown";
    byType[key] ||= { questions: 0, with_gt: 0, pool: [], qualified: [], topk: [], credit_topk: [], crosstalk: [] };
    byType[key].questions++;
    if (row.expected_docs.length) {
      byType[key].with_gt++;
      byType[key].pool.push(row.gt_doc_recall_pool);
      byType[key].qualified.push(row.gt_doc_recall_qualified);
      byType[key].topk.push(row.gt_doc_recall_topk);
      byType[key].credit_topk.push(row.gt_doc_recall_credit_topk);
    }
    if (row.out_of_domain_rate !== null) byType[key].crosstalk.push(row.out_of_domain_rate);
  }
  for (const value of Object.values(byType)) {
    value.pool_recall_mean = mean(value.pool);
    value.qualified_recall_mean = mean(value.qualified);
    value.topk_recall_mean = mean(value.topk);
    value.credit_topk_recall_mean = mean(value.credit_topk);
    value.crosstalk_mean = mean(value.crosstalk);
    delete value.pool;
    delete value.qualified;
    delete value.topk;
    delete value.credit_topk;
    delete value.crosstalk;
  }

  return {
    questions: rows.length,
    questions_with_gt: withGT.length,
    questions_without_gt: rows.length - withGT.length,
    gt_doc_recall_pool_mean: mean(withGT.map((row) => row.gt_doc_recall_pool)),
    gt_doc_recall_qualified_mean: mean(withGT.map((row) => row.gt_doc_recall_qualified)),
    gt_doc_recall_topk_mean: mean(withGT.map((row) => row.gt_doc_recall_topk)),
    gt_doc_recall_credit_topk_mean: mean(withGT.map((row) => row.gt_doc_recall_credit_topk)),
    full_pool_recall_questions: withGT.filter((row) => row.gt_doc_recall_pool === 1).length,
    full_topk_recall_questions: withGT.filter((row) => row.gt_doc_recall_topk === 1).length,
    full_credit_topk_recall_questions: withGT.filter((row) => row.gt_doc_recall_credit_topk === 1).length,
    channel_gt_doc_recall: channelTotals,
    out_of_domain_rate_mean: mean(rows.map((row) => row.out_of_domain_rate)),
    stale_admission_rate_mean: mean(rows.map((row) => row.stale_admission_rate)),
    conflict_dual_recall_mean: mean(conflictRows.map((row) => Number(row.conflict_dual_recall))),
    conflict_questions: conflictRows.length,
    by_type: byType,
  };
}

function markdownOf(summary) {
  const pct = (value) => value === null ? "N/A" : `${(value * 100).toFixed(1)}%`;
  return [
    "# QAQ 产运 Recall Benchmark",
    "",
    `- questions: ${summary.questions}`,
    `- with GT: ${summary.questions_with_gt}`,
    `- without GT: ${summary.questions_without_gt}`,
    `- GT recall@pool: ${pct(summary.gt_doc_recall_pool_mean)}`,
    `- GT recall@qualified: ${pct(summary.gt_doc_recall_qualified_mean)}`,
    `- GT recall@RRF-top-k: ${pct(summary.gt_doc_recall_topk_mean)}`,
    `- GT recall@credit-top-k: ${pct(summary.gt_doc_recall_credit_topk_mean)}`,
    `- full pool recall: ${summary.full_pool_recall_questions}/${summary.questions_with_gt}`,
    `- full RRF-top-k recall: ${summary.full_topk_recall_questions}/${summary.questions_with_gt}`,
    `- full credit-top-k recall: ${summary.full_credit_topk_recall_questions}/${summary.questions_with_gt}`,
    `- out-of-domain rate: ${pct(summary.out_of_domain_rate_mean)}`,
    `- stale admission rate: ${pct(summary.stale_admission_rate_mean)}`,
    `- conflict dual recall: ${pct(summary.conflict_dual_recall_mean)}`,
    "",
    "## Channel GT doc recall",
    "",
    ...Object.entries(summary.channel_gt_doc_recall).map(([channel, value]) => `- ${channel}: ${pct(value)}`),
    "",
    "## By type",
    "",
    "| type | questions | with GT | pool | qualified | RRF top-k | credit top-k | crosstalk |",
    "|---|---:|---:|---:|---:|---:|---:|---:|",
    ...Object.entries(summary.by_type).map(([type, value]) => `| ${type} | ${value.questions} | ${value.with_gt} | ${pct(value.pool_recall_mean)} | ${pct(value.qualified_recall_mean)} | ${pct(value.topk_recall_mean)} | ${pct(value.credit_topk_recall_mean)} | ${pct(value.crosstalk_mean)} |`),
    "",
  ].join("\n");
}

async function retrieve(server, token, body) {
  const response = await fetch(`${server.replace(/\/$/, "")}/v1/retrieve`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      ...(token ? { authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
  const text = await response.text();
  if (!response.ok) throw new Error(`HTTP ${response.status}: ${text.slice(0, 500)}`);
  return JSON.parse(text);
}

async function main() {
  const configPath = path.resolve(ROOT, process.argv[2] || "config/recall-bench.json");
  const config = JSON.parse(await readFile(configPath, "utf8"));
  const questionPaths = config.questions.map((file) => path.resolve(ROOT, file));
  const questions = [];
  for (const file of questionPaths) questions.push(...await loadJSONLines(file));

  const runID = `${config.arm_name || "recall"}-${new Date().toISOString().replace(/[:.]/g, "-")}`;
  const outDir = path.resolve(ROOT, config.out || "results", runID);
  await mkdir(outDir, { recursive: true });

  const rows = [];
  for (const question of questions) {
    const request = { query: question.question, filter: filterOf(question), k: config.k };
    try {
      const response = await retrieve(config.server, config.token, request);
      rows.push(evaluateQuestion(question, response, config.top_k));
      console.error(`[recall] ${question.id} hits=${response.hits?.length || 0}`);
    } catch (error) {
      rows.push({
        qid: question.id,
        type: question.type,
        expect_action: question.expect_action || null,
        allowed_project_ids: domainsOf(question),
        expected_docs: unique((question.expect_refs || []).map(docPathOf)),
        expected_refs: question.expect_refs || [],
        error: String(error.message || error),
      });
      console.error(`[recall] ${question.id} ERROR ${error.message}`);
    }
  }

  const summary = summarize(rows);
  const questionHashes = {};
  for (const file of questionPaths) {
    questionHashes[path.relative(ROOT, file)] = sha256(await readFile(file));
  }
  const manifest = {
    schema_version: "qaq-ops-recall-run-v1",
    generated_at: new Date().toISOString(),
    config,
    config_path: path.relative(ROOT, configPath),
    config_sha256: sha256(await readFile(configPath)),
    runner_sha256: sha256(await readFile(fileURLToPath(import.meta.url))),
    questions: questionHashes,
    rows: rows.length,
    errors: rows.filter((row) => row.error).length,
  };

  await writeFile(path.join(outDir, "raw.jsonl"), rows.map((row) => JSON.stringify(row)).join("\n") + "\n", "utf8");
  await writeFile(path.join(outDir, "summary.json"), JSON.stringify(summary, null, 2) + "\n", "utf8");
  await writeFile(path.join(outDir, "summary.md"), markdownOf(summary), "utf8");
  await writeFile(path.join(outDir, "run-manifest.json"), JSON.stringify(manifest, null, 2) + "\n", "utf8");
  console.log(JSON.stringify({ outDir, summary, errors: manifest.errors }, null, 2));
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
