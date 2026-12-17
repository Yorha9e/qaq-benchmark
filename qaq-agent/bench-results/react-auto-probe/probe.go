package main

import (
	"context"
	"encoding/json"
	"fmt"
	"sort"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/credit"
	"github.com/Yorha9e/qaq-agent/internal/model"
	"github.com/Yorha9e/qaq-agent/internal/prompt"
	"github.com/Yorha9e/qaq-agent/internal/signals"
)

const (
	probeSchemaVersion = "react-auto-probe-result-v1"
	candidateK         = 20
	initialTopK        = 6
	maxRounds          = 2
	maxFollowupQueries = 4
	reactLoopTimeLimit = 120 * time.Second
	maxEvidenceFixed   = 12
	maxEvidenceAuto    = 16
	plannerEvidenceLen = 1200
)

var probeArms = []string{"baseline", "react_fixed", "react_auto"}

type probeEvidence struct {
	SourceRef       string
	Path            string
	Section         string
	BlockIdx        int
	Status          string
	SourceType      string
	Text            string
	ProjectID       string
	Scope           string
	AnchorState     string
	Alias           bool
	Conflict        bool
	Version         int
	Fuse            float64
	BaselineFuseRaw float64
	NormSim         float64
	Credit          float64
	Sim             float64
	RRF             float64
	RetrievalOrder  int
	ScoreAvailable  bool
	Initial         bool
}

type candidatePool struct {
	ByRef             map[string]probeEvidence
	FirstByDoc        map[string]probeEvidence
	Ordered           []probeEvidence
	RawPoolSize       int
	QualifiedPoolSize int
}

type evidenceScore struct {
	SourceRef       string  `json:"source_ref"`
	RawSim          float64 `json:"raw_sim"`
	Credit          float64 `json:"credit"`
	BaselineFuseRaw float64 `json:"baseline_fuse_raw,omitempty"`
	NormSim         float64 `json:"norm_sim"`
	Fuse            float64 `json:"fuse"`
	ScoreAvailable  bool    `json:"score_available"`
}

type queryTrace struct {
	Query              string   `json:"query"`
	NormalizedQuery    string   `json:"normalized_query"`
	Reason             string   `json:"reason"`
	Status             string   `json:"status"`
	RetrievalCount     int      `json:"retrieval_count"`
	QualifiedCount     int      `json:"qualified_count"`
	AddedRefs          []string `json:"added_refs"`
	ScopeViolationRefs []string `json:"scope_violation_refs,omitempty"`
	DriftProjects      []string `json:"drift_projects,omitempty"`
	LatencyMS          int64    `json:"latency_ms"`
}

