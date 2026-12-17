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

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/client"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/llm"
	"github.com/Yorha9e/qaq-agent/internal/model"
	"github.com/Yorha9e/qaq-agent/internal/prompt"
)

func testHit(ref, text, project string) model.Hit {
	return model.Hit{
		ChunkID: "chunk-" + ref, EntryIDs: []string{"entry-" + ref}, Text: text, Sim: 0.9,
		Meta: model.HitMeta{
			Status: model.StatusActive, SourceType: model.SourceFormal, AnchorState: model.AnchorResolved,
			Scope: model.ScopeGlobal, ProjectID: project, Version: 1, SourceRef: ref, Qualified: true,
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
	}
}

func TestGTFrontStablePartitionPreservesMultiset(t *testing.T) {
	baseline := []probeEvidence{
		testEvidence("docs/a.md#~0", 0.9),
		testEvidence("gt/g.md#~0", 0.8),
		testEvidence("docs/b.md#~1", 0.7),
		testEvidence("gt/g.md#~1", 0.6),
		testEvidence("docs/c.md#~0", 0.5),
	}
	pool := &candidatePool{FirstByDoc: map[string]probeEvidence{"gt/g.md": baseline[1]}}
	got, err := buildArm("gt_front", baseline, []gtDoc{{Path: "gt/g.md", FirstRef: "gt/g.md"}}, pool, nil)
	if err != nil {
		t.Fatal(err)
	}
	want := []string{"gt/g.md#~0", "gt/g.md#~1", "docs/a.md#~0", "docs/b.md#~1", "docs/c.md#~0"}
	if !reflect.DeepEqual(evidenceRefs(got.Evidence), want) {
		t.Fatalf("gt_front order=%v, want %v", evidenceRefs(got.Evidence), want)
	}
	if len(got.ReplacedRefs) != 0 || len(got.InjectedRefs) != 0 {
		t.Fatalf("gt_front must not replace/inject: %+v", got)
	}
	if !sameMultiset(evidenceRefs(baseline), evidenceRefs(got.Evidence)) {
		t.Fatal("gt_front changed multiset")
	}
}

func TestGTInjectReplacesLowestFuseAndRecordsNotInPool(t *testing.T) {
	baseline := []probeEvidence{
		testEvidence("gt/existing.md#~0", 0.95),
		testEvidence("docs/high.md#~0", 0.90),
		testEvidence("docs/low.md#~0", 0.10),
		testEvidence("docs/mid.md#~0", 0.50),
		testEvidence("docs/mid2.md#~0", 0.40),
		testEvidence("docs/high2.md#~0", 0.80),
	}
	pool := &candidatePool{FirstByDoc: map[string]probeEvidence{
		"gt/existing.md": baseline[0],
		"gt/new.md":      testEvidence("gt/new.md#new~3", 0),
	}}
	docs := []gtDoc{
		{Path: "gt/existing.md", FirstRef: "gt/existing.md"},
		{Path: "gt/new.md", FirstRef: "gt/new.md"},
		{Path: "gt/missing.md", FirstRef: "gt/missing.md"},
	}
	got, err := buildArm("gt_inject", baseline, docs, pool, nil)
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(got.ReplacedRefs, []string{"docs/low.md#~0"}) {
		t.Fatalf("replaced=%v, want lowest fuse non-GT", got.ReplacedRefs)
	}
	if !reflect.DeepEqual(got.InjectedRefs, []string{"gt/new.md#new~3"}) {
		t.Fatalf("injected=%v", got.InjectedRefs)
	}
	if !got.GTNotInPool || !reflect.DeepEqual(got.GTNotInPoolDocs, []string{"gt/missing.md"}) {
		t.Fatalf("not-in-pool not recorded: %+v", got)
	}
	if got.GTDocsTotal != 3 || got.GTInEvidence != 2 || got.GTInCandidatePool != 2 {
		t.Fatalf("gt counts=%+v", got)
	}
	if len(got.Evidence) != probeTopK || got.GTFirstCount != 1 {
		t.Fatalf("top-k/first contract violated: %+v", got)
	}
	if got.Evidence[0].SourceRef != "gt/existing.md#~0" || got.Evidence[1].SourceRef != "gt/new.md#new~3" {
		t.Fatalf("GT docs not stably fronted: %v", evidenceRefs(got.Evidence))
	}
}

func TestDroppedDueBudgetExcludesNotInPoolForAllArms(t *testing.T) {
	baseline := make([]probeEvidence, 0, probeTopK)
	pool := &candidatePool{FirstByDoc: make(map[string]probeEvidence)}
	docs := make([]gtDoc, 0, probeTopK+1)
	for i := 0; i < probeTopK; i++ {
		ref := fmt.Sprintf("docs/non-gt-%d.md#~0", i)
		baseline = append(baseline, testEvidence(ref, float64(probeTopK-i)))
	}
	for i := 0; i <= probeTopK; i++ {
		path := fmt.Sprintf("gt/doc-%d.md", i)
		docs = append(docs, gtDoc{Path: path, FirstRef: path})
		if i < probeTopK {
			pool.FirstByDoc[path] = testEvidence(path+"#~0", 0)
		}
	}
	for _, arm := range []string{"baseline", "gt_front", "gt_inject"} {
		got, err := buildArm(arm, baseline, docs, pool, nil)
		if err != nil {
			t.Fatal(err)
		}
		if !got.GTNotInPool || !reflect.DeepEqual(got.GTNotInPoolDocs, []string{"gt/doc-6.md"}) {
			t.Fatalf("%s not_in_pool wrong: %+v", arm, got)
		}
		for _, dropped := range got.GTDroppedDocs {
			if dropped == "gt/doc-6.md" {
				t.Fatalf("%s counted not_in_pool doc as budget drop: %+v", arm, got)
			}
		}
	}
}

func TestGTInjectTopKBudgetRecordsOnlyObtainedGT(t *testing.T) {
	baseline := make([]probeEvidence, 0, probeTopK)
	pool := &candidatePool{FirstByDoc: make(map[string]probeEvidence)}
	docs := make([]gtDoc, 0, probeTopK+1)
	for i := 0; i < probeTopK; i++ {
		ref := fmt.Sprintf("docs/non-gt-%d.md#~0", i)
		baseline = append(baseline, testEvidence(ref, float64(probeTopK-i)))
	}
	for i := 0; i <= probeTopK; i++ {
		path := fmt.Sprintf("gt/doc-%d.md", i)
		docs = append(docs, gtDoc{Path: path, FirstRef: path})
		pool.FirstByDoc[path] = testEvidence(path+"#~0", 0)
	}
	got, err := buildArm("gt_inject", baseline, docs, pool, nil)
	if err != nil {
		t.Fatal(err)
	}
	if len(got.Evidence) != probeTopK || got.GTInEvidence != probeTopK {
		t.Fatalf("top-k budget violated: evidence=%d gt=%d", len(got.Evidence), got.GTInEvidence)
	}
	if !got.GTDroppedDueBudget || !reflect.DeepEqual(got.GTDroppedDocs, []string{"gt/doc-6.md"}) {
		t.Fatalf("budget drop not recorded: %+v", got)
	}
}

func TestGTOracleOnlyLoadsPoolOutsideGT(t *testing.T) {
	baseline := []probeEvidence{
		testEvidence("docs/a.md#~0", 0.90), testEvidence("docs/b.md#~0", 0.80),
		testEvidence("docs/c.md#~0", 0.70), testEvidence("docs/d.md#~0", 0.60),
		testEvidence("docs/e.md#~0", 0.50), testEvidence("docs/f.md#~0", 0.40),
	}
	pool := &candidatePool{FirstByDoc: map[string]probeEvidence{"gt/in-pool.md": testEvidence("gt/in-pool.md#~0", 0)}}
	docs := []gtDoc{{Path: "gt/in-pool.md", FirstRef: "gt/in-pool.md"}, {Path: "gt/outside.md", FirstRef: "gt/outside.md"}}
	var calls []string
	oracle := func(path string) (probeEvidence, oracleSelection, error) {
		calls = append(calls, path)
		return testEvidence("gt/outside.md#exact~2", 0), oracleSelection{
			DocPath: path, SourceRef: "gt/outside.md#exact~2", Method: "embedding_cosine", CandidateBlocks: 2, Cosine: 0.9,
		}, nil
	}
	got, err := buildArm("gt_oracle", baseline, docs, pool, oracle)
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(calls, []string{"gt/outside.md"}) {
		t.Fatalf("oracle calls=%v, must only load pool-outside GT", calls)
	}
	if !reflect.DeepEqual(got.OracleInjectedRefs, []string{"gt/outside.md#exact~2"}) {
		t.Fatalf("oracle_injected_refs=%v", got.OracleInjectedRefs)
	}
	if got.OracleSelectionMethod != "embedding_cosine" || got.OracleCandidateBlocks != 2 {
		t.Fatalf("oracle metadata missing: %+v", got)
	}
}

func TestCandidatePoolAppliesBenchQualificationGate(t *testing.T) {
	qualified := testHit("docs/ok.md#~0", "ok", "")
	low := testHit("docs/low.md#~0", "low", "")
	low.Sim = 0.1
	deprecated := testHit("docs/deprecated.md#~0", "old", "")
	deprecated.Meta.Status = model.StatusDeprecated
	unresolved := testHit("docs/unresolved.md#~0", "bad", "")
	unresolved.Meta.AnchorState = model.AnchorUnresolved
	cfg := &config.Config{Retrieval: config.RetrievalConfig{MinSim: 0.55}, Bench: config.BenchConfig{QualificationMode: "legacy"}}
	pool, err := buildCandidatePool([]model.Hit{qualified, low, deprecated, unresolved}, cfg)
	if err != nil {
		t.Fatal(err)
	}
	if pool.RawPoolSize != 4 || pool.QualifiedPoolSize != 1 || len(pool.ByRef) != 1 {
		t.Fatalf("qualification gate wrong: %+v", pool)
	}

	betaUnqualified := testHit("docs/beta-no.md#~0", "no", "")
	betaUnqualified.Meta.MatchedBy = []string{"dense"}
	betaUnqualified.Meta.Qualified = false
	betaQualified := testHit("docs/beta-yes.md#~0", "yes", "")
	betaQualified.Sim = 0.1
	betaQualified.Meta.MatchedBy = []string{"dense"}
	betaQualified.Meta.Qualified = true
	cfg.Bench.QualificationMode = "beta"
	pool, err = buildCandidatePool([]model.Hit{betaUnqualified, betaQualified}, cfg)
	if err != nil {
		t.Fatal(err)
	}
	if pool.QualifiedPoolSize != 1 || pool.ByRef["docs/beta-yes.md#~0"].SourceRef == "" {
		t.Fatalf("beta qualification gate wrong: %+v", pool)
	}
}

func TestPromptDoesNotContainGoldOrFactsAndUsesModeLabels(t *testing.T) {
	q := bench.Question{
		ID: "q-prompt", Question: "What is the rule?", ProjectDomain: json.RawMessage(`"alpha"`),
		ExpectAction: "A0", GoldAnswer: "GOLD_SENTINEL", AnswerFacts: []string{"FACT_SENTINEL"}, Notes: "NOTES_SENTINEL",
	}
	evidence := []probeEvidence{testEvidence("alpha/rule.md#rule~0", 0.9)}
	system, user, sha, err := assembleProbePrompt(q, "A", "A0", evidence, nil)
	if err != nil {
		t.Fatal(err)
	}
	for _, forbidden := range []string{"GOLD_SENTINEL", "FACT_SENTINEL", "NOTES_SENTINEL"} {
		if strings.Contains(system+user, forbidden) {
			t.Fatalf("prompt leaked %s", forbidden)
		}
	}
	if !strings.Contains(user, "[当前项目] alpha(id=alpha)｜范围 project:alpha") || sha == "" {
		t.Fatalf("Mode A labels/hash wrong: %s", user)
	}
	q.ProjectDomain = json.RawMessage(`"alpha"`)
	_, user, _, err = assembleProbePrompt(q, "B", "A1", evidence, map[string]string{"alpha": "Alpha Name"})
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(user, "[当前项目] Alpha Name(id=alpha)｜范围 project:alpha") {
		t.Fatalf("Mode B single labels wrong: %s", user)
	}
	_, user, _, err = assembleProbePrompt(q, "B", "A0", evidence, nil)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(user, "[当前项目] alpha(id=alpha)｜范围 project:alpha") {
		t.Fatalf("Mode B missing project name must fall back to id: %s", user)
	}
	q.ProjectDomain = json.RawMessage(`["alpha","beta"]`)
	_, user, _, err = assembleProbePrompt(q, "B", "A0", evidence, nil)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(user, "[当前项目] alpha/beta(id=alpha)｜范围 project:alpha") {
		t.Fatalf("Mode B multi labels wrong: %s", user)
	}
}

func TestCandidateRetrievalModeAAndModeBMerge(t *testing.T) {
	var requests []model.RetrieveRequest
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req model.RetrieveRequest
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			t.Errorf("decode retrieve: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		requests = append(requests, req)
		var hits []model.Hit
		filterText := strings.TrimSpace(string(req.Filter))
		if filterText == "" || filterText == "null" {
			hits = []model.Hit{testHit("global/a.md#~0", "a", ""), testHit("global/b.md#~0", "b", "")}
		} else {
			var filter model.RetrieveFilter
			_ = json.Unmarshal(req.Filter, &filter)
			switch filter.ProjectID {
			case "beta":
				hits = []model.Hit{testHit("beta/b.md#~0", "b", "beta"), testHit("shared/s.md#~0", "s", "beta")}
			case "alpha":
				hits = []model.Hit{testHit("alpha/a.md#~0", "a", "alpha"), testHit("shared/s.md#~0", "s", "alpha"), testHit("alpha/c.md#~0", "c", "alpha")}
			}
		}
		_ = json.NewEncoder(w).Encode(model.RetrieveResponse{Hits: hits})
	}))
	defer server.Close()
	tools := client.NewToolClient(server.URL, "tok", "")
	q := bench.Question{ID: "q-retrieve", Question: "query", ProjectDomain: json.RawMessage(`["beta","alpha"]`)}
	modeA, err := retrieveCandidates(context.Background(), tools, q, "A")
	if err != nil {
		t.Fatal(err)
	}
	if len(modeA) != 2 || len(requests) != 1 || strings.TrimSpace(string(requests[0].Filter)) != "null" || requests[0].K != candidateK {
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
	var firstFilter, secondFilter model.RetrieveFilter
	_ = json.Unmarshal(requests[0].Filter, &firstFilter)
	_ = json.Unmarshal(requests[1].Filter, &secondFilter)
	if firstFilter.ProjectID != "beta" || secondFilter.ProjectID != "alpha" {
		t.Fatalf("Mode B domain order wrong: %s then %s", firstFilter.ProjectID, secondFilter.ProjectID)
	}
}

