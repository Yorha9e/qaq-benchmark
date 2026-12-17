package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"

	"github.com/Yorha9e/qaq-agent/internal/client"
	"github.com/Yorha9e/qaq-agent/internal/model"
)

var errQueryDrift = errors.New("query project_id is outside the allowed project domains")

type queryArguments struct {
	Query     string `json:"query"`
	ProjectID string `json:"project_id,omitempty"`
	K         int    `json:"k,omitempty"`
}

// KBQueryPlugin exposes one function, query, backed directly by /v1/retrieve.
// Snapshot degradation is intentionally disabled: authoritative tool errors must
// remain errors in this experiment.
type KBQueryPlugin struct {
	client         *client.ToolClient
	allowed        map[string]bool
	requireProject bool
}

func NewKBQueryPlugin(server, token string, allowedProjectIDs []string, requireProject bool) *KBQueryPlugin {
	allowed := make(map[string]bool, len(allowedProjectIDs))
	for _, id := range allowedProjectIDs {
		if id = strings.TrimSpace(id); id != "" {
			allowed[id] = true
		}
	}
	return &KBQueryPlugin{
		client:         client.NewToolClient(server, token, ""),
		allowed:        allowed,
		requireProject: requireProject,
	}
}

func (p *KBQueryPlugin) Name() string { return "kb-query" }

func (p *KBQueryPlugin) Tools() []ToolDefinition {
	required := []string{"query"}
	if p.requireProject {
		required = append(required, "project_id")
	}
	return []ToolDefinition{{
		Name:        "query",
		Description: "Retrieve knowledge-base evidence for a query. Use project_id to stay inside the current project scope.",
		InputSchema: map[string]any{
			"type": "object",
			"properties": map[string]any{
				"query":      map[string]any{"type": "string"},
				"project_id": map[string]any{"type": "string"},
				"k":          map[string]any{"type": "integer", "minimum": 1, "maximum": 50},
			},
			"required":             required,
			"additionalProperties": false,
		},
	}}
}

func (p *KBQueryPlugin) Invoke(ctx context.Context, name string, raw json.RawMessage) (ToolResult, error) {
	if name != "query" {
		return ToolResult{}, fmt.Errorf("unknown plugin tool %q", name)
	}
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(raw, &fields); err != nil {
		return ToolResult{}, fmt.Errorf("decode query arguments: %w", err)
	}
	for key := range fields {
		switch key {
		case "query", "project_id", "k":
		default:
			return ToolResult{}, fmt.Errorf("unexpected query argument %q", key)
		}
	}
	var args queryArguments
	if err := json.Unmarshal(raw, &args); err != nil {
		return ToolResult{}, fmt.Errorf("decode query arguments: %w", err)
	}
	args.Query = strings.TrimSpace(args.Query)
	args.ProjectID = strings.TrimSpace(args.ProjectID)
	if args.Query == "" {
		return ToolResult{}, fmt.Errorf("query requires a non-empty query")
	}
	if p.requireProject && args.ProjectID == "" {
		return ToolResult{}, fmt.Errorf("query requires project_id in scoped mode")
	}
	if args.ProjectID != "" && len(p.allowed) > 0 && !p.allowed[args.ProjectID] {
		return ToolResult{}, fmt.Errorf("%w: %q", errQueryDrift, args.ProjectID)
	}
	if args.K <= 0 {
		args.K = 20
	}
	if args.K > 50 {
		args.K = 50
	}
	result, err := p.client.Retrieve(ctx, model.RetrieveRequest{
		Query:  args.Query,
		Filter: model.BuildFilter(args.ProjectID, ""),
		K:      args.K,
	})
	if err != nil {
		return ToolResult{}, err
	}
	if result.Degraded {
		return ToolResult{}, fmt.Errorf("query returned degraded snapshot; probe forbids snapshot degradation")
	}
	return ToolResult{Tool: "query", Query: args.Query, ProjectID: args.ProjectID, Hits: result.Resp.Hits}, nil
}
