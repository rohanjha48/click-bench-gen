# Technical Explanation — `click-bench-gen`

Factual engineering reference for the `click-bench-gen` benchmark task factory (`pallets/click` `8.1.7`, pinned commit `874ca2bc1c30d93a4ac6e36a15ed685eafe89097`).

---

## 1. Overview & Target Artifact Format

`click-bench-gen` synthesizes and verifies isolated feature-development and behavior-extension coding tasks targeting `pallets/click` (`8.1.7`, commit `874ca2bc1c30d93a4ac6e36a15ed685eafe89097`) as self-contained **Harbor `v0.25.0`** task packages (`schema_version = "1.4"`, `environment_mode = "separate"`, `pytest==8.3.5`).

Each verified package (`artifacts/verified/task_*/`) contains:
- `instruction.md` — task specification, signatures, and edge-case rules
- `task.toml` — Harbor metadata including full 40-char `base_commit`, `license = "BSD-3-Clause"`, archetype, calibrated difficulty tier, and targets
- `environment/Dockerfile` — Python `3.12-slim` container image checking out the pinned commit with `.git` stripped
- `solution/solve.sh` and `solution/solution.patch` — reference implementation unified diff
- `tests/test.sh`, `tests/test.patch`, `tests/fail_to_pass.json`, and `tests/pass_to_pass.json` — isolated verification suite and Click regression module list

All **19 shipped verified tasks** (`task_001`–`task_019`) pass `harbor lint` with `0` findings. Five pure bug-fix tasks (`task_018`–`task_022` from an earlier 24-task build) were excluded per the Track 1 guide and archived verbatim under `artifacts/excluded_out_of_scope/`, and the two surviving `testing_and_io` tasks were renumbered contiguously (`task_023 -> task_018`, `task_024 -> task_019`). The full old-to-new mapping is recorded in `artifacts/task_id_map.json`; archived raw stdout logs and cached model outputs for `task_018`/`task_019` are preserved byte-for-byte under the new directories and may still mention original IDs `task_023`/`task_024`.

---

## 2. Pipeline Architecture & Modules

| Stage | Module / Script | Responsibility |
|---|---|---|
| **1. AST Analysis** | `src/click_bench/ast_analyzer.py` (`ClickASTAnalyzer`) | Parses all `16` modules (`10,124` LOC, `41,184` AST nodes, `66` classes, `117` functions, `333` methods) in `target_repo/src/click` and extracts symbol signatures, line spans, and complexity scores. |
| **2. Task Synthesis & Patch Building** | `src/click_bench/synthesizer.py` (`TaskSynthesizer`, `PatchBuilder`), `src/click_bench/task_templates.py`, `src/click_bench/llm_synthesizer.py` | Emits feature/behavior specifications, reference unified diffs, test patches, and Harbor v0.25.x packages. |
| **3. Security Preflight (Gate 0)** | `src/click_bench/security.py` (`ASTSecurityScanner`) | AST-scans candidate patches and test code to block dangerous imports, network calls, subprocess escape, and dynamic code execution. |
| **4. Harbor `nop` & `oracle` + Regressions (Gates 1 & 2)** | `src/click_bench/sandbox.py` (`ThreeGateVerificationEngine`), `harbor` CLI | Runs Docker-isolated Harbor `nop` (`reward = 0.0`), single and `3x` repeatable Harbor `oracle` runs (`reward = 1.0`), plus full unmodified `click` regression test modules (`tests/test_*.py`). |
| **5. Enclosing-Scope AST Mutation (Gate 3)** | `src/click_bench/mutator.py` (`ASTCodeMutator`), `src/click_bench/worktree_eval.py` (`GitWorktreeSandbox`) | Generates syntax-valid Python AST mutants over modified lines widened to enclosing functions/compact classes (`>= 85%` kill threshold) in detached git worktrees with `PYTHONDONTWRITEBYTECODE=1`. |
| **6. Empirical Model Benchmark** | `src/click_bench/benchmark.py` (`BenchmarkRunner`, `ModelSolver`, `apply_edit_blocks`) | Evaluates real LLM models (`GEMINI_API_KEY`) using AST-guided `SEARCH/REPLACE` prompts across seeds `42, 43, 44`, separating API errors from patch/test failures. |
| **7. Reporting & Empirical Calibration** | `src/click_bench/reporter.py` (`MetricsAggregator`, `BenchmarkReporter`), `src/click_bench/config.py` (`compute_empirical_difficulty`) | Aggregates per-task mutation breakdown, `pass@1`/`pass@3`, latency/token totals, and calibrates empirical difficulty scores into `task.toml`. |
| **8. Static Workbench & Truth Gate** | `scripts/build_static.py`, `scripts/export_swe_bench.py`, `scripts/verify_claims.py`, `src/click_bench/static/*` | Builds zero-`innerHTML`, strict `'self'`-only CSP static explorer `./public/`, deterministic `harbor_click_benchmark.zip`, `SHA256SUMS.txt`, SWE-bench JSONL, and runs fail-closed parity assertions against disk artifacts. |

