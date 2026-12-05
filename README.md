# click-bench-gen

Live demo: <https://click-bench-gen.thecompactor.workers.dev> | Demo video: `<PASTE_VIDEO_URL>`  
Documentation: [Technical Explanation](TECHNICAL.md) · [Evaluation & Docker Judge Path](EVALUATE.md) · [Walkthrough Script](DEMO_SCRIPT.md) · [Security Model](SECURITY.md)

`click-bench-gen` is an AST-grounded feature-task synthesis factory and **4-gate Harbor `v0.25.0`** verification pipeline targeting `pallets/click` (`8.1.7`, pinned commit `874ca2bc1c30d93a4ac6e36a15ed685eafe89097`; the CLI also accepts `--repo <url> --commit <sha>` for arbitrary pure-Python repos). It compiles **19 isolated Docker feature tasks** (`task_001`–`task_019`) across **7 behavioral archetypes** (including multi-file extension `task_016`) with **0 `harbor lint` findings**, validates every task across `nop = 0.0` and 3× `oracle = 1.0`, kills `412 / 427` (**`96.5%`**) enclosing-scope AST mutants, calibrates empirical difficulty from live Gemini runs, and bundles a strict `'self'`-only CSP static DevTool Workbench in `./public`.

> **Scope Alignment:** Per the Track 1 participant guide, five pure bug-fix tasks (`task_018`–`task_022`) from the earlier 24-task build were removed cleanly from the submitted suite and archived verbatim under [`artifacts/excluded_out_of_scope/`](artifacts/excluded_out_of_scope/README.md). The two subsequent feature tasks (`task_023`, `task_024`) were renumbered to contiguous IDs (`task_018`, `task_019`), documented in [`artifacts/task_id_map.json`](artifacts/task_id_map.json), while preserving all original patches, tests, seeds, and raw evidence bytes.

In experimental live LLM synthesis (`artifacts/reports/funnel.json`), **0/3** unguided LLM proposals produced usable patches, and **5/6** AST-grounded LLM proposals were rejected by the verification gates (**1/6** accepted). Together with `19` verified curated feature tasks, the factory separates task difficulty empirically and rejects leaked or weak benchmarks automatically.

```bash
# Verify in 3 commands
.venv/bin/harbor lint artifacts/verified/task_*
.venv/bin/pytest -q
.venv/bin/python scripts/verify_claims.py
```

## Quickstart (One-Command Truth Gate)

```bash
# Runs harbor lint, pytest, claims verification, and deterministic SHA256SUMS build
./run_factory.sh

# Strict pre-submission release check (fails if <PASTE_VIDEO_URL> placeholder remains)
.venv/bin/python scripts/verify_claims.py --release
# or: RELEASE=1 .venv/bin/python scripts/verify_claims.py

# Include live Docker Harbor nop + 3x oracle execution across all 19 verified tasks
RUN_HARBOR_DOCKER=1 ./run_factory.sh
```

## Setup from a fresh clone

- **Requirements:** Python 3.12+, `git`, and Docker (only needed when running `RUN_HARBOR_DOCKER=1`).

```bash
git clone https://github.com/rohanjha48/click-bench-gen.git && cd click-bench-gen
python3 -m venv .venv && source .venv/bin/activate && pip install -e .
./run_factory.sh
```

The first `pytest` or `./run_factory.sh` run needs network access to fetch pallets/click (shallow, pinned commit) into target_repo/. Pre-populate target_repo/ to run offline. `./run_factory.sh` automatically clones `pallets/click` at pinned commit `874ca2bc1c30d93a4ac6e36a15ed685eafe89097` into `target_repo/`. `GEMINI_API_KEY` is optional (copy `.env.example` to `.env`) and only needed to re-run live model evaluation; committed evidence is under `artifacts/benchmark_runs/`.

---

## Judging Criteria Mapping

### Official Guide Evaluation Headings

