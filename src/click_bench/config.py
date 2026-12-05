"""Configuration, Archetype definitions, Difficulty rubrics, and Data Models."""

from __future__ import annotations

import enum
import json
import os
import random
import tomllib
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class BehavioralArchetype(str, enum.Enum):
    """7 Behavioral Archetypes for feature-development and behavior-extension tasks."""
    CUSTOM_PARAM_TYPE = "custom_param_type"
    CONTEXT_PASSING = "context_passing"
    SHELL_COMPLETION = "shell_completion"
    ERROR_FORMATTING = "error_formatting"
    LIFECYCLE_HOOKS = "lifecycle_hooks"
    HELP_AND_FORMATTING = "help_and_formatting"
    TESTING_AND_IO = "testing_and_io"

    @property
    def title(self) -> str:
        titles = {
            self.CUSTOM_PARAM_TYPE: "Custom ParamType (Parser & Type Validation)",
            self.CONTEXT_PASSING: "Context Passing (Shared Meta & Resources)",
            self.SHELL_COMPLETION: "Shell Completion (Dynamic Autocomplete)",
            self.ERROR_FORMATTING: "Error Formatting (ClickException & Hints)",
            self.LIFECYCLE_HOOKS: "Lifecycle Hooks (Callbacks & Teardown)",
            self.HELP_AND_FORMATTING: "Help & Formatting (Multi-File & Layout)",
            self.TESTING_AND_IO: "Testing, Streams & Terminal I/O",
        }
        return titles[self]

    @property
    def description(self) -> str:
        descriptions = {
            self.CUSTOM_PARAM_TYPE: (
                "Custom click.ParamType subclasses (convert) parsing domain strings and raising BadParameter."
            ),
            self.CONTEXT_PASSING: (
                "Nested Group/Command hierarchies using @pass_meta_key, default_map, and Context resources."
            ),
            self.SHELL_COMPLETION: (
                "Custom ShellComplete/BashComplete handlers filtering hidden opts, escaping values, and -- markers."
            ),
            self.ERROR_FORMATTING: (
                "ClickException/UsageError subclasses overriding format_message/show with NO_COLOR and hints."
            ),
            self.LIFECYCLE_HOOKS: (
                "Parameter callbacks, call_on_close teardown hooks, and Group result_callback chains."
            ),
            self.HELP_AND_FORMATTING: (
                "HelpFormatter layout, Command option sorting across multiple files, and join_options deduplication."
            ),
            self.TESTING_AND_IO: (
                "CliRunner env prefix unsetting and termui hex/range color validation."
            ),
        }
        return descriptions[self]


class DifficultyTier(str, enum.Enum):
    """3 Difficulty Tiers for feature-development tasks."""
    TIER_1_EASY = "tier_1_easy"
    TIER_2_MEDIUM = "tier_2_medium"
    TIER_3_HARD = "tier_3_hard"

    @property
    def title(self) -> str:
        titles = {
            self.TIER_1_EASY: "Tier 1: Easy (Localized Scope)",
            self.TIER_2_MEDIUM: "Tier 2: Medium (Multi-Component)",
            self.TIER_3_HARD: "Tier 3: Hard (Cross-Cutting / Architectural)",
        }
        return titles[self]

    @property
    def rubric(self) -> Dict[str, Any]:
        rubrics = {
            self.TIER_1_EASY: {
                "scope": "Single function or class tweak inside 1 file.",
                "expected_loc": "10 - 30 lines of code",
                "test_count": "1 - 2 targeted unit tests",
                "regression_risk": "Low (strictly isolated addition)",
            },
            self.TIER_2_MEDIUM: {
                "scope": "Interacting components across 1-2 files with new parameters/lifecycle.",
                "expected_loc": "30 - 70 lines of code",
                "test_count": "3-5 unit and integration tests",
                "regression_risk": "Moderate (alters parameter or context resolution)",
            },
            self.TIER_3_HARD: {
                "scope": "Cross-cutting systemic changes across execution lifecycle, context, or parsing.",
                "expected_loc": "70 - 150 lines of code",
                "test_count": "5+ tests covering edge cases, error states, and backward compatibility",
                "regression_risk": "High (touches core execution flow or parsing semantics)",
            },
        }
        return rubrics[self]


class TaskCandidate(BaseModel):
    """Specification of a synthesized feature-development task candidate."""
    task_id: str
    title: str
    archetype: BehavioralArchetype
    difficulty: DifficultyTier
    target_files: List[str]
    target_symbols: List[str]
    specification: str
    solution_patch: str
    test_patch: str
    test_file_path: str
    ast_context: Dict[str, Any] = Field(default_factory=dict)
    empirical_metrics: Dict[str, Any] = Field(default_factory=dict)
    provisional: bool = False
    pooled_pass_rate: Optional[float] = None
    pooled_valid_runs: Optional[int] = None
    seed: int
    created_at: str


class GateResult(BaseModel):
    """Result of a single verification gate."""
    gate_name: str
    passed: bool
    exit_code: int
    output: str
    details: Dict[str, Any] = Field(default_factory=dict)