---

## 3. What Is Automated vs. Authored

The pipeline separates **authored task definitions** from **automated AST extraction, validation, mutation, benchmarking, and packaging**:

- **Authored (`src/click_bench/task_templates.py`, `tests/test_rubric_compliance.py`):**
  - The 19 shipped curated feature specifications (`instruction.md`), reference patches (`solution/solution.patch`), feature test suites (`tests/test.patch`), and rubric alternate/lazy patches were authored against line-level signatures extracted by `ClickASTAnalyzer`.
- **Generated & Verified by Code (`ast_analyzer.py`, `synthesizer.py`, `sandbox.py`, `mutator.py`, `worktree_eval.py`, `benchmark.py`, `reporter.py`, `scripts/build_static.py`, `scripts/verify_claims.py`):**
  - AST structural inventory (`public/data/ast.json`)
  - Unified diffs (`difflib.unified_diff`), Harbor directory trees, `task.toml` metadata, Dockerfiles, `solve.sh` / `test.sh`, and SWE-bench JSONL export (`innodata_click_eval_v1.jsonl`)
  - Gate 0 AST security scans, Gate 1 Harbor `nop` execution, Gate 2 `3x` Harbor `oracle` + regression runs (`artifacts/harbor_runs/`), and Gate 3 enclosing-scope AST mutant generation & execution (`artifacts/evidence/*/mutant_breakdown.json`)
  - Live model `SEARCH/REPLACE` evaluations, `pass@1` / `pass@3` / matrix aggregations (`metrics.json`), deterministic zip packaging, and fail-closed `verify_claims.py` parity verification.

### Experimental Live LLM Synthesis Funnel (`artifacts/reports/funnel.json`)

We also evaluated fully autonomous LLM task proposal using `gemini-3.5-flash-lite` (`LLMTaskGenerator` / `synthesize_live_llm_funnel`):
- **Unguided baseline (`0 / 3` passed):** `cand_llm_001` (`HelpFormatter.write_heading`), `cand_llm_002` (`format_filename`), and `cand_llm_003` (`style`) were all rejected for producing invalid unified diffs / ungrounded patch syntax.
- **AST + source-grounded (`1 / 6` passed all gates):**
  - `6` proposed (`ast_grounded_proposed: 6`)
  - `5` matched source (`patch_grounded: 5`; `cand_ast_llm_003` rejected at Precheck — `SEARCH` block mismatch on `format_filename`)
  - `4` passed Gate 0 (`gate_0_security_passed: 4`; `cand_ast_llm_001` rejected — generated `SyntaxError` in `measure_table` test file)
  - `4` passed Gate 1 (`gate_1_nop_passed: 4`)
  - `3` passed Gate 2 (`gate_2_oracle_passed: 3`; `cand_ast_llm_002` rejected — generated tests failed on proposed `safecall` patch)
  - `1` passed Gate 3 (`gate_3_mutation_passed: 1`; `cand_ast_llm_004` on `UsageError` scored `14/20 = 70.0%` and `cand_ast_llm_006` on `split_opt` scored `4/20 = 20.0%`, both rejected below the `85%` mutation threshold; **`cand_ast_llm_005`** on `FloatRange` in `src/click/types.py` passed all gates).
