const QAQ_BASE_URL = (process.env.QAQ_BASE_URL || "http://127.0.0.1:8096").replace(/\/$/, "");
const QAQ_TOKEN = process.env.QAQ_TOKEN || "bench-token";

const STOP_WORDS = new Set([
  "what", "when", "where", "which", "who", "why", "how", "the", "and", "for", "are", "was", "were", "with",
  "from", "into", "onto", "that", "this", "these", "those", "after", "before", "afterward", "should", "would", "could",
  "can", "does", "did", "doing", "have", "has", "had", "not", "but", "all", "any", "each", "other", "than", "then",
  "them", "their", "there", "here", "out", "off", "over", "under", "again", "once", "same", "some", "such", "only",
]);

function queryTerms(query) {
  return [...new Set(
    String(query || "")
      .toLowerCase()
      .split(/[^a-z0-9]+/)
      .filter((term) => term.length >= 4 && !STOP_WORDS.has(term)),
  )];
}

const SECTION_SIGNAL_RE = /artifact|audit|precheck|rollback|restore|supportability|evidence|persisted\s+state/i;
const COMMAND_PATTERNS = [
  /`[^`\n]*\b(?:kubectl|helm|psql|docker|curl|wget|systemctl|pg_[a-z_]+)\b[^`\n]*`/i,
  /`[^`\n]*--[a-z][a-z0-9-]*[^`\n]*`/i,
  /(?:^|\n)\s*(?:[$>]\s*)?(?:kubectl|helm|psql|docker|curl|wget|systemctl|pg_[a-z_]+)\b/im,
];

function commandSignalIndex(text, query) {
  const source = String(text || "");
  const candidates = new Set();
  for (const pattern of COMMAND_PATTERNS) {
    const globalPattern = new RegExp(pattern.source, `${pattern.flags}g`);
    for (const match of source.matchAll(globalPattern)) {
      if (typeof match.index === "number") candidates.add(match.index);
    }
  }
  const terms = queryTerms(query);
  let bestIndex = -1;
  let bestScore = -1;
  for (const index of candidates) {
    const start = Math.max(0, index - 300);
    const end = Math.min(source.length, index + 700);
    const window = source.slice(start, end).toLowerCase();
    let score = 0;
    if (/\bpg_[a-z_]+\b|\bpsql\b/.test(window)) score += 4;
    if (/--[a-z][a-z0-9-]*/.test(window)) score += 2;
    for (const term of terms) {
      if (window.includes(term)) score++;
    }
    if (score > bestScore || (score === bestScore && index > bestIndex)) {
      bestScore = score;
      bestIndex = index;
    }
  }
  return bestIndex;
}

function deepEvidenceIntent(query) {
  const q = String(query || "").toLowerCase();
  const operatorIntent = /operator|recover|rollback|migration|postgres|procedure|command|incident|troubleshoot|upgrade|deploy/.test(q);
  const auditIntent = /artifact|audit|change management|support bundle|evidence/.test(q);
  const complexTerms = q.match(/migration|rollback|postgres|incident|upgrade|deploy/g) || [];
  const commandIntent = /command|diagnostic|troubleshoot/.test(q);
  return operatorIntent && (auditIntent || complexTerms.length >= 2 || commandIntent);
}

function formatWindow(text, start, end) {
  const prefix = start > 0 ? "[…before…]\n" : "";
  const suffix = end < text.length ? "\n[…after…]" : "";
  return `${prefix}${text.slice(start, end)}${suffix}`;
}

function relevantExcerpt(text, query, limit = 1200, deep = false) {
  if (text.length <= limit) {
    return { text, truncated: false, start: 0, end: text.length, strategy: "full" };
  }
  const terms = queryTerms(query);
  const lower = text.toLowerCase();
  const positions = [];
  for (const term of terms) {
    let from = 0;
    while (from < text.length) {
      const index = lower.indexOf(term, from);
      if (index < 0) break;
      positions.push(index);
      from = index + term.length;
    }
  }
  const windows = [];
  if (positions.length === 0) {
    windows.push({ start: 0, end: Math.min(text.length, limit) });
  } else {
    positions.sort((a, b) => a - b);
    let bestStart = 0;
    let bestScore = -1;
    for (const position of positions) {
      const start = Math.max(0, position - Math.floor(limit / 3));
      const end = Math.min(text.length, start + limit);
      const score = positions.filter((candidate) => candidate >= start && candidate < end).length;
      if (score > bestScore) {
        bestScore = score;
        bestStart = start;
      }
    }
    windows.push({ start: bestStart, end: Math.min(text.length, bestStart + limit) });
  }
  if (deep) {
    const commandIndex = commandSignalIndex(text, query);
    if (commandIndex >= 0) {
      const start = Math.max(0, commandIndex - Math.floor(limit / 3));
      const end = Math.min(text.length, start + limit);
      const overlaps = windows.some((window) => start < window.end && window.start < end);
      if (!overlaps) windows.push({ start, end });
    }
  }
  windows.sort((a, b) => a.start - b.start);
  if (windows.length === 1) {
    const { start, end } = windows[0];
    return {
      text: formatWindow(text, start, end),
      truncated: true,
      start,
      end,
      strategy: positions.length === 0 ? "head" : "query_term_window",
    };
  }
  return {
    text: windows.map((window) => formatWindow(text, window.start, window.end)).join("\n[…second evidence window…]\n"),
    truncated: true,
    start: windows[0].start,
    end: windows[windows.length - 1].end,
    strategy: "query_term_window+command_window",
    windows: windows.map(({ start, end }) => ({ start, end })),
  };
}

