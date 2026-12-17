package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/client"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/llm"
	"github.com/Yorha9e/qaq-agent/internal/prompt"
)

type probeOptions struct {
	questionsPath string
	configPath    string
	dbPath        string
	server        string
	token         string
	baselineDir   string
	outputDir     string
	force         bool
}

type hashedFile struct {
	Path   string `json:"path"`
	SHA256 string `json:"sha256"`
	Rows   int    `json:"rows,omitempty"`
}

type runParameters struct {
	Server                 string  `json:"server"`
	DBPath                 string  `json:"db_path"`
	Model                  string  `json:"model"`
	MaxTokens              int     `json:"max_tokens"`
	ReasoningEffort        string  `json:"reasoning_effort"`
	ContextWindow          int     `json:"context_window"`
	Temperature            float64 `json:"temperature"`
	Stream                 bool    `json:"stream"`
	PromptVersion          string  `json:"prompt_version"`
	L4Format               string  `json:"l4_format"`
	EvidenceOrder          string  `json:"evidence_order"`
	CandidateKRequest      int     `json:"candidate_k_request"`
	InitialTopK            int     `json:"initial_top_k"`
	MaxRounds              int     `json:"max_rounds"`
	MaxFollowupQueries     int     `json:"max_followup_queries"`
	PlannerMaxTokens       int     `json:"planner_max_tokens"`
	ReactLoopTimeLimitMS   int64   `json:"react_loop_time_limit_ms"`
	MaxEvidenceFixed       int     `json:"max_evidence_fixed"`
	MaxEvidenceAuto        int     `json:"max_evidence_auto"`
	EvidenceSelection      string  `json:"evidence_selection"`
	OrderPolicy            string  `json:"order_policy"`
	DriftDetector          string  `json:"drift_detector"`
	CandidatePoolSemantics string  `json:"candidate_pool_semantics"`
}

type runManifest struct {
	SchemaVersion   string                `json:"schema_version"`
	GeneratedAt     string                `json:"generated_at"`
	Questions       hashedFile            `json:"questions"`
	SampleManifest  hashedFile            `json:"sample_manifest"`
	Config          hashedFile            `json:"config"`
	DB              hashedFile            `json:"db"`
	DBEntriesSHA256 string                `json:"db_entries_sha256"`
	BaselineInputs  map[string]hashedFile `json:"baseline_inputs"`
	ProbeResults    map[string]hashedFile `json:"probe_results"`
	Scripts         map[string]hashedFile `json:"scripts"`
	Parameters      runParameters         `json:"parameters"`
}

type runRowStatus struct {
	Mode      string `json:"mode"`
	QID       string `json:"qid"`
	Arm       string `json:"arm"`
	Status    string `json:"status"`
	RowPath   string `json:"row_path"`
	Error     string `json:"error,omitempty"`
	UpdatedAt string `json:"updated_at"`
}

type runStatus struct {
	SchemaVersion       string                  `json:"schema_version"`
	RunID               string                  `json:"run_id"`
	Status              string                  `json:"status"`
	StartedAt           string                  `json:"started_at"`
	UpdatedAt           string                  `json:"updated_at"`
	FinishedAt          string                  `json:"finished_at,omitempty"`
	TotalRows           int                     `json:"total_rows"`
	CompletedRows       int                     `json:"completed_rows"`
	FailedRows          int                     `json:"failed_rows"`
	BaselineInputs      map[string]hashedFile   `json:"baseline_inputs"`
	DriftGuardAvailable bool                    `json:"drift_guard_available"`
	Rows                map[string]runRowStatus `json:"rows"`
	Warnings            []string                `json:"warnings"`
	Error               string                  `json:"error,omitempty"`
}

type baselineDataset struct {
	Results map[string]bench.Result
	Hash    hashedFile
}

