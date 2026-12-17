package main

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/llm"
	"github.com/Yorha9e/qaq-agent/internal/model"
)

func TestKBQueryPluginInvokesRetrieve(t *testing.T) {
	var got model.RetrieveRequest
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/retrieve" {
			t.Fatalf("path = %s", r.URL.Path)
		}
		if err := json.NewDecoder(r.Body).Decode(&got); err != nil {
			t.Fatal(err)
		}
		_ = json.NewEncoder(w).Encode(model.RetrieveResponse{Hits: []model.Hit{{Text: "evidence", Meta: model.HitMeta{SourceRef: "confluence/doc.md#~0"}}}})
	}))
	defer server.Close()

	plugin := NewKBQueryPlugin(server.URL, "token", []string{"confluence"}, true)
	result, err := plugin.Invoke(context.Background(), "query", json.RawMessage(`{"query":"slo","project_id":"confluence","k":7}`))
	if err != nil {
		t.Fatal(err)
	}
	if got.Query != "slo" || got.K != 7 || string(got.Filter) != `{"project_id":"confluence"}` {
		t.Fatalf("unexpected retrieve request: %+v", got)
	}
	if len(result.Hits) != 1 || result.Hits[0].Text != "evidence" {
		t.Fatalf("unexpected result: %+v", result)
	}
}

func TestKBQueryPluginRejectsProjectDrift(t *testing.T) {
	plugin := NewKBQueryPlugin("http://127.0.0.1:1", "token", []string{"confluence"}, true)
	_, err := plugin.Invoke(context.Background(), "query", json.RawMessage(`{"query":"slo","project_id":"github"}`))
	if err == nil || !strings.Contains(err.Error(), "outside the allowed") {
		t.Fatalf("expected drift error, got %v", err)
	}
}

func TestKBQueryPluginScopedSchemaAndUnknownArguments(t *testing.T) {
	plugin := NewKBQueryPlugin("http://127.0.0.1:1", "token", []string{"confluence"}, true)
	required := plugin.Tools()[0].InputSchema["required"].([]string)
	if strings.Join(required, ",") != "query,project_id" {
		t.Fatalf("required = %v", required)
	}
	if _, err := plugin.Invoke(context.Background(), "query", json.RawMessage(`{"query":"slo","project_id":"confluence","unexpected":1}`)); err == nil {
		t.Fatal("expected unknown argument error")
	}
}

func TestParsePlannerDecision(t *testing.T) {
	decision, err := parsePlannerDecision(`{"tool":"query","arguments":{"query":"rollback","project_id":"confluence","k":20},"reason":"missing rollback"}`)
	if err != nil {
		t.Fatal(err)
	}
	if decision.Tool != "query" {
		t.Fatalf("tool = %q", decision.Tool)
	}
	var args queryArguments
	if err := json.Unmarshal(decision.Arguments, &args); err != nil {
		t.Fatal(err)
	}
	if args.Query != "rollback" || args.ProjectID != "confluence" {
		t.Fatalf("args = %+v", args)
	}
	if _, err := parsePlannerDecision(`{"tool":"finish","reason":"covered","covered_aspects":["slo"]}`); err != nil {
		t.Fatal(err)
	}
	if _, err := parsePlannerDecision(`{"tool":"finish","reason":"covered"}`); err == nil {
		t.Fatal("expected missing covered_aspects error")
	}
}

func TestBuildCandidatePoolFiltersDeprecatedAndUnresolved(t *testing.T) {
	cfg := &config.Config{}
	cfg.Bench.QualificationMode = "legacy"
	pool, err := buildCandidatePool([]model.Hit{
		{Text: "old", Sim: 1, Meta: model.HitMeta{SourceRef: "confluence/old.md#~0", Status: model.StatusDeprecated}},
		{Text: "new", Sim: 1, Meta: model.HitMeta{SourceRef: "confluence/new.md#~0", Status: model.StatusActive, AnchorState: model.AnchorResolved, Qualified: true}},
	}, cfg)
	if err != nil {
		t.Fatal(err)
	}
	if pool.QualifiedPoolSize != 1 || pool.Ordered[0].SourceRef != "confluence/new.md#~0" {
		t.Fatalf("unexpected pool: %+v", pool)
	}
}

