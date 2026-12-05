"""Isolated git worktree sandbox and strict 3-Gate verification engine."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import threading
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
from click_bench.synthesizer import write_harbor_task_package


_WORKTREE_GIT_LOCK = threading.Lock()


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
            with _WORKTREE_GIT_LOCK:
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
        init_res = subprocess.run(
            ["git", "init", "-b", "main"],
            cwd=str(self.worktree_path),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if init_res.returncode != 0:
            raise RuntimeError(
                f"Failed to initialize fallback worktree git repo at {self.worktree_path}: "
                f"{(init_res.stderr or init_res.stdout).strip()}"
            )
        add_res = subprocess.run(
            ["git", "add", "."],
            cwd=str(self.worktree_path),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if add_res.returncode != 0:
            raise RuntimeError(
                f"Failed to stage baseline files in worktree {self.worktree_path}: "
                f"{(add_res.stderr or add_res.stdout).strip()}"
            )
        commit_res = subprocess.run(
            [
                "git",
                "-c",
                "user.name=click-bench",
                "-c",
                "user.email=click-bench@example.invalid",
                "commit",
                "-m",
                "baseline",
            ],
            cwd=str(self.worktree_path),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if commit_res.returncode != 0:
            raise RuntimeError(
                f"Failed to create baseline commit in worktree {self.worktree_path}: "
                f"{(commit_res.stderr or commit_res.stdout).strip()}"
            )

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
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        # Locate pytest binary from current venv if available, or invoke via sys.executable
        current_venv_pytest = Path(__file__).resolve().parent.parent.parent / ".venv" / "bin" / "pytest"
        if current_venv_pytest.exists():
            cmd = [str(current_venv_pytest)]
        else:
            cmd = [sys.executable, "-m", "pytest"]

        cmd.extend([
            "-p",
            "no:cacheprovider",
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
                with _WORKTREE_GIT_LOCK:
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
            with _WORKTREE_GIT_LOCK:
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