- **Shipped vs. experimental status:** `cand_ast_llm_005` (`FloatRange`) is retained under `artifacts/rejected/` / telemetry in `funnel.json` as experimental LLM synthesis evidence and is **not** part of the `19` curated verified tasks (`task_001`–`task_019`).

---

## 4. Validation Matrix & Storage Layout

| Validation Check | Official Guide Command / Runner | Expected Outcome | Where Raw Logs & Proofs Live |
|---|---|---|---|
| **Gate 0 Security Preflight** | `ASTSecurityScanner.scan_patch(...)` | `passed = true`, `violations = []` | `artifacts/evidence/<task_id>/validation_record.json` |
| **Gate 1 Harbor `nop`** | `harbor run -p artifacts/verified/<task_id> -a nop -k 1 -o <out_dir> --no-delete -y` | `reward = 0.0` (`19/19`) | `evidence/harbor/<task_id>/nop/{reward.txt,test-stdout.txt,result.json}`, `artifacts/harbor_runs/<task_id>/nop/` |
| **Gate 2 Harbor `oracle` + Regression** | `harbor run -p artifacts/verified/<task_id> -a oracle -k 1 -o <out_dir> --no-delete -y` (run `3x`) | `reward = 1.0` across `3/3` repeats + upstream Click regression suite green (`19/19`) | `evidence/harbor/<task_id>/oracle/{reward.txt,test-stdout.txt,result.json}`, `artifacts/harbor_runs/<task_id>/oracle/` (`3` run dirs per task) |
| **Gate 3 AST Mutation Kill Check** | `ASTCodeMutator` in detached `GitWorktreeSandbox` (`PYTHONDONTWRITEBYTECODE=1`) | `>= 85%` per task (`412 / 427 = 96.5%` aggregate across `19` tasks; min `86.7%`) | `artifacts/evidence/<task_id>/{mutant.patch,mutant_breakdown.json}`, plus Harbor `mutant_1` verification logs in `evidence/harbor/task_001..015/mutant_1/` |

---

## 5. Task Variation Strategy & Scope Boundary

The **19** verified tasks cover **7 distinct behavioral archetypes** (`custom_param_type`: 3, `context_passing`: 3, `shell_completion`: 3, `error_formatting`: 3, `lifecycle_hooks`: 3, `help_and_formatting`: 2, `testing_and_io`: 2) across `9` easy, `6` medium, and `4` hard measured-pass-rate tiers (`scripts/retier.py`):

- Each task alters genuine runtime behavior across `types.py`, `decorators.py`, `core.py`, `shell_completion.py`, `exceptions.py`, `formatting.py`, `testing.py`, and `termui.py` (including multi-file coordination in `task_016` across `formatting.py` + `core.py`, protocol validation hooks, prefix matching, environment stripping, and hex ANSI encoding) — never synthetic renames or no-op formatting changes.
- **Why bug-fix tasks were excluded (not relabeled):** Five tasks from an earlier 24-task build (old `task_018` `make_default_short_help` truncation bugfix, `task_019`–`task_021` `option_parsing_bugfix`, and `task_022` `LazyFile.close` handle bugfix) fixed preexisting broken behavior rather than introducing new features or extended capabilities. Under the Track 1 participant guide rule (*"Bug-fix tasks are out of scope"*), we removed them cleanly from `artifacts/verified/`, `task_templates.py`, `config.py`, `public/`, and the test suite rather than relabeling them, moving all 5 tasks and their raw logs unchanged into `artifacts/excluded_out_of_scope/`. The two subsequent feature tasks were then renumbered contiguously (`task_023 -> task_018`, `task_024 -> task_019`; mapped in `artifacts/task_id_map.json`, leaving stored `seed` values untouched).

