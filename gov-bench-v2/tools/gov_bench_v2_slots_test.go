package bench

import (
	"context"
	"database/sql"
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
	"github.com/Yorha9e/qaq-agent/internal/slots"
)

// This file is overlaid into internal/bench by gov-bench-overlay.json. It is not
// part of ordinary go test ./... and therefore does not make the production
// module depend on gov-bench-v2 files.

type govBenchV2SlotsCandidate struct {
	govBenchV2Candidate
	Text         string   `json:"text"`
	ConflictWith []string `json:"conflict_with"`
}

type govBenchV2SlotsQuestion struct {
	govBenchV2Question
	Candidates []govBenchV2SlotsCandidate `json:"candidates"`
}

type govBenchV2SlotsRun struct {
	ManifestKind  string                    `json:"manifest_kind"`
	ManifestPath  string                    `json:"manifest_path"`
	ConflictScope string                    `json:"conflict_scope"`
	Summary       GovFuseScan               `json:"summary"`
	Questions     []govBenchV2SlotsQuestion `json:"questions"`
}

type govBenchV2SlotsExport struct {
	SchemaVersion string               `json:"schema_version"`
	GeneratedAt   string               `json:"generated_at"`
	Questions     int                  `json:"questions"`
	Runs          []govBenchV2SlotsRun `json:"runs"`
}

type slotTruth struct {
	question Question
	meta     govBenchV2Meta
	// trueEntryPairs：真冲突的 **entry 对**（条目级真值口径）——
	// 语料声明的 conflict 关系里，两侧文档都属于真冲突文档对的那些 entry 对。
	// 条目级判定用它，而不是文档集合：文档集合无法区分「同文档内的两条彼此不冲突
	// 的条目」（把它们当自冲突就是伪造）。
	trueEntryPairs [][]string
}

type slotSelectionMetrics struct {
	GT              bool `json:"gt"`
	CurrentHit      int  `json:"current_hit"`
	CurrentExpected int  `json:"current_expected"`
	StaleHit        int  `json:"stale_hit"`
	StaleExpected   int  `json:"stale_expected"`
	Noise           int  `json:"noise"`
	Selected        int  `json:"selected"`
	ConflictPairHit bool `json:"conflict_pair_hit"`
	ConflictDual    bool `json:"conflict_dual"`
}

type slotQuestionReport struct {
	ID                      string               `json:"id"`
	Question                string               `json:"question"`
	ManifestKind            string               `json:"manifest_kind"`
	ConflictScope           string               `json:"conflict_scope"`
	ConflictMeta            bool                 `json:"conflict_meta"`
	ExpectedAction          string               `json:"expected_action"`
	BaselineRefs            []string             `json:"baseline_refs"`
	SlotRefs                []string             `json:"slot_refs"`
	AddedRefs               []string             `json:"added_refs"`
	DisplacedRefs           []string             `json:"displaced_refs"`
	Baseline                slotSelectionMetrics `json:"baseline"`
	Slot                    slotSelectionMetrics `json:"slot"`
	Decision                slots.Decision       `json:"decision"`
	ReservedRefPrecision    *float64             `json:"reserved_ref_precision"`
	IrrelevantReservedRefs  []string             `json:"irrelevant_reserved_refs"`
	DisplacedGTDocRefs      []string             `json:"displaced_gt_doc_refs"`
	DisplacedGTEntryRefs    []string             `json:"displaced_gt_entry_refs"`
	A3ActionCorrect         bool                 `json:"A3_action_correct"`
	PairIdentityCorrect     bool                 `json:"pair_identity_correct"`
	DualReady               bool                 `json:"dual_ready"`
	SameRelationDeliverable bool                 `json:"same_relation_deliverable"`
	A3DeliverableCorrect    bool                 `json:"A3_deliverable_correct"`
	// TrueEntryPair / TruePairAdmitted：真冲突 entry 对与其是否被 admitted 的披露。
	// 真伙伴缺席（未召回）时 runtime 只能给 A3 + A3_NOT_READY，不许伪造自冲突。
	TrueEntryPair    []string `json:"true_conflict_entry_pair,omitempty"`
	TruePairAdmitted bool     `json:"true_conflict_pair_admitted"`
}

type slotSelectionSummary struct {
	Questions              int      `json:"questions"`
	GT                     int      `json:"gt"`
	CurrentHit             int      `json:"current_hit"`
	CurrentExpected        int      `json:"current_expected"`
	StaleHit               int      `json:"stale_hit"`
	StaleExpected          int      `json:"stale_expected"`
	Noise                  int      `json:"noise"`
	Selected               int      `json:"selected"`
	ConflictQuestions      int      `json:"conflict_questions"`
	ConflictPairHit        int      `json:"conflict_pair_hit"`
	ConflictDual           int      `json:"conflict_dual"`
	AddedRefs              int      `json:"added_refs"`
	DisplacedRefs          int      `json:"displaced_refs"`
	ReservedRefs           int      `json:"reserved_refs"`
	RelationLookups        int      `json:"relation_lookups"`
	ReservedRefPrecision   *float64 `json:"reserved_ref_precision"`
	IrrelevantReservedRefs int      `json:"irrelevant_reserved_refs"`
	DisplacedGTDocRefs     int      `json:"displaced_gt_doc_refs"`
	DisplacedGTEntryRefs   int      `json:"displaced_gt_entry_refs"`
}

type slotA3Summary struct {
	Questions             int      `json:"questions"`
	ActionCorrect         int      `json:"action_correct"`
	PairIdentityCorrect   int      `json:"pair_identity_correct"`
	DualReady             int      `json:"dual_ready"`
	DeliverableCorrect    int      `json:"deliverable_correct"`
	A3ActionAccuracy      *float64 `json:"A3_action_accuracy"`
	PairIdentityAccuracy  *float64 `json:"pair_identity_accuracy"`
	DualReadyRate         *float64 `json:"dual_ready_rate"`
	A3DeliverableAccuracy *float64 `json:"A3_deliverable_accuracy"`
}

type slotRunReport struct {
	ManifestKind  string               `json:"manifest_kind"`
	ConflictScope string               `json:"conflict_scope"`
	Baseline      slotSelectionSummary `json:"baseline"`
	Slot          slotSelectionSummary `json:"slot"`
	A3            slotA3Summary        `json:"A3"`
}

type slotShadowReport struct {
	SchemaVersion   string               `json:"schema_version"`
	GeneratedAt     string               `json:"generated_at"`
	SourceExport    string               `json:"source_export"`
	CountingBasis   string               `json:"counting_basis"`
	RuntimeInputs   []string             `json:"runtime_inputs"`
	ForbiddenInputs []string             `json:"forbidden_inputs"`
	ScoringInputs   []string             `json:"scoring_inputs"`
	Runs            []slotRunReport      `json:"runs"`
	Questions       []slotQuestionReport `json:"questions"`
}

