package bench

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	"time"

	"github.com/Yorha9e/qaq-agent/internal/client"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/credit"
	"github.com/Yorha9e/qaq-agent/internal/gov"
	"github.com/Yorha9e/qaq-agent/internal/model"
	"github.com/Yorha9e/qaq-agent/internal/signals"
)

type govBenchV2Meta struct {
	CaseID              string   `json:"case_id"`
	Intent              string   `json:"intent"`
	DocPath             string   `json:"doc_path"`
	AnchorCommit        string   `json:"anchor_commit"`
	HeadCommit          string   `json:"head_commit"`
	ReferenceState      string   `json:"reference_state"`
	ReferenceConflict   bool     `json:"reference_conflict"`
	CurrentDocAvailable bool     `json:"current_doc_available"`
	CurrentDocRefs      []string `json:"current_doc_refs"`
	StaleDocRefs        []string `json:"stale_doc_refs"`
	ConflictDocPair     []string `json:"conflict_doc_pair"`
	GroundTruthRefs     []string `json:"ground_truth_refs"`
}

type govBenchV2Candidate struct {
	Ref                  string              `json:"ref"`
	Doc                  string              `json:"doc"`
	ChunkID              string              `json:"chunk_id"`
	EntryIDs             []string            `json:"entry_ids"`
	SourceType           string              `json:"source_type"`
	Alias                bool                `json:"alias"`
	Scope                string              `json:"scope"`
	ProjectID            string              `json:"project_id"`
	Status               string              `json:"status"`
	AnchorState          string              `json:"anchor_state"`
	Conflict             bool                `json:"conflict"`
	Trust                gov.Trust           `json:"trust"`
	Liveness             string              `json:"liveness"`
	ManifestMachineState string              `json:"manifest_machine_state"`
	ManifestHumanLabel   string              `json:"manifest_human_label"`
	NormSim              float64             `json:"norm_sim"`
	BaselineFuse         float64             `json:"baseline_fuse"`
	GT                   bool                `json:"gt"`
	Noise                bool                `json:"noise"`
	OutDomainByProject   bool                `json:"out_of_domain_by_project_id"`
	Fuses                map[string]gov.Fuse `json:"fuses"`
}

type govBenchV2Arm struct {
	Refs                 []string       `json:"refs"`
	ScoreMode            string         `json:"score_mode"`
	GT                   bool           `json:"gt"`
	Selected             int            `json:"selected"`
	CurrentExpected      int            `json:"current_expected"`
	CurrentHit           int            `json:"current_hit"`
	StaleExpected        int            `json:"stale_expected"`
	StaleHit             int            `json:"stale_hit"`
	ConflictDocEvidence  int            `json:"conflict_doc_evidence"`
	ConflictFlagEvidence int            `json:"conflict_flag_evidence"`
	OutDomainByProject   int            `json:"out_of_domain_by_project_id"`
	Noise                int            `json:"noise"`
	DropReasons          map[string]int `json:"drop_reasons"`
}

type govBenchV2Question struct {
	ID         string                   `json:"id"`
	Question   string                   `json:"question"`
	Domains    []string                 `json:"domains"`
	ExpectRefs []string                 `json:"expect_refs"`
	Gov        govBenchV2Meta           `json:"gov"`
	PoolSize   int                      `json:"pool_size"`
	Prefilter  map[string]int           `json:"prefilter_drops"`
	Candidates []govBenchV2Candidate    `json:"candidates"`
	Arms       map[string]govBenchV2Arm `json:"arms"`
}

type govBenchV2Run struct {
	ManifestKind  string               `json:"manifest_kind"`
	ManifestPath  string               `json:"manifest_path"`
	ConflictScope string               `json:"conflict_scope"`
	Summary       GovFuseScan          `json:"summary"`
	Questions     []govBenchV2Question `json:"questions"`
}

type govBenchV2Export struct {
	SchemaVersion string          `json:"schema_version"`
	GeneratedAt   string          `json:"generated_at"`
	Questions     int             `json:"questions"`
	Runs          []govBenchV2Run `json:"runs"`
}

