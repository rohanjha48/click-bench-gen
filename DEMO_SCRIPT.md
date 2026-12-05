# 90-Second Demo Script — `click-bench-gen`

**Total Runtime:** ~90 seconds | **Workspace:** `./click-bench-gen` | **Presenter Note:** Keep terminal and static DevTool Workbench side by side.

---

## [0:00 – 0:15] The Hook & Problem
- **Visual:** Show `README.md` top summary and open the DevTool Workbench (`./public/index.html` or Cloudflare preview).
- **Narration:**
  > "Generating coding benchmarks with an LLM is easy; making sure those tasks aren't broken, leaked, or trivially gamed is hard. When we tested raw unguided LLM task generation, `0/3` proposals compiled cleanly. Even with full AST and source context, `5/6` proposals failed automated quality gates. `click-bench-gen` solves this by turning AST analysis into a deterministic, 4-gate Harbor `v0.25.0` task factory."

## [0:15 – 0:35] Architecture & 4-Gate Verification
- **Visual:** Highlight the 4 summary telemetry cards (`24 Verified Tasks`, `529 / 551` mutants killed `96.0%`, `Harbor NOP 0.0 / 3x Oracle 1.0`, `8 Archetypes`).
- **Narration:**
  > "Targeting `pallets/click` at a pinned commit—where the CLI accepts `--repo` and `--commit` for arbitrary pure-Python repos—our factory runs every candidate through four gates: Gate 0 AST security scanning, Gate 1 Harbor `nop` execution verifying the bug actually fails (`0.0`), Gate 2 3-repeat Harbor `oracle` execution (`1.0, 1.0, 1.0`) to guarantee zero flakiness, and Gate 3 enclosing-scope AST mutation testing with bytecode caching disabled so `96.0%` of mutants are killed."

## [0:35 – 0:55] Task Inspector Walkthrough (`task_016` Multi-File)
- **Visual:** Click the **Formatting** archetype pill, select `task_016` (`HelpFormatter.write_dl` + `Command.format_options`), and inspect the side-by-side patch/mutant diffs and Harbor proof logs.
- **Narration:**
  > "Across 24 verified tasks and 8 archetypes—from custom parameter types and shell completion to multi-file refactors like `task_016` and upstream parser/IO bug fixes in `task_018` through `task_022`—the workbench shows the exact unified patch alongside minimal AST mutants and clickable Harbor stdout logs and `reward.txt` proofs."

## [0:55 – 1:15] Live Model Evaluation & Synthesis Funnel
- **Visual:** Switch to the **Model Leaderboard** tab; point to the **Mutation vs. Empirical Difficulty** bar chart, **Model × Empirical Tier** heatmap, and **LLM Task Synthesis Funnel** table.
- **Narration:**
  > "We evaluated all 24 tasks across 3 seeds against live Gemini models in isolated git worktrees, separating real failures from free-tier API errors. Leading with `gemini-3.5-flash-lite`, it reaches `62.5%` pass@1 and `75.0%` pass@3 across all 24 tasks with `0/72` API errors. `gemini-3.5-flash` reaches `57.1%` pass@1 and `71.4%` pass@3 based on only 19 valid runs covering 7 tasks because `53/72` runs hit API errors. Using measured pass rates and AST complexity, each task calibrates to `15` easy, `3` medium, and `6` hard tiers. Right below, the live synthesis funnel traces how Gates 0 through 3 caught 5 flawed LLM proposals and accepted `cand_ast_llm_005`."

## [1:15 – 1:30] Reproducibility & Close
- **Visual:** Run `./run_factory.sh` in the terminal showing `harbor lint`, `pytest`, `verify_claims.py`, and deterministic `SHA256SUMS.txt`.
- **Narration:**
  > "Everything is reproducible in one command—`./run_factory.sh`—with zero inline scripts, strict `'self'`-only CSP, zero `innerHTML`, and deterministic `SHA256SUMS.txt` verification. Thank you."