func main() {
	_, sourceFile, _, _ := runtime.Caller(0)
	scriptDir := filepath.Dir(sourceFile)
	repoRoot := filepath.Dir(filepath.Dir(scriptDir))
	var opts probeOptions
	flag.StringVar(&opts.questionsPath, "questions", filepath.Join(scriptDir, "questions-3.jsonl"), "Gate A three-question JSONL")
	flag.StringVar(&opts.configPath, "config", filepath.Join(repoRoot, "config-step-128k-sse.toml"), "TOML config")
	flag.StringVar(&opts.dbPath, "db", filepath.Join(repoRoot, "bench.db"), "SQLite database")
	flag.StringVar(&opts.server, "server", "http://127.0.0.1:8096", "QAQ server URL")
	flag.StringVar(&opts.token, "token", "bench-token", "QAQ bearer token")
	flag.StringVar(&opts.baselineDir, "baseline-dir", "<QAQ_RESULTS>/bench-results/react-auto-128k-probe", "baseline result directory")
	flag.StringVar(&opts.outputDir, "output-dir", "<QAQ_RESULTS>/bench-results/react-auto-128k-probe", "probe output directory")
	flag.BoolVar(&opts.force, "force", false, "overwrite existing probe outputs")
	flag.Parse()

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if err := runProbe(ctx, opts, scriptDir); err != nil {
		fmt.Fprintln(os.Stderr, "react-auto-probe:", err)
		os.Exit(1)
	}
}

