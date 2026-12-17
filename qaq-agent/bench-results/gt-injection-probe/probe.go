package main

import (
	"context"
	"database/sql"
	"fmt"
	"path/filepath"
	"strings"

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/client"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/embed"
	"github.com/Yorha9e/qaq-agent/internal/model"
	"github.com/Yorha9e/qaq-agent/internal/prompt"
	"github.com/Yorha9e/qaq-agent/internal/signals"
	"github.com/Yorha9e/qaq-agent/internal/vector"
	_ "modernc.org/sqlite"
)

const (
	probeSchemaVersion = "gt-injection-probe-result-v2"
	candidateK         = 20
	probeTopK          = 6
)

type probeEvidence struct {
	SourceRef  string
	Path       string
	Section    string
	BlockIdx   int
	Status     string
	SourceType string
	Text       string
	ProjectID  string
	Conflict   bool
	Version    int
	Fuse       float64
}

type gtDoc struct {
	Path     string
	FirstRef string
}

type candidatePool struct {
	ByRef             map[string]probeEvidence
	FirstByDoc        map[string]probeEvidence
	RawPoolSize       int
	QualifiedPoolSize int
}

type oracleSelection struct {
	DocPath         string  `json:"doc_path"`
	SourceRef       string  `json:"source_ref"`
	Method          string  `json:"method"`
	CandidateBlocks int     `json:"candidate_blocks"`
	Cosine          float64 `json:"cosine"`
}

type armResult struct {
	Evidence              []probeEvidence
	ReplacedRefs          []string
	InjectedRefs          []string
	OracleInjectedRefs    []string
	OracleSelectionMethod string
	OracleCandidateBlocks int
	OracleSelections      []oracleSelection
	DroppedDueBudget      []string
	RawPoolSize           int
	QualifiedPoolSize     int
	GTDocsTotal           int
	GTInEvidence          int
	GTInCandidatePool     int
	GTNotInPool           bool
	GTNotInPoolDocs       []string
	GTDroppedDueBudget    bool
	GTDroppedDocs         []string
	GTAvgPosition         float64
	GTFirstCount          int
	GTPositions           map[string]int
}

type oracleLoader func(docPath string) (probeEvidence, oracleSelection, error)

func normalizeDocPath(ref string) string {
	if i := strings.IndexByte(ref, '#'); i >= 0 {
		ref = ref[:i]
	}
	return strings.ReplaceAll(strings.TrimSpace(ref), "\\", "/")
}

func uniqueGTDocs(q bench.Question) []gtDoc {
	out := make([]gtDoc, 0, len(q.ExpectRefs))
	seen := make(map[string]bool, len(q.ExpectRefs))
	for _, ref := range q.ExpectRefs {
		path := normalizeDocPath(ref)
		if path == "" || seen[path] {
			continue
		}
		seen[path] = true
		out = append(out, gtDoc{Path: path, FirstRef: ref})
	}
	return out
}

func retrieveCandidates(ctx context.Context, tools *client.ToolClient, q bench.Question, mode string) ([]model.Hit, error) {
	switch mode {
	case "A":
		res, err := tools.Retrieve(ctx, model.RetrieveRequest{Query: q.Question, K: candidateK})
		if err != nil {
			return nil, fmt.Errorf("mode A retrieve %s: %w", q.ID, err)
		}
		return res.Resp.Hits, nil
	case "B":
		domains := q.Domains()
		if len(domains) == 0 {
			return nil, fmt.Errorf("mode B %s has no project_domain", q.ID)
		}
		merged := make([]model.Hit, 0, len(domains)*candidateK)
		seen := make(map[string]bool)
		for _, domain := range domains {
			res, err := tools.Retrieve(ctx, model.RetrieveRequest{
				Query: q.Question, Filter: model.BuildFilter(domain, ""), K: candidateK,
			})
			if err != nil {
				return nil, fmt.Errorf("mode B retrieve %s domain %s: %w", q.ID, domain, err)
			}
			for _, hit := range res.Resp.Hits {
				ref := strings.TrimSpace(hit.Meta.SourceRef)
				if ref == "" {
					return nil, fmt.Errorf("mode B %s domain %s returned empty source_ref", q.ID, domain)
				}
				if seen[ref] {
					continue
				}
				seen[ref] = true
				merged = append(merged, hit)
			}
		}
		return merged, nil
	default:
		return nil, fmt.Errorf("unknown mode %q", mode)
	}
}

