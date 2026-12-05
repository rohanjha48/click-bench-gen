"""Unit and integration test suite for click_bench pipeline components."""

import ast
import tempfile
from pathlib import Path
import pytest

from click_bench.ast_analyzer import ClickASTAnalyzer
from click_bench.config import (
    BehavioralArchetype,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
    get_rng,
)
from click_bench.mutator import ASTCodeMutator, extract_modified_lines_from_patch
from click_bench.worktree_eval import GitWorktreeSandbox
from click_bench.synthesizer import PatchBuilder, TaskSynthesizer


@pytest.fixture
def config():
    cfg = PipelineConfig(seed=42)
    cfg.ensure_directories()
    return cfg


def test_ast_analyzer_parsing(config):
    """Verify AST analyzer parses click modules and extracts metadata."""
    analyzer = ClickASTAnalyzer(config.target_repo)
    summary = analyzer.summary()

    assert summary["modules_count"] >= 15
    assert summary["classes_count"] >= 50
    assert summary["total_lines_of_code"] > 5000
    assert summary["total_ast_nodes"] > 20000

    # Verify context retrieval for core symbols
    option_ctx = analyzer.get_symbol_context("core", "Option")
    assert option_ctx is not None
    assert option_ctx["name"] == "Option"
    assert "methods" in option_ctx

    context_ctx = analyzer.get_symbol_context("core", "Context")
    assert context_ctx is not None
    assert context_ctx["name"] == "Context"


def test_ast_mutator_operations():
    """Verify AST code mutator transforms logic and produces valid syntax."""
    sample_code = """
def is_valid_token(token: str, min_length: int = 5) -> bool:
    if token and len(token) >= min_length:
        return True
    return False
"""
    mutator = ASTCodeMutator(seed=42)
    mutated_src, desc, diff = mutator.mutate_source(sample_code, "token.py")

    assert mutated_src != sample_code
    # Must be syntactically valid Python
    ast.parse(mutated_src)
    assert len(diff) > 0


def test_patch_builder_unified_diff():
    """Verify PatchBuilder generates clean unified diffs."""
    orig = "line 1\nline 2\nline 3\n"
    mod = "line 1\nline 2 modified\nline 3\nline 4\n"

    diff = PatchBuilder.create_unified_diff(orig, mod, "sample.txt")
    assert "--- a/sample.txt" in diff
    assert "+++ b/sample.txt" in diff
    assert "+line 2 modified" in diff


def test_extract_modified_lines():
    """Verify extract_modified_lines_from_patch parses diff line numbers."""
    diff = """--- a/foo.py
+++ b/foo.py
@@ -10,3 +10,4 @@
 line 10
+line 11 added
 line 12
 line 13
"""
    lines = extract_modified_lines_from_patch(diff)
    assert 11 in lines


def test_deterministic_task_synthesis(config):
    """Verify synthesizer produces reproducible task candidates across all 7 archetypes."""
    from click_bench.task_templates import VARIATION_MATRIX

    synth = TaskSynthesizer(config)
    seen_archs = set()

    for row in VARIATION_MATRIX:
        arch = BehavioralArchetype(row["archetype"])
        if arch in seen_archs:
            continue
        seen_archs.add(arch)
        tier = DifficultyTier(row["difficulty"])
        task_a = synth.generate_task("t_a", arch, tier, seed=123)
        task_b = synth.generate_task("t_b", arch, tier, seed=123)

        assert task_a.title == task_b.title
        assert task_a.solution_patch == task_b.solution_patch
        assert task_a.test_patch == task_b.test_patch
        assert task_a.archetype == arch

    assert seen_archs == set(BehavioralArchetype)


def test_git_worktree_sandbox_lifecycle(config):
    """Verify GitWorktreeSandbox creates, isolates, and cleans up worktree branches."""
    saved_path = None
    with GitWorktreeSandbox(config.target_repo, config.pinned_commit, config.worktrees_dir) as sb:
        saved_path = sb.worktree_path
        assert sb.worktree_path.exists()
        assert (sb.worktree_path / "src" / "click").exists()

        # Check clean baseline pytest
        code, out = sb.run_pytest("tests/test_basic.py")
        assert code == 0

    # Verify worktree was removed
    assert saved_path is not None and not saved_path.exists()


def test_stratified_task_synthesis_19_tasks(config, tmp_path):
    """Verify synthesizer produces all 19 contiguous feature tasks (task_001..task_019) across 7 archetypes."""
    iso_cfg = config.model_copy(update={"candidates_dir": tmp_path / "candidates"})
    iso_cfg.ensure_directories()
    synth = TaskSynthesizer(iso_cfg)
    tasks = synth.synthesize_suite(count=19, seed=42)
    assert len(tasks) == 19

    expected_ids = [f"task_{i:03d}" for i in range(1, 20)]
    assert [t.task_id for t in tasks] == expected_ids

    # Check template-designed tier coverage (6 easy, 7 medium, 6 hard)
    tiers = [t.difficulty for t in tasks]
    assert tiers.count(DifficultyTier.TIER_1_EASY) == 6
    assert tiers.count(DifficultyTier.TIER_2_MEDIUM) == 7
    assert tiers.count(DifficultyTier.TIER_3_HARD) == 6

    # Check archetype distribution across all 7 in-scope archetypes
    archs = [t.archetype for t in tasks]
    assert len(list(BehavioralArchetype)) == 7
    assert archs.count(BehavioralArchetype.CUSTOM_PARAM_TYPE) == 3
    assert archs.count(BehavioralArchetype.CONTEXT_PASSING) == 3
    assert archs.count(BehavioralArchetype.SHELL_COMPLETION) == 3
    assert archs.count(BehavioralArchetype.ERROR_FORMATTING) == 3
    assert archs.count(BehavioralArchetype.LIFECYCLE_HOOKS) == 3
    assert archs.count(BehavioralArchetype.HELP_AND_FORMATTING) == 2
    assert archs.count(BehavioralArchetype.TESTING_AND_IO) == 2


