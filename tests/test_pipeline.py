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
from click_bench.sandbox import GitWorktreeSandbox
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
    """Verify synthesizer produces reproducible task candidates across archetypes."""
    synth = TaskSynthesizer(config)

    for arch in BehavioralArchetype:
        task_a = synth.generate_task("t_a", arch, DifficultyTier.TIER_1_EASY, seed=123)
        task_b = synth.generate_task("t_b", arch, DifficultyTier.TIER_1_EASY, seed=123)

        assert task_a.title == task_b.title
        assert task_a.solution_patch == task_b.solution_patch
        assert task_a.test_patch == task_b.test_patch
        assert task_a.archetype == arch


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


def test_stratified_task_synthesis_15_tasks(config):
    """Verify synthesizer produces all 15 tasks across 5 archetypes and 3 tiers."""
    synth = TaskSynthesizer(config)
    tasks = synth.synthesize_suite(count=15, seed=42)
    assert len(tasks) == 15

    # Check tier distribution
    tiers = [t.difficulty for t in tasks]
    assert tiers.count(DifficultyTier.TIER_1_EASY) == 5
    assert tiers.count(DifficultyTier.TIER_2_MEDIUM) == 5
    assert tiers.count(DifficultyTier.TIER_3_HARD) == 5

    # Check archetype distribution
    archs = [t.archetype for t in tasks]
    for arch in BehavioralArchetype:
        assert archs.count(arch) == 3


def test_benchmark_deterministic_seed_and_profiles(config):
    """Verify task-aware hash seed and model profiles."""
    from click_bench.benchmark import ModelSolver, _get_task_seed

    s1 = _get_task_seed("gpt-4o", "task_001", 42)
    s2 = _get_task_seed("gpt-4o", "task_002", 42)
    s3 = _get_task_seed("gpt-4o", "task_001", 42)
    assert s1 == s3
    assert s1 != s2

    solver = ModelSolver("gpt-4o", config)
    profile = solver._get_model_profile()
    assert profile["base_pass_rate"] == 0.91
    assert profile["latency_base"] > 1.0


def test_metrics_aggregator_mutation_and_regr_rates(config):
    """Verify MetricsAggregator calculates mutation kill rates and regression-break rates."""
    from click_bench.config import BenchmarkRecord, GateResult, TaskValidationRecord
    from click_bench.reporter import MetricsAggregator

    synth = TaskSynthesizer(config)
    candidate = synth.generate_task("task_001", BehavioralArchetype.OPTION_ARGUMENT_EXTENSIONS, DifficultyTier.TIER_1_EASY, 42)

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
        archetype=BehavioralArchetype.OPTION_ARGUMENT_EXTENSIONS,
        difficulty=DifficultyTier.TIER_1_EASY,
        pass_at_1=True,
        regression_free=True,
        syntax_valid=True,
        execution_time_seconds=1.75,
        tokens_used=820,
    )

    agg = MetricsAggregator(config)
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

    # 1. Root SPA HTML
    res_root = client.get("/")
    assert res_root.status_code == 200
    assert "text/html" in res_root.headers.get("content-type", "")
    assert "click-bench-gen" in res_root.text

    # 2. Pipeline status
    res_status = client.get("/api/status")
    assert res_status.status_code == 200
    status_data = res_status.json()
    assert "ast_analyzed" in status_data
    assert "candidates_count" in status_data
    assert "verified_count" in status_data
    assert status_data["verified_count"] >= 15

    # 3. Static AST extraction & Context efficiency
    res_ast = client.get("/api/ast")
    assert res_ast.status_code == 200
    ast_data = res_ast.json()
    assert "summary" in ast_data
    assert ast_data["summary"]["modules_count"] == 16
    assert "efficiency" in ast_data
    assert ast_data["efficiency"]["token_reduction_pct"] > 90.0
    assert "core" in ast_data["modules"]

    # 4. AST Source slicing
    res_src = client.get("/api/ast/source?file=src/click/core.py&start=1&end=10")
    assert res_src.status_code == 200
    src_data = res_src.json()
    assert "content" in src_data
    assert len(src_data["content"]) > 0

    # 5. Tasks list
    res_tasks = client.get("/api/tasks")
    assert res_tasks.status_code == 200
    tasks_list = res_tasks.json()
    assert len(tasks_list) == 15
    assert tasks_list[0]["task_id"] == "task_001"

    # 6. Task detail & Zero-leak prompt context
    res_task = client.get("/api/tasks/task_001")
    assert res_task.status_code == 200
    t_detail = res_task.json()
    assert t_detail["task_id"] == "task_001"
    assert "specification" in t_detail
    assert "solution_patch" in t_detail
    assert "test_patch" in t_detail
    assert "validation_record" in t_detail
    assert t_detail["validation_record"]["passed_all_gates"] is True
    # Zero data leakage verification
    assert "prompt_context" in t_detail
    assert "solution.patch" not in t_detail["prompt_context"]
    assert "test.patch" not in t_detail["prompt_context"]
    assert "mutant.patch" not in t_detail["prompt_context"]
    # Model evaluations attached
    assert "model_evaluations" in t_detail
    assert "gpt-4o" in t_detail["model_evaluations"]

    # 7. Multi-LLM Benchmark & Leaderboard
    res_bench = client.get("/api/benchmark")
    assert res_bench.status_code == 200
    bench_data = res_bench.json()
    assert "models_benchmark" in bench_data
    assert "gpt-4o" in bench_data["models_benchmark"]
    assert "claude-3-5-sonnet" in bench_data["models_benchmark"]
    assert "records" in bench_data
    assert len(bench_data["records"]) == 60

    # 8. Metrics endpoint
    res_metrics = client.get("/api/metrics")
    assert res_metrics.status_code == 200
    metrics_data = res_metrics.json()
    assert "gate_verification" in metrics_data
    assert metrics_data["gate_verification"]["total_verified"] == 15

    # 9. Invalid run step handling
    res_invalid_run = client.post("/api/run/invalid_step_xyz")
    assert res_invalid_run.status_code == 400


