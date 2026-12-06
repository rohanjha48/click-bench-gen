# click-bench-gen

Live demo: <https://click-bench-gen.thecompactor.workers.dev> | Demo video: `< https://drive.google.com/file/d/1IMl7DrxYbcZSaKWCjQ4d55tX8CtALQZE/view?usp=share_link >`  
Documentation: [Technical Explanation](TECHNICAL.md) · [Evaluation & Docker Judge Path](EVALUATE.md) · [Walkthrough Script](DEMO_SCRIPT.md) · [Security Model](SECURITY.md)

- **What it is:** AST-grounded feature-task factory & **4-gate Harbor** verifier targeting pinned `pallets/click`.
- **Suite & variation:** **19 isolated Docker feature tasks** across **7 behavioral archetypes** (bug fixes excluded into [`artifacts/excluded_out_of_scope/`](artifacts/excluded_out_of_scope/README.md)).
- **Verification rigor:** **`412 / 427` (`96.5%`)** enclosing-scope AST mutants killed, **`nop = 0.0`**, **`3x oracle = 1.0`**, and **`0` `harbor lint` findings**.
- **Model coverage:** `gemini-3.5-flash-lite` (`19/19` valid) hits `56.1%` calibration / `59.6%` held-out; `gemini-3.5-flash` is quota-limited (`14/19` calibration, `0/19` held-out).
- **One-command quickstart:** Run `./run_factory.sh` (`scripts/verify_claims.py --release` before submission).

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

The first `pytest` or `./run_factory.sh` run clones `pallets/click` at the pinned commit into `target_repo/`. Copy `.env.example` to `.env` with `GEMINI_API_KEY` only if re-running live model evaluation; archived run evidence lives under `artifacts/benchmark_runs/`.

| Component | Version / Value | Notes |
|---|---|---|
| Target Baseline | `pallets/click` `8.1.7` (`874ca2bc1c30d93a4ac6e36a15ed685eafe89097`) | Cloned automatically by `./run_factory.sh` (or pre-populate `target_repo/` for offline tests) |
| Harbor Runtime | `harbor` `0.25.0` | Required for `RUN_HARBOR_DOCKER=1`; `harbor lint` works without Docker |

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

LLM-generated coding benchmarks routinely fail through leaked tests (`nop > 0`), regression-breaking patches, or shallow test assertions (`kill rate < 85%`). Pairing AST-grounded task specs with deterministic Harbor execution and enclosing-scope AST mutation (`96.5%` kill rate) filters out weak candidates before release:

| Live Funnel Check (`gemini-3.5-flash-lite`) | Accepted / Attempted | Rejected Stages (`artifacts/reports/funnel.json`) |
|---|---|---|
| Unguided LLM Baseline | `0 / 3` | All 3 raw proposals failed verification |
| AST + Source Grounded Proposals | `1 / 6` | Rejected at Precheck (`1`), Gate 0 (`1`), Gate 2 (`1`), and Gate 3 at `70.0%` & `20.0%` (`2`); `cand_ast_llm_005` accepted |

---

## Architecture Overview

Detailed design notes, scope alignment (exclusion of bug-fix tasks `018–022` and renumbering mapped in [`artifacts/task_id_map.json`](artifacts/task_id_map.json)), and CLI arbitrary-repo support (`--repo <url> --commit <sha>`) are documented in [TECHNICAL.md](TECHNICAL.md).

1. **Local Execution Factory (Docker + Harbor `0.25.0`):**
   - Emits pure Harbor `v0.25.0` task packages (`instruction.md`, `task.toml` schema `1.4`, `environment/Dockerfile`, `solution/`, `tests/`) with **0 `harbor lint` findings** and archives raw `nop` / 3× `oracle` logs under `artifacts/harbor_runs/` and `public/evidence/`.
2. **Cloudflare Workers Static DevTool Viewer (`./public`):**
   - Configured via `wrangler.jsonc` with strict `'self'`-only CSP (`public/_headers`, zero `.innerHTML`, vendored `diff2html` + `JSZip` `3.10.1`) displaying verified tasks, calibration vs. held-out metrics, and side-by-side mutant diffs.

---

## Metrics

All benchmark aggregations (`MetricsAggregator`, `artifacts/reports/metrics.json`, `public/data/benchmark.json`, the static viewer, and `scripts/verify_claims.py`) share these exact definitions:

- **`mean pass rate over seeds` (headline):** average of seeds `42, 43, 44` per task, then averaged across valid tasks (or per tier).
- **`pass@1` (first attempt):** result of seed `42` only (across tasks where seed `42` is valid).
- **`pass@3`:** at least one of the 3 seeds (`42, 43, 44`) passes (across tasks with at least one valid seed).
- **`api_error` runs:** excluded from pass-rate denominators and counted separately alongside explicit `valid tasks / total tasks` and `valid runs / total runs` coverage.

---

## Real Model Benchmark (Calibration Split: `N=19`, seeds `42, 43, 44`)

Recomputed directly via `MetricsAggregator` from `artifacts/reports/benchmark_raw.json` using AST-guided `SEARCH/REPLACE` prompts in isolated worktrees. Because calibration seeds `42–44` are pooled by `scripts/retier.py`, **calibration tier separation holds by construction**. Never compare subset `QUOTA-LIMITED` scores directly against full-coverage runs without the coverage label (`valid tasks` / `valid runs`).

