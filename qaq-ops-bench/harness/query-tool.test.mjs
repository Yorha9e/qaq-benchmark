import test from "node:test";
import assert from "node:assert/strict";
import { callQuery, createQueryTool } from "./query-tool.mjs";

function hit(sourceRef, projectId, scope = `project:${projectId}`) {
  return {
    chunk_id: `c_${sourceRef}`,
    entry_ids: [`e_${sourceRef}`],
    sim: 0.9,
    text: `evidence from ${projectId}`,
    meta: {
      source_ref: sourceRef,
      project_id: projectId,
      scope,
      status: "active",
      source_type: "project_doc",
      anchor_state: "resolved",
      conflict: false,
      version: 1,
      qualified: true,
    },
  };
}

function mockFetch(t, hits) {
  const original = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ hits, folded: 0, pool_size: hits.length }), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
  t.after(() => {
    globalThis.fetch = original;
  });
}

test("Mode A query filters out-of-domain hits before compacting and keeps global", async (t) => {
  const globalFallback = hit("global/fallback.md#~0", "", "");
  globalFallback.meta.project_id = "";
  globalFallback.meta.scope = "";
  mockFetch(t, [
    hit("linear/out.md#~0", "linear"),
    hit("github/in.md#~0", "github"),
    hit("google_drive/in.md#~0", "google_drive"),
    hit("global/shared.md#~0", "global", "global"),
    globalFallback,
  ]);
  const tool = createQueryTool({ allowedProjectIDs: ["github", "google_drive"] });
  const result = await tool.execute("call-1", { query: "tool signal", k: 20 }, undefined);
  const payload = result.details.payload;

  assert.deepEqual(payload.response.hits.map((item) => item.source_ref), [
    "github/in.md#~0",
    "google_drive/in.md#~0",
    "global/shared.md#~0",
    "global/fallback.md#~0",
  ]);
  assert.equal(payload.response.total_hits, 4);
  assert.equal(payload.scope_filter.enabled, true);
  assert.equal(payload.scope_filter.raw_hits, 5);
  assert.equal(payload.scope_filter.filtered_out_hits, 1);
  assert.deepEqual(payload.scope_filter.filtered_out_by_project, { linear: 1 });
  assert.equal(payload.scope_filter.global_hits, 2);

  const visible = JSON.parse(result.content[0].text);
  assert.equal(visible.scope_filter, undefined);
  assert.equal(visible.raw_response_bytes, undefined);
  assert.equal(visible.request.allowed_project_ids, undefined);
  assert.ok(result.details.payload.scope_filter);
});

test("raw=true still applies the hit-side scope filter", async (t) => {
  mockFetch(t, [
    hit("linear/out.md#~0", "linear"),
    hit("github/in.md#~0", "github"),
  ]);
  const tool = createQueryTool({ allowedProjectIDs: ["github"] });
  const result = await tool.execute("call-2", { query: "tool signal", raw: true }, undefined);
  const payload = result.details.payload;

  assert.equal(payload.response.hits.length, 1);
  assert.equal(payload.response.hits[0].meta.project_id, "github");
  assert.equal(payload.scope_filter.filtered_out_hits, 1);
});

test("explicit project_id outside the allowed domains is rejected", async () => {
  const tool = createQueryTool({ allowedProjectIDs: ["github", "google_drive"] });
  await assert.rejects(
    () => tool.execute("call-3", { query: "tool signal", project_id: "linear" }, undefined),
    /outside the allowed project domains/,
  );
});

test("empty allowlist fails closed before any backend call", async () => {
  assert.throws(
    () => createQueryTool({ allowedProjectIDs: [] }),
    /requires at least one allowed project domain/,
  );
  const original = globalThis.fetch;
  let called = false;
  globalThis.fetch = async () => {
    called = true;
    return new Response("{}", { status: 200 });
  };
  try {
    await assert.rejects(
      () => callQuery({ query: "tool signal" }),
      /requires at least one allowed project domain/,
    );
    assert.equal(called, false);
  } finally {
    globalThis.fetch = original;
  }
});

