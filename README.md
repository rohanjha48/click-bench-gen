# click-bench-gen

`click-bench-gen` is an AST-grounded feature & bug-fix benchmark and 4-gate verification pipeline for `pallets/click` (`8.1.7`, pinned commit `874ca2bc1c30d93a4ac6e36a15ed685eafe89097`, with repo-agnostic `--repo <url> --commit <sha>` support). It produces **24 Harbor `v0.25.0`-compliant** task packages across **8 behavioral archetypes** (including multi-file & parser/IO bug-fix tasks), validates every task inside isolated Docker containers (`nop` `0.0` → 3× `oracle` `1.0`), evaluates enclosing-scope AST mutants (`529 / 551` mutants killed, `96.0%`), calibrates empirical difficulty from measured model pass rates + solution complexity, and publishes a strictly static DevTool viewer in `./public`.

---

## Architecture: Decoupled Local Harbor Factory & Cloudflare Static Viewer

1. **Local Execution Factory (Docker + Harbor `0.25.0`):**
   - Emits pure Harbor `v0.25.0` task packages (`instruction.md`, `task.toml` schema `1.4` with `environment_mode = "separate"`, `environment/Dockerfile` with shallow fetch + `.git` removal, `solution/solve.sh`, `solution/solution.patch`, `tests/test.sh`, `tests/test.patch`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`) with **0 `harbor lint` findings**.
   - Tasks are AST-guided, curated behavioral specifications grounded in `pallets/click` internals (`ast_analyzer.py` + `task_templates.py`), paired with a logged `gemini-3.5-flash-lite` synthesis funnel (`artifacts/reports/funnel.json`, `artifacts/rejected/`).
   - Executes real Docker runs (`harbor run -a nop` and `harbor run -a oracle`) and archives raw `reward.txt` and stdout logs under `artifacts/harbor_runs/` and `public/evidence/`.
2. **Cloudflare Workers Static DevTool Viewer (`./public`):**
   - Configured via `wrangler.jsonc` (`"assets": { "directory": "./public" }`) with strict `'self'`-only CSP (no `'unsafe-inline'`, no `'unsafe-eval'`, self-hosted `diff2html` in `public/vendor/`).
   - Displays exact computed metrics (`24 Verified Tasks`, `529 / 551` mutants killed `96.0%`, `Harbor NOP 0.0 / 3x Oracle 1.0`), the 24-task Variation Matrix across 8 archetypes, real `gemini-3.5-flash` and `gemini-3.5-flash-lite` evaluation results (`N=24`), side-by-side `solution.patch` vs. minimal 3-line-context `mutant.patch` diffs, and clickable links to raw Harbor stdout logs and `reward.txt` proofs.

---

## Task Variation Matrix (24 Distinct `pallets/click` Targets Across 8 Archetypes)

| Task ID | Archetype | Target File(s) | Target Symbol(s) | Failure Mode |
|---------|-----------|----------------|------------------|--------------|
| `task_001` | `custom_param_type` | `src/click/types.py` | `DurationParamType` | Unit-suffixed duration parsing & negative/empty input rejection |
| `task_002` | `custom_param_type` | `src/click/types.py` | `KeyValueParamType` | Separator splitting, empty-key rejection & whitespace stripping |
| `task_003` | `custom_param_type` | `src/click/types.py` | `Choice.convert` | Case-insensitive normalization & ambiguous prefix collision |
| `task_004` | `context_passing` | `src/click/decorators.py` | `pass_meta_key` | `FC`-typed `ctx.meta` injection & missing-key `RuntimeError` guard |
| `task_005` | `context_passing` | `src/click/core.py` | `Context.lookup_default` | `default_map` hierarchical precedence across nested `Group` levels |
| `task_006` | `context_passing` | `src/click/core.py` | `Context.with_resource` | Context-manager protocol guard & LIFO `on_exit` teardown hook |
| `task_007` | `shell_completion` | `src/click/shell_completion.py` | `ShellComplete.get_completions` | Excluding `hidden=True` options unless `--` prefix is explicitly typed |
| `task_008` | `shell_completion` | `src/click/shell_completion.py` | `BashComplete.format_completion` | Quoting/escaping whitespace and colons in `CompletionItem.value` |
| `task_009` | `shell_completion` | `src/click/shell_completion.py` | `ShellComplete._resolve_incomplete` | Respecting `--` end-of-options marker when splitting `--opt=val` |
| `task_010` | `error_formatting` | `src/click/exceptions.py` | `ClickException.show` | Suppressing ANSI styling when `ctx.color` is `False` or `NO_COLOR` set |
| `task_011` | `error_formatting` | `src/click/exceptions.py` | `NoSuchOption.format_message` | Deterministic case-insensitive sorting & dedupe of `possibilities` |
| `task_012` | `error_formatting` | `src/click/exceptions.py` | `MissingParameter.format_message` | Appending envvar fallback hints when `param.envvar` is configured |
| `task_013` | `lifecycle_hooks` | `src/click/core.py` | `Option.handle_parse_result` | Eager vs non-eager callback order when `expose_value=False` |
| `task_014` | `lifecycle_hooks` | `src/click/core.py` | `Context.call_on_close` | Callable validation & `*args`/`**kwargs` forwarding on context close |
| `task_015` | `lifecycle_hooks` | `src/click/core.py` | `Group.invoke` | `result_callback` invocation with `chain=True` vs single subcommand |
| `task_016` | `help_and_formatting` | `src/click/formatting.py`, `src/click/core.py` | `HelpFormatter.write_dl`, `Command.format_options` | Multi-file option help sorting (`click.sort_help_options`) & empty-row guard |
| `task_017` | `help_and_formatting` | `src/click/formatting.py` | `join_options` | Optional deduplication, whitespace stripping & blank option validation |
| `task_018` | `help_and_formatting` | `src/click/utils.py` | `make_default_short_help` | Bugfix for oversized single-word truncation & `max_length` bound overflow |
| `task_019` | `option_parsing_bugfix` | `src/click/parser.py` | `OptionParser._match_long_opt` | Bugfix suppressing `hidden=True` flags in `Did you mean` error suggestions |
| `task_020` | `option_parsing_bugfix` | `src/click/parser.py` | `OptionParser._process_opts` | Bugfix rejecting malformed `--=val` / `-=val` empty option names with `BadOptionUsage` |
| `task_021` | `option_parsing_bugfix` | `src/click/parser.py` | `OptionParser._match_short_opt` | Bugfix stripping `=` in `-o=val` & rejecting `-v=val` short flags |
| `task_022` | `testing_and_io` | `src/click/utils.py` | `LazyFile.close` | Bugfix clearing closed handle `_f` so `LazyFile` supports reopening |
| `task_023` | `testing_and_io` | `src/click/testing.py` | `CliRunner.make_env` | Prefix-scoped env var stripping via `unset_prefixes` with override precedence |
| `task_024` | `testing_and_io` | `src/click/termui.py` | `_interpret_color` | `#RGB`/`#RRGGBB` hex ANSI 24-bit color support & `0..255` range validation |

---

## Empirical Difficulty Calibration

Each task's `[metadata]` in `task.toml` records empirical difficulty derived from real model outcomes and solution patch complexity:

- $\text{complexity\_index} = \text{loc\_changed} + 15 \cdot (\text{files\_touched} - 1) + 2.5 \cdot \text{ast\_branches}$
- $\text{difficulty\_score} = 0.55 \cdot (1 - \overline{\text{pass@1}}) + 0.25 \cdot (1 - \overline{\text{pass@3}}) + 0.20 \cdot \min\left(1, \frac{\text{complexity\_index}}{60}\right)$
- Tier thresholds: `tier_1_easy` ($< 0.25$), `tier_2_medium` ($0.25 \le \text{score} < 0.70$), `tier_3_hard` ($\ge 0.70$). Current empirical distribution across the 24 tasks: **15 easy, 3 medium, 6 hard**.

---

## Real Task Execution Walkthrough (`task_004`: `pass_meta_key`)

1. **Gate 0 (`ASTSecurityScanner`):** Verifies `solution/solution.patch` and `tests/test.patch` contain zero disallowed imports or unsafe builtins.
2. **Gate 1 (`harbor run -p artifacts/verified/task_004 -a nop`):** Runs `tests/test_pass_meta_key_guard.py` + Click context/command regression modules against unpatched Click `8.1.7`. Fails on missing `required=True` `RuntimeError` guard (`reward = 0.0`, archived in `public/evidence/task_004/nop_stdout.log`).
3. **Gate 2 (`harbor run -p artifacts/verified/task_004 -a oracle`):** Applies `solution/solution.patch` (`pass_meta_key` in `src/click/decorators.py`) and runs `tests/test_pass_meta_key_guard.py` + 6 full Click regression test modules. All tests pass (`reward = 1.0`, archived in `public/evidence/task_004/oracle_stdout.log`).
4. **Gate 3 (`ASTMutator`):** Generates all line-scoped logical mutants on the modified lines of `decorators.py` (`if key not in ctx.meta` -> `if key in ctx.meta`, `if required:` -> `if not required:`, etc.) and executes `pytest` on each mutant (`6 / 6` killed, `100.0%`).

---

## Real Model Benchmark (`N=24`, `pass@1` & `pass@3` across seeds `42, 43, 44`)

Evaluated all 24 verified tasks against live Gemini models via `GEMINI_API_KEY` using AST-guided `SEARCH/REPLACE` prompts with full target source context (excluding API errors from pass-rate denominators; raw prompts and outputs archived under `artifacts/benchmark_runs/`):
- **`gemini-3.5-flash`:** `57.1%` `pass@1`, `71.4%` `pass@3`, `100.0%` syntax-valid, `100.0%` regression-free across `19` non-API-error runs (`53/72` free-tier `429`/`503`/`504` API errors excluded), `21.29s` avg latency, `211,218` total tokens.
- **`gemini-3.5-flash-lite`:** `62.5%` `pass@1`, `75.0%` `pass@3`, `95.8%` syntax-valid, `98.6%` regression-free across `72` non-API-error runs (`0/72` API errors), `6.15s` avg latency, `661,994` total tokens.

---

## System Limitations

- **Curated Suite (`N=24`) & CLI Generalization:** The verified Harbor suite consists of 24 AST-targeted feature and bug-fix tasks on `pallets/click` `8.1.7`; the `click-bench --repo <url> --commit <sha>` CLI generalizes AST analysis and generic candidate generation to arbitrary pure-Python repositories (verified on `pallets/itsdangerous@2.2.0`).
- **Per-File Enclosing-Scope Mutation:** `ASTMutator` widens target lines to enclosing functions/compact classes per file in `target_files` (including multi-file `task_016`); simultaneous cross-file paired mutations are not combined into single mutants.
- **$\ge 85\%$ Kill Threshold:** Tasks require $\ge 85\%$ mutant kill rate (`529 / 551` = `96.0%` aggregate); surviving mutants are classified as `equivalent_mutant` vs. `test_gap` in `mutant_breakdown.json`.
- **Execution Boundary:** Live Harbor Docker runs execute locally via `./run_factory.sh`; the Cloudflare Workers deployment (`./public`) is a strictly static read-only viewer.

---

## Quickstart & Truth Gate

```bash
# Run full deterministic verification, double-build SHA256SUMS check, pytest, and verify_claims.py
./run_factory.sh
```
