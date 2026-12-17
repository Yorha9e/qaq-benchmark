package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"time"
	"unicode"

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/client"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/llm"
	"github.com/Yorha9e/qaq-agent/internal/model"
)

type plannerClient interface {
	ChatWithRetry(context.Context, []llm.Message) (llm.Result, error)
}

type retrieveClient interface {
	Retrieve(context.Context, model.RetrieveRequest) (client.RetrieveResult, error)
}

type plannerDecision struct {
	Tool           string   `json:"tool"`
	Query          string   `json:"query"`
	Reason         string   `json:"reason"`
	CoveredAspects []string `json:"covered_aspects"`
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
	Round                    int   `json:"round"`
	MaxRounds                int   `json:"max_rounds"`
	FollowupQueriesRemaining int   `json:"followup_queries_remaining"`
	EvidenceRemaining        int   `json:"evidence_remaining"`
	LoopTimeRemainingMS      int64 `json:"loop_time_remaining_ms"`
}

type reactOutcome struct {
	Evidence                  []probeEvidence
	InitialEvidenceRefs       []string
	AddedEvidenceRefs         []string
	FollowupQueries           []queryTrace
	PlannerTokens             bench.TokenUsage
	PlannerLatencyMS          int64
	LoopLatencyMS             int64
	ToolCalls                 int
	PlannerCalls              int
	Rounds                    int
	ActualRetrievalRounds     int
	QueryCount                int
	EvidenceCount             int
	ExitReason                string
	RemainingGaps             []string
	CoveredAspects            []string
	PlannerFinishReason       string
	EarlyExit                 bool
	BudgetExhausted           bool
	ExhaustedBudget           string
	NoNewEvidenceStop         bool
	QueryDrift                bool
	DriftProjects             []string
	ScopeViolationRefs        []string
	DriftGuardAvailable       bool
	DriftDetector             string
	RawPoolSize               int
	QualifiedPoolSize         int
	FollowupRawPoolSize       int
	FollowupQualifiedPoolSize int
	EvidenceSelectionStrategy string
	OrderPolicy               string
	PlannerError              string
	LoopError                 string
}

const plannerSystemPrompt = `你是检索规划器，不是答题助手。只输出一个 JSON 对象，不要 Markdown，不要写最终答案。
tool 只能是 "search" 或 "finish"。
search 格式：{"tool":"search","query":"...","reason":"..."}
finish 格式：{"tool":"finish","reason":"...","covered_aspects":["..."]}
search 的 query/reason 必须非空；finish 的 reason 必须非空且必须提供 covered_aspects 数组。
只能基于当前证据摘要判断覆盖缺口，并围绕原问题补检索。必须绑定原项目与 scope，不得跨项目漂移；query 不得显式引入允许项目之外的项目名或项目 ID。
覆盖足够时输出 finish；不要尝试回答问题。`