type probeResult struct {
	SchemaVersion             string            `json:"schema_version"`
	Arm                       string            `json:"arm"`
	Mode                      string            `json:"mode"`
	QID                       string            `json:"qid"`
	Baseline                  string            `json:"baseline"`
	ClaimsMode                string            `json:"claims_mode"`
	PromptVersion             string            `json:"prompt_version"`
	L4Format                  string            `json:"l4_format"`
	Action                    string            `json:"action"`
	Answer                    string            `json:"answer"`
	EvidenceRefs              []string          `json:"evidence_refs"`
	InitialEvidenceRefs       []string          `json:"initial_evidence_refs"`
	AddedEvidenceRefs         []string          `json:"added_evidence_refs"`
	Citations                 []bench.Citation  `json:"citations"`
	Tokens                    bench.TokenUsage  `json:"tokens"`
	LatencyMS                 int64             `json:"latency_ms"`
	GeneratorTokens           bench.TokenUsage  `json:"generator_tokens"`
	GeneratorLatencyMS        int64             `json:"generator_latency_ms"`
	InitialRetrievalLatencyMS int64             `json:"initial_retrieval_latency_ms"`
	JudgeLatencyMS            int64             `json:"judge_latency_ms"`
	PlannerTokens             bench.TokenUsage  `json:"planner_tokens"`
	PlannerLatencyMS          int64             `json:"planner_latency_ms"`
	LoopLatencyMS             int64             `json:"loop_latency_ms"`
	ToolCalls                 int               `json:"tool_calls"`
	PlannerCalls              int               `json:"planner_calls"`
	Rounds                    int               `json:"rounds"`
	ActualRetrievalRounds     int               `json:"actual_retrieval_rounds"`
	QueryCount                int               `json:"query_count"`
	EvidenceCount             int               `json:"evidence_count"`
	ExitReason                string            `json:"exit_reason"`
	RemainingGaps             []string          `json:"remaining_gaps"`
	CoveredAspects            []string          `json:"covered_aspects"`
	PlannerFinishReason       string            `json:"planner_finish_reason,omitempty"`
	EarlyExit                 bool              `json:"early_exit"`
	BudgetExhausted           bool              `json:"budget_exhausted"`
	ExhaustedBudget           string            `json:"exhausted_budget,omitempty"`
	NoNewEvidenceStop         bool              `json:"no_new_evidence_stop"`
	QueryDrift                bool              `json:"query_drift"`
	DriftProjects             []string          `json:"drift_projects"`
	ScopeViolationRefs        []string          `json:"scope_violation_refs"`
	DriftGuardAvailable       bool              `json:"drift_guard_available"`
	DriftDetector             string            `json:"drift_detector"`
	FollowupQueries           []queryTrace      `json:"followup_queries"`
	RawPoolSize               int               `json:"raw_pool_size"`
	QualifiedPoolSize         int               `json:"qualified_pool_size"`
	FollowupRawPoolSize       int               `json:"followup_raw_pool_size"`
	FollowupQualifiedPoolSize int               `json:"followup_qualified_pool_size"`
	EvidenceSelectionStrategy string            `json:"evidence_selection_strategy"`
	EvidenceScores            []evidenceScore   `json:"evidence_scores"`
	OrderPolicy               string            `json:"order_policy"`
	InitialEvidenceReplicated bool              `json:"initial_evidence_replicated"`
	InitialRetrievalError     string            `json:"initial_retrieval_error,omitempty"`
	InitialEvidenceError      string            `json:"initial_evidence_error,omitempty"`
	GTDocsTotal               int               `json:"gt_docs_total"`
	GTInEvidence              int               `json:"gt_in_evidence"`
	GTAvgPosition             float64           `json:"gt_avg_position"`
	GTFirstCount              int               `json:"gt_first_count"`
	GTPositions               map[string]int    `json:"gt_positions"`
	PromptSHA256              string            `json:"prompt_sha256"`
	Judge                     *bench.JudgeOut   `json:"judge,omitempty"`
	JudgeV3                   *bench.JudgeV3Out `json:"judge_v3"`
	PlannerError              string            `json:"planner_error,omitempty"`
	LoopError                 string            `json:"loop_error,omitempty"`
	FinishReason              string            `json:"finish_reason"`
	SawDone                   bool              `json:"saw_done"`
	CloseReason               string            `json:"close_reason"`
	ContentChars              int               `json:"content_chars"`
	ReasoningChars            int               `json:"reasoning_chars"`
	Error                     string            `json:"error,omitempty"`
	RunAt                     string            `json:"run_at"`
}

type reactBudget struct {
	MaxRounds          int
	MaxFollowupQueries int
	MaxEvidence        int
	PlannerMaxTokens   int
	LoopTimeLimit      time.Duration
}

func defaultReactBudget(arm string) reactBudget {
	maxEvidence := maxEvidenceAuto
	if arm == "react_fixed" {
		maxEvidence = maxEvidenceFixed
	}
	return reactBudget{
		MaxRounds: maxRounds, MaxFollowupQueries: maxFollowupQueries,
		MaxEvidence: maxEvidence, PlannerMaxTokens: config.DefaultLLMMaxTokens,
		LoopTimeLimit: reactLoopTimeLimit,
	}
}

func normalizeDocPath(ref string) string {
	if i := strings.IndexByte(ref, '#'); i >= 0 {
		ref = ref[:i]
	}
	return strings.ReplaceAll(strings.TrimSpace(ref), "\\", "/")
}