// 契约 §6.3 的硬指标（live overlay 必须逐项达标；不达标 = test fail）。
const (
	slotShadowExpectedQuestions  = 18
	slotShadowExpectedGT         = 18
	slotShadowExpectedCurrentHit = 12
	slotShadowExpectedCurrentExp = 16
	slotShadowExpectedNoise      = 2
	slotShadowExpectedSelected   = 108
	slotShadowExpectedConflict   = 5
	// slotShadowExpectedA3Min：relation 级四指标（A3 action / pair identity /
	// dual ready / deliverable）的下限。诚实基线是 4/5：Q14 的真冲突伙伴
	// （白皮书 §6.1 WAL 条目）未进 admitted pool → runtime 只能 A3 + A3_NOT_READY，
	// 不得把「同文档内两条彼此不冲突的条目」伪造成自冲突来凑 5/5。
	slotShadowExpectedA3Min = 4
)

// slotShadowCountingBasis 说明本次报告的计数口径（报告与代码必须一致）。
const slotShadowCountingBasis = "distinct ref：baseline / slot 的 selected 与比较均按去重后的 ref 计数；" +
	"raw baseline（未去重的线上 top-k 切片）只用于记账，不参与比较"

// TestGovBenchV2SlotShadowOverlay writes only new artifacts. It deliberately
// refuses the published per-question-export.json path even when overwrite is
// explicitly requested.
func TestGovBenchV2SlotShadowOverlay(t *testing.T) {
	if testing.Short() {
		// live overlay 需要 8098 服务端：短跑模式（tools/overlay_check.py）只校验
		// overlay 的编译与离线用例，不跑 live 采集。
		t.Skip("live overlay 需要 8098 服务端；用 go test -overlay=...（不带 -short）跑完整采集")
	}
	root := govBenchV2SlotsRoot(t)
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
	budget := cfg.Credit.ContextBudget
	if budget <= 0 {
		budget = 6
	}
	lambdas := []float64{0}
	out := govBenchV2SlotsExport{
		SchemaVersion: "gov-bench-v2-per-question-export-slots-v1",
		GeneratedAt:   time.Now().UTC().Format(time.RFC3339),
		Questions:     len(questions),
		Runs:          []govBenchV2SlotsRun{},
	}
	for _, spec := range []struct {
		kind  string
		file  string
		scope ConflictScope
	}{
		{"machine", "gov-manifest-machine.jsonl", ConflictScopePreserve},
		{"reference", "gov-manifest-reference.jsonl", ConflictScopePreserve},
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
		run := govBenchV2SlotsRun{
			ManifestKind:  spec.kind,
			ManifestPath:  manifestPath,
			ConflictScope: string(spec.scope),
			Summary:       scan,
			Questions:     []govBenchV2SlotsQuestion{},
		}
		for _, p := range pools {
			q := p.Question
			meta := metas[q.ID]
			candidates, pre := buildGovProbeCandidates(cfg, credit.NewCalculator(cfg), q, p.Hits, byPath, nil, ClaimsModeB, signals.QualModeBeta, spec.scope)
			ecs := make([]govBenchV2SlotsCandidate, 0, len(candidates))
			for i := range candidates {
				c := &candidates[i]
				sourceType := strings.TrimSpace(c.hit.Meta.SourceType)
				if sourceType == "" {
					sourceType = c.manifest.Trust.Registration.SourceType
				}
				ec := govBenchV2SlotsCandidate{
					govBenchV2Candidate: govBenchV2Candidate{
						Ref:                  c.hit.Meta.SourceRef,
						Doc:                  c.manifest.DocPath,
						ChunkID:              c.hit.ChunkID,
						EntryIDs:             append([]string(nil), c.hit.EntryIDs...),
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
					},
					Text:         c.hit.Text,
					ConflictWith: append([]string{}, c.hit.Meta.ConflictWith...),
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
			qOut := govBenchV2SlotsQuestion{
				govBenchV2Question: govBenchV2Question{
					ID: q.ID, Question: q.Question, Domains: q.Domains(), ExpectRefs: q.ExpectRefs,
					Gov: meta, PoolSize: p.PoolSize,
					Prefilter: map[string]int{
						gov.DropDeprecated:       pre.Deprecated,
						gov.DropAnchorUnresolved: pre.AnchorUnresolved,
						gov.DropNotQualified:     pre.NotQualified,
					},
					Arms: map[string]govBenchV2Arm{},
				},
				Candidates: ecs,
			}
			baseline := append([]govProbeCandidate(nil), candidates...)
			sort.SliceStable(baseline, func(i, j int) bool {
				if baseline[i].baselineFuse != baseline[j].baselineFuse {
					return baseline[i].baselineFuse > baseline[j].baselineFuse
				}
				return baseline[i].hit.Meta.SourceRef < baseline[j].hit.Meta.SourceRef
			})
			baseline = topGovCandidates(baseline, budget)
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

	exportPath := govBenchV2SlotsExportPath(root)
	exportData, err := json.MarshalIndent(out, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	writeGovBenchV2SlotArtifact(t, root, exportPath, exportData)

	// 条目级真值：语料声明的 conflict 关系 ∩ 真冲突文档对。
	_, _, conflictPairs, err := govBenchV2SlotCorpus(root)
	if err != nil {
		t.Fatal(err)
	}
	truth := make(map[string]slotTruth, len(questions))
	for _, q := range questions {
		truth[q.ID] = slotTruth{
			question:       q,
			meta:           metas[q.ID],
			trueEntryPairs: govBenchV2SlotTrueEntryPairs(conflictPairs, metas[q.ID].ConflictDocPair),
		}
	}
	report := buildGovBenchV2SlotShadowReport(out, truth, budget)
	report.SourceExport = exportPath
	reportData, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	jsonPath := filepath.Join(root, "results", "slot-shadow.json")
	if v := strings.TrimSpace(os.Getenv("GOV_BENCH_SLOT_SHADOW_JSON")); v != "" {
		jsonPath = v
	}
	writeGovBenchV2SlotArtifact(t, root, jsonPath, reportData)
	mdPath := filepath.Join(root, "results", "slot-shadow.md")
	if v := strings.TrimSpace(os.Getenv("GOV_BENCH_SLOT_SHADOW_MD")); v != "" {
		mdPath = v
	}
	writeGovBenchV2SlotArtifact(t, root, mdPath, []byte(renderGovBenchV2SlotShadowMarkdown(report)))
	// F1：产物必须真实落盘（缺失 = fail）。
	for _, path := range []string{exportPath, jsonPath, mdPath} {
		info, err := os.Stat(path)
		if err != nil {
			t.Fatalf("slot shadow artifact missing: %s (%v)", path, err)
		}
		if info.Size() == 0 {
			t.Fatalf("slot shadow artifact empty: %s", path)
		}
	}
	// F1：契约 §6.3 硬指标逐项断言（不达标 = fail）。
	assertGovBenchV2SlotShadowTargets(t, report)
	t.Logf("wrote %s, %s, %s", exportPath, jsonPath, mdPath)
}

// assertGovBenchV2SlotShadowTargets 断言契约 §6.3 的硬指标：
// GT 18/18 不退化、current recall 12/16 不退化、noise 2 不退化、
// selected total 108 不变、conflict pair ≥ 5/5、conflict dual ≥ 5/5。
func assertGovBenchV2SlotShadowTargets(t *testing.T, report slotShadowReport) {
	t.Helper()
	if len(report.Runs) == 0 {
		t.Fatal("slot shadow report has no runs")
	}
	for _, run := range report.Runs {
		name := run.ManifestKind + ":" + run.ConflictScope
		base, slot := run.Baseline, run.Slot
		if base.Questions != slotShadowExpectedQuestions || slot.Questions != slotShadowExpectedQuestions {
			t.Fatalf("%s: question count mismatch: baseline=%d slot=%d want %d",
				name, base.Questions, slot.Questions, slotShadowExpectedQuestions)
		}
		// baseline 是对照口径：必须复现已发布结果（否则 slot 的比较没有意义）。
		if base.GT != slotShadowExpectedGT {
			t.Fatalf("%s: baseline GT regressed: %d/%d want %d",
				name, base.GT, base.Questions, slotShadowExpectedGT)
		}
		if base.CurrentHit != slotShadowExpectedCurrentHit || base.CurrentExpected != slotShadowExpectedCurrentExp {
			t.Fatalf("%s: baseline current recall regressed: %d/%d want %d/%d",
				name, base.CurrentHit, base.CurrentExpected, slotShadowExpectedCurrentHit, slotShadowExpectedCurrentExp)
		}
		if base.Noise != slotShadowExpectedNoise {
			t.Fatalf("%s: baseline noise regressed: %d want %d", name, base.Noise, slotShadowExpectedNoise)
		}
		if base.Selected != slotShadowExpectedSelected {
			t.Fatalf("%s: baseline selected total changed: %d want %d", name, base.Selected, slotShadowExpectedSelected)
		}
		// slot 硬指标。
		if slot.GT != slotShadowExpectedGT {
			t.Errorf("%s: slot GT must be %d/%d, got %d/%d",
				name, slotShadowExpectedGT, slot.Questions, slot.GT, slot.Questions)
		}
		if slot.CurrentHit != slotShadowExpectedCurrentHit || slot.CurrentExpected != slotShadowExpectedCurrentExp {
			t.Errorf("%s: slot current recall must be %d/%d, got %d/%d",
				name, slotShadowExpectedCurrentHit, slotShadowExpectedCurrentExp, slot.CurrentHit, slot.CurrentExpected)
		}
		if slot.Noise != slotShadowExpectedNoise {
			t.Errorf("%s: slot noise must stay %d, got %d", name, slotShadowExpectedNoise, slot.Noise)
		}
		if slot.Selected != slotShadowExpectedSelected {
			t.Errorf("%s: slot selected total must stay %d, got %d", name, slotShadowExpectedSelected, slot.Selected)
		}
		if slot.ConflictQuestions != slotShadowExpectedConflict {
			t.Errorf("%s: conflict question count must be %d, got %d",
				name, slotShadowExpectedConflict, slot.ConflictQuestions)
		}
		if slot.ConflictPairHit < slotShadowExpectedConflict {
			t.Errorf("%s: conflict pair must be ≥ %d/%d, got %d/%d",
				name, slotShadowExpectedConflict, slot.ConflictQuestions, slot.ConflictPairHit, slot.ConflictQuestions)
		}
		if slot.ConflictDual < slotShadowExpectedConflict {
			t.Errorf("%s: conflict dual must be ≥ %d/%d, got %d/%d",
				name, slotShadowExpectedConflict, slot.ConflictQuestions, slot.ConflictDual, slot.ConflictQuestions)
		}
		// relation 级四指标同样纳入闸门（文档级 pair/dual 看不见 relation 退化）。
		// 口径：action 必须满分（每道 conflict_meta 题都该预测 A3）；
		// pair identity / dual ready / deliverable 的下限是 4/5 —— 真冲突伙伴未召回
		// 的那题（Q14）诚实结论是 A3_NOT_READY（见下方逐题断言）。
		a3 := run.A3
		if a3.Questions != slotShadowExpectedConflict {
			t.Errorf("%s: A3 question count must be %d, got %d", name, slotShadowExpectedConflict, a3.Questions)
		}
		if a3.ActionCorrect != slotShadowExpectedConflict {
			t.Errorf("%s: A3 action must be %d/%d, got %d/%d",
				name, slotShadowExpectedConflict, a3.Questions, a3.ActionCorrect, a3.Questions)
		}
		if a3.PairIdentityCorrect < slotShadowExpectedA3Min {
			t.Errorf("%s: A3 pair identity must be ≥ %d/%d, got %d/%d",
				name, slotShadowExpectedA3Min, a3.Questions, a3.PairIdentityCorrect, a3.Questions)
		}
		if a3.DualReady < slotShadowExpectedA3Min {
			t.Errorf("%s: A3 dual ready must be ≥ %d/%d, got %d/%d",
				name, slotShadowExpectedA3Min, a3.Questions, a3.DualReady, a3.Questions)
		}
		if a3.DeliverableCorrect < slotShadowExpectedA3Min {
			t.Errorf("%s: A3 deliverable (same relation) must be ≥ %d/%d, got %d/%d",
				name, slotShadowExpectedA3Min, a3.Questions, a3.DeliverableCorrect, a3.Questions)
		}
	}
	// 逐题：真冲突 entry 对**未被 admit**（伙伴未召回）时，runtime 必须给
	// A3_NOT_READY —— 不得把同文档内两条彼此不冲突的条目伪造成自冲突。
	for _, row := range report.Questions {
		if row.ExpectedAction != slots.ActionA3 || row.TruePairAdmitted {
			continue
		}
		if row.Decision.DeliverableAction != slots.ActionA3NotReady {
			t.Errorf("%s: true conflict partner not admitted → deliverable must be %s, got %s",
				row.ID, slots.ActionA3NotReady, row.Decision.DeliverableAction)
		}
	}
}

// TestGovBenchV2SlotShadowOfflineReplayTargets 用**已发布导出 + 语料库**离线复算
// slot 指标并断言契约 §6.3 硬指标——不需要 8098 服务端，可重复执行。
//
// live overlay（TestGovBenchV2SlotShadowOverlay）仍是最终验收：它重新采集候选池、
// 写三份新产物，并在写完后做同样的断言。这里只是把同一套断言搬到**离线可复算**
// 的输入上，让「改了相关性/保留口径 → 指标退化」在无服务端的环境里也能被抓到。
func TestGovBenchV2SlotShadowOfflineReplayTargets(t *testing.T) {
	root := govBenchV2SlotsRoot(t)
	publishedPath := filepath.Join(root, "results", "per-question-export.json")
	raw, err := os.ReadFile(publishedPath)
	if err != nil {
		t.Skipf("published export unavailable: %v", err)
	}
	var published govBenchV2Export
	if err := json.Unmarshal(raw, &published); err != nil {
		t.Fatal(err)
	}
	cfg, err := config.Load(filepath.Join(root, "qaqd.toml"))
	if err != nil {
		t.Fatal(err)
	}
	budget := cfg.Credit.ContextBudget
	if budget <= 0 {
		budget = 6
	}
	questions, err := LoadQuestions(filepath.Join(root, "questions", "gov-bench-v2.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	questionByID := make(map[string]Question, len(questions))
	for _, q := range questions {
		questionByID[q.ID] = q
	}
	textByEntry, partners, conflictPairs, err := govBenchV2SlotCorpus(root)
	if err != nil {
		t.Fatal(err)
	}
	replay := slotShadowReport{
		SchemaVersion: "gov-bench-v2-slot-shadow-offline-replay-v1",
		GeneratedAt:   time.Now().UTC().Format(time.RFC3339),
		CountingBasis: slotShadowCountingBasis,
		Questions:     []slotQuestionReport{},
		Runs:          []slotRunReport{},
	}

	for _, run := range published.Runs {
		rows := make([]slotQuestionReport, 0, len(run.Questions))
		for _, q := range run.Questions {
			candidates := make([]govBenchV2SlotsCandidate, 0, len(q.Candidates))
			for _, c := range q.Candidates {
				sc := govBenchV2SlotsCandidate{govBenchV2Candidate: c}
				for _, entryID := range c.EntryIDs {
					sc.Text += textByEntry[entryID]
				}
				if len(c.EntryIDs) > 0 {
					sc.ConflictWith = partners[c.EntryIDs[0]]
				}
				candidates = append(candidates, sc)
			}
			sq := govBenchV2SlotsQuestion{govBenchV2Question: q, Candidates: candidates}
			baselineRefs := slots.UniqueRefs(q.Arms["baseline"].Refs)
			selected, decision := slots.Reserve(q.Question, govBenchV2SlotRuntimeCandidates(sq), baselineRefs, budget)
			truth := slotTruth{
				question:       questionByID[q.ID],
				meta:           q.Gov,
				trueEntryPairs: govBenchV2SlotTrueEntryPairs(conflictPairs, q.Gov.ConflictDocPair),
			}
			rows = append(rows, scoreGovBenchV2SlotQuestion(sq, truth, baselineRefs, selected, decision))
		}
		replay.Questions = append(replay.Questions, rows...)
		replay.Runs = append(replay.Runs, slotRunReport{
			ManifestKind:  run.ManifestKind,
			ConflictScope: run.ConflictScope,
			Baseline:      summarizeGovBenchV2SlotSelection(rows, true),
			Slot:          summarizeGovBenchV2SlotSelection(rows, false),
			A3:            summarizeGovBenchV2SlotA3(rows),
		})
	}
	// 复用 live 路径的同一套断言（断言代码本身也被离线跑到）。
	assertGovBenchV2SlotShadowTargets(t, replay)
	for _, run := range replay.Runs {
		t.Logf("%s:%s gt=%d/%d current=%d/%d noise=%d selected=%d pair=%d/%d dual=%d/%d | A3 action=%d/%d pair_identity=%d/%d dual_ready=%d/%d deliverable=%d/%d",
			run.ManifestKind, run.ConflictScope,
			run.Slot.GT, run.Slot.Questions, run.Slot.CurrentHit, run.Slot.CurrentExpected,
			run.Slot.Noise, run.Slot.Selected, run.Slot.ConflictPairHit, run.Slot.ConflictQuestions,
			run.Slot.ConflictDual, run.Slot.ConflictQuestions,
			run.A3.ActionCorrect, run.A3.Questions, run.A3.PairIdentityCorrect, run.A3.Questions,
			run.A3.DualReady, run.A3.Questions, run.A3.DeliverableCorrect, run.A3.Questions)
	}
}

// govBenchV2SlotConflictPair 语料声明的一条 entry 级 conflict 关系（含两侧文档）。
type govBenchV2SlotConflictPair struct {
	LeftEntry  string
	RightEntry string
	LeftDoc    string
	RightDoc   string
}

// govBenchV2SlotTrueEntryPairs 真冲突的 entry 对（条目级真值口径）：
// 语料声明的 conflict 关系里，**两侧文档恰好等于**真冲突文档对的那几条。
// 2 文档对 → 跨这两篇文档的声明关系；1 文档对（自冲突）→ 该文档内部的声明关系。
func govBenchV2SlotTrueEntryPairs(pairs []govBenchV2SlotConflictPair, truePair []string) [][]string {
	trueSet := slotStringSet(truePair)
	if len(trueSet) == 0 {
		return nil
	}
	out := make([][]string, 0, len(pairs))
	for _, pair := range pairs {
		if slotEqualStringSets(slotStringSet([]string{pair.LeftDoc, pair.RightDoc}), trueSet) {
			out = append(out, []string{pair.LeftEntry, pair.RightEntry})
		}
	}
	return out
}

// govBenchV2SlotCorpus 只读加载语料库里的条目正文、entry 级 conflict 伙伴与
// 声明的 conflict 关系对（离线真值口径）。
func govBenchV2SlotCorpus(root string) (map[string]string, map[string][]string, []govBenchV2SlotConflictPair, error) {
	dsn := "file:" + filepath.Join(root, "gov-bench.db") + "?mode=ro"
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, nil, nil, err
	}
	defer db.Close()
	textByEntry := map[string]string{}
	docByEntry := map[string]string{}
	rows, err := db.Query("select id, path, text from entries")
	if err != nil {
		return nil, nil, nil, err
	}
	for rows.Next() {
		var id, path, text string
		if err := rows.Scan(&id, &path, &text); err != nil {
			rows.Close()
			return nil, nil, nil, err
		}
		textByEntry[id] = text
		docByEntry[id] = path
	}
	rows.Close()
	partners := map[string][]string{}
	pairs := []govBenchV2SlotConflictPair{}
	rows, err = db.Query("select from_id, to_id from relations where relation='conflict'")
	if err != nil {
		return nil, nil, nil, err
	}
	for rows.Next() {
		var from, to string
		if err := rows.Scan(&from, &to); err != nil {
			rows.Close()
			return nil, nil, nil, err
		}
		partners[from] = append(partners[from], to)
		partners[to] = append(partners[to], from)
		pairs = append(pairs, govBenchV2SlotConflictPair{
			LeftEntry: from, RightEntry: to,
			LeftDoc: docByEntry[from], RightDoc: docByEntry[to],
		})
	}
	rows.Close()
	return textByEntry, partners, pairs, nil
}

func govBenchV2SlotsRoot(t *testing.T) string {
	t.Helper()
	wd, err := os.Getwd()
	if err != nil {
		t.Fatal(err)
	}
	root := filepath.Clean(filepath.Join(wd, "..", "..", "..", "gov-bench-v2"))
	if v := strings.TrimSpace(os.Getenv("GOV_BENCH_ROOT")); v != "" {
		root = v
	}
	return root
}

func govBenchV2SlotsExportPath(root string) string {
	if v := strings.TrimSpace(os.Getenv("GOV_BENCH_SLOTS_EXPORT")); v != "" {
		return v
	}
	return filepath.Join(root, "results", "per-question-export-slots.json")
}

func writeGovBenchV2SlotArtifact(t *testing.T, root, path string, data []byte) {
	t.Helper()
	clean := filepath.Clean(path)
	published := filepath.Clean(filepath.Join(root, "results", "per-question-export.json"))
	if clean == published || filepath.Base(clean) == "per-question-export.json" {
		t.Fatalf("refusing to overwrite published export %s", path)
	}
	if _, err := os.Stat(clean); err == nil {
		if os.Getenv("GOV_BENCH_ALLOW_OVERWRITE") != "1" {
			t.Fatalf("refusing to overwrite existing slot artifact %s; set GOV_BENCH_ALLOW_OVERWRITE=1 for an explicit rerun", path)
		}
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Dir(clean), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(clean, data, 0o644); err != nil {
		t.Fatal(err)
	}
}

func buildGovBenchV2SlotShadowReport(export govBenchV2SlotsExport, truth map[string]slotTruth, topK int) slotShadowReport {
	report := slotShadowReport{
		SchemaVersion: "gov-bench-v2-slot-shadow-v1",
		GeneratedAt:   time.Now().UTC().Format(time.RFC3339),
		CountingBasis: slotShadowCountingBasis,
		RuntimeInputs: []string{"query_text", "selected_refs", "candidate.ref/doc/entry_ids/conflict/conflict_with/score/text", "fixed_top_k"},
		ForbiddenInputs: []string{
			"gov.current_doc_available", "gov.current_doc_refs", "gov.stale_doc_refs",
			"gov.conflict_doc_pair", "gov.intent", "expect_action", "expect_refs",
			"gold_answer", "ground_truth_refs", "human_label",
		},
		ScoringInputs: []string{"expect_action", "expect_refs", "gov.current_doc_refs", "gov.stale_doc_refs", "gov.conflict_doc_pair"},
		Runs:          []slotRunReport{},
		Questions:     []slotQuestionReport{},
	}
	for _, run := range export.Runs {
		rows := make([]slotQuestionReport, 0, len(run.Questions))
		for _, q := range run.Questions {
			// F3：计数口径统一为 distinct ref（与 internal/slots 的 BaselineRefs 一致）；
			// raw baseline（未去重的线上 top-k 切片）只用于记账，不参与比较。
			baselineRefs := slots.UniqueRefs(q.Arms["baseline"].Refs)
			// Runtime phase: only observable candidate fields cross this boundary.
			candidates := govBenchV2SlotRuntimeCandidates(q)
			selectedRefs, decision := slots.Reserve(q.Question, candidates, baselineRefs, topK)

			// Offline scoring phase: truth is consulted only after the runtime
			// decision has been produced.
			truthRow, ok := truth[q.ID]
			if !ok {
				continue
			}
			row := scoreGovBenchV2SlotQuestion(q, truthRow, baselineRefs, selectedRefs, decision)
			row.ManifestKind = run.ManifestKind
			row.ConflictScope = run.ConflictScope
			rows = append(rows, row)
			report.Questions = append(report.Questions, row)
		}
		report.Runs = append(report.Runs, slotRunReport{
			ManifestKind:  run.ManifestKind,
			ConflictScope: run.ConflictScope,
			Baseline:      summarizeGovBenchV2SlotSelection(rows, true),
			Slot:          summarizeGovBenchV2SlotSelection(rows, false),
			A3:            summarizeGovBenchV2SlotA3(rows),
		})
	}
	return report
}

func govBenchV2SlotRuntimeCandidates(q govBenchV2SlotsQuestion) []slots.Candidate {
	ordered := append([]govBenchV2SlotsCandidate(nil), q.Candidates...)
	sort.SliceStable(ordered, func(i, j int) bool {
		if ordered[i].BaselineFuse != ordered[j].BaselineFuse {
			return ordered[i].BaselineFuse > ordered[j].BaselineFuse
		}
		return ordered[i].Ref < ordered[j].Ref
	})
	out := make([]slots.Candidate, 0, len(ordered))
	for _, c := range ordered {
		out = append(out, slots.Candidate{
			Ref:          c.Ref,
			Doc:          c.Doc,
			EntryIDs:     append([]string(nil), c.EntryIDs...),
			Conflict:     c.Conflict,
			ConflictWith: append([]string(nil), c.ConflictWith...),
			Score:        c.BaselineFuse,
			Text:         c.Text,
		})
	}
	return out
}

func scoreGovBenchV2SlotQuestion(q govBenchV2SlotsQuestion, truth slotTruth, baselineRefs, selectedRefs []string, decision slots.Decision) slotQuestionReport {
	baselineMetrics := govBenchV2SlotSelectionMetrics(q, truth, baselineRefs)
	slotMetrics := govBenchV2SlotSelectionMetrics(q, truth, selectedRefs)
	added := append([]string(nil), decision.ReservedRefs...)
	displaced := append([]string(nil), decision.DisplacedRefs...)
	trueDocs := slotStringSet(truth.meta.ConflictDocPair)
	gtDocs := slotStringSet(truth.question.ExpectRefs)

	irrelevant := []string{}
	relevantReserved := 0
	for _, ref := range added {
		if trueDocs[slotDocOfRef(ref)] {
			relevantReserved++
		} else {
			irrelevant = append(irrelevant, ref)
		}
	}
	var precision *float64
	if len(added) > 0 {
		value := float64(relevantReserved) / float64(len(added))
		precision = &value
	}
	displacedEntry := []string{}
	displacedDocSet := map[string]bool{}
	for _, ref := range displaced {
		doc := slotDocOfRef(ref)
		if gtDocs[doc] {
			displacedEntry = append(displacedEntry, ref)
			displacedDocSet[doc] = true
		}
	}
	displacedDocs := slotSortedKeys(displacedDocSet)

	pairIdentity := govBenchV2SlotPairIdentity(decision.Relations, truth.trueEntryPairs)
	dualReady := govBenchV2SlotAnyDualReady(decision.Relations)
	sameRelationDeliverable := govBenchV2SlotSameRelationDeliverable(decision.Relations, truth.trueEntryPairs)
	expectedA3 := truth.question.ExpectAction == slots.ActionA3
	truePair, admitted := govBenchV2SlotTruePairAdmission(q, truth.trueEntryPairs)
	return slotQuestionReport{
		ID:                      q.ID,
		Question:                q.Question,
		ConflictMeta:            slots.IsConflictMetaQuery(q.Question),
		ExpectedAction:          truth.question.ExpectAction,
		BaselineRefs:            baselineRefs,
		SlotRefs:                selectedRefs,
		AddedRefs:               added,
		DisplacedRefs:           displaced,
		Baseline:                baselineMetrics,
		Slot:                    slotMetrics,
		Decision:                decision,
		ReservedRefPrecision:    precision,
		IrrelevantReservedRefs:  irrelevant,
		DisplacedGTDocRefs:      displacedDocs,
		DisplacedGTEntryRefs:    displacedEntry,
		A3ActionCorrect:         expectedA3 && decision.PredictedAction == slots.ActionA3,
		PairIdentityCorrect:     expectedA3 && pairIdentity,
		DualReady:               expectedA3 && dualReady,
		SameRelationDeliverable: expectedA3 && sameRelationDeliverable,
		A3DeliverableCorrect:    expectedA3 && decision.PredictedAction == slots.ActionA3 && decision.DeliverableAction == slots.ActionA3 && sameRelationDeliverable,
		TrueEntryPair:           truePair,
		TruePairAdmitted:        admitted,
	}
}

// govBenchV2SlotTruePairAdmission 披露：真冲突 entry 对，以及它是否**完整**进入
// admitted pool。真伙伴缺席（未召回）时 runtime 只能给 A3 + A3_NOT_READY。
func govBenchV2SlotTruePairAdmission(q govBenchV2SlotsQuestion, trueEntryPairs [][]string) ([]string, bool) {
	admitted := map[string]bool{}
	for _, candidate := range q.Candidates {
		for _, entryID := range candidate.EntryIDs {
			admitted[entryID] = true
		}
	}
	for _, pair := range trueEntryPairs {
		if len(pair) != 2 {
			continue
		}
		if admitted[pair[0]] && admitted[pair[1]] {
			return []string{pair[0], pair[1]}, true
		}
	}
	if len(trueEntryPairs) > 0 && len(trueEntryPairs[0]) == 2 {
		return []string{trueEntryPairs[0][0], trueEntryPairs[0][1]}, false
	}
	return nil, false
}

func govBenchV2SlotSelectionMetrics(q govBenchV2SlotsQuestion, truth slotTruth, refs []string) slotSelectionMetrics {
	byRef := make(map[string]govBenchV2SlotsCandidate, len(q.Candidates))
	for _, c := range q.Candidates {
		if _, exists := byRef[c.Ref]; !exists {
			byRef[c.Ref] = c
		}
	}
	docs := map[string]bool{}
	noise := 0
	conflictByDoc := map[string]int{}
	for _, ref := range refs {
		doc := slotDocOfRef(ref)
		docs[doc] = true
		c, ok := byRef[ref]
		if !ok {
			continue
		}
		if c.Noise {
			noise++
		}
		if c.Conflict {
			conflictByDoc[doc]++
		}
	}
	expect := slotStringSet(truth.question.ExpectRefs)
	current := slotStringSet(truth.meta.CurrentDocRefs)
	stale := slotStringSet(truth.meta.StaleDocRefs)
	truePair := slotStringSet(truth.meta.ConflictDocPair)
	metrics := slotSelectionMetrics{
		CurrentHit:      slotSetIntersectionSize(docs, current),
		CurrentExpected: len(current),
		StaleHit:        slotSetIntersectionSize(docs, stale),
		StaleExpected:   len(stale),
		Noise:           noise,
		// F2：selected 计数口径 = distinct ref（baseline 与 slot 必须一致）。
		Selected: len(slots.UniqueRefs(refs)),
	}
	for doc := range docs {
		if expect[doc] {
			metrics.GT = true
			break
		}
	}
	switch len(truePair) {
	case 2:
		for doc := range truePair {
			if !docs[doc] {
				metrics.ConflictPairHit = false
				metrics.ConflictDual = false
				return metrics
			}
		}
		metrics.ConflictPairHit = true
		for doc := range truePair {
			if conflictByDoc[doc] == 0 {
				metrics.ConflictDual = false
				return metrics
			}
		}
		metrics.ConflictDual = true
	case 1:
		for doc := range truePair {
			metrics.ConflictPairHit = docs[doc]
			metrics.ConflictDual = conflictByDoc[doc] >= 2
		}
	}
	return metrics
}

func summarizeGovBenchV2SlotSelection(rows []slotQuestionReport, baseline bool) slotSelectionSummary {
	summary := slotSelectionSummary{Questions: len(rows)}
	reserved := 0
	relevantReserved := 0
	irrelevantReserved := 0
	displacedGTDocs := map[string]bool{}
	for _, row := range rows {
		metrics := row.Slot
		added := row.AddedRefs
		displaced := row.DisplacedRefs
		if baseline {
			metrics = row.Baseline
			added = nil
			displaced = nil
		}
		if metrics.GT {
			summary.GT++
		}
		summary.CurrentHit += metrics.CurrentHit
		summary.CurrentExpected += metrics.CurrentExpected
		summary.StaleHit += metrics.StaleHit
		summary.StaleExpected += metrics.StaleExpected
		summary.Noise += metrics.Noise
		summary.Selected += metrics.Selected
		if row.ExpectedAction == slots.ActionA3 {
			summary.ConflictQuestions++
			if metrics.ConflictPairHit {
				summary.ConflictPairHit++
			}
			if metrics.ConflictDual {
				summary.ConflictDual++
			}
		}
		summary.AddedRefs += len(added)
		summary.DisplacedRefs += len(displaced)
		reserved += len(added)
		if !baseline {
			irrelevantReserved += len(row.IrrelevantReservedRefs)
			summary.RelationLookups += row.Decision.RelationLookups
			summary.DisplacedGTEntryRefs += len(row.DisplacedGTEntryRefs)
			for _, doc := range row.DisplacedGTDocRefs {
				displacedGTDocs[doc] = true
			}
		}
	}
	relevantReserved = reserved - irrelevantReserved
	summary.ReservedRefs = reserved
	summary.IrrelevantReservedRefs = irrelevantReserved
	summary.DisplacedGTDocRefs = len(displacedGTDocs)
	if reserved > 0 {
		value := float64(relevantReserved) / float64(reserved)
		summary.ReservedRefPrecision = &value
	}
	return summary
}

func summarizeGovBenchV2SlotA3(rows []slotQuestionReport) slotA3Summary {
	summary := slotA3Summary{}
	for _, row := range rows {
		if row.ExpectedAction != slots.ActionA3 {
			continue
		}
		summary.Questions++
		if row.A3ActionCorrect {
			summary.ActionCorrect++
		}
		if row.PairIdentityCorrect {
			summary.PairIdentityCorrect++
		}
		if row.DualReady {
			summary.DualReady++
		}
		if row.A3DeliverableCorrect {
			summary.DeliverableCorrect++
		}
	}
	summary.A3ActionAccuracy = slotRatio(summary.ActionCorrect, summary.Questions)
	summary.PairIdentityAccuracy = slotRatio(summary.PairIdentityCorrect, summary.Questions)
	summary.DualReadyRate = slotRatio(summary.DualReady, summary.Questions)
	summary.A3DeliverableAccuracy = slotRatio(summary.DeliverableCorrect, summary.Questions)
	return summary
}

// govBenchV2SlotPairIdentity 条目级判定：预测关系的 entry 对必须落在
// 「真冲突 entry 对」集合内（真值：语料声明的 conflict 关系 ∩ 真冲突文档对）。
//
// 不用文档集合判定：文档集合会把「同文档内两条彼此不冲突的条目」误判为自冲突
// （伪造），条目级判定要求那两条 entry **确实声明过冲突**。
func govBenchV2SlotPairIdentity(relations []slots.RelationDecision, trueEntryPairs [][]string) bool {
	if len(trueEntryPairs) == 0 {
		return len(relations) == 0
	}
	for _, relation := range relations {
		left, right, ok := govBenchV2SlotRelationEntryPair(relation.RelationID)
		if !ok {
			continue
		}
		for _, pair := range trueEntryPairs {
			if len(pair) != 2 {
				continue
			}
			if (left == pair[0] && right == pair[1]) || (left == pair[1] && right == pair[0]) {
				return true
			}
		}
	}
	return false
}

// govBenchV2SlotRelationEntryPair 解析关系 ID（排序后的 entryID 对）。
func govBenchV2SlotRelationEntryPair(relationID string) (string, string, bool) {
	parts := strings.SplitN(relationID, "|", 3)
	if len(parts) != 2 || parts[0] == "" || parts[1] == "" {
		return "", "", false
	}
	return parts[0], parts[1], true
}

func govBenchV2SlotAnyDualReady(relations []slots.RelationDecision) bool {
	for _, relation := range relations {
		if relation.DualReady {
			return true
		}
	}
	return false
}

// govBenchV2SlotSameRelationDeliverable 条目级：同一关系既是真冲突 entry 对、
// 又双侧都在保留集里，才算可交付。
func govBenchV2SlotSameRelationDeliverable(relations []slots.RelationDecision, trueEntryPairs [][]string) bool {
	if len(trueEntryPairs) == 0 {
		return false
	}
	for _, relation := range relations {
		if !relation.DualReady {
			continue
		}
		left, right, ok := govBenchV2SlotRelationEntryPair(relation.RelationID)
		if !ok {
			continue
		}
		for _, pair := range trueEntryPairs {
			if len(pair) != 2 {
				continue
			}
			if (left == pair[0] && right == pair[1]) || (left == pair[1] && right == pair[0]) {
				return true
			}
		}
	}
	return false
}

func slotDocOfRef(ref string) string {
	if i := strings.IndexByte(ref, '#'); i >= 0 {
		return ref[:i]
	}
	return ref
}

func slotStringSet(values []string) map[string]bool {
	out := make(map[string]bool, len(values))
	for _, value := range values {
		if value != "" {
			out[value] = true
		}
	}
	return out
}

func slotEqualStringSets(a, b map[string]bool) bool {
	if len(a) != len(b) {
		return false
	}
	for value := range a {
		if !b[value] {
			return false
		}
	}
	return true
}

func slotSetIntersectionSize(a, b map[string]bool) int {
	n := 0
	for value := range a {
		if b[value] {
			n++
		}
	}
	return n
}

func slotSortedKeys(values map[string]bool) []string {
	out := make([]string, 0, len(values))
	for value := range values {
		out = append(out, value)
	}
	sort.Strings(out)
	return out
}

func slotRatio(numerator, denominator int) *float64 {
	if denominator == 0 {
		return nil
	}
	value := float64(numerator) / float64(denominator)
	return &value
}

func renderGovBenchV2SlotShadowMarkdown(report slotShadowReport) string {
	var b strings.Builder
	fmt.Fprintf(&b, "# gov-bench-v2 slot shadow\n\nGenerated: `%s`\n\n", report.GeneratedAt)
	fmt.Fprintf(&b, "Source export: `%s`\n\n", report.SourceExport)
	fmt.Fprintf(&b, "计数口径：%s\n\n", report.CountingBasis)
	fmt.Fprintln(&b, "Runtime 只接收 query、selected refs、候选可观测字段与固定 top-k；下列真值字段仅在离线评分阶段读取。")
	fmt.Fprintln(&b, "\n## Selection 指标")
	fmt.Fprintln(&b, "\n| run | selection | GT | current | stale | noise | selected | pair | dual | added | displaced | lookups | reserved precision | irrelevant reserved | displaced GT doc/entry |")
	fmt.Fprintln(&b, "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
	for _, run := range report.Runs {
		for _, selection := range []struct {
			name    string
			summary slotSelectionSummary
		}{{"baseline", run.Baseline}, {"slot", run.Slot}} {
			s := selection.summary
			fmt.Fprintf(&b, "| %s | %s | %d | %d/%d | %d/%d | %d | %d | %d/%d | %d/%d | %d | %d | %d | %s | %d | %d/%d |\n",
				slotMDCell(run.ManifestKind+":"+run.ConflictScope), selection.name,
				s.GT, s.CurrentHit, s.CurrentExpected, s.StaleHit, s.StaleExpected,
				s.Noise, s.Selected, s.ConflictPairHit, s.ConflictQuestions,
				s.ConflictDual, s.ConflictQuestions, s.AddedRefs, s.DisplacedRefs,
				s.RelationLookups, slotFloat(s.ReservedRefPrecision),
				s.IrrelevantReservedRefs, s.DisplacedGTDocRefs, s.DisplacedGTEntryRefs)
		}
	}
	fmt.Fprintln(&b, "\n## A3 四指标")
	fmt.Fprintln(&b, "\n| run | questions | action accuracy | pair identity | dual ready | deliverable (same relation) |")
	fmt.Fprintln(&b, "|---|---:|---:|---:|---:|---:|")
	for _, run := range report.Runs {
		fmt.Fprintf(&b, "| %s | %d | %s | %s | %s | %s |\n",
			slotMDCell(run.ManifestKind+":"+run.ConflictScope), run.A3.Questions,
			slotFloat(run.A3.A3ActionAccuracy), slotFloat(run.A3.PairIdentityAccuracy),
			slotFloat(run.A3.DualReadyRate), slotFloat(run.A3.A3DeliverableAccuracy))
	}
	fmt.Fprintln(&b, "\n## 逐题 relation-level 结果")
	fmt.Fprintln(&b, "\n| run | Q | expected | predicted | deliverable | pair identity | dual ready | same-relation deliverable | true pair admitted | added | displaced | unsatisfied | reason codes |")
	fmt.Fprintln(&b, "|---|---|---|---|---|---|---:|---:|---|---:|---|---|---|")
	for _, row := range report.Questions {
		admitted := "—"
		if row.ExpectedAction == slots.ActionA3 {
			admitted = fmt.Sprintf("%t", row.TruePairAdmitted)
		}
		fmt.Fprintf(&b, "| %s | %s | %s | %s | %s | %t | %t | %t | %s | %s | %s | %s | %s |\n",
			slotMDCell(row.ManifestKind+":"+row.ConflictScope), slotMDCell(row.ID),
			slotMDCell(row.ExpectedAction), slotMDCell(row.Decision.PredictedAction),
			slotMDCell(row.Decision.DeliverableAction), row.PairIdentityCorrect,
			row.DualReady, row.SameRelationDeliverable, admitted,
			slotMDCell(strings.Join(row.AddedRefs, ", ")),
			slotMDCell(strings.Join(row.DisplacedRefs, ", ")),
			slotMDCell(strings.Join(row.Decision.UnsatisfiedRelations, ", ")),
			slotMDCell(strings.Join(row.Decision.ReasonCodes, ", ")))
	}
	fmt.Fprintln(&b, "\n> `true pair admitted = false` 表示真冲突 entry 对未进 admitted pool（伙伴未召回）：runtime 只能给 A3 + A3_NOT_READY（不得把同文档内两条彼此不冲突的条目伪造成自冲突）。")
	return b.String()
}

func slotFloat(value *float64) string {
	if value == nil {
		return "—"
	}
	return fmt.Sprintf("%.3f", *value)
}

func slotMDCell(value string) string {
	value = strings.ReplaceAll(value, "|", "\\|")
	value = strings.ReplaceAll(value, "\n", " ")
	return value
}

func TestGovBenchV2SlotScoringRequiresSameRelationIdentityAndReadiness(t *testing.T) {
	relations := []slots.RelationDecision{
		{RelationID: "a1|a2", LeftDoc: "a.md", RightDoc: "a.md", DualReady: false},
		{RelationID: "b1|b2", LeftDoc: "b.md", RightDoc: "b.md", DualReady: true},
	}
	// 条目级真值：relation A 的 entry 对 / relation B 的 entry 对。
	trueA := [][]string{{"a1", "a2"}}
	trueB := [][]string{{"b1", "b2"}}
	if !govBenchV2SlotPairIdentity(relations, trueA) {
		t.Fatal("relation A identity should be detected")
	}
	if !govBenchV2SlotAnyDualReady(relations) {
		t.Fatal("relation B readiness should be detected independently")
	}
	if govBenchV2SlotSameRelationDeliverable(relations, trueA) {
		t.Fatal("relation A identity must not be combined with relation B readiness")
	}
	if !govBenchV2SlotSameRelationDeliverable(relations, trueB) {
		t.Fatal("relation B identity and readiness should be deliverable on the same relation")
	}
	// 自冲突（同一文档）的真 entry 对不得被「同文档但彼此不冲突」的 entry 对冒充。
	fabricated := []slots.RelationDecision{
		{RelationID: "cfg|mw", LeftDoc: "a.md", RightDoc: "a.md", DualReady: true},
	}
	if govBenchV2SlotPairIdentity(fabricated, trueA) {
		t.Fatal("same-doc entries that never declared a conflict must not match the true pair")
	}
	if govBenchV2SlotSameRelationDeliverable(fabricated, trueA) {
		t.Fatal("fabricated same-doc relation must not be deliverable")
	}
}

func TestGovBenchV2SlotsExportMarshalIncludesRuntimeFields(t *testing.T) {
	export := govBenchV2SlotsExport{Runs: []govBenchV2SlotsRun{{
		ManifestKind: "reference",
		Questions: []govBenchV2SlotsQuestion{{
			govBenchV2Question: govBenchV2Question{ID: "Q1"},
			Candidates: []govBenchV2SlotsCandidate{{
				govBenchV2Candidate: govBenchV2Candidate{Ref: "a.md#~0"},
				Text:                "timeout_config 规则",
				ConflictWith:        []string{},
			}},
		}},
	}}}
	data, err := json.Marshal(export)
	if err != nil {
		t.Fatal(err)
	}
	var decoded struct {
		Runs []struct {
			Questions []struct {
				Candidates []map[string]any `json:"candidates"`
			} `json:"questions"`
		} `json:"runs"`
	}
	if err := json.Unmarshal(data, &decoded); err != nil {
		t.Fatal(err)
	}
	candidate := decoded.Runs[0].Questions[0].Candidates[0]
	if candidate["text"] != "timeout_config 规则" {
		t.Fatalf("text missing from slots export: %s", data)
	}
	if _, ok := candidate["conflict_with"]; !ok {
		t.Fatalf("conflict_with missing from slots export: %s", data)
	}
}

func TestGovBenchV2SlotBaselineSummaryHasNoReservationCost(t *testing.T) {
	rows := []slotQuestionReport{{
		AddedRefs:              []string{"x.md#~0"},
		IrrelevantReservedRefs: []string{"x.md#~0"},
	}}
	baseline := summarizeGovBenchV2SlotSelection(rows, true)
	if baseline.IrrelevantReservedRefs != 0 || baseline.ReservedRefPrecision != nil {
		t.Fatalf("baseline summary must not inherit slot reservation cost: %+v", baseline)
	}
	slot := summarizeGovBenchV2SlotSelection(rows, false)
	if slot.IrrelevantReservedRefs != 1 || slot.ReservedRefPrecision == nil || *slot.ReservedRefPrecision != 0 {
		t.Fatalf("slot summary must report real reservation cost: %+v", slot)
	}
}
