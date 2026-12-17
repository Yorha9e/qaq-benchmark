package main

import (
	"fmt"
	"sort"
	"strings"
	"unicode/utf8"

	"github.com/Yorha9e/qaq-agent/internal/bench"
	"github.com/Yorha9e/qaq-agent/internal/config"
	"github.com/Yorha9e/qaq-agent/internal/credit"
	"github.com/Yorha9e/qaq-agent/internal/model"
	"github.com/Yorha9e/qaq-agent/internal/prompt"
	"github.com/Yorha9e/qaq-agent/internal/signals"
)

const (
	candidateK         = 20
	maxEvidence        = 16
	plannerEvidenceLen = 1200
)

type probeEvidence struct {
	SourceRef      string
	Path           string
	Section        string
	BlockIdx       int
	Status         string
	SourceType     string
	Text           string
	ProjectID      string
	Scope          string
	AnchorState    string
	Conflict       bool
	Version        int
	Sim            float64
	NormSim        float64
	Credit         float64
	Fuse           float64
	ScoreAvailable bool
}

type candidatePool struct {
	ByRef             map[string]probeEvidence
	Ordered           []probeEvidence
	RawPoolSize       int
	QualifiedPoolSize int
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

func evidenceFromHit(hit model.Hit) (probeEvidence, error) {
	ref := strings.TrimSpace(hit.Meta.SourceRef)
	parsed, err := bench.ParseSourceRef(ref)
	if err != nil {
		return probeEvidence{}, fmt.Errorf("parse source_ref %q: %w", ref, err)
	}
	if parsed.String() != ref {
		return probeEvidence{}, fmt.Errorf("non-canonical source_ref %q", ref)
	}
	return probeEvidence{
		SourceRef: ref, Path: parsed.Path, Section: parsed.Section, BlockIdx: parsed.BlockIdx,
		Status: hit.Meta.Status, SourceType: hit.Meta.SourceType, Text: hit.Text,
		ProjectID: hit.Meta.ProjectID, Scope: hit.Meta.Scope, AnchorState: hit.Meta.AnchorState,
		Conflict: hit.Meta.Conflict, Version: hit.Meta.Version, Sim: hit.Sim,
	}, nil
}

func buildCandidatePool(hits []model.Hit, cfg *config.Config) (*candidatePool, error) {
	mode, err := signals.ParseQualMode(cfg.Bench.QualificationMode)
	if err != nil {
		return nil, err
	}
	pool := &candidatePool{ByRef: make(map[string]probeEvidence), RawPoolSize: len(hits)}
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
		pool.Ordered = append(pool.Ordered, ev)
		pool.QualifiedPoolSize++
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
		anchor := ev.AnchorState
		if anchor == "" {
			anchor = model.AnchorResolved
		}
		ev.Credit = calc.Evidence(credit.Signal{
			Fresh: signals.FreshFor(ev.Status), Auth: signals.AuthFor(ev.SourceType, false),
			ScopeFit: signals.ScopeFitForProjects(ev.Scope, domains), Anchor: signals.AnchorFor(anchor), Conflict: conflict,
		})
		ev.NormSim = normalized[i]
		ev.Fuse = calc.Fuse(ev.NormSim, ev.Credit)
		ev.ScoreAvailable = true
		pool.ByRef[ev.SourceRef] = *ev
	}
}

func finalizeEvidence(pool *candidatePool, limit int, q bench.Question, cfg *config.Config) []probeEvidence {
	if pool == nil || len(pool.Ordered) == 0 {
		return []probeEvidence{}
	}
	scoreCandidatePool(pool, q, cfg)
	out := append([]probeEvidence(nil), pool.Ordered...)
	sort.SliceStable(out, func(i, j int) bool {
		if out[i].Fuse != out[j].Fuse {
			return out[i].Fuse > out[j].Fuse
		}
		if out[i].Credit != out[j].Credit {
			return out[i].Credit > out[j].Credit
		}
		return out[i].SourceRef < out[j].SourceRef
	})
	if limit > 0 && len(out) > limit {
		out = out[:limit]
	}
	return out
}

func evidenceRefs(evidence []probeEvidence) []string {
	out := make([]string, 0, len(evidence))
	for _, ev := range evidence {
		out = append(out, ev.SourceRef)
	}
	return out
}

func probePromptLabels(q bench.Question, mode string, projects map[string]string) (projectID, projectName, scope string, err error) {
	domains := q.Domains()
	switch mode {
	case "A":
		projectID = q.PrimaryDomain()
		if projectID == "" {
			return "", "全域", model.ScopeGlobal, nil
		}
		return projectID, projectID, model.ScopeProjPfx + projectID, nil
	case "B":
		if len(domains) == 0 {
			return "", "", "", fmt.Errorf("mode B %s has no project_domain", q.ID)
		}
		projectID = domains[0]
		if len(domains) == 1 {
			projectName = projects[projectID]
			if projectName == "" {
				projectName = projectID
			}
		} else {
			projectName = strings.Join(domains, "/")
		}
		return projectID, projectName, model.ScopeProjPfx + projectID, nil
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

func applyGTStats(row *pluginProbeResult, q bench.Question, evidence []probeEvidence) {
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
	seen := make(map[string]bool)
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

func filterHitsToScope(hits []model.Hit, q bench.Question) (allowed []model.Hit, violations []string) {
	domains := q.Domains()
	if len(domains) == 0 {
		return hits, nil
	}
	allowedSet := make(map[string]bool, len(domains))
	for _, domain := range domains {
		allowedSet[domain] = true
	}
	for _, hit := range hits {
		projectID := strings.TrimSpace(hit.Meta.ProjectID)
		scope := strings.TrimSpace(hit.Meta.Scope)
		if projectID == "" || projectID == "global" || scope == model.ScopeGlobal || allowedSet[projectID] {
			allowed = append(allowed, hit)
			continue
		}
		if ref := strings.TrimSpace(hit.Meta.SourceRef); ref != "" {
			violations = append(violations, ref)
		}
	}
	return allowed, uniqueStrings(violations)
}

func plannerEvidence(pool *candidatePool, q bench.Question, cfg *config.Config) []probeEvidence {
	if pool == nil || len(pool.Ordered) == 0 {
		return nil
	}
	scoreCandidatePool(pool, q, cfg)
	out := append([]probeEvidence(nil), pool.Ordered...)
	sort.SliceStable(out, func(i, j int) bool {
		if out[i].Fuse != out[j].Fuse {
			return out[i].Fuse > out[j].Fuse
		}
		if out[i].Credit != out[j].Credit {
			return out[i].Credit > out[j].Credit
		}
		return out[i].SourceRef < out[j].SourceRef
	})
	return out
}
