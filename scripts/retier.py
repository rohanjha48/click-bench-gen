#!/usr/bin/env python3
"""Deterministically re-tier task difficulty from measured pooled model pass rates."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
import tomllib
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from click_bench.ast_analyzer import ClickASTAnalyzer  # noqa: E402
from click_bench.config import (  # noqa: E402
    BenchmarkRecord,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
    TaskValidationRecord,
    load_task_candidate_from_harbor_dir,
)
from click_bench.reporter import BenchmarkReporter  # noqa: E402

EASY_MIN = 0.9
HARD_MAX = 0.1
MIN_MODEL_VALID_RUNS = 2
MIN_POOLED_VALID_RUNS = 2
DIFFICULTY_RULE = (
    "mean pass rate over valid (non-api_error) runs pooled across models with >= 2 valid runs: "
    ">= 0.9 -> tier_1_easy; <= 0.1 -> tier_3_hard; else -> tier_2_medium; "
    "< 2 pooled runs retains old tier as provisional"
)


def compute_retier_plan(
    verified_dir: Path,
    raw_records: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Compute deterministic per-task tier assignments from pooled calibration-split model pass rates."""
    valid_by_task_model: Dict[str, Dict[str, List[bool]]] = defaultdict(lambda: defaultdict(list))
    for r in raw_records:
        split_val = str(r.get("split") or ("heldout" if int(r.get("attempt_seed", 42) or 42) >= 45 else "calibration"))
        if split_val != "calibration":
            continue
        is_err = bool(r.get("api_error", False)) or str(r.get("failure_category") or "") == "api_error"
        if is_err:
            continue
        tid = str(r.get("task_id") or "")
        model = str(r.get("model_name") or "")
        if tid and model:
            valid_by_task_model[tid][model].append(bool(r.get("pass_at_1", False)))

    plan: List[Dict[str, Any]] = []
    task_dirs = sorted([d for d in verified_dir.iterdir() if d.is_dir() and (d / "task.toml").is_file()], key=lambda p: p.name)
    for tdir in task_dirs:
        tid = tdir.name
        meta = tomllib.loads((tdir / "task.toml").read_text(encoding="utf-8")).get("metadata", {})
        old_tier = str(meta.get("difficulty") or "tier_2_medium")

        m_map = valid_by_task_model.get(tid, {})
        pooled: List[bool] = []
        model_counts: Dict[str, str] = {}
        for m_name in sorted(m_map):
            outcomes = m_map[m_name]
            model_counts[m_name] = f"{sum(1 for x in outcomes if x)}/{len(outcomes)}"
            if len(outcomes) >= MIN_MODEL_VALID_RUNS:
                pooled.extend(outcomes)

        pooled_n = len(pooled)
        if pooled_n < MIN_POOLED_VALID_RUNS:
            new_tier = old_tier
            provisional = True
            pooled_rate: Optional[float] = None
        else:
            pooled_rate = round(sum(1.0 for x in pooled if x) / pooled_n, 4)
            provisional = False
            if pooled_rate >= EASY_MIN:
                new_tier = DifficultyTier.TIER_1_EASY.value
            elif pooled_rate <= HARD_MAX:
                new_tier = DifficultyTier.TIER_3_HARD.value
            else:
                new_tier = DifficultyTier.TIER_2_MEDIUM.value

        plan.append(
            {
                "task_id": tid,
                "old_tier": old_tier,
                "new_tier": new_tier,
                "provisional": provisional,
                "pooled_valid_runs": pooled_n,
                "pooled_pass_rate": pooled_rate,
                "model_counts": model_counts,
            }
        )
    return plan


