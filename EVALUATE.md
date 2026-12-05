# Evaluating `click-bench-gen`

Step-by-step commands for an external evaluator or judge to verify the `click-bench-gen` Harbor `0.25.x` benchmark, AST mutation engine, real LLM evaluation logs, and static dashboard from raw artifacts on disk.

## Prerequisites

- Docker daemon running (`docker info`) — required only for live Harbor container execution (`harbor run` / `RUN_HARBOR_DOCKER=1`)
- Python 3.12+ with `.venv` (`python3 -m venv .venv && source .venv/bin/activate && pip install -e .`)
- `harbor==0.25.*` installed (`harbor --version`)

## 1. Lint All 19 Verified Harbor Task Packages

All 19 in-scope verified feature tasks (`task_001`–`task_019`; original bug fixes archived under `artifacts/excluded_out_of_scope/`, ID map in `artifacts/task_id_map.json`) conform to Harbor `v0.25.x` (`schema_version = "1.4"`, `environment_mode = "separate"`, pinned `pytest==8.3.5`, full 40-char `base_commit`):

```bash
.venv/bin/harbor lint artifacts/verified/task_*
```

Expected: `0` lint findings, exit code `0`.

## 2. Verify Reproducible Build & Raw Evidence Integrity

Run the fail-closed truth gate to assert that every number in `artifacts/reports/metrics.json`, `public/data/*.json` (including `public/data/tasks_full.json`), `public/harbor_click_benchmark.zip`, `README.md`, and `EVALUATE.md` matches raw `reward.txt` and disk artifacts:

```bash
.venv/bin/python scripts/verify_claims.py
```

Run the full factory pipeline end-to-end (dependency check, `harbor lint`, deterministic static bundle build, double-build `SHA256SUMS.txt` byte-identity check, `pytest -v`, and `verify_claims.py`):

```bash
./run_factory.sh
```

Or run the read-only walkthrough demonstration script (lint + `task_001` mutation proof + aggregate verification):

```bash
./scripts/demo_pipeline.sh
```

## 3. Official Guide Commands: Harbor Verification in Docker

Using the exact official hackathon guide invocation, run `nop` (expected reward `0.0`) and `oracle` (expected reward `1.0`) against any verified task:

```bash
harbor run -p artifacts/verified/task_001 -a nop -k 1 -o /tmp/harbor_out_nop --no-delete -y
harbor run -p artifacts/verified/task_001 -a oracle -k 1 -o /tmp/harbor_out_oracle --no-delete -y
```

### Judge Path in Docker

From a clean machine with Docker running:

```bash
git clone https://github.com/rohanjha48/click-bench-gen.git && cd click-bench-gen
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
./run_factory.sh
# Optional: re-execute Harbor Docker nop + oracle checks live across all 19 verified tasks
RUN_HARBOR_DOCKER=1 ./run_factory.sh
# Or run the narrated demo walkthrough with live Docker nop + oracle on task_001:
RUN_HARBOR_DOCKER=1 ./scripts/demo_pipeline.sh
```

> **Note on the root `Dockerfile`:** The repository-root `Dockerfile` builds and serves the **FastAPI web viewer and static workbench (`public/`)** via `click-bench serve`; it does **not** run Harbor containers or Docker-in-Docker verification. Use `harbor run` (or `RUN_HARBOR_DOCKER=1`) directly on a host with Docker installed.

Archived raw Harbor execution logs (`reward.txt`, `test-stdout.txt`, `result.json`) across all 19 in-scope tasks (`nop` and `oracle` for `task_001`–`task_019`, plus `mutant_1` Harbor logs for `task_001`–`task_015`; full AST mutation evidence for all 19 tasks is in `artifacts/evidence/<task_id>/mutant_breakdown.json`, and 3-repeat `oracle` logs are in `artifacts/harbor_runs/<task_id>/oracle/`) are committed in the repository (`task_018`/`task_019` archived logs correspond to prior IDs `task_023`/`task_024` per `artifacts/task_id_map.json`).

## 4. Run Automated Unit & Rubric Compliance Tests

```bash
.venv/bin/pytest -v
```

`tests/test_rubric_compliance.py` verifies both alternate-solution acceptance (2 distinct alternates) and lazy/stub-solution rejection (2 distinct stubs) across all 19 in-scope tasks (`task_001`–`task_019`).

## 5. Measured Verification Summary (`N = 19`)

- **Verified Tasks:** 19 (`task_001`–`task_019`, `0` `harbor lint` findings) across 7 behavioral archetypes (excluded bug fixes archived in `artifacts/excluded_out_of_scope/`)
- **Harbor Baseline & Gold:** `nop = 0.0`, 3× repeatable `oracle = 1.0` across all 19 tasks
- **Enclosing-Scope AST Mutants:** `412 / 427` killed (`96.5%` aggregate, every task `>= 86.7%`)
