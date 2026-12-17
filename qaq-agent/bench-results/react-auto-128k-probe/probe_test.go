package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/client"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/llm"
	"github.com/Yorha9e/qaq-agent/internal/model"
	"github.com/Yorha9e/qaq-agent/internal/prompt"
)

func testHit(ref, text, project string) model.Hit {
	scope := model.ScopeGlobal
	if project != "" {
		scope = model.ScopeProjPfx + project
	}
	return model.Hit{
		ChunkID: "chunk-" + ref, EntryIDs: []string{"entry-" + ref}, Text: text, Sim: 0.9,
		Meta: model.HitMeta{
			Status: model.StatusActive, SourceType: model.SourceFormal, AnchorState: model.AnchorResolved,
			Scope: scope, ProjectID: project, Version: 1, SourceRef: ref, Qualified: true,
		},
	}
}

func testEvidence(ref string, fuse float64) probeEvidence {
	parsed, err := bench.ParseSourceRef(ref)
	if err != nil {
		panic(err)
	}
	return probeEvidence{
		SourceRef: ref, Path: parsed.Path, Section: parsed.Section, BlockIdx: parsed.BlockIdx,
		Status: model.StatusActive, SourceType: model.SourceFormal, Text: "text " + ref, Fuse: fuse,
		BaselineFuseRaw: fuse, Sim: fuse, Credit: 0.5, ScoreAvailable: true,
		ProjectID: "alpha", Scope: model.ScopeProjPfx + "alpha", AnchorState: model.AnchorResolved,
	}
}

func testInitialEvidence() []probeEvidence {
	refs := []string{
		"alpha/a.md#~0", "alpha/b.md#~0", "alpha/c.md#~0",
		"alpha/d.md#~0", "alpha/e.md#~0", "alpha/f.md#~0",
	}
	out := make([]probeEvidence, 0, len(refs))
	for i, ref := range refs {
		out = append(out, testEvidence(ref, 1-float64(i)/10))
	}
	return out
}

func testQuestion() bench.Question {
	return bench.Question{
		ID: "q1", Question: "What is the rollback procedure?", ProjectDomain: json.RawMessage(`"alpha"`),
		ExpectAction: "A0", ExpectRefs: []string{"alpha/a.md"}, GoldAnswer: "GOLD_SENTINEL",
		AnswerFacts: []string{"FACT_SENTINEL"}, Notes: "NOTES_SENTINEL", Judging: "machine",
	}
}

func testConfig() *config.Config {
	return &config.Config{
		Retrieval: config.RetrievalConfig{MinSim: 0.55},
		Bench:     config.BenchConfig{QualificationMode: "legacy"},
	}
}

func TestDefaultReactBudgetUsesUnifiedPlannerTokenLimit(t *testing.T) {
	for _, arm := range probeArms {
		budget := defaultReactBudget(arm)
		if budget.PlannerMaxTokens != config.DefaultLLMMaxTokens {
			t.Fatalf("%s planner max tokens = %d, want %d", arm, budget.PlannerMaxTokens, config.DefaultLLMMaxTokens)
		}
	}
}

func TestSampleManifestUsesUnifiedPlannerTokenLimit(t *testing.T) {
	data, err := os.ReadFile("sample-manifest.json")
	if err != nil {
		t.Fatal(err)
	}
	var manifest struct {
		PlannerMaxTokens int    `json:"planner_max_tokens"`
		Note             string `json:"planner_max_tokens_note"`
	}
	if err := json.Unmarshal(data, &manifest); err != nil {
		t.Fatal(err)
	}
	if manifest.PlannerMaxTokens != config.DefaultLLMMaxTokens {
		t.Fatalf("sample manifest planner max tokens = %d, want %d", manifest.PlannerMaxTokens, config.DefaultLLMMaxTokens)
	}
	if !strings.Contains(manifest.Note, "用户") || !strings.Contains(manifest.Note, "512") {
		t.Fatalf("sample manifest must record the user override of the historical 512 budget: %q", manifest.Note)
	}
}

type plannerFunc func(context.Context, []llm.Message) (llm.Result, error)

func (f plannerFunc) ChatWithRetry(ctx context.Context, messages []llm.Message) (llm.Result, error) {
	return f(ctx, messages)
}

type retrieveFunc func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error)

func (f retrieveFunc) Retrieve(ctx context.Context, request model.RetrieveRequest) (client.RetrieveResult, error) {
	return f(ctx, request)
}

func plannerResult(content, finish string) llm.Result {
	return llm.Result{Content: content, FinishReason: finish, CloseReason: "non_stream", PromptTokens: 10, CompletionTokens: 5, TotalTokens: 15}
}

func TestPlannerPromptDoesNotContainGoldLabelsAndBindsScope(t *testing.T) {
	q := testQuestion()
	q.ProjectDomain = json.RawMessage(`["alpha","beta"]`)
	evidence := []probeEvidence{testEvidence("alpha/a.md#~0", 0.9)}
	evidence[0].Text = "EVIDENCE_SENTINEL"
	system, user, sha, err := assemblePlannerPrompt(q, "B", evidence, map[string]string{"alpha": "Alpha Team"}, defaultReactBudget("react_auto"), 4, 10, time.Minute)
	if err != nil {
		t.Fatal(err)
	}
	for _, forbidden := range []string{"GOLD_SENTINEL", "FACT_SENTINEL", "NOTES_SENTINEL", "gold_answer", "answer_facts", "judge_v3"} {
		if strings.Contains(system+user, forbidden) {
			t.Fatalf("planner prompt leaked %q: %s", forbidden, system+user)
		}
	}
	for _, required := range []string{"你是检索规划器", "只输出一个 JSON 对象", "不得跨项目漂移", "project_id=alpha", "scope=project:alpha", `allowed_project_ids=["alpha","beta"]`, "EVIDENCE_SENTINEL", "source_ref", "followup_queries_remaining"} {
		if !strings.Contains(system+user, required) {
			t.Fatalf("planner prompt missing %q: %s", required, system+user)
		}
	}
	if sha == "" {
		t.Fatal("planner prompt hash is empty")
	}
}