func TestBaselineEvidenceFailsClosedWhenRefMissing(t *testing.T) {
	refs := []string{"docs/a.md#~0", "docs/b.md#~0", "docs/c.md#~0", "docs/d.md#~0", "docs/e.md#~0", "docs/f.md#~0"}
	signals := make([]bench.EvidenceSignal, 0, len(refs))
	for _, ref := range refs {
		signals = append(signals, bench.EvidenceSignal{SourceRef: ref, FuseRaw: 1})
	}
	baseline := bench.Result{QID: "q-fail", EvidenceRefs: refs, Signals: &bench.Signals{Evidence: signals}}
	_, err := baselineEvidence(baseline, &candidatePool{ByRef: map[string]probeEvidence{}})
	if err == nil || !strings.Contains(err.Error(), "fail-closed") {
		t.Fatalf("missing baseline ref must fail closed, got %v", err)
	}
}

func TestValidateBaselinePromptAndAction(t *testing.T) {
	valid := bench.Result{
		QID: "q", PromptVersion: prompt.VersionGen, L4Format: prompt.L4FormatBaseline,
		EvidenceOrder: prompt.EvidenceOrderFuseDesc, Action: "A0",
	}
	if err := validateBaseline(valid); err != nil {
		t.Fatal(err)
	}
	for _, mutate := range []func(*bench.Result){
		func(r *bench.Result) { r.PromptVersion = prompt.VersionGenV3 },
		func(r *bench.Result) { r.L4Format = prompt.L4FormatMetaHeader },
		func(r *bench.Result) { r.EvidenceOrder = prompt.EvidenceOrderStatusGrouped },
		func(r *bench.Result) { r.Action = "A4" },
	} {
		row := valid
		mutate(&row)
		if err := validateBaseline(row); err == nil {
			t.Fatalf("invalid baseline accepted: %+v", row)
		}
	}
}

