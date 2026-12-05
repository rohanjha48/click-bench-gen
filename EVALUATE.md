# Evaluating `click-bench-gen`

This document provides step-by-step commands for an external evaluator to verify the `click-bench-gen` Harbor `0.25.x` benchmark, AST mutation engine, real LLM evaluation logs, and static dashboard from raw artifacts on disk.

## Prerequisites

- Docker daemon running (`docker info`)
- Python 3.12+ with `.venv` (or `pip install -e .`)
- `harbor==0.25.*` installed (`harbor --version`)

## 1. Lint All 24 Verified Harbor Task Packages

Every task under `artifacts/verified/task_001` through `artifacts/verified/task_024` conforms to Harbor `v0.25.x` (`schema_version = "1.4"`, `environment_mode = "separate"`, pinned `pytest==8.3.5`, no legacy flat files):

```bash
.venv/bin/harbor lint artifacts/verified/task_*
```

Expected: `0` lint findings, exit code `0`.

## 2. Verify Reproducible Build & Raw Evidence Integrity

Run the truth gate to assert that every number in `artifacts/reports/metrics.json`, `public/data/*.json` (including `public/data/tasks_full.json`), `public/harbor_click_benchmark.zip`, `README.md`, and `EVALUATE.md` matches raw `reward.txt` and model evaluation logs under `evidence/`:

```bash
.venv/bin/python scripts/verify_claims.py
```

Run the full factory pipeline end-to-end (including Harbor preflight, deterministic static bundle build, double-build `SHA256SUMS.txt` byte-identity check, `harbor lint`, `pytest -v`, and `verify_claims.py`):

```bash
./run_factory.sh
```

## 3. Run Real Harbor Verification in Docker

To re-run Harbor `nop` (baseline, expected reward `0.0`) and `oracle` (gold patch, expected reward `1.0`) against any verified task:

```bash
harbor run --agent nop -p artifacts/verified/task_001
harbor run --agent oracle -p artifacts/verified/task_001
```

Archived raw Harbor execution logs (`reward.txt`, `test-stdout.txt`, `result.json`) across all 24 tasks (`nop` and `oracle` for `task_001`–`task_024`, plus `mutant_1` Harbor logs for `task_001`–`task_015`; full AST mutation evidence for all 24 tasks is in `artifacts/evidence/<task_id>/mutant_breakdown.json`) are stored under `evidence/harbor/<task_id>/`.

## 4. Run Automated Unit & Rubric Compliance Tests

```bash
.venv/bin/pytest -v
```

`tests/test_rubric_compliance.py` verifies both alternate-solution acceptance (2 distinct alternates) and lazy/stub-solution rejection (2 distinct stubs) across all 24 tasks (`8` archetypes × `3` difficulty tiers).

## 5. Measured Verification Summary

- **Verified Tasks:** 24 (`task_001` through `task_024`, 0 `harbor lint` findings) across 8 behavioral archetypes
- **Harbor Baseline & Gold:** `nop = 0.0`, 3× repeatable `oracle = 1.0` across all 24 tasks
- **Enclosing-Scope AST Mutants:** `529 / 551` killed (`96.0%` aggregate, every task `>= 86.7%`)