| Model | Status / Valid Coverage | Mean Pass (Seeds) | pass@1 (Seed 42) | pass@3 | Syntax Valid | Regression-Free | Avg Latency | Total Tokens | Valid Run Denominator | `tier_1_easy` (Mean / p@1 / p@3) | `tier_2_medium` (Mean / p@1 / p@3) | `tier_3_hard` (Mean / p@1 / p@3) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | `OK` (`19/19` valid tasks, `57/57` valid runs) | **`56.1%`** | `57.9%` | `68.4%` | `94.7%` | `98.2%` | `6.73s` | `534,091` | `57 non-API-error runs` (`0` errors) | `100.0%` / `100.0%` / `100.0%` (`9/9`) | `27.8%` / `33.3%` / `66.7%` (`6/6`) | `0.0%` / `0.0%` / `0.0%` (`4/4`) |
| `gemini-3.5-flash` | `QUOTA-LIMITED: 14/19 tasks valid` (`14/19` valid tasks, `42/57` valid runs) | **`78.6%`** | `71.4%` | `85.7%` | `100.0%` | `100.0%` | `13.31s` | `389,534` | `42 non-API-error runs` (`15` `429` errors) | `100.0%` / `100.0%` / `100.0%` (`8/9`) | `75.0%` / `50.0%` / `100.0%` (`4/6`) | `0.0%` / `0.0%` / `0.0%` (`2/4`) |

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
- Regenerated calibration distribution (`0` provisional, seeds `42–44` only): **9 easy, 6 medium, 4 hard**. Held-out seeds (`45–47`) never influence `retier.py`.

| Difficulty Tier | Task Count | Tasks Included | AST Mutants Killed / Total (Kill Rate) |
|---|---|---|---|
| `tier_1_easy` | `9` | `task_004..006`, `task_009..011`, `task_013`, `task_014`, `task_017` | `128 / 132` (`97.0%`) |
| `tier_2_medium` | `6` | `task_001`, `task_002`, `task_008`, `task_012`, `task_015`, `task_018` | `166 / 171` (`97.1%`) |
| `tier_3_hard` | `4` | `task_003`, `task_007`, `task_016`, `task_019` | `118 / 124` (`95.2%`) |

### Held-Out Validation (Out-of-Sample Seeds `45, 46, 47`)

Evaluated via `scripts/run_heldout.py` on the frozen `9 easy, 6 medium, 4 hard` calibration tiers (`split="heldout"`). Held-out validation covers **only `gemini-3.5-flash-lite`** (`gemini-3.5-flash` hit daily free-tier `429` quota on `0/19` held-out tasks and `14/19` calibration tasks). Because only the Gemini family was evaluated, empirical tiers are **relative to these Gemini models**, and held-out validation tests **tier stability on fresh seeds** rather than cross-model generalization:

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
- **Difficulty Separation (Calibration By Construction vs. Held-Out Stability):** Tiers are defined by `scripts/retier.py` on calibration runs, so calibration monotonicity holds **by construction**; out-of-sample held-out runs cover only `gemini-3.5-flash-lite` and establish **tier stability on fresh seeds**, not cross-model generalization:

| Split | Model Coverage | Tier Ordering Note |
|---|---|---|
| Calibration (`42, 43, 44`) | `flash-lite`: `19/19` valid; `flash`: `14/19` (`QUOTA-LIMITED`) | `easy > medium > hard` holds **by construction** (used by `scripts/retier.py`) |
| Held-out (`45, 46, 47`) | `flash-lite`: `19/19` valid (`59.6%`); `flash`: `0/19` (`429` quota) | `100.0%` easy -> `27.8%` med -> `16.7%` hard (**HOLDS**, fresh-seed stability only) |
- **Model Family Coverage:** Only the Gemini model family (`gemini-3.5-flash` and `gemini-3.5-flash-lite`) was evaluated, so difficulty tiers are relative to these models rather than universal cross-provider boundaries.
- **Per-File Enclosing-Scope Mutation:** `ASTCodeMutator` widens target lines to enclosing functions/compact classes per file in `target_files` (including multi-file `task_016`); simultaneous cross-file paired mutations are not combined into single mutants.
- **$\ge 85\%$ Kill Threshold:** Tasks require $\ge 85\%$ mutant kill rate (`412 / 427` = `96.5%` aggregate); surviving mutants are classified as `equivalent_mutant` vs. `test_gap` in `mutant_breakdown.json`.
- **Execution Boundary:** Live Harbor Docker runs execute locally via `RUN_HARBOR_DOCKER=1 ./run_factory.sh` (or `RUN_HARBOR_DOCKER=1 ./scripts/demo_pipeline.sh`); the root `Dockerfile` packages the web/static viewer, and the Cloudflare Workers deployment (`./public`) is a strictly static read-only viewer.

---

**License:** Released under the [MIT License](LICENSE) (`Copyright (c) 2026 rohanjha48`); `target_repo` (`pallets/click`) is licensed under BSD-3-Clause and is not redistributed here.