func TestParsePlannerDecisionContract(t *testing.T) {
	search, err := parsePlannerDecision(`{"tool":"search","query":" rollback ","reason":"missing steps"}`)
	if err != nil {
		t.Fatal(err)
	}
	if search.Tool != "search" || search.Query != "rollback" || search.Reason != "missing steps" {
		t.Fatalf("search parse wrong: %+v", search)
	}
	finish, err := parsePlannerDecision(`{"tool":"finish","reason":"covered","covered_aspects":["slo","rollback"]}`)
	if err != nil {
		t.Fatal(err)
	}
	if finish.Tool != "finish" || !reflect.DeepEqual(finish.CoveredAspects, []string{"slo", "rollback"}) {
		t.Fatalf("finish parse wrong: %+v", finish)
	}
	invalid := []string{
		`not-json`,
		`{"tool":"unknown","reason":"x"}`,
		`{"tool":"search","query":"","reason":"x"}`,
		`{"tool":"search","query":"q","reason":""}`,
		`{"tool":"finish","reason":"x"}`,
		`{"tool":"finish","reason":"x","covered_aspects":null}`,
		`{"tool":"finish","reason":"x","covered_aspects":"not-array"}`,
	}
	for _, content := range invalid {
		if _, err := parsePlannerDecision(content); err == nil {
			t.Fatalf("invalid planner contract accepted: %s", content)
		}
	}
}

func TestCandidatePoolAppliesBenchQualificationGate(t *testing.T) {
	qualified := testHit("alpha/ok.md#~0", "ok", "alpha")
	low := testHit("alpha/low.md#~0", "low", "alpha")
	low.Sim = 0.1
	deprecated := testHit("alpha/deprecated.md#~0", "old", "alpha")
	deprecated.Meta.Status = model.StatusDeprecated
	unresolved := testHit("alpha/unresolved.md#~0", "bad", "alpha")
	unresolved.Meta.AnchorState = model.AnchorUnresolved
	pool, err := buildCandidatePool([]model.Hit{qualified, low, deprecated, unresolved}, testConfig())
	if err != nil {
		t.Fatal(err)
	}
	if pool.RawPoolSize != 4 || pool.QualifiedPoolSize != 1 || len(pool.ByRef) != 1 {
		t.Fatalf("qualification gate wrong: %+v", pool)
	}

	betaUnqualified := testHit("alpha/beta-no.md#~0", "no", "alpha")
	betaUnqualified.Meta.MatchedBy = []string{"dense"}
	betaUnqualified.Meta.Qualified = false
	betaQualified := testHit("alpha/beta-yes.md#~0", "yes", "alpha")
	betaQualified.Sim = 0.1
	betaQualified.Meta.MatchedBy = []string{"dense"}
	betaQualified.Meta.Qualified = true
	cfg := testConfig()
	cfg.Bench.QualificationMode = "beta"
	pool, err = buildCandidatePool([]model.Hit{betaUnqualified, betaQualified}, cfg)
	if err != nil {
		t.Fatal(err)
	}
	if pool.QualifiedPoolSize != 1 || pool.ByRef["alpha/beta-yes.md#~0"].SourceRef == "" {
		t.Fatalf("beta qualification gate wrong: %+v", pool)
	}
}

func TestCandidateRetrievalModeAAndModeBMerge(t *testing.T) {
	var requests []model.RetrieveRequest
	tools := retrieveFunc(func(_ context.Context, request model.RetrieveRequest) (client.RetrieveResult, error) {
		requests = append(requests, request)
		var hits []model.Hit
		if strings.TrimSpace(string(request.Filter)) == "" {
			hits = []model.Hit{testHit("global/a.md#~0", "a", ""), testHit("global/b.md#~0", "b", "")}
		} else {
			var filter model.RetrieveFilter
			_ = json.Unmarshal(request.Filter, &filter)
			switch filter.ProjectID {
			case "beta":
				hits = []model.Hit{testHit("beta/b.md#~0", "b", "beta"), testHit("shared/s.md#~0", "s", "beta")}
			case "alpha":
				hits = []model.Hit{testHit("alpha/a.md#~0", "a", "alpha"), testHit("shared/s.md#~0", "s", "alpha"), testHit("alpha/c.md#~0", "c", "alpha")}
			}
		}
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: hits}}, nil
	})
	q := bench.Question{ID: "q", Question: "query", ProjectDomain: json.RawMessage(`["beta","alpha"]`)}
	modeA, err := retrieveCandidates(context.Background(), tools, q, "A")
	if err != nil {
		t.Fatal(err)
	}
	if len(modeA) != 2 || len(requests) != 1 || requests[0].K != candidateK || strings.TrimSpace(string(requests[0].Filter)) != "" {
		t.Fatalf("Mode A retrieval wrong: hits=%d requests=%+v", len(modeA), requests)
	}
	requests = nil
	modeB, err := retrieveCandidates(context.Background(), tools, q, "B")
	if err != nil {
		t.Fatal(err)
	}
	want := []string{"beta/b.md#~0", "shared/s.md#~0", "alpha/a.md#~0", "alpha/c.md#~0"}
	var got []string
	for _, hit := range modeB {
		got = append(got, hit.Meta.SourceRef)
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("Mode B merge=%v, want %v", got, want)
	}
	var first, second model.RetrieveFilter
	_ = json.Unmarshal(requests[0].Filter, &first)
	_ = json.Unmarshal(requests[1].Filter, &second)
	if first.ProjectID != "beta" || second.ProjectID != "alpha" || requests[0].K != candidateK || requests[1].K != candidateK {
		t.Fatalf("Mode B domain order/K wrong: %+v", requests)
	}
}

