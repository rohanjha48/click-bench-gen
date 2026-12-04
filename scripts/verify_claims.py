#!/usr/bin/env python3
"""Fail-closed truth gate cross-checking all published claims against disk evidence."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    errors: list[str] = []

    # 1. Harbor lint must report 0 findings across all 15 verified tasks
    task_dirs = sorted((root / "artifacts" / "verified").glob("task_*"))
    if len(task_dirs) != 15:
        errors.append(f"Expected 15 verified tasks, found {len(task_dirs)}")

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
            if not nop_rf.is_file() or nop_rf.read_text().strip() not in ("0", "0.0"):
                errors.append(f"{base_dir}/reward_nop.txt missing or != 0")
            if not ora_rf.is_file() or ora_rf.read_text().strip() not in ("1", "1.0"):
                errors.append(f"{base_dir}/reward_oracle.txt missing or != 1")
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
        total_muts += t_mut
        killed_muts += k_mut
        per_task_stats[tid] = (k_mut, t_mut, round(100.0 * k_mut / t_mut, 1))

    agg_pct = round(100.0 * killed_muts / total_muts, 1) if total_muts else 0.0

    # 3. Cross-check public/data/tasks.json & public/data/metrics.json
    pub_tasks = json.loads((root / "public" / "data" / "tasks.json").read_text(encoding="utf-8"))
    if len(pub_tasks) != 15:
        errors.append(f"public/data/tasks.json has {len(pub_tasks)} tasks, expected 15")
    for row in pub_tasks:
        tid = row["task_id"]
        exp_k, exp_t, exp_pct = per_task_stats[tid]
        if row.get("killed_mutants") != exp_k or row.get("total_mutants") != exp_t:
            errors.append(f"tasks.json mismatch for {tid}: {row.get('killed_mutants')}/{row.get('total_mutants')} != {exp_k}/{exp_t}")
        if float(row.get("harbor_nop_reward", -1)) != 0.0 or float(row.get("harbor_oracle_reward", -1)) != 1.0:
            errors.append(f"tasks.json Harbor rewards invalid for {tid}")

    pub_metrics = json.loads((root / "public" / "data" / "metrics.json").read_text(encoding="utf-8"))
    gv = pub_metrics.get("gate_verification", {})
    if gv.get("total_mutants") != total_muts or gv.get("killed_mutants") != killed_muts:
        errors.append(f"metrics.json mutant totals {gv.get('killed_mutants')}/{gv.get('total_mutants')} != {killed_muts}/{total_muts}")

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

    # 6. Verify README.md & SECURITY.md consistency
    readme_text = (root / "README.md").read_text(encoding="utf-8")
    if agg_pct < 100.0 and "100% mutation kill" in readme_text.lower():
        errors.append("README.md falsely claims 100% mutation kill")
    if "Zero-Trust Task Factory" in readme_text:
        errors.append("README.md still contains old branding")
    if f"{killed_muts} / {total_muts}" not in readme_text:
        errors.append(f"README.md missing exact aggregate mutant ratio '{killed_muts} / {total_muts}'")

    if errors:
        print("VERIFY_CLAIMS FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"VERIFY_CLAIMS PASSED: 15 tasks | 0 harbor lint findings | "
        f"Harbor nop=0.0/oracle=1.0 | {killed_muts}/{total_muts} mutants killed ({agg_pct}%) | "
        f"zip_sha256={actual_zip_sha[:12]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