def _update_task_toml_text(raw_text: str, entry: Dict[str, Any]) -> str:
    """Update [metadata] tier & rule fields inside task.toml deterministically without breaking other sections."""
    lines = raw_text.splitlines()
    out: List[str] = []
    in_meta = False

    managed_keys = {
        "difficulty",
        "empirical_difficulty",
        "provisional",
        "pooled_valid_runs",
        "pooled_pass_rate",
        "difficulty_rule",
        "difficulty_thresholds",
    }

    def _emit_rule_lines(target_list: List[str]) -> None:
        target_list.append(f'empirical_difficulty = {json.dumps(entry["new_tier"])}')
        target_list.append(f'provisional = {"true" if entry["provisional"] else "false"}')
        target_list.append(f'pooled_valid_runs = {int(entry["pooled_valid_runs"])}')
        if entry["pooled_pass_rate"] is not None:
            target_list.append(f'pooled_pass_rate = {float(entry["pooled_pass_rate"]):.4f}')
        target_list.append(f"difficulty_rule = {json.dumps(DIFFICULTY_RULE)}")
        target_list.append(
            "difficulty_thresholds = { "
            f"easy_min = {EASY_MIN}, hard_max = {HARD_MAX}, "
            f"min_model_valid_runs = {MIN_MODEL_VALID_RUNS}, "
            f"min_pooled_valid_runs = {MIN_POOLED_VALID_RUNS} }}"
        )

    inserted_extra = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_meta and not inserted_extra:
                _emit_rule_lines(out)
                inserted_extra = True
            in_meta = stripped == "[metadata]"
            out.append(line)
            continue

        if in_meta:
            m_key = re.match(r"^([A-Za-z0-9_]+)\s*=", stripped)
            if m_key:
                k_name = m_key.group(1)
                if k_name == "difficulty":
                    out.append(f'difficulty = {json.dumps(entry["new_tier"])}')
                    if not inserted_extra:
                        _emit_rule_lines(out)
                        inserted_extra = True
                    continue
                if k_name in managed_keys:
                    continue
        out.append(line)

    if in_meta and not inserted_extra:
        _emit_rule_lines(out)

    rendered = "\n".join(out) + "\n"
    parsed = tomllib.loads(rendered)
    meta = parsed.get("metadata", {})
    assert meta.get("difficulty") == entry["new_tier"]
    assert bool(meta.get("provisional")) is bool(entry["provisional"])
    return rendered


