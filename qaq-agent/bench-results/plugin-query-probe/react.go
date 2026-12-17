package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"time"

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/llm"
)

const (
	maxPlannerCalls = 5
	maxQueryCalls   = 4
	reactTimeLimit  = 120 * time.Second
)

type plannerClient interface {
	ChatWithRetry(context.Context, []llm.Message) (llm.Result, error)
}

type plannerDecision struct {
	Tool           string          `json:"tool"`
	Arguments      json.RawMessage `json:"arguments"`
	Reason         string          `json:"reason"`
	CoveredAspects []string        `json:"covered_aspects"`
}

type plannerEvidenceSummary struct {
	SourceRef  string `json:"source_ref"`
	Status     string `json:"status"`
	SourceType string `json:"source_type"`
	ProjectID  string `json:"project_id"`
	Section    string `json:"section"`
	Text       string `json:"text"`
}

type plannerRemainingBudget struct {
	PlannerCallsRemaining int   `json:"planner_calls_remaining"`
	QueriesRemaining      int   `json:"queries_remaining"`
	EvidenceRemaining     int   `json:"evidence_remaining"`
	LoopTimeRemainingMS   int64 `json:"loop_time_remaining_ms"`
}

type queryTrace struct {
	Query              string   `json:"query"`
	ProjectID          string   `json:"project_id,omitempty"`
	K                  int      `json:"k"`
	Reason             string   `json:"reason"`
	Status             string   `json:"status"`
	RetrievalCount     int      `json:"retrieval_count"`
	QualifiedCount     int      `json:"qualified_count"`
	AddedRefs          []string `json:"added_refs"`
	ScopeViolationRefs []string `json:"scope_violation_refs,omitempty"`
	LatencyMS          int64    `json:"latency_ms"`
}

type reactOutcome struct {
	Evidence            []probeEvidence
	EvidenceRefs        []string
	FollowupQueries     []queryTrace
	PlannerTokens       bench.TokenUsage
	PlannerLatencyMS    int64
	LoopLatencyMS       int64
	PlannerCalls        int
	QueryCount          int
	ToolCalls           int
	EvidenceCount       int
	ExitReason          string
	PlannerFinishReason string
	RemainingGaps       []string
	CoveredAspects      []string
	EarlyExit           bool
	BudgetExhausted     bool
	ExhaustedBudget     string
	NoNewEvidenceStops  int
	QueryDrift          bool
	ScopeViolationRefs  []string
	PlannerError        string
	LoopError           string
	RawPoolSize         int
	QualifiedPoolSize   int
	PlannerPromptSHA256 string
}