func TestDuplicateQueryStopsWithoutSecondRetrieval(t *testing.T) {
	initial := testInitialEvidence()
	plannerCalls := 0
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		plannerCalls++
		if plannerCalls == 1 {
			return plannerResult(`{"tool":"search","query":"  HELLO   world ","reason":"gap"}`, "stop"), nil
		}
		return plannerResult(`{"tool":"search","query":"hello world","reason":"gap"}`, "stop"), nil
	})
	retrievals := 0
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		retrievals++
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{testHit("alpha/new.md#~0", "new", "alpha")}}}, nil
	})
	budget := defaultReactBudget("react_auto")
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, budget, planner, tools, nil, testConfig())
	if out.ExitReason != "duplicate_query" || out.QueryCount != 2 || out.ToolCalls != 1 || retrievals != 1 {
		t.Fatalf("duplicate query handling wrong: %+v retrievals=%d", out, retrievals)
	}
	if len(out.Evidence) != 7 || !containsEvidenceRef(out.Evidence, "alpha/new.md#~0") {
		t.Fatalf("first search evidence not retained: %+v", out.Evidence)
	}
}

func TestNoNewEvidenceStops(t *testing.T) {
	initial := testInitialEvidence()
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"search","query":"rollback","reason":"gap"}`, "stop"), nil
	})
	hits := []model.Hit{testHit(initial[0].SourceRef, "duplicate", "alpha")}
	low := testHit("alpha/low.md#~0", "low", "alpha")
	low.Sim = 0.1
	hits = append(hits, low)
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: hits}}, nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, tools, nil, testConfig())
	if out.ExitReason != "no_new_evidence" || !out.NoNewEvidenceStop || len(out.Evidence) != 6 {
		t.Fatalf("no-new-evidence handling wrong: %+v", out)
	}
}

func TestQueryDriftStopsBeforeRetrieval(t *testing.T) {
	initial := testInitialEvidence()
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"search","query":"gamma team rollback","reason":"gap"}`, "stop"), nil
	})
	retrievals := 0
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		retrievals++
		return client.RetrieveResult{}, nil
	})
	projects := map[string]string{"alpha": "Alpha Team", "gamma": "Gamma Team"}
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, tools, projects, testConfig())
	if out.ExitReason != "cross_project_drift" || !out.QueryDrift || retrievals != 0 || !reflect.DeepEqual(out.DriftProjects, []string{"gamma"}) {
		t.Fatalf("query drift handling wrong: %+v retrievals=%d", out, retrievals)
	}
}

func TestModeBReturnedProjectDriftDoesNotMerge(t *testing.T) {
	initial := testInitialEvidence()
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"search","query":"rollback","reason":"gap"}`, "stop"), nil
	})
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{testHit("gamma/g.md#~0", "drift", "gamma")}}}, nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "B", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, tools, nil, testConfig())
	if out.ExitReason != "cross_project_drift" || !out.QueryDrift || len(out.Evidence) != 6 || !reflect.DeepEqual(out.DriftProjects, []string{"gamma"}) {
		t.Fatalf("Mode B hit drift handling wrong: %+v", out)
	}
}

func TestModeBSharedBaselineHitsAreInScope(t *testing.T) {
	initial := testInitialEvidence()
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"search","query":"rollback","reason":"gap"}`, "stop"), nil
	})
	emptyProject := testHit("shared/empty.md#~0", "shared", "")
	globalScope := testHit("shared/global.md#~0", "shared", "gamma")
	globalScope.Meta.Scope = model.ScopeGlobal
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{emptyProject, globalScope}}}, nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "B", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, tools, nil, testConfig())
	if out.QueryDrift || out.ExitReason == "cross_project_drift" || len(out.Evidence) != 8 {
		t.Fatalf("shared baseline hits were misclassified as drift: %+v", out)
	}
}

func TestModeAFollowupFiltersOutOfScopeHitsAndRecordsRefs(t *testing.T) {
	initial := testInitialEvidence()
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"search","query":"rollback","reason":"gap"}`, "stop"), nil
	})
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{
			testHit("alpha/new.md#~0", "new", "alpha"), testHit("gamma/out.md#~0", "out", "gamma"),
		}}}, nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, tools, nil, testConfig())
	if out.QueryDrift || !reflect.DeepEqual(out.ScopeViolationRefs, []string{"gamma/out.md#~0"}) || !containsEvidenceRef(out.Evidence, "alpha/new.md#~0") || containsEvidenceRef(out.Evidence, "gamma/out.md#~0") {
		t.Fatalf("Mode A mixed scope handling wrong: %+v", out)
	}
}

func TestModeAFollowupAllOutOfScopeStopsAsDrift(t *testing.T) {
	initial := testInitialEvidence()
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"search","query":"rollback","reason":"gap"}`, "stop"), nil
	})
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{testHit("gamma/out.md#~0", "out", "gamma")}}}, nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, tools, nil, testConfig())
	if out.ExitReason != "cross_project_drift" || !out.QueryDrift || len(out.Evidence) != 6 || !reflect.DeepEqual(out.DriftProjects, []string{"gamma"}) {
		t.Fatalf("Mode A all-out-of-scope handling wrong: %+v", out)
	}
}