test("fan-out raw stats count merged hits and unique globals", async (t) => {
  const original = globalThis.fetch;
  let call = 0;
  globalThis.fetch = async () => {
    const domain = call++ === 0 ? "github" : "google_drive";
    const hits = [
      hit(`${domain}/in.md#~0`, domain),
      hit("global/shared.md#~0", "global", "global"),
    ];
    return new Response(JSON.stringify({ hits, folded: 0, pool_size: hits.length, correlation_id: `corr-${domain}` }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };
  t.after(() => {
    globalThis.fetch = original;
  });

  const tool = createQueryTool({ allowedProjectIDs: ["github", "google_drive"], fanOutDomains: true });
  const result = await tool.execute("call-4", { query: "tool signal", raw: true }, undefined);
  const payload = result.details.payload;

  assert.equal(payload.response.hits.length, 3);
  assert.equal(payload.scope_filter.returned_hits, 3);
  assert.equal(payload.scope_filter.global_hits, 1);
  assert.equal(payload.response.returned_hits, 3);
  assert.equal(payload.response.excerpt_strategy, undefined);
  assert.equal(payload.response.folded, 0);
  assert.equal(payload.response.pool_size, 4);
  assert.deepEqual(payload.response.correlation_ids, ["corr-github", "corr-google_drive"]);
  const visible = JSON.parse(result.content[0].text);
  assert.ok(visible.response.domain_queries.every((item) => item.raw_response_bytes === undefined));
});

test("deep operator/audit query adds section evidence and a command window", async (t) => {
  const jira = hit("jira/incident.md#~0", "jira");
  jira.text = `${"operator upgrade artifacts audit events ".repeat(80)}\npg_stat_activity\nselect pg_terminate_backend(<pid>);`;
  const artifact = hit(
    "confluence/runbook.md#Auditability and artifacts~28",
    "confluence",
  );
  artifact.text = "upgrade plan (upgrade-plan.json)\naudit events: upgrade_started precheck_passed backup_completed";
  mockFetch(t, [
    jira,
    hit("confluence/generic-1.md#~0", "confluence"),
    hit("confluence/generic-2.md#~0", "confluence"),
    hit("confluence/generic-3.md#~0", "confluence"),
    hit("confluence/generic-4.md#~0", "confluence"),
    hit("confluence/generic-5.md#~0", "confluence"),
    artifact,
    hit("linear/out.md#~0", "linear"),
  ]);
  const tool = createQueryTool({ allowedProjectIDs: ["confluence", "jira"] });
  const result = await tool.execute("call-5", {
    query: "operator upgrade artifacts audit events change management",
    k: 20,
  }, undefined);
  const payload = result.details.payload;
  const refs = payload.response.hits.map((item) => item.source_ref);
  const jiraResult = payload.response.hits.find((item) => item.source_ref === jira.meta.source_ref);

  assert.equal(payload.response.hits.length, 7);
  assert.ok(refs.includes(artifact.meta.source_ref));
  assert.ok(!refs.includes("linear/out.md#~0"));
  assert.match(jiraResult.text, /pg_stat_activity/);
  assert.match(jiraResult.text, /pg_terminate_backend/);
  assert.equal(jiraResult.excerpt_strategy, "query_term_window+command_window");
  assert.equal(jiraResult.excerpt_windows.length, 2);
});

test("fan-out deep evidence uses one global hit budget", async (t) => {
  const original = globalThis.fetch;
  let call = 0;
  globalThis.fetch = async () => {
    const domain = call++ === 0 ? "confluence" : "jira";
    const hits = Array.from({ length: 10 }, (_, index) => {
      const item = hit(`${domain}/deep-${index}.md#Audit evidence~${index}`, domain);
      item.text = `${"operator upgrade artifacts audit events ".repeat(60)}\npg_stat_activity\npg_terminate_backend`;
      return item;
    });
    return new Response(JSON.stringify({ hits, folded: 0, pool_size: hits.length, correlation_id: `corr-${domain}` }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };
  t.after(() => {
    globalThis.fetch = original;
  });

  const tool = createQueryTool({ allowedProjectIDs: ["confluence", "jira"], fanOutDomains: true });
  const result = await tool.execute("call-6", {
    query: "operator upgrade artifacts audit events change management",
    k: 20,
  }, undefined);
  const payload = result.details.payload;

  assert.ok(payload.response.hits.length <= 10);
  assert.equal(payload.scope_filter.returned_hits, payload.response.hits.length);
  assert.equal(payload.response.returned_hits, payload.response.hits.length);
  assert.ok(payload.response.hits.reduce((sum, item) => sum + item.text.length, 0) <= 18000);
});

test("deep query expands the backend candidate pool without expanding visible hits", async (t) => {
  const original = globalThis.fetch;
  let requestBody = null;
  globalThis.fetch = async (_url, init) => {
    requestBody = JSON.parse(init.body);
    return new Response(JSON.stringify({ hits: [], folded: 0, pool_size: 0 }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };
  t.after(() => {
    globalThis.fetch = original;
  });

  await callQuery({
    query: "operator upgrade artifacts audit events change management",
    allowedProjectIDs: ["confluence"],
    k: 20,
  });
  assert.equal(requestBody.k, 50);
});
