#!/usr/bin/env python3
"""Export verified tasks into a single-file SWE-bench-compatible JSONL dataset.

Writes identical copies to:
  - artifacts/reports/innodata_click_eval_v1.jsonl
  - public/innodata_click_eval_v1.jsonl
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import List


def _resolve_base_commit(project_root: Path) -> str:
    """Resolve exact git rev-parse HEAD of target_repo, falling back to pinned_commit."""
    target_repo = project_root / "target_repo"
    if (target_repo / ".git").exists():
        try:
            res = subprocess.run(
                ["git", "-C", str(target_repo), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            head = res.stdout.strip()
            if head:
                return head
        except Exception:
            pass

    src_dir = project_root / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    from click_bench.config import PipelineConfig

    return PipelineConfig().pinned_commit


def export_swe_bench_jsonl(project_root: Path | None = None) -> List[Path]:
    """Build innodata_click_eval_v1.jsonl from artifacts/verified/task_*."""
    if project_root is None:
        project_root = Path(__file__).resolve().parent.parent

    verified_dir = project_root / "artifacts" / "verified"
    reports_dir = project_root / "artifacts" / "reports"
    public_dir = project_root / "public"
    reports_dir.mkdir(parents=True, exist_ok=True)
    public_dir.mkdir(parents=True, exist_ok=True)

    base_commit = _resolve_base_commit(project_root)

    task_dirs = sorted(
        [d for d in verified_dir.iterdir() if d.is_dir() and d.name.startswith("task_")],
        key=lambda p: p.name,
    )

    lines: List[str] = []
    for tdir in task_dirs:
        spec_path = tdir / "instruction.md" if (tdir / "instruction.md").exists() else (tdir / "specification.md")
        test_path = (tdir / "tests" / "test.patch") if (tdir / "tests" / "test.patch").exists() else (tdir / "test.patch")
        sol_path = (tdir / "solution" / "solution.patch") if (tdir / "solution" / "solution.patch").exists() else (tdir / "solution.patch")
        if not (spec_path.exists() and test_path.exists() and sol_path.exists()):
            continue

        record = {
            "task_id": tdir.name,
            "instruction": spec_path.read_text(encoding="utf-8"),
            "base_commit": base_commit,
            "test_patch": test_path.read_text(encoding="utf-8"),
            "reference_patch": sol_path.read_text(encoding="utf-8"),
        }
        lines.append(json.dumps(record, ensure_ascii=False))

    payload = "\n".join(lines) + ("\n" if lines else "")

    out_reports = reports_dir / "innodata_click_eval_v1.jsonl"
    out_public = public_dir / "innodata_click_eval_v1.jsonl"
    out_reports.write_text(payload, encoding="utf-8")
    out_public.write_text(payload, encoding="utf-8")

    return [out_reports, out_public]


if __name__ == "__main__":
    outputs = export_swe_bench_jsonl()
    for p in outputs:
        print(f"Wrote {p}")