func evidenceFromHit(hit model.Hit) (probeEvidence, error) {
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
		ProjectID: hit.Meta.ProjectID, Conflict: hit.Meta.Conflict, Version: hit.Meta.Version,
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
		RawPoolSize: len(hits),
	}
	for _, hit := range hits {
		if hit.Meta.Status == model.StatusDeprecated || hit.Meta.AnchorState == model.AnchorUnresolved {
			continue
		}
		if !signals.QualifiedFor(hit, cfg.Retrieval.MinSim, mode) {
			continue
		}
		ev, err := evidenceFromHit(hit)
		if err != nil {
			return nil, err
		}
		if _, exists := pool.ByRef[ev.SourceRef]; exists {
			continue
		}
		pool.ByRef[ev.SourceRef] = ev
		pool.QualifiedPoolSize++
		doc := normalizeDocPath(ev.SourceRef)
		if _, exists := pool.FirstByDoc[doc]; !exists {
			pool.FirstByDoc[doc] = ev
		}
	}
	return pool, nil
}

func baselineEvidence(baseline bench.Result, pool *candidatePool) ([]probeEvidence, error) {
	if len(baseline.EvidenceRefs) != probeTopK {
		return nil, fmt.Errorf("baseline %s has %d evidence refs, want top-%d", baseline.QID, len(baseline.EvidenceRefs), probeTopK)
	}
	if baseline.Signals == nil {
		return nil, fmt.Errorf("baseline %s missing signals.evidence", baseline.QID)
	}
	fuse := make(map[string]float64, len(baseline.Signals.Evidence))
	for _, signal := range baseline.Signals.Evidence {
		if _, exists := fuse[signal.SourceRef]; exists {
			return nil, fmt.Errorf("baseline %s duplicate signal for %s", baseline.QID, signal.SourceRef)
		}
		fuse[signal.SourceRef] = signal.FuseRaw
	}
	out := make([]probeEvidence, 0, len(baseline.EvidenceRefs))
	for _, ref := range baseline.EvidenceRefs {
		ev, ok := pool.ByRef[ref]
		if !ok {
			return nil, fmt.Errorf("baseline %s ref %s not in qualified candidate pool (fail-closed)", baseline.QID, ref)
		}
		value, ok := fuse[ref]
		if !ok {
			return nil, fmt.Errorf("baseline %s ref %s missing selected fuse_raw", baseline.QID, ref)
		}
		ev.Fuse = value
		out = append(out, ev)
	}
	return out, nil
}

func gtPathSet(docs []gtDoc) map[string]bool {
	set := make(map[string]bool, len(docs))
	for _, doc := range docs {
		set[doc.Path] = true
	}
	return set
}

func containsGTDoc(evidence []probeEvidence, gt map[string]bool, path string) bool {
	for _, ev := range evidence {
		if gt[normalizeDocPath(ev.SourceRef)] && normalizeDocPath(ev.SourceRef) == path {
			return true
		}
	}
	return false
}

func stableGTFront(evidence []probeEvidence, gt map[string]bool) []probeEvidence {
	out := make([]probeEvidence, 0, len(evidence))
	for _, ev := range evidence {
		if gt[normalizeDocPath(ev.SourceRef)] {
			out = append(out, ev)
		}
	}
	for _, ev := range evidence {
		if !gt[normalizeDocPath(ev.SourceRef)] {
			out = append(out, ev)
		}
	}
	return out
}

func lowestFuseNonGT(evidence []probeEvidence, gt map[string]bool) int {
	index := -1
	for i, ev := range evidence {
		if gt[normalizeDocPath(ev.SourceRef)] {
			continue
		}
		if index < 0 || ev.Fuse < evidence[index].Fuse {
			index = i
		}
	}
	return index
}