class TaskValidationRecord(BaseModel):
    """Complete 4-Gate (Gate 0 Security + Harbor Gates 1-3) verification result for a candidate task."""
    task_id: str
    archetype: Optional[str] = None
    difficulty: Optional[str] = None
    passed_all_gates: bool
    gate1_nop_reward: Optional[float] = None
    gate2_oracle_reward: Optional[float] = None
    gate3_mutated_oracle_reward: Optional[float] = None
    reward_drop: Optional[float] = None
    gate_0_security: Dict[str, Any] = Field(default_factory=lambda: {"passed": True, "violations": []})
    gate_1_fail_to_pass: Dict[str, Any] = Field(default_factory=lambda: {"passed": False, "baseline_tests_failed": False})
    gate_2_solvability_regression: Dict[str, Any] = Field(
        default_factory=lambda: {
            "passed": False,
            "solution_tests_passed": False,
            "regression_tests_passed": False,
        }
    )
    gate_3_mutation_kill: Dict[str, Any] = Field(
        default_factory=lambda: {
            "passed": False,
            "mutant_tests_failed": False,
            "mutants_total": 0,
            "mutants_killed": 0,
            "kill_rate": 0.0,
        }
    )
    gate_1: GateResult
    gate_2: GateResult
    gate_3: GateResult
    oracle_runs: List[Dict[str, Any]] = Field(default_factory=list)
    mutant_diff: Optional[str] = None
    failure_reason: Optional[str] = None


class BenchmarkRecord(BaseModel):
    """Benchmark evaluation record for an LLM on a verified task."""
    task_id: str
    model_name: str
    archetype: BehavioralArchetype
    difficulty: DifficultyTier
    pass_at_1: bool
    regression_free: bool
    syntax_valid: bool
    execution_time_seconds: float
    tokens_used: int = 0
    attempt_seed: int = 42
    split: str = "calibration"
    api_error: bool = False
    error_message: Optional[str] = None
    failure_category: Optional[str] = None
    error_status_code: Optional[int] = None
    api_retry_count: int = 0
    generated_patch: Optional[str] = None
    prompt_path: Optional[str] = None
    output_path: Optional[str] = None


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


class PipelineConfig(BaseModel):
    """Runtime configuration paths and seeds."""
    project_root: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent)
    target_repo: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "target_repo")
    candidates_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "artifacts" / "candidates")
    verified_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "artifacts" / "verified")
    reports_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "artifacts" / "reports")
    worktrees_dir: Path = Field(default_factory=lambda: Path("/tmp/click_bench_worktrees"))
    repo_url: str = "https://github.com/pallets/click.git"
    pinned_commit: str = "874ca2bc1c30d93a4ac6e36a15ed685eafe89097"  # click 8.1.7
    seed: int = 42
    provider_max_retries: int = Field(default_factory=lambda: max(0, _env_int("CLICK_BENCH_MAX_RETRIES", 3)))
    provider_retry_budget_seconds: float = Field(default_factory=lambda: max(0.0, _env_float("CLICK_BENCH_RETRY_BUDGET_SECONDS", 45.0)))
    provider_max_backoff_seconds: float = Field(default_factory=lambda: max(0.1, _env_float("CLICK_BENCH_MAX_BACKOFF_SECONDS", 15.0)))
    provider_inter_request_delay_seconds: float = Field(default_factory=lambda: max(0.0, _env_float("CLICK_BENCH_REQUEST_DELAY_SECONDS", 0.0)))
    rate_limited_models: List[str] = Field(
        default_factory=lambda: ["gemini:gemini-3.5-flash", "gemini-3.5-flash", "gemini:gemini-3.6-flash", "gemini-3.6-flash"]
    )
    rate_limited_request_delay_seconds: float = Field(default_factory=lambda: max(0.0, _env_float("CLICK_BENCH_RATE_LIMIT_DELAY_SECONDS", 4.5)))
    rate_limited_max_concurrency: int = Field(default_factory=lambda: max(1, _env_int("CLICK_BENCH_RATE_LIMIT_CONCURRENCY", 1)))

    def ensure_directories(self) -> None:
        self.candidates_dir.mkdir(parents=True, exist_ok=True)
        self.verified_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.worktrees_dir.mkdir(parents=True, exist_ok=True)