func runProbe(ctx context.Context, opts probeOptions, scriptDir string) (retErr error) {
	if err := preflightOutputs(opts); err != nil {
		return err
	}
	cfg, err := config.Load(opts.configPath)
	if err != nil {
		return fmt.Errorf("load config: %w", err)
	}
	if cfg.Prompt.GenVersion != prompt.VersionGen {
		return fmt.Errorf("prompt.gen_version=%q, want %q", cfg.Prompt.GenVersion, prompt.VersionGen)
	}
	if cfg.Prompt.L4Format != prompt.L4FormatBaseline {
		return fmt.Errorf("prompt.l4_format=%q, want %q", cfg.Prompt.L4Format, prompt.L4FormatBaseline)
	}
	if cfg.Prompt.EvidenceOrder != prompt.EvidenceOrderFuseDesc {
		return fmt.Errorf("prompt.evidence_order=%q, want %q", cfg.Prompt.EvidenceOrder, prompt.EvidenceOrderFuseDesc)
	}
	questions, err := bench.LoadQuestions(opts.questionsPath)
	if err != nil {
		return fmt.Errorf("load questions: %w", err)
	}
	if len(questions) == 0 {
		return fmt.Errorf("question set is empty")
	}
	questionByID := make(map[string]bench.Question, len(questions))
	for _, q := range questions {
		if q.ID == "" {
			return fmt.Errorf("question with empty id")
		}
		if _, exists := questionByID[q.ID]; exists {
			return fmt.Errorf("duplicate question id %s", q.ID)
		}
		questionByID[q.ID] = q
	}
	if err := protectBaselineInputPaths(opts, questions); err != nil {
		return err
	}

	baselines := make(map[string]baselineDataset, 2)
	baselineInputHashes := make(map[string]hashedFile, 2)
	for _, mode := range []string{"A", "B"} {
		path := filepath.Join(opts.baselineDir, "baseline-mode"+mode+".jsonl")
		dataset, err := loadBaselineDataset(path)
		if err != nil {
			return err
		}
		for qid := range questionByID {
			baseline, ok := dataset.Results[qid]
			if !ok {
				return fmt.Errorf("baseline mode %s missing qid %s", mode, qid)
			}
			if err := validateBaseline(baseline); err != nil {
				return err
			}
		}
		for qid := range dataset.Results {
			if _, ok := questionByID[qid]; !ok {
				return fmt.Errorf("baseline mode %s has unknown qid %s", mode, qid)
			}
		}
		baselines[mode] = dataset
		baselineInputHashes["mode"+mode] = dataset.Hash
	}

	questionsHash, err := hashRequiredFile(opts.questionsPath)
	if err != nil {
		return err
	}
	sampleManifestHash, err := hashRequiredFile(filepath.Join(scriptDir, "sample-manifest.json"))
	if err != nil {
		return err
	}
	configHash, err := hashRequiredFile(opts.configPath)
	if err != nil {
		return err
	}
	dbHash, err := hashRequiredFile(opts.dbPath)
	if err != nil {
		return err
	}
	dbEntriesHash, err := bench.EvidenceDBEntriesSHA256(opts.dbPath)
	if err != nil {
		return fmt.Errorf("hash db entries: %w", err)
	}
	scriptHashes := make(map[string]hashedFile)
	for _, name := range []string{"main.go", "probe.go", "react.go", "probe_test.go", "analyze_probe.py", "test_analyze_probe.py", "run_baseline.py", "test_run_baseline.py"} {
		hash, err := hashRequiredFile(filepath.Join(scriptDir, name))
		if err != nil {
			return err
		}
		scriptHashes[name] = hash
	}

	tools := client.NewToolClient(opts.server, opts.token, "")
	projects := make(map[string]string)
	warnings := make([]string, 0)
	projectRows, projectErr := tools.Projects(ctx)
	if projectErr != nil {
		warnings = append(warnings, "list projects failed: "+projectErr.Error())
	} else {
		for _, project := range projectRows {
			projects[project.ID] = project.Name
		}
	}
	generator := llm.NewFromConfig(cfg.LLM)
	generator.Stream = cfg.LLM.Stream
	planner := llm.NewFromConfig(cfg.LLM)
	planner.Stream = cfg.LLM.Stream
	judge := bench.NewJudgeV3FromConfig(cfg.LLM)
	judge.SetStream(cfg.LLM.Stream)

	if err := os.MkdirAll(filepath.Join(opts.outputDir, "rows"), 0o755); err != nil {
		return fmt.Errorf("create output dir: %w", err)
	}
	status := &runStatus{
		SchemaVersion: "react-auto-probe-status-v1", RunID: fmt.Sprintf("%d", time.Now().UnixNano()),
		Status: "running", StartedAt: time.Now().UTC().Format(time.RFC3339Nano),
		UpdatedAt: time.Now().UTC().Format(time.RFC3339Nano), TotalRows: len(questions) * len(probeArms) * 2,
		BaselineInputs: baselineInputHashes, DriftGuardAvailable: projectErr == nil,
		Rows: make(map[string]runRowStatus), Warnings: warnings,
	}
	defer func() {
		if retErr != nil && status.Status == "running" {
			status.Status = "error"
			status.Error = retErr.Error()
			status.UpdatedAt = time.Now().UTC().Format(time.RFC3339Nano)
			_ = writeRunStatus(opts.outputDir, status)
		}
	}()
	if err := writeRunStatus(opts.outputDir, status); err != nil {
		return fmt.Errorf("write initial run status: %w", err)
	}

	rowsByFile := make(map[string][]probeResult, len(probeArms)*2)
	for _, mode := range []string{"A", "B"} {
		for _, q := range questions {
			baseline := baselines[mode].Results[q.ID]
			retrieveStarted := time.Now()
			hits, retrieveErr := retrieveCandidates(ctx, tools, q, mode)
			initialLatency := time.Since(retrieveStarted).Milliseconds()
			if retrieveErr != nil {
				baselineRow := newBaselineProbeResult(mode, q.ID, baseline)
				baselineRow.InitialRetrievalLatencyMS = initialLatency
				baselineRow.InitialRetrievalError = retrieveErr.Error()
				baselineRow.Error = retrieveErr.Error()
				if err := recordProbeRow(opts, status, rowsByFile, baselineRow); err != nil {
					return err
				}
				for _, arm := range probeArms[1:] {
					row := newProbeResult(mode, q.ID, arm, baseline)
					row.InitialRetrievalLatencyMS = initialLatency
					row.InitialRetrievalError = retrieveErr.Error()
					row.Error = retrieveErr.Error()
					if err := recordProbeRow(opts, status, rowsByFile, row); err != nil {
						return err
					}
				}
				continue
			}
			pool, poolErr := buildCandidatePool(hits, cfg)
			if poolErr != nil {
				baselineRow := newBaselineProbeResult(mode, q.ID, baseline)
				baselineRow.InitialRetrievalLatencyMS = initialLatency
				baselineRow.InitialEvidenceError = poolErr.Error()
				baselineRow.Error = fmt.Sprintf("build candidate pool: %v", poolErr)
				if err := recordProbeRow(opts, status, rowsByFile, baselineRow); err != nil {
					return err
				}
				for _, arm := range probeArms[1:] {
					row := newProbeResult(mode, q.ID, arm, baseline)
					row.InitialRetrievalLatencyMS = initialLatency
					row.InitialEvidenceError = poolErr.Error()
					row.Error = fmt.Sprintf("build candidate pool: %v", poolErr)
					if err := recordProbeRow(opts, status, rowsByFile, row); err != nil {
						return err
					}
				}
				continue
			}
			initial, initialErr := baselineEvidence(baseline, pool)
			if initialErr != nil {
				baselineRow := newBaselineProbeResult(mode, q.ID, baseline)
				baselineRow.InitialRetrievalLatencyMS = initialLatency
				baselineRow.InitialEvidenceError = initialErr.Error()
				baselineRow.Error = initialErr.Error()
				if err := recordProbeRow(opts, status, rowsByFile, baselineRow); err != nil {
					return err
				}
				for _, arm := range probeArms[1:] {
					row := newProbeResult(mode, q.ID, arm, baseline)
					row.InitialRetrievalLatencyMS = initialLatency
					row.InitialEvidenceError = initialErr.Error()
					row.Error = initialErr.Error()
					if err := recordProbeRow(opts, status, rowsByFile, row); err != nil {
						return err
					}
				}
				continue
			}

			baselineRow := newBaselineProbeResult(mode, q.ID, baseline)
			baselineRow.EvidenceRefs = evidenceRefs(initial)
			baselineRow.InitialEvidenceRefs = evidenceRefs(initial)
			baselineRow.EvidenceScores = evidenceScores(initial)
			baselineRow.EvidenceCount = len(initial)
			baselineRow.InitialEvidenceReplicated = true
			baselineRow.InitialRetrievalLatencyMS = initialLatency
			baselineRow.DriftGuardAvailable = projectErr == nil
			baselineRow.OrderPolicy = "archived_order"
			applyGTStats(&baselineRow, q, initial)
			if baseline.Error != "" {
				baselineRow.Error = baseline.Error
			} else {
				judgeStarted := time.Now()
				judgeOut := judge.Judge(ctx, bench.JudgeV3Input{
					Question: q.Question, GoldAnswer: q.GoldAnswer, AnswerFacts: q.AnswerFacts,
					Judging: q.Judging, Notes: q.Notes, ExpectAction: q.ExpectAction,
					Answer: baseline.Answer, Evidence: evidenceDocs(initial),
				})
				baselineRow.JudgeLatencyMS = time.Since(judgeStarted).Milliseconds()
				baselineRow.JudgeV3 = &judgeOut
				if judgeOut.Error != "" {
					baselineRow.Error = "judge_v3: " + judgeOut.Error
				}
			}
			if err := recordProbeRow(opts, status, rowsByFile, baselineRow); err != nil {
				return err
			}

			for _, arm := range probeArms[1:] {
				row := newProbeResult(mode, q.ID, arm, baseline)
				row.InitialEvidenceReplicated = true
				row.InitialRetrievalLatencyMS = initialLatency
				budget := defaultReactBudget(arm)
				budget.PlannerMaxTokens = cfg.LLM.EffectiveMaxTokens()
				outcome := runReactLoop(ctx, q, mode, arm, initial, pool.RawPoolSize, pool.QualifiedPoolSize, budget, planner, tools, projects, cfg, projectErr == nil)
				applyReactOutcome(&row, outcome)
				applyGTStats(&row, q, outcome.Evidence)
				system, user, promptSHA, err := assembleProbePrompt(q, mode, baseline.Action, outcome.Evidence, projects)
				if err != nil {
					row.Error = err.Error()
					if err := recordProbeRow(opts, status, rowsByFile, row); err != nil {
						return err
					}
					continue
				}
				row.PromptSHA256 = promptSHA
				started := time.Now()
				generated, genErr := generator.ChatWithRetry(ctx, []llm.Message{{Role: "system", Content: system}, {Role: "user", Content: user}})
				row.GeneratorLatencyMS = time.Since(started).Milliseconds()
				row.LatencyMS = row.GeneratorLatencyMS
				row.GeneratorTokens = bench.TokenUsage{
					Prompt: generated.PromptTokens, Completion: generated.CompletionTokens,
					Total: generated.TotalTokens, Cached: generated.CachedTokens,
				}
				row.Tokens = row.GeneratorTokens
				row.FinishReason = generated.FinishReason
				row.SawDone = generated.SawDone
				row.CloseReason = generated.CloseReason
				row.ContentChars = generated.ContentChars
				row.ReasoningChars = generated.ReasoningChars
				if genErr == nil && llm.IncompleteCloseReason(generated.CloseReason) {
					genErr = fmt.Errorf("llm: incomplete SSE (close_reason=%s)", generated.CloseReason)
				}
				if genErr == nil && generated.FinishReason == "length" {
					genErr = fmt.Errorf("llm: output truncated (finish_reason=length)")
				}
				if genErr == nil && strings.TrimSpace(generated.Content) == "" {
					genErr = fmt.Errorf("llm: empty output")
				}
				if genErr != nil {
					row.Error = genErr.Error()
					if err := recordProbeRow(opts, status, rowsByFile, row); err != nil {
						return err
					}
					continue
				}
				row.Answer = generated.Content
				row.Citations = citationsFromAnswer(generated.Content, outcome.Evidence)
				judgeStarted := time.Now()
				judgeOut := judge.Judge(ctx, bench.JudgeV3Input{
					Question: q.Question, GoldAnswer: q.GoldAnswer, AnswerFacts: q.AnswerFacts,
					Judging: q.Judging, Notes: q.Notes, ExpectAction: q.ExpectAction,
					Answer: generated.Content, Evidence: evidenceDocs(outcome.Evidence),
				})
				row.JudgeLatencyMS = time.Since(judgeStarted).Milliseconds()
				row.JudgeV3 = &judgeOut
				if judgeOut.Error != "" {
					row.Error = "judge_v3: " + judgeOut.Error
				}
				if err := recordProbeRow(opts, status, rowsByFile, row); err != nil {
					return err
				}
			}
		}
	}

	resultHashes := make(map[string]hashedFile, len(probeArms)*2)
	for _, mode := range []string{"A", "B"} {
		for _, arm := range probeArms {
			name := outputName(arm, mode)
			path := filepath.Join(opts.outputDir, name)
			if err := writeJSONLAtomic(path, rowsByFile[name]); err != nil {
				return fmt.Errorf("write %s: %w", path, err)
			}
			hash, err := bench.FileSHA256(path)
			if err != nil {
				return fmt.Errorf("hash %s: %w", path, err)
			}
			resultHashes[name] = hashedFile{Path: absolutePath(path), SHA256: hash, Rows: len(rowsByFile[name])}
		}
	}

	manifest := runManifest{
		SchemaVersion: "react-auto-probe-run-v1", GeneratedAt: time.Now().UTC().Format(time.RFC3339Nano),
		Questions: questionsHash, SampleManifest: sampleManifestHash, Config: configHash, DB: dbHash,
		DBEntriesSHA256: dbEntriesHash, BaselineInputs: baselineInputHashes, ProbeResults: resultHashes, Scripts: scriptHashes,
		Parameters: runParameters{
			Server: opts.server, DBPath: absolutePath(opts.dbPath), Model: cfg.LLM.Model,
			MaxTokens: cfg.LLM.EffectiveMaxTokens(), ReasoningEffort: cfg.LLM.ReasoningEffort, ContextWindow: cfg.LLM.ContextWindow,
			Temperature: cfg.LLM.Temperature, Stream: cfg.LLM.Stream,
			PromptVersion: prompt.VersionGen, L4Format: prompt.L4FormatBaseline, EvidenceOrder: prompt.EvidenceOrderFuseDesc,
			CandidateKRequest: candidateK, InitialTopK: initialTopK, MaxRounds: maxRounds,
			MaxFollowupQueries: maxFollowupQueries, PlannerMaxTokens: cfg.LLM.EffectiveMaxTokens(),
			ReactLoopTimeLimitMS: reactLoopTimeLimit.Milliseconds(), MaxEvidenceFixed: maxEvidenceFixed, MaxEvidenceAuto: maxEvidenceAuto,
			EvidenceSelection:      "source_ref_dedup; preserve_initial_top6; followups sorted by pool-local fuse/credit/retrieval; final raw-sim/credit unified rescore then stable fuse_desc; fallback=initial_then_followup",
			OrderPolicy:            "unified_rescore_fuse_desc_or_initial_then_followup_fallback",
			DriftDetector:          "conservative_project_alias_v2",
			CandidatePoolSemantics: "K=20 retrieve request; deprecated/unresolved removed; signals.QualifiedFor applied; Mode A primary/global and Mode B domain/global scope gate on follow-up hits",
		},
	}
	manifestPath := filepath.Join(opts.outputDir, "run-manifest.json")
	if err := writeJSONAtomic(manifestPath, manifest); err != nil {
		return fmt.Errorf("write manifest: %w", err)
	}
	status.Status = "completed"
	status.FinishedAt = time.Now().UTC().Format(time.RFC3339Nano)
	if status.FailedRows > 0 {
		status.Status = "completed_with_errors"
	}
	status.UpdatedAt = status.FinishedAt
	if err := writeRunStatus(opts.outputDir, status); err != nil {
		return fmt.Errorf("write final run status: %w", err)
	}
	fmt.Printf("wrote %d result files, %d row files, %d failed rows and %s\n", len(resultHashes), len(status.Rows), status.FailedRows, manifestPath)
	if status.FailedRows > 0 {
		return fmt.Errorf("%d probe rows failed; see %s", status.FailedRows, filepath.Join(opts.outputDir, "run-status.json"))
	}
	return nil
}