func uniqueGTDocs(q bench.Question) []string {
	out := make([]string, 0, len(q.ExpectRefs))
	seen := make(map[string]bool, len(q.ExpectRefs))
	for _, ref := range q.ExpectRefs {
		path := normalizeDocPath(ref)
		if path == "" || seen[path] {
			continue
		}
		seen[path] = true
		out = append(out, path)
	}
	return out
}

func retrieveCandidates(ctx context.Context, tools retrieveClient, q bench.Question, mode string) ([]model.Hit, error) {
	hits, _, err := retrieveCandidatesQuery(ctx, tools, q, mode, q.Question, false)
	return hits, err
}

func retrieveCandidatesQuery(ctx context.Context, tools retrieveClient, q bench.Question, mode, query string, enforceScope bool) ([]model.Hit, []string, error) {
	var hits []model.Hit
	switch mode {
	case "A":
		res, err := tools.Retrieve(ctx, model.RetrieveRequest{Query: query, K: candidateK})
		if err != nil {
			return nil, nil, fmt.Errorf("mode A retrieve %s: %w", q.ID, err)
		}
		hits = res.Resp.Hits
	case "B":
		domains := q.Domains()
		if len(domains) == 0 {
			return nil, nil, fmt.Errorf("mode B %s has no project_domain", q.ID)
		}
		merged := make([]model.Hit, 0, len(domains)*candidateK)
		seen := make(map[string]bool)
		for _, domain := range domains {
			res, err := tools.Retrieve(ctx, model.RetrieveRequest{
				Query: query, Filter: model.BuildFilter(domain, ""), K: candidateK,
			})
			if err != nil {
				return nil, nil, fmt.Errorf("mode B retrieve %s domain %s: %w", q.ID, domain, err)
			}
			for _, hit := range res.Resp.Hits {
				ref := strings.TrimSpace(hit.Meta.SourceRef)
				if ref == "" {
					return nil, nil, fmt.Errorf("mode B %s domain %s returned empty source_ref", q.ID, domain)
				}
				if seen[ref] {
					continue
				}
				seen[ref] = true
				merged = append(merged, hit)
			}
		}
		hits = merged
	default:
		return nil, nil, fmt.Errorf("unknown mode %q", mode)
	}
	if !enforceScope {
		return hits, nil, nil
	}
	allowed, violations, driftProjects := filterFollowupHits(hits, q, mode)
	if len(hits) > 0 && len(allowed) == 0 && len(violations) > 0 && len(driftProjects) > 0 {
		return nil, violations, &crossProjectDriftError{Projects: driftProjects}
	}
	return allowed, violations, nil
}

func filterFollowupHits(hits []model.Hit, q bench.Question, mode string) (allowed []model.Hit, violations, driftProjects []string) {
	allowed = make([]model.Hit, 0, len(hits))
	violations = make([]string, 0)
	driftProjects = make([]string, 0)
	for _, hit := range hits {
		if followupHitInScope(hit, q, mode) {
			allowed = append(allowed, hit)
			continue
		}
		ref := strings.TrimSpace(hit.Meta.SourceRef)
		if ref != "" {
			violations = append(violations, ref)
		}
		if projectID := strings.TrimSpace(hit.Meta.ProjectID); projectID != "" {
			driftProjects = append(driftProjects, projectID)
		}
	}
	return allowed, uniqueStrings(violations), uniqueStrings(driftProjects)
}

func followupHitInScope(hit model.Hit, q bench.Question, mode string) bool {
	projectID := strings.TrimSpace(hit.Meta.ProjectID)
	scope := strings.TrimSpace(hit.Meta.Scope)
	if projectID == "" || projectID == "global" || scope == model.ScopeGlobal {
		return true
	}
	if mode == "A" {
		domains := q.Domains()
		if len(domains) == 0 {
			return true
		}
		for _, domain := range domains {
			if projectID == strings.TrimSpace(domain) {
				return true
			}
		}
		return false
	}
	for _, domain := range q.Domains() {
		if projectID == strings.TrimSpace(domain) {
			return true
		}
	}
	return false
}