function selectDeepHits(allHits, query, maxHits = 6) {
  const baseCount = Math.min(maxHits, allHits.length);
  const selected = new Set(Array.from({ length: baseCount }, (_, index) => index));
  if (!deepEvidenceIntent(query)) return allHits.slice(0, baseCount);
  let sectionExtras = 0;
  let commandExtras = 0;
  for (let index = baseCount; index < allHits.length; index++) {
    const hit = allHits[index];
    const ref = hit.meta?.source_ref || hit.source_ref || "";
    if (sectionExtras < 2 && SECTION_SIGNAL_RE.test(ref)) {
      selected.add(index);
      sectionExtras++;
    } else if (commandExtras < 2 && commandSignalIndex(hit.text || "", query) >= 0) {
      selected.add(index);
      commandExtras++;
    }
  }
  return allHits.filter((_, index) => selected.has(index));
}

function limitEvidenceHits(hits, maxHits = 10, maxChars = 18000, minHits = 6) {
  const limited = [];
  let chars = 0;
  for (const hit of hits) {
    if (limited.length >= maxHits) break;
    const size = String(hit.text || "").length;
    if (limited.length >= minHits && chars + size > maxChars) continue;
    limited.push(hit);
    chars += size;
  }
  return limited;
}

function interleaveDomainHits(payloads) {
  const lists = payloads.map((payload) => payload.response?.hits || []);
  const maxLength = Math.max(0, ...lists.map((list) => list.length));
  const interleaved = [];
  const seen = new Set();
  for (let index = 0; index < maxLength; index++) {
    for (const list of lists) {
      const hit = list[index];
      if (!hit) continue;
      const ref = hit.source_ref || hit.meta?.source_ref;
      if (ref && seen.has(ref)) continue;
      if (ref) seen.add(ref);
      interleaved.push(hit);
    }
  }
  return interleaved;
}

function hitDomain(hit) {
  const meta = hit?.meta || {};
  return String(meta.project_id || hit?.project_id || meta.source_ref || hit?.source_ref || "").split("/", 1)[0];
}

function isGlobalHit(hit) {
  const meta = hit?.meta || {};
  return (
    meta.scope === "global"
    || meta.project_id === "global"
    || hit?.scope === "global"
    || hit?.project_id === "global"
    || String(meta.source_ref || hit?.source_ref || "").split("/", 1)[0] === "global"
  );
}

function applyScopeFilter(response, allowedProjectIDs) {
  const allowed = new Set(allowedProjectIDs || []);
  if (allowed.size === 0) {
    throw new Error("scope filter requires at least one allowed project domain");
  }
  const allHits = response.hits || [];
  const hits = [];
  const filteredOutByProject = {};
  for (const hit of allHits) {
    const domain = hitDomain(hit);
    if (isGlobalHit(hit) || allowed.has(domain)) {
      hits.push(hit);
      continue;
    }
    const key = domain || "unknown";
    filteredOutByProject[key] = (filteredOutByProject[key] || 0) + 1;
  }
  return {
    response: { ...response, hits },
    stats: {
      enabled: true,
      allowed_project_ids: [...allowed],
      raw_hits: allHits.length,
      returned_hits: hits.length,
      filtered_out_hits: allHits.length - hits.length,
      filtered_out_by_project: filteredOutByProject,
      global_hits: hits.filter(isGlobalHit).length,
    },
  };
}

function modelPayload(payload) {
  const visible = structuredClone(payload);
  delete visible.scope_filter;
  delete visible.raw_response_bytes;
  if (visible.request) {
    delete visible.request.allowed_project_ids;
  }
  if (Array.isArray(visible.response?.domain_queries)) {
    for (const domainQuery of visible.response.domain_queries) {
      delete domainQuery.raw_response_bytes;
    }
  }
  return visible;
}