func validateBaseline(baseline bench.Result) error {
	if baseline.PromptVersion != prompt.VersionGen {
		return fmt.Errorf("baseline %s prompt_version=%q, want %q", baseline.QID, baseline.PromptVersion, prompt.VersionGen)
	}
	if baseline.L4Format != prompt.L4FormatBaseline {
		return fmt.Errorf("baseline %s l4_format=%q, want %q", baseline.QID, baseline.L4Format, prompt.L4FormatBaseline)
	}
	if baseline.EvidenceOrder != prompt.EvidenceOrderFuseDesc {
		return fmt.Errorf("baseline %s evidence_order=%q, want %q", baseline.QID, baseline.EvidenceOrder, prompt.EvidenceOrderFuseDesc)
	}
	if baseline.Action != "A0" && baseline.Action != "A1" {
		return fmt.Errorf("baseline %s action=%q, want A0/A1", baseline.QID, baseline.Action)
	}
	return nil
}

func newProbeResult(mode, qid, arm string, baseline bench.Result) probeResult {
	return probeResult{
		SchemaVersion: probeSchemaVersion, Arm: arm, Mode: mode, QID: qid,
		Baseline: bench.BaselineEnhanced, ClaimsMode: "mode" + mode,
		PromptVersion: prompt.VersionGen, L4Format: prompt.L4FormatBaseline,
		Action: baseline.Action, EvidenceRefs: []string{}, InitialEvidenceRefs: []string{}, AddedEvidenceRefs: []string{},
		Citations: []bench.Citation{}, RemainingGaps: []string{}, CoveredAspects: []string{}, DriftProjects: []string{},
		ScopeViolationRefs: []string{}, DriftDetector: "conservative_project_alias_v2", FollowupQueries: []queryTrace{},
		EvidenceScores: []evidenceScore{}, GTPositions: map[string]int{}, Rounds: 1, ActualRetrievalRounds: 1, RunAt: time.Now().UTC().Format(time.RFC3339Nano),
	}
}

