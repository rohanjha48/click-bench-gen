#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3)"
fi
if ! "$PYTHON_BIN" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
  if command -v python3.12 >/dev/null 2>&1; then
    PYTHON_BIN="python3.12"
  else
    echo "ERROR: Python >=3.12 is required by harbor==0.25.0 (found $("$PYTHON_BIN" --version 2>&1))." >&2
    exit 1
  fi
fi
HARBOR_BIN="${HARBOR_BIN:-$ROOT_DIR/.venv/bin/harbor}"
if [ ! -x "$HARBOR_BIN" ]; then
  HARBOR_BIN="$(command -v harbor)"
fi
PYTEST_BIN="${PYTEST_BIN:-$ROOT_DIR/.venv/bin/pytest}"
if [ ! -x "$PYTEST_BIN" ]; then
  PYTEST_BIN="$PYTHON_BIN -m pytest"
fi

if [ -d "/Applications/Docker.app/Contents/Resources/bin" ]; then
  export PATH="/Applications/Docker.app/Contents/Resources/bin:$PATH"
fi

echo "[1/6] Checking pinned dependencies & target_repo..."
"$PYTHON_BIN" -c "import click_bench, harbor, pydantic, pytest" 2>/dev/null || "$PYTHON_BIN" -m pip install -q -e .
if [ ! -d "$ROOT_DIR/target_repo/src/click" ]; then
  git clone --filter=blob:none https://github.com/pallets/click.git "$ROOT_DIR/target_repo"
  git -C "$ROOT_DIR/target_repo" checkout 874ca2bc1c30d93a4ac6e36a15ed685eafe89097
fi

echo "[2/6] Running harbor lint across all 19 verified tasks..."
"$HARBOR_BIN" lint artifacts/verified/task_*

echo "[3/6] Verifying Harbor Docker rewards & mutant evidence..."
if [ "${RUN_HARBOR_DOCKER:-0}" = "1" ]; then
  "$PYTHON_BIN" -c '
from pathlib import Path
from click_bench.config import PipelineConfig, load_task_candidate_from_harbor_dir
from click_bench.sandbox import ThreeGateVerificationEngine
cfg = PipelineConfig(target_repo=Path("target_repo"), artifacts_dir=Path("artifacts"), seed=42)
engine = ThreeGateVerificationEngine(cfg)
for tdir in sorted(cfg.verified_dir.glob("task_*")):
    c = load_task_candidate_from_harbor_dir(tdir)
    rec = engine.verify_candidate(c, promote=False)
    assert rec.gate1_nop_reward == 0.0 and rec.gate2_oracle_reward == 1.0, f"Harbor check failed for {c.task_id}"
print("Live Harbor Docker checks passed for all 19 verified tasks")
'
fi

echo "[4/6] Building static bundle (Pass 1 & Pass 2) for byte-identical determinism..."
"$PYTHON_BIN" scripts/build_static.py
cp public/SHA256SUMS.txt /tmp/click_bench_sha_pass1.txt
"$PYTHON_BIN" scripts/build_static.py
diff -u /tmp/click_bench_sha_pass1.txt public/SHA256SUMS.txt
rm -f /tmp/click_bench_sha_pass1.txt
echo "Byte-identical SHA256SUMS.txt verified."

echo "[5/6] Running pytest suite..."
"$PYTHON_BIN" -m pytest -v

echo "[6/6] Running fail-closed truth gate (scripts/verify_claims.py)..."
"$PYTHON_BIN" scripts/verify_claims.py

echo "run_factory.sh completed successfully."
