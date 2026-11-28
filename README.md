# click-bench-gen

`click-bench-gen` extracts AST anchors from `pallets/click` (`8.1.7`, commit `874ca2b`), synthesizes 15 feature-development tasks across 5 behavioral archetypes and 3 difficulty tiers, verifies candidates inside isolated sandboxes through 3 gates, and benchmarks LLMs on the verified suite.

## Quickstart

Install editable dependencies (Python 3.11+):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Run the full CLI pipeline or individual stages:

```bash
click-bench init --seed 42
click-bench generate --count 15 --seed 42
click-bench validate --seed 42
click-bench benchmark --seed 42
click-bench report --seed 42

# Or execute all 5 stages sequentially:
click-bench pipeline --count 15 --seed 42
```

Start the local FastAPI web workbench (`http://127.0.0.1:8000`):

```bash
click-bench serve --port 8000
```

Run the test suite:

```bash
pytest -v tests/test_pipeline.py
```

Set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY` in `.env` (see `.env.example`) to benchmark live provider APIs; unset providers fall back to deterministic seeded runs.

## Architecture & 3-Gate Verification

### Repository Layout

- `src/click_bench/ast_analyzer.py`: Parses `target_repo/src/click/` with Python `ast` (`16` modules, `66` classes, `117` functions, `333` methods, `10,124` LOC, `41,184` AST nodes).
- `src/click_bench/synthesizer.py`: Builds issue-style specifications, reference patches, and pytest suites (`15` tasks at `seed=42`: `5` archetypes x `3` tiers).
- `src/click_bench/mutator.py`: Injects syntax-valid AST mutations (`ConditionInverter`, `ComparisonOperatorMutator`, `BinaryOperatorMutator`, `ReturnValueMutator`, `AssignMutator`) scoped to modified diff lines or target symbols.
- `src/click_bench/sandbox.py`: Runs candidate tasks and `pytest` checks inside isolated `git worktree` (or isolated directory copy) sandboxes with stripped secret environment variables.
- `src/click_bench/benchmark.py`: Evaluates models with `specification.md` and target source files only (`solution.patch`, `test.patch`, and mutants withheld).
- `src/click_bench/reporter.py`: Generates `artifacts/reports/metrics.json`, `benchmark_report.md`, and `benchmark_report.html`.
- `src/click_bench/server.py` & `src/click_bench/static/`: FastAPI REST/SSE workbench with client-side Pyodide (`3.12`) execution fallback when `/api/health` is unavailable.

### Verification Gates

| Gate | Requirement | Rejection Criterion |
|---|---|---|
| **Gate 1 (F2P)** | `test.patch` runs on unmodified `pallets/click` | Rejected if tests pass (`exit_code == 0`) on baseline |
| **Gate 2 (Correctness)** | `solution.patch` + `test.patch` run against Click baseline | Rejected if feature tests fail or existing tests regress |
| **Gate 3 (Mutation Kill)** | `ASTCodeMutator` mutates modified lines (`kill >= 80.0%` in custom audit; target mutant killed on synthesized tasks) | Rejected if mutant survives all assertions |

## Suite & Benchmark Metrics

Snapshot from [artifacts/reports/metrics.json](artifacts/reports/metrics.json) (`seed=42`, `15` tasks, `60` model runs):

- **Candidate Synthesis & Verification**: `15/15` passed Gates 1–3 (`100.0%` yield); `15/15` AST mutants killed (`100.0%`).
- **Model Runs (`benchmark_raw.json`)**:

| Model Family | Pass@1 (%) | Regression-Free (%) | Regression-Break (%) | Syntax Valid (%) | Avg Latency (s) | Avg Tokens |
|---|---|---|---|---|---|---|
| `claude-3-5-sonnet` | 0.0% | 86.7% | 13.3% | 86.7% | 2.02s | 825 |
| `gpt-4o` | 0.0% | 93.3% | 6.7% | 93.3% | 2.33s | 836 |
| `gemini-2.5-pro` | 0.0% | 93.3% | 6.7% | 93.3% | 2.64s | 813 |
| `gpt-4o-mini` | 0.0% | 73.3% | 26.7% | 73.3% | 1.23s | 724 |

## Limitations

1. **Local AST Mutation Scope**: Operator, comparison, return-value, and assignment mutations test local branching logic (`>= 80%` threshold in the interactive auditor) and do not catch architectural antipatterns, memory leaks, or asymptotic complexity regressions.
2. **Tier 3 Hard Task Invariant Collisions**: Multi-method edits touching `pallets/click` parser loops or context teardown hooks risk breaking existing Click regression tests, reducing raw synthesis yield relative to `tier_1_easy`.
3. **Target Repository Domain Scope**: Pinning to `pallets/click` measures synchronous CLI parsing, terminal formatting, and parameter coercion; it does not evaluate `asyncio` concurrency or network I/O.

## Deployment

### Cloudflare Static Bundle + Pyodide Fallback

Build `public/` assets and JSON snapshots, then deploy with Wrangler (`wrangler.jsonc`):

```bash
python3 scripts/build_static.py
npx wrangler deploy
```

When served statically without FastAPI (`/api/health`), the web UI executes Tab 1 custom 3-Gate audits and Tab 2 mutant re-verification directly in browser WebAssembly using Pyodide.

### Container / Render (`click-bench serve`)

Build and run via `Dockerfile` or `render.yaml`:

```bash
docker build -t click-bench-gen .
docker run -p 8000:8000 click-bench-gen
```