| Guide Heading | What Maps Here | Evidence & Verification |
|---|---|---|
| **Implementation & Repeatability** | Deterministic seed-42 synthesis (`src/click_bench/{cli,synthesizer,ast_analyzer,task_templates}.py`), detached worktree isolation (`worktree_eval.py`), one-command pipeline (`run_factory.sh`), static CSP workbench (`./public`) | [TECHNICAL.md](TECHNICAL.md), [EVALUATE.md](EVALUATE.md), double-build byte-identical `public/SHA256SUMS.txt`, `.venv/bin/pytest -q` |
| **Validity & Validation Evidence** | Gate 0 AST security (`security.py`), Harbor `nop = 0.0` & 3× `oracle = 1.0` + regressions (`sandbox.py`), enclosing-scope AST mutation (`mutator.py`), live Gemini `SEARCH/REPLACE` evals (`benchmark.py`), fail-closed `scripts/verify_claims.py` | `19/19` `harbor lint` clean, `nop=0.0`, 3× `oracle=1.0`, `412 / 427` (`96.5%`) AST mutants killed, `evidence/harbor/`, `artifacts/benchmark_runs/` |
| **Task Quality & Novelty** | `19` feature/behavior-extension tasks across `7` archetypes (including multi-file `task_016`), AST-nonexistent upstream symbols verified on Click `8.1.7`, measured-pass-rate tiers (`9` easy, `6` medium, `4` hard), out-of-scope bug fixes cleanly excluded | [TECHNICAL.md §5 & §10](TECHNICAL.md), [excluded_out_of_scope](artifacts/excluded_out_of_scope/README.md), `artifacts/reports/funnel.json` |

### Portal Weight Breakdown

| Criterion (Weight) | Core Implementation | Generated Evidence & Verification Command |
|---|---|---|
| **Working Implementation (25%)** | `src/click_bench/{cli,sandbox,mutator,worktree_eval}.py`, `src/click_bench/static/{index.html,style.css,app.js}`, `run_factory.sh` | `.venv/bin/harbor lint artifacts/verified/task_*` (`0` findings), `.venv/bin/pytest -q`, deterministic `public/SHA256SUMS.txt` |
| **Accuracy & Validation (25%)** | `src/click_bench/{security,sandbox,mutator}.py`, `scripts/verify_claims.py` | `19/19` Docker `nop=0.0`, `3x oracle=[1.0, 1.0, 1.0]`, `412 / 427` AST mutants killed across all 19 tasks (`96.5%`); Harbor `mutant_1` logs for `task_001`–`015`; `artifacts/benchmark_runs/` |
| **Meaningful Variation (20%)** | `src/click_bench/{task_templates,config,ast_analyzer}.py`, `scripts/retier.py` | `19` feature tasks across `7` archetypes, multi-file `task_016`; measured tiers (`9` easy, `6` medium, `4` hard) — `flash-lite` (`19/19` valid): `100.0%` easy (`9/9`) / `27.8%` med (`6/6`) / `0.0%` hard (`4/4`) mean over seeds (`100.0%`/`33.3%`/`0.0%` seed-42 `pass@1`); `flash` (`14/19` valid, `QUOTA-LIMITED`): `100.0%` easy (`8/9`) / `75.0%` med (`4/6`) / `0.0%` hard (`2/4`) mean (`100.0%`/`50.0%`/`0.0%` seed-42 `pass@1`) |
| **Originality & Engineering (15%)** | `src/click_bench/mutator.py`, `src/click_bench/synthesizer.py`, `public/_headers` | `PYTHONDONTWRITEBYTECODE=1` stale-`.pyc` isolation, zero-`innerHTML` CSP viewer, `artifacts/reports/funnel.json` (`1/6` AST+LLM vs `0/3` unguided) |
| **Practical Impact & Clarity (15%)** | `README.md`, `TECHNICAL.md`, `DEMO_SCRIPT.md`, `EVALUATE.md`, `scripts/{demo_pipeline,package_submission}.sh` | Reproducible `./run_factory.sh` + `./scripts/demo_pipeline.sh` + clean `<5 MB` zip packager + static Cloudflare DevTool explorer |

---

## Why This Matters

LLM-generated coding benchmarks routinely fail in three silent ways: leaked tests that pass without changes (`nop > 0`), flaky or under-specified patches that break regressions, or shallow assertions that let broken mutations pass (`kill rate < 85%`). In our experimental live synthesis funnel (`artifacts/reports/funnel.json`), `0/3` unguided LLM proposals produced usable patches, and even when grounded with full AST signatures and target source (`gemini-3.5-flash-lite`), `5/6` raw LLM task proposals failed automated gates (Gate Precheck `SEARCH` mismatch, Gate 0 test syntax error, Gate 2 oracle test failure, and two Gate 3 mutation-score failures at `70.0%` and `20.0%`), leaving `1/6` accepted candidate (`cand_ast_llm_005`). Pairing AST-grounded task specs with deterministic Docker Harbor execution, 3× oracle repeatability, and enclosing-scope AST mutation (`96.5%`) prevents weak benchmarks from entering evaluation suites.

