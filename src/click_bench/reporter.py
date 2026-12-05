"""Metrics aggregator and editorial HTML/Markdown report generator."""

from __future__ import annotations

import datetime
import html as html_lib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from click_bench.config import (
    BehavioralArchetype,
    BenchmarkRecord,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
    TaskValidationRecord,
)


class MetricsAggregator:
    """Computes synthesis, verification, mutation, and benchmark metrics."""

    def __init__(self, config: PipelineConfig):
        self.config = config

    def _is_api_error_record(self, b: BenchmarkRecord) -> bool:
        gen_patch = b.generated_patch or ""
        err_text = b.error_message or ""
        return bool(
            getattr(b, "api_error", False)
            or gen_patch.startswith("# Gemini API call error:")
            or gen_patch.startswith("# OpenAI API call error:")
            or gen_patch.startswith("# Anthropic API call error:")
            or "DEADLINE_EXCEEDED" in gen_patch
            or "503 UNAVAILABLE" in gen_patch
            or "504 DEADLINE_EXCEEDED" in gen_patch
            or "API call error" in err_text
            or "DEADLINE_EXCEEDED" in err_text
        )

    def _compute_heldout_validation(
        self,
        heldout_records: List[BenchmarkRecord],
        cand_map: Dict[str, TaskCandidate],
        tier_dist: Dict[str, int],
        total_suite_tasks: int,
    ) -> Dict[str, Any]:
        """Compute out-of-sample held-out metrics (seeds 45-47) on frozen calibrated tiers."""
        if not heldout_records:
            return {
                "seeds": [45, 46, 47],
                "total_tasks": total_suite_tasks,
                "models": {},
                "ordering_summary": "No held-out validation runs recorded yet.",
            }

        seeds_seen = sorted({int(getattr(b, "attempt_seed", 45) or 45) for b in heldout_records})
        by_model_task: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        model_totals: Dict[str, Dict[str, int]] = {}
        for b in heldout_records:
            m = b.model_name
            is_err = self._is_api_error_record(b)
            model_totals.setdefault(m, {"total_runs": 0, "valid_runs": 0, "api_errors": 0})
            model_totals[m]["total_runs"] += 1
            if is_err:
                model_totals[m]["api_errors"] += 1
            else:
                model_totals[m]["valid_runs"] += 1
            by_model_task.setdefault(m, {}).setdefault(b.task_id, []).append(
                {
                    "seed": int(getattr(b, "attempt_seed", 45) or 45),
                    "passed": bool(b.pass_at_1) and not is_err,
                    "api_error": is_err,
                    "difficulty": cand_map[b.task_id].difficulty.value if b.task_id in cand_map else b.difficulty.value,
                }
            )

        models_out: Dict[str, Any] = {}
        summary_parts: List[str] = []
        tier_order = ("tier_1_easy", "tier_2_medium", "tier_3_hard")

        for m in sorted(model_totals):
            tot_block = model_totals[m]
            t_map = by_model_task[m]
            tier_acc: Dict[str, Dict[str, Any]] = {
                tk: {"mean_sum": 0.0, "valid_tasks": 0, "valid_runs": 0, "total_runs": 0}
                for tk in tier_order
            }
            valid_tasks = 0
            task_mean_sum = 0.0
            first_seed_valid = 0
            first_seed_pass = 0
            p3_pass = 0

            for tid, attempts in sorted(t_map.items()):
                attempts_sorted = sorted(attempts, key=lambda x: x["seed"])
                tier_k = attempts_sorted[0]["difficulty"]
                if tier_k not in tier_acc:
                    tier_acc[tier_k] = {"mean_sum": 0.0, "valid_tasks": 0, "valid_runs": 0, "total_runs": 0}
                non_err = [a for a in attempts_sorted if not a["api_error"]]
                tier_acc[tier_k]["total_runs"] += len(attempts_sorted)
                tier_acc[tier_k]["valid_runs"] += len(non_err)

                first_att = attempts_sorted[0]
                if not first_att["api_error"]:
                    first_seed_valid += 1
                    if first_att["passed"]:
                        first_seed_pass += 1

                if non_err:
                    valid_tasks += 1
                    t_mean = sum(1.0 if a["passed"] else 0.0 for a in non_err) / len(non_err)
                    task_mean_sum += t_mean
                    tier_acc[tier_k]["mean_sum"] += t_mean
                    tier_acc[tier_k]["valid_tasks"] += 1
                    if any(a["passed"] for a in non_err):
                        p3_pass += 1

            by_tier_out: Dict[str, Any] = {}
            for tk in tier_order:
                ta = tier_acc[tk]
                vt_t = ta["valid_tasks"]
                tot_t = tier_dist.get(tk, vt_t)
                by_tier_out[tk] = {
                    "mean_pass_rate": round((ta["mean_sum"] / vt_t) * 100.0, 1) if vt_t > 0 else None,
                    "valid_tasks": vt_t,
                    "total_tasks": tot_t,
                    "valid_runs": ta["valid_runs"],
                    "total_runs": ta["total_runs"],
                }

            e_rate = by_tier_out["tier_1_easy"]["mean_pass_rate"]
            m_rate = by_tier_out["tier_2_medium"]["mean_pass_rate"]
            h_rate = by_tier_out["tier_3_hard"]["mean_pass_rate"]
            if e_rate is not None and m_rate is not None and h_rate is not None:
                ordering_holds: Optional[bool] = bool(e_rate > m_rate > h_rate)
            else:
                ordering_holds = None

            total_runs = tot_block["total_runs"]
            valid_runs = tot_block["valid_runs"]
            api_errs = tot_block["api_errors"]
            is_ql = bool(api_errs > 0 or valid_tasks < total_suite_tasks)
            clean_id = m.split(":", 1)[-1] if ":" in m else m
            badge = f"QUOTA-LIMITED: {valid_tasks}/{total_suite_tasks} tasks valid" if is_ql else "OK"

            models_out[m] = {
                "model_id": clean_id,
                "valid_tasks": valid_tasks,
                "total_tasks": total_suite_tasks,
                "valid_runs": valid_runs,
                "total_runs": total_runs,
                "api_error_count": api_errs,
                "valid_tasks_label": f"{valid_tasks}/{total_suite_tasks}",
                "valid_runs_label": f"{valid_runs}/{total_runs}",
                "is_quota_limited": is_ql,
                "status_badge": badge,
                "mean_pass_rate": round((task_mean_sum / valid_tasks) * 100.0, 1) if valid_tasks > 0 else None,
                "pass_at_1_rate": round((first_seed_pass / first_seed_valid) * 100.0, 1) if first_seed_valid > 0 else None,
                "pass_at_3_rate": round((p3_pass / valid_tasks) * 100.0, 1) if valid_tasks > 0 else None,
                "by_tier": by_tier_out,
                "ordering_holds": ordering_holds,
            }

            if ordering_holds is True:
                summary_parts.append(f"{clean_id}: easy ({e_rate}%) > medium ({m_rate}%) > hard ({h_rate}%) HOLDS ({valid_tasks}/{total_suite_tasks} tasks).")
            elif ordering_holds is False:
                summary_parts.append(f"{clean_id}: easy ({e_rate}%) > medium ({m_rate}%) > hard ({h_rate}%) DOES NOT HOLD ({valid_tasks}/{total_suite_tasks} tasks).")
            else:
                summary_parts.append(f"{clean_id}: ordering cannot be verified due to incomplete tier coverage ({valid_tasks}/{total_suite_tasks} valid tasks, {badge}).")

        return {
            "seeds": seeds_seen,
            "total_tasks": total_suite_tasks,
            "models": models_out,
            "ordering_summary": " ".join(summary_parts),
        }

    def compute_all_metrics(
        self,
        candidates: List[TaskCandidate],
        validations: List[TaskValidationRecord],
        benchmarks: List[BenchmarkRecord],
        ast_summary: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Aggregate all pipeline stages into a unified metrics dictionary."""
        total_candidates = len(candidates)
        total_verified = sum(1 for v in validations if v.passed_all_gates)
        verification_yield = (total_verified / total_candidates * 100.0) if total_candidates > 0 else 0.0

        # Candidate mapping for metadata lookup
        cand_map = {c.task_id: c for c in candidates}

        # Gate Funnel counts
        gate_1_passed = sum(1 for v in validations if v.gate_1.passed)
        gate_2_passed = sum(1 for v in validations if v.gate_2.passed)
        gate_3_passed = sum(1 for v in validations if v.gate_3.passed)

        # Archetype & Tier Distributions
        arch_dist: Dict[str, int] = {}
        tier_dist: Dict[str, int] = {}
        for c in candidates:
            arch_dist[c.archetype.value] = arch_dist.get(c.archetype.value, 0) + 1
            tier_dist[c.difficulty.value] = tier_dist.get(c.difficulty.value, 0) + 1

        # Mutation Testing Metrics (from Gate 3)
        total_mutants = 0
        killed_mutants = 0
        task_mutation_data: Dict[str, Dict[str, Any]] = {}
        arch_mut_counts: Dict[str, Dict[str, int]] = {}
        tier_mut_counts: Dict[str, Dict[str, int]] = {}

        ev_dir = self.config.project_root / "artifacts" / "evidence"
        for v in validations:
            c = cand_map.get(v.task_id)
            arch_key = c.archetype.value if c else "unknown"
            tier_key = c.difficulty.value if c else "unknown"

            if arch_key not in arch_mut_counts:
                arch_mut_counts[arch_key] = {"total": 0, "killed": 0}
            if tier_key not in tier_mut_counts:
                tier_mut_counts[tier_key] = {"total": 0, "killed": 0}

            t_mutants = 0
            k_mutants = 0
            mb_path = ev_dir / v.task_id / "mutant_breakdown.json"
            if mb_path.is_file():
                mb_data = json.loads(mb_path.read_text(encoding="utf-8"))
                t_mutants = int(mb_data.get("total_mutants", 0))
                k_mutants = int(mb_data.get("killed_mutants", 0))
                total_mutants += t_mutants
                killed_mutants += k_mutants
                arch_mut_counts[arch_key]["total"] += t_mutants
                arch_mut_counts[arch_key]["killed"] += k_mutants
                tier_mut_counts[tier_key]["total"] += t_mutants
                tier_mut_counts[tier_key]["killed"] += k_mutants
            elif v.gate_2.passed:
                g3_det = v.gate_3.details or {}
                t_mutants = int(g3_det.get("total_mutants", 1))
                k_mutants = int(g3_det.get("killed_mutants", 1 if v.gate_3.passed else 0))
                total_mutants += t_mutants
                killed_mutants += k_mutants
                arch_mut_counts[arch_key]["total"] += t_mutants
                arch_mut_counts[arch_key]["killed"] += k_mutants
                tier_mut_counts[tier_key]["total"] += t_mutants
                tier_mut_counts[tier_key]["killed"] += k_mutants

            mut_rate = (k_mutants / t_mutants * 100.0) if t_mutants > 0 else 0.0
            task_mutation_data[v.task_id] = {
                "total_mutants": t_mutants,
                "killed_mutants": k_mutants,
                "kill_rate_pct": round(mut_rate, 1),
                "mutant_desc": (v.gate_3.details or {}).get("mutant_desc", "AST syntax mutation"),
                "status": "KILLED" if (k_mutants == t_mutants and t_mutants > 0) else ("SURVIVED" if t_mutants > 0 else "SKIPPED"),
            }

        overall_kill_rate = (killed_mutants / total_mutants * 100.0) if total_mutants > 0 else 0.0

        arch_mutation_summary: Dict[str, Dict[str, Any]] = {}
        for a_k, counts in arch_mut_counts.items():
            tot = counts["total"]
            kld = counts["killed"]
            rate = (kld / tot * 100.0) if tot > 0 else 0.0
            arch_mutation_summary[a_k] = {
                "total_mutants": tot,
                "killed_mutants": kld,
                "kill_rate_pct": round(rate, 1),
            }

        tier_mutation_summary: Dict[str, Dict[str, Any]] = {}
        for t_k, counts in tier_mut_counts.items():
            tot = counts["total"]
            kld = counts["killed"]
            rate = (kld / tot * 100.0) if tot > 0 else 0.0
            tier_mutation_summary[t_k] = {
                "total_mutants": tot,
                "killed_mutants": kld,
                "kill_rate_pct": round(rate, 1),
            }

        # Partition calibration (seeds 42-44) vs held-out (seeds 45-47)
        calib_benchmarks: List[BenchmarkRecord] = []
        heldout_benchmarks: List[BenchmarkRecord] = []
        for b in benchmarks:
            b_split = getattr(b, "split", None) or (
                "heldout" if int(getattr(b, "attempt_seed", 42) or 42) >= 45 else "calibration"
            )
            if b_split == "heldout":
                heldout_benchmarks.append(b)
            else:
                calib_benchmarks.append(b)

        # Model Benchmark Aggregations (calibration split only: seeds 42, 43, 44):
        # - pass@1: first attempt (seed 42 only), excluding api_error
        # - mean_pass_rate: per-task mean over valid seeds (42, 43, 44), then averaged over tasks/tiers
        # - pass@3: at least one valid seed passes
        # - api_error runs are excluded from pass-rate denominators and counted separately
        models_data: Dict[str, Dict[str, Any]] = {}
        arch_model_matrix: Dict[str, Dict[str, Dict[str, int]]] = {}
        tier_model_matrix: Dict[str, Dict[str, Dict[str, int]]] = {}
        tier_coverage_matrix: Dict[str, Dict[str, Dict[str, int]]] = {}

        for b in calib_benchmarks:
            m = b.model_name
            if m not in models_data:
                models_data[m] = {
                    "total_evals": 0,
                    "passed": 0,
                    "api_errors": 0,
                    "valid_patch_runs": 0,
                    "valid_regr_free": 0,
                    "valid_syntax_ok": 0,
                    "regressions": 0,
                    "total_latency": 0.0,
                    "total_tokens": 0,
                    "error_details": [],
                    "tasks": {},
                }
            models_data[m]["total_evals"] += 1
            gen_patch = b.generated_patch or ""
            err_text = b.error_message or ""
            is_api_err = self._is_api_error_record(b)
            c_match = cand_map.get(b.task_id)
            t_bucket = models_data[m]["tasks"].setdefault(
                b.task_id,
                {
                    "archetype": c_match.archetype.value if c_match else b.archetype.value,
                    "difficulty": c_match.difficulty.value if c_match else b.difficulty.value,
                    "attempts": [],
                },
            )
            t_bucket["attempts"].append(
                {
                    "seed": int(getattr(b, "attempt_seed", 42) or 42),
                    "passed": bool(b.pass_at_1) and not is_api_err,
                    "api_error": is_api_err,
                }
            )

            if is_api_err:
                models_data[m]["api_errors"] += 1
                full_err = err_text or gen_patch.strip() or "API call error"
                models_data[m]["error_details"].append({
                    "task_id": b.task_id,
                    "seed": int(getattr(b, "attempt_seed", 42) or 42),
                    "failure_category": getattr(b, "failure_category", None) or "api_error",
                    "error_status_code": getattr(b, "error_status_code", None),
                    "error_message": full_err,
                })
            else:
                if b.pass_at_1:
                    models_data[m]["passed"] += 1
                models_data[m]["valid_patch_runs"] += 1
                if b.regression_free:
                    models_data[m]["valid_regr_free"] += 1
                else:
                    models_data[m]["regressions"] += 1
                if b.syntax_valid:
                    models_data[m]["valid_syntax_ok"] += 1
                if not b.pass_at_1 and b.error_message:
                    inferred_cat = getattr(b, "failure_category", None)
                    if not inferred_cat:
                        if "Syntax error" in err_text:
                            inferred_cat = "syntax_failure"
                        elif "Regressions detected" in err_text:
                            inferred_cat = "regression_failure"
                        elif any(k in err_text for k in ("Malformed diff", "SEARCH block", "Failed to apply patch", "Empty edit")):
                            inferred_cat = "invalid_patch"
                        else:
                            inferred_cat = "test_failure"
                    models_data[m]["error_details"].append({
                        "task_id": b.task_id,
                        "seed": int(getattr(b, "attempt_seed", 42) or 42),
                        "failure_category": inferred_cat,
                        "error_status_code": getattr(b, "error_status_code", None),
                        "error_message": b.error_message,
                    })
            models_data[m]["total_latency"] += b.execution_time_seconds
            models_data[m]["total_tokens"] += b.tokens_used

        # Model Summaries (drop dead models where 100% of runs failed with API errors)
        ev_models_root = self.config.project_root / "evidence" / "models"
        bench_runs_root = self.config.project_root / "artifacts" / "benchmark_runs"
        model_summaries: Dict[str, Any] = {}
        dropped_models: List[str] = []
        arch_mean_matrix: Dict[str, Dict[str, Optional[float]]] = {}
        tier_mean_matrix: Dict[str, Dict[str, Optional[float]]] = {}
        arch_pass3_matrix: Dict[str, Dict[str, Optional[float]]] = {}
        tier_pass3_matrix: Dict[str, Dict[str, Optional[float]]] = {}

        for m, stats in models_data.items():
            tot = stats["total_evals"]
            api_errs = stats["api_errors"]
            valid_runs = stats["valid_patch_runs"]
            clean_id = m.split(":", 1)[-1] if ":" in m else m
            if valid_runs == 0 and tot > 0:
                dropped_models.append(m)
                continue

            run_date = ""
            slug = m.replace(":", "_").replace("/", "_")
            for search_dir in (bench_runs_root / slug, ev_models_root / clean_id):
                if search_dir.is_dir():
                    res_files = sorted(search_dir.rglob("result.json"))
                    if res_files:
                        mtime = max(p.stat().st_mtime for p in res_files)
                        run_date = datetime.datetime.fromtimestamp(mtime, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                        break

            # Per-task seed-42 pass@1, seed-averaged mean pass rate, and multi-seed pass@3 (excluding API errors)
            primary_valid = 0
            primary_passed = 0
            pass3_valid = 0
            pass3_passed = 0
            task_mean_sum = 0.0
            per_arch: Dict[str, Dict[str, Any]] = {}
            per_tier: Dict[str, Dict[str, Any]] = {}

            for tid, tinfo in stats["tasks"].items():
                attempts = sorted(tinfo["attempts"], key=lambda a: a["seed"])
                arch_k = tinfo["archetype"]
                tier_k = tinfo["difficulty"]
                per_arch.setdefault(
                    arch_k,
                    {"p1_pass": 0, "p1_den": 0, "p3_pass": 0, "p3_den": 0, "mean_sum": 0.0, "mean_den": 0},
                )
                per_tier.setdefault(
                    tier_k,
                    {"p1_pass": 0, "p1_den": 0, "p3_pass": 0, "p3_den": 0, "mean_sum": 0.0, "mean_den": 0, "total_tasks": 0, "valid_runs": 0, "total_runs": 0},
                )
                per_tier[tier_k]["total_tasks"] += 1
                per_tier[tier_k]["total_runs"] += len(attempts)

                non_err_attempts = [a for a in attempts if not a["api_error"]]
                per_tier[tier_k]["valid_runs"] += len(non_err_attempts)

                primary = next((a for a in attempts if a["seed"] == 42), attempts[0])
                if not primary["api_error"]:
                    primary_valid += 1
                    per_arch[arch_k]["p1_den"] += 1
                    per_tier[tier_k]["p1_den"] += 1
                    if primary["passed"]:
                        primary_passed += 1
                        per_arch[arch_k]["p1_pass"] += 1
                        per_tier[tier_k]["p1_pass"] += 1

                if non_err_attempts:
                    task_mean = sum(1.0 if a["passed"] else 0.0 for a in non_err_attempts) / len(non_err_attempts)
                    task_mean_sum += task_mean
                    pass3_valid += 1
                    per_arch[arch_k]["mean_sum"] += task_mean
                    per_arch[arch_k]["mean_den"] += 1
                    per_arch[arch_k]["p3_den"] += 1
                    per_tier[tier_k]["mean_sum"] += task_mean
                    per_tier[tier_k]["mean_den"] += 1
                    per_tier[tier_k]["p3_den"] += 1
                    if any(a["passed"] for a in non_err_attempts):
                        pass3_passed += 1
                        per_arch[arch_k]["p3_pass"] += 1
                        per_tier[tier_k]["p3_pass"] += 1

            for a_k, ac in per_arch.items():
                arch_model_matrix.setdefault(a_k, {})[m] = {"passed": ac["p1_pass"], "total": ac["p1_den"]}
                arch_mean_matrix.setdefault(a_k, {})[m] = round((ac["mean_sum"] / ac["mean_den"]) * 100.0, 1) if ac["mean_den"] > 0 else None
                arch_pass3_matrix.setdefault(a_k, {})[m] = round((ac["p3_pass"] / ac["p3_den"]) * 100.0, 1) if ac["p3_den"] > 0 else None
            for t_k, tc in per_tier.items():
                tier_model_matrix.setdefault(t_k, {})[m] = {"passed": tc["p1_pass"], "total": tc["p1_den"]}
                tier_mean_matrix.setdefault(t_k, {})[m] = round((tc["mean_sum"] / tc["mean_den"]) * 100.0, 1) if tc["mean_den"] > 0 else None
                tier_pass3_matrix.setdefault(t_k, {})[m] = round((tc["p3_pass"] / tc["p3_den"]) * 100.0, 1) if tc["p3_den"] > 0 else None
                tier_coverage_matrix.setdefault(t_k, {})[m] = {
                    "valid_tasks": tc["mean_den"],
                    "total_tasks": tier_dist.get(t_k, tc["total_tasks"]),
                    "valid_runs": tc["valid_runs"],
                    "total_runs": tc["total_runs"],
                }

            total_suite_tasks = len(candidates) if candidates else len(stats["tasks"])
            valid_tasks_count = pass3_valid
            is_quota_limited = bool(api_errs > 0 or valid_tasks_count < total_suite_tasks)
            coverage_pct = round((valid_tasks_count / total_suite_tasks) * 100.0, 1) if total_suite_tasks > 0 else 0.0
            status_badge = (
                f"QUOTA-LIMITED: {valid_tasks_count}/{total_suite_tasks} tasks valid"
                if is_quota_limited
                else "OK"
            )

            mean_pass_rate = round((task_mean_sum / pass3_valid) * 100.0, 1) if pass3_valid > 0 else None
            pass_rate = round((primary_passed / primary_valid) * 100.0, 1) if primary_valid > 0 else None
            pass3_rate = round((pass3_passed / pass3_valid) * 100.0, 1) if pass3_valid > 0 else None
            regr_free_pct = round((stats["valid_regr_free"] / valid_runs) * 100.0, 1) if valid_runs > 0 else None
            regr_break_pct = round((stats["regressions"] / valid_runs) * 100.0, 1) if valid_runs > 0 else None
            syntax_valid_pct = round((stats["valid_syntax_ok"] / valid_runs) * 100.0, 1) if valid_runs > 0 else None

            model_summaries[m] = {
                "model_id": clean_id,
                "run_date": run_date,
                "num_runs": tot,
                "total_runs": tot,
                "valid_runs": valid_runs,
                "task_count": total_suite_tasks,
                "total_tasks": total_suite_tasks,
                "valid_tasks": valid_tasks_count,
                "primary_valid_tasks": primary_valid,
                "seed42_valid_tasks": primary_valid,
                "valid_tasks_label": f"{valid_tasks_count}/{total_suite_tasks}",
                "valid_runs_label": f"{valid_runs}/{tot}",
                "coverage_pct": coverage_pct,
                "is_quota_limited": is_quota_limited,
                "passed_count": primary_passed,
                "pass_at_3_count": pass3_passed,
                "mean_pass_rate": mean_pass_rate,
                "mean_pass_rate_pct": mean_pass_rate,
                "pass_at_1_rate": pass_rate,
                "pass_at_3_rate": pass3_rate,
                "api_error_count": api_errs,
                "api_error_flagged": api_errs > 0,
                "status_badge": status_badge,
                "real_patch_count": valid_runs,
                "valid_patch_runs": valid_runs,
                "error_details": stats["error_details"],
                "regression_free": regr_free_pct,
                "syntax_valid": syntax_valid_pct,
                "total_tokens": stats["total_tokens"],
                "eval_count": tot,
                "pass_at_1_pct": pass_rate,
                "pass_at_3_pct": pass3_rate,
                "regression_free_pct": regr_free_pct,
                "regression_break_rate_pct": regr_break_pct,
                "syntax_valid_pct": syntax_valid_pct,
                "avg_latency_seconds": round(stats["total_latency"] / tot, 2) if tot else None,
                "avg_tokens": int(stats["total_tokens"] / valid_runs) if valid_runs > 0 else None,
            }

        # Formatted matrices
        formatted_arch_matrix: Dict[str, Dict[str, Optional[float]]] = {}
        for a_k, m_dict in arch_model_matrix.items():
            formatted_arch_matrix[a_k] = {}
            for m_k, counts in m_dict.items():
                formatted_arch_matrix[a_k][m_k] = round((counts["passed"] / counts["total"] * 100.0), 1) if counts["total"] else None

        formatted_tier_matrix: Dict[str, Dict[str, Optional[float]]] = {}
        for t_k, m_dict in tier_model_matrix.items():
            formatted_tier_matrix[t_k] = {}
            for m_k, counts in m_dict.items():
                formatted_tier_matrix[t_k][m_k] = round((counts["passed"] / counts["total"] * 100.0), 1) if counts["total"] else None

        heldout_validation = self._compute_heldout_validation(
            heldout_benchmarks,
            cand_map,
            tier_dist,
            total_candidates if total_candidates > 0 else len(cand_map) or 19,
        )

        return {
            "metadata": {
                "pinned_commit": self.config.pinned_commit,
                "seed": self.config.seed,
                "dropped_dead_models": dropped_models,
            },
            "ast_analysis": ast_summary or {},
            "synthesis": {
                "total_candidates": total_candidates,
                "archetype_distribution": arch_dist,
                "difficulty_distribution": tier_dist,
            },
            "gate_verification": {
                "candidates_generated": total_candidates,
                "gate_1_passed": gate_1_passed,
                "gate_2_passed": gate_2_passed,
                "gate_3_passed": gate_3_passed,
                "total_verified": total_verified,
                "verification_yield_pct": round(verification_yield, 1),
                "mutation_testing": {
                    "mean_mutation_kill_rate_pct": round(overall_kill_rate, 1),
                    "total_mutants": total_mutants,
                    "killed_mutants": killed_mutants,
                    "by_archetype": arch_mutation_summary,
                    "by_difficulty": tier_mutation_summary,
                    "by_task": task_mutation_data,
                },
            },
            "models_benchmark": model_summaries,
            "heldout_validation": heldout_validation,
            "metric_definitions": {
                "mean_pass_rate": "Average of valid seeds (42, 43, 44) per task, then mean across valid tasks or tier.",
                "pass_at_1_rate": "First attempt (seed 42 only) across valid seed-42 tasks.",
                "pass_at_3_rate": "At least one of the 3 seeds (42, 43, 44) passes across valid tasks.",
                "api_error_handling": "api_error runs are excluded from pass-rate denominators and counted separately.",
            },
            "archetype_mean_pass_matrix": arch_mean_matrix,
            "difficulty_mean_pass_matrix": tier_mean_matrix,
            "archetype_pass_matrix": formatted_arch_matrix,
            "difficulty_pass_matrix": formatted_tier_matrix,
            "archetype_pass3_matrix": arch_pass3_matrix,
            "difficulty_pass3_matrix": tier_pass3_matrix,
            "difficulty_coverage_matrix": tier_coverage_matrix,
        }


class BenchmarkReporter:
    """Generates Markdown and HTML reports from aggregated metrics."""

    def __init__(self, config: PipelineConfig):
        self.config = config
        self.aggregator = MetricsAggregator(config)

    def generate_reports(
        self,
        candidates: List[TaskCandidate],
        validations: List[TaskValidationRecord],
        benchmarks: List[BenchmarkRecord],
        ast_summary: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Path, Path, Path]:
        """Produce metrics.json, benchmark_report.md, and benchmark_report.html."""
        self.config.reports_dir.mkdir(parents=True, exist_ok=True)
        metrics = self.aggregator.compute_all_metrics(candidates, validations, benchmarks, ast_summary)

        json_path = self.config.reports_dir / "metrics.json"
        json_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

        md_path = self.config.reports_dir / "benchmark_report.md"
        md_content = self._render_markdown(metrics, candidates, validations, benchmarks)
        md_path.write_text(md_content, encoding="utf-8")

        html_path = self.config.reports_dir / "benchmark_report.html"
        html_content = self._render_html(metrics, candidates, validations, benchmarks)
        html_path.write_text(html_content, encoding="utf-8")

        return json_path, md_path, html_path

    def _render_markdown(
        self,
        metrics: Dict[str, Any],
        candidates: List[TaskCandidate],
        validations: List[TaskValidationRecord],
        benchmarks: List[BenchmarkRecord],
    ) -> str:
        gv = metrics["gate_verification"]
        mut = gv.get("mutation_testing", {})
        syn = metrics["synthesis"]
        models = metrics["models_benchmark"]

        lines = [
            "# Feature-Task Synthesis & Verification Report",
            f"*Seed: `{metrics['metadata']['seed']}` | Pinned Commit: `{metrics['metadata']['pinned_commit'][:7]}`*",
            "",
            "## 1. Verification Yield Funnel",
            "",
            "| Stage / Gate | Count | Percentage | Criterion |",
            "|---|---|---|---|",
            f"| **1. Candidates Synthesized** | `{gv['candidates_generated']}` | 100.0% | {len(syn.get('archetype_distribution', {}))} archetypes x {len(syn.get('difficulty_distribution', {}))} difficulty tiers |",
            f"| **2. Gate 1 Passed (F2P)** | `{gv['gate_1_passed']}` | {round(gv['gate_1_passed'] / max(1, gv['candidates_generated']) * 100, 1)}% | Feature tests fail on unmodified baseline |",
            f"| **3. Gate 2 Passed (Correctness)** | `{gv['gate_2_passed']}` | {round(gv['gate_2_passed'] / max(1, gv['candidates_generated']) * 100, 1)}% | Feature tests pass with 0 baseline regressions |",
            f"| **4. Gate 3 Passed (Mutation Kill)** | `{gv['gate_3_passed']}` | {round(gv['gate_3_passed'] / max(1, gv['candidates_generated']) * 100, 1)}% | AST mutant killed by feature tests |",
            f"| **5. Verified Suite** | `{gv['total_verified']}` | **{gv['verification_yield_pct']}%** | Passed all 3 gates |",
            "",
            "## 2. Mutation Testing",
            "",
            f"- **Mean Mutation Kill Rate**: **{mut.get('mean_mutation_kill_rate_pct', 0.0)}%** ({mut.get('killed_mutants', 0)}/{mut.get('total_mutants', 0)} mutants killed)",
            "- **Threshold**: Each task test suite must fail under syntax-valid AST mutations targeting modified lines.",
            "",
            "### Mutation Kill Rate by Difficulty Tier",
            "| Difficulty Tier | Killed / Tested | Kill Rate (%) |",
            "|---|---|---|",
        ]

        for t_k, t_info in mut.get("by_difficulty", {}).items():
            lines.append(f"| **{t_k}** | `{t_info['killed_mutants']}/{t_info['total_mutants']}` | **{t_info['kill_rate_pct']}%** |")

        lines.extend([
            "",
            "### Mutation Kill Rate by Behavioral Archetype",
            "| Behavioral Archetype | Killed / Tested | Kill Rate (%) |",
            "|---|---|---|",
        ])

        for a_k, a_info in mut.get("by_archetype", {}).items():
            lines.append(f"| **{a_k}** | `{a_info['killed_mutants']}/{a_info['total_mutants']}` | **{a_info['kill_rate_pct']}%** |")

        lines.extend([
            "",
            "## 3. Multi-LLM Benchmark Leaderboard",
            "",
            "| Model Family | Valid Coverage | Status | Mean Pass Over Seeds (%) | Pass@1 Seed 42 (%) | Pass@3 (%) | Regression-Free (%) | Regression-Break (%) | Syntax Valid (%) | Avg Latency (s) | Avg Tokens |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ])

        sorted_models = sorted(
            models.items(),
            key=lambda kv: kv[1].get("mean_pass_rate") if kv[1].get("mean_pass_rate") is not None else -1.0,
            reverse=True,
        )
        for m_name, stats in sorted_models:
            vt = stats.get("valid_tasks_label") or f"{stats.get('valid_tasks', stats.get('task_count', 0))}/{stats.get('total_tasks', stats.get('task_count', 0))}"
            vr = stats.get("valid_runs_label") or f"{stats.get('valid_runs', stats.get('real_patch_count', 0))}/{stats.get('total_runs', stats.get('num_runs', 0))}"
            cov_str = f"{vt} tasks; {vr} runs"
            status_str = stats.get("status_badge") or "OK"
            mp_str = f"{stats['mean_pass_rate']}%" if stats.get("mean_pass_rate") is not None else "n/a"
            p1_str = f"{stats['pass_at_1_pct']}%" if stats.get("pass_at_1_pct") is not None else "n/a"
            p3_str = f"{stats['pass_at_3_pct']}%" if stats.get("pass_at_3_pct") is not None else "n/a"
            reg_str = f"{stats['regression_free_pct']}%" if stats.get("regression_free_pct") is not None else "n/a"
            brk_str = f"{stats['regression_break_rate_pct']}%" if stats.get("regression_break_rate_pct") is not None else "n/a"
            syn_str = f"{stats['syntax_valid_pct']}%" if stats.get("syntax_valid_pct") is not None else "n/a"
            lat_str = f"{stats['avg_latency_seconds']}s" if stats.get("avg_latency_seconds") is not None else "n/a"
            tok_str = f"{stats['avg_tokens']}" if stats.get("avg_tokens") is not None else "n/a"
            lines.append(
                f"| **{m_name}** | {cov_str} | {status_str} | **{mp_str}** | {p1_str} | {p3_str} | {reg_str} | {brk_str} | {syn_str} | {lat_str} | {tok_str} |"
            )

        lines.extend([
            "",
            "## 4. Breakdown by Behavioral Archetype (Mean Pass Over Seeds / Seed-42 Pass@1 / Pass@3)",
            "",
        ])

        def _model_col_header(m_key: str) -> str:
            ms = models.get(m_key, {})
            vt = ms.get("valid_tasks_label") or f"{ms.get('valid_tasks', ms.get('task_count', 0))}/{ms.get('total_tasks', ms.get('task_count', 0))}"
            vr = ms.get("valid_runs_label") or f"{ms.get('valid_runs', ms.get('real_patch_count', 0))}/{ms.get('total_runs', ms.get('num_runs', 0))}"
            tag = " [QUOTA-LIMITED]" if ms.get("is_quota_limited") else ""
            return f"{m_key} ({vt} tasks, {vr} runs{tag})"

        arch_mean = metrics.get("archetype_mean_pass_matrix", {})
        arch_matrix = metrics.get("archetype_pass_matrix", {})
        arch_p3 = metrics.get("archetype_pass3_matrix", {})
        if arch_matrix:
            all_m = list(models.keys())
            header = "| Behavioral Archetype | " + " | ".join(_model_col_header(m) for m in all_m) + " |"
            sep = "|---|" + "|".join(["---"] * len(all_m)) + "|"
            lines.append(header)
            lines.append(sep)
            for arch_name, m_scores in arch_matrix.items():
                row_vals = []
                for m in all_m:
                    mv = (arch_mean.get(arch_name) or {}).get(m)
                    p1 = m_scores.get(m)
                    p3 = (arch_p3.get(arch_name) or {}).get(m)
                    row_vals.append(
                        f"{mv}% / {p1}% / {p3}%" if mv is not None else "n/a"
                    )
                lines.append(f"| **{arch_name}** | " + " | ".join(row_vals) + " |")

        lines.extend([
            "",
            "## 5. Breakdown by Difficulty Tier (Mean Pass Over Seeds / Seed-42 Pass@1 / Pass@3)",
            "",
        ])

        tier_mean = metrics.get("difficulty_mean_pass_matrix", {})
        tier_matrix = metrics.get("difficulty_pass_matrix", {})
        tier_p3 = metrics.get("difficulty_pass3_matrix", {})
        tier_cov = metrics.get("difficulty_coverage_matrix", {})
        if tier_matrix:
            all_m = list(models.keys())
            header = "| Difficulty Tier | " + " | ".join(_model_col_header(m) for m in all_m) + " |"
            sep = "|---|" + "|".join(["---"] * len(all_m)) + "|"
            lines.append(header)
            lines.append(sep)
            for tier_name, m_scores in tier_matrix.items():
                row_vals = []
                for m in all_m:
                    mv = (tier_mean.get(tier_name) or {}).get(m)
                    p1 = m_scores.get(m)
                    p3 = (tier_p3.get(tier_name) or {}).get(m)
                    cov = (tier_cov.get(tier_name) or {}).get(m) or {}
                    cov_s = f" ({cov.get('valid_tasks', 0)}/{cov.get('total_tasks', 0)} tasks)" if cov else ""
                    row_vals.append(
                        f"{mv}% / {p1}% / {p3}%{cov_s}" if mv is not None else f"n/a{cov_s}"
                    )
                lines.append(f"| **{tier_name}** | " + " | ".join(row_vals) + " |")

        heldout = metrics.get("heldout_validation") or {}
        heldout_models = heldout.get("models") or {}
        if heldout_models:
            seeds_lbl = ", ".join(str(s) for s in (heldout.get("seeds") or [])) or "n/a"
            lines.extend([
                "",
                f"## 5b. Held-Out Validation (Out-of-Sample Seeds {seeds_lbl})",
                "",
                "Tiers above were calibrated exclusively on `split=\"calibration\"` (seeds 42-44). Held-out seeds test whether out-of-sample difficulty separation (`easy > medium > hard`) holds without touching any tier label.",
                "",
                "| Model Family | Valid Coverage | Status | Mean Pass (%) | Easy | Medium | Hard | Ordering (`easy > medium > hard`) |",
                "|---|---|---|---|---|---|---|---|",
            ])
            for m_name, hm in heldout_models.items():
                bt = hm.get("by_tier") or {}
                def _fmt_t(tk: str) -> str:
                    info = bt.get(tk) or {}
                    val = info.get("mean_pass_rate")
                    vt = info.get("valid_tasks", 0)
                    tt = info.get("total_tasks", 0)
                    return f"{val}% ({vt}/{tt})" if val is not None else f"n/a ({vt}/{tt})"

                cov_str = f"{hm.get('valid_tasks_label', '0/0')} tasks; {hm.get('valid_runs_label', '0/0')} runs"
                mp_val = hm.get("mean_pass_rate")
                mp_str = f"{mp_val}%" if mp_val is not None else "n/a"
                oh = hm.get("ordering_holds")
                ord_str = "HOLDS" if oh is True else ("DOES NOT HOLD" if oh is False else "INCOMPLETE COVERAGE")
                lines.append(
                    f"| **{m_name}** | {cov_str} | {hm.get('status_badge', 'OK')} | **{mp_str}** | "
                    f"{_fmt_t('tier_1_easy')} | {_fmt_t('tier_2_medium')} | {_fmt_t('tier_3_hard')} | **{ord_str}** |"
                )
            if heldout.get("ordering_summary"):
                lines.extend(["", f"- **Held-Out Ordering Summary**: {heldout['ordering_summary']}"])

        lines.extend([
            "",
            "## 6. System Limitations",
            "",
            "### 1. Local AST Mutation Scope",
            "- Operator inversions, return replacements, and branch flips verify local conditional coverage (>= 80% kill threshold).",
            "- Local AST mutations do not detect architectural regressions, memory leaks, or asymptotic complexity bugs.",
            "",
            "### 2. Tier 3 Hard Task Invariant Collisions",
            "- Hard-tier edits span parser state machines, lifecycle hooks, and shell completion dispatch.",
            "- Touching core dispatch paths increases conflicts with existing `pallets/click` regression tests, lowering candidate synthesis yield relative to `tier_1_easy`.",
            "",
            "### 3. Target Repository Domain Scope",
            "- Pinning to `pallets/click` exercises synchronous CLI parsing, terminal formatting, and parameter coercion.",
            "- Results do not measure asynchronous concurrency (`asyncio`), ORM query planning, or network I/O.",
            "",
        ])

        return "\n".join(lines)

    def _render_html(
        self,
        metrics: Dict[str, Any],
        candidates: List[TaskCandidate],
        validations: List[TaskValidationRecord],
        benchmarks: List[BenchmarkRecord],
    ) -> str:
        gv = metrics["gate_verification"]
        mut = gv.get("mutation_testing", {})
        syn = metrics["synthesis"]
        models = metrics["models_benchmark"]

        sorted_models = sorted(
            models.items(),
            key=lambda kv: kv[1].get("pass_at_1_pct") if kv[1].get("pass_at_1_pct") is not None else -1.0,
            reverse=True,
        )
        model_rows_html = ""
        for m_name, stats in sorted_models:
            p1_val = stats.get("pass_at_1_pct")
            pass_bar_w = max(0, min(100, int(p1_val))) if p1_val is not None else 0
            p1_label = f"{p1_val}%" if p1_val is not None else "n/a"
            vt = stats.get("valid_tasks_label") or f"{stats.get('valid_tasks', stats.get('task_count', 0))}/{stats.get('total_tasks', stats.get('task_count', 0))}"
            vr = stats.get("valid_runs_label") or f"{stats.get('valid_runs', stats.get('real_patch_count', 0))}/{stats.get('total_runs', stats.get('num_runs', 0))}"
            cov_html = html_lib.escape(f"{vt} tasks · {vr} runs", quote=True)
            regr_val = stats.get("regression_free_pct")
            regr_bar_w = max(0, min(100, int(regr_val))) if regr_val is not None else 0
            regr_label = f"{regr_val}%" if regr_val is not None else "n/a"
            regr_break_val = stats.get("regression_break_rate_pct")
            regr_break_label = f"{regr_break_val}%" if regr_break_val is not None else "n/a"
            syn_val = stats.get("syntax_valid_pct")
            syn_label = f"{syn_val}%" if syn_val is not None else "n/a"
            lat_val = stats.get("avg_latency_seconds")
            lat_label = f"{lat_val}s" if lat_val is not None else "n/a"
            tok_val = stats.get("avg_tokens")
            tok_label = f"{tok_val}" if tok_val is not None else "n/a"
            status_badge = html_lib.escape(str(stats.get("status_badge") or ""), quote=True)
            safe_m_name = html_lib.escape(str(m_name), quote=True)
            badge_html = f' <span class="badge-api-err">{status_badge}</span>' if (stats.get("is_quota_limited") or stats.get("api_error_flagged")) else ""
            model_rows_html += f"""
            <tr>
                <td><span class="mono-bold">{safe_m_name}</span><div class="mono-val">{cov_html}</div>{badge_html}</td>
                <td>
                    <div class="bar-cell">
                        <div class="bar-outer">
                            <div class="bar-inner" style="width: {pass_bar_w}%;"></div>
                        </div>
                        <span class="mono-val">{p1_label}</span>
                    </div>
                </td>
                <td>
                    <div class="bar-cell">
                        <div class="bar-outer">
                            <div class="bar-inner bar-inner-regr" style="width: {regr_bar_w}%;"></div>
                        </div>
                        <span class="mono-val">{regr_label}</span>
                    </div>
                </td>
                <td class="num-cell">{regr_break_label}</td>
                <td class="num-cell">{syn_label}</td>
                <td class="num-cell">{lat_label}</td>
                <td class="num-cell">{tok_label}</td>
            </tr>
            """

        task_rows_html = ""
        v_map = {v.task_id: v for v in validations}
        for c in candidates:
            v_rec = v_map.get(c.task_id)
            is_verified = v_rec and v_rec.passed_all_gates
            status_text = "VERIFIED" if is_verified else "REJECTED"
            status_cls = "status-verified" if is_verified else "status-rejected"
            g1_mark = "PASS" if (v_rec and v_rec.gate_1.passed) else "FAIL"
            g2_mark = "PASS" if (v_rec and v_rec.gate_2.passed) else "FAIL"
            g3_mark = "PASS" if (v_rec and v_rec.gate_3.passed) else "FAIL"

            task_rows_html += f"""
            <tr>
                <td><code>{html_lib.escape(str(c.task_id), quote=True)}</code></td>
                <td><strong>{html_lib.escape(str(c.title), quote=True)}</strong></td>
                <td><span class="pill">{html_lib.escape(str(c.archetype.value), quote=True)}</span></td>
                <td><span class="pill pill-tier">{html_lib.escape(str(c.difficulty.value), quote=True)}</span></td>
                <td class="center-cell mono-val">{g1_mark}</td>
                <td class="center-cell mono-val">{g2_mark}</td>
                <td class="center-cell mono-val">{g3_mark}</td>
                <td class="center-cell"><span class="{status_cls}">{status_text}</span></td>
            </tr>
            """

        # Tier & Archetype breakdown HTML
        def _html_model_th(m_key: str) -> str:
            ms = models.get(m_key, {})
            vt = ms.get("valid_tasks_label") or f"{ms.get('valid_tasks', ms.get('task_count', 0))}/{ms.get('total_tasks', ms.get('task_count', 0))}"
            vr = ms.get("valid_runs_label") or f"{ms.get('valid_runs', ms.get('real_patch_count', 0))}/{ms.get('total_runs', ms.get('num_runs', 0))}"
            tag = " · QUOTA-LIMITED" if ms.get("is_quota_limited") else ""
            return f"<th>{html_lib.escape(f'{m_key} ({vt} tasks, {vr} runs{tag})', quote=True)}</th>"

        arch_matrix = metrics.get("archetype_pass_matrix", {})
        arch_headers = "".join([_html_model_th(str(m)) for m in models.keys()])
        arch_rows = ""
        for a_k, m_scores in arch_matrix.items():
            cells = "".join([f"<td class='num-cell'>{m_scores.get(m) if m_scores.get(m) is not None else 'n/a'}{'%' if m_scores.get(m) is not None else ''}</td>" for m in models.keys()])
            arch_rows += f"<tr><td><strong>{html_lib.escape(str(a_k), quote=True)}</strong></td>{cells}</tr>"

        tier_matrix = metrics.get("difficulty_pass_matrix", {})
        tier_headers = "".join([_html_model_th(str(m)) for m in models.keys()])
        tier_rows = ""
        for t_k, m_scores in tier_matrix.items():
            cells = "".join([f"<td class='num-cell'>{m_scores.get(m) if m_scores.get(m) is not None else 'n/a'}{'%' if m_scores.get(m) is not None else ''}</td>" for m in models.keys()])
            tier_rows += f"<tr><td><strong>{html_lib.escape(str(t_k), quote=True)}</strong></td>{cells}</tr>"

        heldout = metrics.get("heldout_validation") or {}
        heldout_models = heldout.get("models") or {}
        heldout_section_html = ""
        if heldout_models:
            ho_rows = ""
            for m_name, hm in heldout_models.items():
                bt = hm.get("by_tier") or {}
                def _ho_cell(tk: str) -> str:
                    info = bt.get(tk) or {}
                    val = info.get("mean_pass_rate")
                    vt = info.get("valid_tasks", 0)
                    tt = info.get("total_tasks", 0)
                    txt = f"{val}% ({vt}/{tt})" if val is not None else f"n/a ({vt}/{tt})"
                    return f"<td class='num-cell'>{html_lib.escape(txt, quote=True)}</td>"

                mp_val = hm.get("mean_pass_rate")
                mp_txt = f"{mp_val}%" if mp_val is not None else "n/a"
                oh = hm.get("ordering_holds")
                ord_txt = "HOLDS" if oh is True else ("DOES NOT HOLD" if oh is False else "INCOMPLETE COVERAGE")
                cov_txt = f"{hm.get('valid_tasks_label', '0/0')} tasks · {hm.get('valid_runs_label', '0/0')} runs"
                badge_txt = html_lib.escape(str(hm.get("status_badge") or "OK"), quote=True)
                ho_rows += (
                    f"<tr>"
                    f"<td><span class='mono-bold'>{html_lib.escape(str(m_name), quote=True)}</span>"
                    f"<div class='mono-val'>{html_lib.escape(cov_txt, quote=True)}</div></td>"
                    f"<td>{badge_txt}</td>"
                    f"<td class='num-cell'>{html_lib.escape(mp_txt, quote=True)}</td>"
                    f"{_ho_cell('tier_1_easy')}{_ho_cell('tier_2_medium')}{_ho_cell('tier_3_hard')}"
                    f"<td class='center-cell mono-val'>{html_lib.escape(ord_txt, quote=True)}</td>"
                    f"</tr>"
                )
            seeds_txt = html_lib.escape(", ".join(str(s) for s in (heldout.get("seeds") or [])) or "n/a", quote=True)
            ord_sum = html_lib.escape(str(heldout.get("ordering_summary") or ""), quote=True)
            heldout_section_html = f"""
        <div class="section-panel">
            <h2>Held-Out Validation (Seeds {seeds_txt})</h2>
            <p class="desc">Out-of-sample evaluation on frozen calibration tiers. {ord_sum}</p>
            <table>
                <thead>
                    <tr>
                        <th>Model Family</th>
                        <th>Status</th>
                        <th style="text-align: right;">Mean Pass</th>
                        <th style="text-align: right;">Easy</th>
                        <th style="text-align: right;">Medium</th>
                        <th style="text-align: right;">Hard</th>
                        <th class="center-cell">Ordering (E &gt; M &gt; H)</th>
                    </tr>
                </thead>
                <tbody>
                    {ho_rows}
                </tbody>
            </table>
        </div>
"""

        yield_pct = gv.get("verification_yield_pct", 0.0)
        mean_kill_pct = mut.get("mean_mutation_kill_rate_pct", 0.0)

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Benchmark Report &bull; pallets/click Feature Verification</title>
    <style>
        :root {{
            --bg: #09090b;
            --surface: #121215;
            --surface-alt: #18181b;
            --border: #27272a;
            --border-light: #3f3f46;
            --text-main: #f4f4f5;
            --text-muted: #a1a1aa;
            --text-faint: #71717a;
            --accent: #e4e4e7;
            --line: #27272a;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            background: var(--bg);
            color: var(--text-main);
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            font-size: 14px;
            line-height: 1.5;
            padding: 48px 24px;
            -webkit-font-smoothing: antialiased;
        }}
        .container {{
            max-width: 1120px;
            margin: 0 auto;
        }}
        header {{
            border-bottom: 1px solid var(--border);
            padding-bottom: 24px;
            margin-bottom: 40px;
        }}
        .eyebrow {{
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 0.12em;
            color: var(--text-faint);
            font-weight: 600;
            margin-bottom: 8px;
        }}
        h1 {{
            font-size: 26px;
            font-weight: 600;
            letter-spacing: -0.02em;
            color: #ffffff;
            margin-bottom: 12px;
        }}
        .meta-strip {{
            display: flex;
            gap: 24px;
            font-size: 12px;
            color: var(--text-muted);
            font-family: ui-monospace, "SF Mono", Monaco, Consolas, monospace;
        }}
        .kpi-row {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 16px;
            margin-bottom: 36px;
        }}
        .kpi-tile {{
            background: var(--surface);
            border: 1px solid var(--border);
            padding: 20px;
        }}
        .kpi-label {{
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: var(--text-muted);
            margin-bottom: 6px;
        }}
        .kpi-num {{
            font-size: 28px;
            font-weight: 600;
            letter-spacing: -0.02em;
            color: #ffffff;
            font-family: ui-monospace, "SF Mono", Monaco, monospace;
        }}
        .kpi-sub {{
            font-size: 11px;
            color: var(--text-faint);
            margin-top: 4px;
        }}
        .section-panel {{
            background: var(--surface);
            border: 1px solid var(--border);
            margin-bottom: 32px;
            padding: 24px;
        }}
        h2 {{
            font-size: 16px;
            font-weight: 600;
            letter-spacing: -0.01em;
            margin-bottom: 16px;
            color: #ffffff;
            border-bottom: 1px solid var(--border);
            padding-bottom: 10px;
        }}
        p.desc {{
            font-size: 13px;
            color: var(--text-muted);
            margin-bottom: 16px;
        }}
        /* SVG Funnel */
        .funnel-container {{
            margin: 20px 0;
            display: flex;
            align-items: stretch;
            gap: 12px;
            overflow-x: auto;
        }}
        .funnel-stage {{
            flex: 1;
            min-width: 170px;
            background: var(--surface-alt);
            border: 1px solid var(--border);
            padding: 16px;
            text-align: center;
            position: relative;
        }}
        .funnel-stage-num {{
            font-size: 10px;
            text-transform: uppercase;
            color: var(--text-faint);
            margin-bottom: 4px;
        }}
        .funnel-stage-name {{
            font-size: 12px;
            font-weight: 600;
            color: var(--text-main);
            margin-bottom: 8px;
        }}
        .funnel-stage-val {{
            font-size: 24px;
            font-weight: 600;
            font-family: ui-monospace, "SF Mono", Monaco, monospace;
            color: #ffffff;
        }}
        .funnel-stage-sub {{
            font-size: 11px;
            color: var(--text-muted);
            margin-top: 4px;
        }}
        /* Tables */
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            text-align: left;
        }}
        th, td {{
            padding: 10px 14px;
            border-bottom: 1px solid var(--border);
        }}
        th {{
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: var(--text-muted);
            background: var(--surface-alt);
            font-weight: 600;
        }}
        tr:hover td {{
            background: rgba(255, 255, 255, 0.015);
        }}
        .mono-bold {{
            font-family: ui-monospace, "SF Mono", Monaco, monospace;
            font-weight: 600;
            color: #ffffff;
        }}
        .mono-val {{
            font-family: ui-monospace, "SF Mono", Monaco, monospace;
            font-size: 12px;
        }}
        .num-cell {{
            text-align: right;
            font-family: ui-monospace, "SF Mono", Monaco, monospace;
        }}
        .center-cell {{
            text-align: center;
        }}
        /* Progress bars */
        .bar-cell {{
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .bar-outer {{
            flex: 1;
            height: 6px;
            background: var(--border);
            border-radius: 2px;
            overflow: hidden;
            min-width: 60px;
        }}
        .bar-inner {{
            height: 100%;
            background: #ffffff;
        }}
        .bar-inner-regr {{
            background: #a1a1aa;
        }}
        /* Pills & Badges */
        .pill {{
            display: inline-block;
            font-size: 11px;
            font-family: ui-monospace, "SF Mono", Monaco, monospace;
            padding: 2px 6px;
            background: var(--surface-alt);
            border: 1px solid var(--border);
            color: var(--text-muted);
        }}
        .pill-tier {{
            border-color: var(--border-light);
            color: var(--text-main);
        }}
        .status-verified {{
            display: inline-block;
            font-size: 10px;
            font-weight: 700;
            font-family: ui-monospace, "SF Mono", Monaco, monospace;
            padding: 2px 8px;
            background: #18181b;
            color: #ffffff;
            border: 1px solid #3f3f46;
        }}
        .status-rejected {{
            display: inline-block;
            font-size: 10px;
            font-weight: 700;
            font-family: ui-monospace, "SF Mono", Monaco, monospace;
            padding: 2px 8px;
            background: #18181b;
            color: #71717a;
            border: 1px solid #27272a;
        }}
        /* Limitations grid */
        .limitations-grid {{
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 16px;
            margin-top: 16px;
        }}
        .limitation-card {{
            background: var(--surface-alt);
            border: 1px solid var(--border);
            padding: 16px;
        }}
        .limitation-title {{
            font-size: 13px;
            font-weight: 600;
            color: #ffffff;
            margin-bottom: 8px;
        }}
        .limitation-body {{
            font-size: 12px;
            color: var(--text-muted);
            line-height: 1.5;
        }}
        footer {{
            border-top: 1px solid var(--border);
            padding-top: 24px;
            font-size: 11px;
            color: var(--text-faint);
            display: flex;
            justify-content: space-between;
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div class="eyebrow">pallets/click Benchmark Report</div>
            <h1>Feature Task Synthesis &amp; 3-Gate Verification</h1>
            <div class="meta-strip">
                <span>Deterministic Build (Seed {metrics['metadata']['seed']})</span>
                <span>Seed: {metrics['metadata']['seed']}</span>
                <span>Commit: {metrics['metadata']['pinned_commit'][:8]}</span>
            </div>
        </header>

        <!-- KPI Row -->
        <div class="kpi-row">
            <div class="kpi-tile">
                <div class="kpi-label">Synthesized Suite</div>
                <div class="kpi-num">{syn['total_candidates']}</div>
                <div class="kpi-sub">5 Archetypes &bull; 3 Tiers</div>
            </div>
            <div class="kpi-tile">
                <div class="kpi-label">Verification Yield</div>
                <div class="kpi-num">{yield_pct}%</div>
                <div class="kpi-sub">{gv['total_verified']}/{syn['total_candidates']} Tasks Passed 3 Gates</div>
            </div>
            <div class="kpi-tile">
                <div class="kpi-label">Mean Mutation Kill Rate</div>
                <div class="kpi-num">{mean_kill_pct}%</div>
                <div class="kpi-sub">{mut.get('killed_mutants', 0)}/{mut.get('total_mutants', 0)} Mutants Killed</div>
            </div>
            <div class="kpi-tile">
                <div class="kpi-label">Evaluated Models</div>
                <div class="kpi-num">{len(models)}</div>
                <div class="kpi-sub">Blind Pass@1 Runs</div>
            </div>
        </div>

        <!-- 3-Gate Funnel -->
        <div class="section-panel">
            <h2>3-Gate Verification Yield Funnel</h2>
            <p class="desc">Candidate progression across Gate 1 (F2P), Gate 2 (correctness + 0 regressions), and Gate 3 (mutation kill).</p>
            <div class="funnel-container">
                <div class="funnel-stage">
                    <div class="funnel-stage-num">Stage 0</div>
                    <div class="funnel-stage-name">Candidates</div>
                    <div class="funnel-stage-val">{gv['candidates_generated']}</div>
                    <div class="funnel-stage-sub">100% of Total</div>
                </div>
                <div class="funnel-stage">
                    <div class="funnel-stage-num">Gate 1</div>
                    <div class="funnel-stage-name">F2P Invariance</div>
                    <div class="funnel-stage-val">{gv['gate_1_passed']}</div>
                    <div class="funnel-stage-sub">{round(gv['gate_1_passed'] / max(1, gv['candidates_generated']) * 100, 1)}% Yield</div>
                </div>
                <div class="funnel-stage">
                    <div class="funnel-stage-num">Gate 2</div>
                    <div class="funnel-stage-name">Solution Verified</div>
                    <div class="funnel-stage-val">{gv['gate_2_passed']}</div>
                    <div class="funnel-stage-sub">{round(gv['gate_2_passed'] / max(1, gv['candidates_generated']) * 100, 1)}% Yield</div>
                </div>
                <div class="funnel-stage">
                    <div class="funnel-stage-num">Gate 3</div>
                    <div class="funnel-stage-name">Mutant Killed</div>
                    <div class="funnel-stage-val">{gv['gate_3_passed']}</div>
                    <div class="funnel-stage-sub">{round(gv['gate_3_passed'] / max(1, gv['candidates_generated']) * 100, 1)}% Yield</div>
                </div>
                <div class="funnel-stage" style="border-color: #52525b;">
                    <div class="funnel-stage-num">Verified</div>
                    <div class="funnel-stage-name">Benchmark Suite</div>
                    <div class="funnel-stage-val">{gv['total_verified']}</div>
                    <div class="funnel-stage-sub">{yield_pct}% Yield</div>
                </div>
            </div>
        </div>

        <!-- Leaderboard -->
        <div class="section-panel">
            <h2>Multi-LLM Benchmark Leaderboard</h2>
            <p class="desc">Blind evaluation on verified tasks. Models receive specification.md and target source files only.</p>
            <table>
                <thead>
                    <tr>
                        <th>Model Family</th>
                        <th style="min-width: 160px;">Pass@1</th>
                        <th style="min-width: 160px;">Regression-Free</th>
                        <th style="text-align: right;">Regr-Break</th>
                        <th style="text-align: right;">Syntax Valid</th>
                        <th style="text-align: right;">Avg Latency</th>
                        <th style="text-align: right;">Avg Tokens</th>
                    </tr>
                </thead>
                <tbody>
                    {model_rows_html}
                </tbody>
            </table>
        </div>

        <!-- Matrices -->
        <div class="section-panel">
            <h2>Performance by Behavioral Archetype (Pass@1 %)</h2>
            <table>
                <thead>
                    <tr>
                        <th>Behavioral Archetype</th>
                        {arch_headers}
                    </tr>
                </thead>
                <tbody>
                    {arch_rows}
                </tbody>
            </table>
        </div>

        <div class="section-panel">
            <h2>Performance by Difficulty Tier (Pass@1 %)</h2>
            <table>
                <thead>
                    <tr>
                        <th>Difficulty Tier</th>
                        {tier_headers}
                    </tr>
                </thead>
                <tbody>
                    {tier_rows}
                </tbody>
            </table>
        </div>

        {heldout_section_html}

        <!-- Task Ledger -->
        <div class="section-panel">
            <h2>Verified Task Ledger & Gate Log</h2>
            <table>
                <thead>
                    <tr>
                        <th>Task ID</th>
                        <th>Feature Title</th>
                        <th>Archetype</th>
                        <th>Tier</th>
                        <th class="center-cell">Gate 1</th>
                        <th class="center-cell">Gate 2</th>
                        <th class="center-cell">Gate 3</th>
                        <th class="center-cell">Status</th>
                    </tr>
                </thead>
                <tbody>
                    {task_rows_html}
                </tbody>
            </table>
        </div>

        <!-- Limitations -->
        <div class="section-panel">
            <h2>System Limitations</h2>
            <p class="desc">Measured failure modes and scope boundaries for task synthesis and verification.</p>
            <div class="limitations-grid">
                <div class="limitation-card">
                    <div class="limitation-title">1. Local AST Mutation Scope</div>
                    <div class="limitation-body">
                        Operator and return mutations enforce local logic coverage (&ge;80% kill rate) but do not detect architectural issues or memory leaks.
                    </div>
                </div>
                <div class="limitation-card">
                    <div class="limitation-title">2. Tier 3 Hard Task Invariant Collisions</div>
                    <div class="limitation-body">
                        Hard-tier edits across parser state machines and lifecycle hooks can conflict with existing Click regression tests, lowering candidate synthesis yield.
                    </div>
                </div>
                <div class="limitation-card">
                    <div class="limitation-title">3. Target Repository Domain Scope</div>
                    <div class="limitation-body">
                        Pinning to <code>pallets/click</code> exercises synchronous CLI parsing, terminal formatting, and parameter coercion rather than async concurrency or network I/O.
                    </div>
                </div>
            </div>
        </div>

        <footer>
            <span>click-bench-gen</span>
            <span>pallets/click @ {metrics['metadata']['pinned_commit'][:7]}</span>
        </footer>
    </div>
</body>
</html>
"""
        return html
