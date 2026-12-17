package main

import (
	"bufio"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"strconv"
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

type baselineRow struct {
	QID          string            `json:"qid"`
	Action       string            `json:"action"`
	Answer       string            `json:"answer"`
	JudgeV3      *bench.JudgeV3Out `json:"judge_v3"`
	Citations    []bench.Citation  `json:"citations"`
	GTInEvidence int               `json:"gt_in_evidence"`
	GTDocsTotal  int               `json:"gt_docs_total"`
	Tokens       bench.TokenUsage  `json:"tokens"`
	LatencyMS    int64             `json:"latency_ms"`
}

type hashedFile struct {
	Path   string `json:"path"`
	SHA256 string `json:"sha256"`
	Rows   int    `json:"rows,omitempty"`
}

type runStatus struct {
	SchemaVersion string                     `json:"schema_version"`
	Status        string                     `json:"status"`
	StartedAt     string                     `json:"started_at"`
	UpdatedAt     string                     `json:"updated_at"`
	FinishedAt    string                     `json:"finished_at,omitempty"`
	TotalRows     int                        `json:"total_rows"`
	CompletedRows int                        `json:"completed_rows"`
	FailedRows    int                        `json:"failed_rows"`
	Rows          map[string]json.RawMessage `json:"rows"`
	Error         string                     `json:"error,omitempty"`
}

type runManifest struct {
	SchemaVersion    string                `json:"schema_version"`
	GeneratedAt      string                `json:"generated_at"`
	Questions        hashedFile            `json:"questions"`
	Config           hashedFile            `json:"config"`
	DB               hashedFile            `json:"db"`
	DBEntriesSHA256  string                `json:"db_entries_sha256"`
	BaselineManifest hashedFile            `json:"baseline_manifest"`
	BaselineInputs   map[string]hashedFile `json:"baseline_inputs"`
	Results          map[string]hashedFile `json:"results"`
	Scripts          map[string]hashedFile `json:"scripts"`
	Parameters       map[string]any        `json:"parameters"`
}

type frozenManifest struct {
	Questions       hashedFile     `json:"questions"`
	Config          hashedFile     `json:"config"`
	DBEntriesSHA256 string         `json:"db_entries_sha256"`
	Parameters      map[string]any `json:"parameters"`
}

func main() {
	_, sourceFile, _, _ := runtime.Caller(0)
	scriptDir := filepath.Dir(sourceFile)
	repoRoot := filepath.Dir(filepath.Dir(scriptDir))
	var opts probeOptions
	flag.StringVar(&opts.questionsPath, "questions", filepath.Join(repoRoot, "bench-results/react-auto-128k-probe/questions-3.jsonl"), "Gate A question JSONL")
	flag.StringVar(&opts.configPath, "config", filepath.Join(repoRoot, "config-step-128k-sse.toml"), "TOML config")
	flag.StringVar(&opts.dbPath, "db", filepath.Join(repoRoot, "bench.db"), "SQLite database")
	flag.StringVar(&opts.server, "server", "http://127.0.0.1:8096", "QAQ server URL")
	flag.StringVar(&opts.token, "token", "bench-token", "QAQ bearer token")
	flag.StringVar(&opts.baselineDir, "baseline-dir", "<QAQ_RESULTS>/bench-results/react-auto-128k-probe", "frozen CLI baseline directory")
	flag.StringVar(&opts.outputDir, "output-dir", "<QAQ_RESULTS>/bench-results/plugin-query-probe", "probe output directory")
	flag.BoolVar(&opts.force, "force", false, "overwrite existing probe outputs")
	flag.Parse()

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if err := runProbe(ctx, opts, scriptDir); err != nil {
		fmt.Fprintln(os.Stderr, "plugin-query-probe:", err)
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
	if cfg.Prompt.GenVersion != prompt.VersionGen || cfg.Prompt.L4Format != prompt.L4FormatBaseline || cfg.Prompt.EvidenceOrder != prompt.EvidenceOrderFuseDesc {
		return fmt.Errorf("probe requires gen-v2 + baseline L4 + fuse_desc")
	}
	questions, err := bench.LoadQuestions(opts.questionsPath)
	if err != nil {
		return fmt.Errorf("load questions: %w", err)
	}
	if len(questions) == 0 {
		return fmt.Errorf("question set is empty")
	}
	questionsHash, err := hashFile(opts.questionsPath)
	if err != nil {
		return fmt.Errorf("hash questions: %w", err)
	}
	configHash, err := hashFile(opts.configPath)
	if err != nil {
		return fmt.Errorf("hash config: %w", err)
	}
	dbHash, err := hashFile(opts.dbPath)
	if err != nil {
		return fmt.Errorf("hash db: %w", err)
	}
	dbEntriesHash, err := bench.EvidenceDBEntriesSHA256(opts.dbPath)
	if err != nil {
		return fmt.Errorf("hash db entries: %w", err)
	}
	scripts, err := scriptHashes(scriptDir)
	if err != nil {
		return err
	}
	baselines, baselineHashes, err := loadBaselines(opts.baselineDir, questions)
	if err != nil {
		return err
	}
	baselineManifestHash, err := validateBaselineManifest(opts.baselineDir, cfg, questionsHash, configHash, dbEntriesHash)
	if err != nil {
		return err
	}

	tools := client.NewToolClient(opts.server, opts.token, "")
	projects := make(map[string]string)
	projectRows, projectErr := tools.Projects(ctx)
	if projectErr != nil {
		return fmt.Errorf("list projects: %w", projectErr)
	}
	for _, project := range projectRows {
		projects[project.ID] = project.Name
	}
	generator := llm.NewFromConfig(cfg.LLM)
	generator.Stream = cfg.LLM.Stream
	planner := llm.NewFromConfig(cfg.LLM)
	planner.Stream = cfg.LLM.Stream
	judge := bench.NewJudgeV3FromConfig(cfg.LLM)
	judge.SetStream(cfg.LLM.Stream)

	if err := os.MkdirAll(filepath.Join(opts.outputDir, "rows"), 0o755); err != nil {
		return err
	}
	status := &runStatus{
		SchemaVersion: "plugin-query-probe-status-v1", Status: "running",
		StartedAt: time.Now().UTC().Format(time.RFC3339Nano), UpdatedAt: time.Now().UTC().Format(time.RFC3339Nano),
		TotalRows: len(questions) * 2, Rows: make(map[string]json.RawMessage),
	}
	defer func() {
		if retErr != nil && status.Status == "running" {
			status.Status = "error"
			status.Error = retErr.Error()
			status.UpdatedAt = time.Now().UTC().Format(time.RFC3339Nano)
			_ = writeJSONAtomic(filepath.Join(opts.outputDir, "run-status.json"), status)
		}
	}()
	if err := writeJSONAtomic(filepath.Join(opts.outputDir, "run-status.json"), status); err != nil {
		return err
	}

	rowsByMode := make(map[string][]pluginProbeResult)
	for _, mode := range []string{"A", "B"} {
		for _, q := range questions {
			baseline, ok := baselines[mode][q.ID]
			if !ok {
				return fmt.Errorf("missing baseline mode %s qid %s", mode, q.ID)
			}
			plugin := NewKBQueryPlugin(opts.server, opts.token, q.Domains(), mode == "B")
			outcome := runPluginReact(ctx, q, mode, plugin, planner, projects, cfg)
			row := pluginProbeResult{
				SchemaVersion: "plugin-query-probe-result-v1", Mode: mode, QID: q.ID, Question: q.Question,
				BaselineAnswer: baseline.Answer, BaselineJudgeV3: baseline.JudgeV3, BaselineCitations: baseline.Citations,
				BaselineGTInEvidence: baseline.GTInEvidence, BaselineGTDocsTotal: baseline.GTDocsTotal,
				BaselineTokens: baseline.Tokens, BaselineLatencyMS: baseline.LatencyMS,
				EvidenceRefs: outcome.EvidenceRefs, PlannerTokens: outcome.PlannerTokens,
				PlannerLatencyMS: outcome.PlannerLatencyMS, LoopLatencyMS: outcome.LoopLatencyMS,
				PlannerCalls: outcome.PlannerCalls, QueryCount: outcome.QueryCount, ToolCalls: outcome.ToolCalls,
				EvidenceCount: outcome.EvidenceCount, RawPoolSize: outcome.RawPoolSize, QualifiedPoolSize: outcome.QualifiedPoolSize,
				ExitReason: outcome.ExitReason, PlannerFinishReason: outcome.PlannerFinishReason, RemainingGaps: outcome.RemainingGaps,
				CoveredAspects: outcome.CoveredAspects, EarlyExit: outcome.EarlyExit,
				BudgetExhausted: outcome.BudgetExhausted, ExhaustedBudget: outcome.ExhaustedBudget,
				NoNewEvidenceStops: outcome.NoNewEvidenceStops, QueryDrift: outcome.QueryDrift,
				ScopeViolationRefs: outcome.ScopeViolationRefs, PlannerError: outcome.PlannerError, LoopError: outcome.LoopError,
				FollowupQueries: outcome.FollowupQueries, PlannerPromptSHA256: outcome.PlannerPromptSHA256,
				RunAt: time.Now().UTC().Format(time.RFC3339Nano),
			}
			if outcome.PlannerError != "" {
				row.Error = outcome.PlannerError
			}
			if outcome.LoopError != "" {
				if row.Error != "" {
					row.Error += "; "
				}
				row.Error += outcome.LoopError
			}
			applyGTStats(&row, q, outcome.Evidence)
			if row.Error == "" {
				system, user, promptSHA, err := assembleProbePrompt(q, mode, baseline.Action, outcome.Evidence, projects)
				if err != nil {
					row.Error = err.Error()
				} else {
					row.PromptSHA256 = promptSHA
					started := time.Now()
					generated, genErr := generator.ChatWithRetry(ctx, []llm.Message{{Role: "system", Content: system}, {Role: "user", Content: user}})
					row.LatencyMS = time.Since(started).Milliseconds()
					row.Tokens = bench.TokenUsage{Prompt: generated.PromptTokens, Completion: generated.CompletionTokens, Total: generated.TotalTokens, Cached: generated.CachedTokens}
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
					} else {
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
					}
				}
			}
			if err := recordRow(opts.outputDir, status, rowsByMode, row); err != nil {
				return err
			}
		}
	}

	resultHashes := make(map[string]hashedFile)
	for _, mode := range []string{"A", "B"} {
		path := filepath.Join(opts.outputDir, "plugin-mode"+mode+".jsonl")
		if err := writeJSONLAtomic(path, rowsByMode[mode]); err != nil {
			return err
		}
		hash, err := hashFile(path)
		if err != nil {
			return err
		}
		resultHashes["mode"+mode] = hashedFile{Path: absolutePath(path), SHA256: hash, Rows: len(rowsByMode[mode])}
	}
	manifest := runManifest{
		SchemaVersion: "plugin-query-probe-run-v1", GeneratedAt: time.Now().UTC().Format(time.RFC3339Nano),
		Questions: hashedFile{Path: absolutePath(opts.questionsPath), SHA256: questionsHash},
		Config:    hashedFile{Path: absolutePath(opts.configPath), SHA256: configHash},
		DB:        hashedFile{Path: absolutePath(opts.dbPath), SHA256: dbHash}, DBEntriesSHA256: dbEntriesHash,
		BaselineManifest: baselineManifestHash, BaselineInputs: baselineHashes, Results: resultHashes, Scripts: scripts,
		Parameters: map[string]any{
			"server": opts.server, "model": cfg.LLM.Model, "max_tokens": cfg.LLM.EffectiveMaxTokens(),
			"reasoning_effort": cfg.LLM.ReasoningEffort, "context_window": cfg.LLM.ContextWindow,
			"temperature": cfg.LLM.Temperature, "stream": cfg.LLM.Stream,
			"prompt_version": prompt.VersionGen, "l4_format": prompt.L4FormatBaseline, "evidence_order": prompt.EvidenceOrderFuseDesc,
			"max_planner_calls": maxPlannerCalls, "max_query_calls": maxQueryCalls, "max_evidence": maxEvidence,
			"react_loop_time_limit_ms": reactTimeLimit.Milliseconds(), "plugin": "kb-query", "tool": "query",
			"evidence_scope_filter": "question_domains", "baseline_evidence_scope_filter": "frozen_cli_top6_unfiltered",
		},
	}
	if err := writeJSONAtomic(filepath.Join(opts.outputDir, "run-manifest.json"), manifest); err != nil {
		return err
	}
	status.Status = "completed"
	if status.FailedRows > 0 {
		status.Status = "completed_with_errors"
	}
	status.FinishedAt = time.Now().UTC().Format(time.RFC3339Nano)
	status.UpdatedAt = status.FinishedAt
	if err := writeJSONAtomic(filepath.Join(opts.outputDir, "run-status.json"), status); err != nil {
		return err
	}
	fmt.Printf("wrote %d result files, %d row files, %d failed rows\n", len(resultHashes), len(status.Rows), status.FailedRows)
	if status.FailedRows > 0 {
		return fmt.Errorf("%d probe rows failed; see %s", status.FailedRows, filepath.Join(opts.outputDir, "run-status.json"))
	}
	return nil
}

func loadBaselines(dir string, questions []bench.Question) (map[string]map[string]baselineRow, map[string]hashedFile, error) {
	out := make(map[string]map[string]baselineRow)
	hashes := make(map[string]hashedFile)
	for _, mode := range []string{"A", "B"} {
		path := filepath.Join(dir, "probe-baseline-mode"+mode+".jsonl")
		file, err := os.Open(path)
		if err != nil {
			return nil, nil, fmt.Errorf("open baseline %s: %w", path, err)
		}
		rows := make(map[string]baselineRow)
		scanner := bufio.NewScanner(file)
		scanner.Buffer(make([]byte, 1<<20), 64<<20)
		for scanner.Scan() {
			text := strings.TrimSpace(scanner.Text())
			if text == "" {
				continue
			}
			var row baselineRow
			if err := json.Unmarshal([]byte(text), &row); err != nil {
				_ = file.Close()
				return nil, nil, fmt.Errorf("parse baseline %s: %w", path, err)
			}
			if row.QID == "" {
				_ = file.Close()
				return nil, nil, fmt.Errorf("baseline %s has empty qid", path)
			}
			if _, exists := rows[row.QID]; exists {
				_ = file.Close()
				return nil, nil, fmt.Errorf("baseline %s duplicate qid %s", path, row.QID)
			}
			rows[row.QID] = row
		}
		if err := scanner.Err(); err != nil {
			_ = file.Close()
			return nil, nil, err
		}
		_ = file.Close()
		for _, q := range questions {
			if _, ok := rows[q.ID]; !ok {
				return nil, nil, fmt.Errorf("baseline mode %s missing qid %s", mode, q.ID)
			}
		}
		hash, err := hashFile(path)
		if err != nil {
			return nil, nil, err
		}
		out[mode] = rows
		hashes["mode"+mode] = hashedFile{Path: absolutePath(path), SHA256: hash, Rows: len(rows)}
	}
	return out, hashes, nil
}

func validateBaselineManifest(dir string, cfg *config.Config, questionsHash, configHash, dbEntriesHash string) (hashedFile, error) {
	path := filepath.Join(dir, "run-manifest.json")
	data, err := os.ReadFile(path)
	if err != nil {
		return hashedFile{}, fmt.Errorf("read baseline manifest: %w", err)
	}
	var manifest frozenManifest
	if err := json.Unmarshal(data, &manifest); err != nil {
		return hashedFile{}, fmt.Errorf("parse baseline manifest: %w", err)
	}
	if manifest.Questions.SHA256 != questionsHash {
		return hashedFile{}, fmt.Errorf("baseline questions hash mismatch: %s != %s", manifest.Questions.SHA256, questionsHash)
	}
	if manifest.Config.SHA256 != configHash {
		return hashedFile{}, fmt.Errorf("baseline config hash mismatch: %s != %s", manifest.Config.SHA256, configHash)
	}
	if manifest.DBEntriesSHA256 != dbEntriesHash {
		return hashedFile{}, fmt.Errorf("baseline db entries hash mismatch: %s != %s", manifest.DBEntriesSHA256, dbEntriesHash)
	}
	expected := map[string]any{
		"model": cfg.LLM.Model, "max_tokens": cfg.LLM.EffectiveMaxTokens(), "reasoning_effort": cfg.LLM.ReasoningEffort,
		"context_window": cfg.LLM.ContextWindow, "temperature": cfg.LLM.Temperature, "stream": cfg.LLM.Stream,
		"prompt_version": prompt.VersionGen, "l4_format": prompt.L4FormatBaseline, "evidence_order": prompt.EvidenceOrderFuseDesc,
	}
	for key, want := range expected {
		got, ok := manifest.Parameters[key]
		if !ok || !parameterEqual(got, want) {
			return hashedFile{}, fmt.Errorf("baseline parameter %s mismatch: %v != %v", key, got, want)
		}
	}
	sum := sha256.Sum256(data)
	return hashedFile{Path: absolutePath(path), SHA256: hex.EncodeToString(sum[:])}, nil
}

func parameterEqual(got, want any) bool {
	switch value := want.(type) {
	case int:
		parsed, err := strconv.ParseFloat(fmt.Sprint(got), 64)
		return err == nil && parsed == float64(value)
	case float64:
		parsed, err := strconv.ParseFloat(fmt.Sprint(got), 64)
		return err == nil && parsed == value
	case string:
		return fmt.Sprint(got) == value
	case bool:
		return fmt.Sprint(got) == strconv.FormatBool(value)
	default:
		return fmt.Sprint(got) == fmt.Sprint(want)
	}
}

func recordRow(outputDir string, status *runStatus, rowsByMode map[string][]pluginProbeResult, row pluginProbeResult) error {
	path := filepath.Join(outputDir, "rows", safeRowName(row.Mode+"-"+row.QID)+".json")
	if err := writeJSONAtomic(path, row); err != nil {
		return err
	}
	rowsByMode[row.Mode] = append(rowsByMode[row.Mode], row)
	key := row.Mode + "/" + row.QID
	status.Rows[key] = json.RawMessage(mustJSON(row))
	status.UpdatedAt = time.Now().UTC().Format(time.RFC3339Nano)
	if row.Error != "" {
		status.FailedRows++
	} else {
		status.CompletedRows++
	}
	return writeJSONAtomic(filepath.Join(outputDir, "run-status.json"), status)
}

func preflightOutputs(opts probeOptions) error {
	outputAbs, _ := filepath.Abs(opts.outputDir)
	baselineAbs, _ := filepath.Abs(opts.baselineDir)
	if pathsOverlap(outputAbs, baselineAbs) {
		return fmt.Errorf("output dir must not overlap frozen baseline dir")
	}
	targets := []string{
		filepath.Join(opts.outputDir, "run-status.json"), filepath.Join(opts.outputDir, "run-manifest.json"),
		filepath.Join(opts.outputDir, "plugin-modeA.jsonl"), filepath.Join(opts.outputDir, "plugin-modeB.jsonl"),
		filepath.Join(opts.outputDir, "summary.json"), filepath.Join(opts.outputDir, "COMPARE.md"),
	}
	if entries, err := os.ReadDir(filepath.Join(opts.outputDir, "rows")); err == nil && len(entries) > 0 && !opts.force {
		return fmt.Errorf("output exists: %s (use --force to overwrite)", filepath.Join(opts.outputDir, "rows"))
	}
	if opts.force {
		return nil
	}
	for _, target := range targets {
		if _, err := os.Stat(target); err == nil {
			return fmt.Errorf("output exists: %s (use --force to overwrite)", target)
		} else if !os.IsNotExist(err) {
			return err
		}
	}
	return nil
}

func pathsOverlap(a, b string) bool {
	a = strings.TrimSuffix(strings.ToLower(filepath.Clean(a)), string(os.PathSeparator))
	b = strings.TrimSuffix(strings.ToLower(filepath.Clean(b)), string(os.PathSeparator))
	return a == b || strings.HasPrefix(a, b+string(os.PathSeparator)) || strings.HasPrefix(b, a+string(os.PathSeparator))
}

func safeRowName(value string) string {
	return strings.Map(func(r rune) rune {
		if r == '/' || r == '\\' || r == ':' {
			return '_'
		}
		return r
	}, value)
}

func scriptHashes(scriptDir string) (map[string]hashedFile, error) {
	out := make(map[string]hashedFile)
	for _, name := range []string{"main.go", "plugin.go", "query.go", "probe.go", "react.go", "plugin_test.go", "analyze.py"} {
		path := filepath.Join(scriptDir, name)
		hash, err := hashFile(path)
		if err != nil {
			return nil, fmt.Errorf("hash script %s: %w", name, err)
		}
		out[name] = hashedFile{Path: absolutePath(path), SHA256: hash}
	}
	return out, nil
}

func hashFile(path string) (string, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:]), nil
}

func absolutePath(path string) string {
	abs, err := filepath.Abs(path)
	if err == nil {
		return abs
	}
	return path
}

func mustJSON(value any) string {
	data, err := json.Marshal(value)
	if err != nil {
		return "{}"
	}
	return string(data)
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

func writeJSONLAtomic(path string, rows []pluginProbeResult) error {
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