func newBaselineProbeResult(mode, qid string, baseline bench.Result) probeResult {
	row := newProbeResult(mode, qid, "baseline", baseline)
	row.Answer = baseline.Answer
	row.EvidenceRefs = append([]string(nil), baseline.EvidenceRefs...)
	row.Citations = append([]bench.Citation(nil), baseline.Citations...)
	row.Tokens = baseline.Tokens
	row.GeneratorTokens = baseline.Tokens
	row.LatencyMS = baseline.LatencyMS
	row.GeneratorLatencyMS = baseline.LatencyMS
	row.FinishReason = baseline.FinishReason
	row.SawDone = baseline.SawDone
	row.CloseReason = baseline.CloseReason
	row.ContentChars = baseline.ContentChars
	row.ReasoningChars = baseline.ReasoningChars
	row.Judge = baseline.Judge
	row.EvidenceCount = len(baseline.EvidenceRefs)
	row.OrderPolicy = "archived_order"
	return row
}

func applyReactOutcome(row *probeResult, outcome reactOutcome) {
	row.EvidenceRefs = evidenceRefs(outcome.Evidence)
	row.InitialEvidenceRefs = outcome.InitialEvidenceRefs
	row.AddedEvidenceRefs = outcome.AddedEvidenceRefs
	row.FollowupQueries = outcome.FollowupQueries
	row.PlannerTokens = outcome.PlannerTokens
	row.PlannerLatencyMS = outcome.PlannerLatencyMS
	row.LoopLatencyMS = outcome.LoopLatencyMS
	row.ToolCalls = outcome.ToolCalls
	row.PlannerCalls = outcome.PlannerCalls
	row.Rounds = outcome.Rounds
	row.ActualRetrievalRounds = outcome.ActualRetrievalRounds
	row.QueryCount = outcome.QueryCount
	row.EvidenceCount = outcome.EvidenceCount
	row.ExitReason = outcome.ExitReason
	row.RemainingGaps = outcome.RemainingGaps
	row.CoveredAspects = outcome.CoveredAspects
	row.PlannerFinishReason = outcome.PlannerFinishReason
	row.EarlyExit = outcome.EarlyExit
	row.BudgetExhausted = outcome.BudgetExhausted
	row.ExhaustedBudget = outcome.ExhaustedBudget
	row.NoNewEvidenceStop = outcome.NoNewEvidenceStop
	row.QueryDrift = outcome.QueryDrift
	row.DriftProjects = outcome.DriftProjects
	row.ScopeViolationRefs = outcome.ScopeViolationRefs
	row.DriftGuardAvailable = outcome.DriftGuardAvailable
	row.DriftDetector = outcome.DriftDetector
	row.RawPoolSize = outcome.RawPoolSize
	row.QualifiedPoolSize = outcome.QualifiedPoolSize
	row.FollowupRawPoolSize = outcome.FollowupRawPoolSize
	row.FollowupQualifiedPoolSize = outcome.FollowupQualifiedPoolSize
	row.EvidenceSelectionStrategy = outcome.EvidenceSelectionStrategy
	row.EvidenceScores = evidenceScores(outcome.Evidence)
	row.OrderPolicy = outcome.OrderPolicy
	row.PlannerError = outcome.PlannerError
	row.LoopError = outcome.LoopError
}