func buildArm(arm string, baseline []probeEvidence, docs []gtDoc, pool *candidatePool, oracle oracleLoader) (armResult, error) {
	if arm != "baseline" && arm != "gt_front" && arm != "gt_inject" && arm != "gt_oracle" {
		return armResult{}, fmt.Errorf("unknown arm %q", arm)
	}
	gt := gtPathSet(docs)
	selected := append([]probeEvidence(nil), baseline...)
	result := armResult{
		Evidence:           selected,
		ReplacedRefs:       []string{},
		InjectedRefs:       []string{},
		OracleInjectedRefs: []string{},
		OracleSelections:   []oracleSelection{},
		DroppedDueBudget:   []string{},
		GTNotInPoolDocs:    []string{},
		GTDroppedDocs:      []string{},
		GTPositions:        make(map[string]int),
		RawPoolSize:        pool.RawPoolSize,
		QualifiedPoolSize:  pool.QualifiedPoolSize,
	}
	obtained := make(map[string]bool, len(docs))
	for _, doc := range docs {
		if _, ok := pool.FirstByDoc[doc.Path]; ok {
			obtained[doc.Path] = true
		}
	}

	if arm == "gt_front" {
		result.Evidence = stableGTFront(selected, gt)
	}
	if arm == "gt_inject" || arm == "gt_oracle" {
		for _, doc := range docs {
			if containsGTDoc(result.Evidence, gt, doc.Path) {
				continue
			}
			var (
				ev         probeEvidence
				found      bool
				fromOracle bool
			)
			if hit, ok := pool.FirstByDoc[doc.Path]; ok {
				ev, found = hit, true
			} else if arm == "gt_oracle" {
				if oracle == nil {
					return armResult{}, fmt.Errorf("gt_oracle loader is nil for %s", doc.Path)
				}
				loaded, selection, err := oracle(doc.Path)
				if err != nil {
					return armResult{}, fmt.Errorf("oracle load %s: %w", doc.Path, err)
				}
				ev, found, fromOracle = loaded, true, true
				obtained[doc.Path] = true
				result.OracleSelections = append(result.OracleSelections, selection)
				result.OracleSelectionMethod = selection.Method
				result.OracleCandidateBlocks += selection.CandidateBlocks
			}
			if !found {
				continue
			}
			if len(result.Evidence) < probeTopK {
				result.Evidence = append(result.Evidence, ev)
			} else {
				index := lowestFuseNonGT(result.Evidence, gt)
				if index < 0 {
					continue
				}
				result.ReplacedRefs = append(result.ReplacedRefs, result.Evidence[index].SourceRef)
				result.Evidence[index] = ev
			}
			result.InjectedRefs = append(result.InjectedRefs, ev.SourceRef)
			if fromOracle {
				result.OracleInjectedRefs = append(result.OracleInjectedRefs, ev.SourceRef)
			}
		}
		result.Evidence = stableGTFront(result.Evidence, gt)
	}

	result.GTDocsTotal = len(docs)
	inEvidence := make(map[string]bool)
	positionSum := 0
	for i, ev := range result.Evidence {
		path := normalizeDocPath(ev.SourceRef)
		if !gt[path] || inEvidence[path] {
			continue
		}
		inEvidence[path] = true
		result.GTPositions[path] = i + 1
		positionSum += i + 1
	}
	result.GTInEvidence = len(inEvidence)
	if result.GTInEvidence > 0 {
		result.GTAvgPosition = float64(positionSum) / float64(result.GTInEvidence)
	}
	if len(result.Evidence) > 0 && gt[normalizeDocPath(result.Evidence[0].SourceRef)] {
		result.GTFirstCount = 1
	}
	for _, doc := range docs {
		if _, ok := pool.FirstByDoc[doc.Path]; !ok {
			result.GTNotInPoolDocs = append(result.GTNotInPoolDocs, doc.Path)
		} else {
			result.GTInCandidatePool++
		}
	}
	result.GTNotInPool = len(result.GTNotInPoolDocs) > 0
	if len(docs) > probeTopK {
		for _, doc := range docs {
			if !inEvidence[doc.Path] && obtained[doc.Path] {
				result.GTDroppedDocs = append(result.GTDroppedDocs, doc.Path)
			}
		}
	}
	result.GTDroppedDueBudget = len(result.GTDroppedDocs) > 0
	return result, nil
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

func openOracleDB(dbPath string) (*sql.DB, error) {
	if strings.TrimSpace(dbPath) == "" {
		return nil, fmt.Errorf("oracle db path required")
	}
	abs, err := filepath.Abs(dbPath)
	if err != nil {
		return nil, fmt.Errorf("oracle resolve db path: %w", err)
	}
	dsn := "file:" + filepath.ToSlash(abs) + "?mode=ro&_pragma=busy_timeout(10000)"
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, fmt.Errorf("oracle open db %s: %w", abs, err)
	}
	db.SetMaxOpenConns(1)
	return db, nil
}

