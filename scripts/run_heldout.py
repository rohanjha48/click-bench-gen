#!/usr/bin/env python3
"""Run out-of-sample held-out validation on verified tasks (seeds 45, 46, 47) without altering calibrated tiers."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from click_bench.ast_analyzer import ClickASTAnalyzer  # noqa: E402
from click_bench.benchmark import BenchmarkRunner  # noqa: E402
from click_bench.config import (  # noqa: E402
    BenchmarkRecord,
    PipelineConfig,
    TaskCandidate,
    TaskValidationRecord,
    load_task_candidate_from_harbor_dir,
)
from click_bench.reporter import BenchmarkReporter  # noqa: E402

HELDOUT_SEEDS_DEFAULT = (45, 46, 47)
DEFAULT_MODELS = ("gemini:gemini-3.5-flash-lite", "gemini:gemini-3.5-flash")


def _normalize_existing_record(item: Dict[str, Any]) -> BenchmarkRecord:
    data = dict(item)
    if "split" not in data or not data.get("split"):
        seed = int(data.get("attempt_seed", 42) or 42)
        data["split"] = "heldout" if seed >= 45 else "calibration"
    return BenchmarkRecord.model_validate(data)


def _write_heldout_placeholder(
    cfg: PipelineConfig,
    model_name: str,
    cand: TaskCandidate,
    seed: int,
    error_message: str,
) -> BenchmarkRecord:
    """Persist an honest api_error record when daily quota is exhausted so coverage is explicit."""
    rec = BenchmarkRecord(
        task_id=cand.task_id,
        model_name=model_name,
        archetype=cand.archetype,
        difficulty=cand.difficulty,
        attempt_seed=seed,
        split="heldout",
        api_error=True,
        syntax_valid=False,
        regression_free=False,
        regression_tests_passed=0,
        regression_tests_total=0,
        feature_tests_passed=0,
        feature_tests_total=0,
        pass_at_1=False,
        execution_time_seconds=0.0,
        error_message=error_message,
    )
    slug = model_name.replace(":", "_").replace("/", "_")
    run_dir = cfg.project_root / "artifacts" / "benchmark_runs" / slug / cand.task_id / f"seed_{seed}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "result.json").write_text(json.dumps(rec.model_dump(), indent=2) + "\n", encoding="utf-8")
    (run_dir / "raw_output.txt").write_text(f"API_ERROR: {error_message}\n", encoding="utf-8")
    return rec


def run_heldout_validation(
    cfg: PipelineConfig,
    models: Tuple[str, ...] = DEFAULT_MODELS,
    seeds: Tuple[int, ...] = HELDOUT_SEEDS_DEFAULT,
    delay_seconds: float = 0.75,
    rate_limited_delay_seconds: float = 4.5,
    stop_on_quota_exhausted: bool = True,
    max_retries: Optional[int] = None,
    retry_budget_seconds: Optional[float] = None,
    sleep_fn: Any = None,
    runner_cls: Any = BenchmarkRunner,
    force_rerun: bool = False,
) -> Dict[str, Any]:
    """Run held-out seeds on all verified tasks, merge with calibration runs, and rebuild reports/static."""
    raw_path = cfg.reports_dir / "benchmark_raw.json"
    existing_records: List[BenchmarkRecord] = []
    if raw_path.is_file():
        raw_rows = json.loads(raw_path.read_text(encoding="utf-8"))
        existing_records = [_normalize_existing_record(item) for item in raw_rows]

    calibration_records = [r for r in existing_records if r.split != "heldout"]
    heldout_map: Dict[Tuple[str, str, int], BenchmarkRecord] = {
        (r.model_name, r.task_id, int(r.attempt_seed)): r
        for r in existing_records
        if r.split == "heldout"
    }

    if max_retries is not None:
        cfg = cfg.model_copy(update={"provider_max_retries": max(0, int(max_retries))})
    if retry_budget_seconds is not None:
        cfg = cfg.model_copy(update={"provider_retry_budget_seconds": max(0.0, float(retry_budget_seconds))})

    candidates: List[TaskCandidate] = [
        load_task_candidate_from_harbor_dir(d)
        for d in sorted(cfg.verified_dir.iterdir())
        if d.is_dir() and (d / "task.toml").exists()
    ]

    sleep_impl = sleep_fn or time.sleep
    runner = runner_cls(
        cfg,
        inter_request_delay_seconds=delay_seconds,
        rate_limited_delay_seconds=rate_limited_delay_seconds,
        rate_limited_max_concurrency=1,
        sleep_fn=sleep_impl,
    )

    def _flush_raw() -> None:
        merged = calibration_records + [
            heldout_map[k]
            for k in sorted(heldout_map.keys())
        ]
        cfg.reports_dir.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps([r.model_dump() for r in merged], indent=2) + "\n", encoding="utf-8")

    summary: Dict[str, Dict[str, int]] = {}
    for model_name in models:
        is_rl = runner.is_rate_limited_model(model_name)
        step_delay = rate_limited_delay_seconds if is_rl else delay_seconds
        m_stats = {"valid": 0, "passed": 0, "api_error": 0, "reused": 0, "executed": 0}
        quota_exhausted_msg: Optional[str] = None

        for cand in candidates:
            for seed in seeds:
                key = (model_name, cand.task_id, int(seed))
                prev = heldout_map.get(key)
                if prev is not None and not prev.api_error and not force_rerun:
                    m_stats["reused"] += 1
                    m_stats["valid"] += 1
                    if prev.pass_at_1:
                        m_stats["passed"] += 1
                    continue

                if quota_exhausted_msg is not None:
                    rec = _write_heldout_placeholder(cfg, model_name, cand, int(seed), quota_exhausted_msg)
                    heldout_map[key] = rec
                    m_stats["api_error"] += 1
                    continue

                if m_stats["executed"] > 0 and step_delay > 0.0:
                    sleep_impl(step_delay)
                m_stats["executed"] += 1

                rec = runner.evaluate_model_on_task(
                    model_name,
                    cand,
                    seed=int(seed),
                    save_artifacts=True,
                    split="heldout",
                )
                if rec.api_error and any(
                    tok in (rec.error_message or "")
                    for tok in ("[Errno 8]", "nodename nor servname", "NameResolutionError")
                ):
                    _flush_raw()
                    raise RuntimeError(
                        f"Network/DNS error during live API run ({model_name} {cand.task_id} seed={seed}); "
                        "re-run with network access enabled."
                    )

                heldout_map[key] = rec
                if rec.api_error:
                    m_stats["api_error"] += 1
                    status_lbl = "API_ERROR"
                else:
                    m_stats["valid"] += 1
                    if rec.pass_at_1:
                        m_stats["passed"] += 1
                        status_lbl = "PASS"
                    else:
                        status_lbl = "FAIL"

                print(
                    f"[{model_name}] {cand.task_id} seed={seed}: {status_lbl}",
                    flush=True,
                )

                if (
                    stop_on_quota_exhausted
                    and rec.api_error
                    and "429" in (rec.error_message or "")
                    and "GenerateRequestsPerDay" in (rec.error_message or "")
                ):
                    quota_exhausted_msg = (
                        "429 RESOURCE_EXHAUSTED: daily free-tier quota already exhausted during held-out probe; "
                        "skipped remaining held-out runs without guessing."
                    )
                    print(
                        f"[{model_name}] Daily free-tier 429 quota exhausted; marking remaining held-out runs as api_error.",
                        flush=True,
                    )
            _flush_raw()

        summary[model_name] = m_stats

    all_records = calibration_records + [heldout_map[k] for k in sorted(heldout_map.keys())]
    raw_path.write_text(json.dumps([r.model_dump() for r in all_records], indent=2) + "\n", encoding="utf-8")

    validations: List[TaskValidationRecord] = []
    for d in sorted(cfg.verified_dir.iterdir()):
        vr_p = d / "validation_record.json"
        if d.is_dir() and vr_p.is_file():
            validations.append(TaskValidationRecord.model_validate(json.loads(vr_p.read_text(encoding="utf-8"))))

    ast_summary = ClickASTAnalyzer(cfg.target_repo).summary() if (cfg.target_repo / "src" / "click").is_dir() else {}
    BenchmarkReporter(cfg).generate_reports(candidates, validations, all_records, ast_summary)

    from build_static import build_static_bundle  # noqa: E402

    build_static_bundle(cfg.project_root)

    return {
        "seeds": list(seeds),
        "task_count": len(candidates),
        "models": summary,
    }


def main() -> int:
    load_dotenv(override=False)
    parser = argparse.ArgumentParser(description="Run held-out validation seeds (45-47) on frozen calibrated tiers.")
    parser.add_argument(
        "--models",
        nargs="+",
        default=list(DEFAULT_MODELS),
        help="Models to evaluate on held-out seeds",
    )
    parser.add_argument(
        "--seeds",
        nargs="+",
        type=int,
        default=list(HELDOUT_SEEDS_DEFAULT),
        help="Held-out attempt seeds (default: 45 46 47)",
    )
    parser.add_argument("--delay", type=float, default=0.75, help="Inter-request delay for non-rate-limited models")
    parser.add_argument("--rate-limited-delay", type=float, default=4.5, help="Delay for rate-limited models")
    parser.add_argument("--max-retries", type=int, default=2, help="Max 429/5xx retries per call")
    parser.add_argument("--retry-budget", type=float, default=60.0, help="Max retry sleep budget per call")
    parser.add_argument("--target-repo", type=Path, default=None, help="Git checkout path for pallets/click")
    parser.add_argument("--no-stop-on-quota", action="store_true", help="Keep trying all runs even after daily 429")
    parser.add_argument("--force", action="store_true", help="Re-run even existing valid held-out records")
    args = parser.parse_args()

    target_repo = args.target_repo or (ROOT / "target_repo")
    cfg = PipelineConfig(project_root=ROOT, target_repo=target_repo, seed=42)
    res = run_heldout_validation(
        cfg,
        models=tuple(args.models),
        seeds=tuple(args.seeds),
        delay_seconds=args.delay,
        rate_limited_delay_seconds=args.rate_limited_delay,
        stop_on_quota_exhausted=not args.no_stop_on_quota,
        max_retries=args.max_retries,
        retry_budget_seconds=args.retry_budget,
        force_rerun=args.force,
    )
    print(f"Held-out summary: {json.dumps(res, indent=2)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