func recordProbeRow(opts probeOptions, status *runStatus, rowsByFile map[string][]probeResult, row probeResult) error {
	path := filepath.Join(opts.outputDir, "rows", rowFileName(row.Mode, row.QID, row.Arm))
	if err := writeJSONAtomic(path, row); err != nil {
		return fmt.Errorf("write row %s: %w", path, err)
	}
	rowsByFile[outputName(row.Arm, row.Mode)] = append(rowsByFile[outputName(row.Arm, row.Mode)], row)
	key := row.Mode + "/" + row.QID + "/" + row.Arm
	rowStatus := runRowStatus{
		Mode: row.Mode, QID: row.QID, Arm: row.Arm, Status: "ok", RowPath: absolutePath(path),
		UpdatedAt: time.Now().UTC().Format(time.RFC3339Nano),
	}
	if row.Error != "" {
		rowStatus.Status = "error"
		rowStatus.Error = row.Error
		status.FailedRows++
	} else {
		status.CompletedRows++
	}
	status.Rows[key] = rowStatus
	status.UpdatedAt = rowStatus.UpdatedAt
	return writeRunStatus(opts.outputDir, status)
}

func writeRunStatus(outputDir string, status *runStatus) error {
	return writeJSONAtomic(filepath.Join(outputDir, "run-status.json"), status)
}