func TestFilterHitsToScope(t *testing.T) {
	q := bench.Question{ID: "q", ProjectDomain: json.RawMessage(`"confluence"`)}
	hits := []model.Hit{
		{Meta: model.HitMeta{SourceRef: "confluence/a.md#~0", ProjectID: "confluence", Scope: model.ScopeProjPfx + "confluence"}},
		{Meta: model.HitMeta{SourceRef: "github/b.md#~0", ProjectID: "github", Scope: model.ScopeProjPfx + "github"}},
		{Meta: model.HitMeta{SourceRef: "global/c.md#~0", ProjectID: "global", Scope: model.ScopeGlobal}},
	}
	allowed, violations := filterHitsToScope(hits, q)
	if len(allowed) != 2 || len(violations) != 1 || violations[0] != "github/b.md#~0" {
		t.Fatalf("allowed=%d violations=%v", len(allowed), violations)
	}
}

type fakePlugin struct{ err error }

func (fakePlugin) Name() string            { return "fake" }
func (fakePlugin) Tools() []ToolDefinition { return []ToolDefinition{{Name: "query"}} }
func (p fakePlugin) Invoke(context.Context, string, json.RawMessage) (ToolResult, error) {
	return ToolResult{}, p.err
}

type plannerFunc func(context.Context, []llm.Message) (llm.Result, error)

func (f plannerFunc) ChatWithRetry(ctx context.Context, messages []llm.Message) (llm.Result, error) {
	return f(ctx, messages)
}

func TestRunPluginReactSurfacesQueryError(t *testing.T) {
	q := bench.Question{ID: "q", Question: "what?", ProjectDomain: json.RawMessage(`"confluence"`)}
	cfg := &config.Config{}
	cfg.Bench.QualificationMode = "legacy"
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return llm.Result{Content: `{"tool":"query","arguments":{"query":"slo","project_id":"confluence","k":20},"reason":"missing"}`, FinishReason: "stop", SawDone: true, CloseReason: "done_eof"}, nil
	})
	outcome := runPluginReact(context.Background(), q, "B", fakePlugin{err: errors.New("boom")}, planner, nil, cfg)
	if outcome.LoopError != "boom" || outcome.ExitReason != "query_error" {
		t.Fatalf("outcome = %+v", outcome)
	}
}

func TestParameterEqualHandlesJSONNumbers(t *testing.T) {
	if !parameterEqual(float64(1000000), 1000000) {
		t.Fatal("expected JSON float64 1e6 to equal int 1000000")
	}
	if parameterEqual(float64(1000001), 1000000) {
		t.Fatal("expected mismatch")
	}
}

func TestValidateFrozenBaselineManifest(t *testing.T) {
	baselineDir := "<QAQ_RESULTS>/bench-results/react-auto-128k-probe"
	if _, err := os.Stat(filepath.Join(baselineDir, "run-manifest.json")); err != nil {
		t.Skip("frozen baseline manifest not available")
	}
	cfg, err := config.Load("../../config-step-128k-sse.toml")
	if err != nil {
		t.Fatal(err)
	}
	questionsHash, err := hashFile("../react-auto-128k-probe/questions-3.jsonl")
	if err != nil {
		t.Fatal(err)
	}
	configHash, err := hashFile("../../config-step-128k-sse.toml")
	if err != nil {
		t.Fatal(err)
	}
	dbEntriesHash, err := bench.EvidenceDBEntriesSHA256("../../bench.db")
	if err != nil {
		t.Fatal(err)
	}
	if _, err := validateBaselineManifest(baselineDir, cfg, questionsHash, configHash, dbEntriesHash); err != nil {
		t.Fatal(err)
	}
}