type crossProjectDriftError struct {
	Projects []string
}

func (e *crossProjectDriftError) Error() string {
	return "cross_project_drift: " + strings.Join(e.Projects, ",")
}

func evidenceFromHit(hit model.Hit, order int) (probeEvidence, error) {
	ref := strings.TrimSpace(hit.Meta.SourceRef)
	parsed, err := bench.ParseSourceRef(ref)
	if err != nil {
		return probeEvidence{}, fmt.Errorf("parse candidate source_ref %q: %w", ref, err)
	}
	if parsed.String() != ref {
		return probeEvidence{}, fmt.Errorf("non-canonical candidate source_ref %q", ref)
	}
	return probeEvidence{
		SourceRef: ref, Path: parsed.Path, Section: parsed.Section, BlockIdx: parsed.BlockIdx,
		Status: hit.Meta.Status, SourceType: hit.Meta.SourceType, Text: hit.Text,
		ProjectID: hit.Meta.ProjectID, Scope: hit.Meta.Scope, AnchorState: hit.Meta.AnchorState, Alias: hit.Meta.Alias, Conflict: hit.Meta.Conflict,
		Version: hit.Meta.Version, Sim: hit.Sim, RRF: hit.Meta.RRF, RetrievalOrder: order,
	}, nil
}

func buildCandidatePool(hits []model.Hit, cfg *config.Config) (*candidatePool, error) {
	if cfg == nil {
		return nil, fmt.Errorf("candidate pool config is nil")
	}
	mode, err := signals.ParseQualMode(cfg.Bench.QualificationMode)
	if err != nil {
		return nil, err
	}
	pool := &candidatePool{
		ByRef: make(map[string]probeEvidence), FirstByDoc: make(map[string]probeEvidence),
		Ordered: make([]probeEvidence, 0, len(hits)), RawPoolSize: len(hits),
	}
	for _, hit := range hits {
		if hit.Meta.Status == model.StatusDeprecated || hit.Meta.AnchorState == model.AnchorUnresolved {
			continue
		}
		if !signals.QualifiedFor(hit, cfg.Retrieval.MinSim, mode) {
			continue
		}
		ev, err := evidenceFromHit(hit, len(pool.Ordered))
		if err != nil {
			return nil, err
		}
		if _, exists := pool.ByRef[ev.SourceRef]; exists {
			continue
		}
		pool.ByRef[ev.SourceRef] = ev
		pool.Ordered = append(pool.Ordered, ev)
		pool.QualifiedPoolSize++
		doc := normalizeDocPath(ev.SourceRef)
		if _, exists := pool.FirstByDoc[doc]; !exists {
			pool.FirstByDoc[doc] = ev
		}
	}
	return pool, nil
}

func scoreCandidatePool(pool *candidatePool, q bench.Question, cfg *config.Config) {
	if pool == nil || len(pool.Ordered) == 0 {
		return
	}
	sims := make([]float64, len(pool.Ordered))
	for i := range pool.Ordered {
		sims[i] = pool.Ordered[i].Sim
	}
	normalized := credit.NormalizeSims(sims)
	calc := credit.NewCalculator(cfg)
	domains := q.Domains()
	for i := range pool.Ordered {
		ev := &pool.Ordered[i]
		conflict := 0.0
		if ev.Conflict {
			conflict = 1
		}
		ev.Credit = calc.Evidence(credit.Signal{
			Fresh: signals.FreshFor(ev.Status), Auth: signals.AuthFor(ev.SourceType, ev.Alias),
			ScopeFit: signals.ScopeFitForProjects(ev.Scope, domains),
			Anchor:   signals.AnchorFor(anchorStateForEvidence(*ev)), Conflict: conflict,
		})
		ev.NormSim = normalized[i]
		ev.Fuse = calc.Fuse(normalized[i], ev.Credit)
		ev.ScoreAvailable = true
		pool.ByRef[ev.SourceRef] = *ev
		if current, ok := pool.FirstByDoc[normalizeDocPath(ev.SourceRef)]; !ok || current.RetrievalOrder > ev.RetrievalOrder {
			pool.FirstByDoc[normalizeDocPath(ev.SourceRef)] = *ev
		}
	}
}