def apply_retier(
    cfg: PipelineConfig,
    rebuild_static: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, int]]]:
    """Run deterministic re-tiering across task.toml, validation records, raw logs, reports, and public/."""
    raw_path = cfg.reports_dir / "benchmark_raw.json"
    if not raw_path.is_file():
        raise FileNotFoundError(f"Missing {raw_path}")

    raw_rows = json.loads(raw_path.read_text(encoding="utf-8"))
    plan = compute_retier_plan(cfg.verified_dir, raw_rows)
    tier_by_task = {item["task_id"]: item for item in plan}

    before_counts: Dict[str, int] = defaultdict(int)
    after_counts: Dict[str, int] = defaultdict(int)
    for item in plan:
        before_counts[item["old_tier"]] += 1
        after_counts[item["new_tier"]] += 1

    # 1. Update verified, candidate, and evidence task.toml + validation_record.json
    ev_root = cfg.verified_dir.parent / "evidence"
    for item in plan:
        tid = item["task_id"]
        for task_dir in (cfg.verified_dir / tid, cfg.candidates_dir / tid):
            toml_p = task_dir / "task.toml"
            if toml_p.is_file():
                updated_toml = _update_task_toml_text(toml_p.read_text(encoding="utf-8"), item)
                toml_p.write_text(updated_toml, encoding="utf-8")

        for vr_dir in (cfg.verified_dir / tid, cfg.candidates_dir / tid, ev_root / tid):
            vr_p = vr_dir / "validation_record.json"
            if vr_p.is_file():
                vr_obj = json.loads(vr_p.read_text(encoding="utf-8"))
                vr_obj["difficulty"] = item["new_tier"]
                vr_obj["provisional"] = item["provisional"]
                vr_p.write_text(json.dumps(vr_obj, indent=2) + "\n", encoding="utf-8")

    # 2. Update benchmark_raw.json and per-run result.json difficulty labels deterministically
    updated_records: List[BenchmarkRecord] = []
    for row in raw_rows:
        tid = str(row.get("task_id") or "")
        if tid in tier_by_task:
            row["difficulty"] = tier_by_task[tid]["new_tier"]
        updated_records.append(BenchmarkRecord.model_validate(row))
    raw_path.write_text(json.dumps([r.model_dump() for r in updated_records], indent=2) + "\n", encoding="utf-8")

    bench_runs_root = cfg.project_root / "artifacts" / "benchmark_runs"
    if bench_runs_root.is_dir():
        for res_file in sorted(bench_runs_root.rglob("result.json")):
            if "failed_attempts" in res_file.parts:
                continue
            res_obj = json.loads(res_file.read_text(encoding="utf-8"))
            tid = str(res_obj.get("task_id") or "")
            if tid in tier_by_task:
                res_obj["difficulty"] = tier_by_task[tid]["new_tier"]
                res_file.write_text(json.dumps(res_obj, indent=2) + "\n", encoding="utf-8")

    # 3. Regenerate metrics.json, benchmark_report.{md,html}, and public/ bundle
    candidates: List[TaskCandidate] = [
        load_task_candidate_from_harbor_dir(d)
        for d in sorted(cfg.verified_dir.iterdir(), key=lambda p: p.name)
        if d.is_dir() and (d / "task.toml").is_file()
    ]
    validations: List[TaskValidationRecord] = []
    for d in sorted(cfg.verified_dir.iterdir(), key=lambda p: p.name):
        vr_p = d / "validation_record.json"
        if d.is_dir() and vr_p.is_file():
            validations.append(TaskValidationRecord.model_validate(json.loads(vr_p.read_text(encoding="utf-8"))))

    ast_summary = ClickASTAnalyzer(cfg.target_repo).summary() if (cfg.target_repo / "src" / "click").is_dir() else {}
    BenchmarkReporter(cfg).generate_reports(candidates, validations, updated_records, ast_summary)

    if rebuild_static:
        # pyrefly: ignore[missing-import]
        from build_static import build_static_bundle  # noqa: E402

        build_static_bundle(cfg.project_root)

    return plan, {"before": dict(sorted(before_counts.items())), "after": dict(sorted(after_counts.items()))}


def print_before_after_table(plan: List[Dict[str, Any]], dist: Dict[str, Dict[str, int]]) -> None:
    """Print deterministic before/after re-tiering summary table."""
    print("| Task ID | Old Tier | Pooled Valid Runs | Pooled Pass Rate | New Tier | Provisional | Per-Model Pass |")
    print("|---|---|---|---|---|---|---|")
    for item in plan:
        rate_str = f"{item['pooled_pass_rate']:.4f}" if item["pooled_pass_rate"] is not None else "n/a"
        models_str = ", ".join(f"{k.split(':', 1)[-1]}={v}" for k, v in sorted(item["model_counts"].items()))
        changed = " *" if item["old_tier"] != item["new_tier"] else ""
        print(
            f"| {item['task_id']} | {item['old_tier']} | {item['pooled_valid_runs']} | "
            f"{rate_str} | {item['new_tier']}{changed} | {item['provisional']} | {models_str} |"
        )
    print()
    print(f"Before distribution: {dist['before']}")
    print(f"After distribution:  {dist['after']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Re-tier task difficulty from measured pooled model pass rates.")
    parser.add_argument("--no-build-static", action="store_true", help="Skip rebuilding public/ bundle.")
    args = parser.parse_args()

    cfg = PipelineConfig(project_root=ROOT, target_repo=ROOT / "target_repo", seed=42)
    plan, dist = apply_retier(cfg, rebuild_static=not args.no_build_static)
    print_before_after_table(plan, dist)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
