#!/usr/bin/env bash
set -e
ROOT="<QAQ_RESULTS>/bench-results/action-guidance-ab"
QAQ_ROOT="<QAQ_ROOT>/qaq-agent"
RUNNER="$QAQ_ROOT/bench-harness/pi-query-bench/run-bench.mjs"

"$QAQ_ROOT/bin/qaqd.exe" -config "$QAQ_ROOT/config-bench.toml" -addr 127.0.0.1:8096 > "$ROOT/qaqd-8096-arms.log" 2>&1 &
qaqd_pid=$!
pids=()
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  kill "$qaqd_pid" 2>/dev/null || true
  wait "$qaqd_pid" 2>/dev/null || true
}
trap cleanup EXIT INT TERM
ready=0
for i in $(seq 1 30); do
  code=$(curl -sS --max-time 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:8096/healthz 2>/dev/null || true)
  if [ "$code" = "200" ]; then ready=1; break; fi
  sleep 1
done
if [ "$ready" != "1" ]; then echo "qaqd 8096 failed"; exit 1; fi

node "$RUNNER" --questions "$ROOT/questions-24-runtime.jsonl" --out "$ROOT" --mode B --arm-name ab-baseline --prompt-profile combo --retrieval-policy multi-domain --max-tool-calls 3 --max-turns 8 --action-mode none --force > "$ROOT/ab-baseline.log" 2>&1 &
pids+=("$!")
node "$RUNNER" --questions "$ROOT/questions-24-runtime.jsonl" --out "$ROOT" --mode B --arm-name ab-format --prompt-profile combo --retrieval-policy multi-domain --max-tool-calls 3 --max-turns 8 --action-mode emit --force > "$ROOT/ab-format.log" 2>&1 &
pids+=("$!")
node "$RUNNER" --questions "$ROOT/questions-24-runtime.jsonl" --out "$ROOT" --mode B --arm-name ab-guided --prompt-profile combo --retrieval-policy multi-domain --max-tool-calls 3 --max-turns 8 --action-mode guided --guidance-file "$ROOT/go-recommendations.guidance.json" --force > "$ROOT/ab-guided.log" 2>&1 &
pids+=("$!")

for pid in "${pids[@]}"; do wait "$pid"; done
echo "pi_arms=ok"
