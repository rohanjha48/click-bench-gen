"""Isolated git worktree sandbox and strict 3-Gate verification engine."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from click_bench.config import (
    GateResult,
    PipelineConfig,
    TaskCandidate,
    TaskValidationRecord,
)
from click_bench.mutator import ASTCodeMutator, extract_modified_lines_from_patch
from click_bench.security import (
    ASTSecurityScanner,
    build_clean_subprocess_env,
    redact_secrets,
)


class GitWorktreeSandbox:
    """Manages an isolated git worktree sandbox for testing patches."""

    def __init__(
        self,
        repo_path: Path,
        base_commit: str = "874ca2bc1c30d93a4ac6e36a15ed685eafe89097",
        worktree_parent: Optional[Path] = None,
    ):
        self.repo_path = Path(repo_path).resolve()
        self.base_commit = base_commit
        self.worktree_parent = worktree_parent or Path(tempfile.gettempdir()) / "click_worktrees"
        self.worktree_parent.mkdir(parents=True, exist_ok=True)
        self.worktree_path: Optional[Path] = None
        self.branch_name: Optional[str] = None

    def __enter__(self) -> "GitWorktreeSandbox":
        self.create()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.cleanup()

    def create(self) -> Path:
        """Create an isolated worktree branch or isolated sandbox copy."""
        unique_id = uuid.uuid4().hex[:8]
        self.branch_name = f"wb-test-{unique_id}"
        self.worktree_path = self.worktree_parent / f"wt_{unique_id}"

        # If repo_path has its own .git and worktree add succeeds:
        if (self.repo_path / ".git").exists():
            cmd = [
                "git",
                "-C",
                str(self.repo_path),
                "worktree",
                "add",
                "-b",
                self.branch_name,
                str(self.worktree_path),
                self.base_commit,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if res.returncode == 0:
                return self.worktree_path

        # Resilient fallback: create isolated copy sandbox when target_repo/.git is flattened
        if self.worktree_path.exists():
            shutil.rmtree(self.worktree_path, ignore_errors=True)
        shutil.copytree(
            self.repo_path,
            self.worktree_path,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        subprocess.run(["git", "init", "-b", "main"], cwd=str(self.worktree_path), capture_output=True, timeout=30)
        subprocess.run(["git", "config", "user.email", "bench@test.local"], cwd=str(self.worktree_path), capture_output=True, timeout=30)
        subprocess.run(["git", "config", "user.name", "ClickBench"], cwd=str(self.worktree_path), capture_output=True, timeout=30)
        subprocess.run(["git", "add", "."], cwd=str(self.worktree_path), capture_output=True, timeout=30)
        subprocess.run(["git", "commit", "-m", "baseline"], cwd=str(self.worktree_path), capture_output=True, timeout=30)

        return self.worktree_path

    def apply_patch(self, patch_content: str) -> Tuple[bool, str]:
        """Apply a unified diff patch to the worktree."""
        if not self.worktree_path or not self.worktree_path.exists():
            raise RuntimeError("Worktree does not exist.")

        # Try git apply first
        patch_file = self.worktree_path / f".temp_patch_{uuid.uuid4().hex[:6]}.patch"
        try:
            patch_file.write_text(patch_content, encoding="utf-8")
            cmd = [
                "git",
                "-C",
                str(self.worktree_path),
                "apply",
                "--whitespace=nowarn",
                str(patch_file),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if res.returncode == 0:
                return True, "Patch applied successfully via git apply."

            # Fallback for new files or specific lines
            applied = self._fallback_apply_patch(patch_content)
            if applied:
                return True, "Patch applied successfully via fallback applier."

            return False, f"git apply failed: {res.stderr}\nstdout: {res.stdout}"
        finally:
            if patch_file.exists():
                patch_file.unlink(missing_ok=True)

    def _fallback_apply_patch(self, patch_content: str) -> bool:
        """Pure-python fallback to apply simple diffs within worktree boundaries."""
        if not self.worktree_path:
            return False
        worktree_root = self.worktree_path.resolve()
        lines = patch_content.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
                target_file_str = lines[i + 1][4:].strip()
                if target_file_str.startswith("b/"):
                    target_file_str = target_file_str[2:]
                if "\x00" in target_file_str or not target_file_str:
                    return False
                target_path = (worktree_root / target_file_str).resolve()
                if not target_path.is_relative_to(worktree_root) or target_path == worktree_root:
                    return False
                target_path.parent.mkdir(parents=True, exist_ok=True)

                # Check if new file
                if lines[i].startswith("--- /dev/null") or lines[i].startswith("--- a/"):
                    new_file_lines = []
                    i += 2
                    while i < len(lines) and not lines[i].startswith("--- "):
                        if lines[i].startswith("@@"):
                            i += 1
                            continue
                        if lines[i].startswith("+"):
                            new_file_lines.append(lines[i][1:])
                        elif lines[i].startswith(" "):
                            new_file_lines.append(lines[i][1:])
                        i += 1
                    target_path.write_text("\n".join(new_file_lines) + "\n", encoding="utf-8")
                    return True
            i += 1
        return False

    def run_pytest(
        self,
        test_path: Optional[str] = None,
        timeout_seconds: int = 40,
    ) -> Tuple[int, str]:
        """Run pytest inside the worktree with isolated PYTHONPATH and stripped secret env."""
        if not self.worktree_path or not self.worktree_path.exists():
            raise RuntimeError("Worktree does not exist.")

        env = build_clean_subprocess_env(
            sandbox_dir=str(self.worktree_path),
            pythonpath_entries=[str(self.worktree_path / "src")],
            disable_pytest_plugins=False,
        )

        # Locate pytest binary from current venv if available, or invoke via sys.executable
        current_venv_pytest = Path(__file__).resolve().parent.parent.parent / ".venv" / "bin" / "pytest"
        if current_venv_pytest.exists():
            cmd = [str(current_venv_pytest)]
        else:
            cmd = [sys.executable, "-m", "pytest"]

        cmd.extend([
            "-o",
            "filterwarnings=ignore",
            "-o",
            f"pythonpath={self.worktree_path / 'src'}",
            "-q",
        ])
        if test_path:
            cmd.append(test_path)
        else:
            # Run core fast regression tests
            cmd.extend([
                "tests/test_basic.py",
                "tests/test_options.py",
                "tests/test_arguments.py",
                "tests/test_formatting.py",
            ])

        try:
            res = subprocess.run(
                cmd,
                cwd=str(self.worktree_path),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            output = redact_secrets(f"{res.stdout}\n{res.stderr}".strip())
            return res.returncode, output
        except subprocess.TimeoutExpired as exc:
            return -1, redact_secrets(f"Pytest timed out after {timeout_seconds}s. Output:\n{exc.stdout}")

    def cleanup(self) -> None:
        """Remove worktree and delete the temporary branch."""
        if self.worktree_path and self.worktree_path.exists():
            if (self.repo_path / ".git").exists():
                subprocess.run(
                    [
                        "git",
                        "-C",
                        str(self.repo_path),
                        "worktree",
                        "remove",
                        "--force",
                        str(self.worktree_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            if self.worktree_path.exists():
                shutil.rmtree(self.worktree_path, ignore_errors=True)

        if self.branch_name and (self.repo_path / ".git").exists():
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(self.repo_path),
                    "branch",
                    "-D",
                    self.branch_name,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
        self.branch_name = None
        self.worktree_path = None


class ThreeGateVerificationEngine:
    """Strict 3-Gate verification runner for candidate feature tasks."""

    def __init__(self, config: PipelineConfig):
        self.config = config
        self.mutator = ASTCodeMutator(seed=config.seed)
        self.security_scanner = ASTSecurityScanner()

    def _run_gate_0(self, candidate: TaskCandidate) -> Dict[str, Any]:
        """Gate 0: Pre-Sandbox AST Security Audit of solution_patch and test_patch."""
        return self.security_scanner.scan_patches(
            [candidate.solution_patch, candidate.test_patch],
            repo_path=self.config.target_repo,
        )

    def verify_candidate(
        self, candidate: TaskCandidate, promote: bool = True
    ) -> TaskValidationRecord:
        """Execute Gate 0 (Security) and Gates 1-3 on a task candidate in isolated worktree sandboxes."""
        gate_0_res = self._run_gate_0(candidate)
        if not gate_0_res["passed"]:
            violations = gate_0_res.get("violations", [])
            record = TaskValidationRecord(
                task_id=candidate.task_id,
                archetype=candidate.archetype.value,
                difficulty=candidate.difficulty.value,
                passed_all_gates=False,
                gate_0_security=gate_0_res,
                gate_1_fail_to_pass={"passed": False, "baseline_tests_failed": False},
                gate_2_solvability_regression={
                    "passed": False,
                    "solution_tests_passed": False,
                    "regression_tests_passed": False,
                },
                gate_3_mutation_kill={
                    "passed": False,
                    "mutant_tests_failed": False,
                    "mutants_total": 0,
                    "mutants_killed": 0,
                    "kill_rate": 0.0,
                },
                gate_1=GateResult(
                    gate_name="Gate 1: Baseline Invariance & F2P",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 0 AST Security violation.",
                ),
                gate_2=GateResult(
                    gate_name="Gate 2: Solution Verification",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 0 AST Security violation.",
                ),
                gate_3=GateResult(
                    gate_name="Gate 3: Mutation Resistance",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 0 AST Security violation.",
                ),
                failure_reason=f"Gate 0 Security failed: {'; '.join(violations[:3])}",
            )
            return record

        gate_1_res = self._run_gate_1(candidate)
        if not gate_1_res.passed:
            return TaskValidationRecord(
                task_id=candidate.task_id,
                archetype=candidate.archetype.value,
                difficulty=candidate.difficulty.value,
                passed_all_gates=False,
                gate_0_security=gate_0_res,
                gate_1_fail_to_pass={"passed": False, "baseline_tests_failed": False},
                gate_2_solvability_regression={
                    "passed": False,
                    "solution_tests_passed": False,
                    "regression_tests_passed": False,
                },
                gate_3_mutation_kill={
                    "passed": False,
                    "mutant_tests_failed": False,
                    "mutants_total": 0,
                    "mutants_killed": 0,
                    "kill_rate": 0.0,
                },
                gate_1=gate_1_res,
                gate_2=GateResult(
                    gate_name="Gate 2: Solution Verification",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 1 failure.",
                ),
                gate_3=GateResult(
                    gate_name="Gate 3: Mutation Resistance",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 1 failure.",
                ),
                failure_reason=f"Gate 1 failed: {gate_1_res.output[:200]}",
            )

        gate_2_res = self._run_gate_2(candidate)
        if not gate_2_res.passed:
            return TaskValidationRecord(
                task_id=candidate.task_id,
                archetype=candidate.archetype.value,
                difficulty=candidate.difficulty.value,
                passed_all_gates=False,
                gate_0_security=gate_0_res,
                gate_1_fail_to_pass={"passed": True, "baseline_tests_failed": True},
                gate_2_solvability_regression={
                    "passed": False,
                    "solution_tests_passed": False,
                    "regression_tests_passed": False,
                },
                gate_3_mutation_kill={
                    "passed": False,
                    "mutant_tests_failed": False,
                    "mutants_total": 0,
                    "mutants_killed": 0,
                    "kill_rate": 0.0,
                },
                gate_1=gate_1_res,
                gate_2=gate_2_res,
                gate_3=GateResult(
                    gate_name="Gate 3: Mutation Resistance",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 2 failure.",
                ),
                failure_reason=f"Gate 2 failed: {gate_2_res.output[:200]}",
            )

        gate_3_res, mutant_diff = self._run_gate_3(candidate)
        passed_all = gate_0_res["passed"] and gate_1_res.passed and gate_2_res.passed and gate_3_res.passed
        g3_details = gate_3_res.details or {}
        mutants_total = int(g3_details.get("total_mutants", 1))
        mutants_killed = int(g3_details.get("killed_mutants", 1 if gate_3_res.passed else 0))
        kill_rate = round(mutants_killed / max(1, mutants_total), 2)

        record = TaskValidationRecord(
            task_id=candidate.task_id,
            archetype=candidate.archetype.value,
            difficulty=candidate.difficulty.value,
            passed_all_gates=passed_all,
            gate_0_security=gate_0_res,
            gate_1_fail_to_pass={"passed": gate_1_res.passed, "baseline_tests_failed": gate_1_res.passed},
            gate_2_solvability_regression={
                "passed": gate_2_res.passed,
                "solution_tests_passed": gate_2_res.passed,
                "regression_tests_passed": gate_2_res.passed,
            },
            gate_3_mutation_kill={
                "passed": gate_3_res.passed,
                "mutant_tests_failed": gate_3_res.passed,
                "mutants_total": mutants_total,
                "mutants_killed": mutants_killed,
                "kill_rate": kill_rate,
            },
            gate_1=gate_1_res,
            gate_2=gate_2_res,
            gate_3=gate_3_res,
            mutant_diff=mutant_diff,
            failure_reason=None if passed_all else f"Gate 3 failed: {gate_3_res.output[:200]}",
        )

        # Save validation record in candidate folder
        cand_dir = self.config.candidates_dir / candidate.task_id
        if cand_dir.exists():
            (cand_dir / "validation_record.json").write_text(
                record.model_dump_json(indent=2), encoding="utf-8"
            )

        if passed_all and promote:
            self._promote_to_verified(candidate, record)

        return record

    def _run_gate_1(self, candidate: TaskCandidate) -> GateResult:
        """Gate 1: Baseline Invariance & Fail-to-Pass (F2P).

        Tests:
        1. Apply test patch to clean baseline.
        2. Run feature test: MUST FAIL (exit code != 0).
        3. Run regression tests: MUST PASS (exit code == 0).
        """
        gate_name = "Gate 1: Baseline Invariance & F2P"
        with GitWorktreeSandbox(self.config.target_repo, self.config.pinned_commit, self.config.worktrees_dir) as sb:
            ok, msg = sb.apply_patch(candidate.test_patch)
            if not ok:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=1,
                    output=f"Failed to apply test patch: {msg}",
                )

            # Test 1: Feature test MUST fail on unmodified click
            code_feature, out_feature = sb.run_pytest(candidate.test_file_path)
            if code_feature == 0:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=code_feature,
                    output="F2P VIOLATION: Feature test unexpectedly passed on clean baseline!",
                    details={"feature_test_output": out_feature},
                )

            # Test 2: Regression test suite MUST pass
            code_regr, out_regr = sb.run_pytest(None)
            if code_regr != 0:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=code_regr,
                    output="BASELINE INVARIANCE VIOLATION: Baseline regression tests failed!",
                    details={"regression_output": out_regr},
                )

            return GateResult(
                gate_name=gate_name,
                passed=True,
                exit_code=0,
                output="PASSED: Feature test cleanly fails on baseline (F2P confirmed) & baseline tests pass.",
                details={"feature_f2p_exit_code": code_feature},
            )

    def _run_gate_2(self, candidate: TaskCandidate) -> GateResult:
        """Gate 2: Solution Verification.

        Tests:
        1. Apply both solution patch and test patch.
        2. Run feature test: MUST PASS (exit code == 0).
        3. Run regression tests: MUST PASS (exit code == 0, 0 regressions).
        """
        gate_name = "Gate 2: Solution Verification"
        with GitWorktreeSandbox(self.config.target_repo, self.config.pinned_commit, self.config.worktrees_dir) as sb:
            ok_sol, msg_sol = sb.apply_patch(candidate.solution_patch)
            if not ok_sol:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=1,
                    output=f"Failed to apply solution patch: {msg_sol}",
                )

            ok_test, msg_test = sb.apply_patch(candidate.test_patch)
            if not ok_test:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=1,
                    output=f"Failed to apply test patch: {msg_test}",
                )

            # Run new feature test
            code_feature, out_feature = sb.run_pytest(candidate.test_file_path)
            if code_feature != 0:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=code_feature,
                    output=f"SOLUTION FAILURE: New feature tests failed with exit code {code_feature}!\n{out_feature}",
                )

            # Run regression tests
            code_regr, out_regr = sb.run_pytest(None)
            if code_regr != 0:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=code_regr,
                    output=f"REGRESSION FAILURE: Existing click tests broken by solution!\n{out_regr}",
                )

            return GateResult(
                gate_name=gate_name,
                passed=True,
                exit_code=0,
                output="PASSED: Reference solution passes all new tests and 0 regressions on existing test suite.",
            )

    def _run_gate_3(self, candidate: TaskCandidate) -> Tuple[GateResult, Optional[str]]:
        """Gate 3: Negative Discrimination / Mutation Resistance.

        Tests:
        1. Apply solution and test patches.
        2. Inject AST mutation into the primary target source file.
        3. Run feature test: MUST FAIL (exit code != 0, mutant killed).
        If the feature test passes despite the mutation, tests are weak/non-discriminating.
        """
        gate_name = "Gate 3: Mutation Resistance"
        with GitWorktreeSandbox(self.config.target_repo, self.config.pinned_commit, self.config.worktrees_dir) as sb:
            sb.apply_patch(candidate.solution_patch)
            sb.apply_patch(candidate.test_patch)

            # Choose primary target file to mutate
            primary_file_rel = candidate.target_files[0] if candidate.target_files else "src/click/core.py"
            target_file_path = sb.worktree_path / primary_file_rel

            if not target_file_path.exists():
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=1,
                    output=f"Target file for mutation does not exist: {primary_file_rel}",
                ), None

            sol_source = target_file_path.read_text(encoding="utf-8")
            target_lines = extract_modified_lines_from_patch(candidate.solution_patch)
            mutated_code, desc, mutant_diff = self.mutator.mutate_source(
                sol_source,
                filename=primary_file_rel,
                target_symbols=candidate.target_symbols,
                target_lines=target_lines,
            )

            # Write mutated source directly into the worktree
            target_file_path.write_text(mutated_code, encoding="utf-8")

            # Run feature test on mutated code
            code_mutant, out_mutant = sb.run_pytest(candidate.test_file_path)
            if code_mutant == 0:
                return GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=code_mutant,
                    output=f"MUTATION RESISTANCE FAILURE: Mutant survived! Tests passed on mutated code.\nDesc: {desc}",
                    details={
                        "mutant_desc": desc,
                        "mutant_output": out_mutant,
                        "total_mutants": 1,
                        "killed_mutants": 0,
                        "kill_rate_pct": 0.0,
                    },
                ), mutant_diff

            return GateResult(
                gate_name=gate_name,
                passed=True,
                exit_code=0,
                output=f"PASSED: Mutant successfully killed (exit code {code_mutant}). {desc}",
                details={
                    "mutant_desc": desc,
                    "killed_exit_code": code_mutant,
                    "total_mutants": 1,
                    "killed_mutants": 1,
                    "kill_rate_pct": 100.0,
                },
            ), mutant_diff

    def _promote_to_verified(
        self, candidate: TaskCandidate, record: TaskValidationRecord
    ) -> Path:
        """Save verified task and its validation record into verified_dir."""
        verified_task_dir = self.config.verified_dir / candidate.task_id
        verified_task_dir.mkdir(parents=True, exist_ok=True)

        (verified_task_dir / "task.json").write_text(
            candidate.model_dump_json(indent=2), encoding="utf-8"
        )
        (verified_task_dir / "specification.md").write_text(
            candidate.specification, encoding="utf-8"
        )
        (verified_task_dir / "solution.patch").write_text(
            candidate.solution_patch, encoding="utf-8"
        )
        (verified_task_dir / "test.patch").write_text(
            candidate.test_patch, encoding="utf-8"
        )
        (verified_task_dir / "validation_record.json").write_text(
            record.model_dump_json(indent=2), encoding="utf-8"
        )
        if record.mutant_diff:
            (verified_task_dir / "mutant.patch").write_text(
                record.mutant_diff, encoding="utf-8"
            )

        return verified_task_dir