func preflightOutputs(opts probeOptions) error {
	protected := make(map[string]bool)
	for _, mode := range []string{"A", "B"} {
		protected[canonicalPath(filepath.Join(opts.baselineDir, "baseline-mode"+mode+".jsonl"))] = true
	}
	targets := []string{filepath.Join(opts.outputDir, "run-status.json"), filepath.Join(opts.outputDir, "run-manifest.json")}
	for _, mode := range []string{"A", "B"} {
		for _, arm := range probeArms {
			targets = append(targets, filepath.Join(opts.outputDir, outputName(arm, mode)))
		}
	}
	for _, target := range targets {
		if protected[canonicalPath(target)] {
			return fmt.Errorf("refusing to overwrite baseline input: %s", target)
		}
	}
	rowsDir := filepath.Join(opts.outputDir, "rows")
	if entries, err := os.ReadDir(rowsDir); err == nil && len(entries) > 0 && !opts.force {
		return fmt.Errorf("output exists: %s (use --force to overwrite)", rowsDir)
	} else if err != nil && !os.IsNotExist(err) {
		return fmt.Errorf("stat output %s: %w", rowsDir, err)
	}
	if opts.force {
		return nil
	}
	for _, target := range targets {
		if _, err := os.Stat(target); err == nil {
			return fmt.Errorf("output exists: %s (use --force to overwrite)", target)
		} else if !os.IsNotExist(err) {
			return fmt.Errorf("stat output %s: %w", target, err)
		}
	}
	return nil
}

