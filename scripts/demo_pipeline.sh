#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3)"
fi
HARBOR_BIN="${HARBOR_BIN:-$ROOT_DIR/.venv/bin/harbor}"
if [ ! -x "$HARBOR_BIN" ]; then
  HARBOR_BIN="$(command -v harbor)"
fi

if [ -d "/Applications/Docker.app/Contents/Resources/bin" ]; then
  export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
fi

echo "=== [Stage 1/5] Pinned Base Repository & Scope ==="
"$PYTHON_BIN" - <<'EOF'
import json
from pathlib import Path
from click_bench.config import PipelineConfig

cfg = PipelineConfig()
verified = sorted(p.name for p in cfg.verified_dir.glob("task_*") if p.is_dir())
metrics = json.loads((cfg.reports_dir / "metrics.json").read_text(encoding="utf-8"))
archs = metrics.get("synthesis", {}).get("archetype_distribution", {})
print(f"Repo URL       : {cfg.repo_url}")
print(f"Pinned Commit  : {cfg.pinned_commit} (click 8.1.7)")
print(f"Verified Tasks : {len(verified)} ({verified[0]} .. {verified[-1]}; bug-fix tasks excluded in artifacts/excluded_out_of_scope/)")
print(f"Archetypes     : {len(archs)} -> {archs}")
EOF

echo ""
echo "=== [Stage 2/5] Harbor v0.25.x Package Lint (19 Verified Feature Tasks) ==="
"$HARBOR_BIN" lint artifacts/verified/task_*
echo "harbor lint passed with 0 findings across all verified tasks."

echo ""
echo "=== [Stage 3/5] Harbor NOP (0.0) & Oracle (1.0) Check on task_001 ==="
if [ "${RUN_HARBOR_DOCKER:-0}" = "1" ]; then
  TMP_OUT="$(mktemp -d)"
  trap 'rm -rf "$TMP_OUT"' EXIT
  echo "Running: harbor run -p artifacts/verified/task_001 -a nop -k 1 -o $TMP_OUT/nop --no-delete -y"
  "$HARBOR_BIN" run -p artifacts/verified/task_001 -a nop -k 1 -o "$TMP_OUT/nop" --no-delete -y
  echo "Running: harbor run -p artifacts/verified/task_001 -a oracle -k 1 -o $TMP_OUT/oracle --no-delete -y"
  "$HARBOR_BIN" run -p artifacts/verified/task_001 -a oracle -k 1 -o "$TMP_OUT/oracle" --no-delete -y
  NOP_REWARD="$(find "$TMP_OUT/nop" -name reward.txt -exec cat {} + | tr -d '[:space:]')"
  ORACLE_REWARD="$(find "$TMP_OUT/oracle" -name reward.txt -exec cat {} + | tr -d '[:space:]')"
  echo "Live Harbor Docker rewards -> nop=${NOP_REWARD}, oracle=${ORACLE_REWARD}"
else
  echo "(RUN_HARBOR_DOCKER!=1: printing archived Harbor rewards; set RUN_HARBOR_DOCKER=1 for live container execution)"
  NOP_REWARD="$(tr -d '[:space:]' < artifacts/evidence/task_001/reward_nop.txt)"
  ORACLE_REWARD="$(tr -d '[:space:]' < artifacts/evidence/task_001/reward_oracle.txt)"
  echo "Archived task_001 rewards -> nop=${NOP_REWARD}, oracle=${ORACLE_REWARD}"
fi

echo ""
echo "=== [Stage 4/5] Enclosing-Scope AST Mutation Proof (task_001 & Aggregate) ==="
"$PYTHON_BIN" - <<'EOF'
import json
from pathlib import Path

t1 = json.loads(Path("artifacts/evidence/task_001/mutant_breakdown.json").read_text(encoding="utf-8"))
m = json.loads(Path("artifacts/reports/metrics.json").read_text(encoding="utf-8"))
mut = m["gate_verification"]["mutation_testing"]
print(f"task_001 (DurationParamType) : {t1['killed_mutants']}/{t1['total_mutants']} mutants killed ({100.0 * t1['kill_rate']:.1f}%)")
print(f"Suite aggregate (19 tasks)   : {mut['killed_mutants']}/{mut['total_mutants']} mutants killed ({mut['mean_mutation_kill_rate_pct']}%)")
EOF

echo ""
echo "=== [Stage 5/5] Fail-Closed Truth Gate (scripts/verify_claims.py) ==="
"$PYTHON_BIN" scripts/verify_claims.py
