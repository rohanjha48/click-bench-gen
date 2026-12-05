#!/usr/bin/env python3
"""Synchronize numeric claims in DEMO_SCRIPT.md directly from metrics.json, funnel.json, and tasks.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent.parent


def render_demo_script(root: Path = ROOT) -> str:
    metrics: Dict[str, Any] = json.loads((root / "artifacts" / "reports" / "metrics.json").read_text(encoding="utf-8"))
    funnel: Dict[str, Any] = json.loads((root / "artifacts" / "reports" / "funnel.json").read_text(encoding="utf-8"))
    tasks: list[Dict[str, Any]] = json.loads((root / "public" / "data" / "tasks.json").read_text(encoding="utf-8"))

    gv = metrics["gate_verification"]
    mut = gv["mutation_testing"]
    syn = metrics["synthesis"]
    models = metrics["models_benchmark"]
    ho = metrics["heldout_validation"]
    diff_mean = metrics["difficulty_mean_pass_matrix"]
    diff_p3 = metrics["difficulty_pass3_matrix"]
    diff_cov = metrics["difficulty_coverage_matrix"]

    lite = models["gemini:gemini-3.5-flash-lite"]
    flash = models["gemini:gemini-3.5-flash"]
    ho_lite = ho["models"]["gemini:gemini-3.5-flash-lite"]
    ho_flash = ho["models"]["gemini:gemini-3.5-flash"]

    n_tasks = len(tasks)
    n_arch = len(syn["archetype_distribution"])
    tier_dist = syn["difficulty_distribution"]
    easy_n = tier_dist["tier_1_easy"]
    med_n = tier_dist["tier_2_medium"]
    hard_n = tier_dist["tier_3_hard"]

    t1 = tasks[0]
    t1_k = t1["killed_mutants"]
    t1_t = t1["total_mutants"]
    t1_pct = round(100.0 * t1_k / t1_t, 1)

    killed_m = mut["killed_mutants"]
    total_m = mut["total_mutants"]
    kill_pct = mut["mean_mutation_kill_rate_pct"]
    commit_short = str(metrics["metadata"]["pinned_commit"])[:8]

    gs = funnel["grounded_llm_stages"]
    ast_prop = gs["ast_grounded_proposed"]
    ast_acc = gs["gate_3_mutation_passed"]
    unguided_tot = funnel["unguided_llm_attempts"]

    l_t1 = diff_mean["tier_1_easy"]["gemini:gemini-3.5-flash-lite"]
    l_t2 = diff_mean["tier_2_medium"]["gemini:gemini-3.5-flash-lite"]
    l_t2_p3 = diff_p3["tier_2_medium"]["gemini:gemini-3.5-flash-lite"]
    l_t3 = diff_mean["tier_3_hard"]["gemini:gemini-3.5-flash-lite"]

    f_t1 = diff_mean["tier_1_easy"]["gemini:gemini-3.5-flash"]
    f_t2 = diff_mean["tier_2_medium"]["gemini:gemini-3.5-flash"]
    f_t3 = diff_mean["tier_3_hard"]["gemini:gemini-3.5-flash"]
    f_c1 = diff_cov["tier_1_easy"]["gemini:gemini-3.5-flash"]
    f_c2 = diff_cov["tier_2_medium"]["gemini:gemini-3.5-flash"]
    f_c3 = diff_cov["tier_3_hard"]["gemini:gemini-3.5-flash"]

    ho_l_t1 = ho_lite["by_tier"]["tier_1_easy"]["mean_pass_rate"]
    ho_l_t2 = ho_lite["by_tier"]["tier_2_medium"]["mean_pass_rate"]
    ho_l_t3 = ho_lite["by_tier"]["tier_3_hard"]["mean_pass_rate"]

    return f"""# Demo Walkthrough Script — `click-bench-gen` (~2 Minutes)

> **Recording Requirement:** This walkthrough **must be recorded with clear spoken audio narration** (screen + terminal + browser workbench).  
> **Runtime:** ~2:00 | **Working Directory:** `./click-bench-gen` | **API Keys Needed:** None for `./scripts/demo_pipeline.sh`

---

## [0:00 – 0:20] Problem & Scope Alignment
- **Visual:** Show `README.md` top summary and `TECHNICAL.md` overview in editor alongside the terminal.
- **Audio Narration:**
  > "Coding benchmark synthesis fails silently in three ways: tests that pass on unmodified code, patches that regress existing functionality, or weak test assertions that fail to catch real bugs. For Track 1 — Coding Task Factory — `click-bench-gen` builds verifiable feature-development and behavior-extension tasks on `pallets/click` `8.1.7` at pinned commit `{commit_short}`. We explicitly excluded pure bug-fix tasks (`task_018` through `task_022`) into `artifacts/excluded_out_of_scope/`, leaving **{n_tasks} verified feature tasks** across **{n_arch} behavioral archetypes**."

