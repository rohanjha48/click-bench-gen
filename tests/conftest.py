"""Pytest session fixtures for click-bench-gen."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
import pytest

PINNED_COMMIT = "874ca2bc1c30d93a4ac6e36a15ed685eafe89097"


@pytest.fixture(autouse=True, scope="session")
def ensure_target_repo() -> None:
    """Ensure pinned pallets/click target_repo exists and disable OTel auto-telemetry for standalone pytest runs."""
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")
    os.environ.setdefault("FASTAPI_OTEL_AUTO_CONFIGURE", "false")
    project_root = Path(__file__).resolve().parent.parent
    target_repo = project_root / "target_repo"
    if (target_repo / "src" / "click").is_dir():
        return

    target_repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", str(target_repo)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(target_repo), "remote", "add", "origin", "https://github.com/pallets/click.git"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(target_repo), "fetch", "--depth", "1", "origin", PINNED_COMMIT],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(target_repo), "checkout", "FETCH_HEAD"],
        check=True,
        capture_output=True,
    )
