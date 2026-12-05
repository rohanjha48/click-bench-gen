#!/usr/bin/env python3
"""Re-run only api_error runs for a rate-limited model, preserving valid runs and failed raw logs."""

from __future__ import annotations

import argparse
import json
import shutil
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


def _archive_failed_attempt(run_dir: Path) -> Optional[Path]:
    """Preserve existing prompt/raw_output/result artifacts before a retry overwrites run_dir."""
    files_to_save = [name for name in ("prompt.txt", "raw_output.txt", "result.json") if (run_dir / name).is_file()]
    if not files_to_save:
        return None
    attempts_root = run_dir / "failed_attempts"
    attempts_root.mkdir(parents=True, exist_ok=True)
    idx = 1
    while (attempts_root / f"attempt_{idx}").exists():
        idx += 1
    dest_dir = attempts_root / f"attempt_{idx}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for name in files_to_save:
        shutil.copy2(run_dir / name, dest_dir / name)
    return dest_dir



def rerun_failed_runs(
    cfg: PipelineConfig,
    model_name: str = "gemini:gemini-3.5-flash",
    delay_seconds: float = 4.5,
    max_retries: Optional[int] = None,
    retry_budget_seconds: Optional[float] = None,
    sleep_fn: Any = None,
    runner_cls: Any = BenchmarkRunner,
    stop_on_quota_exhausted: bool = False,
) -> Dict[str, int]:
    """Re-run only records with api_error=True for model_name, preserving valid runs and failed raw logs."""
    raw_path = cfg.reports_dir / "benchmark_raw.json"
    if not raw_path.is_file():
        raise FileNotFoundError(f"Missing {raw_path}")

    raw_rows = json.loads(raw_path.read_text(encoding="utf-8"))
    # Normalize existing calibration runs to carry explicit split="calibration" if missing
    records: List[BenchmarkRecord] = []
    for item in raw_rows:
        if "split" not in item or not item.get("split"):
            item["split"] = "heldout" if int(item.get("attempt_seed", 42) or 42) >= 45 else "calibration"
        records.append(BenchmarkRecord.model_validate(item))

    if max_retries is not None:
        cfg = cfg.model_copy(update={"provider_max_retries": max(0, int(max_retries))})
    if retry_budget_seconds is not None:
        cfg = cfg.model_copy(update={"provider_retry_budget_seconds": max(0.0, float(retry_budget_seconds))})

    candidates = {
        c.task_id: c
        for c in (
            load_task_candidate_from_harbor_dir(d)
            for d in sorted(cfg.verified_dir.iterdir())
            if d.is_dir() and (d / "task.toml").exists()
        )
    }

    sleep_impl = sleep_fn or time.sleep
    runner = runner_cls(
        cfg,
        inter_request_delay_seconds=delay_seconds,
        rate_limited_delay_seconds=delay_seconds,
        rate_limited_max_concurrency=1,
        sleep_fn=sleep_impl,
    )
    slug = model_name.replace(":", "_").replace("/", "_")

    attempted = 0
    recovered = 0
    still_error = 0

    for idx, rec in enumerate(records):
        if rec.model_name != model_name or not rec.api_error:
            continue
        if rec.split != "calibration":
            continue
        cand = candidates.get(rec.task_id)
        if cand is None:
            continue

        if attempted > 0 and delay_seconds > 0.0:
            sleep_impl(delay_seconds)
        attempted += 1

        run_dir = cfg.project_root / "artifacts" / "benchmark_runs" / slug / rec.task_id / f"seed_{rec.attempt_seed}"
        prompt_file = run_dir / "prompt.txt"
        saved_prompt = prompt_file.read_text(encoding="utf-8") if prompt_file.is_file() else None
        archived_dir = _archive_failed_attempt(run_dir)

        new_rec = runner.evaluate_model_on_task(
            model_name,
            cand,
            seed=rec.attempt_seed,
            save_artifacts=True,
            prompt_override=saved_prompt,
            split="calibration",
        )
        if new_rec.api_error and any(tok in (new_rec.error_message or "") for tok in ("[Errno 8]", "nodename nor servname", "NameResolutionError")):
            if archived_dir and archived_dir.is_dir():
                for saved_file in archived_dir.iterdir():
                    shutil.copy2(saved_file, run_dir / saved_file.name)
                shutil.rmtree(archived_dir, ignore_errors=True)
            raise RuntimeError(
                f"Network/DNS error during live API rerun ({new_rec.task_id} seed={rec.attempt_seed}); "
                "re-run with network access enabled instead of overwriting existing 429 logs."
            )
        records[idx] = new_rec
        if new_rec.api_error:
            still_error += 1
        else:
            recovered += 1
        print(
            f"[{attempted}] {rec.task_id} seed={rec.attempt_seed}: "
            f"{'API_ERROR' if new_rec.api_error else ('PASS' if new_rec.pass_at_1 else 'FAIL')}",
            flush=True,
        )
        if (
            stop_on_quota_exhausted
            and new_rec.api_error
            and "429" in (new_rec.error_message or "")
            and "GenerateRequestsPerDay" in (new_rec.error_message or "")
        ):
            print("Daily free-tier 429 quota still exhausted; stopping further retries and keeping remaining api_error records.", flush=True)
            break

    # Ensure every existing calibration per-run result.json on disk carries split="calibration"
    bench_runs_root = cfg.project_root / "artifacts" / "benchmark_runs"
    if bench_runs_root.is_dir():
        for res_file in sorted(bench_runs_root.rglob("result.json")):
            if "failed_attempts" in res_file.parts:
                continue
            res_obj = json.loads(res_file.read_text(encoding="utf-8"))
            if "split" not in res_obj or not res_obj.get("split"):
                res_obj["split"] = "heldout" if int(res_obj.get("attempt_seed", 42) or 42) >= 45 else "calibration"
                res_file.write_text(json.dumps(res_obj, indent=2) + "\n", encoding="utf-8")

    raw_path.write_text(json.dumps([r.model_dump() for r in records], indent=2) + "\n", encoding="utf-8")

    # Regenerate metrics.json, benchmark_report.{md,html}, and public/ bundle
    cand_list = list(candidates.values())
    validations: List[TaskValidationRecord] = []
    for d in sorted(cfg.verified_dir.iterdir()):
        vr_p = d / "validation_record.json"
        if d.is_dir() and vr_p.is_file():
            validations.append(TaskValidationRecord.model_validate(json.loads(vr_p.read_text(encoding="utf-8"))))

    ast_summary = ClickASTAnalyzer(cfg.target_repo).summary() if (cfg.target_repo / "src" / "click").is_dir() else {}
    BenchmarkReporter(cfg).generate_reports(cand_list, validations, records, ast_summary)

    from build_static import build_static_bundle  # noqa: E402

    build_static_bundle(cfg.project_root)

    return {
        "attempted": attempted,
        "recovered": recovered,
        "still_api_error": still_error,
    }