func TestQueryDriftDetectorAvoidsGenericToolWords(t *testing.T) {
	projects := map[string]string{"linear": "Linear", "slack": "Slack", "gamma": "Gamma Team"}
	if got := detectQueryDrift("linear slack rollback", []string{"alpha"}, projects); len(got) != 0 {
		t.Fatalf("generic tool words caused drift: %v", got)
	}
	if got := detectQueryDrift("gamma team rollback", []string{"alpha"}, projects); !reflect.DeepEqual(got, []string{"gamma"}) {
		t.Fatalf("non-generic project name not detected: %v", got)
	}
	if got := detectQueryDrift(`project "linear" rollback`, []string{"alpha"}, projects); !reflect.DeepEqual(got, []string{"linear"}) {
		t.Fatalf("explicit project mention not detected: %v", got)
	}
}

func TestDriftGuardUnavailableIsRecorded(t *testing.T) {
	initial := testInitialEvidence()
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"finish","reason":"covered","covered_aspects":["rollback"]}`, "stop"), nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, nil, nil, testConfig(), false)
	if out.DriftGuardAvailable || out.DriftDetector == "" || out.ActualRetrievalRounds != 1 || out.Rounds != 1 {
		t.Fatalf("drift guard/round metadata wrong: %+v", out)
	}
}

func TestReactFixedSingleSearchThenFinish(t *testing.T) {
	initial := testInitialEvidence()
	plannerCalls := 0
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		plannerCalls++
		if plannerCalls > 1 {
			t.Fatalf("react_fixed called planner more than once")
		}
		return plannerResult(`{"tool":"search","query":"rollback","reason":"gap"}`, "stop"), nil
	})
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{testHit("alpha/new.md#~0", "new", "alpha")}}}, nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_fixed", initial, 6, 6, defaultReactBudget("react_fixed"), planner, tools, nil, testConfig())
	if out.ExitReason != "fixed_search_complete" || out.PlannerCalls != 1 || out.ToolCalls != 1 || out.QueryCount != 1 || len(out.Evidence) != 7 {
		t.Fatalf("react_fixed contract wrong: %+v", out)
	}
}

func TestReactFixedForcesSearchWhenPlannerFirstFinishes(t *testing.T) {
	initial := testInitialEvidence()
	plannerCalls := 0
	planner := plannerFunc(func(_ context.Context, messages []llm.Message) (llm.Result, error) {
		plannerCalls++
		if !strings.Contains(messages[0].Content, "必须输出 search") {
			t.Fatalf("react_fixed prompt does not force search: %s", messages[0].Content)
		}
		return plannerResult(`{"tool":"finish","reason":"covered","covered_aspects":["rollback"]}`, "stop"), nil
	})
	retrievals := 0
	tools := retrieveFunc(func(_ context.Context, request model.RetrieveRequest) (client.RetrieveResult, error) {
		retrievals++
		if request.Query != testQuestion().Question {
			t.Fatalf("fallback query=%q, want original question", request.Query)
		}
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{testHit("alpha/new.md#~0", "new", "alpha")}}}, nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_fixed", initial, 6, 6, defaultReactBudget("react_fixed"), planner, tools, nil, testConfig())
	if out.ToolCalls != 1 || retrievals != 1 || plannerCalls != 1 || out.ExitReason != "fixed_search_complete" {
		t.Fatalf("react_fixed first-finish contract wrong: %+v", out)
	}
}

func TestReactAutoMultipleSearchesUpToQueryBudget(t *testing.T) {
	initial := testInitialEvidence()
	plannerCalls := 0
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		plannerCalls++
		return plannerResult(fmt.Sprintf(`{"tool":"search","query":"query %d","reason":"gap"}`, plannerCalls), "stop"), nil
	})
	retrievals := 0
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		retrievals++
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{testHit(fmt.Sprintf("alpha/new-%d.md#~0", retrievals), "new", "alpha")}}}, nil
	})
	budget := defaultReactBudget("react_auto")
	budget.MaxFollowupQueries = 3
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, budget, planner, tools, nil, testConfig())
	if out.ExitReason != "budget_exhausted" || out.ExhaustedBudget != "query_budget" || out.QueryCount != 3 || out.ToolCalls != 3 || out.PlannerCalls != 4 || retrievals != 3 {
		t.Fatalf("react_auto query budget wrong: %+v retrievals=%d", out, retrievals)
	}
	if len(out.Evidence) != 9 {
		t.Fatalf("react_auto evidence count=%d, want 9", len(out.Evidence))
	}
}

func TestRoundEvidenceAndTimeBudgets(t *testing.T) {
	initial := testInitialEvidence()
	unexpectedPlanner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		t.Fatalf("planner must not run after round/time budget")
		return llm.Result{}, nil
	})
	unexpectedTools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		t.Fatalf("retrieve must not run after round/time budget")
		return client.RetrieveResult{}, nil
	})
	budget := defaultReactBudget("react_auto")
	budget.MaxRounds = 1
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, budget, unexpectedPlanner, unexpectedTools, nil, testConfig())
	if out.ExhaustedBudget != "round_budget" || out.PlannerCalls != 0 {
		t.Fatalf("round budget wrong: %+v", out)
	}
	budget = defaultReactBudget("react_auto")
	budget.LoopTimeLimit = -time.Nanosecond
	out = runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, budget, unexpectedPlanner, unexpectedTools, nil, testConfig())
	if out.ExhaustedBudget != "time_budget" || out.PlannerCalls != 0 {
		t.Fatalf("time budget wrong: %+v", out)
	}

	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"search","query":"rollback","reason":"gap"}`, "stop"), nil
	})
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		return client.RetrieveResult{Resp: model.RetrieveResponse{Hits: []model.Hit{
			testHit("alpha/new-1.md#~0", "new1", "alpha"), testHit("alpha/new-2.md#~0", "new2", "alpha"),
		}}}, nil
	})
	budget = defaultReactBudget("react_auto")
	budget.MaxEvidence = 7
	out = runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, budget, planner, tools, nil, testConfig())
	if out.ExhaustedBudget != "evidence_budget" || len(out.Evidence) != 7 || out.ToolCalls != 1 || out.PlannerCalls != 1 {
		t.Fatalf("evidence budget wrong: %+v", out)
	}
}

