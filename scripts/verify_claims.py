#!/usr/bin/env python3
"""Fail-closed truth gate cross-checking all published claims against disk evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import List, Optional, Tuple


def check_release_placeholders(root: Path, release: bool) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for unresolved submission placeholders."""
    errs: List[str] = []
    warns: List[str] = []
    for p_doc in ("README.md", "DEMO_SCRIPT.md"):
        doc_path = root / p_doc
        if not doc_path.is_file():
            continue
        doc_txt = doc_path.read_text(encoding="utf-8")
        if "<PASTE_VIDEO_URL>" in doc_txt:
            msg = f"{p_doc} still contains '<PASTE_VIDEO_URL>': demo video URL is still a placeholder; run with --release before submitting"
            if release:
                errs.append(msg)
            else:
                warns.append("WARNING: demo video URL is still a placeholder; run with --release before submitting")
    return errs, warns


def main(argv: Optional[List[str]] = None, root_override: Optional[Path] = None) -> int:
    parser = argparse.ArgumentParser(description="Fail-closed truth gate cross-checking all published claims against disk evidence.")
    parser.add_argument(
        "--release",
        action="store_true",
        help="Strict pre-submission mode: fail if demo video placeholder (<PASTE_VIDEO_URL>) is still present (also enabled by RELEASE=1).",
    )
    args = parser.parse_args(argv)
    release_mode = bool(args.release or os.environ.get("RELEASE", "").strip() == "1")

    root = root_override or Path(__file__).resolve().parent.parent
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Harbor lint & exact contiguous task-ID set (task_001..task_019)
    expected_ids = {f"task_{i:03d}" for i in range(1, 20)}
    for sub_name in ("candidates", "verified", "evidence", "harbor_runs"):
        sub_dir = root / "artifacts" / sub_name
        found_ids = {p.name for p in sub_dir.iterdir() if p.is_dir()} if sub_dir.is_dir() else set()
        if found_ids != expected_ids:
            errors.append(f"artifacts/{sub_name} task set mismatch: {sorted(found_ids)} != {sorted(expected_ids)}")

    task_dirs = sorted((root / "artifacts" / "verified").glob("task_*"))
    if len(task_dirs) != 19:
        errors.append(f"Expected 19 verified tasks, found {len(task_dirs)}")

    harbor_bin = Path(sys.executable).parent / "harbor"
    harbor_cmd = str(harbor_bin) if harbor_bin.exists() else "harbor"
    lint_res = subprocess.run(
        [harbor_cmd, "lint", *[str(d) for d in task_dirs]],
        capture_output=True,
        text=True,
    )
    if lint_res.returncode != 0 or lint_res.stdout.strip():
        errors.append(f"harbor lint failed or had findings:\n{lint_res.stdout}\n{lint_res.stderr}")

    # 2. Verify raw Harbor reward.txt (nop=0.0, oracle=1.0), logs, and mutant breakdowns
    total_muts = 0
    killed_muts = 0
    per_task_stats: dict[str, tuple[int, int, float]] = {}

    for tdir in task_dirs:
        tid = tdir.name
        ev_dir = root / "artifacts" / "evidence" / tid
        pub_ev_dir = root / "public" / "evidence" / tid

        for base_dir in (ev_dir, pub_ev_dir):
            nop_rf = base_dir / "reward_nop.txt"
            ora_rf = base_dir / "reward_oracle.txt"
            nop_log = base_dir / "nop_stdout.log"
            ora_log = base_dir / "oracle_stdout.log"
            mut_patch = base_dir / "mutant.patch"
            if not nop_rf.is_file() or nop_rf.read_text(encoding="utf-8") != "0\n":
                errors.append(f"{base_dir}/reward_nop.txt missing or != '0\\n'")
            if not ora_rf.is_file() or ora_rf.read_text(encoding="utf-8") != "1\n":
                errors.append(f"{base_dir}/reward_oracle.txt missing or != '1\\n'")
            if not nop_log.is_file() or not ora_log.is_file():
                errors.append(f"{base_dir} missing Harbor stdout log(s)")
            if not mut_patch.is_file() or len(mut_patch.read_text().splitlines()) > 40:
                errors.append(f"{base_dir}/mutant.patch missing or exceeds 40 lines")

        mb_file = ev_dir / "mutant_breakdown.json"
        if not mb_file.is_file():
            errors.append(f"Missing {mb_file}")
            continue
        mb = json.loads(mb_file.read_text(encoding="utf-8"))
        t_mut = int(mb["total_mutants"])
        k_mut = int(mb["killed_mutants"])
        k_rate = float(mb["kill_rate"])
        if t_mut <= 0 or k_rate < 0.85:
            errors.append(f"{tid} mutant kill rate {k_rate:.3f} below 0.85 threshold")
        for m_row in mb.get("mutants", []):
            if not m_row.get("killed") and m_row.get("reason") not in ("equivalent_mutant", "test_gap"):
                errors.append(f"{tid} survivor {m_row.get('id')} missing valid reason in mutant_breakdown.json")
        total_muts += t_mut
        killed_muts += k_mut
        per_task_stats[tid] = (k_mut, t_mut, round(100.0 * k_mut / t_mut, 1))

        # Check validation_record.json gate_3 matches mutant_breakdown.json & 3x oracle runs passed
        for vr_dir in (root / "artifacts" / "verified" / tid, root / "artifacts" / "candidates" / tid):
            vr_file = vr_dir / "validation_record.json"
            if not vr_file.is_file():
                errors.append(f"Missing {vr_file}")
                continue
            vr = json.loads(vr_file.read_text(encoding="utf-8"))
            g3d = (vr.get("gate_3") or {}).get("details") or {}
            if g3d.get("total_mutants") != t_mut or g3d.get("killed_mutants") != k_mut:
                errors.append(f"{vr_file} gate_3 {g3d.get('killed_mutants')}/{g3d.get('total_mutants')} != {k_mut}/{t_mut}")
            o_runs = vr.get("oracle_runs") or []
            if len(o_runs) != 3 or not all(r.get("passed") and r.get("reward") == 1.0 for r in o_runs):
                errors.append(f"{vr_file} expected 3x passing oracle_runs, got {o_runs}")

    agg_pct = round(100.0 * killed_muts / total_muts, 1) if total_muts else 0.0
    if agg_pct < 96.0:
        errors.append(f"Aggregate mutant kill rate {agg_pct}% below >=96.0% threshold")

    # 3. Cross-check public/data/tasks.json, public/data/metrics.json & public/data/benchmark.json
    pub_tasks = json.loads((root / "public" / "data" / "tasks.json").read_text(encoding="utf-8"))
    if len(pub_tasks) != 19:
        errors.append(f"public/data/tasks.json has {len(pub_tasks)} tasks, expected 19")
    exp_by_arch: dict[str, list[int]] = {}
    exp_by_diff: dict[str, list[int]] = {}
    exp_tier_counts: dict[str, int] = {}
    for row in pub_tasks:
        tid = row["task_id"]
        exp_k, exp_t, exp_pct = per_task_stats[tid]
        if row.get("killed_mutants") != exp_k or row.get("total_mutants") != exp_t:
            errors.append(f"tasks.json mismatch for {tid}: {row.get('killed_mutants')}/{row.get('total_mutants')} != {exp_k}/{exp_t}")
        if float(row.get("harbor_nop_reward", -1)) != 0.0 or float(row.get("harbor_oracle_reward", -1)) != 1.0:
            errors.append(f"tasks.json Harbor rewards invalid for {tid}")
        arch = row.get("archetype", "unknown")
        diff = row.get("difficulty", "unknown")
        exp_tier_counts[diff] = exp_tier_counts.get(diff, 0) + 1
        exp_by_arch.setdefault(arch, [0, 0])
        exp_by_arch[arch][0] += exp_k
        exp_by_arch[arch][1] += exp_t
        exp_by_diff.setdefault(diff, [0, 0])
        exp_by_diff[diff][0] += exp_k
        exp_by_diff[diff][1] += exp_t

    pub_metrics = json.loads((root / "public" / "data" / "metrics.json").read_text(encoding="utf-8"))
    art_metrics = json.loads((root / "artifacts" / "reports" / "metrics.json").read_text(encoding="utf-8"))
    for label, m_obj in (("public/data/metrics.json", pub_metrics), ("artifacts/reports/metrics.json", art_metrics)):
        syn_diff = (m_obj.get("synthesis") or {}).get("difficulty_distribution", {})
        if syn_diff != exp_tier_counts:
            errors.append(f"{label} difficulty_distribution {syn_diff} != {exp_tier_counts}")
        gv = m_obj.get("gate_verification", {})
        mut_t = gv.get("mutation_testing", {})
        if gv.get("total_mutants") != total_muts or gv.get("killed_mutants") != killed_muts:
            errors.append(f"{label} gv totals {gv.get('killed_mutants')}/{gv.get('total_mutants')} != {killed_muts}/{total_muts}")
        if mut_t.get("total_mutants") != total_muts or mut_t.get("killed_mutants") != killed_muts:
            errors.append(f"{label} mutation_testing totals {mut_t.get('killed_mutants')}/{mut_t.get('total_mutants')} != {killed_muts}/{total_muts}")
        by_task = mut_t.get("by_task", {})
        for tid, (exp_k, exp_t, _) in per_task_stats.items():
            t_entry = by_task.get(tid, {})
            if t_entry.get("killed_mutants") != exp_k or t_entry.get("total_mutants") != exp_t:
                errors.append(f"{label} by_task[{tid}] {t_entry.get('killed_mutants')}/{t_entry.get('total_mutants')} != {exp_k}/{exp_t}")
        for grp_name, expected_grp in (("by_archetype", exp_by_arch), ("by_difficulty", exp_by_diff)):
            actual_grp = mut_t.get(grp_name, {})
            for grp_key, (exp_k, exp_t) in expected_grp.items():
                g_entry = actual_grp.get(grp_key, {})
                if g_entry.get("killed_mutants") != exp_k or g_entry.get("total_mutants") != exp_t:
                    errors.append(f"{label} {grp_name}[{grp_key}] {g_entry.get('killed_mutants')}/{g_entry.get('total_mutants')} != {exp_k}/{exp_t}")
        legacy_cache_key = "five_" + "gate_cache"
        if legacy_cache_key in gv:
            errors.append(f"{label} still contains legacy key '{legacy_cache_key}'")
        fg_cache = gv.get("four_gate_cache", {})
        if (
            fg_cache.get("tasks_cached") != 19
            or fg_cache.get("gate_0_security_passed") != 19
            or fg_cache.get("gate_1_nop_passed") != 19
            or fg_cache.get("gate_2_oracle_passed") != 19
            or fg_cache.get("gate_2_regression_passed") != 19
            or fg_cache.get("gate_3_mutation_passed") != 19
            or fg_cache.get("killed_mutants") != killed_muts
            or fg_cache.get("total_mutants") != total_muts
        ):
            errors.append(f"{label} four_gate_cache incomplete or mismatched: {fg_cache}")

    pub_bench = json.loads((root / "public" / "data" / "benchmark.json").read_text(encoding="utf-8"))
    models_bench = pub_bench.get("models_benchmark", {})
    if models_bench != pub_metrics.get("models_benchmark", {}):
        errors.append("public/data/benchmark.json models_benchmark does not match public/data/metrics.json")
    if not pub_bench.get("metric_definitions") or not pub_metrics.get("metric_definitions"):
        errors.append("Missing metric_definitions in benchmark.json or metrics.json")
    for m_key, m_stats in models_bench.items():
        n_runs = int(m_stats.get("num_runs", 0))
        api_errs = int(m_stats.get("api_error_count", 0))
        real_cnt = int(m_stats.get("real_patch_count", -1))
        valid_runs = int(m_stats.get("valid_runs", -1))
        total_runs = int(m_stats.get("total_runs", -1))
        valid_tasks = int(m_stats.get("valid_tasks", -1))
        total_tasks = int(m_stats.get("total_tasks", -1))
        if real_cnt + api_errs != n_runs:
            errors.append(f"benchmark.json {m_key}: real_patch_count ({real_cnt}) + api_error_count ({api_errs}) != num_runs ({n_runs})")
        if valid_runs != real_cnt or total_runs != n_runs:
            errors.append(f"benchmark.json {m_key}: valid_runs/total_runs ({valid_runs}/{total_runs}) != {real_cnt}/{n_runs}")
        if total_tasks != 19 or not (0 <= valid_tasks <= total_tasks):
            errors.append(f"benchmark.json {m_key}: invalid valid_tasks/total_tasks ({valid_tasks}/{total_tasks})")
        if valid_tasks > 0 and m_stats.get("mean_pass_rate") is None:
            errors.append(f"benchmark.json {m_key}: mean_pass_rate is null despite {valid_tasks} valid tasks")
        expected_ql = bool(api_errs > 0 or valid_tasks < total_tasks)
        if bool(m_stats.get("is_quota_limited")) != expected_ql:
            errors.append(f"benchmark.json {m_key}: is_quota_limited mismatch")
        if expected_ql and not str(m_stats.get("status_badge", "")).startswith(f"QUOTA-LIMITED: {valid_tasks}/{total_tasks}"):
            errors.append(f"benchmark.json {m_key}: unexpected status_badge {m_stats.get('status_badge')!r}")
        if real_cnt == 0 and (m_stats.get("syntax_valid") is not None or m_stats.get("regression_free") is not None):
            errors.append(f"benchmark.json {m_key}: expected null syntax_valid/regression_free when real_patch_count == 0")

    # 4. Verify strict CSP & self-hosted assets & zero stale "100% Mutation Kill" claims
    headers_text = (root / "public" / "_headers").read_text(encoding="utf-8")
    if "'unsafe-inline'" in headers_text or "'unsafe-eval'" in headers_text or "cdn.jsdelivr.net" in headers_text:
        errors.append("public/_headers violates strict 'self'-only CSP")

    pub_html = (root / "public" / "index.html").read_text(encoding="utf-8")
    if re.search(r"<script(?![^>]*\bsrc=)[^>]*>", pub_html) or re.search(r"<style[^>]*>", pub_html):
        errors.append("public/index.html contains inline <script> or <style>")
    if "Zero-Trust Task Factory" in pub_html:
        errors.append("public/index.html still contains old branding")
    if agg_pct < 100.0 and "100% Mutation Kill" in pub_html:
        errors.append("public/index.html falsely claims 100% Mutation Kill")

    if (root / "public" / "data" / "presets_audit.json").exists():
        errors.append("public/data/presets_audit.json must be deleted")

    # 4b. Verify public/data/tasks_full.json matches disk files and evidence byte-for-byte
    tasks_full_path = root / "public" / "data" / "tasks_full.json"
    if not tasks_full_path.is_file():
        errors.append("Missing public/data/tasks_full.json")
    else:
        tasks_full = json.loads(tasks_full_path.read_text(encoding="utf-8"))
        if [t.get("task_id") for t in tasks_full] != sorted(expected_ids):
            errors.append("public/data/tasks_full.json task_id ordering/count mismatch")
        for entry in tasks_full:
            tid = entry["task_id"]
            tdir = root / "artifacts" / "verified" / tid
            ev_dir = root / "artifacts" / "evidence" / tid
            for fobj in entry.get("files", []):
                disk_f = tdir / fobj["path"]
                if not disk_f.is_file() or disk_f.read_text(encoding="utf-8") != fobj["content"]:
                    errors.append(f"tasks_full.json file mismatch for {tid}/{fobj['path']}")
            ev = entry.get("evidence", {})
            if ev.get("reward_nop") != (ev_dir / "reward_nop.txt").read_text(encoding="utf-8"):
                errors.append(f"tasks_full.json reward_nop mismatch for {tid}")
            if ev.get("reward_oracle") != (ev_dir / "reward_oracle.txt").read_text(encoding="utf-8"):
                errors.append(f"tasks_full.json reward_oracle mismatch for {tid}")
            if ev.get("nop_stdout") != (ev_dir / "nop_stdout.log").read_text(encoding="utf-8"):
                errors.append(f"tasks_full.json nop_stdout mismatch for {tid}")
            if ev.get("oracle_stdout") != (ev_dir / "oracle_stdout.log").read_text(encoding="utf-8"):
                errors.append(f"tasks_full.json oracle_stdout mismatch for {tid}")
            gates = entry.get("gates", {})
            exp_k, exp_t, exp_pct = per_task_stats[tid]
            g0 = gates.get("gate_0_security", {})
            g1 = gates.get("gate_1_nop", {})
            g2 = gates.get("gate_2_oracle", {})
            g3 = gates.get("gate_3_mutation", {})
            legacy_reg_key = "gate_3_" + "regression"
            legacy_mut_key = "gate_4_" + "mutation"
            if legacy_reg_key in gates or legacy_mut_key in gates:
                errors.append(f"tasks_full.json still contains legacy 5-gate keys for {tid}")
            if g0.get("security_scan") != "PASSED" or g0.get("passed") is not True:
                errors.append(f"tasks_full.json gate_0_security invalid for {tid}")
            if not g1.get("passed") or g1.get("reward") != "0":
                errors.append(f"tasks_full.json gate_1_nop invalid for {tid}")
            if not g2.get("passed") or g2.get("reward") != "1":
                errors.append(f"tasks_full.json gate_2_oracle invalid for {tid}")
            if not g2.get("regression_passed") or not g2.get("fail_to_pass") or not g2.get("pass_to_pass"):
                errors.append(f"tasks_full.json gate_2_oracle regression sub-results invalid for {tid}")
            if not g3.get("passed") or g3.get("killed_mutants") != exp_k or g3.get("total_mutants") != exp_t or g3.get("kill_rate_pct") != exp_pct:
                errors.append(f"tasks_full.json gate_3_mutation mismatch for {tid}")

    # 5. Verify clean Harbor ZIP & SHA256SUMS.txt
    zip_path = root / "public" / "harbor_click_benchmark.zip"
    sums_text = (root / "public" / "SHA256SUMS.txt").read_text(encoding="utf-8")
    actual_zip_sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if f"{actual_zip_sha}  harbor_click_benchmark.zip" not in sums_text:
        errors.append("public/SHA256SUMS.txt does not match public/harbor_click_benchmark.zip")

    allowed_top = {"instruction.md", "task.toml", "environment", "solution", "tests"}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.namelist():
            parts = Path(member).parts
            if len(parts) < 2 or not parts[0].startswith("task_") or parts[1] not in allowed_top:
                errors.append(f"Unexpected entry in harbor_click_benchmark.zip: {member}")

    # 6. Verify README.md, EVALUATE.md & root Dockerfile consistency
    readme_text = (root / "README.md").read_text(encoding="utf-8")
    if agg_pct < 100.0 and "100% mutation kill" in readme_text.lower():
        errors.append("README.md falsely claims 100% mutation kill")
    if "Zero-Trust Task Factory" in readme_text:
        errors.append("README.md still contains old branding")
    if f"{killed_muts} / {total_muts}" not in readme_text:
        errors.append(f"README.md missing exact aggregate mutant ratio '{killed_muts} / {total_muts}'")

    flash_main = models_bench.get("gemini:gemini-3.5-flash", {})
    flash_lite = models_bench.get("gemini:gemini-3.5-flash-lite", {})
    readme_plain = readme_text.replace("`", "")
    for model_tag, m_stats in (("gemini-3.5-flash", flash_main), ("gemini-3.5-flash-lite", flash_lite)):
        if not m_stats:
            continue
        for tok_val in (
            f"{m_stats['mean_pass_rate']}%",
            f"{m_stats['pass_at_1_rate']}%",
            f"{m_stats['pass_at_3_rate']}%",
            f"{m_stats['syntax_valid']}%",
            f"{m_stats['regression_free']}%",
            f"{m_stats['avg_latency_seconds']}s",
            f"{int(m_stats['total_tokens']):,}",
            f"{int(m_stats['real_patch_count'])} non-API-error runs",
            f"{m_stats['valid_tasks_label']} valid tasks",
            f"{m_stats['valid_runs_label']} valid runs",
        ):
            if tok_val not in readme_plain:
                errors.append(f"README.md missing {model_tag} benchmark stat '{tok_val}'")
        if m_stats.get("is_quota_limited") and m_stats.get("status_badge") not in readme_plain:
            errors.append(f"README.md missing quota badge {m_stats.get('status_badge')!r} for {model_tag}")

    for req_metric_phrase in ("## Metrics", "seed 42 only", "average of seeds 42, 43, 44"):
        if req_metric_phrase.lower() not in readme_plain.lower():
            errors.append(f"README.md missing Metrics definition phrase: {req_metric_phrase!r}")

    # 6b. Verify held-out validation parity across metrics.json, public/data/benchmark.json, and README.md
    ho_metrics = art_metrics.get("heldout_validation") or {}
    ho_pub_metrics = pub_metrics.get("heldout_validation") or {}
    ho_bench = pub_bench.get("heldout_validation") or {}
    if ho_metrics != ho_pub_metrics or ho_metrics != ho_bench:
        errors.append("heldout_validation diverges across artifacts/reports/metrics.json, public/data/metrics.json, and public/data/benchmark.json")
    ho_models = ho_metrics.get("models") or {}
    for ho_tag, ho_stats in (("gemini-3.5-flash-lite", ho_models.get("gemini:gemini-3.5-flash-lite")), ("gemini-3.5-flash", ho_models.get("gemini:gemini-3.5-flash"))):
        if not ho_stats:
            errors.append(f"heldout_validation missing {ho_tag}")
            continue
        if ho_stats.get("mean_pass_rate") is not None:
            if f"{ho_stats['mean_pass_rate']}%" not in readme_plain:
                errors.append(f"README.md missing held-out mean pass {ho_stats['mean_pass_rate']}% for {ho_tag}")
            bt = ho_stats.get("by_tier") or {}
            for tk in ("tier_1_easy", "tier_2_medium", "tier_3_hard"):
                t_rate = (bt.get(tk) or {}).get("mean_pass_rate")
                if t_rate is not None and f"{t_rate}%" not in readme_plain:
                    errors.append(f"README.md missing held-out {tk} rate {t_rate}% for {ho_tag}")
        elif ho_stats.get("is_quota_limited") and ho_stats.get("status_badge") not in readme_plain:
            errors.append(f"README.md missing held-out quota badge {ho_stats.get('status_badge')!r} for {ho_tag}")

    easy_n = exp_tier_counts.get("tier_1_easy", 0)
    med_n = exp_tier_counts.get("tier_2_medium", 0)
    hard_n = exp_tier_counts.get("tier_3_hard", 0)
    tier_dist_phrase = f"{easy_n} easy, {med_n} medium, {hard_n} hard"
    if tier_dist_phrase not in readme_plain.lower():
        errors.append(f"README.md missing exact tier distribution '{tier_dist_phrase}'")
    if "0.9" not in readme_plain or "0.1" not in readme_plain:
        errors.append("README.md missing retiering thresholds (0.9 / 0.1)")

    for doc_name in ("README.md", "TECHNICAL.md", "EVALUATE.md", "DEMO_SCRIPT.md", "public/index.html"):
        doc_plain = (root / doc_name).read_text(encoding="utf-8").replace("`", "").lower()
        if "both models pass 100" in doc_plain or "both gemini models pass 100" in doc_plain:
            errors.append(f"{doc_name} contains outdated 'both models pass 100%' claim")

    eval_text = (root / "EVALUATE.md").read_text(encoding="utf-8")
    if f"{killed_muts} / {total_muts}" not in eval_text or f"{agg_pct}%" not in eval_text:
        errors.append(f"EVALUATE.md missing exact mutant metrics '{killed_muts} / {total_muts}' ({agg_pct}%)")

    root_dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    if "COPY target_repo" in root_dockerfile:
        errors.append("Root Dockerfile must not COPY target_repo/ (not tracked in Git)")
    task1_toml = (root / "artifacts" / "verified" / "task_001" / "task.toml").read_text(encoding="utf-8")
    m_commit = re.search(r'base_commit\s*=\s*"([0-9a-f]{40})"', task1_toml)
    if not m_commit or m_commit.group(1) not in root_dockerfile:
        errors.append("Root Dockerfile missing pinned base_commit from artifacts/verified/task_001/task.toml")

    # 7. Verify 7+ distinct archetypes, funnel telemetry parity, DEMO_SCRIPT.md, and strict CSP/DOM hygiene
    tasks_summary_path = root / "public" / "data" / "tasks.json"
    if not tasks_summary_path.exists():
        errors.append("Missing public/data/tasks.json")
    else:
        tasks_summary = json.loads(tasks_summary_path.read_text(encoding="utf-8"))
        distinct_archetypes = {t.get("archetype") for t in tasks_summary if t.get("archetype")}
        if len(distinct_archetypes) < 7:
            errors.append(f"Expected >= 7 distinct archetypes in tasks.json, found {len(distinct_archetypes)}")

    art_funnel_path = root / "artifacts" / "reports" / "funnel.json"
    pub_funnel_path = root / "public" / "data" / "funnel.json"
    if not art_funnel_path.exists() or not pub_funnel_path.exists():
        errors.append("Missing artifacts/reports/funnel.json or public/data/funnel.json")
    else:
        art_funnel = json.loads(art_funnel_path.read_text(encoding="utf-8"))
        pub_funnel = json.loads(pub_funnel_path.read_text(encoding="utf-8"))
        if art_funnel.get("grounded_llm_stages") != pub_funnel.get("grounded_llm_stages"):
            errors.append("public/data/funnel.json grounded_llm_stages diverges from artifacts/reports/funnel.json")
        if int(pub_funnel.get("ast_curated_verified", 0)) != 19:
            errors.append(f"funnel.json ast_curated_verified={pub_funnel.get('ast_curated_verified')} != 19")

    demo_script = root / "DEMO_SCRIPT.md"
    if not demo_script.exists() or not demo_script.read_text(encoding="utf-8").strip():
        errors.append("DEMO_SCRIPT.md is missing or empty")

    # 8. Strict submission & consistency guards: video placeholder (release-only fail / default loud warning),
    #    no forbidden legacy terms/keys, no "* 2.*" macOS iCloud duplicates in repo or archives, and README tier table parity.
    ph_errs, ph_warns = check_release_placeholders(root, release=release_mode)
    errors.extend(ph_errs)
    warnings.extend(ph_warns)

    forbidden_tokens = (
        "line-" + "scoped",
        "five_" + "gate",
        "gate_" + "4",
        "gate_3_" + "regression",
        "5-" + "gate",
        "five-" + "gate",
    )
    scan_dirs = [root / "src", root / "scripts", root / "public", root / "artifacts" / "reports"]
    scan_files = [root / f for f in ("README.md", "TECHNICAL.md", "EVALUATE.md", "DEMO_SCRIPT.md", "SECURITY.md") if (root / f).is_file()]
    for s_dir in scan_dirs:
        if s_dir.is_dir():
            for fp in s_dir.rglob("*"):
                if fp.is_file() and fp.suffix in {".py", ".js", ".html", ".css", ".md", ".json"} and fp.resolve() != Path(__file__).resolve():
                    scan_files.append(fp)
    for fp in scan_files:
        txt = fp.read_text(encoding="utf-8", errors="ignore").lower()
        for tok in forbidden_tokens:
            if tok in txt:
                errors.append(f"Stale '{tok}' terminology found in {fp.relative_to(root)}")

    for p in root.rglob("* 2.*"):
        if ".git" in p.parts or ".venv" in p.parts:
            continue
        errors.append(f"macOS iCloud conflict duplicate present on disk: {p.relative_to(root)}")

    clean_zip = root.parent / "click-bench-gen-clean.zip"
    for z_cand in (zip_path, clean_zip):
        if z_cand.is_file():
            with zipfile.ZipFile(z_cand, "r") as zf_chk:
                for member in zf_chk.namelist():
                    if " 2." in Path(member).name:
                        errors.append(f"Duplicate '* 2.*' entry packaged inside {z_cand.name}: {member}")

    # Verify calibration per-tier mean rates in README.md match metrics.json
    diff_mean = art_metrics.get("difficulty_mean_pass_matrix") or {}
    for m_tag, full_m in (("gemini-3.5-flash-lite", "gemini:gemini-3.5-flash-lite"), ("gemini-3.5-flash", "gemini:gemini-3.5-flash")):
        for tk in ("tier_1_easy", "tier_2_medium", "tier_3_hard"):
            t_v = (diff_mean.get(tk) or {}).get(full_m)
            if t_v is not None and f"{t_v}%" not in readme_plain:
                errors.append(f"README.md missing calibration {tk} mean {t_v}% for {m_tag}")

    for js_rel in ("src/click_bench/static/app.js", "public/app.js"):
        js_path = root / js_rel
        if not js_path.exists():
            errors.append(f"Missing JS asset: {js_rel}")
        else:
            js_text = js_path.read_text(encoding="utf-8")
            if re.search(r"\.(innerHTML|outerHTML)\s*[+=]=", js_text) or re.search(r"\.(innerHTML|outerHTML)\s*=", js_text):
                errors.append(f"Forbidden innerHTML/outerHTML assignment detected in {js_rel}")

    for html_rel in ("src/click_bench/static/index.html", "public/index.html"):
        html_path = root / html_rel
        if not html_path.exists():
            errors.append(f"Missing HTML asset: {html_rel}")
        else:
            html_text = html_path.read_text(encoding="utf-8")
            if re.search(r"<style\b|\bstyle=", html_text, re.IGNORECASE):
                errors.append(f"Inline style detected in {html_rel} (violates strict CSP)")

    for w in warnings:
        print(w, flush=True)

    if errors:
        print("VERIFY_CLAIMS FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"VERIFY_CLAIMS PASSED: {len(task_dirs)} tasks | 0 harbor lint findings | "
        f"Harbor nop=0.0/oracle=1.0 | {killed_muts}/{total_muts} mutants killed ({agg_pct}%) | "
        f"zip_sha256={actual_zip_sha[:12]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