func assemblePlannerPrompt(q bench.Question, mode string, evidence []probeEvidence, projects map[string]string, budget reactBudget, remainingQueries, remainingEvidence int, timeRemaining time.Duration, arm ...string) (system, user, sha string, err error) {
	projectID, projectName, scope, err := probePromptLabels(q, mode, projects)
	if err != nil {
		return "", "", "", err
	}
	summaries := make([]plannerEvidenceSummary, 0, len(evidence))
	for _, ev := range evidence {
		summaries = append(summaries, plannerEvidenceSummary{
			SourceRef: ev.SourceRef, Status: ev.Status, SourceType: ev.SourceType,
			ProjectID: ev.ProjectID, Section: ev.Section, Text: truncateRunes(ev.Text, plannerEvidenceLen),
		})
	}
	remaining := plannerRemainingBudget{
		Round: 2, MaxRounds: budget.MaxRounds,
		FollowupQueriesRemaining: remainingQueries, EvidenceRemaining: remainingEvidence,
		LoopTimeRemainingMS: timeRemaining.Milliseconds(),
	}
	if remaining.LoopTimeRemainingMS < 0 {
		remaining.LoopTimeRemainingMS = 0
	}
	domains := q.Domains()
	user = fmt.Sprintf(`[原始问题]
%s

[项目与范围]
project_id=%s
project_name=%s
scope=%s
allowed_project_ids=%s

[当前证据摘要]
%s

[剩余预算]
%s`, q.Question, projectID, projectName, scope, marshalPromptJSON(domains), marshalPromptJSON(summaries), marshalPromptJSON(remaining))
	system = plannerSystemPrompt
	if len(arm) > 0 && arm[0] == "react_fixed" {
		system += "\n本臂为 react_fixed：必须输出 search，不得输出 finish；只执行一次补检索后由 runner 强制 finish。"
	}
	if strings.TrimSpace(q.Question) == "" {
		return "", "", "", fmt.Errorf("planner prompt question is empty")
	}
	return system, user, bench.SHA256Bytes([]byte(system + "\n" + user)), nil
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
	decision.Query = strings.TrimSpace(decision.Query)
	decision.Reason = strings.TrimSpace(decision.Reason)
	switch decision.Tool {
	case "search":
		if decision.Query == "" || decision.Reason == "" {
			return plannerDecision{}, fmt.Errorf("search requires non-empty query and reason")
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

func runReactLoop(ctx context.Context, q bench.Question, mode, arm string, initial []probeEvidence, initialRaw, initialQualified int, budget reactBudget, planner plannerClient, tools retrieveClient, projects map[string]string, cfg *config.Config, driftGuardAvailable ...bool) reactOutcome {
	guardAvailable := true
	if len(driftGuardAvailable) > 0 {
		guardAvailable = driftGuardAvailable[0]
	}
	out := reactOutcome{
		Evidence: append([]probeEvidence(nil), initial...), InitialEvidenceRefs: evidenceRefs(initial),
		FollowupQueries: []queryTrace{}, RemainingGaps: []string{}, CoveredAspects: []string{},
		DriftProjects: []string{}, ScopeViolationRefs: []string{}, Rounds: 1, ActualRetrievalRounds: 1,
		RawPoolSize: initialRaw, QualifiedPoolSize: initialQualified,
		DriftGuardAvailable: guardAvailable, DriftDetector: "conservative_project_alias_v2",
	}
	finalize := func() {
		out.Evidence, out.AddedEvidenceRefs, out.OrderPolicy = finalizeEvidence(initial, out.Evidence, budget.MaxEvidence, q, cfg)
		out.EvidenceSelectionStrategy = out.OrderPolicy + "; source_ref_dedup; preserve_initial_top6; followups sorted by pool-local fuse/credit/retrieval; no per-doc cap"
		out.EvidenceCount = len(out.Evidence)
		out.Rounds = out.ActualRetrievalRounds
	}
	if budget.MaxRounds < 2 {
		out.ExitReason = "budget_exhausted"
		out.BudgetExhausted = true
		out.ExhaustedBudget = "round_budget"
		out.RemainingGaps = []string{"round_budget"}
		finalize()
		return out
	}
	if budget.MaxEvidence <= len(initial) {
		out.ExitReason = "budget_exhausted"
		out.BudgetExhausted = true
		out.ExhaustedBudget = "evidence_budget"
		out.RemainingGaps = []string{"evidence_budget"}
		finalize()
		return out
	}

	started := time.Now()
	deadline := started.Add(budget.LoopTimeLimit)
	loopCtx, cancel := context.WithDeadline(ctx, deadline)
	defer cancel()
	seenQueries := make(map[string]bool)

	finish := func(reason, exit string, gaps []string) {
		out.PlannerFinishReason = reason
		out.ExitReason = exit
		out.RemainingGaps = append([]string(nil), gaps...)
		out.EarlyExit = !out.BudgetExhausted
	}
	exhaust := func(name, exit string) {
		out.ExitReason = exit
		out.BudgetExhausted = true
		out.ExhaustedBudget = name
		out.RemainingGaps = []string{name}
		out.EarlyExit = false
	}

	for {
		if time.Now().After(deadline) {
			exhaust("time_budget", "budget_exhausted")
			break
		}
		if len(out.Evidence) >= budget.MaxEvidence {
			exhaust("evidence_budget", "budget_exhausted")
			break
		}
		remainingQueries := budget.MaxFollowupQueries - out.QueryCount
		if remainingQueries < 0 {
			remainingQueries = 0
		}
		system, user, _, err := assemblePlannerPrompt(
			q, mode, out.Evidence, projects, budget, remainingQueries,
			budget.MaxEvidence-len(out.Evidence), time.Until(deadline), arm,
		)
		if err != nil {
			out.PlannerError = err.Error()
			finish(err.Error(), "planner_prompt_error", []string{err.Error()})
			break
		}
		callStarted := time.Now()
		generated, plannerErr := planner.ChatWithRetry(loopCtx, []llm.Message{{Role: "system", Content: system}, {Role: "user", Content: user}})
		callLatency := time.Since(callStarted).Milliseconds()
		out.PlannerCalls++
		out.PlannerLatencyMS += callLatency
		out.PlannerTokens.Prompt += generated.PromptTokens
		out.PlannerTokens.Completion += generated.CompletionTokens
		out.PlannerTokens.Total += generated.TotalTokens
		out.PlannerTokens.Cached += generated.CachedTokens
		forcedDecision := plannerDecision{Tool: "search", Query: q.Question, Reason: "fixed_arm_required_search"}
		if plannerErr != nil {
			if loopCtx.Err() != nil || time.Now().After(deadline) {
				exhaust("time_budget", "budget_exhausted")
				break
			}
			out.PlannerError = plannerErr.Error()
			if arm != "react_fixed" || out.ToolCalls > 0 {
				finish(plannerErr.Error(), "planner_error", []string{plannerErr.Error()})
				break
			}
		} else if llm.IncompleteCloseReason(generated.CloseReason) {
			out.PlannerError = fmt.Sprintf("llm: incomplete SSE (close_reason=%s)", generated.CloseReason)
			if arm != "react_fixed" || out.ToolCalls > 0 {
				finish(out.PlannerError, "planner_error", []string{out.PlannerError})
				break
			}
		} else if generated.FinishReason == "length" {
			out.BudgetExhausted = true
			out.ExhaustedBudget = "planner_tokens"
			if arm != "react_fixed" || out.ToolCalls > 0 {
				exhaust("planner_tokens", "planner_token_limit")
				break
			}
		}

		var decision plannerDecision
		if plannerErr != nil || llm.IncompleteCloseReason(generated.CloseReason) || generated.FinishReason == "length" {
			decision = forcedDecision
		} else {
			var parseErr error
			decision, parseErr = parsePlannerDecision(generated.Content)
			if parseErr != nil {
				out.PlannerError = parseErr.Error()
				if arm != "react_fixed" || out.ToolCalls > 0 {
					finish(parseErr.Error(), "planner_parse_error", []string{parseErr.Error()})
					break
				}
				decision = forcedDecision
			}
		}
		if decision.Tool == "finish" {
			if arm == "react_fixed" && out.ToolCalls == 0 {
				decision = plannerDecision{Tool: "search", Query: q.Question, Reason: "fixed_arm_required_search"}
			} else {
				out.CoveredAspects = append([]string(nil), decision.CoveredAspects...)
				finish(decision.Reason, "planner_finish", []string{decision.Reason})
				break
			}
		}

		trace := queryTrace{Query: decision.Query, NormalizedQuery: normalizeQuery(decision.Query), Reason: decision.Reason, AddedRefs: []string{}, ScopeViolationRefs: []string{}, DriftProjects: []string{}}
		if out.QueryCount >= budget.MaxFollowupQueries {
			trace.Status = "budget_exhausted"
			out.FollowupQueries = append(out.FollowupQueries, trace)
			exhaust("query_budget", "budget_exhausted")
			break
		}
		out.QueryCount++
		if seenQueries[trace.NormalizedQuery] {
			trace.Status = "duplicate_query"
			out.FollowupQueries = append(out.FollowupQueries, trace)
			finish("duplicate_query", "duplicate_query", []string{"duplicate_query"})
			break
		}
		seenQueries[trace.NormalizedQuery] = true

		driftProjects := detectQueryDrift(decision.Query, q.Domains(), projects)
		if len(driftProjects) > 0 {
			trace.Status = "cross_project_drift"
			trace.DriftProjects = driftProjects
			out.FollowupQueries = append(out.FollowupQueries, trace)
			out.QueryDrift = true
			out.DriftProjects = uniqueStrings(append(out.DriftProjects, driftProjects...))
			finish("cross_project_drift", "cross_project_drift", []string{"cross_project_drift: " + strings.Join(driftProjects, ",")})
			break
		}
		if time.Now().After(deadline) {
			trace.Status = "budget_exhausted"
			out.FollowupQueries = append(out.FollowupQueries, trace)
			exhaust("time_budget", "budget_exhausted")
			break
		}

		retrieveStarted := time.Now()
		hits, scopeViolations, retrieveErr := retrieveCandidatesQuery(loopCtx, tools, q, mode, decision.Query, true)
		trace.LatencyMS = time.Since(retrieveStarted).Milliseconds()
		out.ToolCalls++
		out.ActualRetrievalRounds = 2
		out.Rounds = 2
		trace.ScopeViolationRefs = scopeViolations
		out.ScopeViolationRefs = uniqueStrings(append(out.ScopeViolationRefs, scopeViolations...))
		if retrieveErr != nil {
			var driftErr *crossProjectDriftError
			if errors.As(retrieveErr, &driftErr) {
				trace.Status = "cross_project_drift"
				trace.DriftProjects = driftErr.Projects
				out.FollowupQueries = append(out.FollowupQueries, trace)
				if len(driftErr.Projects) > 0 {
					out.QueryDrift = true
					out.DriftProjects = uniqueStrings(append(out.DriftProjects, driftErr.Projects...))
				}
				finish("cross_project_drift", "cross_project_drift", []string{"cross_project_drift: " + strings.Join(driftErr.Projects, ",")})
			} else if loopCtx.Err() != nil || time.Now().After(deadline) {
				trace.Status = "budget_exhausted"
				out.FollowupQueries = append(out.FollowupQueries, trace)
				exhaust("time_budget", "budget_exhausted")
			} else {
				trace.Status = "retrieve_error"
				out.FollowupQueries = append(out.FollowupQueries, trace)
				out.LoopError = retrieveErr.Error()
				finish(retrieveErr.Error(), "retrieve_error", []string{retrieveErr.Error()})
			}
			break
		}
		trace.RetrievalCount = len(hits) + len(scopeViolations)
		out.FollowupRawPoolSize += trace.RetrievalCount
		pool, poolErr := buildCandidatePool(hits, cfg)
		if poolErr != nil {
			trace.Status = "candidate_pool_error"
			out.FollowupQueries = append(out.FollowupQueries, trace)
			out.LoopError = poolErr.Error()
			finish(poolErr.Error(), "candidate_pool_error", []string{poolErr.Error()})
			break
		}
		scoreCandidatePool(pool, q, cfg)
		trace.QualifiedCount = pool.QualifiedPoolSize
		out.FollowupQualifiedPoolSize += pool.QualifiedPoolSize
		currentRefs := make(map[string]bool, len(out.Evidence))
		for _, ev := range out.Evidence {
			currentRefs[ev.SourceRef] = true
		}
		incoming := make([]probeEvidence, 0, len(pool.Ordered))
		for _, ev := range pool.Ordered {
			if !currentRefs[ev.SourceRef] {
				incoming = append(incoming, ev)
			}
		}
		before := make(map[string]bool, len(out.Evidence))
		for _, ev := range out.Evidence {
			before[ev.SourceRef] = true
		}
		out.Evidence, _ = mergeEvidence(initial, out.Evidence, incoming, budget.MaxEvidence)
		for _, ev := range out.Evidence {
			if !before[ev.SourceRef] {
				trace.AddedRefs = append(trace.AddedRefs, ev.SourceRef)
			}
		}
		if len(trace.AddedRefs) == 0 {
			trace.Status = "no_new_evidence"
			out.FollowupQueries = append(out.FollowupQueries, trace)
			out.NoNewEvidenceStop = true
			finish("no_new_evidence", "no_new_evidence", []string{"no_new_evidence"})
			break
		}
		trace.Status = "added_evidence"
		out.FollowupQueries = append(out.FollowupQueries, trace)
		if len(out.Evidence) >= budget.MaxEvidence {
			exhaust("evidence_budget", "budget_exhausted")
			break
		}
		if arm == "react_fixed" {
			finish("fixed_single_search_complete", "fixed_search_complete", []string{"fixed_single_search_complete"})
			break
		}
	}

	out.LoopLatencyMS = time.Since(started).Milliseconds()
	finalize()
	return out
}

var genericProjectAliases = map[string]bool{
	"linear": true, "slack": true, "jira": true, "gmail": true, "google_drive": true,
	"google drive": true, "confluence": true, "github": true, "drive": true, "email": true,
	"calendar": true, "notion": true, "figma": true, "discord": true, "teams": true,
	"outlook": true, "zoom": true, "sharepoint": true, "dropbox": true,
}

func detectQueryDrift(query string, allowedDomains []string, projects map[string]string) []string {
	allowed := make(map[string]bool, len(allowedDomains))
	for _, domain := range allowedDomains {
		allowed[strings.ToLower(strings.TrimSpace(domain))] = true
	}
	normalizedQuery := strings.ToLower(strings.TrimSpace(query))
	drift := make([]string, 0)
	for projectID, projectName := range projects {
		id := strings.ToLower(strings.TrimSpace(projectID))
		if id == "" || allowed[id] {
			continue
		}
		name := strings.ToLower(strings.TrimSpace(projectName))
		if shouldDetectQueryAlias(normalizedQuery, id) || (name != "" && shouldDetectQueryAlias(normalizedQuery, name)) {
			drift = append(drift, projectID)
		}
	}
	return uniqueStrings(drift)
}

func shouldDetectQueryAlias(query, alias string) bool {
	alias = normalizeQuery(alias)
	if alias == "" {
		return false
	}
	if strings.Contains(alias, ".") && containsAlias(query, alias) {
		return true
	}
	if containsAlias(query, "project "+alias) || containsAlias(query, "project: "+alias) || containsAlias(query, "project="+alias) {
		return true
	}
	for _, quoted := range []string{`"` + alias + `"`, `'` + alias + `'`, `“` + alias + `”`, `‘` + alias + `’`} {
		if containsAlias(query, quoted) {
			return true
		}
	}
	if genericProjectAliases[alias] {
		return false
	}
	return containsAlias(query, alias)
}

func containsAlias(text, alias string) bool {
	text = normalizeQuery(text)
	alias = normalizeQuery(alias)
	if alias == "" {
		return false
	}
	for offset := 0; offset < len(text); {
		index := strings.Index(text[offset:], alias)
		if index < 0 {
			return false
		}
		start := offset + index
		end := start + len(alias)
		beforeOK := start == 0 || !isAliasRune(rune(text[start-1]))
		afterOK := end == len(text) || !isAliasRune(rune(text[end]))
		if beforeOK && afterOK {
			return true
		}
		offset = start + 1
	}
	return false
}

func isAliasRune(r rune) bool {
	return unicode.IsLetter(r) || unicode.IsDigit(r) || r == '_'
}
