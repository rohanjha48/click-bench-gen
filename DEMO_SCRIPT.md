# Demo Walkthrough Script — `click-bench-gen` (~2 Minutes)

> **Recording Requirement:** This walkthrough **must be recorded with clear spoken audio narration** (screen + terminal + browser workbench).  
> **Runtime:** ~2:00 | **Working Directory:** `./click-bench-gen` | **API Keys Needed:** None for `./scripts/demo_pipeline.sh`

---

## [0:00 – 0:20] Problem & Scope Alignment
- **Visual:** Show `README.md` top summary and `TECHNICAL.md` overview in editor alongside the terminal.
- **Audio Narration:**
  > "Coding benchmark synthesis fails silently in three ways: tests that pass on unmodified code, patches that regress existing functionality, or weak test assertions that fail to catch real bugs. For Track 1 — Coding Task Factory — `click-bench-gen` builds verifiable feature-development and behavior-extension tasks on `pallets/click` `8.1.7` at pinned commit `874ca2bc`. We explicitly excluded pure bug-fix tasks (`task_018` through `task_022`) into `artifacts/excluded_out_of_scope/`, leaving **19 verified feature tasks** across **7 behavioral archetypes**."

## [0:20 – 0:50] Running the Pipeline End to End (`./scripts/demo_pipeline.sh`)
- **Visual:** Run `./scripts/demo_pipeline.sh` in the terminal (or `RUN_HARBOR_DOCKER=1 ./scripts/demo_pipeline.sh` when Docker is running) and let all 5 stages scroll cleanly.
- **Audio Narration:**
  > "Running `./scripts/demo_pipeline.sh` walks through our full verification pipeline without needing any API key. Stage 1 prints the pinned Click commit and the 19 verified tasks across 7 archetypes. Stage 2 runs `harbor lint` across all 19 Harbor `v0.25.0` packages with zero findings. Stage 3 verifies Harbor `nop` (`reward = 0.0`) and `oracle` (`reward = 1.0`). Stage 4 prints `task_001` AST mutation coverage (`37/38 = 97.4%`) and suite aggregate (`412 / 427 = 96.5%`), and Stage 5 runs `scripts/verify_claims.py` to verify byte-for-byte agreement across JSON payloads, `SHA256SUMS.txt`, and documentation."

## [0:50 – 1:20] One Task Up Close (`task_001` or Multi-File `task_016`)
- **Visual:** Open the static workbench (`./public/index.html` or Cloudflare Workers preview), select `task_001` (`DurationParamType`) or filter by **Formatting** -> `task_016` (`HelpFormatter.write_dl` + `Command.format_options`). Inspect `instruction.md`, `solution/solution.patch`, and the enclosed AST `mutant.patch`. Switch to **Interactive Terminal** and replay archived Gate 1 (`nop = 0`), Gate 2 (`oracle = 1`), and Gate 3 (`mutation breakdown`).
- **Audio Narration:**
  > "Inside the workbench's Task Inspector, each Harbor package exposes its full file tree, side-by-side gold `solution.patch` vs. minimal AST mutant diff, and `task.toml` metadata with the 40-character `base_commit`. Note that the Interactive Terminal replays archived Harbor Docker logs from `public/evidence/` rather than launching containers in the browser."

## [1:20 – 1:45] Validation Evidence & Live Model Benchmark
- **Visual:** Switch to the **Model Leaderboard** tab: show the sortable leaderboard, **Mutation Kill Rate vs. Difficulty**, **Model × Tier Heatmap**, and **LLM Task Synthesis Funnel**.
- **Audio Narration:**
  > "Recomputing cached live Gemini runs across the 19 in-scope tasks (`3` seeds, `57` attempts per model): `gemini-3.5-flash-lite` completes all `57/57` attempts with `0` API errors at `57.9%` `pass@1` and `68.4%` `pass@3`, while `gemini-3.5-flash` achieves `57.1%` `pass@1` and `71.4%` `pass@3` across `19` non-API-error attempts after `38/57` free-tier `429` quota errors. Both models pass `100.0%` of `tier_1_easy` and `0.0%` of `tier_3_hard`, separating empirical task difficulty cleanly. Below, our experimental `funnel.json` shows why gate verification matters: `0/3` unguided LLM proposals passed, and `5/6` AST-grounded proposals were rejected."

## [1:45 – 2:00] Repeatability & Close
- **Visual:** Click **Preview Harbor Archive (.zip)** to inspect `public/harbor_click_benchmark.zip` in-memory via vendored `JSZip`, and show `./run_factory.sh` passing cleanly.
- **Audio Narration:**
  > "Judges can inspect the `harbor_click_benchmark.zip` directly in-memory or reproduce the full `pytest`, `harbor lint`, double-build `SHA256SUMS.txt`, and `verify_claims.py` pipeline from a fresh clone with `./run_factory.sh`. Links to `TECHNICAL.md` and `EVALUATE.md` are at the top of the repository. Thank you."