type pluginProbeResult struct {
	SchemaVersion        string            `json:"schema_version"`
	Mode                 string            `json:"mode"`
	QID                  string            `json:"qid"`
	Question             string            `json:"question"`
	BaselineAnswer       string            `json:"baseline_answer"`
	BaselineJudgeV3      *bench.JudgeV3Out `json:"baseline_judge_v3,omitempty"`
	BaselineCitations    []bench.Citation  `json:"baseline_citations"`
	BaselineGTInEvidence int               `json:"baseline_gt_in_evidence"`
	BaselineGTDocsTotal  int               `json:"baseline_gt_docs_total"`
	BaselineTokens       bench.TokenUsage  `json:"baseline_tokens"`
	BaselineLatencyMS    int64             `json:"baseline_latency_ms"`
	Answer               string            `json:"answer"`
	JudgeV3              *bench.JudgeV3Out `json:"judge_v3,omitempty"`
	EvidenceRefs         []string          `json:"evidence_refs"`
	Citations            []bench.Citation  `json:"citations"`
	Tokens               bench.TokenUsage  `json:"tokens"`
	PlannerTokens        bench.TokenUsage  `json:"planner_tokens"`
	LatencyMS            int64             `json:"latency_ms"`
	PlannerLatencyMS     int64             `json:"planner_latency_ms"`
	LoopLatencyMS        int64             `json:"loop_latency_ms"`
	JudgeLatencyMS       int64             `json:"judge_latency_ms"`
	PlannerCalls         int               `json:"planner_calls"`
	QueryCount           int               `json:"query_count"`
	ToolCalls            int               `json:"tool_calls"`
	EvidenceCount        int               `json:"evidence_count"`
	RawPoolSize          int               `json:"raw_pool_size"`
	QualifiedPoolSize    int               `json:"qualified_pool_size"`
	ExitReason           string            `json:"exit_reason"`
	PlannerFinishReason  string            `json:"planner_finish_reason,omitempty"`
	RemainingGaps        []string          `json:"remaining_gaps"`
	CoveredAspects       []string          `json:"covered_aspects"`
	EarlyExit            bool              `json:"early_exit"`
	BudgetExhausted      bool              `json:"budget_exhausted"`
	ExhaustedBudget      string            `json:"exhausted_budget,omitempty"`
	NoNewEvidenceStops   int               `json:"no_new_evidence_stops"`
	QueryDrift           bool              `json:"query_drift"`
	ScopeViolationRefs   []string          `json:"scope_violation_refs"`
	PlannerError         string            `json:"planner_error,omitempty"`
	LoopError            string            `json:"loop_error,omitempty"`
	FollowupQueries      []queryTrace      `json:"followup_queries"`
	GTDocsTotal          int               `json:"gt_docs_total"`
	GTInEvidence         int               `json:"gt_in_evidence"`
	GTAvgPosition        float64           `json:"gt_avg_position"`
	GTFirstCount         int               `json:"gt_first_count"`
	GTPositions          map[string]int    `json:"gt_positions"`
	PromptSHA256         string            `json:"prompt_sha256"`
	PlannerPromptSHA256  string            `json:"planner_prompt_sha256"`
	FinishReason         string            `json:"finish_reason"`
	SawDone              bool              `json:"saw_done"`
	CloseReason          string            `json:"close_reason"`
	ContentChars         int               `json:"content_chars"`
	ReasoningChars       int               `json:"reasoning_chars"`
	Error                string            `json:"error,omitempty"`
	RunAt                string            `json:"run_at"`
}

const plannerSystemPrompt = `你是检索规划器，不是答题助手。只输出一个 JSON 对象，不要 Markdown，不要写最终答案。
你可以调用一个函数：
query：{"tool":"query","arguments":{"query":"...","project_id":"...","k":20},"reason":"..."}
finish：{"tool":"finish","reason":"...","covered_aspects":["..."]}
query 的 query 必须非空；scoped 模式必须提供 allowed_project_ids 中的 project_id。k 范围 1-50。
只基于当前证据摘要判断覆盖缺口，并围绕原问题补检索。必须绑定原项目与 scope，不得跨项目漂移。
覆盖足够时输出 finish；不要尝试回答问题。`

func assemblePlannerPrompt(q bench.Question, mode string, evidence []probeEvidence, projects map[string]string, tools []ToolDefinition, remainingPlannerCalls, remainingQueries, remainingEvidence int, timeRemaining time.Duration) (string, string, error) {
	projectID, projectName, scope, err := probePromptLabels(q, mode, projects)
	if err != nil {
		return "", "", err
	}
	summaries := make([]plannerEvidenceSummary, 0, len(evidence))
	for _, ev := range evidence {
		summaries = append(summaries, plannerEvidenceSummary{
			SourceRef: ev.SourceRef, Status: ev.Status, SourceType: ev.SourceType,
			ProjectID: ev.ProjectID, Section: ev.Section, Text: truncateRunes(ev.Text, plannerEvidenceLen),
		})
	}
	remaining := plannerRemainingBudget{
		PlannerCallsRemaining: remainingPlannerCalls,
		QueriesRemaining:      remainingQueries,
		EvidenceRemaining:     remainingEvidence,
		LoopTimeRemainingMS:   timeRemaining.Milliseconds(),
	}
	if remaining.LoopTimeRemainingMS < 0 {
		remaining.LoopTimeRemainingMS = 0
	}
	user := fmt.Sprintf(`[原始问题]
%s

[项目与范围]
project_id=%s
project_name=%s
scope=%s
allowed_project_ids=%s

[可用函数]
%s

[当前证据摘要]
%s

[剩余预算]
%s`, q.Question, projectID, projectName, scope, marshalPromptJSON(q.Domains()), marshalPromptJSON(tools), marshalPromptJSON(summaries), marshalPromptJSON(remaining))
	return plannerSystemPrompt, user, nil
}

