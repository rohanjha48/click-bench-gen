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
  > "Running `./scripts/demo_pipeline.sh` walks through our full 4-gate verification pipeline without needing any API key. Stage 1 prints the pinned Click commit and the 19 verified tasks across 7 archetypes. Stage 2 runs `harbor lint` across all 19 Harbor `v0.25.0` packages with zero findings. Stage 3 verifies Harbor `nop` (`reward = 0.0`) and 3x `oracle` (`reward = 1.0`). Stage 4 prints `task_001` enclosing-scope AST mutation coverage (`37/38 = 97.4%`) and suite aggregate (`412 / 427 = 96.5%`), and Stage 5 runs `scripts/verify_claims.py` to verify byte-for-byte agreement across JSON payloads, `SHA256SUMS.txt`, and documentation."

## [0:50 – 1:20] One Task Up Close (`task_001` or Multi-File `task_016`)
- **Visual:** Open the static workbench (`./public/index.html` or Cloudflare Workers preview), select `task_001` (`DurationParamType`) or filter by **Formatting** -> `task_016` (`HelpFormatter.write_dl` + `Command.format_options`). Inspect `instruction.md`, `solution/solution.patch`, and the enclosing-scope AST `mutant.patch`. Switch to **Interactive Terminal** and replay archived Gate 1 (`nop = 0`), Gate 2 (`oracle = 1`), and Gate 3 (`mutation breakdown`).
- **Audio Narration:**
  > "Inside the workbench's Task Inspector, each Harbor package exposes its full file tree, side-by-side gold `solution.patch` vs. minimal AST mutant diff, and `task.toml` metadata with the 40-character `base_commit`. Note that the Interactive Terminal replays archived Harbor Docker logs from `public/evidence/` rather than launching containers in the browser."

## [1:20 – 1:45] Validation Evidence, Calibration vs. Held-Out Split
- **Visual:** Switch to the **Model Leaderboard** tab: show the sortable leaderboard, **Mutation Kill Rate vs. Difficulty**, **Model × Difficulty Tier Breakdown**, **Held-Out Validation**, and **LLM Task Synthesis Funnel**.
- **Audio Narration:**
  > "On the calibration split (seeds `42–44`, which define the `9` easy, `6` medium, and `4` hard tiers by construction), full-coverage `gemini-3.5-flash-lite` completes `19/19` tasks (`57/57` runs, `0` API errors) with `56.1%` mean pass over seeds (`57.9%` seed-42 `pass@1`, `68.4%` `pass@3`): `100.0%` easy (`9/9`), `27.8%` medium (`66.7%` `pass@3`, `6/6`), and `0.0%` hard (`4/4`). Meanwhile `gemini-3.5-flash` is `QUOTA-LIMITED: 14/19 tasks valid` (`42/57` valid runs, `15/57` daily free-tier `429` errors), reaching `100.0%` easy (`8/9`), `75.0%` medium (`4/6`), and `0.0%` hard (`2/4`) across its subset. On held-out seeds `45–47`, `flash-lite` alone (`19/19` valid tasks, `57/57` runs) tests fresh-seed tier stability relative to Gemini models and holds strict monotonic ordering at `100.0%` easy > `27.8%` medium > `16.7%` hard (`59.6%` overall), while `flash` is `QUOTA-LIMITED: 0/19 tasks valid`. Below, `funnel.json` shows `0/3` unguided and `1/6` AST-grounded LLM proposals passed all gates."

## [1:45 – 2:00] Repeatability & Close
- **Visual:** Click **Preview Harbor Archive (.zip)** to inspect `public/harbor_click_benchmark.zip` in-memory via vendored `JSZip`, and show `./run_factory.sh` passing cleanly.
- **Audio Narration:**
  > "Judges can inspect the `harbor_click_benchmark.zip` directly in-memory or reproduce the full `pytest`, `harbor lint`, double-build `SHA256SUMS.txt`, and `verify_claims.py` pipeline from a fresh clone with `./run_factory.sh` (or `--release` once the video URL is pasted). Thank you."