func anchorStateForEvidence(ev probeEvidence) string {
	if ev.AnchorState == "" {
		return model.AnchorResolved
	}
	return ev.AnchorState
}

func baselineEvidence(baseline bench.Result, pool *candidatePool) ([]probeEvidence, error) {
	if len(baseline.EvidenceRefs) != initialTopK {
		return nil, fmt.Errorf("baseline %s has %d evidence refs, want top-%d", baseline.QID, len(baseline.EvidenceRefs), initialTopK)
	}
	if baseline.Signals == nil {
		return nil, fmt.Errorf("baseline %s missing signals.evidence", baseline.QID)
	}
	signalsByRef := make(map[string]bench.EvidenceSignal, len(baseline.Signals.Evidence))
	for _, signal := range baseline.Signals.Evidence {
		if _, exists := signalsByRef[signal.SourceRef]; exists {
			return nil, fmt.Errorf("baseline %s duplicate signal for %s", baseline.QID, signal.SourceRef)
		}
		signalsByRef[signal.SourceRef] = signal
	}
	out := make([]probeEvidence, 0, len(baseline.EvidenceRefs))
	for _, ref := range baseline.EvidenceRefs {
		ev, ok := pool.ByRef[ref]
		if !ok {
			return nil, fmt.Errorf("baseline %s ref %s not in qualified candidate pool (fail-closed)", baseline.QID, ref)
		}
		signal, ok := signalsByRef[ref]
		if !ok {
			return nil, fmt.Errorf("baseline %s ref %s missing selected fuse_raw", baseline.QID, ref)
		}
		if signal.FuseRaw <= 0 {
			return nil, fmt.Errorf("baseline %s ref %s has non-positive fuse_raw=%v (fail-closed)", baseline.QID, ref, signal.FuseRaw)
		}
		ev.Fuse = signal.FuseRaw
		ev.BaselineFuseRaw = signal.FuseRaw
		ev.Credit = signal.Credit
		ev.ScoreAvailable = true
		ev.Initial = true
		out = append(out, ev)
	}
	return out, nil
}

func evidenceRefs(evidence []probeEvidence) []string {
	refs := make([]string, 0, len(evidence))
	for _, ev := range evidence {
		refs = append(refs, ev.SourceRef)
	}
	return refs
}

func evidenceScores(evidence []probeEvidence) []evidenceScore {
	out := make([]evidenceScore, 0, len(evidence))
	for _, ev := range evidence {
		out = append(out, evidenceScore{
			SourceRef: ev.SourceRef, RawSim: ev.Sim, Credit: ev.Credit,
			BaselineFuseRaw: ev.BaselineFuseRaw, NormSim: ev.NormSim, Fuse: ev.Fuse,
			ScoreAvailable: ev.ScoreAvailable,
		})
	}
	return out
}

func sortNewEvidence(evidence []probeEvidence) []probeEvidence {
	out := append([]probeEvidence(nil), evidence...)
	sort.SliceStable(out, func(i, j int) bool {
		if out[i].Fuse != out[j].Fuse {
			return out[i].Fuse > out[j].Fuse
		}
		if out[i].Credit != out[j].Credit {
			return out[i].Credit > out[j].Credit
		}
		return out[i].RetrievalOrder < out[j].RetrievalOrder
	})
	return out
}