func parsePlannerDecision(content string) (plannerDecision, error) {
	var raw map[string]json.RawMessage
	if err := json.Unmarshal([]byte(strings.TrimSpace(content)), &raw); err != nil {
		return plannerDecision{}, fmt.Errorf("invalid JSON: %w", err)
	}
	var decision plannerDecision
	if err := json.Unmarshal([]byte(strings.TrimSpace(content)), &decision); err != nil {
		return plannerDecision{}, fmt.Errorf("invalid planner contract: %w", err)
	}
	decision.Tool = strings.TrimSpace(decision.Tool)
	decision.Reason = strings.TrimSpace(decision.Reason)
	switch decision.Tool {
	case "query":
		if len(decision.Arguments) == 0 || string(decision.Arguments) == "null" {
			return plannerDecision{}, fmt.Errorf("query requires arguments object")
		}
		var args queryArguments
		if err := json.Unmarshal(decision.Arguments, &args); err != nil {
			return plannerDecision{}, fmt.Errorf("query arguments must be an object: %w", err)
		}
		if strings.TrimSpace(args.Query) == "" || strings.TrimSpace(decision.Reason) == "" {
			return plannerDecision{}, fmt.Errorf("query requires non-empty query and reason")
		}
	case "finish":
		if decision.Reason == "" {
			return plannerDecision{}, fmt.Errorf("finish requires non-empty reason")
		}
		rawAspects, ok := raw["covered_aspects"]
		if !ok || string(rawAspects) == "null" {
			return plannerDecision{}, fmt.Errorf("finish requires covered_aspects array")
		}
		if err := json.Unmarshal(rawAspects, &decision.CoveredAspects); err != nil {
			return plannerDecision{}, fmt.Errorf("covered_aspects must be an array: %w", err)
		}
		for i := range decision.CoveredAspects {
			decision.CoveredAspects[i] = strings.TrimSpace(decision.CoveredAspects[i])
		}
	default:
		return plannerDecision{}, fmt.Errorf("unknown tool %q", decision.Tool)
	}
	return decision, nil
}

func normalizeQuery(query string) string {
	return strings.ToLower(strings.Join(strings.Fields(query), " "))
}