const oracleLookupColumns = `path, COALESCE(section,''), COALESCE(block_idx,0), COALESCE(text,''),
	COALESCE(status,''), COALESCE(source_type,''), COALESCE(project_id,''), COALESCE(version,0)`

func loadOracleCandidateBlocks(db *sql.DB, docPath string) ([]probeEvidence, error) {
	const statusOrder = `CASE status WHEN 'active' THEN 0 WHEN 'pending' THEN 1 WHEN 'historical' THEN 2 ELSE 3 END`
	rows, err := db.Query(`SELECT `+oracleLookupColumns+` FROM entries
		WHERE path=? AND status IN ('active','pending','historical')
		ORDER BY `+statusOrder+`, version DESC, section, block_idx, id`, docPath)
	if err != nil {
		return nil, fmt.Errorf("query oracle candidates: %w", err)
	}
	defer func() { _ = rows.Close() }()
	candidates := make([]probeEvidence, 0)
	for rows.Next() {
		var ev probeEvidence
		if err := rows.Scan(
			&ev.Path, &ev.Section, &ev.BlockIdx, &ev.Text, &ev.Status, &ev.SourceType, &ev.ProjectID, &ev.Version,
		); err != nil {
			return nil, fmt.Errorf("scan oracle candidate: %w", err)
		}
		ev.SourceRef = fmt.Sprintf("%s#%s~%d", ev.Path, ev.Section, ev.BlockIdx)
		if normalizeDocPath(ev.SourceRef) != docPath {
			return nil, fmt.Errorf("oracle candidate path mismatch: %s != %s", ev.SourceRef, docPath)
		}
		candidates = append(candidates, ev)
	}
	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("iterate oracle candidates: %w", err)
	}
	if len(candidates) == 0 {
		return nil, fmt.Errorf("%w: %s", bench.ErrEvidenceEntryMissing, docPath)
	}
	return candidates, nil
}

func selectOracleEvidence(ctx context.Context, embedder embed.Embedder, question string, candidates []probeEvidence) (probeEvidence, oracleSelection, error) {
	if len(candidates) == 0 {
		return probeEvidence{}, oracleSelection{}, fmt.Errorf("oracle has no candidate blocks")
	}
	queryVec, err := embedder.Embed(ctx, question)
	if err != nil {
		return probeEvidence{}, oracleSelection{}, fmt.Errorf("embed oracle question: %w", err)
	}
	texts := make([]string, 0, len(candidates))
	for _, candidate := range candidates {
		texts = append(texts, candidate.Text)
	}
	vectors, err := embedder.EmbedBatch(ctx, texts)
	if err != nil {
		return probeEvidence{}, oracleSelection{}, fmt.Errorf("embed oracle blocks: %w", err)
	}
	if len(vectors) != len(candidates) {
		return probeEvidence{}, oracleSelection{}, fmt.Errorf("embedding returned %d vectors for %d blocks", len(vectors), len(candidates))
	}
	best := -1
	bestScore := 0.0
	for i, vec := range vectors {
		score := vector.Cosine(queryVec, vec)
		if best < 0 || score > bestScore {
			best, bestScore = i, score
		}
	}
	selected := candidates[best]
	selected.Fuse = bestScore
	return selected, oracleSelection{
		DocPath: selected.Path, SourceRef: selected.SourceRef, Method: "embedding_cosine",
		CandidateBlocks: len(candidates), Cosine: bestScore,
	}, nil
}

func loadOracleEvidence(ctx context.Context, db *sql.DB, embedder embed.Embedder, question, docPath string) (probeEvidence, oracleSelection, error) {
	candidates, err := loadOracleCandidateBlocks(db, docPath)
	if err != nil {
		return probeEvidence{}, oracleSelection{}, err
	}
	return selectOracleEvidence(ctx, embedder, question, candidates)
}