func mergeEvidence(initial, current, incoming []probeEvidence, maxEvidence int) (selected, added []probeEvidence) {
	selected = append([]probeEvidence(nil), current...)
	currentByRef := make(map[string]bool, len(current))
	for _, ev := range current {
		currentByRef[ev.SourceRef] = true
	}
	newCandidates := make([]probeEvidence, 0, len(incoming))
	for _, ev := range incoming {
		if currentByRef[ev.SourceRef] {
			continue
		}
		currentByRef[ev.SourceRef] = true
		newCandidates = append(newCandidates, ev)
	}
	newCandidates = sortNewEvidence(newCandidates)
	remaining := maxEvidence - len(selected)
	if remaining < 0 {
		remaining = 0
	}
	if len(newCandidates) > remaining {
		newCandidates = newCandidates[:remaining]
	}
	selected = append(selected, newCandidates...)
	initialRefs := make(map[string]bool, len(initial))
	for _, ev := range initial {
		initialRefs[ev.SourceRef] = true
	}
	for _, ev := range selected {
		if !initialRefs[ev.SourceRef] {
			added = append(added, ev)
		}
	}
	return selected, added
}

func finalizeEvidence(initial, evidence []probeEvidence, maxEvidence int, q bench.Question, cfg *config.Config) ([]probeEvidence, []string, string) {
	byRef := make(map[string]bool, len(initial))
	selected := make([]probeEvidence, 0, len(initial))
	for _, ev := range initial {
		if byRef[ev.SourceRef] {
			continue
		}
		byRef[ev.SourceRef] = true
		selected = append(selected, ev)
	}
	initialCount := len(selected)
	newEvidence := make([]probeEvidence, 0, len(evidence))
	for _, ev := range evidence {
		if byRef[ev.SourceRef] {
			continue
		}
		byRef[ev.SourceRef] = true
		newEvidence = append(newEvidence, ev)
	}
	newEvidence = sortNewEvidence(newEvidence)
	remaining := maxEvidence - initialCount
	if remaining < 0 {
		remaining = 0
	}
	if len(newEvidence) > remaining {
		newEvidence = newEvidence[:remaining]
	}
	selected = append(selected, newEvidence...)
	orderPolicy := "initial_then_followup_fallback"
	if rescoreEvidence(selected, q, cfg) {
		sort.SliceStable(selected, func(i, j int) bool {
			return selected[i].Fuse > selected[j].Fuse
		})
		orderPolicy = "unified_rescore_fuse_desc"
	}
	initialRefs := make(map[string]bool, len(initial))
	for _, ev := range initial {
		initialRefs[ev.SourceRef] = true
	}
	added := make([]string, 0, len(selected))
	for _, ev := range selected {
		if !initialRefs[ev.SourceRef] {
			added = append(added, ev.SourceRef)
		}
	}
	return selected, added, orderPolicy
}

func rescoreEvidence(evidence []probeEvidence, q bench.Question, cfg *config.Config) bool {
	if len(evidence) == 0 {
		return true
	}
	for _, ev := range evidence {
		if !ev.ScoreAvailable {
			return false
		}
	}
	sims := make([]float64, len(evidence))
	for i := range evidence {
		sims[i] = evidence[i].Sim
	}
	normalized := credit.NormalizeSims(sims)
	calc := credit.NewCalculator(cfg)
	for i := range evidence {
		evidence[i].NormSim = normalized[i]
		evidence[i].Fuse = calc.Fuse(normalized[i], evidence[i].Credit)
	}
	return true
}

func probePromptLabels(q bench.Question, mode string, projects map[string]string) (projectID, projectName, scope string, err error) {
	domains := q.Domains()
	switch mode {
	case "A":
		projectID = q.PrimaryDomain()
		if projectID == "" {
			projectName = "全域"
			scope = model.ScopeGlobal
		} else {
			projectName = projectID
			scope = model.ScopeProjPfx + projectID
		}
		return projectID, projectName, scope, nil
	case "B":
		if len(domains) == 0 {
			return "", "", "", fmt.Errorf("mode B %s has no project_domain", q.ID)
		}
		projectID = domains[0]
		scope = model.ScopeProjPfx + projectID
		if len(domains) == 1 {
			projectName = projects[projectID]
			if projectName == "" {
				projectName = projectID
			}
		} else {
			projectName = strings.Join(domains, "/")
		}
		return projectID, projectName, scope, nil
	default:
		return "", "", "", fmt.Errorf("unknown mode %q", mode)
	}
}