type fakeEmbedder struct {
	question []float32
	blocks   map[string][]float32
	err      error
}

func (f *fakeEmbedder) Embed(context.Context, string) ([]float32, error) {
	return f.question, f.err
}

func (f *fakeEmbedder) EmbedBatch(_ context.Context, texts []string) ([][]float32, error) {
	if f.err != nil {
		return nil, f.err
	}
	out := make([][]float32, 0, len(texts))
	for _, text := range texts {
		out = append(out, f.blocks[text])
	}
	return out, nil
}

func TestOracleSelectsMostRelevantBlockByEmbeddingCosine(t *testing.T) {
	dbPath := filepath.Join(t.TempDir(), "oracle.db")
	seed, err := sql.Open("sqlite", dbPath)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := seed.Exec(`CREATE TABLE entries (
		id TEXT PRIMARY KEY, path TEXT, section TEXT, block_idx INTEGER, text TEXT,
		status TEXT, source_type TEXT, project_id TEXT, version INTEGER
	)`); err != nil {
		t.Fatal(err)
	}
	for _, row := range [][]any{
		{"e1", "docs/oracle.md", "aaa", 0, "off topic", "active", "confluence", "alpha", 1},
		{"e2", "docs/oracle.md", "zzz", 9, "relevant", "active", "confluence", "alpha", 1},
	} {
		if _, err := seed.Exec(`INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?)`, row...); err != nil {
			t.Fatal(err)
		}
	}
	if err := seed.Close(); err != nil {
		t.Fatal(err)
	}
	db, err := openOracleDB(dbPath)
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = db.Close() }()
	embedder := &fakeEmbedder{
		question: []float32{1, 0},
		blocks:   map[string][]float32{"off topic": {0, 1}, "relevant": {1, 0}},
	}
	selected, selection, err := loadOracleEvidence(context.Background(), db, embedder, "question", "docs/oracle.md")
	if err != nil {
		t.Fatal(err)
	}
	if selected.Text != "relevant" || selection.Method != "embedding_cosine" || selection.CandidateBlocks != 2 || selection.Cosine != 1 {
		t.Fatalf("embedding oracle selection=%+v meta=%+v", selected, selection)
	}
	embedder.err = fmt.Errorf("embedding unavailable")
	if _, _, err := loadOracleEvidence(context.Background(), db, embedder, "question", "docs/oracle.md"); err == nil {
		t.Fatal("embedding failure must fail closed")
	}
}