def main() -> int:
    load_dotenv(override=False)
    parser = argparse.ArgumentParser(description="Re-run only api_error benchmark entries for a rate-limited model.")
    parser.add_argument("--model", default="gemini:gemini-3.5-flash", help="Target model name in benchmark_raw.json")
    parser.add_argument("--delay", type=float, default=4.5, help="Inter-request delay in seconds (sequential concurrency=1)")
    parser.add_argument("--max-retries", type=int, default=None, help="Override max retries per call")
    parser.add_argument("--retry-budget", type=float, default=None, help="Override per-call retry sleep budget (seconds)")
    parser.add_argument("--target-repo", type=Path, default=None, help="Optional git checkout path for pallets/click")
    parser.add_argument("--stop-on-quota", action="store_true", help="Stop immediately if daily 429 quota persists")
    args = parser.parse_args()

    target_repo = args.target_repo or (ROOT / "target_repo")
    cfg = PipelineConfig(project_root=ROOT, target_repo=target_repo, seed=42)
    summary = rerun_failed_runs(
        cfg,
        model_name=args.model,
        delay_seconds=args.delay,
        max_retries=args.max_retries,
        retry_budget_seconds=args.retry_budget,
        stop_on_quota_exhausted=args.stop_on_quota,
    )
    print(f"Summary for {args.model}: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