func assembleProbePrompt(q bench.Question, mode, action string, evidence []probeEvidence, projects map[string]string) (system, user, sha string, err error) {
	projectID, projectName, scope, err := probePromptLabels(q, mode, projects)
	if err != nil {
		return "", "", "", err
	}
	promptEvidence := make([]prompt.Evidence, 0, len(evidence))
	for i, ev := range evidence {
		promptEvidence = append(promptEvidence, prompt.Evidence{
			SourceRef: ev.SourceRef, Status: ev.Status, SourceType: ev.SourceType, Text: ev.Text,
			ProjectID: ev.ProjectID, Conflict: ev.Conflict, Fuse: ev.Fuse, OriginalIndex: i,
		})
	}
	system, user = prompt.AssembleGenWithVersionAndL4Format(
		prompt.VersionGen, prompt.L4FormatBaseline, projectName, projectID, scope,
		q.Question, action, promptEvidence, nil, 0,
	)
	if system == "" || user == "" {
		return "", "", "", fmt.Errorf("prompt assembly failed for %s mode %s", q.ID, mode)
	}
	return system, user, bench.SHA256Bytes([]byte(system + "\n" + user)), nil
}

func evidenceDocs(evidence []probeEvidence) []bench.EvidenceDoc {
	docs := make([]bench.EvidenceDoc, 0, len(evidence))
	for _, ev := range evidence {
		docs = append(docs, bench.EvidenceDoc{
			SourceRef: ev.SourceRef, Path: ev.Path, Section: ev.Section, BlockIdx: ev.BlockIdx,
			Text: ev.Text, Status: ev.Status, Version: ev.Version,
		})
	}
	return docs
}

func citationsFromAnswer(answer string, evidence []probeEvidence) []bench.Citation {
	citations := make([]bench.Citation, 0)
	seen := make(map[string]bool)
	scanned := prompt.StripUnusedLedger(answer)
	for i, ev := range evidence {
		numbered := strings.Contains(scanned, fmt.Sprintf("[%d]", i+1))
		literal := strings.Contains(scanned, ev.SourceRef)
		if seen[ev.SourceRef] || (!numbered && !literal) {
			continue
		}
		seen[ev.SourceRef] = true
		citations = append(citations, bench.Citation{
			SourceRef: ev.SourceRef, Domain: bench.DomainOf(ev.SourceRef), Resolve: "unverified",
		})
	}
	return citations
}

func applyGTStats(row *probeResult, q bench.Question, evidence []probeEvidence) {
	docs := uniqueGTDocs(q)
	gt := make(map[string]bool, len(docs))
	for _, doc := range docs {
		gt[doc] = true
	}
	row.GTDocsTotal = len(docs)
	row.GTPositions = make(map[string]int)
	positionSum := 0
	for i, ev := range evidence {
		path := normalizeDocPath(ev.SourceRef)
		if !gt[path] {
			continue
		}
		if _, exists := row.GTPositions[path]; exists {
			continue
		}
		row.GTPositions[path] = i + 1
		positionSum += i + 1
	}
	row.GTInEvidence = len(row.GTPositions)
	if row.GTInEvidence > 0 {
		row.GTAvgPosition = float64(positionSum) / float64(row.GTInEvidence)
	}
	if len(evidence) > 0 && gt[normalizeDocPath(evidence[0].SourceRef)] {
		row.GTFirstCount = 1
	}
}

func truncateRunes(value string, limit int) string {
	if limit <= 0 || utf8.RuneCountInString(value) <= limit {
		return value
	}
	runes := []rune(value)
	return string(runes[:limit]) + "…"
}

func uniqueStrings(values []string) []string {
	out := make([]string, 0, len(values))
	seen := make(map[string]bool, len(values))
	for _, value := range values {
		value = strings.TrimSpace(value)
		if value == "" || seen[value] {
			continue
		}
		seen[value] = true
		out = append(out, value)
	}
	sort.Strings(out)
	return out
}

func marshalPromptJSON(value any) string {
	data, err := json.Marshal(value)
	if err != nil {
		return "[]"
	}
	return string(data)
}