func TestCitationsAreUnverified(t *testing.T) {
	evidence := []probeEvidence{testEvidence("docs/a.md#~0", 1)}
	citations := citationsFromAnswer("answer [docs/a.md#~0]", evidence)
	if len(citations) != 1 || citations[0].Resolve != "unverified" {
		t.Fatalf("citations must not hardcode resolved: %+v", citations)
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

func TestWriteJSONLAtomicCanReplaceExistingOutput(t *testing.T) {
	path := filepath.Join(t.TempDir(), "result.jsonl")
	if err := os.WriteFile(path, []byte("old"), 0o644); err != nil {
		t.Fatal(err)
	}
	row := probeResult{QID: "q", Answer: "new"}
	if err := writeJSONLAtomic(path, []probeResult{row}); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(string(data), "old") || !strings.Contains(string(data), `"answer":"new"`) {
		t.Fatalf("atomic overwrite failed: %s", data)
	}
}

func TestRunProbePersistsRowsAndContinuesAfterError(t *testing.T) {
	root := t.TempDir()
	baselineDir := filepath.Join(root, "baselines")
	outputDir := filepath.Join(root, "output")
	scriptDir := filepath.Join(root, "scripts")
	for _, dir := range []string{baselineDir, scriptDir} {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	for _, name := range []string{"main.go", "probe.go", "analyze_probe.py"} {
		if err := os.WriteFile(filepath.Join(scriptDir, name), []byte("script "+name), 0o644); err != nil {
			t.Fatal(err)
		}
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

	var llmCalls atomic.Int32
	llmServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Messages        []llm.Message `json:"messages"`
			MaxTokens       int           `json:"max_tokens"`
			MaxOutputTokens *int          `json:"max_output_tokens"`
			ReasoningEffort string        `json:"reasoning_effort"`
			ContextWindow   int           `json:"context_window"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			t.Errorf("decode llm request: %v", err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		if req.MaxTokens != config.DefaultLLMMaxTokens || req.ReasoningEffort != config.DefaultLLMReasoningEffort || req.ContextWindow != config.DefaultLLMContextWindow {
			t.Errorf("unexpected unified LLM request params: %+v", req)
		}
		if req.MaxOutputTokens != nil {
			t.Errorf("max_output_tokens must not be sent on wire: %+v", req)
		}
		call := llmCalls.Add(1)
		system := ""
		if len(req.Messages) > 0 {
			system = req.Messages[0].Content
		}
		w.Header().Set("Content-Type", "application/json")
		if strings.Contains(system, "严格的、证据感知") {
			_ = json.NewEncoder(w).Encode(map[string]any{
				"choices": []any{map[string]any{"message": map[string]any{"content": `{"facts":[{"fact":"fact","verdict":1,"reason":"ok"}],"extra_claims":[],"correct":1,"double_sided":false,"abstained":false,"confidence":1,"summary":"ok"}`}, "finish_reason": "stop"}},
				"usage":   map[string]any{"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
			})
			return
		}
		if call == 1 {
			w.WriteHeader(http.StatusBadRequest)
			_, _ = w.Write([]byte(`{"error":{"message":"injected failure"}}`))
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{
			"choices": []any{map[string]any{"message": map[string]any{"content": "answer [alpha/gt.md#~0]"}, "finish_reason": "stop"}},
			"usage":   map[string]any{"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
		})
	}))
	defer llmServer.Close()

	refs := []string{"alpha/gt.md#~0", "docs/1.md#~0", "docs/2.md#~0", "docs/3.md#~0", "docs/4.md#~0", "docs/5.md#~0"}
	signals := make([]bench.EvidenceSignal, 0, len(refs))
	for i, ref := range refs {
		signals = append(signals, bench.EvidenceSignal{SourceRef: ref, FuseRaw: 1 - float64(i)/10})
	}
	baseline := bench.Result{
		QID: "q1", PromptVersion: prompt.VersionGen, L4Format: prompt.L4FormatBaseline,
		EvidenceOrder: prompt.EvidenceOrderFuseDesc, Action: "A0", EvidenceRefs: refs, Signals: &bench.Signals{Evidence: signals},
	}
	questions := []bench.Question{{
		ID: "q1", Question: "question", ProjectDomain: json.RawMessage(`"alpha"`), ExpectAction: "A0",
		ExpectRefs: []string{"alpha/gt.md"}, GoldAnswer: "gold", AnswerFacts: []string{"fact"}, Judging: "machine",
	}}
	writeTestJSONL(t, filepath.Join(scriptDir, "questions-4.jsonl"), questions)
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
		questionsPath: filepath.Join(scriptDir, "questions-4.jsonl"), configPath: configPath, dbPath: dbPath,
		server: toolServer.URL, token: "tok", baselineDir: baselineDir, outputDir: outputDir,
	}
	if err := runProbe(context.Background(), opts, scriptDir); err == nil || !strings.Contains(err.Error(), "1 probe rows failed") {
		t.Fatalf("runProbe should complete with one recorded row error, got %v", err)
	}
	afterA, _ := bench.FileSHA256(filepath.Join(baselineDir, "baseline-modeA.jsonl"))
	afterB, _ := bench.FileSHA256(filepath.Join(baselineDir, "baseline-modeB.jsonl"))
	if beforeA != afterA || beforeB != afterB {
		t.Fatal("baseline inputs were overwritten")
	}
	for _, mode := range []string{"A", "B"} {
		for _, arm := range probeArms {
			if _, err := os.Stat(filepath.Join(outputDir, outputName(arm, mode))); err != nil {
				t.Fatalf("missing aggregated output %s/%s: %v", arm, mode, err)
			}
		}
	}
	statusData, err := os.ReadFile(filepath.Join(outputDir, "run-status.json"))
	if err != nil {
		t.Fatal(err)
	}
	var status runStatus
	if err := json.Unmarshal(statusData, &status); err != nil {
		t.Fatal(err)
	}
	if status.Status != "completed_with_errors" || status.FailedRows != 1 || status.CompletedRows != 7 || len(status.Rows) != 8 {
		t.Fatalf("run status wrong: %+v", status)
	}
	errorRowPath := filepath.Join(outputDir, "rows", rowFileName("A", "q1", "baseline"))
	errorRowData, err := os.ReadFile(errorRowPath)
	if err != nil {
		t.Fatal(err)
	}
	var errorRow probeResult
	if err := json.Unmarshal(errorRowData, &errorRow); err != nil {
		t.Fatal(err)
	}
	if errorRow.Error == "" {
		t.Fatal("failed row did not persist error field")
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
		t.Fatalf("manifest baseline hashes not captured before writes: %+v", manifest.BaselineInputs)
	}
	if manifest.Parameters.MaxTokens != config.DefaultLLMMaxTokens || manifest.Parameters.ReasoningEffort != config.DefaultLLMReasoningEffort || manifest.Parameters.ContextWindow != config.DefaultLLMContextWindow {
		t.Fatalf("manifest unified LLM params wrong: %+v", manifest.Parameters)
	}
	if _, ok := manifest.ProbeResults["probe-baseline-modeA.jsonl"]; !ok {
		t.Fatalf("manifest probe results wrong: %+v", manifest.ProbeResults)
	}
	if _, ok := manifest.ProbeResults["baseline-modeA.jsonl"]; ok {
		t.Fatal("manifest still conflates baseline input with probe result")
	}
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

func sameMultiset(left, right []string) bool {
	if len(left) != len(right) {
		return false
	}
	counts := make(map[string]int, len(left))
	for _, value := range left {
		counts[value]++
	}
	for _, value := range right {
		counts[value]--
		if counts[value] < 0 {
			return false
		}
	}
	return true
}