def compute_empirical_difficulty(
    solution_patch: str,
    target_files: List[str],
    pass_at_1_mean: Optional[float] = None,
    pass_at_3_mean: Optional[float] = None,
) -> Dict[str, Any]:
    """Compute reproducible empirical difficulty score & tier from solution complexity + model pass rates."""
    import ast as _ast

    added = [
        ln[1:]
        for ln in solution_patch.splitlines()
        if ln.startswith("+") and not ln.startswith("+++")
    ]
    deleted = [
        ln[1:]
        for ln in solution_patch.splitlines()
        if ln.startswith("-") and not ln.startswith("---")
    ]
    loc_changed = len(added) + len(deleted)
    files_touched = max(1, len(target_files))

    ast_branches = 0
    for ln in added:
        stripped = ln.strip()
        if any(stripped.startswith(kw) for kw in ("if ", "elif ", "for ", "while ", "try:", "except ", "except:")):
            ast_branches += 1
        ast_branches += stripped.count(" and ") + stripped.count(" or ")
    try:
        snippet_tree = _ast.parse("\n".join(added))
        parsed_branches = sum(
            1
            for node in _ast.walk(snippet_tree)
            if isinstance(node, (_ast.If, _ast.For, _ast.While, _ast.Try, _ast.BoolOp))
        )
        ast_branches = max(ast_branches, parsed_branches)
    except SyntaxError:
        pass

    complexity_index = round(loc_changed + 15.0 * (files_touched - 1) + 2.5 * ast_branches, 2)
    complexity_norm = min(1.0, complexity_index / 60.0)

    if pass_at_1_mean is not None:
        p1 = max(0.0, min(1.0, float(pass_at_1_mean)))
        p3 = max(0.0, min(1.0, float(pass_at_3_mean if pass_at_3_mean is not None else p1)))
        score = round(0.55 * (1.0 - p1) + 0.25 * (1.0 - p3) + 0.20 * complexity_norm, 4)
        formula = "0.55*(1-pass@1) + 0.25*(1-pass@3) + 0.20*min(1, complexity_index/60)"
    else:
        score = round(complexity_norm, 4)
        formula = "min(1, complexity_index/60) where complexity_index = loc_changed + 15*(files_touched-1) + 2.5*ast_branches"

    if score < 0.25:
        tier = DifficultyTier.TIER_1_EASY.value
    elif score < 0.70:
        tier = DifficultyTier.TIER_2_MEDIUM.value
    else:
        tier = DifficultyTier.TIER_3_HARD.value

    return {
        "empirical_difficulty": tier,
        "difficulty_score": score,
        "loc_changed": loc_changed,
        "files_touched": files_touched,
        "ast_branches": ast_branches,
        "complexity_index": complexity_index,
        "pass_at_1_mean": round(pass_at_1_mean, 4) if pass_at_1_mean is not None else None,
        "pass_at_3_mean": round(pass_at_3_mean, 4) if pass_at_3_mean is not None else None,
        "formula": formula,
    }

    def ensure_directories(self) -> None:
        self.candidates_dir.mkdir(parents=True, exist_ok=True)
        self.verified_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.worktrees_dir.mkdir(parents=True, exist_ok=True)


def get_rng(seed: int) -> random.Random:
    """Return a deterministic Random Number Generator instance."""
    return random.Random(seed)


def load_task_candidate_from_harbor_dir(task_dir: Path) -> TaskCandidate:
    """Reconstruct a TaskCandidate from a Harbor v0.25.x task directory."""
    toml_path = task_dir / "task.toml"
    if not toml_path.exists():
        raise FileNotFoundError(f"Missing Harbor task.toml in {task_dir}")

    toml_data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    meta = toml_data.get("metadata", {})

    inst_path = task_dir / "instruction.md"
    sol_path = task_dir / "solution" / "solution.patch"
    test_path = task_dir / "tests" / "test.patch"
    f2p_path = task_dir / "tests" / "fail_to_pass.json"

    specification = inst_path.read_text(encoding="utf-8") if inst_path.exists() else ""
    solution_patch = sol_path.read_text(encoding="utf-8") if sol_path.exists() else ""
    test_patch = test_path.read_text(encoding="utf-8") if test_path.exists() else ""
    f2p_list = json.loads(f2p_path.read_text(encoding="utf-8")) if f2p_path.exists() else []

    task_id = str(meta.get("task_id") or task_dir.name)
    target_files = meta.get("target_files") or []
    if not target_files and solution_patch:
        for line in solution_patch.splitlines():
            if line.startswith("+++ b/"):
                target_files.append(line[6:].strip())

    test_file_path = str(
        meta.get("test_file_path")
        or (f2p_list[0] if f2p_list else f"tests/test_{task_id}.py")
    )

    return TaskCandidate(
        task_id=task_id,
        title=str(meta.get("title") or task_id),
        archetype=BehavioralArchetype(str(meta.get("archetype"))),
        difficulty=DifficultyTier(str(meta.get("difficulty"))),
        target_files=list(target_files),
        target_symbols=list(meta.get("target_symbols") or []),
        specification=specification,
        solution_patch=solution_patch,
        test_patch=test_patch,
        test_file_path=test_file_path,
        ast_context={},
        provisional=bool(meta.get("provisional", False)),
        pooled_pass_rate=(float(meta["pooled_pass_rate"]) if meta.get("pooled_pass_rate") is not None else None),
        pooled_valid_runs=(int(meta["pooled_valid_runs"]) if meta.get("pooled_valid_runs") is not None else None),
        seed=int(meta.get("seed", 42)),
        created_at=str(meta.get("created_at") or ""),
    )
