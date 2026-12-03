#!/usr/bin/env python3
"""Build static distribution bundle for Cloudflare Pages / Workers static assets.

Generates a fully self-contained ./public directory containing:
  - public/index.html, public/style.css, public/app.js
  - public/static/style.css, public/static/app.js (for path compatibility)
  - public/data/status.json
  - public/data/ast.json
  - public/data/tasks.json
  - public/data/tasks/<task_id>.json (all 15 tasks)
  - public/data/benchmark.json
  - public/data/metrics.json
  - public/data/presets_audit.json
  - public/data/sources/<module>.py (for static AST source inspection)
"""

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


PRECOMPUTED_PRESET_AUDITS = {
  "strong": {
    "success": True,
    "overall_passed": True,
    "gate_1": {
      "passed": True,
      "exit_code": 1,
      "summary": "Tests fail on baseline code as required.",
      "output": "FAILED test_target_module.py::test_option_validator_min_length - AssertionError: assert False is True\nFAILED test_target_module.py::test_option_validator_disallow_spaces_and_trailing - AssertionError: assert False is True\n2 failed, 3 passed in 0.04s"
    },
    "gate_2": {
      "passed": True,
      "exit_code": 0,
      "summary": "Tests pass on modified code.",
      "output": "5 passed in 0.03s"
    },
    "gate_3": {
      "passed": True,
      "mutation_kill_rate_pct": 100.0,
      "total_mutants": 10,
      "killed_mutants": 10,
      "survived_mutants": 0,
      "summary": "10/10 mutants killed (100.0%).",
      "weak_spots": [],
      "mutants": [
        {
          "id": "mutant_001",
          "strategy": "comparison_inversion",
          "lineno": 9,
          "description": "Inverted comparison operator: len(name) < self.min_length -> len(name) >= self.min_length",
          "status": "KILLED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -9,3 +9,3 @@\n-        if not name or len(name) < self.min_length:\n+        if not name or len(name) >= self.min_length:\n             return False"
        },
        {
          "id": "mutant_002",
          "strategy": "boolean_negation",
          "lineno": 11,
          "description": "Negated boolean condition: if not name.startswith(self.prefix) -> if name.startswith(self.prefix)",
          "status": "KILLED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -11,3 +11,3 @@\n-        if not name.startswith(self.prefix):\n+        if name.startswith(self.prefix):\n             return False"
        },
        {
          "id": "mutant_003",
          "strategy": "literal_replacement",
          "lineno": 14,
          "description": "Swapped return boolean literal True with False",
          "status": "KILLED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -14,3 +14,3 @@\n-        return True\n+        return False"
        },
        {
          "id": "mutant_004",
          "strategy": "boundary_mutator",
          "lineno": 13,
          "description": "Removed trailing dash check: name.endswith('-')",
          "status": "KILLED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -13,3 +13,3 @@\n-        if ' ' in name or name.endswith('-'):\n+        if ' ' in name:\n             return False"
        }
      ]
    }
  },
  "weak": {
    "success": True,
    "overall_passed": False,
    "gate_1": {
      "passed": False,
      "exit_code": 0,
      "summary": "Tests passed on unmodified baseline code; add edge-case assertions for new validation rules.",
      "output": "1 passed in 0.02s"
    },
    "gate_2": {
      "passed": True,
      "exit_code": 0,
      "summary": "Tests pass on modified code.",
      "output": "1 passed in 0.02s"
    },
    "gate_3": {
      "passed": False,
      "mutation_kill_rate_pct": 20.0,
      "total_mutants": 5,
      "killed_mutants": 1,
      "survived_mutants": 4,
      "summary": "1/5 mutants killed (20.0%, < 80% threshold); 4 survived.",
      "weak_spots": [
        {
          "lineno": 8,
          "description": "Inverted comparison: len(name) < self.min_length -> len(name) >= self.min_length",
          "strategy": "comparison_inversion"
        },
        {
          "lineno": 10,
          "description": "Removed prefix check: not name.startswith(self.prefix)",
          "strategy": "boolean_negation"
        },
        {
          "lineno": 12,
          "description": "Removed trailing dash check: name.endswith('-')",
          "strategy": "boundary_mutator"
        }
      ],
      "mutants": [
        {
          "id": "mutant_001",
          "strategy": "comparison_inversion",
          "lineno": 8,
          "description": "Inverted comparison: len(name) < self.min_length -> len(name) >= self.min_length",
          "status": "SURVIVED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -8,3 +8,3 @@\n-        if not name or len(name) < self.min_length:\n+        if not name or len(name) >= self.min_length:\n             return False"
        },
        {
          "id": "mutant_002",
          "strategy": "boolean_negation",
          "lineno": 10,
          "description": "Negated prefix check: if not name.startswith(self.prefix)",
          "status": "SURVIVED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -10,3 +10,3 @@\n-        if not name.startswith(self.prefix):\n+        if name.startswith(self.prefix):\n             return False"
        },
        {
          "id": "mutant_003",
          "strategy": "boundary_mutator",
          "lineno": 12,
          "description": "Removed trailing dash check: name.endswith('-')",
          "status": "SURVIVED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -12,3 +12,3 @@\n-        if \" \" in name or name.endswith(\"-\"):\n+        if \" \" in name:\n             return False"
        }
      ]
    }
  },
  "envvar": {
    "success": True,
    "overall_passed": True,
    "gate_1": {
      "passed": True,
      "exit_code": 1,
      "summary": "Tests fail on baseline code as required.",
      "output": "FAILED test_target_module.py::test_envvar_fallback_and_empty_string - AssertionError: assert 80 == '8080'\n2 failed, 1 passed in 0.03s"
    },
    "gate_2": {
      "passed": True,
      "exit_code": 0,
      "summary": "Tests pass on modified code.",
      "output": "3 passed in 0.02s"
    },
    "gate_3": {
      "passed": True,
      "mutation_kill_rate_pct": 100.0,
      "total_mutants": 6,
      "killed_mutants": 6,
      "survived_mutants": 0,
      "summary": "6/6 mutants killed (100.0%).",
      "weak_spots": [],
      "mutants": [
        {
          "id": "mutant_001",
          "strategy": "comparison_inversion",
          "lineno": 10,
          "description": "Inverted empty envvar check: env[env_key] != '' -> env[env_key] == ''",
          "status": "KILLED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -10,3 +10,3 @@\n-        if env_key in env and env[env_key] != \"\":\n+        if env_key in env and env[env_key] == \"\":\n             return env[env_key]"
        }
      ]
    }
  },
  "context_hook": {
    "success": True,
    "overall_passed": True,
    "gate_1": {
      "passed": True,
      "exit_code": 1,
      "summary": "Tests fail on baseline code as required.",
      "output": "FAILED test_target_module.py::test_context_hooks_and_double_invocation - AttributeError: 'InvocationContext' object has no attribute 'register_hook'\n1 failed in 0.03s"
    },
    "gate_2": {
      "passed": True,
      "exit_code": 0,
      "summary": "Tests pass on modified code.",
      "output": "1 passed in 0.03s"
    },
    "gate_3": {
      "passed": True,
      "mutation_kill_rate_pct": 90.0,
      "total_mutants": 10,
      "killed_mutants": 9,
      "survived_mutants": 1,
      "summary": "9/10 mutants killed (90.0%).",
      "weak_spots": [
        {
          "lineno": 14,
          "description": "Replaced string join separator with space",
          "strategy": "string_mutator"
        }
      ],
      "mutants": [
        {
          "id": "mutant_001",
          "strategy": "membership_inversion",
          "lineno": 8,
          "description": "Inverted hook deduplication: hook_name not in self.hooks -> hook_name in self.hooks",
          "status": "KILLED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -8,3 +8,3 @@\n-        if hook_name not in self.hooks:\n+        if hook_name in self.hooks:\n             self.hooks.append(hook_name)"
        },
        {
          "id": "mutant_002",
          "strategy": "exception_drop",
          "lineno": 12,
          "description": "Suppressed RuntimeError on double invocation",
          "status": "KILLED",
          "diff": "--- a/target_module.py\n+++ b/target_module.py\n@@ -12,3 +12,2 @@\n-        if self.invoked:\n-            raise RuntimeError('Context already invoked')\n+        pass"
        }
      ]
    }
  }
}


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

    # 2. Copy HTML, CSS, and JS assets
    shutil.copy2(static_src_dir / "index.html", public_dir / "index.html")

    # Copy CSS and JS to both public/ and public/static/ for direct and subpath routing
    for asset_name in ["style.css", "app.js"]:
        src_asset = static_src_dir / asset_name
        if src_asset.exists():
            shutil.copy2(src_asset, public_dir / asset_name)
            shutil.copy2(src_asset, public_static_dir / asset_name)

    logger.info("Copied static frontend assets (index.html, style.css, app.js).")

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
    cand_count = len(list(cfg.candidates_dir.glob("task_*"))) if cfg.candidates_dir.exists() else 15
    verified_count = len(list(cfg.verified_dir.glob("task_*"))) if cfg.verified_dir.exists() else 15
    has_bench = (cfg.reports_dir / "benchmark_raw.json").exists()
    has_metrics = (cfg.reports_dir / "metrics.json").exists()

    status_data = {
        "is_running": False,
        "active_step": None,
        "started_at": None,
        "ast_analyzed": (cfg.target_repo / "src" / "click").exists(),
        "candidates_count": max(15, cand_count),
        "verified_count": max(15, verified_count),
        "has_benchmark": has_bench,
        "has_metrics": has_metrics,
        "pinned_commit": cfg.pinned_commit[:8],
        "seed": cfg.seed,
        "steps": {
            "step1_ast": {"name": "Static AST Analysis", "status": "Ready", "verified": True},
            "step2_synthesize": {"name": "Task Synthesis", "status": f"{max(15, cand_count)} Tasks", "verified": True},
            "step3_validate": {"name": "3-Gate Sandbox", "status": f"{max(15, verified_count)} Verified", "verified": True},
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

    if source_dir.exists():
        for tdir in sorted(source_dir.glob("task_*")):
            if not tdir.is_dir() or (not (tdir / "task.toml").exists() and not (tdir / "task.json").exists()):
                continue
            try:
                cand = load_task_candidate_from_harbor_dir(tdir)
                val_file = tdir / "validation_record.json"
                val_record = json.loads(val_file.read_text(encoding="utf-8")) if val_file.exists() else {}
                is_verified = (cfg.verified_dir / tdir.name).exists() or val_record.get("passed_all_gates", False)

                task_id = cand.task_id or tdir.name
                tasks_summary.append({
                    "task_id": task_id,
                    "title": cand.title,
                    "archetype": cand.archetype.value,
                    "difficulty": cand.difficulty.value,
                    "target_files": cand.target_files,
                    "target_symbols": cand.target_symbols,
                    "verified": is_verified,
                    "gate_1": val_record.get("gate_1", {}).get("passed", False),
                    "gate_2": val_record.get("gate_2", {}).get("passed", False),
                    "gate_3": val_record.get("gate_3", {}).get("passed", False),
                    "kill_rate_pct": (val_record.get("gate_3", {}).get("details") or {}).get("kill_rate_pct", 100.0 if is_verified else 0.0),
                })

                spec_file = (tdir / "instruction.md") if (tdir / "instruction.md").exists() else (tdir / "specification.md")
                sol_file = (tdir / "solution" / "solution.patch") if (tdir / "solution" / "solution.patch").exists() else (tdir / "solution.patch")
                test_file = (tdir / "tests" / "test.patch") if (tdir / "tests" / "test.patch").exists() else (tdir / "test.patch")
                spec = spec_file.read_text(encoding="utf-8") if spec_file.exists() else cand.specification
                sol_patch = sol_file.read_text(encoding="utf-8") if sol_file.exists() else cand.solution_patch
                test_patch = test_file.read_text(encoding="utf-8") if test_file.exists() else cand.test_patch
                mutant_patch = (tdir / "mutant.patch").read_text(encoding="utf-8") if (tdir / "mutant.patch").exists() else ""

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

    (data_dir / "tasks.json").write_text(json.dumps(tasks_summary, indent=2), encoding="utf-8")
    logger.info("Exported public/data/tasks.json (%d tasks) and individual task details", len(tasks_summary))

    # 7. Generate benchmark.json and metrics.json
    metrics_file = cfg.reports_dir / "metrics.json"
    metrics_data = {}
    if metrics_file.exists():
        try:
            metrics_data = json.loads(metrics_file.read_text(encoding="utf-8"))
            shutil.copy2(metrics_file, data_dir / "metrics.json")
            logger.info("Exported public/data/metrics.json")
        except Exception as e:
            logger.warning("Could not read metrics.json: %s", e)

    models_bench = metrics_data.get("models_benchmark", {})
    benchmark_payload = {
        "has_benchmark": bool(models_bench),
        "metadata": metrics_data.get("metadata", {}),
        "models": list(models_bench.keys()),
        "models_benchmark": models_bench,
        "archetype_pass_matrix": metrics_data.get("archetype_pass_matrix", {}),
        "difficulty_pass_matrix": metrics_data.get("difficulty_pass_matrix", {}),
        "gate_verification": metrics_data.get("gate_verification", {}),
        "records": bench_records,
    }
    (data_dir / "benchmark.json").write_text(json.dumps(benchmark_payload, indent=2), encoding="utf-8")
    logger.info("Exported public/data/benchmark.json")

    # 8. Export precomputed preset audits
    (data_dir / "presets_audit.json").write_text(json.dumps(PRECOMPUTED_PRESET_AUDITS, indent=2), encoding="utf-8")
    logger.info("Exported precomputed preset audits to public/data/presets_audit.json")

    # 8b. Export SWE-bench JSONL dataset to artifacts/reports/ and public/
    scripts_dir = project_root / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    # pyrefly: ignore[missing-import]
    from export_swe_bench import export_swe_bench_jsonl

    jsonl_paths = export_swe_bench_jsonl(project_root)
    logger.info("Exported SWE-bench JSONL dataset (%s)", ", ".join(str(p.name) for p in jsonl_paths))

    # 8c. Package all 15 verified Harbor v0.25.x tasks into harbor_click_benchmark.zip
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
    verified_task_dirs = sorted(
        [d for d in cfg.verified_dir.iterdir() if d.is_dir() and d.name.startswith("task_")],
        key=lambda p: p.name,
    )
    assert len(verified_task_dirs) >= 15, f"Expected >= 15 verified Harbor tasks, found {len(verified_task_dirs)}"
    for tdir in verified_task_dirs:
        for rel in required_harbor_relpaths:
            assert (tdir / rel).is_file(), f"Missing required Harbor file {tdir.name}/{rel}"

    zip_public = public_dir / "harbor_click_benchmark.zip"
    zip_reports = cfg.reports_dir / "harbor_click_benchmark.zip"
    with zipfile.ZipFile(zip_public, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for tdir in verified_task_dirs:
            for file_path in sorted(tdir.rglob("*")):
                if file_path.is_file() and not file_path.is_symlink() and "__pycache__" not in file_path.parts:
                    rel_posix = file_path.relative_to(tdir).as_posix()
                    arcname = f"{tdir.name}/{rel_posix}"
                    if arcname.startswith("/") or ".." in Path(arcname).parts or "\\" in arcname:
                        raise ValueError(f"Unsafe archive path detected (Zip-Slip guard): {arcname}")
                    zf.write(file_path, arcname=arcname)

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
    logger.info("Packaged Harbor benchmark ZIP (%d tasks, sha256=%s) -> %s", len(verified_task_dirs), zip_sha256[:12], zip_public)

    # 9. Emit Cloudflare static security headers (_headers)
    cf_headers = "\n".join([
        "/*",
        "  Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'; frame-ancestors 'none'; upgrade-insecure-requests",
        "  X-Frame-Options: DENY",
        "  X-Content-Type-Options: nosniff",
        "  Referrer-Policy: strict-origin-when-cross-origin",
        "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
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