func protectBaselineInputPaths(opts probeOptions, questions []bench.Question) error {
	for _, mode := range []string{"A", "B"} {
		baselinePath := canonicalPath(filepath.Join(opts.baselineDir, "baseline-mode"+mode+".jsonl"))
		for _, q := range questions {
			for _, arm := range probeArms {
				rowPath := canonicalPath(filepath.Join(opts.outputDir, "rows", rowFileName(mode, q.ID, arm)))
				if rowPath == baselinePath {
					return fmt.Errorf("refusing row path collision with baseline input: %s", rowPath)
				}
			}
		}
	}
	return nil
}

func canonicalPath(path string) string {
	abs, err := filepath.Abs(path)
	if err == nil {
		path = abs
	}
	return strings.ToLower(filepath.Clean(path))
}

func outputName(arm, mode string) string {
	return "probe-" + arm + "-mode" + mode + ".jsonl"
}

func rowFileName(mode, qid, arm string) string {
	safe := func(value string) string {
		return strings.Map(func(r rune) rune {
			if r == '/' || r == '\\' || r == ':' {
				return '_'
			}
			return r
		}, value)
	}
	return safe(mode) + "-" + safe(qid) + "-" + safe(arm) + ".json"
}

func loadBaselineDataset(path string) (baselineDataset, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return baselineDataset{}, fmt.Errorf("read baseline %s: %w", path, err)
	}
	out := baselineDataset{Results: make(map[string]bench.Result)}
	scanner := bufio.NewScanner(bytes.NewReader(data))
	scanner.Buffer(make([]byte, 1<<20), 64<<20)
	line := 0
	for scanner.Scan() {
		line++
		text := strings.TrimSpace(scanner.Text())
		if text == "" {
			continue
		}
		var result bench.Result
		if err := json.Unmarshal([]byte(text), &result); err != nil {
			return baselineDataset{}, fmt.Errorf("parse baseline %s line %d: %w", path, line, err)
		}
		if result.QID == "" {
			return baselineDataset{}, fmt.Errorf("baseline %s line %d has empty qid", path, line)
		}
		if _, exists := out.Results[result.QID]; exists {
			return baselineDataset{}, fmt.Errorf("baseline %s duplicate qid %s", path, result.QID)
		}
		out.Results[result.QID] = result
	}
	if err := scanner.Err(); err != nil {
		return baselineDataset{}, fmt.Errorf("read baseline %s: %w", path, err)
	}
	out.Hash = hashedFile{Path: absolutePath(path), SHA256: bench.SHA256Bytes(data), Rows: len(out.Results)}
	return out, nil
}

func hashRequiredFile(path string) (hashedFile, error) {
	hash, err := bench.FileSHA256(path)
	if err != nil {
		return hashedFile{}, fmt.Errorf("hash required file %s: %w", path, err)
	}
	return hashedFile{Path: absolutePath(path), SHA256: hash}, nil
}

func absolutePath(path string) string {
	abs, err := filepath.Abs(path)
	if err == nil {
		return abs
	}
	return path
}

func writeJSONLAtomic(path string, rows []probeResult) error {
	file, err := os.CreateTemp(filepath.Dir(path), "."+filepath.Base(path)+".tmp-*")
	if err != nil {
		return err
	}
	tmp := file.Name()
	defer func() { _ = os.Remove(tmp) }()
	writer := bufio.NewWriter(file)
	encoder := json.NewEncoder(writer)
	encoder.SetEscapeHTML(false)
	for _, row := range rows {
		if err := encoder.Encode(row); err != nil {
			_ = file.Close()
			return err
		}
	}
	if err := writer.Flush(); err != nil {
		_ = file.Close()
		return err
	}
	if err := file.Sync(); err != nil {
		_ = file.Close()
		return err
	}
	if err := file.Close(); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}

func writeJSONAtomic(path string, value any) error {
	data, err := json.MarshalIndent(value, "", "  ")
	if err != nil {
		return err
	}
	data = append(data, '\n')
	file, err := os.CreateTemp(filepath.Dir(path), "."+filepath.Base(path)+".tmp-*")
	if err != nil {
		return err
	}
	tmp := file.Name()
	defer func() { _ = os.Remove(tmp) }()
	if _, err := file.Write(data); err != nil {
		_ = file.Close()
		return err
	}
	if err := file.Sync(); err != nil {
		_ = file.Close()
		return err
	}
	if err := file.Close(); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}