func runPluginReact(ctx context.Context, q bench.Question, mode string, plugin Plugin, planner plannerClient, projects map[string]string, cfg *config.Config) reactOutcome {
	out := reactOutcome{FollowupQueries: []queryTrace{}, RemainingGaps: []string{}, CoveredAspects: []string{}, ScopeViolationRefs: []string{}}
	pool := &candidatePool{ByRef: make(map[string]probeEvidence)}
	started := time.Now()
	deadline := started.Add(reactTimeLimit)
	loopCtx, cancel := context.WithDeadline(ctx, deadline)
	defer cancel()
	seenQueries := make(map[string]bool)
	noNewEvidenceStops := 0

	finish := func(reason, exit string, gaps []string) {
		out.PlannerFinishReason = reason
		out.ExitReason = exit
		out.RemainingGaps = append([]string(nil), gaps...)
		out.EarlyExit = exit == "planner_finish" || exit == "no_new_evidence"
	}
	exhaust := func(name string) {
		out.ExitReason = "budget_exhausted"
		out.BudgetExhausted = true
		out.ExhaustedBudget = name
		out.RemainingGaps = []string{name}
	}

	for out.PlannerCalls < maxPlannerCalls {
		if time.Now().After(deadline) {
			exhaust("time_budget")
			break
		}
		if len(pool.Ordered) >= maxEvidence {
			exhaust("evidence_budget")
			break
		}
		evidenceForPlanner := plannerEvidence(pool, q, cfg)
		system, user, err := assemblePlannerPrompt(q, mode, evidenceForPlanner, projects, plugin.Tools(), maxPlannerCalls-out.PlannerCalls, maxQueryCalls-out.QueryCount, maxEvidence-len(pool.Ordered), time.Until(deadline))
		if err != nil {
			out.PlannerError = err.Error()
			finish(err.Error(), "planner_prompt_error", []string{err.Error()})
			break
		}
		out.PlannerPromptSHA256 = bench.SHA256Bytes([]byte(system + "\n" + user))
		callStarted := time.Now()
		generated, plannerErr := planner.ChatWithRetry(loopCtx, []llm.Message{{Role: "system", Content: system}, {Role: "user", Content: user}})
		callLatency := time.Since(callStarted).Milliseconds()
		out.PlannerCalls++
		out.PlannerLatencyMS += callLatency
		out.PlannerTokens.Prompt += generated.PromptTokens
		out.PlannerTokens.Completion += generated.CompletionTokens
		out.PlannerTokens.Total += generated.TotalTokens
		out.PlannerTokens.Cached += generated.CachedTokens
		if plannerErr != nil {
			if loopCtx.Err() != nil || time.Now().After(deadline) {
				exhaust("time_budget")
				break
			}
			out.PlannerError = plannerErr.Error()
			finish(plannerErr.Error(), "planner_error", []string{plannerErr.Error()})
			break
		}
		if llm.IncompleteCloseReason(generated.CloseReason) {
			out.PlannerError = fmt.Sprintf("llm: incomplete SSE (close_reason=%s)", generated.CloseReason)
			finish(out.PlannerError, "planner_error", []string{out.PlannerError})
			break
		}
		if generated.FinishReason == "length" {
			exhaust("planner_tokens")
			break
		}
		if strings.TrimSpace(generated.Content) == "" {
			out.PlannerError = "llm: empty planner output"
			finish(out.PlannerError, "planner_error", []string{out.PlannerError})
			break
		}
		decision, parseErr := parsePlannerDecision(generated.Content)
		if parseErr != nil {
			out.PlannerError = parseErr.Error()
			finish(parseErr.Error(), "planner_parse_error", []string{parseErr.Error()})
			break
		}
		if decision.Tool == "finish" {
			if out.QueryCount == 0 {
				out.PlannerError = "planner attempted finish before any query"
				finish(out.PlannerError, "planner_finish_without_query", []string{out.PlannerError})
				break
			}
			out.CoveredAspects = append([]string(nil), decision.CoveredAspects...)
			finish(decision.Reason, "planner_finish", []string{decision.Reason})
			break
		}

		var args queryArguments
		if err := json.Unmarshal(decision.Arguments, &args); err != nil {
			out.PlannerError = err.Error()
			finish(err.Error(), "planner_parse_error", []string{err.Error()})
			break
		}
		args.Query = strings.TrimSpace(args.Query)
		args.ProjectID = strings.TrimSpace(args.ProjectID)
		if args.K <= 0 {
			args.K = candidateK
		}
		if args.K > 50 {
			args.K = 50
		}
		if out.QueryCount >= maxQueryCalls {
			out.FollowupQueries = append(out.FollowupQueries, queryTrace{Query: args.Query, ProjectID: args.ProjectID, K: args.K, Reason: decision.Reason, Status: "budget_exhausted", AddedRefs: []string{}, ScopeViolationRefs: []string{}})
			exhaust("query_budget")
			break
		}
		trace := queryTrace{Query: args.Query, ProjectID: args.ProjectID, K: args.K, Reason: decision.Reason, AddedRefs: []string{}, ScopeViolationRefs: []string{}}
		duplicateKey := args.ProjectID + "\x1f" + normalizeQuery(args.Query)
		if seenQueries[duplicateKey] {
			trace.Status = "duplicate_query"
			out.FollowupQueries = append(out.FollowupQueries, trace)
			finish("duplicate_query", "duplicate_query", []string{"duplicate_query"})
			break
		}
		seenQueries[duplicateKey] = true
		out.QueryCount++
		out.ToolCalls++
		queryStarted := time.Now()
		result, invokeErr := plugin.Invoke(loopCtx, "query", decision.Arguments)
		trace.LatencyMS = time.Since(queryStarted).Milliseconds()
		if invokeErr != nil {
			if errors.Is(invokeErr, errQueryDrift) {
				trace.Status = "cross_project_drift"
				out.QueryDrift = true
				out.FollowupQueries = append(out.FollowupQueries, trace)
				finish(invokeErr.Error(), "cross_project_drift", []string{invokeErr.Error()})
				break
			}
			trace.Status = "query_error"
			out.FollowupQueries = append(out.FollowupQueries, trace)
			out.LoopError = invokeErr.Error()
			finish(invokeErr.Error(), "query_error", []string{invokeErr.Error()})
			break
		}
		trace.RetrievalCount = len(result.Hits)
		out.RawPoolSize += len(result.Hits)
		allowedHits, scopeViolations := filterHitsToScope(result.Hits, q)
		trace.ScopeViolationRefs = scopeViolations
		out.ScopeViolationRefs = uniqueStrings(append(out.ScopeViolationRefs, scopeViolations...))
		if len(result.Hits) > 0 && len(allowedHits) == 0 && len(scopeViolations) > 0 {
			trace.Status = "cross_project_drift"
			out.QueryDrift = true
			out.FollowupQueries = append(out.FollowupQueries, trace)
			finish("cross_project_drift", "cross_project_drift", []string{"cross_project_drift"})
			break
		}
		incoming, poolErr := buildCandidatePool(allowedHits, cfg)
		if poolErr != nil {
			trace.Status = "candidate_pool_error"
			out.FollowupQueries = append(out.FollowupQueries, trace)
			out.LoopError = poolErr.Error()
			finish(poolErr.Error(), "candidate_pool_error", []string{poolErr.Error()})
			break
		}
		scoreCandidatePool(incoming, q, cfg)
		trace.QualifiedCount = incoming.QualifiedPoolSize
		out.QualifiedPoolSize += incoming.QualifiedPoolSize
		pool.RawPoolSize += len(result.Hits)
		pool.QualifiedPoolSize += incoming.QualifiedPoolSize
		for _, ev := range incoming.Ordered {
			if _, exists := pool.ByRef[ev.SourceRef]; exists {
				continue
			}
			pool.ByRef[ev.SourceRef] = ev
			pool.Ordered = append(pool.Ordered, ev)
			trace.AddedRefs = append(trace.AddedRefs, ev.SourceRef)
		}
		if len(trace.AddedRefs) == 0 {
			trace.Status = "no_new_evidence"
			noNewEvidenceStops++
			out.NoNewEvidenceStops = noNewEvidenceStops
			out.FollowupQueries = append(out.FollowupQueries, trace)
			if noNewEvidenceStops >= 2 {
				finish("no_new_evidence", "no_new_evidence", []string{"no_new_evidence"})
				break
			}
			continue
		}
		trace.Status = "added_evidence"
		out.FollowupQueries = append(out.FollowupQueries, trace)
	}

	if out.ExitReason == "" {
		if out.PlannerCalls >= maxPlannerCalls {
			exhaust("planner_calls")
		} else if out.QueryCount >= maxQueryCalls {
			exhaust("query_budget")
		} else if len(pool.Ordered) >= maxEvidence {
			exhaust("evidence_budget")
		} else {
			exhaust("time_budget")
		}
	}
	out.LoopLatencyMS = time.Since(started).Milliseconds()
	out.Evidence = finalizeEvidence(pool, maxEvidence, q, cfg)
	out.EvidenceRefs = evidenceRefs(out.Evidence)
	out.EvidenceCount = len(out.Evidence)
	out.RawPoolSize = pool.RawPoolSize
	out.QualifiedPoolSize = pool.QualifiedPoolSize
	finalRefs := make(map[string]bool, len(out.EvidenceRefs))
	for _, ref := range out.EvidenceRefs {
		finalRefs[ref] = true
	}
	for i := range out.FollowupQueries {
		kept := out.FollowupQueries[i].AddedRefs[:0]
		for _, ref := range out.FollowupQueries[i].AddedRefs {
			if finalRefs[ref] {
				kept = append(kept, ref)
			}
		}
		out.FollowupQueries[i].AddedRefs = kept
	}
	return out
}

func marshalPromptJSON(value any) string {
	data, err := json.Marshal(value)
	if err != nil {
		return "[]"
	}
	return string(data)
}