## [0:20 – 0:50] Running the Pipeline End to End (`./scripts/demo_pipeline.sh`)
- **Visual:** Run `./scripts/demo_pipeline.sh` in the terminal (or `RUN_HARBOR_DOCKER=1 ./scripts/demo_pipeline.sh` when Docker is running) and let all 5 stages scroll cleanly.
- **Audio Narration:**
  > "Running `./scripts/demo_pipeline.sh` walks through our full 4-gate verification pipeline without needing any API key. Stage 1 prints the pinned Click commit and the {n_tasks} verified tasks across {n_arch} archetypes. Stage 2 runs `harbor lint` across all {n_tasks} Harbor `v0.25.0` packages with zero findings. Stage 3 verifies Harbor `nop` (`reward = 0.0`) and 3x `oracle` (`reward = 1.0`). Stage 4 prints `{t1['task_id']}` enclosing-scope AST mutation coverage (`{t1_k}/{t1_t} = {t1_pct}%`) and suite aggregate (`{killed_m} / {total_m} = {kill_pct}%`), and Stage 5 runs `scripts/verify_claims.py` to verify byte-for-byte agreement across JSON payloads, `SHA256SUMS.txt`, and documentation."

## [0:50 – 1:20] One Task Up Close (`task_001` or Multi-File `task_016`)
- **Visual:** Open the static workbench (`./public/index.html` or Cloudflare Workers preview), select `task_001` (`DurationParamType`) or filter by **Formatting** -> `task_016` (`HelpFormatter.write_dl` + `Command.format_options`). Inspect `instruction.md`, `solution/solution.patch`, and the enclosing-scope AST `mutant.patch`. Switch to **Interactive Terminal** and replay archived Gate 1 (`nop = 0`), Gate 2 (`oracle = 1`), and Gate 3 (`mutation breakdown`).
- **Audio Narration:**
  > "Inside the workbench's Task Inspector, each Harbor package exposes its full file tree, side-by-side gold `solution.patch` vs. minimal AST mutant diff, and `task.toml` metadata with the 40-character `base_commit`. Note that the Interactive Terminal replays archived Harbor Docker logs from `public/evidence/` rather than launching containers in the browser."

## [1:20 – 1:45] Validation Evidence, Calibration vs. Held-Out Split
- **Visual:** Switch to the **Model Leaderboard** tab: show the sortable leaderboard, **Mutation Kill Rate vs. Difficulty**, **Model × Difficulty Tier Breakdown**, **Held-Out Validation**, and **LLM Task Synthesis Funnel**.
- **Audio Narration:**
  > "On the calibration split (seeds `42–44`, which define the `{easy_n}` easy, `{med_n}` medium, and `{hard_n}` hard tiers by construction), full-coverage `gemini-3.5-flash-lite` completes `{lite['valid_tasks_label']}` tasks (`{lite['valid_runs_label']}` runs, `{lite['api_error_count']}` API errors) with `{lite['mean_pass_rate']}%` mean pass over seeds (`{lite['pass_at_1_rate']}%` seed-42 `pass@1`, `{lite['pass_at_3_rate']}%` `pass@3`): `{l_t1}%` easy (`{easy_n}/{easy_n}`), `{l_t2}%` medium (`{l_t2_p3}%` `pass@3`, `{med_n}/{med_n}`), and `{l_t3}%` hard (`{hard_n}/{hard_n}`). Meanwhile `gemini-3.5-flash` is `{flash['status_badge']}` (`{flash['valid_runs_label']}` valid runs, `{flash['api_error_count']}/{flash['num_runs']}` daily free-tier `429` errors), reaching `{f_t1}%` easy (`{f_c1['valid_tasks']}/{f_c1['total_tasks']}`), `{f_t2}%` medium (`{f_c2['valid_tasks']}/{f_c2['total_tasks']}`), and `{f_t3}%` hard (`{f_c3['valid_tasks']}/{f_c3['total_tasks']}`) across its subset. On held-out seeds `45–47`, `flash-lite` alone (`{ho_lite['valid_tasks_label']}` valid tasks, `{ho_lite['valid_runs_label']}` runs) tests fresh-seed tier stability relative to Gemini models and holds strict monotonic ordering at `{ho_l_t1}%` easy > `{ho_l_t2}%` medium > `{ho_l_t3}%` hard (`{ho_lite['mean_pass_rate']}%` overall), while `flash` is `{ho_flash['status_badge']}`. Below, `funnel.json` shows `0/{unguided_tot}` unguided and `{ast_acc}/{ast_prop}` AST-grounded LLM proposals passed all gates."

## [1:45 – 2:00] Repeatability & Close
- **Visual:** Click **Preview Harbor Archive (.zip)** to inspect `public/harbor_click_benchmark.zip` in-memory via vendored `JSZip`, and show `./run_factory.sh` passing cleanly.
- **Audio Narration:**
  > "Judges can inspect the `harbor_click_benchmark.zip` directly in-memory or reproduce the full `pytest`, `harbor lint`, double-build `SHA256SUMS.txt`, and `verify_claims.py` pipeline from a fresh clone with `./run_factory.sh` (or `--release` once the video URL is pasted). Thank you."
"""


def main() -> int:
    out_path = ROOT / "DEMO_SCRIPT.md"
    out_path.write_text(render_demo_script(ROOT), encoding="utf-8")
    print(f"Synced {out_path} from metrics.json, funnel.json, and tasks.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