---

## Architecture: Decoupled Local Harbor Factory & Static DevTool Workbench

1. **Local Execution Factory (Docker + Harbor `0.25.0`):**
   - Emits pure Harbor `v0.25.0` task packages (`instruction.md`, `task.toml` schema `1.4` with `environment_mode = "separate"`, full 40-char `base_commit`, `environment/Dockerfile` with shallow fetch + `.git` removal, `solution/solve.sh`, `solution/solution.patch`, `tests/test.sh`, `tests/test.patch`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`) with **0 `harbor lint` findings**.
   - Curated tasks are authored behavioral feature specifications grounded in `pallets/click` internals (`ast_analyzer.py` + `task_templates.py`), paired with archived experimental `gemini-3.5-flash-lite` synthesis funnel telemetry (`artifacts/reports/funnel.json`).
   - Executes real Docker runs (`harbor run -p <task> -a nop` and `-a oracle`) and archives raw `reward.txt` and stdout logs under `artifacts/harbor_runs/` and `public/evidence/`.
2. **Cloudflare Workers Static DevTool Viewer (`./public`):**
   - Configured via `wrangler.jsonc` (`"assets": { "directory": "./public" }`) with strict `'self'`-only CSP (`public/_headers`: no `'unsafe-inline'`, no `'unsafe-eval'`, zero `.innerHTML`, self-hosted `diff2html` `v3.4.56` and `JSZip` `v3.10.1` in `public/vendor/`).
   - Displays verified metrics (`19 Verified Tasks`, `412 / 427` mutants killed `96.5%`, `Harbor NOP 0.0 / 3x Oracle 1.0`), the 7-archetype catalog, Mutation vs. Empirical Difficulty chart, Model × Tier heatmap, sortable Model Leaderboard for `gemini-3.5-flash` and `gemini-3.5-flash-lite` (`N=19`), Synthesis Funnel telemetry (`public/data/funnel.json`), and side-by-side patch vs. mutant diffs.

---

## Metrics

All benchmark aggregations (`MetricsAggregator`, `artifacts/reports/metrics.json`, `public/data/benchmark.json`, the static viewer, and `scripts/verify_claims.py`) share these exact definitions:

- **`mean pass rate over seeds` (headline):** average of seeds `42, 43, 44` per task, then averaged across valid tasks (or per tier).
- **`pass@1` (first attempt):** result of seed `42` only (across tasks where seed `42` is valid).
- **`pass@3`:** at least one of the 3 seeds (`42, 43, 44`) passes (across tasks with at least one valid seed).
- **`api_error` runs:** excluded from pass-rate denominators and counted separately alongside explicit `valid tasks / total tasks` and `valid runs / total runs` coverage.

---

## Real Model Benchmark (`N=19`, seeds `42, 43, 44`)

Recomputed directly via `MetricsAggregator` from `artifacts/reports/benchmark_raw.json` filtered to the `19` in-scope verified tasks using `GEMINI_API_KEY` AST-guided `SEARCH/REPLACE` prompts in isolated worktrees (raw prompts, `failed_attempts/` logs, and per-run JSONs archived under `artifacts/benchmark_runs/`):

- **`gemini-3.5-flash-lite` (`OK` — `19/19` valid tasks, `57/57` valid runs):** **`56.1%` mean pass over seeds** (`57.9%` seed-42 `pass@1`, `68.4%` `pass@3`), `94.7%` syntax-valid, `98.2%` regression-free across `57` non-API-error runs (`0/57` API errors), `6.73s` avg latency, `534,091` total tokens.
- **`gemini-3.5-flash` (`QUOTA-LIMITED: 14/19 tasks valid` — `14/19` valid tasks, `42/57` valid runs):** **`78.6%` mean pass over seeds** (`71.4%` seed-42 `pass@1`, `85.7%` `pass@3`), `100.0%` syntax-valid, `100.0%` regression-free across `42` non-API-error runs covering `14/19` tasks (`15/57` runs blocked by free-tier `429 RESOURCE_EXHAUSTED` quota errors; prior failed attempt logs preserved under `failed_attempts/`), `13.31s` avg latency, `389,534` total tokens. Do not compare subset rates directly to full-coverage `19/19` models without noting the `14/19` coverage limit.

| Model | Status / Valid Coverage | Mean Pass (Seeds) | pass@1 (Seed 42) | pass@3 | `tier_1_easy` (Mean / p@1 / p@3) | `tier_2_medium` (Mean / p@1 / p@3) | `tier_3_hard` (Mean / p@1 / p@3) |
|---|---|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | `OK` (`19/19` tasks, `57/57` runs) | **`56.1%`** | `57.9%` | `68.4%` | `100.0%` / `100.0%` / `100.0%` (`9/9`) | `27.8%` / `33.3%` / `66.7%` (`6/6`) | `0.0%` / `0.0%` / `0.0%` (`4/4`) |
| `gemini-3.5-flash` | `QUOTA-LIMITED: 14/19 tasks valid` (`14/19` tasks, `42/57` runs) | **`78.6%`** | `71.4%` | `85.7%` | `100.0%` / `100.0%` / `100.0%` (`8/9`) | `75.0%` / `50.0%` / `100.0%` (`4/6`) | `0.0%` / `0.0%` / `0.0%` (`2/4`) |

*(Full declared model & tool inventory, including single-run `gemini-2.5-flash` 404 failure and earlier `evidence/models/` runs, is in [TECHNICAL.md §8](TECHNICAL.md#8-declared-models-and-development-tools).)*

### Experimental Live Synthesis Funnel (`gemini-3.5-flash-lite`, `artifacts/reports/funnel.json`)

| Funnel Stage | Count | Outcome |
|---|---|---|
| AST + Source Grounded Proposals | `6` | Raw `SEARCH/REPLACE` + test candidates generated |
| Patch Grounded (`SEARCH` matched) | `5` | `cand_ast_llm_003` rejected at Precheck |
| Gate 0 (`ASTSecurityScanner`) | `4` | `cand_ast_llm_001` rejected (test `SyntaxError`) |
| Gate 1 (`NOP` Baseline) | `4` | Verified unpatched baseline fails cleanly |
| Gate 2 (`Oracle` Test Suite) | `3` | `cand_ast_llm_002` rejected (failing generated tests) |
| Gate 3 (`ASTCodeMutator >= 85%`) | `1` | `cand_ast_llm_005` (`FloatRange`) accepted (experimental telemetry, not in shipped 19-task suite); `cand_ast_llm_004` (`70.0%`) & `cand_ast_llm_006` (`20.0%`) rejected |
| Unguided LLM Baseline | `0 / 3` | All 3 unguided proposals rejected (`cand_llm_001`–`003`) |

---

## Empirical Difficulty Calibration

Each task's `[metadata]` in `task.toml` records its difficulty tier computed deterministically by `scripts/retier.py` from measured valid run outcomes in `artifacts/reports/benchmark_raw.json`:

- **Pooling rule:** For each task, compute the mean pass rate over all non-`api_error` runs, pooled across every model with `>= 2` valid runs on that task.
- **Thresholds (`difficulty_thresholds` recorded in `task.toml`):**
  - `tier_1_easy`: pooled pass rate `>= 0.9`
  - `tier_3_hard`: pooled pass rate `<= 0.1`
  - `tier_2_medium`: `0.1 < pooled pass rate < 0.9`
  - `provisional = true`: if a task has `< 2` pooled valid runs total, keep its previous tier label and mark it `provisional` in `task.toml` and the viewer.
- Regenerated measured distribution across the 19 in-scope tasks (`0` provisional): **9 easy, 6 medium, 4 hard** (calibrated strictly on `split="calibration"` seeds `42, 43, 44`, where seed-flaky `task_002`, `task_008`, `task_015`, `task_018` sit alongside `task_001`, `task_012` in `tier_2_medium`; per-tier mutant kill rates: `tier_1_easy` `128/132 = 97.0%`, `tier_2_medium` `166/171 = 97.1%`, `tier_3_hard` `118/124 = 95.2%`). Held-out seeds (`45, 46, 47`) never influence `retier.py`.

### Held-Out Validation (Out-of-Sample Seeds `45, 46, 47`)

Evaluated via `scripts/run_heldout.py` on the frozen `9 easy, 6 medium, 4 hard` calibration tiers (`split="heldout"`):

| Model | Status / Held-Out Coverage | Mean Pass (Seeds 45–47) | pass@1 (Seed 45) | pass@3 | `tier_1_easy` | `tier_2_medium` | `tier_3_hard` | Ordering (`easy > medium > hard`) |
|---|---|---|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | `OK` (`19/19` valid tasks, `57/57` valid runs) | **`59.6%`** | `63.2%` | `68.4%` | `100.0%` (`9/9`) | `27.8%` (`6/6`) | `16.7%` (`4/4`) | **HOLDS** |
| `gemini-3.5-flash` | `QUOTA-LIMITED: 0/19 tasks valid` (`0/19` valid tasks, `0/57` valid runs) | `n/a` | `n/a` | `n/a` | `n/a` (`0/9`) | `n/a` (`0/6`) | `n/a` (`0/4`) | **INCOMPLETE COVERAGE** (daily free-tier `429`) |

---

## Real Task Execution Walkthrough (`task_004`: `pass_meta_key`)

1. **Gate 0 (`ASTSecurityScanner`):** Verifies `solution/solution.patch` and `tests/test.patch` contain zero disallowed imports or unsafe builtins.
2. **Gate 1 (`harbor run -p artifacts/verified/task_004 -a nop -k 1 -o /tmp/out --no-delete -y`):** Runs `tests/test_pass_meta_key_guard.py` + Click regression modules against unpatched Click `8.1.7`. Fails on missing `required=True` `RuntimeError` guard (`reward = 0.0`, archived in `public/evidence/task_004/nop_stdout.log`).
3. **Gate 2 (`harbor run -p artifacts/verified/task_004 -a oracle -k 1 -o /tmp/out --no-delete -y`):** Applies `solution/solution.patch` (`pass_meta_key` in `src/click/decorators.py`) and runs `tests/test_pass_meta_key_guard.py` + 6 full Click regression test modules across 3 repeats (`reward = 1.0`, archived in `public/evidence/task_004/oracle_stdout.log`).
4. **Gate 3 (`ASTCodeMutator`):** Mutates modified + enclosing scope lines of `decorators.py` with bytecode caching disabled (`PYTHONDONTWRITEBYTECODE=1`) and verifies kill rate (`>= 85%`; `100.0%` on `task_004`).

---

## Task Variation Matrix (19 In-Scope `pallets/click` Feature Targets Across 7 Archetypes)

<details>
<summary>Expand full 19-task catalog (`task_001` – `task_019` across 7 behavioral archetypes)</summary>

| Task ID | Archetype | Target File(s) | Target Symbol(s) | Feature / Behavior Specification |
|---|---|---|---|---|
| `task_001` | `custom_param_type` | `src/click/types.py` | `DurationParamType` | Unit-suffixed duration parsing & negative/empty input rejection |
| `task_002` | `custom_param_type` | `src/click/types.py` | `KeyValueParamType` | Separator splitting, empty-key rejection & whitespace stripping |
| `task_003` | `custom_param_type` | `src/click/types.py` | `Choice.convert` | `prefix_match` option with case normalization & ambiguous collision errors |
| `task_004` | `context_passing` | `src/click/decorators.py` | `pass_meta_key` | `FC`-typed `ctx.meta` injection with `required` & `default` args |
| `task_005` | `context_passing` | `src/click/core.py` | `Context.lookup_default` | `default_map` hierarchical ancestor fallback across nested `Group` levels |
| `task_006` | `context_passing` | `src/click/core.py` | `Context.with_resource` | Context-manager protocol guard & LIFO `on_exit` teardown hook |
| `task_007` | `shell_completion` | `src/click/shell_completion.py` | `ShellComplete.get_completions` | Excluding `hidden=True` options unless `--` prefix is explicitly typed |
| `task_008` | `shell_completion` | `src/click/shell_completion.py` | `BashComplete.format_completion` | Quoting/escaping whitespace and colons in `CompletionItem.value` |
| `task_009` | `shell_completion` | `src/click/shell_completion.py` | `ShellComplete._resolve_incomplete` | Respecting `--` end-of-options marker when splitting `--opt=val` |
| `task_010` | `error_formatting` | `src/click/exceptions.py` | `ClickException.show` | Suppressing ANSI styling when `ctx.color` is `False` or `NO_COLOR` set |
| `task_011` | `error_formatting` | `src/click/exceptions.py` | `NoSuchOption.format_message` | Deterministic case-insensitive sorting & dedupe of `possibilities` |
| `task_012` | `error_formatting` | `src/click/exceptions.py` | `MissingParameter.format_message` | Appending envvar fallback hints when `param.envvar` is configured |
| `task_013` | `lifecycle_hooks` | `src/click/core.py` | `Option.handle_parse_result` | `click.track_callbacks` trace for eager vs non-eager callbacks when `expose_value=False` |
| `task_014` | `lifecycle_hooks` | `src/click/core.py` | `Context.call_on_close` | Callable validation & `*args`/`**kwargs` forwarding on context close |
| `task_015` | `lifecycle_hooks` | `src/click/core.py` | `Group.invoke` | `result_callback` chain `None`-filtering (`click.filter_none_results`) & `click.last_result_count` |
| `task_016` | `help_and_formatting` | `src/click/formatting.py`, `src/click/core.py` | `HelpFormatter.write_dl`, `Command.format_options` | Multi-file option help sorting (`sort_keys` + `click.sort_help_options`) & empty-row guard |
| `task_017` | `help_and_formatting` | `src/click/formatting.py` | `join_options` | Optional `dedupe=True`, whitespace stripping & blank option validation |
| `task_018` | `testing_and_io` | `src/click/testing.py` | `CliRunner.make_env` | Prefix-scoped env var stripping via `unset_prefixes` with override precedence |
| `task_019` | `testing_and_io` | `src/click/termui.py` | `_interpret_color` | `#RGB`/`#RRGGBB` hex ANSI 24-bit color support & `0..255` range validation |

</details>

---

## System Limitations

- **Curated Suite (`N=19`) & CLI Scope:** The verified Harbor suite consists of 19 AST-targeted feature/behavior tasks (`task_001`–`task_019`) on `pallets/click` `8.1.7` (previous bug-fix tasks excluded in `artifacts/excluded_out_of_scope/`, ID map in `artifacts/task_id_map.json`); the CLI accepts `--repo <url> --commit <sha>` for arbitrary pure-Python repos.
- **Difficulty Separation Across Tiers (Calibration vs. Held-Out Validation):** In `artifacts/reports/metrics.json`, tier assignment via `scripts/retier.py` (`9` easy, `6` medium, `4` hard) uses `split="calibration"` (seeds `42–44`), so on those calibration seeds `gemini-3.5-flash-lite` (`19/19`: `100.0%` easy, `27.8%` medium, `0.0%` hard) and quota-limited `gemini-3.5-flash` (`14/19`: `100.0%` on `8/9` easy, `75.0%` on `4/6` medium, `0.0%` on `2/4` hard) satisfy `easy > medium > hard` **by construction**. Out-of-sample held-out validation (`seeds 45–47`, never used by `retier.py`) tests whether that ordering generalizes: full-coverage `gemini-3.5-flash-lite` (`19/19` tasks, `57/57` runs) achieves **`100.0%` (`9/9`) on `tier_1_easy`, `27.8%` (`6/6`) on `tier_2_medium`, and `16.7%` (`4/4`) on `tier_3_hard`**, so `easy > medium > hard` **HOLDS** (`59.6%` overall mean). `gemini-3.5-flash` hit daily free-tier `429 RESOURCE_EXHAUSTED` quota limits (`0/19` held-out tasks valid) and is reported as `QUOTA-LIMITED: 0/19 tasks valid` without guessing.
- **Model Family Coverage:** Only the Gemini model family (`gemini-3.5-flash` and `gemini-3.5-flash-lite`) was evaluated, so empirical tier boundaries reflect difficulty relative to Gemini models rather than cross-provider capabilities.
- **Per-File Enclosing-Scope Mutation:** `ASTCodeMutator` widens target lines to enclosing functions/compact classes per file in `target_files` (including multi-file `task_016`); simultaneous cross-file paired mutations are not combined into single mutants.
- **$\ge 85\%$ Kill Threshold:** Tasks require $\ge 85\%$ mutant kill rate (`412 / 427` = `96.5%` aggregate); surviving mutants are classified as `equivalent_mutant` vs. `test_gap` in `mutant_breakdown.json`.
- **Execution Boundary:** Live Harbor Docker runs execute locally via `RUN_HARBOR_DOCKER=1 ./run_factory.sh` (or `RUN_HARBOR_DOCKER=1 ./scripts/demo_pipeline.sh`); the root `Dockerfile` packages the web/static viewer, and the Cloudflare Workers deployment (`./public`) is a strictly static read-only viewer.

---

**License:** Released under the [MIT License](LICENSE) (`Copyright (c) 2026 rohanjha48`); `target_repo` (`pallets/click`) is licensed under BSD-3-Clause and is not redistributed here.
