# click-bench-gen

`click-bench-gen` extracts AST anchors from `pallets/click` (`8.1.7`, commit `874ca2b`), synthesizes 15 Harbor `0.25.*`-compliant feature-development tasks across 5 behavioral archetypes and 3 difficulty tiers, verifies candidates through a 4-gate security and correctness pipeline (Gate 0–3), exports `innodata_click_eval_v1.jsonl`, and publishes a decoupled static DevTool viewer in `./public`.

---

## Architecture: Decoupled Local Harbor Factory & Cloudflare Static Viewer

`click-bench-gen` separates container/worktree execution from static web hosting:

1. **Local Execution Factory (Workstation / CI / Docker + Harbor `v0.25.x`):**
   - Emits pure Harbor `v0.25.x` task packages (`instruction.md`, `task.toml` schema `1.4`, `environment/Dockerfile`, `solution/solve.sh`, `solution/solution.patch`, `tests/test.sh`, `tests/test.patch`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`) with zero legacy flat files (`task.json` / `specification.md`).
   - Runs `harbor run` CLI (`nop` baseline `0.0` → `oracle` solution `1.0` → AST-mutated `oracle` `< 1.0`) for Gate 1–3 verification.
2. **Cloudflare Workers Static DevTool Viewer (`./public`):**
   - Configured via `wrangler.jsonc` (`"assets": { "directory": "./public" }`) with zero server-side Python, Docker, or `POST` execution endpoints.
   - Renders the Executive Scorecard, 15-task Verification Grid, `Download Harbor Benchmark (.zip)` CTA (`public/harbor_click_benchmark.zip`), `Download JSONL Benchmark` CTA, and side-by-side Diff Exploit Modal (`solution.patch` vs. `mutant.patch`) from static `./data/*.json` snapshots.

---

## 4-Gate Verification Pipeline (Gate 0–3)

| Gate | Name | Enforcement |
|------|------|-------------|
| **Gate 0** | `ASTSecurityScanner` (`security.py`) | Parses `solution.patch` and `test.patch` via `ast` before any container or sandbox run. Blocks dangerous imports (`os`, `subprocess`, `shutil`, `socket`, `ctypes`, `pickle`, `importlib`, `urllib`, `http`, `requests`, `pty`), unsafe builtins (`eval`, `exec`, `compile`, `__import__`), dunder reflection, write-mode `open()`, and attribute escapes (`__subclasses__`, `__globals__`, `__builtins__`, `__code__`, `__bases__`). |
| **Gate 1** | Harbor `nop` Baseline (`reward == 0.0`) | Runs `harbor run -p <task_dir> -a nop -k 1`. New feature tests must fail (`reward = 0.0`) while existing Click regression tests pass. |
| **Gate 2** | Harbor `oracle` Solution (`reward == 1.0`) | Runs `harbor run -p <task_dir> -a oracle -k 1`. All `fail_to_pass` and `pass_to_pass` tests must pass (`reward = 1.0`). |
| **Gate 3** | Harbor AST-Mutated `oracle` (`reward < 1.0`) | `ASTMutator` (`mutator.py`) injects targeted logical defects into `solution/solution.patch` (`==` ↔ `!=`, `<` ↔ `<=`, `>` ↔ `>=`, `return True` → `return None`, `@click.pass_context` stripping) and runs `harbor run -p <mutated_task_dir> -a oracle -k 1`, verifying `reward < 1.0` (`reward_drop > 0.0`). |

---

## 5-Archetype Behavioral Stratification (`--seed 42`)

| Tasks | Archetype | `pallets/click` Scope |
|-------|-----------|-----------------------|
| `task_001`–`task_003` | `custom_param_type` | Custom `click.ParamType` subclasses (`convert()`) parsing fake AWS ARNs and raising `BadParameter` |
| `task_004`–`task_006` | `context_passing` | Nested `Group` / `Command` hierarchies using `@click.pass_context` and `ctx.obj` mock DB sessions |
| `task_007`–`task_009` | `shell_completion` | Custom `shell_complete(ctx, param, incomplete)` handlers returning `CompletionItem` objects |
| `task_010`–`task_012` | `error_formatting` | `ClickException` / `UsageError` subclasses overriding `format_message()` and `show()` with `click.style` |
| `task_013`–`task_015` | `lifecycle_hooks` | `Option` / `Argument` `callback(ctx, param, value)` hooks for normalization, cross-param checks, and `ctx.abort()` |

---

## SWE-bench JSONL Export (`innodata_click_eval_v1.jsonl`)

`scripts/export_swe_bench.py` merges `artifacts/verified/task_001`–`task_015` into `artifacts/reports/innodata_click_eval_v1.jsonl` and `public/innodata_click_eval_v1.jsonl` with exact keys:

```json
{"task_id": "task_001", "instruction": "...", "base_commit": "<40_char_sha>", "test_patch": "...", "reference_patch": "..."}
```

---

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# Run full 15-task synthesis, Gate 0-3 verification, benchmark, and report
click-bench pipeline --count 15 --seed 42

# Export JSONL and build Cloudflare static bundle in ./public
python3 scripts/export_swe_bench.py
python3 scripts/build_static.py

# Run test suite
pytest -v
```
