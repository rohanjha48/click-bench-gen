# click-bench-gen

`click-bench-gen` extracts AST anchors from `pallets/click` (`8.1.7`, commit `874ca2b`), synthesizes 15 feature-development tasks across 5 behavioral archetypes and 3 difficulty tiers, verifies candidates through a 4-gate security and correctness pipeline (Gate 0–3), and benchmarks LLMs on the verified suite.

---

## Architecture: Decoupled Local Factory & Static Viewer

`click-bench-gen` separates heavy sandbox execution from static web hosting:

1. **Local Execution Factory (Workstation / CI / Docker):**
   - Runs `click-bench` CLI, `git worktree` sandboxes, `pytest` suites, AST mutation testing, and the FastAPI server (`click-bench serve`).
   - Configured via `Dockerfile` (Python 3.11-slim, non-root `appuser`, `git`, `patch`).
2. **Cloudflare Workers Static Viewer (`./public`):**
   - Configured via `wrangler.jsonc` (`"assets": { "directory": "./public" }`) with zero server-side Python dependencies.
   - Serves precomputed JSON snapshots (`public/data/*.json`) and runs in-browser Python 3.12 verification via Pyodide WebAssembly when `/api/*` routes are absent.

---

## 4-Gate Verification Pipeline (Gate 0–3)

Every candidate task passes four sequential gates before promotion to `artifacts/verified/`:

| Gate | Name | Enforcement |
|------|------|-------------|
| **Gate 0** | `ASTSecurityScanner` (`security.py`) | Parses `solution.patch` and `test.patch` via `ast` before `git worktree` or `pytest`. Blocks dangerous imports (`os`, `subprocess`, `shutil`, `socket`, `ctypes`, `pickle`, `importlib`, `urllib`, `http`, `requests`, etc.), unsafe builtins (`eval`, `exec`, `compile`, `__import__`), dunder `getattr`/`setattr`/`delattr`, write-mode `open()`, and attribute escapes (`__subclasses__`, `__globals__`, `__builtins__`, `__code__`, `__bases__`). |
| **Gate 1** | Fail-to-Pass (F2P) | Applies `test.patch` to unmodified `pallets/click`. New feature tests must fail; existing Click tests must pass. |
| **Gate 2** | Solvability & Regression | Applies `solution.patch` + `test.patch`. New feature tests and the Click regression suite must both pass. |
| **Gate 3** | AST Mutation Kill | Injects targeted AST mutations into modified lines. Feature tests must fail (kill the mutant). |

Each verified task stores a standardized `validation_record.json` proof containing `gate_0_security`, `gate_1_fail_to_pass`, `gate_2_solvability_regression`, and `gate_3_mutation_kill`.

---

## 5-Archetype Behavioral Stratification (`--seed 42`)

`task_001`–`task_015` are deterministically stratified (3 tasks per archetype across `tier_1_easy`, `tier_2_medium`, `tier_3_hard`):

| Tasks | Archetype | Scope |
|-------|-----------|-------|
| `task_001`–`task_003` | `envvar_precedence` | Context and environment variable resolution (`envvar`, `auto_envvar_prefix`, `default_map`) |
| `task_004`–`task_006` | `custom_param_type` | Custom `ParamType.convert()` coercion, validation, and `BadParameter` handling |
| `task_007`–`task_009` | `parameter_constraints` | Option/Argument arity, `nargs`, `multiple`, `required`, and callback constraints |
| `task_010`–`task_012` | `error_help_formatting` | `ClickException`, `UsageError`, and `HelpFormatter` output structure |
| `task_013`–`task_015` | `completion_lifecycle` | `ShellComplete` candidate generation and `Group`/`Context` lifecycle callbacks |

---

## Quickstart

Install editable dependencies (Python 3.11+):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Run the full pipeline (`init` -> `generate` -> `validate` -> `benchmark` -> `report`):

```bash
click-bench pipeline --count 15 --seed 42
```

Start the local FastAPI workbench (`http://127.0.0.1:8000`):

```bash
click-bench serve --port 8000
```

Build the standalone static bundle and deploy to Cloudflare Workers:

```bash
python3 scripts/build_static.py
npx wrangler deploy
```

Run the unit and integration test suite:

```bash
pytest -v tests/test_pipeline.py
```

Set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY` in `.env` (see `.env.example`) to benchmark live provider APIs; unset providers use deterministic seeded runs.
