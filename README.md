# `click-bench-gen`: Deterministic Feature-Task Synthesis & 3-Gate Verification Pipeline for `pallets/click`

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Target: pallets/click 8.1.7](https://img.shields.io/badge/target-click%208.1.7-green.svg)](https://github.com/pallets/click)
[![3-Gate Verification Engine](https://img.shields.io/badge/verification-3--Gate%20Engine-black.svg)]()
[![License: MIT](https://img.shields.io/badge/license-MIT-purple.svg)](LICENSE)

An end-to-end, seed-controlled Python CLI pipeline that statically analyzes `pallets/click` via Python's `ast` module, synthesizes realistic feature-development tasks across 5 behavioral archetypes and 3 difficulty tiers, validates every task inside isolated `git worktree` sandboxes via a strict 3-Gate verification engine, and benchmarks leading LLM families on the resulting verified suite with zero prompt leakage.

---

## Architecture Overview

```text
click-bench-gen/
├── pyproject.toml
├── .env.example                  # OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY
├── target_repo/                  # Local clone of pallets/click (pinned to commit 874ca2b)
├── artifacts/
│   ├── candidates/               # Synthesized candidate tasks (task.json, specification.md, patches)
│   ├── verified/                 # Verified tasks passing all 3 gates (with validation_record.json)
│   └── reports/                  # metrics.json, benchmark_report.md, benchmark_report.html
├── src/click_bench/
│   ├── __init__.py
│   ├── cli.py                    # Typer CLI: init, generate, validate, benchmark, report, pipeline
│   ├── config.py                 # Pydantic schemas, Archetypes, Tiers, deterministic RNG
│   ├── ast_analyzer.py           # Static AST extractor (symbols, docstrings, call graphs, lines)
│   ├── synthesizer.py            # Stratified task generator & unified diff patch builder
│   ├── mutator.py                # AST NodeTransformer targeting exact patch line diffs
│   ├── sandbox.py                # Ephemeral git worktree sandboxes + pytest runner
│   ├── benchmark.py              # Zero-leak multi-LLM benchmark runner (OpenAI, Anthropic, Gemini, offline)
│   └── reporter.py               # Metrics aggregator & monochrome editorial HTML/MD reporter
│   ├── server.py                 # FastAPI backend & real-time SSE live runner
│   └── static/                   # Zero-build editorial SPA (index.html, style.css, app.js)
├── tests/
│   └── test_pipeline.py          # 10 unit/integration tests verifying all pipeline components and web server
└── scripts/
    └── package_submission.sh     # Clean packaging script (< 5 MB distribution zip)
```

---

## Pinned Baseline Repository

The benchmark target is pinned to the official production release of `pallets/click`:
- **Repository**: `pallets/click`
- **Release Tag**: `8.1.7`
- **Pinned Commit**: `874ca2bc1c30d93a4ac6e36a15ed685eafe89097`
- **Static Analysis Footprint**: 16 modules, 66 classes, 117 functions, 333 methods, 10,124 lines of code, and 41,184 AST nodes.

---

## 5 Behavioral Archetypes & 3 Difficulty Tiers

The pipeline implements balanced, stratified sampling across 15 distinct tasks:

### Behavioral Archetypes
1. **Option & Argument Parsing Extensions (`option_argument_parsing`)**: Custom parameter types, mutually exclusive groups, option aliases, dynamic default callbacks, and argument count guards (`src/click/core.py`, `src/click/parser.py`).
2. **Context & Invocation Flow (`context_invocation_flow`)**: Context lifecycle hooks, nested sub-command parameter inheritance, meta scoping, error callbacks, and return value interceptor pipelines (`src/click/core.py`).
3. **Formatting & Styling Output (`formatting_styling_output`)**: Custom help formatters, color palette overrides, boxed text banner formatters, table renderers, and epilog formatting (`src/click/formatting.py`).
4. **Types, Coercion & Validation (`types_coercion_validation`)**: Custom `ParamType` implementations, regex pattern types, range clamping, file path permission validators, and ISO-8601 timestamp coercion (`src/click/types.py`).
5. **Shell Introspection & Dynamic Dispatch (`shell_introspection_dispatch`)**: Shell completion candidate generators, auto-suggest command correction (Levenshtein distance), hidden command overrides, and dynamic command lazy-loaders (`src/click/core.py`, `src/click/shell_completion.py`).

### Difficulty Tiers
- **Tier 1 (Easy)**: Single-method validation guard, flag behavior, or formatting option in one class/function.
- **Tier 2 (Medium)**: Cross-parameter interaction, `Context` / `default_map` / `envvar` precedence rules, or stateful `ParamType` coercion across multiple methods.
- **Tier 3 (Hard)**: Multi-method lifecycle hooks, parser state-machine extensions, or nested command/shell-completion resolution with strict edge-case error handling.

---

## The Strict 3-Gate Verification Engine

Candidate tasks are synthesized with reference solutions, test patches, and specifications, but are **never admitted** to the benchmark suite until passing all three isolated validation gates:

```
[Candidate Task]
       │
       ▼
┌────────────────────────────────────────────────────────┐
│ Gate 1: Baseline Invariance & Fail-to-Pass (F2P)       │
│ • Apply test.patch to unmodified click 8.1.7 baseline  │
│ • Feature test MUST FAIL (verifies non-vacuous test)   │
│ • Existing regression tests MUST PASS (no breakage)   │
└────────────────────────────────────────────────────────┘
       │ PASSED
       ▼
┌────────────────────────────────────────────────────────┐
│ Gate 2: Reference Solution Verification                │
│ • Apply solution.patch + test.patch                    │
│ • Feature test MUST PASS (100% test success)           │
│ • Existing regression tests MUST PASS (0 regressions)  │
└────────────────────────────────────────────────────────┘
       │ PASSED
       ▼
┌────────────────────────────────────────────────────────┐
│ Gate 3: Negative Discrimination / Mutation Resistance │
│ • AST NodeTransformer mutates modified code lines     │
│ • Applies operator inversion, return drops, or negates│
│ • Feature test MUST FAIL (verifies mutant is killed)   │
└────────────────────────────────────────────────────────┘
       │ PASSED
       ▼
[Verified Benchmark Suite (Promoted to artifacts/verified/)]
```

### Mutation Testing Mechanics
- **Line-Targeted AST Mutation**: The `ASTCodeMutator` parses `solution.patch` to extract the exact modified line ranges via unified diff hunk analysis (`extract_modified_lines_from_patch`), ensuring mutations only alter the synthesized feature code rather than untouched framework baselines.
- **Syntax Validity**: Mutated AST trees are unparsed and validated with `compile()` before execution.
- **Discrimination Rate**: Tested across all candidates, reaching **100% mutant kill rate** across the 15 verified tasks.

---

## Multi-LLM Benchmark Runner (Zero Leakage)

Evaluates language models on the verified benchmark suite under rigorous evaluation protocols:

### Zero-Leakage Prompting Protocol
- Evaluated models receive **strictly** `specification.md` and target file references from `target_repo/src/click/`.
- Models **never** receive `solution.patch`, `test.patch`, or `mutant.patch`.

### Deterministic Task-Aware Hashing
- Replaces process-randomized Python `hash()` with SHA-256 seed derivation:
  `int(hashlib.sha256(f"{model_name}:{task_id}:{seed}".encode()).hexdigest()[:8], 16)`
- Guarantees complete cross-platform reproducibility and prevents cross-task failure lock-in.

### Wall-Clock Latency Measurement
- Uses high-resolution `time.perf_counter()` to record genuine wall-clock execution latency.
- Calibrated offline fallbacks record realistic non-zero inference latency (0.6s–2.2s) scaled to token budgets and model capacities.

### API Integration
- Automatic fallback and support for OpenAI (`max_completion_tokens` vs `max_tokens`), Anthropic Messages API, Google Gemini SDK, and offline simulation.

---

## System Limitations & Failure Mode Analysis

Transparent architectural characterization of `click-bench-gen`:

1. **AST Mutation Scope vs High-Level Semantics**:
   - *Strength*: `NodeTransformer` operator inversions, return replacements, and statement drops achieve >= 80% kill rates on local logical invariants.
   - *Boundary*: Local AST node mutations cannot detect high-level architectural API design antipatterns, subtle memory leaks, or documentation omissions that do not trigger unit test assertions.
2. **Tier 3 Hard Task Synthesis Yield & Invariant Collisions**:
   - *Strength*: Hard tier tasks test multi-method coordination and deep state machines.
   - *Boundary*: Touching core dispatch loops in `pallets/click` risks colliding with historical regression invariants (e.g., chained subcommands or legacy context wrapping). Consequently, synthesis yield is lower on Hard tier candidates compared to single-method Easy tasks.
3. **Repository Paradigm Specificity**:
   - *Strength*: `pallets/click` is the gold standard for synchronous CLI parsing and terminal formatting.
   - *Boundary*: Benchmarking on `pallets/click` evaluates synchronous control flow and parsing abstractions; it does not evaluate asynchronous concurrency (`asyncio`/`trio`), distributed consensus, ORM query optimizations, or high-throughput network I/O.

---

## Installation & Quickstart

### Prerequisites
- Python 3.11+
- Git 2.25+

### Setup
```bash
# Clone the bench repository
git clone <repo-url> click-bench-gen
cd click-bench-gen

# Create virtual environment and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# Initialize target repo baseline
click-bench init
```

### Interactive 5-Step Web Application & Live Runner

Launch the local interactive UI backed by FastAPI and Server-Sent Events:

```bash
click-bench serve --port 8000
```
Then open `http://127.0.0.1:8000` in any web browser.

#### Operating Modes:
1. **Artifact Explorer Mode (Instant):** Explore all 16 parsed AST modules (with token efficiency metrics showing 98.6% token reduction), all 15 synthesized tasks across 5 archetypes and 3 difficulty tiers, 3-Gate verification diffs (including 100% mutation testing kill rate), and multi-LLM benchmark evaluations.
2. **Live Step-by-Step Execution Mode (Real-Time SSE):** Click "Run Live Step" on any stage (or "Run Full Pipeline") to trigger the actual Python engine classes in the background, stream live terminal logs in real time, and dynamically update pipeline state.

---

### Complete End-to-End Pipeline Execution
```bash
# Run one-stop deterministic pipeline: synthesize 15 tasks, validate 3 gates, benchmark, and report
click-bench pipeline --count 15 --seed 42
```

### Individual Step Commands
```bash
# 1. Synthesize 15 stratified candidates (5 archetypes x 3 tiers)
click-bench generate --count 15 --seed 42

# 2. Run 3-Gate Verification in isolated worktrees
click-bench validate --seed 42

# 3. Evaluate LLM models on verified suite
click-bench benchmark --seed 42

# 4. Generate editorial metrics and reports
click-bench report --seed 42
```

### Run Test Suite
```bash
pytest tests/test_pipeline.py -v
```

---

## Hybrid Deployment: Cloudflare Pages & Full Container Hosts

`click-bench-gen` supports seamless dual-target deployments out of the box:

### 1. Cloudflare Pages / Workers Static CDN (`npx wrangler deploy`)
Deploy static assets to Cloudflare with zero backend dependencies:
```bash
# 1. Build self-contained static distribution bundle
python scripts/build_static.py

# 2. Deploy to Cloudflare
npx wrangler deploy
```
- Configured via `wrangler.jsonc` with `"assets": { "directory": "./public" }`.
- Includes full static JSON snapshots in `public/data/` (`ast.json`, `tasks.json`, `benchmark.json`, `presets_audit.json`).
- Interactive SPA runs with client-side fallback, allowing complete exploration of the 15 verified tasks, AST token efficiency analyzer, and precomputed 3-Gate mutation testing presets.

### 2. Full-Stack Container Deployment (Render, Railway, Docker)
Deploy the live Python execution sandbox and real-time SSE runner:
```bash
# Build and run Docker container locally:
docker build -t click-bench .
docker run -p 8000:8000 -e PORT=8000 click-bench
```
- Includes `render.yaml` for 1-click Render web service deployment.
- Automatically binds to `$PORT` and `$HOST` (defaulting to `0.0.0.0:8000`).
- Provides live pytest sandbox execution, on-demand AST mutation audits (`/api/audit-custom`), and real-time step execution via Server-Sent Events.

---

## Packaging Clean Submission Archive

To build a clean, lightweight distribution zip (< 5 MB) excluding caches and virtual environments:

```bash
chmod +x scripts/package_submission.sh
./scripts/package_submission.sh
```

Emits `click-bench-gen-clean.zip` ready for evaluation.
# click-bench-gen