---

## 6. Assumptions and Limits

- **Single pinned baseline:** Tasks target `pallets/click` `8.1.7` (`874ca2bc1c30d93a4ac6e36a15ed685eafe89097`). While CLI flags `--repo` and `--commit` allow generic AST helper synthesis on other pure-Python repos, the curated Harbor suite (`N = 19`) is specific to `click`.
- **Docker dependency for Harbor:** Running `harbor run` requires a local Docker daemon; the root `Dockerfile` packages the static/FastAPI web viewer and does not run nested Docker-in-Docker Harbor containers.
- **Curated templates vs. autonomous generation:** The 19 verified tasks are authored templates grounded in AST analysis, not end-to-end unassisted LLM output (experimental LLM synthesis telemetry is logged separately in `funnel.json`).
- **Gemini quota & Gemini-only tier scope:** On calibration seeds `42–44` (which define `9` easy, `6` medium, `4` hard tiers **by construction** via `scripts/retier.py`), `gemini-3.5-flash` reached `14/19` valid tasks (`42/57` valid runs, `QUOTA-LIMITED: 14/19 tasks valid` with `15/57` free-tier `429` errors) while `gemini-3.5-flash-lite` completed all `19/19` tasks (`57/57` runs, `0` errors). On out-of-sample held-out seeds `45–47` (`scripts/run_heldout.py`), held-out validation covers **only `gemini-3.5-flash-lite`** (`19/19` tasks, `57/57` runs: `59.6%` mean, `100.0%` easy / `27.8%` medium / `16.7%` hard — **ordering HOLDS**), because `gemini-3.5-flash` had **`0/19` valid held-out runs** due to `429` quota. Held-out therefore demonstrates **tier stability on fresh seeds**, not cross-model generalization; because only the Gemini family was evaluated, empirical tiers are relative to these Gemini models.
- **Static browser workbench:** The Interactive Terminal in `./public` replays archived stdout from `public/evidence/` and validates ZIP packages in memory with JSZip; it executes zero containers or live model calls.
- **Single-file enclosing-scope mutation:** `ASTCodeMutator` widens target lines within each modified file; multi-file `task_016` mutates `formatting.py` and `core.py` individually rather than pairing mutations across both files simultaneously.

---

## 7. Reused Components & Versions

From `pyproject.toml` and `src/click_bench/static/vendor/`:
- **Runtime & Benchmark Core:** Python `>=3.12`, `harbor==0.25.0`, `pytest==9.2.0` (pipeline host tests; Harbor Docker containers pin `pytest==8.3.5` per task `environment/Dockerfile`), `pydantic==2.14.4`, `typer==0.29.3`, `rich==15.0.0`, `python-dotenv==1.2.4`, `fastapi==0.165.0`, `uvicorn==0.55.0`, `google-genai==3.7.0`, `httpx==0.28.1`
- **Target Repository:** `pallets/click` `8.1.7` (`874ca2bc1c30d93a4ac6e36a15ed685eafe89097`, `BSD-3-Clause`)
- **Vendored Static Workbench Libraries (`src/click_bench/static/vendor/`):** `diff2html` `v3.4.56` (`diff2html.min.js`, `diff2html.min.css`) and `JSZip` `v3.10.1` (`jszip.min.js`), self-hosted with zero CDN requests.

---

## 8. Declared Models and Development Tools

### Models Present in Benchmark Records (`artifacts/benchmark_runs/` & `evidence/models/`)