function compactResponse(response, query, maxHits = 6, textLimit = 1200) {
  const allHits = response.hits || [];
  const deep = deepEvidenceIntent(query);
  const selectedHits = selectDeepHits(allHits, query, maxHits).map((hit) => {
    const fullText = typeof hit.text === "string" ? hit.text : "";
    const excerpt = relevantExcerpt(fullText, query, textLimit, deep);
    return {
      chunk_id: hit.chunk_id,
      entry_ids: hit.entry_ids,
      source_ref: hit.meta?.source_ref,
      project_id: hit.meta?.project_id,
      scope: hit.meta?.scope,
      status: hit.meta?.status,
      source_type: hit.meta?.source_type,
      anchor_state: hit.meta?.anchor_state,
      conflict: hit.meta?.conflict,
      version: hit.meta?.version,
      qualified: hit.meta?.qualified,
      matched_by: hit.meta?.matched_by,
      sim: hit.sim,
      rrf: hit.meta?.rrf,
      bm25: hit.meta?.bm25,
      text: excerpt.text,
      text_truncated: excerpt.truncated,
      text_chars: fullText.length,
      excerpt_start: excerpt.start,
      excerpt_end: excerpt.end,
      excerpt_strategy: excerpt.strategy,
      excerpt_windows: excerpt.windows,
    };
  });
  const hits = deep ? limitEvidenceHits(selectedHits) : selectedHits;
  return {
    hits,
    total_hits: allHits.length,
    returned_hits: hits.length,
    excerpt_strategy: deep ? "deep_operator_audit" : "query_term_window",
    folded: response.folded,
    pool_size: response.pool_size,
    correlation_id: response.correlation_id,
  };
}

async function postRetrieve({ query, projectId, k }, signal) {
  const body = JSON.stringify({
    query,
    filter: projectId ? { project_id: projectId } : {},
    k,
  });
  const response = await fetch(`${QAQ_BASE_URL}/v1/retrieve`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      ...(QAQ_TOKEN ? { authorization: `Bearer ${QAQ_TOKEN}` } : {}),
    },
    body,
    signal,
  });
  const text = await response.text();
  if (!response.ok) {
    throw new Error(`QAQ HTTP ${response.status}: ${text}`);
  }
  return JSON.parse(text);
}

export async function callQuery(args, signal) {
  if (!args || typeof args !== "object" || Array.isArray(args)) {
    throw new Error("query arguments must be an object");
  }
  for (const key of Object.keys(args)) {
    if (!["query", "project_id", "k", "raw", "allowedProjectIDs"].includes(key)) {
      throw new Error(`unexpected query argument: ${key}`);
    }
  }
  const query = typeof args.query === "string" ? args.query.trim() : "";
  if (!query) throw new Error("query requires a non-empty string");
  const allowedProjectIDs = new Set(args.allowedProjectIDs || []);
  if (allowedProjectIDs.size === 0) {
    throw new Error("scope filter requires at least one allowed project domain");
  }
  const projectId = typeof args.project_id === "string" ? args.project_id.trim() : "";
  if (projectId && !allowedProjectIDs.has(projectId)) {
    throw new Error(`project_id ${projectId} is outside the allowed project domains`);
  }
  let k = Number.isInteger(args.k) ? args.k : 20;
  if (k < 1) k = 1;
  if (k > 50) k = 50;
  const raw = args.raw === true;
  const deep = deepEvidenceIntent(query);
  const effectiveK = deep && !raw ? Math.max(k, 50) : k;
  const response = await postRetrieve({ query, projectId, k: effectiveK }, signal);
  const rawResponseBytes = Buffer.byteLength(JSON.stringify(response));
  const scoped = applyScopeFilter(response, allowedProjectIDs);
  return {
    tool: "query",
    request: {
      query,
      project_id: projectId || null,
      k: effectiveK,
      raw,
      filter: projectId ? { project_id: projectId } : {},
      allowed_project_ids: scoped.stats.allowed_project_ids,
    },
    http_status: 200,
    raw_response_bytes: rawResponseBytes,
    scope_filter: scoped.stats,
    response: raw ? scoped.response : compactResponse(scoped.response, query),
  };
}