def test_benchmark_deterministic_seed_and_profiles(config, monkeypatch):
    """Verify task-aware hash seed and that simulated models are disabled."""
    from click_bench.benchmark import ModelSolver, _get_task_seed

    s1 = _get_task_seed("gemini:gemini-3.5-flash-lite", "task_001", 42)
    s2 = _get_task_seed("gemini:gemini-3.5-flash-lite", "task_002", 42)
    s3 = _get_task_seed("gemini:gemini-3.5-flash-lite", "task_001", 42)
    assert s1 == s3
    assert s1 != s2

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    synth = TaskSynthesizer(config)
    cand = synth.generate_task("task_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    solver = ModelSolver("gemini:gemini-3.5-flash-lite", config)
    with pytest.raises(RuntimeError, match="Simulated model evaluation has been removed"):
        solver.solve(cand, 42)


def test_metrics_aggregator_mutation_and_regr_rates(config, tmp_path):
    """Verify MetricsAggregator calculates mutation kill rates and regression-break rates."""
    from click_bench.config import BenchmarkRecord, GateResult, TaskValidationRecord
    from click_bench.reporter import MetricsAggregator

    synth = TaskSynthesizer(config)
    candidate = synth.generate_task("task_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)

    val_record = TaskValidationRecord(
        task_id="task_001",
        passed_all_gates=True,
        gate_1=GateResult(gate_name="Gate 1", passed=True, exit_code=0, output="OK"),
        gate_2=GateResult(gate_name="Gate 2", passed=True, exit_code=0, output="OK"),
        gate_3=GateResult(gate_name="Gate 3", passed=True, exit_code=0, output="OK", details={"mutant_desc": "Operator mutated"}),
    )

    bench_record = BenchmarkRecord(
        task_id="task_001",
        model_name="gpt-4o",
        archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
        difficulty=DifficultyTier.TIER_1_EASY,
        pass_at_1=True,
        regression_free=True,
        syntax_valid=True,
        execution_time_seconds=1.75,
        tokens_used=820,
    )

    iso_cfg = config.model_copy(update={"project_root": tmp_path})
    agg = MetricsAggregator(iso_cfg)
    metrics = agg.compute_all_metrics([candidate], [val_record], [bench_record])

    gv = metrics["gate_verification"]
    assert gv["candidates_generated"] == 1
    assert gv["total_verified"] == 1
    assert gv["mutation_testing"]["mean_mutation_kill_rate_pct"] == 100.0
    assert gv["mutation_testing"]["killed_mutants"] == 1

    model_summary = metrics["models_benchmark"]["gpt-4o"]
    assert model_summary["pass_at_1_pct"] == 100.0
    assert model_summary["regression_free_pct"] == 100.0
    assert model_summary["regression_break_rate_pct"] == 0.0
    assert model_summary["avg_latency_seconds"] == 1.75


def test_web_server_endpoints(config):
    """Verify FastAPI server initializes and exposes all required REST endpoints."""
    from starlette.testclient import TestClient
    from click_bench.server import create_app

    app = create_app(config)
    client = TestClient(app)

    res_root = client.get("/")
    assert res_root.status_code == 200
    assert "text/html" in res_root.headers.get("content-type", "")
    assert "click-bench-gen: pallets/click Benchmark" in res_root.text

    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    health_data = res_health.json()
    assert health_data["status"] == "ok"
    assert health_data["mode"] == "fastapi"

    res_status = client.get("/api/status")
    assert res_status.status_code == 200
    status_data = res_status.json()
    assert "ast_analyzed" in status_data
    assert "candidates_count" in status_data
    assert "verified_count" in status_data
    assert status_data["verified_count"] >= 15

    res_ast = client.get("/api/ast")
    assert res_ast.status_code == 200
    ast_data = res_ast.json()
    assert "summary" in ast_data
    assert ast_data["summary"]["modules_count"] == 16
    assert "efficiency" in ast_data
    assert ast_data["efficiency"]["token_reduction_pct"] > 90.0
    assert "core" in ast_data["modules"]

    res_src = client.get("/api/ast/source?file=src/click/core.py&start=1&end=10")
    assert res_src.status_code == 200
    src_data = res_src.json()
    assert "content" in src_data
    assert len(src_data["content"]) > 0

    res_tasks = client.get("/api/tasks")
    assert res_tasks.status_code == 200
    tasks_list = res_tasks.json()
    assert len(tasks_list) == 19
    assert tasks_list[0]["task_id"] == "task_001"

    res_task = client.get("/api/tasks/task_001")
    assert res_task.status_code == 200
    t_detail = res_task.json()
    assert t_detail["task_id"] == "task_001"
    assert "specification" in t_detail
    assert "solution_patch" in t_detail
    assert "test_patch" in t_detail
    assert "validation_record" in t_detail
    assert t_detail["validation_record"]["passed_all_gates"] is True
    assert "prompt_context" in t_detail
    assert "solution.patch" not in t_detail["prompt_context"]
    assert "test.patch" not in t_detail["prompt_context"]
    assert "mutant.patch" not in t_detail["prompt_context"]
    assert "model_evaluations" in t_detail
    assert any("gemini-3.5-flash-lite" in k for k in t_detail["model_evaluations"])

    res_bench = client.get("/api/benchmark")
    assert res_bench.status_code == 200
    bench_data = res_bench.json()
    assert "models_benchmark" in bench_data
    assert any("gemini-3.5-flash-lite" in k for k in bench_data["models_benchmark"])
    assert "records" in bench_data
    assert len(bench_data["records"]) >= 15

    res_metrics = client.get("/api/metrics")
    assert res_metrics.status_code == 200
    metrics_data = res_metrics.json()
    assert "gate_verification" in metrics_data
    assert metrics_data["gate_verification"].get("total_tasks", metrics_data["gate_verification"].get("total_verified")) == 19

    # Admin routes require authentication by default
    res_unauth_run = client.post("/api/run/invalid_step_xyz")
    assert res_unauth_run.status_code == 401

    admin_token = app.state.security.local_dev_token
    assert admin_token
    res_invalid_run = client.post(
        "/api/run/invalid_step_xyz",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_invalid_run.status_code == 400

    # OpenAPI / debug docs disabled by default
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    # Path traversal and input validation tests
    res_traversal_ast = client.get("/api/ast/source?file=../../../../etc/passwd")
    assert res_traversal_ast.status_code == 400
    assert "path traversal" in res_traversal_ast.json()["detail"].lower()

    res_outside_click_src = client.get("/api/ast/source?file=setup.py")
    assert res_outside_click_src.status_code == 400

    res_traversal_task = client.get("/api/tasks/../../etc/passwd")
    assert res_traversal_task.status_code in (400, 404)

    res_invalid_task_id = client.get("/api/tasks/invalid!id@#")
    assert res_invalid_task_id.status_code == 400


def test_audit_custom_endpoints(config):
    """Verify POST /api/audit-custom detects weak unit tests and passes strong test suites."""
    from starlette.testclient import TestClient
    from click_bench.server import create_app

    app = create_app(config)
    client = TestClient(app)

    orig_code = """
def calculate_discount(price: float, is_vip: bool) -> float:
    return price
"""

    mod_code = """
def calculate_discount(price: float, is_vip: bool) -> float:
    if is_vip and price > 100:
        return price * 0.8
    elif is_vip:
        return price * 0.9
    return price
"""

    weak_test = """
from target_module import calculate_discount

def test_weak():
    res = calculate_discount(50, True)
    assert res < 50
"""

    res_weak = client.post(
        "/api/audit-custom",
        json={
            "original_code": orig_code,
            "modified_code": mod_code,
            "test_code": weak_test,
        },
    )
    assert res_weak.status_code == 200
    data_weak = res_weak.json()
    assert data_weak["success"] is True
    assert data_weak["gate_1"]["passed"] is True
    assert data_weak["gate_2"]["passed"] is True
    assert len(data_weak["gate_3"]["weak_spots"]) > 0
    assert data_weak["gate_3"]["survived_mutants"] > 0

    strong_test = """
from target_module import calculate_discount

def test_discount_vip_high():
    assert calculate_discount(200, True) == 160.0

def test_discount_vip_low():
    assert calculate_discount(50, True) == 45.0

def test_discount_non_vip():
    assert calculate_discount(200, False) == 200.0

def test_discount_boundary():
    assert calculate_discount(100, True) == 90.0
"""

    res_strong = client.post(
        "/api/audit-custom",
        json={
            "original_code": orig_code,
            "modified_code": mod_code,
            "test_code": strong_test,
        },
    )
    assert res_strong.status_code == 200
    data_strong = res_strong.json()
    assert data_strong["success"] is True
    assert data_strong["gate_1"]["passed"] is True
    assert data_strong["gate_2"]["passed"] is True
    assert data_strong["gate_3"]["passed"] is True
    assert data_strong["gate_3"]["mutation_kill_rate_pct"] >= 80.0
    assert data_strong["overall_passed"] is True

    # Test invalid Python syntax returns HTTP 400
    res_syntax_err = client.post(
        "/api/audit-custom",
        json={
            "original_code": "def f(): return 1\n",
            "modified_code": "def f() return 1\n",
            "test_code": "def test_f(): pass\n",
        },
    )
    assert res_syntax_err.status_code == 400
    assert "Syntax error in modified_code" in res_syntax_err.json()["detail"]


def test_generate_single_endpoint(config, tmp_path):
    """Verify POST /api/generate-single synthesizes and 3-Gate verifies a feature without polluting artifacts/candidates."""
    from starlette.testclient import TestClient
    from click_bench.server import create_app

    iso_cfg = config.model_copy(
        update={
            "candidates_dir": tmp_path / "candidates",
            "verified_dir": tmp_path / "verified",
            "worktrees_dir": tmp_path / "wt_single",
        }
    )
    iso_cfg.ensure_directories()
    app = create_app(iso_cfg)
    client = TestClient(app)

    res = client.post(
        "/api/generate-single",
        json={
            "module_name": "core",
            "archetype": "custom_param_type",
            "difficulty": "tier_1_easy",
            "seed": 42,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert "task_id" in data
    assert "specification" in data
    assert "solution_patch" in data
    assert "test_patch" in data
    assert "validation_record" in data
    assert not list(config.candidates_dir.glob("feat_*"))
    assert not list((tmp_path / "candidates").glob("feat_*"))


def test_build_static_and_deployment_configs(config):
    """Verify scripts/build_static.py builds public/ bundle and deployment configurations exist."""
    import json
    import sys
    from pathlib import Path

    project_root = Path(__file__).resolve().parent.parent
    scripts_dir = project_root / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))

    # pyrefly: ignore[missing-import]
    from build_static import build_static_bundle

    public_dir = build_static_bundle(project_root)
    assert public_dir.exists()
    assert (public_dir / "index.html").exists()
    assert (public_dir / "style.css").exists()
    assert (public_dir / "app.js").exists()
    assert (public_dir / "static" / "style.css").exists()
    assert (public_dir / "static" / "app.js").exists()

    data_dir = public_dir / "data"
    assert (data_dir / "status.json").exists()
    assert (data_dir / "ast.json").exists()
    assert (data_dir / "tasks.json").exists()
    assert (data_dir / "benchmark.json").exists()
    assert (data_dir / "metrics.json").exists()
    assert not (data_dir / "presets_audit.json").exists()

    status_data = json.loads((data_dir / "status.json").read_text(encoding="utf-8"))
    assert status_data["ast_analyzed"] is True
    assert status_data["candidates_count"] >= 15

    ast_data = json.loads((data_dir / "ast.json").read_text(encoding="utf-8"))
    assert "summary" in ast_data
    assert "modules" in ast_data
    assert "efficiency" in ast_data

    tasks_data = json.loads((data_dir / "tasks.json").read_text(encoding="utf-8"))
    assert len(tasks_data) >= 15
    first_tid = tasks_data[0]["task_id"]
    assert (data_dir / "tasks" / f"{first_tid}.json").exists()

    bench_data = json.loads((data_dir / "benchmark.json").read_text(encoding="utf-8"))
    assert bench_data["has_benchmark"] is True
    assert "models_benchmark" in bench_data

    assert not (data_dir / "presets_audit.json").exists(), "Fake presets_audit.json must not exist"

    wrangler_file = project_root / "wrangler.jsonc"
    assert wrangler_file.exists()
    wrangler_conf = json.loads(wrangler_file.read_text(encoding="utf-8"))
    assert wrangler_conf["name"] == "click-bench-gen"
    assert wrangler_conf["assets"]["directory"] == "./public"

    dockerfile = project_root / "Dockerfile"
    assert dockerfile.exists()
    df_content = dockerfile.read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in df_content
    assert "click-bench serve" in df_content

    render_file = project_root / "render.yaml"
    assert not render_file.exists(), "render.yaml should be removed to keep static/factory decoupled"

    import re
    for asset_path in [
        project_root / "src" / "click_bench" / "static" / "index.html",
        project_root / "src" / "click_bench" / "static" / "app.js",
        public_dir / "index.html",
        public_dir / "app.js",
    ]:
        text = asset_path.read_text(encoding="utf-8")
        assert not re.search(r"\b(?:window\.)?alert\s*\(", text), f"Blocking alert() found in {asset_path}"

    html_text = (public_dir / "index.html").read_text(encoding="utf-8")
    assert "click-bench-gen: pallets/click Benchmark" in html_text
    assert "Harbor v0.25.x Compliant" in html_text
    assert "Preview Harbor Archive (.zip)" in html_text
    assert "harbor_click_benchmark.zip" in html_text
    assert 'download="harbor_click_benchmark.zip"' not in html_text
    assert (public_dir / "harbor_click_benchmark.zip").exists()
    assert (project_root / "artifacts" / "reports" / "harbor_click_benchmark.zip").exists()
    assert "./vendor/diff2html.min.css" in html_text
    assert "./vendor/diff2html.min.js" in html_text
    assert "./vendor/jszip.min.js" in html_text
    assert (public_dir / "vendor" / "diff2html.min.js").exists()
    assert (public_dir / "vendor" / "diff2html.min.css").exists()
    assert (public_dir / "vendor" / "jszip.min.js").exists()
    assert (public_dir / "vendor" / "jszip.min.js.sha256").exists()
    import hashlib

    jszip_sha_expected = (
        (public_dir / "vendor" / "jszip.min.js.sha256").read_text(encoding="utf-8").splitlines()[0].split()[0]
    )
    jszip_sha_actual = hashlib.sha256((public_dir / "vendor" / "jszip.min.js").read_bytes()).hexdigest()
    assert jszip_sha_actual == jszip_sha_expected
    assert "panel-inspector" in html_text
    assert (data_dir / "tasks_full.json").exists()

    # Verify strict 'self'-only Cloudflare security headers (_headers) and SHA256SUMS.txt
    headers_text = (public_dir / "_headers").read_text(encoding="utf-8")
    assert "'unsafe-inline'" not in headers_text
    assert "'unsafe-eval'" not in headers_text
    assert "cdn.jsdelivr.net" not in headers_text
    assert "frame-ancestors 'none'" in headers_text
    assert "form-action 'none'" in headers_text
    assert "upgrade-insecure-requests" in headers_text
    assert "X-Frame-Options: DENY" in headers_text
    assert "Cross-Origin-Resource-Policy: same-origin" in headers_text
    assert "/harbor_click_benchmark.zip" in headers_text
    assert 'Content-Disposition: attachment; filename="harbor_click_benchmark.zip"' in headers_text

    zip_sha_file = public_dir / "harbor_click_benchmark.zip.sha256"
    assert zip_sha_file.exists()
    actual_sha = hashlib.sha256((public_dir / "harbor_click_benchmark.zip").read_bytes()).hexdigest()
    assert zip_sha_file.read_text(encoding="utf-8").startswith(actual_sha)
    assert (public_dir / "SHA256SUMS.txt").exists()
    assert actual_sha in (public_dir / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert (public_dir / "evidence" / "task_001" / "reward_nop.txt").exists()
    assert (public_dir / "evidence" / "task_001" / "reward_oracle.txt").exists()

    # Verify SWE-bench JSONL dataset exported identically to reports and public
    jsonl_reports = project_root / "artifacts" / "reports" / "innodata_click_eval_v1.jsonl"
    jsonl_public = public_dir / "innodata_click_eval_v1.jsonl"
    assert jsonl_reports.exists() and jsonl_public.exists()
    assert jsonl_reports.read_text(encoding="utf-8") == jsonl_public.read_text(encoding="utf-8")
    jsonl_lines = [json.loads(line) for line in jsonl_public.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(jsonl_lines) == 19
    assert [row["task_id"] for row in jsonl_lines] == [f"task_{i:03d}" for i in range(1, 20)]
    for row in jsonl_lines:
        assert set(row.keys()) == {"task_id", "instruction", "base_commit", "test_patch", "reference_patch"}
        assert len(row["base_commit"]) == 40

    app_js_text = (public_dir / "app.js").read_text(encoding="utf-8")
    assert "openProofModal" in app_js_text
    assert "AST MUTATED LINE" in app_js_text
    assert "./data/tasks.json" in app_js_text


def test_cli_app_import_and_help():
    """Verify Typer CLI app and serve command import cleanly without missing imports."""
    import re
    from typer.testing import CliRunner
    from click_bench.cli import app

    runner = CliRunner()
    res = runner.invoke(app, ["serve", "--help"])
    assert res.exit_code == 0
    clean_output = re.sub(r"\x1b\[[0-9;]*m", "", res.output)
    assert "--port" in clean_output

    res_bad_count = runner.invoke(app, ["generate", "--count", "0"])
    assert res_bad_count.exit_code != 0

    res_bad_port = runner.invoke(app, ["serve", "--port", "99999"])
    assert res_bad_port.exit_code != 0

    res_hash = runner.invoke(app, ["hash-password", "--password", "StrongPass!2026"])
    assert res_hash.exit_code == 0
    assert "CLICK_BENCH_ADMIN_PASSWORD_HASH=scrypt$" in res_hash.output


def test_security_comprehensive_hardening(config, monkeypatch, tmp_path):
    """Verify auth/RBAC, scrypt hashing, AST sandbox, env isolation, CORS, headers, rate limit, and XSS."""
    from starlette.testclient import TestClient
    from click_bench.config import BenchmarkRecord, GateResult, TaskValidationRecord
    from click_bench.reporter import BenchmarkReporter
    from click_bench.security import hash_password, verify_password
    from click_bench.server import create_app

    # 1. Password hashing (salted scrypt + constant-time verification + weak format rejection)
    pw_hash = hash_password("SuperSecretAdmin!99")
    assert pw_hash.startswith("scrypt$16384$8$1$")
    assert verify_password("SuperSecretAdmin!99", pw_hash) is True
    assert verify_password("WrongPassword", pw_hash) is False
    assert verify_password("SuperSecretAdmin!99", "plaintext_password") is False

    # Configure admin credentials and production flags cleanly for test app
    monkeypatch.setenv("CLICK_BENCH_ADMIN_PASSWORD_HASH", pw_hash)
    monkeypatch.setenv("CLICK_BENCH_API_KEY", "test_admin_bearer_secret_123456")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret-should-never-leak-into-sandbox")
    monkeypatch.setenv("CLICK_BENCH_CORS_ORIGINS", "http://localhost:8000")

    app = create_app(config)
    client = TestClient(app)

    # 2. Security headers present on 200 AND 401/404 responses (middleware order verification)
    for path, expected_code in [("/api/health", 200), ("/api/run/step1_ast", 401), ("/openapi.json", 404)]:
        res = client.post(path) if path.startswith("/api/run/") else client.get(path)
        assert res.status_code == expected_code
        assert res.headers.get("X-Content-Type-Options") == "nosniff"
        assert res.headers.get("X-Frame-Options") == "DENY"
        assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        assert res.headers.get("Cross-Origin-Opener-Policy") == "same-origin"
        assert "frame-ancestors 'none'" in res.headers.get("Content-Security-Policy", "")
        assert "object-src 'none'" in res.headers.get("Content-Security-Policy", "")

    # 3. Admin auth lifecycle: login via scrypt password -> HttpOnly cookie -> logout revocation
    assert client.get("/api/auth/me").json()["authenticated"] is False
    assert client.get("/api/admin/security-status").status_code == 401
    assert client.get("/api/logs/stream").status_code == 401

    bad_login = client.post("/api/auth/login", json={"password": "wrong"})
    assert bad_login.status_code == 401

    good_login = client.post("/api/auth/login", json={"password": "SuperSecretAdmin!99"})
    assert good_login.status_code == 200
    assert good_login.json()["role"] == "admin"
    assert "httponly" in good_login.headers.get("set-cookie", "").lower()
    assert "samesite=strict" in good_login.headers.get("set-cookie", "").lower()

    assert client.get("/api/auth/me").json()["role"] == "admin"
    sec_status = client.get("/api/admin/security-status")
    assert sec_status.status_code == 200
    assert sec_status.json()["password_hash_configured"] is True
    assert "test_admin_bearer_secret" not in sec_status.text

    client.post("/api/auth/logout")
    assert client.get("/api/admin/security-status").status_code == 401

    # 4. Bearer API key auth works on admin endpoints with bounded query checks
    res_bad_count = client.post(
        "/api/run/step1_ast?count=999999",
        headers={"Authorization": "Bearer test_admin_bearer_secret_123456"},
    )
    assert res_bad_count.status_code == 422

    # 5. Fail closed in production mode when no credentials configured
    monkeypatch.setenv("CLICK_BENCH_ENV", "production")
    monkeypatch.delenv("CLICK_BENCH_ADMIN_PASSWORD_HASH", raising=False)
    monkeypatch.delenv("CLICK_BENCH_API_KEY", raising=False)
    prod_app = create_app(config)
    prod_client = TestClient(prod_app)
    assert prod_app.state.security.local_dev_token is None
    assert prod_client.post("/api/run/step1_ast").status_code == 401
    assert prod_client.post("/api/auth/login", json={"password": "anything"}).status_code == 401
    monkeypatch.setenv("CLICK_BENCH_ENV", "development")

    # 6. AST injection & sandbox escape vectors blocked in /api/audit-custom
    ast_client = TestClient(create_app(config))
    malicious_payloads = [
        ("import os\nx = 1\n", "def test_x(): pass\n", "Disallowed import"),
        ("import math, os\nx = 1\n", "def test_x(): pass\n", "Disallowed import"),
        ("x = __import__('os')\n", "def test_x(): pass\n", "Disallowed identifier"),
        ("x = open('/etc/passwd').read()\n", "def test_x(): pass\n", "Disallowed identifier"),
        ("x = eval('1+1')\n", "def test_x(): pass\n", "Disallowed identifier"),
        ("x = ().__class__.__bases__[0].__subclasses__()\n", "def test_x(): pass\n", "Disallowed attribute"),
        ("x = 1\n", "def test_leak(monkeypatch): pass\n", "Disallowed pytest fixture"),
    ]
    for mod_code, t_code, expected_err in malicious_payloads:
        r = ast_client.post(
            "/api/audit-custom",
            json={"original_code": "x = 0\n", "modified_code": mod_code, "test_code": t_code},
        )
        assert r.status_code == 400
        assert expected_err in r.json()["detail"]

    # 7. Request size limit (413) and field code length limits enforced
    oversized_body = "x" * 300_000
    res_413 = client.post(
        "/api/audit-custom",
        content=f'{{"original_code":"","modified_code":"{oversized_body}","test_code":"pass"}}',
        headers={"Content-Type": "application/json"},
    )
    assert res_413.status_code == 413

    # 8. Invalid inputs rejected cleanly on /api/generate-single
    assert client.post("/api/generate-single", json={"module_name": "../../etc/passwd"}).status_code == 422
    assert client.post("/api/generate-single", json={"seed": -5}).status_code == 422

    # 9. CORS rejects untrusted origin and never enables allow_credentials with wildcard
    res_cors_evil = client.options(
        "/api/health",
        headers={"Origin": "https://evil.com", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in {k.lower() for k in res_cors_evil.headers.keys()}
    assert res_cors_evil.headers.get("Access-Control-Allow-Credentials", "false") != "true"

    res_cors_ok = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:8000", "Access-Control-Request-Method": "GET"},
    )
    assert res_cors_ok.headers.get("Access-Control-Allow-Origin") == "http://localhost:8000"

    # 10. Rate limit triggers HTTP 429 on /api/auth/login brute-force attempts & /api/audit-custom floods
    rate_codes = [client.post("/api/auth/login", json={"password": "bad"}).status_code for _ in range(8)]
    assert 429 in rate_codes
    flood_codes = [
        ast_client.post(
            "/api/audit-custom",
            json={"original_code": "x=1\n", "modified_code": "x=2\n", "test_code": "def test_x(): assert True\n"},
        ).status_code
        for _ in range(4)
    ]
    assert 429 in flood_codes

    # 11. Subprocess secret environment isolation in GitWorktreeSandbox
    with GitWorktreeSandbox(config.target_repo, config.pinned_commit, tmp_path / "wt") as sb:
        leak_test = sb.worktree_path / "tests" / "test_env_isolation_tmp.py"
        leak_test.write_text(
            "import os\ndef test_no_secret_env():\n"
            "    assert 'OPENAI_API_KEY' not in os.environ\n"
            "    assert 'CLICK_BENCH_API_KEY' not in os.environ\n",
            encoding="utf-8",
        )
        rc, out = sb.run_pytest("tests/test_env_isolation_tmp.py")
        assert rc == 0, out

        # Verify path traversal blocked in _fallback_apply_patch
        evil_patch = "--- /dev/null\n+++ b/../../escaped_secret.txt\n@@ -0,0 +1,1 @@\n+pwn\n"
        assert sb._fallback_apply_patch(evil_patch) is False
        assert not (sb.worktree_path.parent.parent / "escaped_secret.txt").exists()

    # 12. HTML report generator escapes XSS payloads
    rep_cfg = config.model_copy(update={"reports_dir": tmp_path / "reports"})
    rep = BenchmarkReporter(rep_cfg)
    cand = TaskSynthesizer(config).generate_task(
        "task_xss", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42
    )
    cand.title = "<script>alert(1)</script>"
    val = TaskValidationRecord(
        task_id="task_xss",
        passed_all_gates=True,
        gate_1=GateResult(gate_name="G1", passed=True, exit_code=0, output="ok"),
        gate_2=GateResult(gate_name="G2", passed=True, exit_code=0, output="ok"),
        gate_3=GateResult(gate_name="G3", passed=True, exit_code=0, output="ok"),
    )
    brec = BenchmarkRecord(
        task_id="task_xss",
        model_name="<img src=x onerror=alert(1)>",
        archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
        difficulty=DifficultyTier.TIER_1_EASY,
        pass_at_1=True,
        regression_free=True,
        syntax_valid=True,
        execution_time_seconds=1.0,
        tokens_used=100,
    )
    _, _, html_path = rep.generate_reports([cand], [val], [brec])
    html_out = html_path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html_out
    assert "<img src=x onerror=alert(1)>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out


def test_ast_security_scanner_gate_0(config, tmp_path):
    """Verify ASTSecurityScanner (Gate 0) blocks malicious patches and allows clean Click patches."""
    from click_bench.sandbox import ThreeGateVerificationEngine
    from click_bench.security import ASTSecurityScanner

    scanner = ASTSecurityScanner()

    malicious_patches = [
        ("os.system", "--- /dev/null\n+++ b/tests/test_evil.py\n@@ -0,0 +1,3 @@\n+import os\n+def test_pwn():\n+    os.system('id')\n"),
        ("subprocess.run", "--- /dev/null\n+++ b/tests/test_evil.py\n@@ -0,0 +1,3 @@\n+import subprocess\n+def test_pwn():\n+    subprocess.run(['ls'])\n"),
        ("eval", "--- /dev/null\n+++ b/tests/test_evil.py\n@@ -0,0 +1,2 @@\n+def test_pwn():\n+    eval('1+1')\n"),
        ("write_open", "--- /dev/null\n+++ b/tests/test_evil.py\n@@ -0,0 +1,2 @@\n+def test_pwn():\n+    open('/tmp/x', 'w').write('bad')\n"),
        ("dunder_getattr", "--- /dev/null\n+++ b/tests/test_evil.py\n@@ -0,0 +1,2 @@\n+def test_pwn():\n+    getattr(test_pwn, '__globals__')\n"),
        ("subclasses_escape", "--- /dev/null\n+++ b/tests/test_evil.py\n@@ -0,0 +1,2 @@\n+def test_pwn():\n+    ().__class__.__bases__[0].__subclasses__()\n"),
    ]
    for label, patch_text in malicious_patches:
        passed, violations = scanner.scan_patch(patch_text, repo_path=config.target_repo)
        assert passed is False, f"Expected Gate 0 to block {label}"
        assert len(violations) >= 1

    # Clean Click task passes Gate 0
    synth = TaskSynthesizer(config)
    clean_task = synth.generate_task("task_clean", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    g0 = scanner.scan_patches([clean_task.solution_patch, clean_task.test_patch], repo_path=config.target_repo)
    assert g0["passed"] is True
    assert g0["violations"] == []

    # ThreeGateVerificationEngine rejects malicious task at Gate 0 before worktree execution
    evil_task = clean_task.model_copy(
        update={
            "task_id": "task_evil",
            "test_patch": malicious_patches[1][1],
        }
    )
    iso_cfg = config.model_copy(update={"worktrees_dir": tmp_path / "wt_gate0"})
    engine = ThreeGateVerificationEngine(iso_cfg)
    rec = engine.verify_candidate(evil_task, promote=False)
    assert rec.passed_all_gates is False
    assert rec.gate_0_security["passed"] is False
    assert len(rec.gate_0_security["violations"]) >= 1
    assert "Gate 0" in (rec.failure_reason or "")
    assert rec.gate_1.exit_code == -1


def test_ast_mutator_hard_logical_flaws():
    """Verify ASTMutator flips comparison boundaries, perturbs returns to None, and strips pass_context."""
    from click_bench.mutator import ASTMutator

    mutator = ASTMutator(seed=42)

    src_cmp = "def check(x):\n    if x < 10:\n        return True\n    return False\n"
    mut_cmp, _, _ = mutator.mutate_source(src_cmp, "cmp.py", strategy="comparison")
    assert "x <= 10" in mut_cmp

    mut_ret, _, _ = mutator.mutate_source(src_cmp, "ret.py", strategy="return_val")
    assert "return None" in mut_ret

    src_dec = "@click.pass_context\ndef sub(ctx):\n    return ctx.obj\n"
    mut_dec, desc_dec, _ = mutator.mutate_source(src_dec, "dec.py", strategy="decorator_strip")
    assert "pass_context" not in mut_dec
    assert "Stripped decorator" in desc_dec


def test_harbor_task_package_and_cli_rewards(config, tmp_path, monkeypatch):
    """Verify Harbor 0.25.* task directory layout (no legacy flat files), TOML loading, and 3-Gate CLI rewards."""
    import json
    import os
    import subprocess
    from harbor.models.task.task import Task
    from click_bench.config import load_task_candidate_from_harbor_dir
    from click_bench.sandbox import ThreeGateVerificationEngine
    from click_bench.synthesizer import write_harbor_task_package

    synth = TaskSynthesizer(config)
    cand = synth.generate_task("task_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    task_dir = write_harbor_task_package(tmp_path / "task_001", cand, config.pinned_commit)

    # Assert Harbor v0.25.x layout and absence of legacy flat files
    assert (task_dir / "instruction.md").exists()
    assert (task_dir / "task.toml").exists()
    assert (task_dir / "environment" / "Dockerfile").exists()
    assert (task_dir / "solution" / "solve.sh").exists()
    assert os.access(task_dir / "solution" / "solve.sh", os.X_OK)
    assert (task_dir / "solution" / "solution.patch").exists()
    assert (task_dir / "tests" / "test.sh").exists()
    assert os.access(task_dir / "tests" / "test.sh", os.X_OK)
    assert (task_dir / "tests" / "test.patch").exists()
    assert not (task_dir / "task.json").exists()
    assert not (task_dir / "specification.md").exists()
    assert not (task_dir / "solution.patch").exists()
    assert not (task_dir / "test.patch").exists()
    f2p = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
    p2p = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))
    assert len(f2p) >= 1 and len(p2p) >= 1

    # Validate against Harbor 0.25.* Task model and load_task_candidate_from_harbor_dir
    harbor_task = Task(task_dir)
    assert harbor_task.config.metadata["task_id"] == "task_001"
    assert harbor_task.config.metadata["base_commit"] == config.pinned_commit
    loaded_cand = load_task_candidate_from_harbor_dir(task_dir)
    assert loaded_cand.task_id == "task_001"
    assert loaded_cand.archetype == BehavioralArchetype.CUSTOM_PARAM_TYPE

    # Verify ThreeGateVerificationEngine Harbor CLI 3-Gate rewards end-to-end
    iso_cfg = config.model_copy(
        update={"candidates_dir": tmp_path, "worktrees_dir": tmp_path / "wt_harbor"}
    )
    engine = ThreeGateVerificationEngine(iso_cfg)
    monkeypatch.setattr(engine, "_harbor_binary", lambda: "harbor")

    def fake_run(cmd, capture_output=True, text=True, timeout=300, **kwargs):
        out_idx = cmd.index("-o") + 1
        agent_idx = cmd.index("-a") + 1
        out_dir_str = cmd[out_idx]
        out_path = Path(out_dir_str) / "trial_1" / "verifier"
        out_path.mkdir(parents=True, exist_ok=True)
        if cmd[agent_idx] == "nop" or "gate3" in out_dir_str:
            reward = "0"
        else:
            reward = "1"
        (out_path / "reward.txt").write_text(reward, encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    record = engine.verify_candidate(cand, promote=False)
    assert record.passed_all_gates is True
    assert record.gate1_nop_reward == 0.0
    assert record.gate2_oracle_reward == 1.0
    assert record.gate3_mutated_oracle_reward == 0.0
    assert record.reward_drop == 1.0


def test_benchmark_rejects_malformed_non_unified_diff(config, monkeypatch):
    """Verify raw indented snippets are rejected before entering GitWorktreeSandbox."""
    from click_bench.benchmark import BenchmarkRunner, ModelSolver, validate_unified_diff

    synth = TaskSynthesizer(config)
    cand = synth.generate_task("task_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    solver = ModelSolver("gemini:gemini-3.5-flash-lite", config)

    fenced_resp = (
        "Here is the fix:\n"
        "```diff\n"
        "--- a/src/click/types.py\n"
        "+++ b/src/click/types.py\n"
        "@@ -10,1 +10,1 @@\n"
        "-pass\n"
        "+return value\n"
        "```\n"
    )
    extracted = solver._extract_diff(fenced_resp)
    ok_valid, err_valid = validate_unified_diff(extracted)
    assert ok_valid is True and err_valid == ""

    raw_indented = "    def convert(self, value, param, ctx):\n        return value"
    ok_bad, err_bad = validate_unified_diff(raw_indented)
    assert ok_bad is False
    assert "Malformed diff format" in err_bad

    monkeypatch.setattr(ModelSolver, "solve", lambda self, c, s: (raw_indented, 120, 0.5))
    runner = BenchmarkRunner(config)
    rec = runner.evaluate_model_on_task("gemini:gemini-3.5-flash-lite", cand, seed=42)
    assert rec.pass_at_1 is False
    assert rec.syntax_valid is False
    assert "Malformed diff format" in (rec.error_message or "")


def test_fastapi_native_telemetry_disabled_compat(config, monkeypatch):
    """Verify create_app disables NativeTelemetry so opentelemetry-api>=1.46.0 does not raise TypeError."""
    from fastapi.testclient import TestClient
    from opentelemetry import _logs
    from click_bench.server import create_app

    class StrictLoggerProvider:
        def get_logger(self, name, version=None):
            return None

    monkeypatch.setattr(_logs, "get_logger_provider", lambda: StrictLoggerProvider())

    def _boom_get_logger(*args, **kwargs):
        raise TypeError("simulated opentelemetry-api>=1.46.0 signature mismatch")

    monkeypatch.setattr(_logs, "get_logger", _boom_get_logger)

    app = create_app(config)
    assert app._native_telemetry.enabled() is False
    res = TestClient(app).get("/api/health")
    assert res.status_code == 200


def test_search_replace_extractor_applier_and_prompt_source(config, tmp_path):
    """Verify real source context prompts, whitespace-preserving extractor, programmatic applier, and pass@3 exclusions."""
    from click_bench.benchmark import (
        ModelPromptBuilder,
        ModelSolver,
        apply_edit_blocks,
        extract_edit_blocks,
    )
    from click_bench.config import BenchmarkRecord, GateResult, TaskValidationRecord
    from click_bench.reporter import MetricsAggregator

    synth = TaskSynthesizer(config)
    cand = synth.generate_task("task_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    prompt = ModelPromptBuilder.build_prompt(cand, config.target_repo)
    assert "Source Context: `src/click/types.py`" in prompt or "Source File: `src/click/types.py`" in prompt
    assert "class ParamType:" in prompt
    assert "SEARCH/REPLACE" in prompt
    # Never leak gold or test patches into prompt
    assert cand.solution_patch.strip() not in prompt
    assert cand.test_patch.strip() not in prompt

    # Preserve leading indentation on first code line inside _extract_diff and extract_edit_blocks
    solver = ModelSolver("gemini:gemini-2.5-flash", config)
    fenced = "```diff\n    def helper(x):\n        return x + 1\n```"
    extracted_raw = solver._extract_diff(fenced)
    assert extracted_raw.startswith("    def helper(x):")

    sr_response = (
        "Here is the update:\n"
        "### File: sample.py\n"
        "<<<<<<< SEARCH\n"
        "    def value(self):\n"
        "        return 1\n"
        "=======\n"
        "    def value(self):\n"
        "        return 2\n"
        ">>>>>>> REPLACE\n"
    )
    blocks = extract_edit_blocks(sr_response, default_files=["sample.py"])
    assert len(blocks) == 1
    assert blocks[0].search.startswith("    def value(self):")

    sample_file = tmp_path / "sample.py"
    sample_file.write_text("class Box:\n    def value(self):\n        return 1\n", encoding="utf-8")
    ok, msg = apply_edit_blocks(tmp_path, blocks)
    assert ok is True, msg
    assert "return 2" in sample_file.read_text(encoding="utf-8")

    # Whitespace-tolerant indent match
    sample_file.write_text("class Box:\n        def value(self):\n            return 1\n", encoding="utf-8")
    ok_tol, msg_tol = apply_edit_blocks(tmp_path, blocks)
    assert ok_tol is True, msg_tol
    assert "return 2" in sample_file.read_text(encoding="utf-8")

    # Reject path escape
    bad_blocks = extract_edit_blocks("### File: ../escape.py\n<<<<<<< SEARCH\nx\n=======\ny\n>>>>>>> REPLACE\n")
    ok_esc, err_esc = apply_edit_blocks(tmp_path, bad_blocks)
    assert ok_esc is False and "escapes" in err_esc.lower()

    # Verify reporter excludes API errors from pass@1 and pass@3 denominators and drops dead models
    val_record = TaskValidationRecord(
        task_id="task_001",
        passed_all_gates=True,
        gate_1=GateResult(gate_name="Gate 1", passed=True, exit_code=0, output="OK"),
        gate_2=GateResult(gate_name="Gate 2", passed=True, exit_code=0, output="OK"),
        gate_3=GateResult(gate_name="Gate 3", passed=True, exit_code=0, output="OK"),
    )
    recs = [
        BenchmarkRecord(
            task_id="task_001",
            model_name="gemini:gemini-2.5-flash",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_1_EASY,
            pass_at_1=False,
            regression_free=True,
            syntax_valid=True,
            execution_time_seconds=1.0,
            tokens_used=100,
            attempt_seed=42,
        ),
        BenchmarkRecord(
            task_id="task_001",
            model_name="gemini:gemini-2.5-flash",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_1_EASY,
            pass_at_1=True,
            regression_free=True,
            syntax_valid=True,
            execution_time_seconds=1.1,
            tokens_used=120,
            attempt_seed=43,
        ),
        BenchmarkRecord(
            task_id="task_001",
            model_name="gemini:gemini-2.5-flash",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_1_EASY,
            pass_at_1=False,
            regression_free=False,
            syntax_valid=False,
            execution_time_seconds=0.5,
            tokens_used=0,
            attempt_seed=44,
            api_error=True,
            error_message="# Gemini API call error: 503 UNAVAILABLE",
        ),
        BenchmarkRecord(
            task_id="task_001",
            model_name="gemini:dead-model",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_1_EASY,
            pass_at_1=False,
            regression_free=False,
            syntax_valid=False,
            execution_time_seconds=5.0,
            tokens_used=0,
            attempt_seed=42,
            api_error=True,
            error_message="# Gemini API call error: 504 DEADLINE_EXCEEDED",
        ),
    ]
    iso_cfg = config.model_copy(update={"project_root": tmp_path})
    metrics = MetricsAggregator(iso_cfg).compute_all_metrics([cand], [val_record], recs)
    mb = metrics["models_benchmark"]
    assert "gemini:dead-model" not in mb
    assert "gemini:dead-model" in metrics["metadata"]["dropped_dead_models"]
    m_live = mb["gemini:gemini-2.5-flash"]
    assert m_live["pass_at_1_rate"] == 0.0
    assert m_live["pass_at_3_rate"] == 100.0
    assert m_live["syntax_valid"] == 100.0
    assert m_live["api_error_count"] == 1


def test_repo_agnostic_analyzer_and_custom_repo_synthesis(tmp_path):
    """Verify ClickASTAnalyzer and TaskSynthesizer work cleanly on arbitrary pure-Python repos."""
    from click_bench.ast_analyzer import RepoASTAnalyzer
    from click_bench.config import compute_empirical_difficulty

    custom_repo = tmp_path / "sample_pkg_repo"
    pkg_dir = custom_repo / "src" / "miniutil"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "__init__.py").write_text(
        '"""Minimal package."""\ndef slugify(text: str) -> str:\n    return text.strip().lower()\n',
        encoding="utf-8",
    )
    analyzer = RepoASTAnalyzer(custom_repo)
    summary = analyzer.summary()
    assert summary["is_click_repo"] is False
    assert summary["modules_count"] == 1
    assert summary["functions_count"] == 1

    custom_cfg = PipelineConfig(
        project_root=tmp_path,
        target_repo=custom_repo,
        candidates_dir=tmp_path / "cands",
        verified_dir=tmp_path / "ver",
        reports_dir=tmp_path / "rep",
        seed=42,
    )
    custom_cfg.ensure_directories()
    synth = TaskSynthesizer(custom_cfg)
    cand = synth.generate_task("custom_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    assert cand.target_files == ["src/miniutil/__init__.py"]
    assert "_bench_validate_custom_001" in cand.solution_patch
    emp = compute_empirical_difficulty(cand.solution_patch, cand.target_files, pass_at_1_mean=0.5, pass_at_3_mean=1.0)
    assert 0.0 <= emp["difficulty_score"] <= 1.0
    assert emp["files_touched"] == 1


def test_frontend_archive_preview_and_safe_rendering():
    """Verify vendored JSZip archive parsing, path whitelist, error states, and XSS-safe DOM guards."""
    import json
    import re
    import shutil
    import subprocess
    from pathlib import Path

    project_root = Path(__file__).resolve().parent.parent
    static_dir = project_root / "src" / "click_bench" / "static"
    app_js = (static_dir / "app.js").read_text(encoding="utf-8")
    index_html = (static_dir / "index.html").read_text(encoding="utf-8")

    # Zero unsafe innerHTML assignments or inline handlers/scripts
    assert not re.search(r"\.(?:innerHTML|outerHTML)\s*[+]?=", app_js)
    assert 'download="' not in index_html
    assert "Preview Harbor Archive (.zip)" in index_html

    node_bin = shutil.which("node")
    if node_bin:
        node_script = """
        const fs = require("fs");
        const path = require("path");
        const assert = require("assert");
        const JSZip = require("./src/click_bench/static/vendor/jszip.min.js");
        const app = require("./src/click_bench/static/app.js");

        (async () => {
          assert.strictEqual(JSZip.version, "3.10.1");
          assert.strictEqual(app.isSafeRelativeHarborPath("../evil.txt"), false);
          assert.strictEqual(app.isSafeRelativeHarborPath("/etc/passwd"), false);
          assert.strictEqual(app.isSafeRelativeHarborPath("task_001\\\\instruction.md"), false);
          assert.strictEqual(app.isAllowedHarborMemberPath("task.toml"), true);
          assert.strictEqual(app.isAllowedHarborMemberPath("extra.exe"), false);

          // 1. Parse real built Harbor archive
          const zipBuf = fs.readFileSync("./public/harbor_click_benchmark.zip");
          const tasks = JSON.parse(fs.readFileSync("./public/data/tasks.json", "utf-8"));
          const allowed = new Set(tasks.map((t) => t.task_id));
          const parsed = await app.parseSafeHarborArchiveWithJSZip(zipBuf, allowed, JSZip);
          assert.strictEqual(parsed.taskIds.length, 19);
          assert.strictEqual(parsed.skippedCount, 0);
          assert.strictEqual(parsed.missingFilesByTask.size, 0);

          // 2. Reject corrupt buffer explicitly
          await assert.rejects(
            () => app.parseSafeHarborArchiveWithJSZip(Buffer.from("not-a-zip"), allowed, JSZip),
            /Corrupt or unsupported ZIP archive/
          );

          // 3. Skip unsafe/unknown entries and report missing required files
          const customZip = new JSZip();
          customZip.file("task_001/instruction.md", "# spec");
          customZip.file("task_001/task.toml", "schema_version = '1.4'");
          customZip.file("task_001/extra.exe", "bad");
          customZip.file("task_999/instruction.md", "unknown task");
          customZip.file("../escape.txt", "traversal");
          const customBuf = await customZip.generateAsync({ type: "arraybuffer" });
          const safeRes = await app.parseSafeHarborArchiveWithJSZip(customBuf, allowed, JSZip);
          assert.deepStrictEqual(safeRes.taskIds, ["task_001"]);
          assert.strictEqual(safeRes.entryCount, 2);
          assert.strictEqual(safeRes.skippedCount, 3);
          assert.ok(safeRes.missingFilesByTask.get("task_001").includes("solution/solution.patch"));

          // 4. Diagnostic classification & unavailable metric formatting
          assert.strictEqual(app.classifyDiagnosticCategory({ error_message: "# Gemini API call error: 504 DEADLINE_EXCEEDED" }), "api_error");
          assert.strictEqual(app.classifyDiagnosticCategory({ error_message: "Syntax error in modified file src/click/types.py" }), "syntax_failure");
          assert.strictEqual(app.classifyDiagnosticCategory({ error_message: "Malformed diff format" }), "invalid_patch");
          assert.strictEqual(app.classifyDiagnosticCategory({ error_message: "Regressions detected on existing tests" }), "regression_failure");
          assert.strictEqual(app.classifyDiagnosticCategory({ error_message: "Feature tests failed (exit code 1)." }), "test_failure");
          assert.strictEqual(app.fmtMetric(null, "%", "m1", "pass_at_1"), "n/a");

          // 5. Leaderboard sorting & partial fetch error preservation
          const sortedDesc = app.sortLeaderboardEntries(
            [
              { model_id: "a", pass_at_1_rate: 57.1, error_details: [1, 2] },
              { model_id: "b", pass_at_1_rate: 62.5, error_details: [1] },
              { model_id: "c", pass_at_1_rate: null, error_details: [] },
            ],
            "pass_at_1_rate",
            "desc"
          );
          assert.deepStrictEqual(sortedDesc.map((x) => x.model_id), ["b", "a", "c"]);
          const sortedErrAsc = app.sortLeaderboardEntries(
            [
              { model_id: "a", error_details: [1, 2, 3] },
              { model_id: "b", error_details: [1] },
            ],
            "error_count",
            "asc"
          );
          assert.deepStrictEqual(sortedErrAsc.map((x) => x.model_id), ["b", "a"]);

          const partial = app.evaluatePartialFetchResults({
            tasks: { ok: true, url: "./data/tasks.json", value: [{ task_id: "task_001" }] },
            tasksFull: { ok: true, url: "./data/tasks_full.json", value: [{ task_id: "task_001" }] },
            metrics: { ok: true, url: "./data/metrics.json", value: { ok: true } },
            benchmark: { ok: false, url: "./data/benchmark.json", error: "HTTP 500" },
            funnel: { ok: false, url: "./data/funnel.json", error: "HTTP 404" },
          });
          assert.strictEqual(partial.validated.tasks.length, 1);
          assert.strictEqual(partial.validated.benchmark, null);
          assert.strictEqual(partial.errors.length, 1);
          assert.ok(partial.errors[0].includes("./data/benchmark.json"));
          console.log("JSZIP_FRONTEND_TESTS_PASSED");
        })();
        """
        proc = subprocess.run(
            [node_bin, "-e", node_script],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            check=True,
        )
        assert "JSZIP_FRONTEND_TESTS_PASSED" in proc.stdout


def test_provider_retry_classification_and_observed_extraction_hardening(config, tmp_path, monkeypatch):
    """Verify transient Retry-After backoff, zero retries on permanent errors, budget timeout, and patch extraction fixes."""
    from types import SimpleNamespace
    from typer.testing import CliRunner
    from click_bench.benchmark import (
        BenchmarkRunner,
        ModelSolver,
        ProviderCallResult,
        apply_edit_blocks,
        extract_edit_blocks,
    )
    from click_bench.cli import app as cli_app
    from click_bench.config import GateResult, TaskValidationRecord
    from click_bench.reporter import MetricsAggregator

    synth = TaskSynthesizer(config)
    cand = synth.generate_task("task_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)

    # 1. Observed Gemini failures: backticked File header (task_016/seed_42) + bare SEARCH (task_008/seed_44)
    backtick_resp = (
        "Here is the change:\n"
        "### File: `src/click/formatting.py`\n"
        "<<<<<<< SEARCH\n"
        "def iter_rows(rows):\n"
        "=======\n"
        "def iter_rows(rows):\n"
        "    rows = list(rows)\n"
        ">>>>>>> REPLACE\n"
    )
    bt_blocks = extract_edit_blocks(backtick_resp)
    assert len(bt_blocks) == 1
    assert bt_blocks[0].file_path == "src/click/formatting.py"

    bare_search_resp = (
        "```python\n"
        "SEARCH\n"
        "    def format_completion(self, item):\n"
        "        return item.value\n"
        "=======\n"
        "    def format_completion(self, item):\n"
        "        return str(item.value)\n"
        ">>>>>>> REPLACE\n"
        "```\n"
    )
    bare_blocks = extract_edit_blocks(bare_search_resp, default_files=["src/click/shell_completion.py"])
    assert len(bare_blocks) == 1
    assert bare_blocks[0].search.startswith("    def format_completion")

    # 2. Unexpected indent prevention on top-level verbatim replacement
    indented_file = tmp_path / "top.py"
    indented_file.write_text("VALUE = 1\n", encoding="utf-8")
    top_blocks = extract_edit_blocks(
        "### File: top.py\n<<<<<<< SEARCH\nVALUE = 1\n=======\n    VALUE = 2\n>>>>>>> REPLACE\n"
    )
    ok_top, msg_top = apply_edit_blocks(tmp_path, top_blocks)
    assert ok_top is True, msg_top
    assert indented_file.read_text(encoding="utf-8") == "VALUE = 2\n"

    # 3. Mocked provider retries: transient 503 with Retry-After succeeds cleanly
    clock = [0.0]
    sleeps: list[float] = []

    def fake_mono() -> float:
        return clock[0]

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock[0] += sec

    class FakeTransientErr(Exception):
        def __init__(self, msg, code=503, retry_after="2.5"):
            super().__init__(msg)
            self.status_code = code
            self.headers = {"Retry-After": retry_after}

    calls = {"n": 0}

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise FakeTransientErr("503 UNAVAILABLE", code=503, retry_after="3.0")
            return SimpleNamespace(
                text=backtick_resp,
                usage_metadata=SimpleNamespace(total_token_count=321),
            )

    solver = ModelSolver(
        "gemini:gemini-3.5-flash-lite",
        config,
        max_attempts=4,
        retry_budget_seconds=20.0,
        sleep_fn=fake_sleep,
        monotonic_fn=fake_mono,
    )
    patch, toks, _ = solver._call_gemini_with_client(
        SimpleNamespace(models=FakeModels()), cand, task_seed=42, temperature=0.0
    )
    assert calls["n"] == 2
    assert sleeps == [3.0]
    assert toks == 321
    assert solver.last_call_result is not None
    assert solver.last_call_result.is_api_error is False
    assert solver.last_call_result.retries_attempted == 1
    assert "src/click/formatting.py" in patch

    # 4. Permanent error (401 UNAUTHENTICATED / invalid API key): zero retries!
    perm_calls = {"n": 0}

    class FakePermModels:
        def generate_content(self, **kwargs):
            perm_calls["n"] += 1
            raise FakeTransientErr("401 UNAUTHENTICATED: API_KEY_INVALID", code=401, retry_after="0")

    sleeps.clear()
    clock[0] = 0.0
    out_p, toks_p, _ = solver._call_gemini_with_client(
        SimpleNamespace(models=FakePermModels()), cand, task_seed=42, temperature=0.0
    )
    assert perm_calls["n"] == 1
    assert sleeps == []
    assert out_p == "" and toks_p == 0
    assert solver.last_call_result is not None
    assert solver.last_call_result.is_api_error is True
    assert solver.last_call_result.status_code == 401
    assert solver.last_call_result.retries_attempted == 0

    # 5. Timeout / retry budget exhaustion produces structured API error (generated_patch=None)
    timeout_calls = {"n": 0}

    class FakeTimeoutModels:
        def generate_content(self, **kwargs):
            timeout_calls["n"] += 1
            raise FakeTransientErr("504 DEADLINE_EXCEEDED: timed out", code=504, retry_after="10.0")

    tight_solver = ModelSolver(
        "gemini:gemini-3.5-flash",
        config,
        max_attempts=4,
        retry_budget_seconds=8.0,
        max_backoff_seconds=12.0,
        sleep_fn=fake_sleep,
        monotonic_fn=fake_mono,
    )
    sleeps.clear()
    clock[0] = 0.0
    tight_solver._call_gemini_with_client(
        SimpleNamespace(models=FakeTimeoutModels()), cand, task_seed=42, temperature=0.0
    )
    # 10.0s Retry-After exceeds 8.0s remaining budget -> stops cleanly on attempt 1 without oversleeping
    assert timeout_calls["n"] == 1
    assert sleeps == []
    assert tight_solver.last_call_result is not None
    assert tight_solver.last_call_result.is_api_error is True
    assert tight_solver.last_call_result.status_code == 504

    def fake_timeout_solve(self, c, s):
        self.last_call_result = ProviderCallResult(
            text="",
            tokens=0,
            is_api_error=True,
            error_message="Gemini API call error: 504 DEADLINE_EXCEEDED",
            status_code=504,
            retries_attempted=1,
        )
        return "", 0, 1.5, ""

    monkeypatch.setattr(ModelSolver, "solve", fake_timeout_solve)
    runner = BenchmarkRunner(config)
    rec = runner.evaluate_model_on_task("gemini:gemini-3.5-flash", cand, seed=42)
    assert rec.api_error is True
    assert rec.failure_category == "api_error"
    assert rec.error_status_code == 504
    assert rec.api_retry_count == 1
    assert rec.generated_patch is None

    # Verify MetricsAggregator keeps structured API errors out of denominators and preserves failure_category
    val_record = TaskValidationRecord(
        task_id="task_001",
        passed_all_gates=True,
        gate_1=GateResult(gate_name="Gate 1", passed=True, exit_code=0, output="OK"),
        gate_2=GateResult(gate_name="Gate 2", passed=True, exit_code=0, output="OK"),
        gate_3=GateResult(gate_name="Gate 3", passed=True, exit_code=0, output="OK"),
    )
    agg = MetricsAggregator(config.model_copy(update={"project_root": tmp_path})).compute_all_metrics(
        [cand], [val_record], [rec]
    )
    assert "gemini:gemini-3.5-flash" in agg["metadata"]["dropped_dead_models"]

    # 6. Safe live smoke-test CLI fails cleanly when GEMINI_API_KEY is missing (never prints secrets)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    cli_res = CliRunner().invoke(cli_app, ["smoke-test-provider", "--model", "gemini:gemini-3.5-flash-lite"])
    assert cli_res.exit_code == 1
    assert "GEMINI_API_KEY is not set" in cli_res.output


def test_rate_limit_retry_pacing_and_coverage_metrics(config, tmp_path, monkeypatch):
    """Verify 429/503/504 backoff+jitter+retryDelay parsing, concurrency=1 pacing, rerun merge, and coverage badges."""
    import json
    import sys
    import threading
    from pathlib import Path
    from types import SimpleNamespace

    from click_bench.benchmark import (
        BenchmarkRunner,
        ModelSolver,
        ProviderCallResult,
        _extract_http_status_and_retry_after,
    )
    from click_bench.config import BenchmarkRecord, GateResult, TaskValidationRecord
    from click_bench.reporter import MetricsAggregator
    from click_bench.synthesizer import TaskSynthesizer

    # 1. Body retryDelay + Please retry duration parsing
    class BodyDelayErr(Exception):
        pass

    st1, d1 = _extract_http_status_and_retry_after(
        BodyDelayErr("429 RESOURCE_EXHAUSTED Please retry in 1m5.5s. {'retryDelay': '65.5s'}")
    )
    assert st1 == 429
    assert d1 == 65.5

    st2, d2 = _extract_http_status_and_retry_after(BodyDelayErr("503 UNAVAILABLE Please retry in 2.25s."))
    assert st2 == 503
    assert d2 == 2.25

    # 2. Configurable retry cap & total sleep cap + backoff jitter honoring error-body retryDelay
    synth = TaskSynthesizer(config)
    cand1 = synth.generate_task("task_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    cand2 = synth.generate_task("task_002", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_2_MEDIUM, 42)

    clock = [0.0]
    sleeps: list[float] = []
    attempts = {"n": 0}

    class BodyRetryModels:
        def generate_content(self, **kwargs):
            attempts["n"] += 1
            if attempts["n"] <= 2:
                raise BodyDelayErr("429 RESOURCE_EXHAUSTED {'retryDelay': '2.5s'}")
            return SimpleNamespace(
                text="### File: src/click/types.py\n<<<<<<< SEARCH\npass\n=======\npass\n>>>>>>> REPLACE\n",
                usage_metadata=SimpleNamespace(total_token_count=100),
            )

    cfg_retry = config.model_copy(
        update={
            "provider_max_retries": 3,
            "provider_retry_budget_seconds": 10.0,
            "provider_max_backoff_seconds": 6.0,
        }
    )
    solver = ModelSolver(
        "gemini:gemini-3.5-flash",
        cfg_retry,
        sleep_fn=lambda sec: (sleeps.append(sec), clock.__setitem__(0, clock[0] + sec)),
        monotonic_fn=lambda: clock[0],
    )
    _, _, _ = solver._call_gemini_with_client(SimpleNamespace(models=BodyRetryModels()), cand1, task_seed=42, temperature=0.0)
    assert attempts["n"] == 3
    assert len(sleeps) == 2
    assert sleeps[0] == 2.5
    assert sleeps[1] >= 2.5
    assert sum(sleeps) <= 10.0

    # Cap total retries to max_retries=1 when all calls fail with 504
    sleeps.clear()
    clock[0] = 0.0
    fail_attempts = {"n": 0}

    class Always504Models:
        def generate_content(self, **kwargs):
            fail_attempts["n"] += 1
            raise BodyDelayErr("504 DEADLINE_EXCEEDED")

    solver_cap = ModelSolver(
        "gemini:gemini-3.5-flash",
        cfg_retry,
        max_retries=1,
        retry_budget_seconds=20.0,
        sleep_fn=lambda sec: (sleeps.append(sec), clock.__setitem__(0, clock[0] + sec)),
        monotonic_fn=lambda: clock[0],
    )
    solver_cap._call_gemini_with_client(SimpleNamespace(models=Always504Models()), cand1, task_seed=42, temperature=0.0)
    assert fail_attempts["n"] == 2
    assert len(sleeps) == 1
    assert solver_cap.last_call_result is not None
    assert solver_cap.last_call_result.is_api_error is True
    assert solver_cap.last_call_result.status_code == 504

    # 3. Rate-limited model enforces max concurrency = 1 and inter-request delay
    active_count = 0
    max_observed_concurrency = 0
    delay_calls: list[float] = []
    lock = threading.Lock()

    def fake_eval(model_name, candidate, seed=42, save_artifacts=False, prompt_override=None, split="calibration"):
        nonlocal active_count, max_observed_concurrency
        with lock:
            active_count += 1
            max_observed_concurrency = max(max_observed_concurrency, active_count)
        try:
            return BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=False,
                regression_free=True,
                syntax_valid=True,
                execution_time_seconds=0.1,
                tokens_used=10,
                attempt_seed=seed,
            )
        finally:
            with lock:
                active_count -= 1

    iso_cfg = config.model_copy(
        update={
            "project_root": tmp_path,
            "verified_dir": tmp_path / "verified",
            "candidates_dir": tmp_path / "candidates",
            "reports_dir": tmp_path / "reports",
        }
    )
    iso_cfg.ensure_directories()
    runner = BenchmarkRunner(
        iso_cfg,
        rate_limited_models=["gemini:gemini-3.5-flash"],
        rate_limited_delay_seconds=3.5,
        rate_limited_max_concurrency=1,
        sleep_fn=delay_calls.append,
    )
    monkeypatch.setattr(runner, "evaluate_model_on_task", fake_eval)
    recs = runner.run_benchmark(
        models=["gemini:gemini-3.5-flash"],
        tasks=[cand1, cand2],
        seeds=[42, 43],
        save_artifacts=False,
        max_workers=8,
    )
    assert len(recs) == 4
    assert max_observed_concurrency == 1
    assert delay_calls == [3.5, 3.5, 3.5]

    # 4. MetricsAggregator coverage fields + QUOTA-LIMITED status badge
    vr1 = TaskValidationRecord(
        task_id="task_001",
        passed_all_gates=True,
        gate_1=GateResult(gate_name="Gate 1", passed=True, exit_code=0, output="OK"),
        gate_2=GateResult(gate_name="Gate 2", passed=True, exit_code=0, output="OK"),
        gate_3=GateResult(gate_name="Gate 3", passed=True, exit_code=0, output="OK"),
    )
    vr2 = vr1.model_copy(update={"task_id": "task_002"})
    partial_records = [
        BenchmarkRecord(
            task_id="task_001",
            model_name="gemini:gemini-3.5-flash",
            archetype=cand1.archetype,
            difficulty=cand1.difficulty,
            pass_at_1=True,
            regression_free=True,
            syntax_valid=True,
            execution_time_seconds=1.0,
            tokens_used=200,
            attempt_seed=42,
        ),
        BenchmarkRecord(
            task_id="task_002",
            model_name="gemini:gemini-3.5-flash",
            archetype=cand2.archetype,
            difficulty=cand2.difficulty,
            pass_at_1=False,
            regression_free=False,
            syntax_valid=False,
            execution_time_seconds=1.0,
            tokens_used=0,
            attempt_seed=42,
            api_error=True,
            failure_category="api_error",
            error_status_code=429,
            error_message="# Gemini API call error: 429 RESOURCE_EXHAUSTED",
        ),
    ]
    agg = MetricsAggregator(iso_cfg).compute_all_metrics([cand1, cand2], [vr1, vr2], partial_records)
    m_flash = agg["models_benchmark"]["gemini:gemini-3.5-flash"]
    assert m_flash["valid_tasks"] == 1
    assert m_flash["total_tasks"] == 2
    assert m_flash["valid_runs"] == 1
    assert m_flash["total_runs"] == 2
    assert m_flash["valid_tasks_label"] == "1/2"
    assert m_flash["valid_runs_label"] == "1/2"
    assert m_flash["is_quota_limited"] is True
    assert m_flash["status_badge"] == "QUOTA-LIMITED: 1/2 tasks valid"

    # 5. Selective rerun_failed_runs only retries api_error runs and archives failed raw logs
    import shutil
    scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    import build_static  # noqa: E402
    from rerun_flash_errors import rerun_failed_runs  # noqa: E402

    real_root = Path(__file__).resolve().parent.parent
    for tid_k, cand_k, vr_k in (("task_001", cand1, vr1), ("task_002", cand2, vr2)):
        shutil.copytree(real_root / "artifacts" / "verified" / tid_k, iso_cfg.verified_dir / tid_k, dirs_exist_ok=True)
        (iso_cfg.verified_dir / tid_k / "validation_record.json").write_text(vr_k.model_dump_json(indent=2), encoding="utf-8")

    # Prepare pre-existing artifacts for both valid (task_001) and failed (task_002)
    run1_dir = iso_cfg.project_root / "artifacts" / "benchmark_runs" / "gemini_gemini-3.5-flash" / "task_001" / "seed_42"
    run2_dir = iso_cfg.project_root / "artifacts" / "benchmark_runs" / "gemini_gemini-3.5-flash" / "task_002" / "seed_42"
    run1_dir.mkdir(parents=True, exist_ok=True)
    run2_dir.mkdir(parents=True, exist_ok=True)
    (run1_dir / "raw_output.txt").write_text("KEEP_VALID", encoding="utf-8")
    (run2_dir / "prompt.txt").write_text("ARCHIVED_EXACT_PROMPT", encoding="utf-8")
    (run2_dir / "raw_output.txt").write_text("OLD_429_RAW_LOG", encoding="utf-8")
    (run2_dir / "result.json").write_text(partial_records[1].model_dump_json(indent=2), encoding="utf-8")

    monkeypatch.setattr(build_static, "build_static_bundle", lambda root_arg: root_arg / "public")

    (iso_cfg.reports_dir / "benchmark_raw.json").write_text(
        json.dumps([r.model_dump() for r in partial_records], indent=2),
        encoding="utf-8",
    )

    retried_calls: list[tuple[str, int, str | None]] = []

    class FakeRerunRunner(BenchmarkRunner):
        def evaluate_model_on_task(self, model_name, candidate, seed=42, save_artifacts=False, prompt_override=None, split="calibration"):
            retried_calls.append((candidate.task_id, seed, prompt_override))
            rec = BenchmarkRecord(
                task_id=candidate.task_id,
                model_name=model_name,
                archetype=candidate.archetype,
                difficulty=candidate.difficulty,
                pass_at_1=False,
                regression_free=True,
                syntax_valid=True,
                execution_time_seconds=2.0,
                tokens_used=500,
                attempt_seed=seed,
                error_message="Feature tests failed (exit code 1).",
                failure_category="test_failure",
                generated_patch="--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n",
            )
            if save_artifacts:
                p_rel, o_rel = self._save_run_artifact(model_name, candidate.task_id, seed, prompt_override or "", "NEW_OUT", rec)
                rec.prompt_path = p_rel
                rec.output_path = o_rel
            return rec

    summary_rerun = rerun_failed_runs(
        iso_cfg,
        model_name="gemini:gemini-3.5-flash",
        delay_seconds=0.0,
        runner_cls=FakeRerunRunner,
    )
    assert summary_rerun == {"attempted": 1, "recovered": 1, "still_api_error": 0}
    assert retried_calls == [("task_002", 42, "ARCHIVED_EXACT_PROMPT")]
    assert (run1_dir / "raw_output.txt").read_text(encoding="utf-8") == "KEEP_VALID"
    assert (run2_dir / "failed_attempts" / "attempt_1" / "raw_output.txt").read_text(encoding="utf-8") == "OLD_429_RAW_LOG"
    assert (run2_dir / "failed_attempts" / "attempt_1" / "result.json").exists()


def test_metrics_aggregator_mixed_seeds_and_api_errors(config, tmp_path):
    """Verify pass@1 (seed 42), mean_pass_rate (over valid seeds), pass@3, and api_error exclusions."""
    from click_bench.config import BenchmarkRecord, GateResult, TaskValidationRecord
    from click_bench.reporter import MetricsAggregator
    from click_bench.synthesizer import TaskSynthesizer

    iso_cfg = config.model_copy(update={"project_root": tmp_path})
    synth = TaskSynthesizer(config)
    cand1 = synth.generate_task("task_001", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    cand2 = synth.generate_task("task_002", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_1_EASY, 42)
    cand3 = synth.generate_task("task_003", BehavioralArchetype.CUSTOM_PARAM_TYPE, DifficultyTier.TIER_3_HARD, 42)
    vr_base = TaskValidationRecord(
        task_id="task_001",
        passed_all_gates=True,
        gate_1=GateResult(gate_name="Gate 1", passed=True, exit_code=0, output="OK"),
        gate_2=GateResult(gate_name="Gate 2", passed=True, exit_code=0, output="OK"),
        gate_3=GateResult(gate_name="Gate 3", passed=True, exit_code=0, output="OK"),
    )
    validations = [vr_base.model_copy(update={"task_id": tid}) for tid in ("task_001", "task_002", "task_003")]

    def _rec(cand, seed, passed, api_error=False):
        return BenchmarkRecord(
            task_id=cand.task_id,
            model_name="gemini:test-model",
            archetype=cand.archetype,
            difficulty=cand.difficulty,
            pass_at_1=passed,
            regression_free=not api_error,
            syntax_valid=not api_error,
            execution_time_seconds=1.0,
            tokens_used=0 if api_error else 100,
            attempt_seed=seed,
            api_error=api_error,
            failure_category="api_error" if api_error else (None if passed else "test_failure"),
        )

    # Mixed seeds:
    # - task_001 (easy): seed 42=FAIL, seed 43=PASS, seed 44=api_error -> p1=0, task_mean=0.5, p3=1, valid_runs=2
    # - task_002 (easy): seed 42=api_error, seed 43=PASS, seed 44=FAIL -> excluded from seed42 p1 den!, task_mean=0.5, p3=1, valid_runs=2
    # - task_003 (hard): all 3 seeds api_error -> valid_tasks=2/3, valid_runs=4/9, excluded from all denominators
    records = [
        _rec(cand1, 42, False),
        _rec(cand1, 43, True),
        _rec(cand1, 44, False, api_error=True),
        _rec(cand2, 42, False, api_error=True),
        _rec(cand2, 43, True),
        _rec(cand2, 44, False),
        _rec(cand3, 42, False, api_error=True),
        _rec(cand3, 43, False, api_error=True),
        _rec(cand3, 44, False, api_error=True),
    ]

    metrics = MetricsAggregator(iso_cfg).compute_all_metrics([cand1, cand2, cand3], validations, records)
    ms = metrics["models_benchmark"]["gemini:test-model"]

    assert ms["total_tasks"] == 3
    assert ms["valid_tasks"] == 2
    assert ms["seed42_valid_tasks"] == 1
    assert ms["total_runs"] == 9
    assert ms["valid_runs"] == 4
    assert ms["api_error_count"] == 5
    # Headline: average of (0.5, 0.5) = 50.0%
    assert ms["mean_pass_rate"] == 50.0
    # Seed-42 pass@1: only task_001 had valid seed 42 (FAIL -> 0/1 = 0.0%)
    assert ms["pass_at_1_rate"] == 0.0
    # pass@3: both valid tasks passed at least once (2/2 = 100.0%)
    assert ms["pass_at_3_rate"] == 100.0
    assert ms["status_badge"] == "QUOTA-LIMITED: 2/3 tasks valid"

    # Tier breakdown: easy=(0.5+0.5)/2=50.0% mean, 0.0% seed-42 p@1, 100.0% p@3; hard=None across all
    assert metrics["difficulty_mean_pass_matrix"]["tier_1_easy"]["gemini:test-model"] == 50.0
    assert metrics["difficulty_pass_matrix"]["tier_1_easy"]["gemini:test-model"] == 0.0
    assert metrics["difficulty_pass3_matrix"]["tier_1_easy"]["gemini:test-model"] == 100.0
    assert metrics["difficulty_mean_pass_matrix"]["tier_3_hard"]["gemini:test-model"] is None
    assert metrics["difficulty_coverage_matrix"]["tier_1_easy"]["gemini:test-model"] == {
        "valid_tasks": 2,
        "total_tasks": 2,
        "valid_runs": 4,
        "total_runs": 6,
    }


def test_retier_pooled_rules_and_provisional(config, tmp_path):
    """Verify scripts/retier.py pooled pass-rate thresholds (>=0.9 easy, <=0.1 hard) and provisional fallback."""
    import json
    import sys
    import tomllib
    from pathlib import Path

    scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from click_bench.config import GateResult, TaskValidationRecord  # noqa: E402
    from click_bench.synthesizer import TaskSynthesizer  # noqa: E402
    from retier import _update_task_toml_text, compute_retier_plan  # noqa: E402

    iso_verified = tmp_path / "verified"
    iso_verified.mkdir(parents=True)
    synth = TaskSynthesizer(config)
    real_root = Path(__file__).resolve().parent.parent
    import shutil

    # Create 4 mini tasks copying structure cleanly from task_001..task_004
    for tid in ("task_001", "task_002", "task_003", "task_004"):
        shutil.copytree(real_root / "artifacts" / "verified" / tid, iso_verified / tid)

    # Mock raw records testing every threshold boundary:
    # - task_001: m1=[True, True, True] (3/3), m2=[True] (only 1 valid run -> excluded from pooling!) -> pooled 3/3 = 1.0 -> easy
    # - task_002: m1=[True, False], m2=[True, True] -> pooled 3/4 = 0.75 -> medium
    # - task_003: m1=[False, False, False] -> pooled 0/3 = 0.0 -> hard
    # - task_004: m1=[False] (1 run) -> <2 pooled runs -> keep old tier & provisional=True!
    orig_t4_tier = tomllib.loads((iso_verified / "task_004" / "task.toml").read_text(encoding="utf-8"))["metadata"]["difficulty"]
    raw_rows = [
        {"task_id": "task_001", "model_name": "m1", "pass_at_1": True, "api_error": False},
        {"task_id": "task_001", "model_name": "m1", "pass_at_1": True, "api_error": False},
        {"task_id": "task_001", "model_name": "m1", "pass_at_1": True, "api_error": False},
        {"task_id": "task_001", "model_name": "m2", "pass_at_1": False, "api_error": False},
        {"task_id": "task_001", "model_name": "m2", "pass_at_1": False, "api_error": True},
        {"task_id": "task_002", "model_name": "m1", "pass_at_1": True, "api_error": False},
        {"task_id": "task_002", "model_name": "m1", "pass_at_1": False, "api_error": False},
        {"task_id": "task_002", "model_name": "m2", "pass_at_1": True, "api_error": False},
        {"task_id": "task_002", "model_name": "m2", "pass_at_1": True, "api_error": False},
        {"task_id": "task_003", "model_name": "m1", "pass_at_1": False, "api_error": False},
        {"task_id": "task_003", "model_name": "m1", "pass_at_1": False, "api_error": False},
        {"task_id": "task_003", "model_name": "m1", "pass_at_1": False, "api_error": False},
        {"task_id": "task_004", "model_name": "m1", "pass_at_1": False, "api_error": False},
        {"task_id": "task_004", "model_name": "m1", "pass_at_1": False, "api_error": True},
    ]

    plan_a = compute_retier_plan(iso_verified, raw_rows)
    plan_b = compute_retier_plan(iso_verified, raw_rows)
    assert plan_a == plan_b  # Deterministic

    by_id = {row["task_id"]: row for row in plan_a}
    assert by_id["task_001"]["new_tier"] == "tier_1_easy" and by_id["task_001"]["pooled_valid_runs"] == 3 and by_id["task_001"]["provisional"] is False
    assert by_id["task_002"]["new_tier"] == "tier_2_medium" and by_id["task_002"]["pooled_pass_rate"] == 0.75
    assert by_id["task_003"]["new_tier"] == "tier_3_hard" and by_id["task_003"]["pooled_pass_rate"] == 0.0
    assert by_id["task_004"]["new_tier"] == orig_t4_tier and by_id["task_004"]["provisional"] is True and by_id["task_004"]["pooled_valid_runs"] == 0

    # Verify TOML update records rule, thresholds, and provisional cleanly
    updated_toml_t4 = _update_task_toml_text((iso_verified / "task_004" / "task.toml").read_text(encoding="utf-8"), by_id["task_004"])
    parsed_t4 = tomllib.loads(updated_toml_t4)["metadata"]
    assert parsed_t4["provisional"] is True
    assert parsed_t4["difficulty_thresholds"]["easy_min"] == 0.9
    assert parsed_t4["difficulty_thresholds"]["hard_max"] == 0.1
    assert "difficulty_rule" in parsed_t4

    # Held-out runs (split="heldout") MUST NEVER alter calibrated tiers
    raw_with_heldout = list(raw_rows) + [
        {"task_id": "task_001", "model_name": "m1", "attempt_seed": 45, "split": "heldout", "pass_at_1": False, "api_error": False},
        {"task_id": "task_001", "model_name": "m1", "attempt_seed": 46, "split": "heldout", "pass_at_1": False, "api_error": False},
        {"task_id": "task_001", "model_name": "m1", "attempt_seed": 47, "split": "heldout", "pass_at_1": False, "api_error": False},
        {"task_id": "task_003", "model_name": "m1", "attempt_seed": 45, "split": "heldout", "pass_at_1": True, "api_error": False},
        {"task_id": "task_003", "model_name": "m1", "attempt_seed": 46, "split": "heldout", "pass_at_1": True, "api_error": False},
        {"task_id": "task_003", "model_name": "m1", "attempt_seed": 47, "split": "heldout", "pass_at_1": True, "api_error": False},
        {"task_id": "task_004", "model_name": "m1", "attempt_seed": 45, "split": "heldout", "pass_at_1": True, "api_error": False},
        {"task_id": "task_004", "model_name": "m1", "attempt_seed": 46, "split": "heldout", "pass_at_1": True, "api_error": False},
    ]
    plan_with_heldout = compute_retier_plan(iso_verified, raw_with_heldout)
    assert plan_with_heldout == plan_a


def test_heldout_validation_isolation_and_ordering(tmp_path):
    """MetricsAggregator must keep calibration leaderboard isolated from held-out seeds and verify E > M > H ordering."""
    from click_bench.config import (
        BehavioralArchetype,
        BenchmarkRecord,
        DifficultyTier,
        PipelineConfig,
        TaskCandidate,
    )
    from click_bench.reporter import MetricsAggregator

    cfg = PipelineConfig(project_root=tmp_path)
    agg = MetricsAggregator(cfg)

    candidates = [
        TaskCandidate(
            task_id="task_001",
            title="Easy Task",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_1_EASY,
            target_files=["src/click/core.py"],
            target_symbols=["Command.parse_args"],
            specification="Easy",
            solution_patch="",
            test_patch="",
            test_file_path="tests/test_custom.py",
            seed=42,
            created_at="2026-01-01T00:00:00Z",
        ),
        TaskCandidate(
            task_id="task_002",
            title="Med Task",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_2_MEDIUM,
            target_files=["src/click/core.py"],
            target_symbols=["Option.handle_parse_result"],
            specification="Med",
            solution_patch="",
            test_patch="",
            test_file_path="tests/test_custom.py",
            seed=42,
            created_at="2026-01-01T00:00:00Z",
        ),
        TaskCandidate(
            task_id="task_003",
            title="Hard Task",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_3_HARD,
            target_files=["src/click/core.py"],
            target_symbols=["Context.invoke"],
            specification="Hard",
            solution_patch="",
            test_patch="",
            test_file_path="tests/test_custom.py",
            seed=42,
            created_at="2026-01-01T00:00:00Z",
        ),
    ]

    def _rec(tid: str, model: str, seed: int, passed: bool, split: str, api_err: bool = False) -> BenchmarkRecord:
        diff = {"task_001": DifficultyTier.TIER_1_EASY, "task_002": DifficultyTier.TIER_2_MEDIUM, "task_003": DifficultyTier.TIER_3_HARD}[tid]
        return BenchmarkRecord(
            task_id=tid,
            model_name=model,
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=diff,
            attempt_seed=seed,
            split=split,
            api_error=api_err,
            syntax_valid=not api_err,
            regression_free=passed,
            regression_tests_passed=10 if passed else 9,
            regression_tests_total=10,
            feature_tests_passed=1 if passed else 0,
            feature_tests_total=1,
            pass_at_1=passed,
            execution_time_seconds=1.0,
            error_message="429 RESOURCE_EXHAUSTED" if api_err else "",
        )

    # Calibration: m_a passes everything (100%); Held-out: m_a shows E=100% > M=50% > H=0% (ordering holds),
    # m_b fails on hard due to api_error -> ordering_holds=None + QUOTA-LIMITED
    records = [
        _rec("task_001", "gemini:m_a", 42, True, "calibration"),
        _rec("task_002", "gemini:m_a", 42, True, "calibration"),
        _rec("task_003", "gemini:m_a", 42, True, "calibration"),
        _rec("task_001", "gemini:m_a", 45, True, "heldout"),
        _rec("task_001", "gemini:m_a", 46, True, "heldout"),
        _rec("task_002", "gemini:m_a", 45, True, "heldout"),
        _rec("task_002", "gemini:m_a", 46, False, "heldout"),
        _rec("task_003", "gemini:m_a", 45, False, "heldout"),
        _rec("task_003", "gemini:m_a", 46, False, "heldout"),
        _rec("task_001", "gemini:m_b", 45, True, "heldout"),
        _rec("task_002", "gemini:m_b", 45, False, "heldout"),
        _rec("task_003", "gemini:m_b", 45, False, "heldout", api_err=True),
    ]

    metrics = agg.compute_all_metrics(candidates, [], records)
    # Calibration leaderboard must be unaffected by held-out failures
    assert metrics["models_benchmark"]["gemini:m_a"]["mean_pass_rate"] == 100.0
    assert "gemini:m_b" not in metrics["models_benchmark"]

    ho = metrics["heldout_validation"]
    assert ho["seeds"] == [45, 46]
    assert ho["models"]["gemini:m_a"]["ordering_holds"] is True
    assert ho["models"]["gemini:m_a"]["by_tier"]["tier_1_easy"]["mean_pass_rate"] == 100.0
    assert ho["models"]["gemini:m_a"]["by_tier"]["tier_2_medium"]["mean_pass_rate"] == 50.0
    assert ho["models"]["gemini:m_a"]["by_tier"]["tier_3_hard"]["mean_pass_rate"] == 0.0
    assert ho["models"]["gemini:m_b"]["ordering_holds"] is None
    assert ho["models"]["gemini:m_b"]["is_quota_limited"] is True
    assert "HOLDS" in ho["ordering_summary"]


def test_verify_claims_release_mode(tmp_path, monkeypatch):
    """verify_claims warns on <PASTE_VIDEO_URL> in default mode and fails hard with --release / RELEASE=1."""
    import os
    import subprocess
    import sys
    from pathlib import Path
    import verify_claims

    # Helper behavior with placeholder present vs replaced
    d_with = tmp_path / "with_ph"
    d_with.mkdir()
    (d_with / "README.md").write_text("Demo video: `<PASTE_VIDEO_URL>`\n", encoding="utf-8")
    (d_with / "DEMO_SCRIPT.md").write_text("# Script\n", encoding="utf-8")

    errs_def, warns_def = verify_claims.check_release_placeholders(d_with, release=False)
    assert errs_def == []
    assert any("run with --release before submitting" in w for w in warns_def)

    errs_rel, warns_rel = verify_claims.check_release_placeholders(d_with, release=True)
    assert any("<PASTE_VIDEO_URL>" in e for e in errs_rel)
    assert warns_rel == []

    (d_with / "README.md").write_text("Demo video: https://example.com/demo\n", encoding="utf-8")
    errs_clean, warns_clean = verify_claims.check_release_placeholders(d_with, release=True)
    assert errs_clean == [] and warns_clean == []

    # Full CLI subprocess behavior on the repository root (if invoked on real workspace)
    repo_root = Path(__file__).resolve().parent.parent
    script_path = repo_root / "scripts" / "verify_claims.py"
    if script_path.is_file() and (repo_root / "public" / "data" / "benchmark.json").is_file():
        clean_env = {k: v for k, v in os.environ.items() if k != "RELEASE"}
        res_default = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(repo_root),
            env=clean_env,
            capture_output=True,
            text=True,
        )
        assert res_default.returncode == 0, res_default.stdout + res_default.stderr
        assert "WARNING: demo video URL is still a placeholder; run with --release before submitting" in res_default.stdout

        res_flag = subprocess.run(
            [sys.executable, str(script_path), "--release"],
            cwd=str(repo_root),
            env=clean_env,
            capture_output=True,
            text=True,
        )
        assert res_flag.returncode == 1
        assert "<PASTE_VIDEO_URL>" in res_flag.stdout

        rel_env = dict(clean_env, RELEASE="1")
        res_env = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(repo_root),
            env=rel_env,
            capture_output=True,
            text=True,
        )
        assert res_env.returncode == 1
        assert "<PASTE_VIDEO_URL>" in res_env.stdout


def test_calibration_and_heldout_never_mixed_in_retier_or_headline(tmp_path):
    """Calibration (seeds 42-44) and held-out (seeds 45-47) must stay strictly isolated across retier and headline metrics."""
    import json
    from click_bench.config import (
        BehavioralArchetype,
        BenchmarkRecord,
        DifficultyTier,
        PipelineConfig,
        TaskCandidate,
    )
    from click_bench.reporter import MetricsAggregator
    from retier import compute_retier_plan

    verified = tmp_path / "artifacts" / "verified"
    for tid, diff_str in (("task_001", "tier_2_medium"), ("task_002", "tier_2_medium")):
        tdir = verified / tid
        tdir.mkdir(parents=True, exist_ok=True)
        (tdir / "task.toml").write_text(f'[metadata]\ndifficulty = "{diff_str}"\n', encoding="utf-8")

    # Calibration gives 0/3 pass on task_001 -> hard, 3/3 pass on task_002 -> easy.
    # Held-out flips both outcomes completely (3/3 and 0/3), and uses seeds 45-47.
    calib_rows = [
        {"task_id": "task_001", "model_name": "gemini:m", "attempt_seed": s, "split": "calibration", "pass_at_1": False, "api_error": False}
        for s in (42, 43, 44)
    ] + [
        {"task_id": "task_002", "model_name": "gemini:m", "attempt_seed": s, "split": "calibration", "pass_at_1": True, "api_error": False}
        for s in (42, 43, 44)
    ]
    heldout_rows = [
        {"task_id": "task_001", "model_name": "gemini:m", "attempt_seed": s, "split": "heldout", "pass_at_1": True, "api_error": False}
        for s in (45, 46, 47)
    ] + [
        {"task_id": "task_002", "model_name": "gemini:m", "attempt_seed": s, "split": "heldout", "pass_at_1": False, "api_error": False}
        for s in (45, 46, 47)
    ]

    plan_cal = compute_retier_plan(verified, calib_rows)
    plan_both = compute_retier_plan(verified, calib_rows + heldout_rows)
    assert plan_both == plan_cal
    assert {r["task_id"]: r["new_tier"] for r in plan_both} == {
        "task_001": "tier_3_hard",
        "task_002": "tier_1_easy",
    }

    cands = [
        TaskCandidate(
            task_id="task_001",
            title="T1",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_3_HARD,
            target_files=["src/click/core.py"],
            target_symbols=["A"],
            specification="S",
            solution_patch="",
            test_patch="",
            test_file_path="tests/t1.py",
            seed=42,
            created_at="2026-01-01T00:00:00Z",
        ),
        TaskCandidate(
            task_id="task_002",
            title="T2",
            archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
            difficulty=DifficultyTier.TIER_1_EASY,
            target_files=["src/click/core.py"],
            target_symbols=["B"],
            specification="S",
            solution_patch="",
            test_patch="",
            test_file_path="tests/t2.py",
            seed=42,
            created_at="2026-01-01T00:00:00Z",
        ),
    ]
    recs = []
    for row in calib_rows + heldout_rows:
        recs.append(
            BenchmarkRecord(
                task_id=row["task_id"],
                model_name=row["model_name"],
                archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
                difficulty=DifficultyTier.TIER_3_HARD if row["task_id"] == "task_001" else DifficultyTier.TIER_1_EASY,
                attempt_seed=row["attempt_seed"],
                split=row["split"],
                syntax_valid=True,
                regression_free=row["pass_at_1"],
                regression_tests_passed=10 if row["pass_at_1"] else 9,
                regression_tests_total=10,
                feature_tests_passed=1 if row["pass_at_1"] else 0,
                feature_tests_total=1,
                pass_at_1=row["pass_at_1"],
                execution_time_seconds=1.0,
            )
        )

    agg = MetricsAggregator(PipelineConfig(project_root=tmp_path))
    m_cal = agg.compute_all_metrics(cands, [], [r for r in recs if r.split == "calibration"])
    m_both = agg.compute_all_metrics(cands, [], recs)
    assert m_both["models_benchmark"] == m_cal["models_benchmark"]
    assert m_both["difficulty_mean_pass_matrix"] == m_cal["difficulty_mean_pass_matrix"]
    # Calibration has 50.0% overall (0% hard, 100% easy); held-out inverted (100% hard, 0% easy)
    assert m_both["models_benchmark"]["gemini:m"]["mean_pass_rate"] == 50.0
    assert m_both["difficulty_mean_pass_matrix"]["tier_1_easy"]["gemini:m"] == 100.0
    assert m_both["difficulty_mean_pass_matrix"]["tier_3_hard"]["gemini:m"] == 0.0
    assert m_both["heldout_validation"]["models"]["gemini:m"]["by_tier"]["tier_1_easy"]["mean_pass_rate"] == 0.0
    assert m_both["heldout_validation"]["models"]["gemini:m"]["by_tier"]["tier_3_hard"]["mean_pass_rate"] == 100.0