| Model Identifier | Role & Recorded Scope on Disk | Notes / Errors |
|---|---|---|
| `gemini:gemini-3.5-flash-lite` | Calibration benchmark (`seeds 42–44`, `57` runs across `19` tasks), Held-out benchmark (`seeds 45–47`, `57` runs across `19` tasks), and `funnel.json` | **Calibration (by construction):** `56.1%` mean (`57.9%` seed-42 `pass@1`, `68.4%` `pass@3`, `19/19` tasks, `534,091` tokens); **Held-out (sole full-coverage held-out model):** `59.6%` mean (`63.2%` seed-45 `pass@1`, `68.4%` `pass@3`, `100.0%` E / `27.8%` M / `16.7%` H, ordering **HOLDS**) |
| `gemini:gemini-3.5-flash` | Calibration benchmark (`seeds 42–44`, `57` runs across `19` tasks) and Held-out probe (`seeds 45–47`, `0/19` valid due to `429`) | **Calibration:** `QUOTA-LIMITED: 14/19 tasks valid` (`42/57` valid runs; `78.6%` mean, `71.4%` p@1, `85.7%` p@3 across subset only, `389,534` tokens); **Held-out:** `QUOTA-LIMITED: 0/19 tasks valid` (`0/57` valid runs due to daily free-tier `429`) |
| `gemini:gemini-2.5-flash` | Single smoke/evaluation attempt (`artifacts/benchmark_runs/gemini_gemini-2.5-flash/task_001/seed_42/result.json`) | Failed with `404 NOT_FOUND` (`models/gemini-2.5-flash is no longer available`); automatically excluded from leaderboard by `MetricsAggregator` (`dropped_dead_models`) |
| `gemini:gemini-3.8-flash` | Earlier 15-task snapshot (`evidence/models/gemini-3.8-flash/task_001..015/`) | All `15/15` runs failed with `504 DEADLINE_EXCEEDED` API timeouts |

### Development Tools

- Google Antigravity IDE (AI coding agent)
- Anthropic Claude (chat assistant used for review and planning)
- `<TEAM: add any other AI tools/models used>`

---

## 9. Failure Cases and Documented Manual Fixes

Recorded failures and fixes in git history and evidence reports:
1. **Synthesis gate rejections (`artifacts/reports/funnel.json`):** `0/3` unguided LLM diffs compiled (`cand_llm_001`–`003`); among `6` AST+source-grounded attempts (`cand_ast_llm_001`–`006`), Gate Precheck rejected `cand_ast_llm_003` (`SEARCH` mismatch), Gate 0 rejected `cand_ast_llm_001` (`SyntaxError`), Gate 2 rejected `cand_ast_llm_002` (failing generated tests), and Gate 3 rejected `cand_ast_llm_004` (`70.0%`) and `cand_ast_llm_006` (`20.0%`).
2. **LLM quota/timeout errors & extraction hardening (`bbd4c0f`, `c9a24d9`):** Separated `api_error` (`429`/`503`/`504`/`404`) from `pass@1`/`pass@3` denominators, fixed `Retry-After` budget handling, and handled Markdown backtick file headers and bare `SEARCH` fences seen in `task_008`/`task_016`.
3. **Python bytecode `.pyc` caching masking mutations (`mutator.py`):** In-repo pytest runs originally read stale `.pyc` bytecode during rapid mutation edits; resolved by enforcing `PYTHONDONTWRITEBYTECODE=1`.
4. **Evidence & rubric synchronization (`cf10e77`):** Fixed `evidence/harbor/` coverage and `EVALUATE.md` drift via `scripts/verify_claims.py`, and stripped local machine paths from evidence logs.
5. **Fresh-clone `git commit` identity failure in `GitWorktreeSandbox` (`3b0347d`):** Baseline commit inside detached worktrees failed when global git config had no `user.name`/`user.email`; fixed by passing explicit `-c user.name=... -c user.email=...` to worktree commits.
6. **Out-of-scope bug-fix task exclusion (`workbench-v2`):** Moved `task_018`–`task_022` to `artifacts/excluded_out_of_scope/`, removed bug-fix templates and `option_parsing_bugfix` archetype, and recomputed `N = 19` metrics from disk.
7. **Static workbench resilience & accessibility (`3e729c3`):** Replaced all-or-nothing `Promise.all` with `Promise.allSettled` partial data retention, added sortable leaderboard columns, modal focus capture/restore + `Tab` trapping, synchronous search filtering, and terminal fast-forward sleep wakeup.

