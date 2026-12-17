package bench

import (
	"context"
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

type govBenchExportMeta struct {
	CaseID            string   `json:"case_id"`
	Intent            string   `json:"intent"`
	DocPath           string   `json:"doc_path"`
	AnchorCommit      string   `json:"anchor_commit"`
	HeadCommit        string   `json:"head_commit"`
	ReferenceState    string   `json:"reference_state"`
	ReferenceConflict bool     `json:"reference_conflict"`
	EvidenceCommits   []string `json:"evidence_commits"`
	CurrentRefs       []string `json:"current_refs"`
	StaleRefs         []string `json:"stale_refs"`
}

type govBenchExportCandidate struct {
	Ref                  string             `json:"ref"`
	Doc                  string             `json:"doc"`
	ChunkID              string             `json:"chunk_id"`
	EntryIDs             []string           `json:"entry_ids"`
	SourceType           string             `json:"source_type"`
	Alias                bool               `json:"alias"`
	Scope                string             `json:"scope"`
	ProjectID            string             `json:"project_id"`
	Status               string             `json:"status"`
	AnchorState          string             `json:"anchor_state"`
	Conflict             bool               `json:"conflict"`
	Trust                gov.Trust          `json:"trust"`
	Liveness             string             `json:"liveness"`
	ManifestMachineState string             `json:"manifest_machine_state"`
	ManifestHumanLabel   string             `json:"manifest_human_label"`
	NormSim              float64            `json:"norm_sim"`
	BaselineFuse         float64            `json:"baseline_fuse"`
	GT                   bool               `json:"gt"`
	Noise                bool               `json:"noise"`
	Crosstalk            bool               `json:"crosstalk_builtin"`
	OutDomain            bool               `json:"out_of_domain_builtin"`
	CrosstalkByProject   bool               `json:"crosstalk_by_project_id"`
	OutDomainByProject   bool               `json:"out_of_domain_by_project_id"`
	Fuses                map[string]gov.Fuse `json:"fuses"`
}

type govBenchExportArm struct {
	Refs                  []string `json:"refs"`
	// ScoreMode 显式区分三个层次的打分口径：
	//   - baseline_credit_fuse：原 credit fuse，**无** Gov 资格门；
	//   - credit_fuse_gated：原 credit fuse + Gov 资格门（只换门、不换公式）；
	//   - gov_fuse_v0(λ=…)：Gov 资格门 + V0 公式。
	// 没有这一列，baseline→λ=0 的差异无法归因（同时变了公式和门）。
	ScoreMode             string   `json:"score_mode"`
	GT                    bool     `json:"gt"`
	Selected              int      `json:"selected"`
	CurrentExpected       int      `json:"current_expected"`
	CurrentHit            int      `json:"current_hit"`
	StaleExpected         int      `json:"stale_expected"`
	StaleHit              int      `json:"stale_hit"`
	ConflictDocEvidence   int      `json:"conflict_doc_evidence"`
	ConflictFlagEvidence  int      `json:"conflict_flag_evidence"`
	Crosstalk             bool     `json:"crosstalk_builtin"`
	OutDomain             int      `json:"out_of_domain_builtin"`
	OutDomainByProject    int      `json:"out_of_domain_by_project_id"`
	Noise                 int      `json:"noise"`
	DropReasons           map[string]int `json:"drop_reasons"`
}

type govBenchExportQuestion struct {
	ID           string                  `json:"id"`
	Question     string                  `json:"question"`
	Domains      []string                `json:"domains"`
	ExpectRefs   []string                `json:"expect_refs"`
	Gov          govBenchExportMeta      `json:"gov"`
	PoolSize     int                     `json:"pool_size"`
	Prefilter    map[string]int          `json:"prefilter_drops"`
	Candidates   []govBenchExportCandidate `json:"candidates"`
	Arms         map[string]govBenchExportArm `json:"arms"`
}

type govBenchExportRun struct {
	ManifestKind string                    `json:"manifest_kind"`
	ManifestPath string                    `json:"manifest_path"`
	ConflictScope string                   `json:"conflict_scope"`
	Summary      GovFuseScan               `json:"summary"`
	Questions    []govBenchExportQuestion  `json:"questions"`
}

type govBenchExport struct {
	SchemaVersion string               `json:"schema_version"`
	GeneratedAt   string               `json:"generated_at"`
	Questions     int                  `json:"questions"`
	Runs          []govBenchExportRun  `json:"runs"`
}

func TestGovBenchV1AnalysisExport(t *testing.T) {
	wd, err := os.Getwd()
	if err != nil {
		t.Fatal(err)
	}
	root := filepath.Clean(filepath.Join(wd, "..", "..", "..", "gov-bench-v1"))
	if v := strings.TrimSpace(os.Getenv("GOV_BENCH_ROOT")); v != "" {
		root = v
	}
	cfg, err := config.Load(filepath.Join(root, "qaqd.toml"))
	if err != nil {
		t.Fatal(err)
	}
	questions, err := LoadQuestions(filepath.Join(root, "questions", "gov-bench-v1.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	metas, err := loadGovBenchMetas(filepath.Join(root, "questions", "gov-bench-v1.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	conflictDocs, err := loadGovBenchConflictDocs(filepath.Join(root, "labels", "reference-labels.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	tools := client.NewToolClient("http://127.0.0.1:8097", "gov-bench-token", "")
	pools, err := RetrieveGovProbePools(context.Background(), tools, questions, ClaimsModeB, 20, 3)
	if err != nil {
		t.Fatal(err)
	}
	lambdas := []float64{0, 0.1, 0.2, 0.4, 0.8}
	out := govBenchExport{
		SchemaVersion: "gov-bench-v1-per-question-export-v1",
		GeneratedAt:   time.Now().UTC().Format(time.RFC3339),
		Questions:     len(questions),
		Runs:          []govBenchExportRun{},
	}
	for _, spec := range []struct {
		kind string
		file string
	}{
		{"machine", "gov-manifest-machine.jsonl"},
		{"reference", "gov-manifest-reference.jsonl"},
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
		scan, err := ScanGovFuseWithOptions(cfg, pools, manifests, nil, ClaimsModeB, lambdas, GovProbeOptions{ConflictScope: ConflictScopePreserve})
		if err != nil {
			t.Fatal(err)
		}
		run := govBenchExportRun{
			ManifestKind: spec.kind,
			ManifestPath: manifestPath,
			ConflictScope: string(ConflictScopePreserve),
			Summary:      scan,
			Questions:    []govBenchExportQuestion{},
		}
		for _, p := range pools {
			q := p.Question
			meta := metas[q.ID]
			candidates, pre := buildGovProbeCandidates(cfg, credit.NewCalculator(cfg), q, p.Hits, byPath, nil, ClaimsModeB, signals.QualModeBeta, ConflictScopePreserve)
			ecs := make([]govBenchExportCandidate, 0, len(candidates))
			for i := range candidates {
				c := &candidates[i]
				sourceType := strings.TrimSpace(c.hit.Meta.SourceType)
				if sourceType == "" {
					sourceType = c.manifest.Trust.Registration.SourceType
				}
				ec := govBenchExportCandidate{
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
					Crosstalk:            len(q.Domains()) > 0 && Crosstalk(Citation{Domain: DomainOf(c.hit.Meta.SourceRef)}, q.Domains()),
					OutDomain:            len(q.Domains()) > 0 && Crosstalk(Citation{Domain: DomainOf(c.hit.Meta.SourceRef)}, q.Domains()),
					CrosstalkByProject:   len(q.Domains()) > 0 && !govBenchProjectAllowed(c.hit.Meta.ProjectID, q.Domains()),
					OutDomainByProject:   len(q.Domains()) > 0 && !govBenchProjectAllowed(c.hit.Meta.ProjectID, q.Domains()),
					Fuses:                map[string]gov.Fuse{},
				}
				for _, lambda := range lambdas {
					ec.Fuses[fmt.Sprintf("%.1f", lambda)] = gov.FuseV0(gov.FuseInput{
						BaseSim: c.normSim, Trust: &c.trust, LivenessState: c.liveness,
						Qualified: true, Deprecated: c.hit.Meta.Status == model.StatusDeprecated,
						AnchorResolvable: c.hit.Meta.AnchorState != model.AnchorUnresolved,
						CurrentIntent: gov.IsCurrentIntent(q.Question), UnresolvedConflict: c.unresolvedConflict(),
						TrustWeight: lambda,
					})
				}
				ecs = append(ecs, ec)
			}
			qOut := govBenchExportQuestion{
				ID: q.ID, Question: q.Question, Domains: q.Domains(), ExpectRefs: q.ExpectRefs,
				Gov: meta, PoolSize: p.PoolSize,
				Prefilter: map[string]int{
					gov.DropDeprecated: pre.Deprecated,
					gov.DropAnchorUnresolved: pre.AnchorUnresolved,
					gov.DropNotQualified: pre.NotQualified,
				},
				Candidates: ecs,
				Arms: map[string]govBenchExportArm{},
			}
			baseline := append([]govProbeCandidate(nil), candidates...)
			sort.SliceStable(baseline, func(i, j int) bool {
				if baseline[i].baselineFuse != baseline[j].baselineFuse {
					return baseline[i].baselineFuse > baseline[j].baselineFuse
				}
				return baseline[i].hit.Meta.SourceRef < baseline[j].hit.Meta.SourceRef
			})
			baseline = topGovCandidates(baseline, 6)
			baselineArm := makeGovBenchArm(q, meta, baseline, conflictDocs, nil)
			baselineArm.ScoreMode = ScoreModeBaseline
			qOut.Arms["baseline"] = baselineArm
			// gated_baseline：**只换门、不换公式**的对照点（credit_fuse_gated）——
			// 候选按 λ=0 的 eligible 过滤后，按 baseline_fuse 降序取 top6。
			// 有了它，baseline→gated_baseline 的差 = 资格门影响，
			// gated_baseline→λ=0 的差 = 公式影响（两者此前被混在一起）。
			gated := govBenchGatedBaselineTop(candidates, q)
			gatedArm := makeGovBenchArm(q, meta, gated, conflictDocs, nil)
			gatedArm.ScoreMode = ScoreModeCreditFuseGated
			qOut.Arms["gated_baseline"] = gatedArm
			for _, lambda := range lambdas {
				selected := govBenchTopForLambda(candidates, q, lambda)
				arm := makeGovBenchArm(q, meta, selected, conflictDocs, &lambda)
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
	if err := os.WriteFile(path, data, 0o644); err != nil {
		t.Fatal(err)
	}
	t.Logf("wrote %s (%d bytes)", path, len(data))
}

func loadGovBenchMetas(path string) (map[string]govBenchExportMeta, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	out := map[string]govBenchExportMeta{}
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var row struct {
			ID  string             `json:"id"`
			Gov govBenchExportMeta `json:"gov"`
		}
		if err := json.Unmarshal([]byte(line), &row); err != nil {
			return nil, err
		}
		out[row.ID] = row.Gov
	}
	return out, nil
}

func loadGovBenchConflictDocs(path string) (map[string]bool, error) {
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
			DocPath string `json:"doc_path"`
			Conflict bool `json:"reference_conflict"`
		}
		if err := json.Unmarshal([]byte(line), &row); err != nil {
			return nil, err
		}
		out[row.DocPath] = row.Conflict
	}
	return out, nil
}

func govBenchProjectAllowed(project string, domains []string) bool {
	for _, d := range domains {
		if project == d {
			return true
		}
	}
	return false
}

// govBenchGatedBaselineTop 返回 `credit_fuse_gated` 对照点的选中集合：
// 候选按 λ=0 的资格门（gov.FuseV0，TrustWeight=0 → 门与 λ 无关）过滤后，
// 按 baseline_fuse 降序取前 6。
//
// 用途：把「资格门的影响」与「打分公式的影响」分开归因——
// baseline（credit fuse，无门）→ gated_baseline（credit fuse + 门）→ λ=0（norm_sim + 门）。
func govBenchGatedBaselineTop(in []govProbeCandidate, q Question) []govProbeCandidate {
	out := append([]govProbeCandidate(nil), in...)
	for i := range out {
		c := &out[i]
		c.fuse = gov.FuseV0(gov.FuseInput{
			BaseSim: c.normSim, Trust: &c.trust, LivenessState: c.liveness,
			Qualified: true, Deprecated: c.hit.Meta.Status == model.StatusDeprecated,
			AnchorResolvable: c.hit.Meta.AnchorState != model.AnchorUnresolved,
			CurrentIntent: gov.IsCurrentIntent(q.Question), UnresolvedConflict: c.unresolvedConflict(),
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

func govBenchTopForLambda(in []govProbeCandidate, q Question, lambda float64) []govProbeCandidate {
	out := append([]govProbeCandidate(nil), in...)
	for i := range out {
		c := &out[i]
		c.fuse = gov.FuseV0(gov.FuseInput{
			BaseSim: c.normSim, Trust: &c.trust, LivenessState: c.liveness,
			Qualified: true, Deprecated: c.hit.Meta.Status == model.StatusDeprecated,
			AnchorResolvable: c.hit.Meta.AnchorState != model.AnchorUnresolved,
			CurrentIntent: gov.IsCurrentIntent(q.Question), UnresolvedConflict: c.unresolvedConflict(),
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

func makeGovBenchArm(q Question, meta govBenchExportMeta, selected []govProbeCandidate, conflictDocs map[string]bool, lambda *float64) govBenchExportArm {
	arm := govBenchExportArm{
		Refs: []string{}, GT: anyGovGT(selected), Selected: len(selected),
		CurrentExpected: len(meta.CurrentRefs), StaleExpected: len(meta.StaleRefs),
		DropReasons: map[string]int{},
	}
	currentHit := map[string]bool{}
	staleHit := map[string]bool{}
	for _, c := range selected {
		doc := docPrefix(c.hit.Meta.SourceRef)
		arm.Refs = append(arm.Refs, c.hit.Meta.SourceRef)
		for _, ref := range meta.CurrentRefs {
			if doc == ref {
				currentHit[ref] = true
			}
		}
		for _, ref := range meta.StaleRefs {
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
		if len(q.Domains()) > 0 && Crosstalk(Citation{Domain: DomainOf(c.hit.Meta.SourceRef)}, q.Domains()) {
			arm.Crosstalk = true
			arm.OutDomain++
		}
		if len(q.Domains()) > 0 && !govBenchProjectAllowed(c.hit.Meta.ProjectID, q.Domains()) {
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