func TestPlannerLengthAndParseErrorsForceFinish(t *testing.T) {
	initial := testInitialEvidence()
	tools := retrieveFunc(func(context.Context, model.RetrieveRequest) (client.RetrieveResult, error) {
		t.Fatalf("retrieve must not run after planner parse/length failure")
		return client.RetrieveResult{}, nil
	})
	planner := plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`{"tool":"search","query":"q"`, "length"), nil
	})
	out := runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, tools, nil, testConfig())
	if out.ExitReason != "planner_token_limit" || !out.BudgetExhausted || out.ExhaustedBudget != "planner_tokens" {
		t.Fatalf("planner length handling wrong: %+v", out)
	}
	planner = plannerFunc(func(context.Context, []llm.Message) (llm.Result, error) {
		return plannerResult(`not-json`, "stop"), nil
	})
	out = runReactLoop(context.Background(), testQuestion(), "A", "react_auto", initial, 6, 6, defaultReactBudget("react_auto"), planner, tools, nil, testConfig())
	if out.ExitReason != "planner_parse_error" || out.BudgetExhausted || !out.EarlyExit {
		t.Fatalf("planner parse handling wrong: %+v", out)
	}
}

func TestFinalEvidenceDedupAndStableFuseSort(t *testing.T) {
	initial := []probeEvidence{testEvidence("alpha/a.md#~0", 0.5), testEvidence("alpha/b.md#~0", 0.9)}
	incoming := []probeEvidence{
		testEvidence("alpha/a.md#~0", 1.0),
		testEvidence("alpha/c.md#~0", 0.7),
		testEvidence("alpha/d.md#~0", 0.7),
	}
	got, added, policy := finalizeEvidence(initial, append(append([]probeEvidence(nil), initial...), incoming...), 4, testQuestion(), testConfig())
	want := []string{"alpha/b.md#~0", "alpha/c.md#~0", "alpha/d.md#~0", "alpha/a.md#~0"}
	if !reflect.DeepEqual(evidenceRefs(got), want) {
		t.Fatalf("final order=%v, want %v", evidenceRefs(got), want)
	}
	if !reflect.DeepEqual(added, []string{"alpha/c.md#~0", "alpha/d.md#~0"}) {
		t.Fatalf("added refs=%v", added)
	}
	if policy != "unified_rescore_fuse_desc" {
		t.Fatalf("order policy=%q", policy)
	}
}

func TestFinalEvidenceUnifiedRescoreIgnoresBaselineFuseScale(t *testing.T) {
	initial := []probeEvidence{testEvidence("alpha/a.md#~0", 0.1), testEvidence("alpha/b.md#~0", 0.2)}
	initial[0].BaselineFuseRaw = 1000
	initial[1].BaselineFuseRaw = 900
	incoming := []probeEvidence{testEvidence("alpha/c.md#~0", 0.9)}
	got, _, policy := finalizeEvidence(initial, incoming, 3, testQuestion(), testConfig())
	if policy != "unified_rescore_fuse_desc" || got[0].SourceRef != "alpha/c.md#~0" {
		t.Fatalf("mixed fuse scales were not unified: policy=%s refs=%v", policy, evidenceRefs(got))
	}
}

func TestFinalEvidenceFallbackPreservesInitialThenFollowup(t *testing.T) {
	initial := []probeEvidence{testEvidence("alpha/a.md#~0", 0.1), testEvidence("alpha/b.md#~0", 0.9)}
	initial[0].ScoreAvailable = false
	incoming := []probeEvidence{testEvidence("alpha/c.md#~0", 0.8), testEvidence("alpha/d.md#~0", 0.7)}
	got, _, policy := finalizeEvidence(initial, incoming, 4, testQuestion(), testConfig())
	want := []string{"alpha/a.md#~0", "alpha/b.md#~0", "alpha/c.md#~0", "alpha/d.md#~0"}
	if policy != "initial_then_followup_fallback" || !reflect.DeepEqual(evidenceRefs(got), want) {
		t.Fatalf("fallback order wrong: policy=%s refs=%v", policy, evidenceRefs(got))
	}
}

func TestBaselineEvidenceFailsClosedWhenRefMissing(t *testing.T) {
	refs := []string{"alpha/a.md#~0", "alpha/b.md#~0", "alpha/c.md#~0", "alpha/d.md#~0", "alpha/e.md#~0", "alpha/f.md#~0"}
	signals := make([]bench.EvidenceSignal, 0, len(refs))
	for _, ref := range refs {
		signals = append(signals, bench.EvidenceSignal{SourceRef: ref, FuseRaw: 1})
	}
	baseline := bench.Result{QID: "q", EvidenceRefs: refs, Signals: &bench.Signals{Evidence: signals}}
	if _, err := baselineEvidence(baseline, &candidatePool{ByRef: map[string]probeEvidence{}}); err == nil || !strings.Contains(err.Error(), "fail-closed") {
		t.Fatalf("missing baseline ref must fail closed, got %v", err)
	}
}

