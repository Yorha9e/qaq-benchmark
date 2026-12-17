package main

import (
	"context"
	"encoding/json"

	"github.com/Yorha9e/qaq-agent/internal/model"
)

// ToolDefinition is the minimal host-visible function contract.
type ToolDefinition struct {
	Name        string         `json:"name"`
	Description string         `json:"description"`
	InputSchema map[string]any `json:"input_schema"`
}

// ToolResult is the normalized result returned by a plugin tool.
type ToolResult struct {
	Tool      string      `json:"tool"`
	Query     string      `json:"query"`
	ProjectID string      `json:"project_id,omitempty"`
	Hits      []model.Hit `json:"hits"`
}

// Plugin is deliberately smaller than a production plugin runtime. The probe
// only needs discovery and synchronous invocation to validate the query tool.
type Plugin interface {
	Name() string
	Tools() []ToolDefinition
	Invoke(ctx context.Context, name string, arguments json.RawMessage) (ToolResult, error)
}
