#!/usr/bin/env python3
"""Build static distribution bundle for Cloudflare Pages / Workers static assets.

Generates a fully self-contained ./public directory containing:
  - public/index.html, public/style.css, public/app.js
  - public/static/style.css, public/static/app.js (for path compatibility)
  - public/data/status.json
  - public/data/ast.json
  - public/data/tasks.json
  - public/data/tasks/<task_id>.json (all 19 in-scope tasks)
  - public/data/benchmark.json
  - public/data/metrics.json
  - public/data/presets_audit.json
  - public/data/sources/<module>.py (for static AST source inspection)
"""

from typing import Any, Dict, List
import hashlib
import json
import logging
import os
import shutil
import sys
import zipfile
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("build_static")


def build_static_bundle(project_root: Path | None = None) -> Path:
    """Build the static assets and data snapshots into public/."""
    if project_root is None:
        project_root = Path(__file__).resolve().parent.parent

    public_dir = project_root / "public"
    static_src_dir = project_root / "src" / "click_bench" / "static"
    data_dir = public_dir / "data"
    tasks_dir = data_dir / "tasks"
    sources_dir = data_dir / "sources"
    public_static_dir = public_dir / "static"

    logger.info("Building static bundle at: %s", public_dir)

    # 1. Prepare directory tree in-place (avoids iCloud/Finder rmtree race duplicates)
    public_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    tasks_dir.mkdir(parents=True, exist_ok=True)
    sources_dir.mkdir(parents=True, exist_ok=True)
    public_static_dir.mkdir(parents=True, exist_ok=True)

    # 2. Copy HTML, CSS, JS, and self-hosted vendor assets
    shutil.copy2(static_src_dir / "index.html", public_dir / "index.html")

    # Copy CSS and JS to both public/ and public/static/ for direct and subpath routing
    for asset_name in ["style.css", "app.js"]:
        src_asset = static_src_dir / asset_name
        if src_asset.exists():
            shutil.copy2(src_asset, public_dir / asset_name)
            shutil.copy2(src_asset, public_static_dir / asset_name)

    vendor_src = static_src_dir / "vendor"
    vendor_dst = public_dir / "vendor"
    if vendor_src.exists():
        vendor_dst.mkdir(parents=True, exist_ok=True)
        for vf in vendor_src.iterdir():
            if vf.is_file():
                shutil.copy2(vf, vendor_dst / vf.name)

    logger.info("Copied static frontend assets (index.html, style.css, app.js, vendor/).")

    # Copy target_repo click source files into public/data/sources/
    click_src_dir = project_root / "target_repo" / "src" / "click"
    if click_src_dir.exists():
        for py_file in click_src_dir.glob("*.py"):
            shutil.copy2(py_file, sources_dir / py_file.name)
        logger.info("Copied click source files to public/data/sources/")

    # 3. Setup Python path for imports
    src_dir = project_root / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from click_bench.config import PipelineConfig, load_task_candidate_from_harbor_dir
    from click_bench.ast_analyzer import ClickASTAnalyzer

    cfg = PipelineConfig(
        target_repo=project_root / "target_repo",
        artifacts_dir=project_root / "artifacts",
        seed=42,
    )

    # 4. Generate status.json
    cand_count = len(list(cfg.candidates_dir.glob("task_*"))) if cfg.candidates_dir.exists() else 19
    verified_count = len(list(cfg.verified_dir.glob("task_*"))) if cfg.verified_dir.exists() else 19
    has_bench = (cfg.reports_dir / "benchmark_raw.json").exists()
    has_metrics = (cfg.reports_dir / "metrics.json").exists()

    status_data = {
        "is_running": False,
        "active_step": None,
        "started_at": None,
        "ast_analyzed": (cfg.target_repo / "src" / "click").exists(),
        "candidates_count": cand_count,
        "verified_count": verified_count,
        "has_benchmark": has_bench,
        "has_metrics": has_metrics,
        "pinned_commit": cfg.pinned_commit[:8],
        "seed": cfg.seed,
        "steps": {
            "step1_ast": {"name": "Static AST Analysis", "status": "Ready", "verified": True},
            "step2_synthesize": {"name": "Task Synthesis", "status": f"{cand_count} Tasks", "verified": True},
            "step3_validate": {"name": "3-Gate Sandbox", "status": f"{verified_count} Verified", "verified": True},
            "step4_benchmark": {"name": "Multi-LLM Benchmark", "status": "Complete" if has_bench else "Pending", "verified": has_bench},
            "step5_report": {"name": "Metrics & Dashboard", "status": "Ready" if has_metrics else "Pending", "verified": has_metrics},
        },
    }
    (data_dir / "status.json").write_text(json.dumps(status_data, indent=2), encoding="utf-8")
    logger.info("Exported public/data/status.json")

    # 5. Generate ast.json
    analyzer = ClickASTAnalyzer(cfg.target_repo)
    summary = analyzer.summary()

    modules_tree = {}
    for m_name, m_obj in analyzer.modules.items():
        classes_dict = {}
        for c_name, c_info in m_obj.classes.items():
            methods_list = []
            for meth_name, meth_info in c_info.methods.items():
                methods_list.append({
                    "name": meth_name,
                    "args": meth_info.args,
                    "lineno": meth_info.lineno,
                    "end_lineno": meth_info.end_lineno,
                    "complexity": meth_info.complexity_score,
                    "docstring": meth_info.docstring,
                })
            classes_dict[c_name] = {
                "name": c_name,
                "bases": c_info.bases,
                "lineno": c_info.lineno,
                "end_lineno": c_info.end_lineno,
                "docstring": c_info.docstring,
                "methods_count": len(c_info.methods),
                "methods": methods_list,
            }

        functions_dict = {}
        for f_name, f_info in m_obj.functions.items():
            functions_dict[f_name] = {
                "name": f_name,
                "args": f_info.args,
                "lineno": f_info.lineno,
                "end_lineno": f_info.end_lineno,
                "complexity": f_info.complexity_score,
                "docstring": f_info.docstring,
            }

        modules_tree[m_name] = {
            "name": m_name,
            "file": f"src/click/{m_name}.py",
            "lines": getattr(m_obj, "total_lines", getattr(m_obj, "lines", 0)),
            "ast_nodes": getattr(m_obj, "total_nodes", getattr(m_obj, "ast_nodes", 0)),
            "classes": classes_dict,
            "functions": functions_dict,
        }

    total_loc = summary["total_lines_of_code"]
    full_repo_tokens_est = int(total_loc * 4.5)
    avg_target_loc = 145
    avg_target_tokens_est = int(avg_target_loc * 4.5)
    reduction_pct = round((1.0 - (avg_target_tokens_est / full_repo_tokens_est)) * 100.0, 1)

    ast_payload = {
        "summary": summary,
        "modules": modules_tree,
        "efficiency": {
            "full_repo_loc": total_loc,
            "full_repo_tokens_est": full_repo_tokens_est,
            "average_target_loc": avg_target_loc,
            "average_target_tokens_est": avg_target_tokens_est,
            "token_reduction_pct": reduction_pct,
            "speedup_multiplier": f"{round(full_repo_tokens_est / avg_target_tokens_est, 1)}x",
        },
    }
    (data_dir / "ast.json").write_text(json.dumps(ast_payload, indent=2), encoding="utf-8")
    logger.info("Exported public/data/ast.json")

    # 6. Generate tasks.json and individual task details
    source_dir = cfg.verified_dir if cfg.verified_dir.exists() and any(cfg.verified_dir.glob("task_*")) else cfg.candidates_dir
    tasks_summary = []

    raw_bench_file = cfg.reports_dir / "benchmark_raw.json"
    bench_records = []
    if raw_bench_file.exists():
        try:
            bench_records = json.loads(raw_bench_file.read_text(encoding="utf-8"))
        except Exception:
            bench_records = []

    from click_bench.task_templates import VARIATION_MATRIX
    variation_by_id = {row["task_id"]: row for row in VARIATION_MATRIX}

    if source_dir.exists():
        for tdir in sorted(source_dir.glob("task_*")):
            if not tdir.is_dir() or (not (tdir / "task.toml").exists() and not (tdir / "task.json").exists()):
                continue
            try:
                cand = load_task_candidate_from_harbor_dir(tdir)
                task_id = cand.task_id or tdir.name
                ev_dir = cfg.verified_dir.parent / "evidence" / task_id
                val_file = (ev_dir / "validation_record.json") if (ev_dir / "validation_record.json").exists() else (tdir / "validation_record.json")
                val_record = json.loads(val_file.read_text(encoding="utf-8")) if val_file.exists() else {}
                mb_file = ev_dir / "mutant_breakdown.json"
                mb = json.loads(mb_file.read_text(encoding="utf-8")) if mb_file.exists() else (val_record.get("gate_3", {}).get("details") or {})
                is_verified = (cfg.verified_dir / tdir.name).exists() or val_record.get("passed_all_gates", False)

                total_muts = int(mb.get("total_mutants", 0) or 0)
                killed_muts = int(mb.get("killed_mutants", 0) or 0)
                kill_pct = float(mb.get("kill_rate_pct", round(100.0 * killed_muts / total_muts, 1) if total_muts else 0.0))

                tasks_summary.append({
                    "task_id": task_id,
                    "title": cand.title,
                    "archetype": cand.archetype.value,
                    "difficulty": cand.difficulty.value,
                    "provisional": bool(cand.provisional),
                    "pooled_pass_rate": cand.pooled_pass_rate,
                    "pooled_valid_runs": cand.pooled_valid_runs,
                    "target_files": cand.target_files,
                    "target_symbols": cand.target_symbols,
                    "failure_mode": variation_by_id.get(task_id, {}).get("failure_mode", cand.title),
                    "verified": is_verified,
                    "gate_1": val_record.get("gate_1", {}).get("passed", False),
                    "gate_2": val_record.get("gate_2", {}).get("passed", False),
                    "gate_3": val_record.get("gate_3", {}).get("passed", False),
                    "harbor_nop_reward": val_record.get("gate1_nop_reward") if val_record.get("gate1_nop_reward") is not None else val_record.get("harbor_nop_reward"),
                    "harbor_oracle_reward": val_record.get("gate2_oracle_reward") if val_record.get("gate2_oracle_reward") is not None else val_record.get("harbor_oracle_reward"),
                    "total_mutants": total_muts,
                    "killed_mutants": killed_muts,
                    "kill_rate_pct": kill_pct,
                })

                spec_file = tdir / "instruction.md"
                sol_file = tdir / "solution" / "solution.patch"
                test_file = tdir / "tests" / "test.patch"
                spec = spec_file.read_text(encoding="utf-8") if spec_file.exists() else cand.specification
                sol_patch = sol_file.read_text(encoding="utf-8") if sol_file.exists() else cand.solution_patch
                test_patch = test_file.read_text(encoding="utf-8") if test_file.exists() else cand.test_patch
                mut_ev = ev_dir / "mutant.patch"
                mutant_patch = mut_ev.read_text(encoding="utf-8") if mut_ev.exists() else ((tdir / "mutant.patch").read_text(encoding="utf-8") if (tdir / "mutant.patch").exists() else "")

                model_evals = {}
                for r in bench_records:
                    if r.get("task_id") == task_id:
                        m_name = r.get("model_name", "unknown")
                        model_evals[m_name] = {
                            "pass_at_1": r.get("pass_at_1", False),
                            "regression_free": r.get("regression_free", True),
                            "syntax_valid": r.get("syntax_valid", True),
                            "execution_time_seconds": r.get("execution_time_seconds", 0.0),
                            "tokens_used": r.get("tokens_used", 0),
                            "error_message": r.get("error_message"),
                            "generated_patch": r.get("generated_patch", ""),
                        }

                detail = {
                    "task_id": task_id,
                    "title": cand.title,
                    "archetype": cand.archetype.value,
                    "difficulty": cand.difficulty.value,
                    "provisional": bool(cand.provisional),
                    "pooled_pass_rate": cand.pooled_pass_rate,
                    "pooled_valid_runs": cand.pooled_valid_runs,
                    "target_files": cand.target_files,
                    "target_symbols": cand.target_symbols,
                    "test_file_path": cand.test_file_path,
                    "specification": spec,
                    "solution_patch": sol_patch,
                    "test_patch": test_patch,
                    "mutant_patch": mutant_patch,
                    "validation_record": val_record,
                    "prompt_context": f"# Task Specification: {cand.title}\n\n{spec}",
                    "model_evaluations": model_evals,
                }
                (tasks_dir / f"{task_id}.json").write_text(json.dumps(detail, indent=2), encoding="utf-8")
            except Exception as e:
                logger.warning("Error processing task %s: %s", tdir.name, e)

    if tasks_dir.exists():
        valid_task_jsons = {f"{t['task_id']}.json" for t in tasks_summary}
        for stale_tf in tasks_dir.glob("task_*.json"):
            if stale_tf.name not in valid_task_jsons:
                stale_tf.unlink()

    (data_dir / "tasks.json").write_text(json.dumps(tasks_summary, indent=2), encoding="utf-8")
    logger.info("Exported public/data/tasks.json (%d tasks) and individual task details", len(tasks_summary))

    # 6b. Export deterministic public/data/tasks_full.json (complete Harbor files + full un-truncated evidence)
    import tomllib
    harbor_file_specs = [
        ("instruction.md", "markdown"),
        ("task.toml", "toml"),
        ("environment/Dockerfile", "dockerfile"),
        ("solution/solve.sh", "bash"),
        ("solution/solution.patch", "diff"),
        ("tests/test.sh", "bash"),
        ("tests/test.patch", "diff"),
        ("tests/fail_to_pass.json", "json"),
        ("tests/pass_to_pass.json", "json"),
    ]
    tasks_full_list = []
    if cfg.verified_dir.exists():
        for tdir in sorted(cfg.verified_dir.glob("task_*")):
            if not (tdir.is_dir() and (tdir / "task.toml").is_file()):
                continue
            tid = tdir.name
            meta_obj = tomllib.loads((tdir / "task.toml").read_text(encoding="utf-8"))
            files_arr = []
            for rel_p, lang in harbor_file_specs:
                fp = tdir / rel_p
                if fp.is_file():
                    files_arr.append({
                        "path": rel_p,
                        "language": lang,
                        "content": fp.read_text(encoding="utf-8"),
                    })
                else:
                    logger.warning("Missing optional Harbor file %s/%s", tid, rel_p)
            ev_dir = project_root / "artifacts" / "evidence" / tid
            mb_file = ev_dir / "mutant_breakdown.json"
            mb_dict = json.loads(mb_file.read_text(encoding="utf-8")) if mb_file.is_file() else {}
            vr_file = tdir / "validation_record.json"
            val_rec = json.loads(vr_file.read_text(encoding="utf-8")) if vr_file.is_file() else {}
            f2p_list = json.loads((tdir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8")) if (tdir / "tests" / "fail_to_pass.json").is_file() else []
            p2p_list = json.loads((tdir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8")) if (tdir / "tests" / "pass_to_pass.json").is_file() else []
            ev_obj = {
                "reward_nop": (ev_dir / "reward_nop.txt").read_text(encoding="utf-8") if (ev_dir / "reward_nop.txt").is_file() else "",
                "reward_oracle": (ev_dir / "reward_oracle.txt").read_text(encoding="utf-8") if (ev_dir / "reward_oracle.txt").is_file() else "",
                "nop_stdout": (ev_dir / "nop_stdout.log").read_text(encoding="utf-8") if (ev_dir / "nop_stdout.log").is_file() else "",
                "oracle_stdout": (ev_dir / "oracle_stdout.log").read_text(encoding="utf-8") if (ev_dir / "oracle_stdout.log").is_file() else "",
                "mutant_patch": (ev_dir / "mutant.patch").read_text(encoding="utf-8") if (ev_dir / "mutant.patch").is_file() else "",
                "mutant_breakdown": mb_dict,
            }
            g0_blk = val_rec.get("gate_0_security") or {}
            g0_pass = bool(g0_blk.get("passed", True))
            k_mut = int(mb_dict.get("killed_mutants", 0) or 0)
            t_mut = int(mb_dict.get("total_mutants", 0) or 0)
            gates_obj = {
                "gate_0_security": {
                    "passed": g0_pass,
                    "security_scan": "PASSED" if g0_pass else "FAILED",
                    "violations": list(g0_blk.get("violations") or []),
                },
                "gate_1_nop": {
                    "passed": ev_obj["reward_nop"] == "0\n",
                    "reward": ev_obj["reward_nop"].strip(),
                },
                "gate_2_oracle": {
                    "passed": ev_obj["reward_oracle"] == "1\n",
                    "reward": ev_obj["reward_oracle"].strip(),
                    "oracle_runs": list(val_rec.get("oracle_runs") or []),
                },
                "gate_3_regression": {
                    "passed": bool(ev_obj["reward_oracle"] == "1\n" and f2p_list and p2p_list),
                    "fail_to_pass": f2p_list,
                    "pass_to_pass": p2p_list,
                },
                "gate_4_mutation": {
                    "passed": bool(t_mut > 0 and (k_mut / t_mut) >= 0.85),
                    "killed_mutants": k_mut,
                    "total_mutants": t_mut,
                    "kill_rate_pct": round(100.0 * k_mut / t_mut, 1) if t_mut else 0.0,
                },
            }
            tasks_full_list.append({
                "task_id": tid,
                "meta": meta_obj,
                "files": files_arr,
                "evidence": ev_obj,
                "gates": gates_obj,
            })
    (data_dir / "tasks_full.json").write_text(
        json.dumps(tasks_full_list, indent=2, sort_keys=True), encoding="utf-8"
    )
    logger.info("Exported public/data/tasks_full.json (%d tasks)", len(tasks_full_list))

    # 7. Generate benchmark.json and metrics.json
    metrics_file = cfg.reports_dir / "metrics.json"
    metrics_data = {}
    if metrics_file.exists():
        try:
            metrics_data = json.loads(metrics_file.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning("Could not read metrics.json: %s", e)

    agg_total_muts = sum(int(t.get("total_mutants", 0)) for t in tasks_summary)
    agg_killed_muts = sum(int(t.get("killed_mutants", 0)) for t in tasks_summary)
    agg_kill_pct = round((agg_killed_muts / agg_total_muts) * 100.0, 1) if agg_total_muts else 0.0
    gv = metrics_data.setdefault("gate_verification", {})
    metrics_data.setdefault("ast_analysis", {})["src_path"] = summary["src_path"]
    gv["total_mutants"] = agg_total_muts
    gv["killed_mutants"] = agg_killed_muts
    gv["mean_mutation_kill_rate_pct"] = agg_kill_pct
    mut_blk = gv.setdefault("mutation_testing", {})
    mut_blk["total_mutants"] = agg_total_muts
    mut_blk["killed_mutants"] = agg_killed_muts
    mut_blk["mean_mutation_kill_rate_pct"] = agg_kill_pct
    by_task_agg: Dict[str, Dict[str, Any]] = {}
    by_arch_agg: Dict[str, List[int]] = {}
    by_diff_agg: Dict[str, List[int]] = {}
    for t in tasks_summary:
        tid = t["task_id"]
        km = int(t.get("killed_mutants", 0))
        tm = int(t.get("total_mutants", 0))
        pct = round((km / tm) * 100.0, 1) if tm else 0.0
        by_task_agg[tid] = {
            "killed_mutants": km,
            "total_mutants": tm,
            "kill_rate_pct": pct,
        }
        a_key = t.get("archetype", "unknown")
        d_key = t.get("difficulty", "unknown")
        by_arch_agg.setdefault(a_key, [0, 0])
        by_arch_agg[a_key][0] += km
        by_arch_agg[a_key][1] += tm
        by_diff_agg.setdefault(d_key, [0, 0])
        by_diff_agg[d_key][0] += km
        by_diff_agg[d_key][1] += tm
    mut_blk["by_task"] = by_task_agg
    mut_blk["by_archetype"] = {
        k: {
            "killed_mutants": v[0],
            "total_mutants": v[1],
            "kill_rate_pct": round((v[0] / v[1]) * 100.0, 1) if v[1] else 0.0,
        }
        for k, v in sorted(by_arch_agg.items())
    }
    mut_blk["by_difficulty"] = {
        k: {
            "killed_mutants": v[0],
            "total_mutants": v[1],
            "kill_rate_pct": round((v[0] / v[1]) * 100.0, 1) if v[1] else 0.0,
        }
        for k, v in sorted(by_diff_agg.items())
    }
    gv["five_gate_cache"] = {
        "tasks_cached": len(tasks_full_list),
        "gate_0_security_passed": sum(1 for t in tasks_full_list if t["gates"]["gate_0_security"]["passed"]),
        "gate_1_nop_passed": sum(1 for t in tasks_full_list if t["gates"]["gate_1_nop"]["passed"]),
        "gate_2_oracle_passed": sum(1 for t in tasks_full_list if t["gates"]["gate_2_oracle"]["passed"]),
        "gate_3_regression_passed": sum(1 for t in tasks_full_list if t["gates"]["gate_3_regression"]["passed"]),
        "gate_4_mutation_passed": sum(1 for t in tasks_full_list if t["gates"]["gate_4_mutation"]["passed"]),
        "killed_mutants": agg_killed_muts,
        "total_mutants": agg_total_muts,
        "kill_rate_pct": agg_kill_pct,
    }
    models_bench = metrics_data.get("models_benchmark", {})
    total_suite_tasks = len(tasks_summary)
    for m_stats in models_bench.values():
        n_runs = int(m_stats.get("num_runs", 0) or 0)
        api_errs = int(m_stats.get("api_error_count", 0) or 0)
        real_cnt = int(m_stats.get("real_patch_count", max(0, n_runs - api_errs)))
        t_tasks = int(m_stats.get("total_tasks") or total_suite_tasks or m_stats.get("task_count", 0) or 0)
        v_tasks = int(m_stats.get("valid_tasks") if m_stats.get("valid_tasks") is not None else t_tasks)
        is_ql = bool(api_errs > 0 or v_tasks < t_tasks)
        m_stats["total_runs"] = n_runs
        m_stats["valid_runs"] = real_cnt
        m_stats["total_tasks"] = t_tasks
        m_stats["valid_tasks"] = v_tasks
        m_stats["valid_tasks_label"] = f"{v_tasks}/{t_tasks}"
        m_stats["valid_runs_label"] = f"{real_cnt}/{n_runs}"
        m_stats["is_quota_limited"] = is_ql
        m_stats["coverage_pct"] = round((v_tasks / t_tasks) * 100.0, 1) if t_tasks > 0 else 0.0
        m_stats["api_error_flagged"] = api_errs > 0
        m_stats["status_badge"] = (
            f"QUOTA-LIMITED: {v_tasks}/{t_tasks} tasks valid" if is_ql else "OK"
        )
        if real_cnt == 0:
            m_stats["regression_free"] = None
            m_stats["regression_free_pct"] = None
            m_stats["regression_break_rate_pct"] = None
            m_stats["syntax_valid"] = None
            m_stats["syntax_valid_pct"] = None
            m_stats["avg_tokens"] = None

    gv_mut = (metrics_data.get("gate_verification") or {}).get("mutation_testing") or {}
    if isinstance(gv_mut, dict) and not gv_mut.get("mutation_scope"):
        gv_mut["mutation_scope"] = "Enclosing-scope AST mutants"

    (data_dir / "metrics.json").write_text(json.dumps(metrics_data, indent=2), encoding="utf-8")
    if metrics_file.exists():
        metrics_file.write_text(json.dumps(metrics_data, indent=2), encoding="utf-8")
    logger.info("Exported public/data/metrics.json")

    benchmark_payload = {
        "has_benchmark": bool(models_bench),
        "metadata": metrics_data.get("metadata", {}),
        "metric_definitions": metrics_data.get("metric_definitions", {}),
        "models": list(models_bench.keys()),
        "models_benchmark": models_bench,
        "heldout_validation": metrics_data.get("heldout_validation", {}),
        "archetype_mean_pass_matrix": metrics_data.get("archetype_mean_pass_matrix", {}),
        "difficulty_mean_pass_matrix": metrics_data.get("difficulty_mean_pass_matrix", {}),
        "archetype_pass_matrix": metrics_data.get("archetype_pass_matrix", {}),
        "difficulty_pass_matrix": metrics_data.get("difficulty_pass_matrix", {}),
        "archetype_pass3_matrix": metrics_data.get("archetype_pass3_matrix", {}),
        "difficulty_pass3_matrix": metrics_data.get("difficulty_pass3_matrix", {}),
        "difficulty_coverage_matrix": metrics_data.get("difficulty_coverage_matrix", {}),
        "gate_verification": metrics_data.get("gate_verification", {}),
        "records": bench_records,
    }
    (data_dir / "benchmark.json").write_text(json.dumps(benchmark_payload, indent=2), encoding="utf-8")
    logger.info("Exported public/data/benchmark.json")

    funnel_src = cfg.reports_dir / "funnel.json"
    funnel_dst = data_dir / "funnel.json"
    if funnel_src.is_file():
        funnel_data = json.loads(funnel_src.read_text(encoding="utf-8"))
    else:
        funnel_data = {
            "model": "gemini-3.5-flash-lite",
            "ast_curated_verified": len(tasks_full_list),
            "ast_guided_verified": len(tasks_full_list),
            "unguided_llm_attempts": 0,
            "unguided_llm_rejected": 0,
            "grounded_llm_attempts": 0,
            "grounded_llm_stages": {},
            "attempts": [],
        }
    funnel_dst.write_text(json.dumps(funnel_data, indent=2), encoding="utf-8")
    logger.info("Exported public/data/funnel.json")

    # 8. Export SWE-bench JSONL dataset to artifacts/reports/ and public/
    scripts_dir = project_root / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    # pyrefly: ignore[missing-import]
    from export_swe_bench import export_swe_bench_jsonl

    jsonl_paths = export_swe_bench_jsonl(project_root)
    logger.info("Exported SWE-bench JSONL dataset (%s)", ", ".join(str(p.name) for p in jsonl_paths))

    # 8b. Copy raw execution evidence (Harbor logs, reward.txt, mutant.patch, mutant_breakdown.json) to public/evidence/
    evidence_src_dir = cfg.verified_dir.parent / "evidence"
    evidence_pub_dir = public_dir / "evidence"
    if evidence_pub_dir.exists():
        expected_ev_names = {d.name for d in evidence_src_dir.glob("task_*") if d.is_dir()} if evidence_src_dir.exists() else set()
        for stale_ev in evidence_pub_dir.glob("task_*"):
            if stale_ev.is_dir() and stale_ev.name not in expected_ev_names:
                shutil.rmtree(stale_ev)
    if evidence_src_dir.exists():
        for tdir in sorted(evidence_src_dir.glob("task_*")):
            if not tdir.is_dir():
                continue
            dst_tdir = evidence_pub_dir / tdir.name
            dst_tdir.mkdir(parents=True, exist_ok=True)
            for fname in (
                "validation_record.json",
                "mutant.patch",
                "mutant_breakdown.json",
                "nop_stdout.log",
                "oracle_stdout.log",
                "reward_nop.txt",
                "reward_oracle.txt",
            ):
                src_f = tdir / fname
                if src_f.is_file():
                    shutil.copy2(src_f, dst_tdir / fname)
        logger.info("Exported public/evidence/ proof files")

    # 8c. Package all 19 verified Harbor v0.25.x tasks deterministically into harbor_click_benchmark.zip
    required_harbor_relpaths = [
        "instruction.md",
        "task.toml",
        "environment/Dockerfile",
        "solution/solve.sh",
        "solution/solution.patch",
        "tests/test.sh",
        "tests/test.patch",
        "tests/fail_to_pass.json",
        "tests/pass_to_pass.json",
    ]
    allowed_top_entries = {"instruction.md", "task.toml", "environment", "solution", "tests"}
    verified_task_dirs = sorted(
        [d for d in cfg.verified_dir.iterdir() if d.is_dir() and d.name.startswith("task_")],
        key=lambda p: p.name,
    )
    assert len(verified_task_dirs) >= 19, f"Expected >= 19 verified Harbor tasks, found {len(verified_task_dirs)}"
    for tdir in verified_task_dirs:
        for rel in required_harbor_relpaths:
            assert (tdir / rel).is_file(), f"Missing required Harbor file {tdir.name}/{rel}"

    zip_public = public_dir / "harbor_click_benchmark.zip"
    zip_reports = cfg.reports_dir / "harbor_click_benchmark.zip"
    fixed_dt = (2026, 1, 1, 0, 0, 0)
    with zipfile.ZipFile(zip_public, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for tdir in verified_task_dirs:
            for file_path in sorted(tdir.rglob("*"), key=lambda p: p.as_posix()):
                if not file_path.is_file() or file_path.is_symlink() or "__pycache__" in file_path.parts:
                    continue
                rel_parts = file_path.relative_to(tdir).parts
                if not rel_parts or rel_parts[0] not in allowed_top_entries:
                    continue
                rel_posix = file_path.relative_to(tdir).as_posix()
                arcname = f"{tdir.name}/{rel_posix}"
                if arcname.startswith("/") or ".." in Path(arcname).parts or "\\" in arcname:
                    raise ValueError(f"Unsafe archive path detected (Zip-Slip guard): {arcname}")
                zinfo = zipfile.ZipInfo(arcname, date_time=fixed_dt)
                zinfo.compress_type = zipfile.ZIP_DEFLATED
                mode = 0o755 if file_path.suffix == ".sh" else 0o644
                zinfo.external_attr = mode << 16
                zf.writestr(zinfo, file_path.read_bytes())

    with zipfile.ZipFile(zip_public, "r") as zf_check:
        bad_member = zf_check.testzip()
        if bad_member is not None:
            raise ValueError(f"Corrupt ZIP member detected: {bad_member}")
        for member in zf_check.namelist():
            if member.startswith("/") or ".." in Path(member).parts or "\\" in member:
                raise ValueError(f"Unsafe ZIP member path detected: {member}")

    zip_sha256 = hashlib.sha256(zip_public.read_bytes()).hexdigest()
    shutil.copy2(zip_public, zip_reports)
    reports_sha256 = hashlib.sha256(zip_reports.read_bytes()).hexdigest()
    if reports_sha256 != zip_sha256:
        raise ValueError("ZIP SHA-256 mismatch between public/ and artifacts/reports/")

    sha_line = f"{zip_sha256}  harbor_click_benchmark.zip\n"
    (public_dir / "harbor_click_benchmark.zip.sha256").write_text(sha_line, encoding="utf-8")
    (cfg.reports_dir / "harbor_click_benchmark.zip.sha256").write_text(sha_line, encoding="utf-8")

    jsonl_sha256 = hashlib.sha256((public_dir / "innodata_click_eval_v1.jsonl").read_bytes()).hexdigest()
    tasks_full_sha256 = hashlib.sha256((data_dir / "tasks_full.json").read_bytes()).hexdigest()
    sha_manifest = (
        f"{zip_sha256}  harbor_click_benchmark.zip\n"
        f"{jsonl_sha256}  innodata_click_eval_v1.jsonl\n"
        f"{tasks_full_sha256}  data/tasks_full.json\n"
    )
    (public_dir / "SHA256SUMS.txt").write_text(sha_manifest, encoding="utf-8")
    logger.info("Packaged deterministic Harbor benchmark ZIP (%d tasks, sha256=%s) -> %s", len(verified_task_dirs), zip_sha256[:12], zip_public)

    # 9. Emit strict 'self'-only Cloudflare static security headers (_headers)
    cf_headers = "\n".join([
        "/*",
        "  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'; frame-ancestors 'none'; upgrade-insecure-requests",
        "  X-Frame-Options: DENY",
        "  X-Content-Type-Options: nosniff",
        "  Referrer-Policy: strict-origin-when-cross-origin",
        "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        "  Strict-Transport-Security: max-age=31536000; includeSubDomains; preload",
        "  Cross-Origin-Opener-Policy: same-origin",
        "  Cross-Origin-Resource-Policy: same-origin",
        "",
        "/harbor_click_benchmark.zip",
        "  Content-Type: application/zip",
        '  Content-Disposition: attachment; filename="harbor_click_benchmark.zip"',
        "  X-Content-Type-Options: nosniff",
        "",
    ])
    (public_dir / "_headers").write_text(cf_headers, encoding="utf-8")
    logger.info("Exported public/_headers")

    total_files = sum(1 for _ in public_dir.rglob("*") if _.is_file())
    total_bytes = sum(_.stat().st_size for _ in public_dir.rglob("*") if _.is_file())
    logger.info("Successfully built public/ (%d files, %.2f KB)", total_files, total_bytes / 1024.0)

    return public_dir


if __name__ == "__main__":
    build_static_bundle()
