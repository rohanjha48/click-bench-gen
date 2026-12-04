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
    """5 Behavioral Archetypes for click feature-development tasks."""
    CUSTOM_PARAM_TYPE = "custom_param_type"
    CONTEXT_PASSING = "context_passing"
    SHELL_COMPLETION = "shell_completion"
    ERROR_FORMATTING = "error_formatting"
    LIFECYCLE_HOOKS = "lifecycle_hooks"

    @property
    def title(self) -> str:
        titles = {
            self.CUSTOM_PARAM_TYPE: "Custom ParamType (Fake AWS ARN Parser)",
            self.CONTEXT_PASSING: "Context Passing (Shared Mock DB)",
            self.SHELL_COMPLETION: "Shell Completion (Dynamic Autocomplete)",
            self.ERROR_FORMATTING: "Error Formatting (Colored ClickException)",
            self.LIFECYCLE_HOOKS: "Lifecycle Hooks (Callback Validation)",
        }
        return titles[self]

    @property
    def description(self) -> str:
        descriptions = {
            self.CUSTOM_PARAM_TYPE: (
                "Custom click.ParamType subclasses (convert) parsing fake AWS ARN strings and raising BadParameter."
            ),
            self.CONTEXT_PASSING: (
                "Nested Group/Command hierarchies using @click.pass_context and ctx.obj mock DB sessions."
            ),
            self.SHELL_COMPLETION: (
                "Custom shell_complete(ctx, param, incomplete) handlers returning CompletionItem objects."
            ),
            self.ERROR_FORMATTING: (
                "ClickException/UsageError subclasses overriding format_message/show with click.style and ctx.color."
            ),
            self.LIFECYCLE_HOOKS: (
                "Option/Argument callback(ctx, param, value) hooks for normalization, cross-param checks, and early abort."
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
    api_error: bool = False
    error_message: Optional[str] = None
    generated_patch: Optional[str] = None
    prompt_path: Optional[str] = None
    output_path: Optional[str] = None


class PipelineConfig(BaseModel):
    """Runtime configuration paths and seeds."""
    project_root: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent)
    target_repo: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "target_repo")
    candidates_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "artifacts" / "candidates")
    verified_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "artifacts" / "verified")
    reports_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent.parent / "artifacts" / "reports")
    worktrees_dir: Path = Field(default_factory=lambda: Path("/tmp/click_bench_worktrees"))
    pinned_commit: str = "874ca2bc1c30d93a4ac6e36a15ed685eafe89097"  # click 8.1.7
    seed: int = 42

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
        seed=int(meta.get("seed", 42)),
        created_at=str(meta.get("created_at") or ""),
    )
