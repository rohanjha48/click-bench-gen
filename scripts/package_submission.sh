#!/usr/bin/env bash
set -euo pipefail

# Deterministic submission packaging script for click-bench-gen
# Creates a clean, lightweight zip (< 5 MB) ready for hackathon evaluation.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUTPUT_ZIP="${PROJECT_ROOT}/click-bench-gen-clean.zip"

echo "=== Packaging click-bench-gen for submission ==="
echo "Project Root: ${PROJECT_ROOT}"
echo "Output Archive: ${OUTPUT_ZIP}"

# 1. Optimize target_repo/.git by retaining only reachable objects from pinned commit
if [ -d "${PROJECT_ROOT}/target_repo/.git" ]; then
    echo "Optimizing target_repo git metadata..."
    python3 - <<EOF
import subprocess
import os
import glob

repo = "${PROJECT_ROOT}/target_repo"
commit = "874ca2bc1c30d93a4ac6e36a15ed685eafe89097"

with open(os.path.join(repo, ".git", "shallow"), "w") as f:
    f.write(commit + "\n")

# Remove external remote tracking and extraneous tags
for ref_dir in ["refs/remotes", "refs/tags"]:
    p = os.path.join(repo, ".git", ref_dir)
    if os.path.exists(p):
        import shutil
        shutil.rmtree(p)

packed_refs = os.path.join(repo, ".git", "packed-refs")
if os.path.exists(packed_refs):
    os.remove(packed_refs)

# Repack reachable objects from HEAD
rev_list = subprocess.check_output(["git", "rev-list", "--objects", "HEAD"], cwd=repo)
p = subprocess.Popen(["git", "pack-objects", ".git/objects/pack/mini"], cwd=repo, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
out, err = p.communicate(input=rev_list)
pack_hash = out.decode().strip()

# Remove larger packs
for f in glob.glob(os.path.join(repo, ".git", "objects", "pack", "pack-*")):
    os.remove(f)

# Prune loose objects
subprocess.run(["git", "reflog", "expire", "--expire=now", "--all"], cwd=repo, capture_output=True)
subprocess.run(["git", "prune", "--expire=now"], cwd=repo, capture_output=True)
EOF
fi

# 2. Remove stale OS files and python caches
echo "Cleaning caches and temporary files..."
find "${PROJECT_ROOT}" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
find "${PROJECT_ROOT}" -name "*.pyc" -delete 2>/dev/null || true
find "${PROJECT_ROOT}" -name "*.pyo" -delete 2>/dev/null || true
find "${PROJECT_ROOT}" -name ".pytest_cache" -type d -exec rm -rf {} + 2>/dev/null || true
find "${PROJECT_ROOT}" -name ".DS_Store" -delete 2>/dev/null || true
find "${PROJECT_ROOT}" -name "._*" -delete 2>/dev/null || true

# Resolve best Python binary (active virtualenv or system python)
PY_BIN="${PROJECT_ROOT}/.venv/bin/python"
if [ ! -f "${PY_BIN}" ]; then
    PY_BIN="python3"
fi

# 2.5 Build production static bundle for Cloudflare / static distribution
echo "Building static bundle in public/..."
"${PY_BIN}" "${SCRIPT_DIR}/build_static.py"

# 3. Create clean zip archive using python for cross-platform exclusion control
echo "Building clean zip archive..."
"${PY_BIN}" - <<EOF
import os
import sys
import zipfile
from pathlib import Path

root = Path("${PROJECT_ROOT}").resolve()
out_zip = Path("${OUTPUT_ZIP}").resolve()

EXCLUDE_DIRS = {
    ".git",
    ".idea",
    ".venv",
    ".wrangler",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".cache",
    ".git_worktrees",
    "node_modules",
    "__MACOSX",
    "htmlcov",
    "target_repo",
}
EXCLUDE_FILES = {".DS_Store", ".env", "click-bench-gen-clean.zip"}

with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for file_path in sorted(root.rglob("*")):
        rel_parts = file_path.relative_to(root).parts
        if any(part in EXCLUDE_DIRS for part in rel_parts):
            continue
        # Skip raw Docker container /app workspace snapshots cached inside Harbor trial directories
        if "harbor_runs" in rel_parts and "artifacts" in rel_parts[rel_parts.index("harbor_runs") + 1:]:
            continue
        # Skip heavy archived excluded bug-fix trial dumps and retry-attempt subdirs (all retained in Git)
        if len(rel_parts) >= 3 and rel_parts[:2] == ("artifacts", "excluded_out_of_scope") and rel_parts[2] in ("harbor_runs", "benchmark_runs"):
            continue
        if len(rel_parts) >= 3 and rel_parts[:2] == ("artifacts", "benchmark_runs") and rel_parts[2] == "gemini_gemini-2.5-flash":
            continue
        if "failed_attempts" in rel_parts:
            continue
        if file_path.name in EXCLUDE_FILES or file_path.name.startswith("._") or " 2." in file_path.name:
            continue
        if (file_path.name.startswith(".env.") and file_path.name != ".env.example") or file_path.name.startswith(".dev.vars"):
            continue
        if file_path.suffix in {".pyc", ".pyo"}:
            continue
        if file_path.is_file():
            arcname = os.path.join("click-bench-gen", *rel_parts)
            zf.write(file_path, arcname)

import re
secret_re = re.compile(r"(?:AIza[0-9A-Za-z_-]{20,}|AQ\.[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9_-]{16,})")
allow_regex_files = {"click-bench-gen/src/click_bench/security.py", "click-bench-gen/tests/test_pipeline.py"}
with zipfile.ZipFile(out_zip, "r") as zf_check:
    assert zf_check.testzip() is None, "Corrupt member inside submission zip"
    for member in zf_check.namelist():
        base = os.path.basename(member)
        if base == ".env" or (base.startswith(".env.") and base != ".env.example") or "/.wrangler/" in member or "/.venv/" in member or "/.git/" in member or "/.idea/" in member or " 2." in base:
            print(f"ERROR: Forbidden path packaged in submission zip: {member}", file=sys.stderr)
            sys.exit(1)
        if member not in allow_regex_files and not member.endswith(".zip"):
            try:
                txt = zf_check.read(member).decode("utf-8", errors="ignore")
            except Exception:
                txt = ""
            if secret_re.search(txt):
                print(f"ERROR: Potential secret literal detected inside {member}", file=sys.stderr)
                sys.exit(1)

size_mb = out_zip.stat().st_size / (1024 * 1024)
print(f"Archive successfully created: {out_zip}")
print(f"Archive size: {size_mb:.2f} MB (secret scan: CLEAN)")
if size_mb > 5.0:
    print(f"ERROR: Archive size exceeds 5.0 MB limit ({size_mb:.2f} MB)", file=sys.stderr)
    sys.exit(1)
EOF

echo "=== Packaging Complete & Verified (< 5 MB) ==="