---

## 10. Upstream Feature Non-Existence Check (`pallets/click` at `874ca2bc`)

Programmatic check across `target_repo/src/click/*.py` (Click `8.1.7` at `874ca2bc1c30d93a4ac6e36a15ed685eafe89097`) for all **19** shipped tasks:

### A. Tasks Adding New Classes, Parameters, or `ctx.meta` Extension Keys (`10` tasks)

| Task ID | New Identifier(s) Added | Verified Absent at Target Symbol in Pinned Click `8.1.7` |
|---|---|---|
| `task_001` | `class DurationParamType` (`src/click/types.py`) | Absent across all 16 Click modules |
| `task_002` | `class KeyValueParamType` (`src/click/types.py`) | Absent across all 16 Click modules |
| `task_003` | `Choice.__init__(..., prefix_match: bool = False)` (`src/click/types.py`) | `prefix_match` AST-verified absent in all Click signatures |
| `task_004` | `pass_meta_key(..., required: bool = True, default: t.Any = None)` (`src/click/decorators.py`) | `pass_meta_key` in pinned `decorators.py` only accepts `['key', 'doc_description']` |
| `task_006` | `Context.with_resource(..., *, on_exit=None)` (`src/click/core.py`) | `on_exit` AST-verified absent in all Click signatures |
| `task_013` | `ctx.meta["click.track_callbacks"]`, `ctx.meta["click.callback_trace"]` (`src/click/core.py`) | Both `click.*` meta keys absent across all 16 Click modules |
| `task_015` | `ctx.meta["click.filter_none_results"]`, `ctx.meta["click.last_result_count"]` (`src/click/core.py`) | Both `click.*` meta keys absent across all 16 Click modules |
| `task_016` | `HelpFormatter.write_dl(..., sort_keys: bool = False)` (`formatting.py`) + `ctx.meta["click.sort_help_options"]` (`core.py`) | `sort_keys` and `click.sort_help_options` both AST-verified absent across Click `8.1.7` |
| `task_017` | `join_options(options, dedupe: bool = False)` (`src/click/formatting.py`) | `dedupe` AST-verified absent in all Click signatures |
| `task_018` | `CliRunner.make_env(..., *, unset_prefixes=None)` (`src/click/testing.py`) | `unset_prefixes` AST-verified absent in all Click signatures |

### B. Tasks Extending Existing Method/Function Behavior Without Adding New Exported Names (`9` tasks)

The remaining `9` tasks modify existing Click functions/methods to add new runtime behaviors rather than introducing new public symbols:
- `task_005` (`Context.lookup_default` parent `default_map` fallback)
- `task_007` (`ShellComplete.get_completions` hidden option suppression without `--` prefix)
- `task_008` (`BashComplete.format_completion` space/colon shell escaping)
- `task_009` (`ShellComplete._resolve_incomplete` `--` end-of-options awareness)
- `task_010` (`ClickException.show` `NO_COLOR` / `ctx.color=False` ANSI suppression)
- `task_011` (`NoSuchOption.format_message` deduplicated case-insensitive sorting)
- `task_012` (`MissingParameter.format_message` `(or set <ENVVAR>)` fallback hints)
- `task_014` (`Context.call_on_close` callable check + `*args/**kwargs` forwarding)
- `task_019` (`_interpret_color` `#RGB`/`#RRGGBB` hex 24-bit ANSI support + `0..255` bounds check)

*(All checks above verify only pinned Click `8.1.7` at `874ca2bc1c30d93a4ac6e36a15ed685eafe89097`; later upstream Click releases were not inspected.)*
