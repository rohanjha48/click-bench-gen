#!/usr/bin/env python3
"""Refresh task test patches, wide-scope mutant breakdowns, and live Harbor 3x oracle evidence."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from click_bench.config import (  # noqa: E402
    BehavioralArchetype,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
    load_task_candidate_from_harbor_dir,
)
from click_bench.mutator import (  # noqa: E402
    ASTCodeMutator,
    classify_survivor,
    expand_lines_to_enclosing_scope,
    extract_modified_lines_from_patch,
)
from click_bench.sandbox import (  # noqa: E402
    ThreeGateVerificationEngine,
    _apply_unified_diff_in_memory,
    resolve_target_commit,
    split_patch_by_file,
)
from click_bench.synthesizer import TaskSynthesizer, write_harbor_task_package  # noqa: E402
from click_bench.task_templates import synthesize_upgraded_task  # noqa: E402


def _extract_added_file(patch_text: str) -> str:
    return "\n".join(
        ln[1:] for ln in patch_text.splitlines() if ln.startswith("+") and not ln.startswith("+++")
    ) + "\n"


def compute_wide_scope_mutant_breakdown(
    cand: TaskCandidate,
    cfg: PipelineConfig,
    max_mutants: int = 40,
) -> Dict[str, Any]:
    """Run ASTCodeMutator across expanded enclosing scope across all target_files and classify every survivor."""
    target_files = cand.target_files or ["src/click/core.py"]
    by_file_patches = split_patch_by_file(cand.solution_patch)
    mutator = ASTCodeMutator(seed=42)

    orig_sources: Dict[str, str] = {}
    sol_sources: Dict[str, str] = {}
    per_file_mutants: List[Tuple[str, str, Dict[str, Any]]] = []
    per_file_cap = max(12, max_mutants // max(1, len(target_files)))

    for tf in target_files:
        orig_src = (cfg.target_repo / tf).read_text(encoding="utf-8")
        sol_src = _apply_unified_diff_in_memory(
            orig_src, by_file_patches.get(tf, cand.solution_patch), target_file=tf
        )
        orig_sources[tf] = orig_src
        sol_sources[tf] = sol_src
        raw_lines = extract_modified_lines_from_patch(cand.solution_patch, target_file=tf)
        scoped_lines = expand_lines_to_enclosing_scope(
            sol_src, raw_lines, target_symbols=cand.target_symbols
        )
        muts = mutator.generate_all_mutants(
            sol_src,
            filename=tf,
            max_mutants=per_file_cap,
            target_lines=scoped_lines,
            target_symbols=cand.target_symbols,
            expand_scope=True,
        )
        for m_item in muts:
            per_file_mutants.append((tf, sol_src, m_item))
    per_file_mutants = per_file_mutants[:max_mutants]

    with tempfile.TemporaryDirectory(prefix=f"mut_{cand.task_id}_") as tmp:
        wt = Path(tmp) / "repo"
        shutil.copytree(
            cfg.target_repo,
            wt,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".pytest_cache"),
        )
        src_dir = wt / "src"
        test_file = wt / cand.test_file_path
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text(_extract_added_file(cand.test_patch), encoding="utf-8")

        for tf, s_src in sol_sources.items():
            (wt / tf).write_text(s_src, encoding="utf-8")

        pytest_bin = Path(sys.executable).parent / "pytest"
        pytest_cmd = str(pytest_bin) if pytest_bin.exists() else sys.executable
        base_cmd = (
            [pytest_cmd]
            if pytest_cmd != sys.executable
            else [sys.executable, "-m", "pytest"]
        )
        import os
        py_env = os.environ.copy()
        py_env["PYTHONDONTWRITEBYTECODE"] = "1"
        res_base = subprocess.run(
            [*base_cmd, "-q", "-p", "no:cacheprovider", "-o", f"pythonpath={src_dir}", str(test_file)],
            capture_output=True,
            text=True,
            env=py_env,
            timeout=30,
        )
        if res_base.returncode != 0:
            raise RuntimeError(f"{cand.task_id} oracle failed before mutation:\n{res_base.stdout}\n{res_base.stderr}")

        entries: List[Dict[str, Any]] = []
        killed = 0
        equiv_survivors = 0
        test_gap_survivors = 0
        for idx, (tf, sol_src, mut) in enumerate(per_file_mutants, 1):
            (wt / tf).write_text(mut["mutated_code"], encoding="utf-8")
            rc = subprocess.run(
                [*base_cmd, "-q", "--tb=no", "-p", "no:cacheprovider", "-o", f"pythonpath={src_dir}", str(test_file)],
                capture_output=True,
                text=True,
                env=py_env,
                timeout=25,
            ).returncode
            (wt / tf).write_text(sol_src, encoding="utf-8")
            is_killed = rc != 0
            if is_killed:
                killed += 1
            entry: Dict[str, Any] = {
                "id": f"mutant_{idx:02d}",
                "file": tf,
                "strategy": mut["strategy"],
                "lineno": mut["lineno"],
                "desc": mut["description"],
                "killed": is_killed,
            }
            if not is_killed:
                cls_info = classify_survivor(mut, sol_src)
                entry["reason"] = cls_info["reason"]
                entry["survival_note"] = cls_info["survival_note"]
                if cls_info["reason"] == "equivalent_mutant":
                    equiv_survivors += 1
                else:
                    test_gap_survivors += 1
            entries.append(entry)

    total = len(entries)
    rate = round(killed / max(1, total), 4)
    return {
        "task_id": cand.task_id,
        "scope": "enclosing_function_and_compact_class",
        "total_mutants": total,
        "killed_mutants": killed,
        "survived_mutants": total - killed,
        "equivalent_survivors": equiv_survivors,
        "test_gap_survivors": test_gap_survivors,
        "kill_rate": rate,
        "kill_rate_pct": round(rate * 100.0, 1),
        "mutants": entries,
    }


def _sync_verified_and_candidate_tests(cfg: PipelineConfig, task_filter: set[str] | None) -> List[TaskCandidate]:
    """Regenerate upgraded test.patch cleanly without modifying verified solution.patch or stored seeds."""
    from click_bench.task_templates import VARIATION_MATRIX

    synth = TaskSynthesizer(cfg)
    cands: List[TaskCandidate] = []
    for idx, row in enumerate(VARIATION_MATRIX):
        tid = row["task_id"]
        ver_dir = cfg.verified_dir / tid
        arch = BehavioralArchetype(row["archetype"])
        tier = DifficultyTier(row["difficulty"])
        if ver_dir.is_dir() and (ver_dir / "task.toml").is_file():
            existing_cand = load_task_candidate_from_harbor_dir(ver_dir)
            preserved_seed = existing_cand.seed
            preserved_diff = existing_cand.difficulty
        else:
            preserved_seed = 42 + idx * 100
            preserved_diff = tier
        cand = synth.generate_task(tid, arch, tier, seed=preserved_seed)
        cand = cand.model_copy(update={"difficulty": preserved_diff})
        cands.append(cand)
        if task_filter and tid not in task_filter:
            continue
        existing_sol = ver_dir / "solution" / "solution.patch"
        if existing_sol.exists():
            disk_sol = existing_sol.read_text(encoding="utf-8")
            if disk_sol != cand.solution_patch:
                raise RuntimeError(f"Refusing to alter existing solution.patch on {tid}!")
        base_commit = resolve_target_commit(cfg.target_repo, cfg.pinned_commit)
        for dest in (cfg.candidates_dir / tid, ver_dir):
            write_harbor_task_package(dest, cand, base_commit)
    return [c for c in cands if not task_filter or c.task_id in task_filter]


def _copy_harbor_logs(harbor_gate_dir: Path, dst_run_dir: Path, ev_dir: Path, agent_label: str) -> None:
    if dst_run_dir.exists():
        shutil.rmtree(dst_run_dir, ignore_errors=True)
    if harbor_gate_dir.exists():
        shutil.copytree(harbor_gate_dir, dst_run_dir)
    reward_files = sorted(dst_run_dir.rglob("reward.txt"))
    stdout_files = sorted(dst_run_dir.rglob("test-stdout.txt"))
    if reward_files:
        raw_r = reward_files[-1].read_text(encoding="utf-8").strip() + "\n"
        (ev_dir / f"reward_{agent_label}.txt").write_text(raw_r, encoding="utf-8")
        (dst_run_dir.parent / f"reward_{agent_label}.txt").write_text(raw_r, encoding="utf-8")
    if stdout_files:
        raw_log = stdout_files[-1].read_text(encoding="utf-8")
        (ev_dir / f"{agent_label}_stdout.log").write_text(raw_log, encoding="utf-8")
        (dst_run_dir.parent / f"{agent_label}_stdout.log").write_text(raw_log, encoding="utf-8")


def process_one_task(
    cand: TaskCandidate,
    cfg: PipelineConfig,
    skip_docker: bool = False,
    oracle_repeats: int = 3,
) -> str:
    tid = cand.task_id
    artifacts_root = cfg.verified_dir.parent
    ev_dir = artifacts_root / "evidence" / tid
    ev_dir.mkdir(parents=True, exist_ok=True)
    harbor_dir = artifacts_root / "harbor_runs" / tid
    harbor_dir.mkdir(parents=True, exist_ok=True)

    mb = compute_wide_scope_mutant_breakdown(cand, cfg, max_mutants=40)
    assert mb["kill_rate"] >= 0.85, f"{tid} kill_rate {mb['kill_rate']} < 0.85"
    (ev_dir / "mutant_breakdown.json").write_text(json.dumps(mb, indent=2), encoding="utf-8")

    if skip_docker:
        for vr_dir in (cfg.verified_dir / tid, cfg.candidates_dir / tid):
            vr_file = vr_dir / "validation_record.json"
            if vr_file.is_file():
                vr = json.loads(vr_file.read_text(encoding="utf-8"))
                vr.setdefault("gate_3", {}).setdefault("details", {}).update({
                    "total_mutants": mb["total_mutants"],
                    "killed_mutants": mb["killed_mutants"],
                    "survived_mutants": mb["survived_mutants"],
                    "kill_rate": mb["kill_rate"],
                    "kill_rate_pct": mb["kill_rate_pct"],
                })
                vr["gate_3_mutation_kill"] = {
                    "passed": True,
                    "mutant_tests_failed": True,
                    "mutants_total": mb["total_mutants"],
                    "mutants_killed": mb["killed_mutants"],
                    "kill_rate": round(mb["kill_rate"], 2),
                }
                vr_file.write_text(json.dumps(vr, indent=2), encoding="utf-8")
        return f"{tid}: muts {mb['killed_mutants']}/{mb['total_mutants']} ({mb['kill_rate_pct']}%) [skip_docker]"

    engine = ThreeGateVerificationEngine(cfg)
    rec = engine.verify_candidate(cand, promote=False, oracle_repeats=oracle_repeats)
    if not rec.passed_all_gates:
        raise RuntimeError(f"Harbor Docker gates failed for {tid}: {rec.failure_reason}")
    assert rec.gate1_nop_reward == 0.0, f"{tid} nop reward={rec.gate1_nop_reward}"
    assert rec.gate2_oracle_reward == 1.0, f"{tid} oracle reward={rec.gate2_oracle_reward}"
    assert len(rec.oracle_runs) == oracle_repeats and all(r["passed"] for r in rec.oracle_runs)

    out_root = cfg.worktrees_dir / f"harbor_runs_{tid}"
    _copy_harbor_logs(out_root / "gate1", harbor_dir / "nop", ev_dir, "nop")
    _copy_harbor_logs(out_root / "gate2", harbor_dir / "oracle", ev_dir, "oracle")

    if rec.mutant_diff:
        diff_lines = rec.mutant_diff.splitlines()
        if len(diff_lines) > 40:
            diff_lines = diff_lines[:39] + ["... (truncated <=40 lines for verification badge)"]
        mut_txt = "\n".join(diff_lines) + "\n"
        (ev_dir / "mutant.patch").write_text(mut_txt, encoding="utf-8")
        (cfg.verified_dir / tid / "mutant.patch").write_text(mut_txt, encoding="utf-8")

    # Sync validation_record.json with exact wide-scope mutant breakdown & 3x oracle runs
    rec_dict = json.loads(rec.model_dump_json(indent=2))
    rec_dict["gate_3"]["details"].update({
        "total_mutants": mb["total_mutants"],
        "killed_mutants": mb["killed_mutants"],
        "survived_mutants": mb["survived_mutants"],
        "kill_rate": mb["kill_rate"],
        "kill_rate_pct": mb["kill_rate_pct"],
    })
    rec_dict["gate_3_mutation_kill"] = {
        "passed": True,
        "mutant_tests_failed": True,
        "mutants_total": mb["total_mutants"],
        "mutants_killed": mb["killed_mutants"],
        "kill_rate": round(mb["kill_rate"], 2),
    }
    rec_text = json.dumps(rec_dict, indent=2)
    for dest_dir in (cfg.candidates_dir / tid, cfg.verified_dir / tid, ev_dir):
        (dest_dir / "validation_record.json").write_text(rec_text, encoding="utf-8")

    return (
        f"{tid}: nop={rec.gate1_nop_reward}, oracle_3x={[r['reward'] for r in rec.oracle_runs]}, "
        f"mut_oracle={rec.gate3_mutated_oracle_reward} | "
        f"muts {mb['killed_mutants']}/{mb['total_mutants']} ({mb['kill_rate_pct']}%)"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh tests, wide-scope mutants, and live Harbor 3x oracle evidence.")
    parser.add_argument("--tasks", nargs="*", default=None, help="Optional task IDs (e.g. task_001 task_002).")
    parser.add_argument("--skip-docker", action="store_true", help="Skip Harbor Docker runs and refresh mutant breakdowns only.")
    parser.add_argument("--jobs", type=int, default=2, help="Concurrent task workers (default: 2).")
    parser.add_argument("--oracle-repeats", type=int, default=3, help="Oracle repeatability runs per task (default: 3).")
    args = parser.parse_args()

    cfg = PipelineConfig(project_root=ROOT, target_repo=ROOT / "target_repo", seed=42)
    task_filter = set(args.tasks) if args.tasks else None
    cands = _sync_verified_and_candidate_tests(cfg, task_filter)

    results: List[str] = []
    if args.jobs <= 1 or len(cands) <= 1:
        for c in cands:
            line = process_one_task(c, cfg, skip_docker=args.skip_docker, oracle_repeats=args.oracle_repeats)
            print(line, flush=True)
            results.append(line)
    else:
        with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            futs = {
                pool.submit(process_one_task, c, cfg, args.skip_docker, args.oracle_repeats): c.task_id
                for c in cands
            }
            for fut in as_completed(futs):
                line = fut.result()
                print(line, flush=True)
                results.append(line)

    print(f"Completed refresh for {len(results)} tasks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
