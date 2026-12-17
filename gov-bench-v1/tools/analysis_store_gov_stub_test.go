// Package analysisstoregov is a validation-only overlay stub.
// The original file is an overlay analysis snippet that intentionally references
// internal/bench unexported symbols and is not a standalone Go package.
package analysisstoregov

import "testing"

func TestOverlayOnlyAnalysisSnippet(t *testing.T) {
	t.Skip("validation overlay: original analysis snippet is exercised via gov-bench-v1/tools/gov-bench-overlay.json")
}
