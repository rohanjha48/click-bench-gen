"""Pytest session fixtures for click-bench-gen."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
import pytest

from click_bench.config import PipelineConfig

_CFG = PipelineConfig()
REPO_URL = _CFG.repo_url
PINNED_COMMIT = _CFG.pinned_commit


def _git_head(repo: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
    )
    return res.stdout.strip() if res.returncode == 0 else ""


@pytest.fixture(autouse=True, scope="session")
def ensure_target_repo() -> None:
    """Ensure pinned pallets/click target_repo exists at PINNED_COMMIT and disable OTel auto-telemetry."""
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")
    os.environ.setdefault("FASTAPI_OTEL_AUTO_CONFIGURE", "false")
    project_root = Path(__file__).resolve().parent.parent
    target_repo = project_root / "target_repo"

    if target_repo.exists():
        is_git = (target_repo / ".git").exists()
        if not is_git:
            if any(target_repo.iterdir()):
                raise RuntimeError(
                    f"Existing target_repo at {target_repo} is non-empty and not a git repository; refusing to delete."
                )
        else:
            if (target_repo / "src" / "click").is_dir() and _git_head(target_repo) == PINNED_COMMIT:
                return
            rem_res = subprocess.run(
                ["git", "-C", str(target_repo), "remote", "get-url", "origin"],
                capture_output=True,
                text=True,
            )
            if rem_res.returncode == 0:
                subprocess.run(
                    ["git", "-C", str(target_repo), "remote", "set-url", "origin", REPO_URL],
                    check=True,
                    capture_output=True,
                )
            else:
                subprocess.run(
                    ["git", "-C", str(target_repo), "remote", "add", "origin", REPO_URL],
                    check=True,
                    capture_output=True,
                )
            subprocess.run(
                ["git", "-C", str(target_repo), "fetch", "--depth", "1", "origin", PINNED_COMMIT],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "-C", str(target_repo), "checkout", "--detach", "FETCH_HEAD"],
                check=True,
                capture_output=True,
            )
            actual = _git_head(target_repo)
            if actual != PINNED_COMMIT:
                raise RuntimeError(f"target_repo HEAD {actual!r} != expected {PINNED_COMMIT!r}")
            return

    target_repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", str(target_repo)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(target_repo), "remote", "add", "origin", REPO_URL],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(target_repo), "fetch", "--depth", "1", "origin", PINNED_COMMIT],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(target_repo), "checkout", "--detach", "FETCH_HEAD"],
        check=True,
        capture_output=True,
    )
    actual = _git_head(target_repo)
    if actual != PINNED_COMMIT:
        raise RuntimeError(f"target_repo HEAD {actual!r} != expected {PINNED_COMMIT!r}")
