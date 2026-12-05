"""Harbor v0.25.x CLI 3-Gate verification engine and Gate 0 AST security check."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from click_bench.config import (
    GateResult,
    PipelineConfig,
    TaskCandidate,
    TaskValidationRecord,
)
from click_bench.mutator import (
    ASTMutator,
    expand_lines_to_enclosing_scope,
    extract_modified_lines_from_patch,
)
from click_bench.security import ASTSecurityScanner
from click_bench.synthesizer import (
    PatchBuilder,
    resolve_target_commit,
    write_harbor_task_package,
)


def split_patch_by_file(patch_text: str) -> Dict[str, str]:
    """Split a single- or multi-file unified diff into a mapping {rel_path: file_diff}."""
    sections: Dict[str, str] = {}
    lines = patch_text.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        if lines[i].startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            to_path = lines[i + 1][4:].strip()
            rel = to_path[2:] if to_path.startswith("b/") else to_path
            chunk = [lines[i], lines[i + 1]]
            i += 2
            while i < len(lines) and not (
                lines[i].startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ ")
            ):
                chunk.append(lines[i])
                i += 1
            sections[rel] = "".join(chunk)
        else:
            i += 1
    return sections


def _apply_unified_diff_in_memory(
    orig_source: str, patch_text: str, target_file: Optional[str] = None
) -> str:
    """Apply a unified diff (single-file or filtered to target_file) in memory."""
    if target_file is not None:
        by_file = split_patch_by_file(patch_text)
        norm = target_file.removeprefix("./").removeprefix("b/")
        if norm in by_file:
            patch_text = by_file[norm]
        elif by_file:
            return orig_source

    orig_lines = orig_source.splitlines(keepends=True)
    patch_lines = patch_text.splitlines(keepends=True)
    result: List[str] = []
    orig_idx = 0
    i = 0

    hunk_header_re = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

    while i < len(patch_lines):
        line = patch_lines[i]
        m = hunk_header_re.match(line)
        if not m:
            i += 1
            continue

        orig_start = max(0, int(m.group(1)) - 1)
        while orig_idx < orig_start and orig_idx < len(orig_lines):
            result.append(orig_lines[orig_idx])
            orig_idx += 1

        i += 1
        while i < len(patch_lines) and not patch_lines[i].startswith("@@"):
            hline = patch_lines[i]
            if hline.startswith("--- ") or hline.startswith("+++ "):
                break
            if hline.startswith("+"):
                result.append(hline[1:])
            elif hline.startswith("-"):
                orig_idx += 1
            elif hline.startswith(" "):
                if orig_idx < len(orig_lines):
                    result.append(orig_lines[orig_idx])
                    orig_idx += 1
                else:
                    result.append(hline[1:])
            i += 1

    while orig_idx < len(orig_lines):
        result.append(orig_lines[orig_idx])
        orig_idx += 1

    return "".join(result)


class ThreeGateVerificationEngine:
    """Harbor v0.25.x CLI 3-Gate + Gate 0 AST Security verification runner."""

    def __init__(self, config: PipelineConfig):
        self.config = config
        self.mutator = ASTMutator(seed=config.seed)
        self.security_scanner = ASTSecurityScanner()

    def _harbor_binary(self) -> str:
        """Resolve harbor CLI executable path."""
        found = shutil.which("harbor")
        if found:
            return found
        venv_harbor = Path(sys.executable).parent / "harbor"
        if venv_harbor.exists():
            return str(venv_harbor)
        return "harbor"

    def _run_harbor_cli(
        self,
        task_dir: Path,
        agent: str,
        out_dir: Path,
        repeats: int = 1,
    ) -> Tuple[Optional[float], str]:
        """Execute `harbor run` CLI and parse verifier reward.txt."""
        rewards, combined_output = self._run_harbor_cli_batch(
            task_dir=task_dir, agent=agent, out_dir=out_dir, repeats=repeats
        )
        return (rewards[-1] if rewards else None), combined_output

    def _run_harbor_cli_batch(
        self,
        task_dir: Path,
        agent: str,
        out_dir: Path,
        repeats: int = 1,
    ) -> Tuple[List[Optional[float]], str]:
        """Execute `harbor run -k repeats` CLI and parse all verifier reward.txt files."""
        out_dir.mkdir(parents=True, exist_ok=True)
        n_conc = str(min(4, max(1, repeats)))
        cmd = [
            self._harbor_binary(),
            "run",
            "-p",
            str(task_dir),
            "-a",
            agent,
            "-k",
            str(max(1, repeats)),
            "-n",
            n_conc,
            "-o",
            str(out_dir),
            "-y",
        ]
        import os
        env = os.environ.copy()
        docker_bin = "/Applications/Docker.app/Contents/Resources/bin"
        if Path(docker_bin).is_dir() and docker_bin not in env.get("PATH", ""):
            env["PATH"] = f"{docker_bin}:{env.get('PATH', '')}"

        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=env)
        proj_prefix = f"{self.config.project_root.resolve()}/"
        for meta_json in out_dir.rglob("*.json"):
            try:
                raw_txt = meta_json.read_text(encoding="utf-8")
                if proj_prefix in raw_txt:
                    meta_json.write_text(raw_txt.replace(proj_prefix, ""), encoding="utf-8")
            except OSError:
                pass
        reward_files = sorted(out_dir.rglob("reward.txt"))
        rewards: List[Optional[float]] = []
        for rf in reward_files:
            try:
                rewards.append(float(rf.read_text(encoding="utf-8").strip()))
            except ValueError:
                rewards.append(None)
        combined_output = f"{res.stdout}\n{res.stderr}".strip()
        log_file = out_dir.parent / f"{agent}_stdout.log"
        log_file.write_text(combined_output + "\n", encoding="utf-8")
        return rewards, combined_output

    def _ensure_candidate_dir(self, candidate: TaskCandidate) -> Path:
        """Ensure Harbor task directory exists in candidates_dir."""
        cand_dir = self.config.candidates_dir / candidate.task_id
        if not (cand_dir / "task.toml").exists():
            base_commit = resolve_target_commit(self.config.target_repo, self.config.pinned_commit)
            write_harbor_task_package(cand_dir, candidate, base_commit)
        return cand_dir

    def _run_gate_0(self, candidate: TaskCandidate) -> Dict[str, Any]:
        """Gate 0: Pre-Sandbox AST Security Audit of solution/solution.patch and tests/test.patch."""
        return self.security_scanner.scan_patches(
            [candidate.solution_patch, candidate.test_patch],
            repo_path=self.config.target_repo,
        )

    def _run_gate_1(self, candidate: TaskCandidate, task_dir: Path, out_root: Path) -> GateResult:
        """Gate 1: Harbor `nop` baseline check (reward MUST equal 0.0)."""
        gate_name = "Gate 1: Harbor NOP Baseline"
        reward, out = self._run_harbor_cli(task_dir, "nop", out_root / "gate1")
        passed = reward == 0.0
        return GateResult(
            gate_name=gate_name,
            passed=passed,
            exit_code=0 if passed else 1,
            output=f"Harbor nop reward={reward}\n{out[:400]}".strip(),
            details={"harbor_reward": reward, "agent": "nop"},
        )

    def _run_gate_2(
        self, candidate: TaskCandidate, task_dir: Path, out_root: Path, repeats: int = 3
    ) -> GateResult:
        """Gate 2: Harbor `oracle` determinism check across repeated runs (all MUST equal 1.0)."""
        gate_name = "Gate 2: Harbor Oracle Solution"
        target_repeats = max(1, repeats)
        gate2_dir = out_root / "gate2"
        if gate2_dir.exists():
            shutil.rmtree(gate2_dir, ignore_errors=True)
        t0 = time.monotonic()
        rewards, last_out = self._run_harbor_cli_batch(
            task_dir, "oracle", gate2_dir, repeats=target_repeats
        )
        total_ms = (time.monotonic() - t0) * 1000.0
        # If a test double or single-trial runner returned 1 result for -k > 1, complete remaining trials
        if len(rewards) < target_repeats:
            oracle_runs: List[Dict[str, Any]] = []
            if rewards:
                oracle_runs.append({
                    "run": 1,
                    "reward": rewards[0],
                    "passed": rewards[0] == 1.0,
                    "duration_ms": round(total_ms, 1),
                })
            for idx in range(len(rewards) + 1, target_repeats + 1):
                rt0 = time.monotonic()
                run_dir = out_root / f"gate2_run_{idx}"
                if run_dir.exists():
                    shutil.rmtree(run_dir, ignore_errors=True)
                reward, out = self._run_harbor_cli(task_dir, "oracle", run_dir)
                rewards.append(reward)
                last_out = out
                oracle_runs.append({
                    "run": idx,
                    "reward": reward,
                    "passed": reward == 1.0,
                    "duration_ms": round((time.monotonic() - rt0) * 1000.0, 1),
                })
        else:
            per_ms = round(total_ms / max(1, len(rewards)), 1)
            oracle_runs = [
                {
                    "run": idx + 1,
                    "reward": r,
                    "passed": r == 1.0,
                    "duration_ms": per_ms,
                }
                for idx, r in enumerate(rewards[:target_repeats])
            ]
        passed = len(oracle_runs) == target_repeats and all(r["passed"] for r in oracle_runs)
        final_reward = 1.0 if passed else next((r for r in rewards if r != 1.0), None)
        return GateResult(
            gate_name=gate_name,
            passed=passed,
            exit_code=0 if passed else 1,
            output=f"Harbor oracle rewards={rewards[:target_repeats]} ({len(oracle_runs)}x determinism)\n{last_out[:400]}".strip(),
            details={
                "harbor_reward": final_reward,
                "agent": "oracle",
                "oracle_repeats": len(oracle_runs),
                "oracle_runs": oracle_runs,
                "oracle_all_passed": passed,
            },
        )

    def _run_gate_3(
        self, candidate: TaskCandidate, task_dir: Path, out_root: Path
    ) -> Tuple[GateResult, Optional[str]]:
        """Gate 3: Inject hard AST logical flaw into solution.patch and run Harbor `oracle` (reward < 1.0)."""
        gate_name = "Gate 3: AST Mutation Kill"
        primary_file_rel = candidate.target_files[0] if candidate.target_files else "src/click/core.py"
        orig_file = self.config.target_repo / primary_file_rel

        if not orig_file.exists():
            return (
                GateResult(
                    gate_name=gate_name,
                    passed=False,
                    exit_code=1,
                    output=f"Target file missing: {primary_file_rel}",
                ),
                None,
            )

        orig_source = orig_file.read_text(encoding="utf-8")
        by_file = split_patch_by_file(candidate.solution_patch)
        sol_source = _apply_unified_diff_in_memory(
            orig_source, candidate.solution_patch, target_file=primary_file_rel
        )
        raw_lines = extract_modified_lines_from_patch(
            candidate.solution_patch, target_file=primary_file_rel
        )
        target_lines = expand_lines_to_enclosing_scope(
            sol_source, raw_lines, target_symbols=candidate.target_symbols
        )

        mutated_code, desc, mutant_diff = self.mutator.mutate_source(
            sol_source,
            filename=primary_file_rel,
            target_symbols=candidate.target_symbols,
            target_lines=target_lines,
        )
        mutated_primary_patch = PatchBuilder.create_unified_diff(
            orig_source, mutated_code, primary_file_rel
        )
        other_patches = "".join(
            diff_txt for rel, diff_txt in by_file.items() if rel != primary_file_rel
        )
        mutated_solution_patch = mutated_primary_patch + other_patches

        with tempfile.TemporaryDirectory(prefix=f"harbor_mut_{candidate.task_id}_") as tmp_dir:
            mutated_task_dir = Path(tmp_dir) / candidate.task_id
            shutil.copytree(task_dir, mutated_task_dir)
            (mutated_task_dir / "solution" / "solution.patch").write_text(
                mutated_solution_patch, encoding="utf-8"
            )
            reward, out = self._run_harbor_cli(mutated_task_dir, "oracle", out_root / "gate3")

        passed = reward is not None and reward < 1.0
        reward_drop = round(1.0 - reward, 4) if reward is not None else 0.0
        total_mutants = 1
        killed_mutants = 1 if passed else 0
        kill_rate = 1.0 if passed else 0.0
        mb_path = self.config.project_root / "artifacts" / "evidence" / candidate.task_id / "mutant_breakdown.json"
        if mb_path.is_file():
            import json
            mb = json.loads(mb_path.read_text(encoding="utf-8"))
            total_mutants = int(mb.get("total_mutants", total_mutants))
            killed_mutants = int(mb.get("killed_mutants", killed_mutants))
            kill_rate = float(mb.get("kill_rate", kill_rate))
        survived_mutants = max(0, total_mutants - killed_mutants)
        return (
            GateResult(
                gate_name=gate_name,
                passed=passed,
                exit_code=0 if passed else 1,
                output=f"Harbor mutated oracle reward={reward} (drop={reward_drop}). {desc}\n{out[:300]}".strip(),
                details={
                    "mutant_desc": desc,
                    "harbor_reward": reward,
                    "reward_drop": reward_drop,
                    "total_mutants": total_mutants,
                    "killed_mutants": killed_mutants,
                    "survived_mutants": survived_mutants,
                    "kill_rate": kill_rate,
                    "kill_rate_pct": round(kill_rate * 100.0, 1),
                },
            ),
            mutant_diff,
        )

    def verify_candidate(
        self, candidate: TaskCandidate, promote: bool = True, oracle_repeats: int = 3
    ) -> TaskValidationRecord:
        """Execute Gate 0 (Security) and Harbor CLI Gates 1-3 on a task candidate."""
        gate_0_res = self._run_gate_0(candidate)
        if not gate_0_res["passed"]:
            violations = gate_0_res.get("violations", [])
            return TaskValidationRecord(
                task_id=candidate.task_id,
                archetype=candidate.archetype.value,
                difficulty=candidate.difficulty.value,
                passed_all_gates=False,
                gate1_nop_reward=None,
                gate2_oracle_reward=None,
                gate3_mutated_oracle_reward=None,
                reward_drop=None,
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
                    gate_name="Gate 1: Harbor NOP Baseline",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 0 AST Security violation.",
                ),
                gate_2=GateResult(
                    gate_name="Gate 2: Harbor Oracle Solution",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 0 AST Security violation.",
                ),
                gate_3=GateResult(
                    gate_name="Gate 3: AST Mutation Kill",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 0 AST Security violation.",
                ),
                failure_reason=f"Gate 0 Security failed: {'; '.join(violations[:3])}",
            )

        cand_dir = self._ensure_candidate_dir(candidate)
        out_root = self.config.worktrees_dir / f"harbor_runs_{candidate.task_id}"

        gate_1_res = self._run_gate_1(candidate, cand_dir, out_root)
        g1_reward = gate_1_res.details.get("harbor_reward")
        if not gate_1_res.passed:
            return TaskValidationRecord(
                task_id=candidate.task_id,
                archetype=candidate.archetype.value,
                difficulty=candidate.difficulty.value,
                passed_all_gates=False,
                gate1_nop_reward=g1_reward,
                gate2_oracle_reward=None,
                gate3_mutated_oracle_reward=None,
                reward_drop=None,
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
                    gate_name="Gate 2: Harbor Oracle Solution",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 1 failure.",
                ),
                gate_3=GateResult(
                    gate_name="Gate 3: AST Mutation Kill",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 1 failure.",
                ),
                failure_reason=f"Gate 1 failed: {gate_1_res.output[:200]}",
            )

        gate_2_res = self._run_gate_2(candidate, cand_dir, out_root, repeats=oracle_repeats)
        g2_reward = gate_2_res.details.get("harbor_reward")
        if not gate_2_res.passed:
            return TaskValidationRecord(
                task_id=candidate.task_id,
                archetype=candidate.archetype.value,
                difficulty=candidate.difficulty.value,
                passed_all_gates=False,
                gate1_nop_reward=g1_reward,
                gate2_oracle_reward=g2_reward,
                gate3_mutated_oracle_reward=None,
                reward_drop=None,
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
                    gate_name="Gate 3: AST Mutation Kill",
                    passed=False,
                    exit_code=-1,
                    output="Skipped due to Gate 2 failure.",
                ),
                failure_reason=f"Gate 2 failed: {gate_2_res.output[:200]}",
            )

        gate_3_res, mutant_diff = self._run_gate_3(candidate, cand_dir, out_root)
        g3_reward = gate_3_res.details.get("harbor_reward")
        reward_drop = gate_3_res.details.get("reward_drop")
        passed_all = (
            gate_0_res["passed"]
            and gate_1_res.passed
            and gate_2_res.passed
            and gate_3_res.passed
        )

        g3_details = gate_3_res.details or {}
        mutants_total = int(g3_details.get("total_mutants", 1))
        mutants_killed = int(g3_details.get("killed_mutants", 1 if gate_3_res.passed else 0))
        kill_rate = round(mutants_killed / max(1, mutants_total), 2)

        record = TaskValidationRecord(
            task_id=candidate.task_id,
            archetype=candidate.archetype.value,
            difficulty=candidate.difficulty.value,
            passed_all_gates=passed_all,
            gate1_nop_reward=g1_reward,
            gate2_oracle_reward=g2_reward,
            gate3_mutated_oracle_reward=g3_reward,
            reward_drop=reward_drop,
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
            oracle_runs=list((gate_2_res.details or {}).get("oracle_runs", [])),
            mutant_diff=mutant_diff,
            failure_reason=None if passed_all else f"Gate 3 failed: {gate_3_res.output[:200]}",
        )

        if promote and cand_dir.exists():
            (cand_dir / "validation_record.json").write_text(
                record.model_dump_json(indent=2), encoding="utf-8"
            )

        if passed_all and promote:
            self._promote_to_verified(candidate, record)

        return record

    def _promote_to_verified(
        self, candidate: TaskCandidate, record: TaskValidationRecord
    ) -> Path:
        """Save verified Harbor v0.25.x task package and validation proof into verified_dir."""
        verified_task_dir = self.config.verified_dir / candidate.task_id
        base_commit = resolve_target_commit(self.config.target_repo, self.config.pinned_commit)
        write_harbor_task_package(verified_task_dir, candidate, base_commit)
        (verified_task_dir / "validation_record.json").write_text(
            record.model_dump_json(indent=2), encoding="utf-8"
        )
        if record.mutant_diff:
            (verified_task_dir / "mutant.patch").write_text(
                record.mutant_diff, encoding="utf-8"
            )
        return verified_task_dir