func TestBaselineEvidenceFailsClosedOnZeroFuseRaw(t *testing.T) {
	refs := []string{"alpha/a.md#~0", "alpha/b.md#~0", "alpha/c.md#~0", "alpha/d.md#~0", "alpha/e.md#~0", "alpha/f.md#~0"}
	hits := make([]model.Hit, 0, len(refs))
	signals := make([]bench.EvidenceSignal, 0, len(refs))
	for i, ref := range refs {
		hits = append(hits, testHit(ref, ref, "alpha"))
		fuse := 1.0
		if i == 0 {
			fuse = 0
		}
		signals = append(signals, bench.EvidenceSignal{SourceRef: ref, FuseRaw: fuse})
	}
	pool, err := buildCandidatePool(hits, testConfig())
	if err != nil {
		t.Fatal(err)
	}
	baseline := bench.Result{QID: "q", EvidenceRefs: refs, Signals: &bench.Signals{Evidence: signals}}
	if _, err := baselineEvidence(baseline, pool); err == nil || !strings.Contains(err.Error(), "non-positive fuse_raw") {
		t.Fatalf("zero fuse_raw must fail closed, got %v", err)
	}
}

func TestOutputNamesDoNotCollideWithBaselineInputs(t *testing.T) {
	for _, mode := range []string{"A", "B"} {
		if outputName("baseline", mode) == "baseline-mode"+mode+".jsonl" {
			t.Fatalf("baseline output still collides with input for mode %s", mode)
		}
	}
	dir := t.TempDir()
	baselinePath := filepath.Join(dir, "baseline-modeA.jsonl")
	if err := os.WriteFile(baselinePath, []byte("baseline"), 0o644); err != nil {
		t.Fatal(err)
	}
	opts := probeOptions{baselineDir: dir, outputDir: dir}
	if err := preflightOutputs(opts); err != nil {
		t.Fatalf("baseline input in output dir must not block distinct probe outputs: %v", err)
	}
	if err := os.WriteFile(filepath.Join(dir, outputName("baseline", "A")), []byte("probe"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := preflightOutputs(opts); err == nil || !strings.Contains(err.Error(), "--force") {
		t.Fatalf("existing probe output must be rejected, got %v", err)
	}
}

func TestRunProbeCopiesBaselineWithoutRegeneration(t *testing.T) {
	root := t.TempDir()
	baselineDir := filepath.Join(root, "baselines")
	outputDir := filepath.Join(root, "output")
	scriptDir := filepath.Join(root, "scripts")
	for _, dir := range []string{baselineDir, scriptDir} {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	for _, name := range []string{"main.go", "probe.go", "react.go", "probe_test.go", "analyze_probe.py", "test_analyze_probe.py", "run_baseline.py", "test_run_baseline.py"} {
		if err := os.WriteFile(filepath.Join(scriptDir, name), []byte("script "+name), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(filepath.Join(scriptDir, "sample-manifest.json"), []byte(`{"schema_version":"react-auto-probe-v1"}`), 0o644); err != nil {
		t.Fatal(err)
	}

	dbPath := filepath.Join(root, "bench.db")
	seed, err := sql.Open("sqlite", dbPath)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := seed.Exec(`CREATE TABLE entries (id TEXT PRIMARY KEY, path TEXT, section TEXT, block_idx INTEGER, text TEXT, status TEXT, version INTEGER)`); err != nil {
		t.Fatal(err)
	}
	if err := seed.Close(); err != nil {
		t.Fatal(err)
	}

	var plannerCalls, generatorCalls, judgeCalls atomic.Int32
	llmServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var request struct {
			Messages        []llm.Message `json:"messages"`
			MaxTokens       int           `json:"max_tokens"`
			MaxOutputTokens *int          `json:"max_output_tokens"`
			ReasoningEffort string        `json:"reasoning_effort"`
			ContextWindow   int           `json:"context_window"`
		}
		if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
			t.Errorf("decode llm request: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		if request.MaxTokens != config.DefaultLLMMaxTokens || request.ReasoningEffort != config.DefaultLLMReasoningEffort || request.ContextWindow != config.DefaultLLMContextWindow {
			t.Errorf("unexpected unified LLM request params: %+v", request)
		}
		if request.MaxOutputTokens != nil {
			t.Errorf("max_output_tokens must not be sent on wire: %+v", request)
		}
		system := ""
		if len(request.Messages) > 0 {
			system = request.Messages[0].Content
		}
		w.Header().Set("Content-Type", "application/json")
		switch {
		case strings.Contains(system, "你是检索规划器"):
			plannerCalls.Add(1)
			_ = json.NewEncoder(w).Encode(map[string]any{
				"choices": []any{map[string]any{"message": map[string]any{"content": `{"tool":"finish","reason":"covered","covered_aspects":["rollback"]}`}, "finish_reason": "stop"}},
				"usage":   map[string]any{"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
			})
		case strings.Contains(system, "严格的、证据感知"):
			judgeCalls.Add(1)
			_ = json.NewEncoder(w).Encode(map[string]any{
				"choices": []any{map[string]any{"message": map[string]any{"content": `{"facts":[{"fact":"fact","verdict":1,"reason":"ok"}],"extra_claims":[],"correct":1,"double_sided":false,"abstained":false,"confidence":1,"summary":"ok"}`}, "finish_reason": "stop"}},
				"usage":   map[string]any{"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
			})
		default:
			generatorCalls.Add(1)
			_ = json.NewEncoder(w).Encode(map[string]any{
				"choices": []any{map[string]any{"message": map[string]any{"content": "answer [alpha/a.md#~0]"}, "finish_reason": "stop"}},
				"usage":   map[string]any{"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
			})
		}
	}))
	defer llmServer.Close()

	refs := []string{"alpha/a.md#~0", "alpha/b.md#~0", "alpha/c.md#~0", "alpha/d.md#~0", "alpha/e.md#~0", "alpha/f.md#~0"}
	signals := make([]bench.EvidenceSignal, 0, len(refs))
	for i, ref := range refs {
		signals = append(signals, bench.EvidenceSignal{SourceRef: ref, FuseRaw: 1 - float64(i)/10})
	}
	baseline := bench.Result{
		QID: "q1", PromptVersion: prompt.VersionGen, L4Format: prompt.L4FormatBaseline,
		EvidenceOrder: prompt.EvidenceOrderFuseDesc, Action: "A0", Answer: "archived answer",
		EvidenceRefs: refs, Signals: &bench.Signals{Evidence: signals},
		Judge: &bench.JudgeOut{Version: "judge-v2", Correct: 1},
	}
	questions := []bench.Question{{ID: "q1", Question: "question", ProjectDomain: json.RawMessage(`"alpha"`), ExpectAction: "A0", ExpectRefs: []string{"alpha/a.md"}, GoldAnswer: "gold", AnswerFacts: []string{"fact"}, Judging: "machine"}}
	writeTestJSONL(t, filepath.Join(scriptDir, "questions-6.jsonl"), questions)
	for _, mode := range []string{"A", "B"} {
		writeTestJSONL(t, filepath.Join(baselineDir, "baseline-mode"+mode+".jsonl"), []bench.Result{baseline})
	}
	configText := fmt.Sprintf(`[llm]
base_url = %q
model = "test-model"
max_tokens = 100
max_output_tokens = 131072
temperature = 0
stream = false
[embedding]
base_url = "http://unused"
model = "test-embed"
dimension = 2
[prompt]
gen_version = "gen-v2"
evidence_order = "fuse_desc"
l4_format = "baseline"
[bench]
qualification_mode = "legacy"
[beta]
schema_version = "gov-v2"
`, llmServer.URL)
	configPath := filepath.Join(root, "config.toml")
	if err := os.WriteFile(configPath, []byte(configText), 0o644); err != nil {
		t.Fatal(err)
	}
	toolServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/v1/projects":
			_ = json.NewEncoder(w).Encode([]model.ProjectView{{ID: "alpha", Name: "Alpha"}})
		case "/v1/retrieve":
			hits := make([]model.Hit, 0, len(refs))
			for _, ref := range refs {
				hits = append(hits, testHit(ref, "evidence "+ref, "alpha"))
			}
			_ = json.NewEncoder(w).Encode(model.RetrieveResponse{Hits: hits})
		default:
			http.NotFound(w, r)
		}
	}))
	defer toolServer.Close()

	beforeA, err := bench.FileSHA256(filepath.Join(baselineDir, "baseline-modeA.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	beforeB, err := bench.FileSHA256(filepath.Join(baselineDir, "baseline-modeB.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	opts := probeOptions{
		questionsPath: filepath.Join(scriptDir, "questions-6.jsonl"), configPath: configPath, dbPath: dbPath,
		server: toolServer.URL, token: "tok", baselineDir: baselineDir, outputDir: outputDir,
	}
	if err := runProbe(context.Background(), opts, scriptDir); err != nil {
		t.Fatal(err)
	}
	afterA, _ := bench.FileSHA256(filepath.Join(baselineDir, "baseline-modeA.jsonl"))
	afterB, _ := bench.FileSHA256(filepath.Join(baselineDir, "baseline-modeB.jsonl"))
	if beforeA != afterA || beforeB != afterB {
		t.Fatal("baseline inputs were overwritten")
	}
	for _, mode := range []string{"A", "B"} {
		output, err := os.ReadFile(filepath.Join(outputDir, outputName("baseline", mode)))
		if err != nil {
			t.Fatal(err)
		}
		var baselineRow probeResult
		if err := json.Unmarshal([]byte(strings.TrimSpace(string(output))), &baselineRow); err != nil {
			t.Fatal(err)
		}
		if baselineRow.Answer != "archived answer" || !reflect.DeepEqual(baselineRow.EvidenceRefs, refs) || len(baselineRow.EvidenceScores) != 6 || baselineRow.Judge == nil || baselineRow.Judge.Version != "judge-v2" || baselineRow.JudgeV3 == nil || !baselineRow.InitialEvidenceReplicated {
			t.Fatalf("baseline copy/rejudge contract wrong: %+v", baselineRow)
		}
		for _, arm := range probeArms {
			if _, err := os.Stat(filepath.Join(outputDir, outputName(arm, mode))); err != nil {
				t.Fatalf("missing aggregated output %s/%s: %v", arm, mode, err)
			}
		}
	}
	if generatorCalls.Load() != 4 || plannerCalls.Load() != 4 || judgeCalls.Load() != 6 {
		t.Fatalf("unexpected LLM calls: planner=%d generator=%d judge=%d; baseline must only rejudge", plannerCalls.Load(), generatorCalls.Load(), judgeCalls.Load())
	}
	statusData, err := os.ReadFile(filepath.Join(outputDir, "run-status.json"))
	if err != nil {
		t.Fatal(err)
	}
	var status runStatus
	if err := json.Unmarshal(statusData, &status); err != nil {
		t.Fatal(err)
	}
	if status.Status != "completed" || status.CompletedRows != 6 || status.FailedRows != 0 || len(status.Rows) != 6 {
		t.Fatalf("run status wrong: %+v", status)
	}
	manifestData, err := os.ReadFile(filepath.Join(outputDir, "run-manifest.json"))
	if err != nil {
		t.Fatal(err)
	}
	var manifest runManifest
	if err := json.Unmarshal(manifestData, &manifest); err != nil {
		t.Fatal(err)
	}
	if manifest.BaselineInputs["modeA"].SHA256 != beforeA || manifest.BaselineInputs["modeB"].SHA256 != beforeB {
		t.Fatalf("manifest baseline hashes wrong: %+v", manifest.BaselineInputs)
	}
	if manifest.Parameters.MaxTokens != config.DefaultLLMMaxTokens || manifest.Parameters.PlannerMaxTokens != config.DefaultLLMMaxTokens ||
		manifest.Parameters.ReasoningEffort != config.DefaultLLMReasoningEffort || manifest.Parameters.ContextWindow != config.DefaultLLMContextWindow ||
		manifest.Parameters.MaxFollowupQueries != 4 || manifest.Parameters.MaxEvidenceFixed != 12 || manifest.Parameters.MaxEvidenceAuto != 16 {
		t.Fatalf("manifest budgets wrong: %+v", manifest.Parameters)
	}
	for _, name := range []string{"probe_test.go", "test_analyze_probe.py", "run_baseline.py", "test_run_baseline.py"} {
		if _, ok := manifest.Scripts[name]; !ok {
			t.Fatalf("manifest missing test/baseline script hash %s", name)
		}
	}
	if _, ok := manifest.ProbeResults["baseline-modeA.jsonl"]; ok {
		t.Fatal("manifest conflates baseline input with probe result")
	}
}

func TestRunProbeSeparatesInitialRetrievalFailureStage(t *testing.T) {
	root := t.TempDir()
	baselineDir := filepath.Join(root, "baselines")
	outputDir := filepath.Join(root, "output")
	scriptDir := filepath.Join(root, "scripts")
	for _, dir := range []string{baselineDir, scriptDir} {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	for _, name := range []string{"main.go", "probe.go", "react.go", "probe_test.go", "analyze_probe.py", "test_analyze_probe.py", "run_baseline.py", "test_run_baseline.py"} {
		if err := os.WriteFile(filepath.Join(scriptDir, name), []byte("script"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(filepath.Join(scriptDir, "sample-manifest.json"), []byte(`{}`), 0o644); err != nil {
		t.Fatal(err)
	}
	dbPath := filepath.Join(root, "bench.db")
	seed, err := sql.Open("sqlite", dbPath)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := seed.Exec(`CREATE TABLE entries (id TEXT PRIMARY KEY, path TEXT, section TEXT, block_idx INTEGER, text TEXT, status TEXT, version INTEGER)`); err != nil {
		t.Fatal(err)
	}
	if err := seed.Close(); err != nil {
		t.Fatal(err)
	}
	refs := []string{"alpha/a.md#~0", "alpha/b.md#~0", "alpha/c.md#~0", "alpha/d.md#~0", "alpha/e.md#~0", "alpha/f.md#~0"}
	signals := make([]bench.EvidenceSignal, 0, len(refs))
	for _, ref := range refs {
		signals = append(signals, bench.EvidenceSignal{SourceRef: ref, FuseRaw: 1})
	}
	baseline := bench.Result{QID: "q1", PromptVersion: prompt.VersionGen, L4Format: prompt.L4FormatBaseline, EvidenceOrder: prompt.EvidenceOrderFuseDesc, Action: "A0", EvidenceRefs: refs, Signals: &bench.Signals{Evidence: signals}}
	questions := []bench.Question{{ID: "q1", Question: "question", ProjectDomain: json.RawMessage(`"alpha"`), ExpectAction: "A0"}}
	writeTestJSONL(t, filepath.Join(scriptDir, "questions-6.jsonl"), questions)
	for _, mode := range []string{"A", "B"} {
		writeTestJSONL(t, filepath.Join(baselineDir, "baseline-mode"+mode+".jsonl"), []bench.Result{baseline})
	}
	configText := `[llm]
base_url = "http://127.0.0.1:1"
model = "unused"
max_tokens = 10
temperature = 0
stream = false
[embedding]
base_url = "http://unused"
model = "unused"
dimension = 2
[prompt]
gen_version = "gen-v2"
evidence_order = "fuse_desc"
l4_format = "baseline"
[bench]
qualification_mode = "legacy"
[beta]
schema_version = "gov-v2"
`
	configPath := filepath.Join(root, "config.toml")
	if err := os.WriteFile(configPath, []byte(configText), 0o644); err != nil {
		t.Fatal(err)
	}
	toolServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/v1/projects" {
			_ = json.NewEncoder(w).Encode([]model.ProjectView{})
			return
		}
		w.WriteHeader(http.StatusInternalServerError)
		_, _ = w.Write([]byte(`{"error":{"code":"boom","message":"retrieve failed"}}`))
	}))
	defer toolServer.Close()
	opts := probeOptions{questionsPath: filepath.Join(scriptDir, "questions-6.jsonl"), configPath: configPath, dbPath: dbPath, server: toolServer.URL, token: "tok", baselineDir: baselineDir, outputDir: outputDir}
	if err := runProbe(context.Background(), opts, scriptDir); err == nil {
		t.Fatal("runProbe should report recorded row errors")
	}
	for _, mode := range []string{"A", "B"} {
		for _, arm := range probeArms {
			data, err := os.ReadFile(filepath.Join(outputDir, "rows", rowFileName(mode, "q1", arm)))
			if err != nil {
				t.Fatal(err)
			}
			var row probeResult
			if err := json.Unmarshal(data, &row); err != nil {
				t.Fatal(err)
			}
			if row.InitialRetrievalError == "" || row.InitialEvidenceError != "" || row.InitialEvidenceReplicated {
				t.Fatalf("initial failure stage wrong for %s/%s: %+v", mode, arm, row)
			}
		}
	}
}

func containsEvidenceRef(evidence []probeEvidence, ref string) bool {
	for _, item := range evidence {
		if item.SourceRef == ref {
			return true
		}
	}
	return false
}

func writeTestJSONL(t *testing.T, path string, rows any) {
	t.Helper()
	file, err := os.Create(path)
	if err != nil {
		t.Fatal(err)
	}
	encoder := json.NewEncoder(file)
	value := reflect.ValueOf(rows)
	for i := 0; i < value.Len(); i++ {
		if err := encoder.Encode(value.Index(i).Interface()); err != nil {
			_ = file.Close()
			t.Fatal(err)
		}
	}
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}
}