export function createQueryTool({ allowedProjectIDs, requireProject, fanOutDomains = false }) {
  const allowed = new Set(allowedProjectIDs || []);
  if (allowed.size === 0) {
    throw new Error("query tool requires at least one allowed project domain");
  }
  const domains = [...allowed];
  return {
    name: "query",
    label: "Query QAQ",
    description: fanOutDomains
      ? "Retrieve knowledge-base evidence. Leave project_id empty to search every allowed project domain; returns compact query-relevant excerpts by default."
      : "Retrieve knowledge-base evidence. Returns compact query-relevant excerpts by default; raw=true returns the full backend response.",
    parameters: {
      type: "object",
      properties: {
        query: { type: "string", description: "Natural-language query." },
        project_id: { type: "string", description: fanOutDomains ? "Optional; leave empty to search all allowed domains." : "Optional project_id filter." },
        k: { type: "integer", minimum: 1, maximum: 50, default: 20 },
        raw: { type: "boolean", default: false },
      },
      required: ["query"],
      additionalProperties: false,
    },
    executionMode: "sequential",
    execute: async (_toolCallId, params, signal) => {
      const projectId = typeof params.project_id === "string" ? params.project_id.trim() : "";
      if (requireProject && !projectId) {
        throw new Error("query requires project_id in scoped mode");
      }
      if (projectId && !allowed.has(projectId)) {
        throw new Error(`project_id ${projectId} is outside the allowed project domains`);
      }
      const scopedParams = { ...params, allowedProjectIDs: allowed };
      if (!fanOutDomains || projectId) {
        const payload = await callQuery(scopedParams, signal);
        return {
          content: [{ type: "text", text: JSON.stringify(modelPayload(payload), null, 2) }],
          details: { payload },
        };
      }
      if (domains.length === 1) {
        const payload = await callQuery({ ...scopedParams, project_id: domains[0] }, signal);
        return {
          content: [{ type: "text", text: JSON.stringify(modelPayload(payload), null, 2) }],
          details: { payload },
        };
      }
      const payloads = [];
      for (const domain of domains) {
        payloads.push(await callQuery({ ...scopedParams, project_id: domain }, signal));
      }
      const seen = new Set();
      const hits = [];
      const domainQueries = [];
      const filteredOutByProject = {};
      const correlationIds = [];
      let rawResponseBytes = 0;
      let rawHits = 0;
      let filteredOutHits = 0;
      let folded = 0;
      let poolSize = 0;
      for (let index = 0; index < payloads.length; index++) {
        const payload = payloads[index];
        const scopeFilter = payload.scope_filter;
        rawResponseBytes += payload.raw_response_bytes;
        rawHits += scopeFilter?.raw_hits || 0;
        filteredOutHits += scopeFilter?.filtered_out_hits || 0;
        folded += payload.response.folded || 0;
        poolSize += payload.response.pool_size || 0;
        if (payload.response.correlation_id) correlationIds.push(payload.response.correlation_id);
        for (const [project, count] of Object.entries(scopeFilter?.filtered_out_by_project || {})) {
          filteredOutByProject[project] = (filteredOutByProject[project] || 0) + count;
        }
        domainQueries.push({
          project_id: domains[index],
          total_hits: payload.response.total_hits ?? payload.response.hits?.length ?? 0,
          returned_hits: payload.response.returned_hits ?? payload.response.hits?.length ?? 0,
          raw_response_bytes: payload.raw_response_bytes,
          folded: payload.response.folded,
          pool_size: payload.response.pool_size,
          correlation_id: payload.response.correlation_id,
        });
        for (const hit of payload.response.hits || []) {
          const ref = hit.source_ref || hit.meta?.source_ref;
          if (ref && seen.has(ref)) continue;
          if (ref) seen.add(ref);
          hits.push(hit);
        }
      }
      const rawMode = params.raw === true;
      const deep = deepEvidenceIntent(params.query);
      const visibleHits = deep && !rawMode
        ? limitEvidenceHits(interleaveDomainHits(payloads), 10, 18000, 6)
        : hits;
      const payload = {
        tool: "query",
        request: { query: params.query, project_id: null, k: params.k ?? 20, raw: rawMode, fan_out_domains: domains, allowed_project_ids: domains },
        http_status: 200,
        raw_response_bytes: rawResponseBytes,
        scope_filter: {
          enabled: true,
          allowed_project_ids: domains,
          raw_hits: rawHits,
          returned_hits: visibleHits.length,
          filtered_out_hits: filteredOutHits,
          filtered_out_by_project: filteredOutByProject,
          global_hits: visibleHits.filter(isGlobalHit).length,
        },
        response: {
          hits: visibleHits,
          total_hits: domainQueries.reduce((sum, item) => sum + item.total_hits, 0),
          returned_hits: visibleHits.length,
          ...(rawMode
            ? { folded, pool_size: poolSize, correlation_ids: correlationIds }
            : { excerpt_strategy: deep ? "deep_operator_audit" : "query_term_window" }),
          domain_queries: domainQueries,
        },
      };
      return {
        content: [{ type: "text", text: JSON.stringify(modelPayload(payload), null, 2) }],
        details: { payload },
      };
    },
  };
}