func TestGovBenchV2AnalysisExport(t *testing.T) {
	if testing.Short() {
		// live 导出需要 8098 服务端：短跑模式（tools/overlay_check.py）只校验
		// overlay 的编译与离线用例，不跑 live 采集。
		t.Skip("live export 需要 8098 服务端；用 go test -overlay=...（不带 -short）跑完整采集")
	}
	wd, err := os.Getwd()
	if err != nil {
		t.Fatal(err)
	}
	root := filepath.Clean(filepath.Join(wd, "..", "..", "..", "gov-bench-v2"))
	if v := strings.TrimSpace(os.Getenv("GOV_BENCH_ROOT")); v != "" {
		root = v
	}
	cfg, err := config.Load(filepath.Join(root, "qaqd.toml"))
	if err != nil {
		t.Fatal(err)
	}
	questions, err := LoadQuestions(filepath.Join(root, "questions", "gov-bench-v2.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	metas, err := loadGovBenchV2Metas(filepath.Join(root, "questions", "gov-bench-v2.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	conflictDocs, err := loadGovBenchV2ConflictDocs(filepath.Join(root, "labels", "reference-labels.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	tools := client.NewToolClient("http://127.0.0.1:8098", "gov-bench-v2-token", "")
	pools, err := RetrieveGovProbePools(context.Background(), tools, questions, ClaimsModeB, 20, 3)
	if err != nil {
		t.Fatal(err)
	}
	lambdas := []float64{0}
	out := govBenchV2Export{
		SchemaVersion: "gov-bench-v2-per-question-export-v1",
		GeneratedAt:   time.Now().UTC().Format(time.RFC3339),
		Questions:     len(questions),
		Runs:          []govBenchV2Run{},
	}
	for _, spec := range []struct {
		kind  string
		file  string
		scope ConflictScope
	}{
		{"machine", "gov-manifest-machine.jsonl", ConflictScopePreserve},
		{"reference", "gov-manifest-reference.jsonl", ConflictScopePreserve},
		// 敏感性对照臂：文档级硬删（doc scope）——用于报告 §6.5 的质量代价
		// （GT / pair / dual / noise）。**不是主结论口径**。
		{"reference_doc_scope", "gov-manifest-reference.jsonl", ConflictScopeDoc},
	} {
		manifestPath := filepath.Join(root, "manifest", spec.file)
		manifests, err := gov.LoadManifestJSONL(manifestPath)
		if err != nil {
			t.Fatal(err)
		}
		byPath := make(map[string]gov.Manifest, len(manifests))
		for i := range manifests {
			m := manifests[i]
			if err := m.Normalize(); err != nil {
				t.Fatal(err)
			}
			byPath[m.DocPath] = m
		}
		scan, err := ScanGovFuseWithOptions(cfg, pools, manifests, nil, ClaimsModeB, lambdas, GovProbeOptions{ConflictScope: spec.scope})
		if err != nil {
			t.Fatal(err)
		}
		run := govBenchV2Run{
			ManifestKind:  spec.kind,
			ManifestPath:  manifestPath,
			ConflictScope: string(spec.scope),
			Summary:       scan,
			Questions:     []govBenchV2Question{},
		}
		for _, p := range pools {
			q := p.Question
			meta := metas[q.ID]
			candidates, pre := buildGovProbeCandidates(cfg, credit.NewCalculator(cfg), q, p.Hits, byPath, nil, ClaimsModeB, signals.QualModeBeta, spec.scope)
			ecs := make([]govBenchV2Candidate, 0, len(candidates))
			for i := range candidates {
				c := &candidates[i]
				sourceType := strings.TrimSpace(c.hit.Meta.SourceType)
				if sourceType == "" {
					sourceType = c.manifest.Trust.Registration.SourceType
				}
				ec := govBenchV2Candidate{
					Ref:                  c.hit.Meta.SourceRef,
					Doc:                  c.manifest.DocPath,
					ChunkID:              c.hit.ChunkID,
					EntryIDs:             c.hit.EntryIDs,
					SourceType:           sourceType,
					Alias:                c.hit.Meta.Alias,
					Scope:                c.hit.Meta.Scope,
					ProjectID:            c.hit.Meta.ProjectID,
					Status:               c.hit.Meta.Status,
					AnchorState:          c.hit.Meta.AnchorState,
					Conflict:             c.hit.Meta.Conflict,
					Trust:                c.trust,
					Liveness:             c.liveness,
					ManifestMachineState: c.manifest.Liveness.MachineState,
					ManifestHumanLabel:   c.manifest.Liveness.HumanLabel,
					NormSim:              c.normSim,
					BaselineFuse:         c.baselineFuse,
					GT:                   c.gt,
					Noise:                !c.gt && c.normSim < 0.5,
					OutDomainByProject:   len(q.Domains()) > 0 && !govBenchV2ProjectAllowed(c.hit.Meta.ProjectID, q.Domains()),
					Fuses:                map[string]gov.Fuse{},
				}
				for _, lambda := range lambdas {
					ec.Fuses[fmt.Sprintf("%.1f", lambda)] = gov.FuseV0(gov.FuseInput{
						BaseSim: c.normSim, Trust: &c.trust, LivenessState: c.liveness,
						Qualified: true, Deprecated: c.hit.Meta.Status == model.StatusDeprecated,
						AnchorResolvable: c.hit.Meta.AnchorState != model.AnchorUnresolved,
						CurrentIntent:    gov.IsCurrentIntent(q.Question), UnresolvedConflict: c.unresolvedConflict(),
						TrustWeight: lambda,
					})
				}
				ecs = append(ecs, ec)
			}
			qOut := govBenchV2Question{
				ID: q.ID, Question: q.Question, Domains: q.Domains(), ExpectRefs: q.ExpectRefs,
				Gov: meta, PoolSize: p.PoolSize,
				Prefilter: map[string]int{
					gov.DropDeprecated:       pre.Deprecated,
					gov.DropAnchorUnresolved: pre.AnchorUnresolved,
					gov.DropNotQualified:     pre.NotQualified,
				},
				Candidates: ecs,
				Arms:       map[string]govBenchV2Arm{},
			}
			baseline := append([]govProbeCandidate(nil), candidates...)
			sort.SliceStable(baseline, func(i, j int) bool {
				if baseline[i].baselineFuse != baseline[j].baselineFuse {
					return baseline[i].baselineFuse > baseline[j].baselineFuse
				}
				return baseline[i].hit.Meta.SourceRef < baseline[j].hit.Meta.SourceRef
			})
			baseline = topGovCandidates(baseline, 6)
			baselineArm := makeGovBenchV2Arm(q, meta, baseline, conflictDocs)
			baselineArm.ScoreMode = ScoreModeBaseline
			qOut.Arms["baseline"] = baselineArm

			gated := govBenchV2GatedBaselineTop(candidates, q)
			gatedArm := makeGovBenchV2Arm(q, meta, gated, conflictDocs)
			gatedArm.ScoreMode = ScoreModeCreditFuseGated
			qOut.Arms["gated_baseline"] = gatedArm

			for _, lambda := range lambdas {
				selected := govBenchV2TopForLambda(candidates, q, lambda)
				arm := makeGovBenchV2Arm(q, meta, selected, conflictDocs)
				arm.ScoreMode = ScoreModeGov(lambda)
				qOut.Arms[fmt.Sprintf("lambda_%.1f", lambda)] = arm
			}
			run.Questions = append(run.Questions, qOut)
		}
		out.Runs = append(out.Runs, run)
	}
	data, err := json.MarshalIndent(out, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(root, "results", "per-question-export.json")
	// F12：默认**拒绝覆盖**已发布的逐题导出文件——它是上一轮报告/校验的输入，
	// 被静默覆盖会让 report.md / final-validation.json 与产物脱节。
	// 显式重跑必须自己声明：GOV_BENCH_ALLOW_OVERWRITE=1。
	if _, err := os.Stat(path); err == nil {
		if os.Getenv("GOV_BENCH_ALLOW_OVERWRITE") != "1" {
			t.Fatalf("refusing to overwrite published export %s；显式重跑请设置 GOV_BENCH_ALLOW_OVERWRITE=1", path)
		}
		t.Logf("GOV_BENCH_ALLOW_OVERWRITE=1：覆盖已发布导出 %s", path)
	}
	if err := os.WriteFile(path, data, 0o644); err != nil {
		t.Fatal(err)
	}
	// 记录导出指纹：后续产物（analysis/report/validation）据此确认读的是同一份导出。
	sum := sha256.Sum256(data)
	manifest := map[string]any{
		"schema_version": "gov-bench-v2-export-fingerprint-v1",
		"file":           "results/per-question-export.json",
		"sha256":         hex.EncodeToString(sum[:]),
		"bytes":          len(data),
		"questions":      out.Questions,
		"runs":           len(out.Runs),
		"manifest_kinds": []string{"machine", "reference"},
		"generated_at":   out.GeneratedAt,
	}
	fingerprint, err := json.MarshalIndent(manifest, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	fpPath := filepath.Join(root, "results", "per-question-export.fingerprint.json")
	if err := os.WriteFile(fpPath, fingerprint, 0o644); err != nil {
		t.Fatal(err)
	}
	t.Logf("wrote %s (%d bytes), sha256=%s", path, len(data), hex.EncodeToString(sum[:]))
}

func loadGovBenchV2Metas(path string) (map[string]govBenchV2Meta, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	out := map[string]govBenchV2Meta{}
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var row struct {
			ID  string         `json:"id"`
			Gov govBenchV2Meta `json:"gov"`
		}
		if err := json.Unmarshal([]byte(line), &row); err != nil {
			return nil, err
		}
		out[row.ID] = row.Gov
	}
	return out, nil
}

func loadGovBenchV2ConflictDocs(path string) (map[string]bool, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	out := map[string]bool{}
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var row struct {
			DocPath  string `json:"doc_path"`
			Conflict bool   `json:"reference_conflict"`
		}
		if err := json.Unmarshal([]byte(line), &row); err != nil {
			return nil, err
		}
		out[row.DocPath] = row.Conflict
	}
	return out, nil
}

func govBenchV2ProjectAllowed(project string, domains []string) bool {
	for _, d := range domains {
		if project == d {
			return true
		}
	}
	return false
}

func govBenchV2GatedBaselineTop(in []govProbeCandidate, q Question) []govProbeCandidate {
	out := append([]govProbeCandidate(nil), in...)
	for i := range out {
		c := &out[i]
		c.fuse = gov.FuseV0(gov.FuseInput{
			BaseSim: c.normSim, Trust: &c.trust, LivenessState: c.liveness,
			Qualified: true, Deprecated: c.hit.Meta.Status == model.StatusDeprecated,
			AnchorResolvable: c.hit.Meta.AnchorState != model.AnchorUnresolved,
			CurrentIntent:    gov.IsCurrentIntent(q.Question), UnresolvedConflict: c.unresolvedConflict(),
			TrustWeight: 0,
		})
	}
	eligible := make([]govProbeCandidate, 0, len(out))
	for _, c := range out {
		if c.fuse.Eligible {
			eligible = append(eligible, c)
		}
	}
	sort.SliceStable(eligible, func(i, j int) bool {
		if eligible[i].baselineFuse != eligible[j].baselineFuse {
			return eligible[i].baselineFuse > eligible[j].baselineFuse
		}
		return eligible[i].hit.Meta.SourceRef < eligible[j].hit.Meta.SourceRef
	})
	return topGovCandidates(eligible, 6)
}

func govBenchV2TopForLambda(in []govProbeCandidate, q Question, lambda float64) []govProbeCandidate {
	out := append([]govProbeCandidate(nil), in...)
	for i := range out {
		c := &out[i]
		c.fuse = gov.FuseV0(gov.FuseInput{
			BaseSim: c.normSim, Trust: &c.trust, LivenessState: c.liveness,
			Qualified: true, Deprecated: c.hit.Meta.Status == model.StatusDeprecated,
			AnchorResolvable: c.hit.Meta.AnchorState != model.AnchorUnresolved,
			CurrentIntent:    gov.IsCurrentIntent(q.Question), UnresolvedConflict: c.unresolvedConflict(),
			TrustWeight: lambda,
		})
	}
	eligible := make([]govProbeCandidate, 0, len(out))
	for _, c := range out {
		if c.fuse.Eligible {
			eligible = append(eligible, c)
		}
	}
	sort.SliceStable(eligible, func(i, j int) bool {
		if eligible[i].fuse.FinalScore != eligible[j].fuse.FinalScore {
			return eligible[i].fuse.FinalScore > eligible[j].fuse.FinalScore
		}
		return eligible[i].hit.Meta.SourceRef < eligible[j].hit.Meta.SourceRef
	})
	return topGovCandidates(eligible, 6)
}

func makeGovBenchV2Arm(q Question, meta govBenchV2Meta, selected []govProbeCandidate, conflictDocs map[string]bool) govBenchV2Arm {
	arm := govBenchV2Arm{
		Refs: []string{}, GT: anyGovGT(selected), Selected: len(selected),
		CurrentExpected: len(meta.CurrentDocRefs), StaleExpected: len(meta.StaleDocRefs),
		DropReasons: map[string]int{},
	}
	currentHit := map[string]bool{}
	staleHit := map[string]bool{}
	for _, c := range selected {
		doc := docPrefix(c.hit.Meta.SourceRef)
		arm.Refs = append(arm.Refs, c.hit.Meta.SourceRef)
		for _, ref := range meta.CurrentDocRefs {
			if doc == ref {
				currentHit[ref] = true
			}
		}
		for _, ref := range meta.StaleDocRefs {
			if doc == ref {
				staleHit[ref] = true
			}
		}
		if conflictDocs[doc] {
			arm.ConflictDocEvidence++
		}
		if c.conflict {
			arm.ConflictFlagEvidence++
		}
		if len(q.Domains()) > 0 && !govBenchV2ProjectAllowed(c.hit.Meta.ProjectID, q.Domains()) {
			arm.OutDomainByProject++
		}
		if !c.gt && c.normSim < 0.5 {
			arm.Noise++
		}
	}
	arm.CurrentHit = len(currentHit)
	arm.StaleHit = len(staleHit)
	return arm
}
