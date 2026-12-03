"""Configuration, Archetype definitions, Difficulty rubrics, and Data Models."""

from __future__ import annotations

import enum
import os
import random
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class BehavioralArchetype(str, enum.Enum):
    """5 Behavioral Archetypes for click feature-development tasks."""
    ENVVAR_PRECEDENCE = "envvar_precedence"
    CUSTOM_PARAM_TYPE = "custom_param_type"
    PARAMETER_CONSTRAINTS = "parameter_constraints"
    ERROR_HELP_FORMATTING = "error_help_formatting"
    COMPLETION_LIFECYCLE = "completion_lifecycle"

    @property
    def title(self) -> str:
        titles = {
            self.ENVVAR_PRECEDENCE: "Envvar & Context Precedence",
            self.CUSTOM_PARAM_TYPE: "Custom ParamType Coercion",
            self.PARAMETER_CONSTRAINTS: "Parameter Arity & Constraints",
            self.ERROR_HELP_FORMATTING: "Error & Help Formatting",
            self.COMPLETION_LIFECYCLE: "Completion & Lifecycle Hooks",
        }
        return titles[self]

    @property
    def description(self) -> str:
        descriptions = {
            self.ENVVAR_PRECEDENCE: (
                "Context and environment variable resolution (envvar, auto_envvar_prefix, default_map)."
            ),
            self.CUSTOM_PARAM_TYPE: (
                "Custom ParamType.convert() coercion, type validation, and BadParameter handling."
            ),
            self.PARAMETER_CONSTRAINTS: (
                "Option/Argument arity, nargs, multiple, required, and callback constraints."
            ),
            self.ERROR_HELP_FORMATTING: (
                "ClickException, UsageError, and HelpFormatter output structure."
            ),
            self.COMPLETION_LIFECYCLE: (
                "ShellComplete candidate generation and Group/Context lifecycle callbacks."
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
    """Complete 4-Gate (Gate 0 Security + Gates 1-3) verification result for a candidate task."""
    task_id: str
    archetype: Optional[str] = None
    difficulty: Optional[str] = None
    passed_all_gates: bool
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
    error_message: Optional[str] = None
    generated_patch: Optional[str] = None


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
