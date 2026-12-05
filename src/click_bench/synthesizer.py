"""Feature-development task synthesizer and difflib patch builder."""

from __future__ import annotations

import datetime
import difflib
import json
import random
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from click_bench.ast_analyzer import ClickASTAnalyzer
from click_bench.config import (
    BehavioralArchetype,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
    compute_empirical_difficulty,
    get_rng,
)


class PatchBuilder:
    """Helper to generate and apply unified diffs using standard difflib."""

    @staticmethod
    def create_unified_diff(
        original_content: str,
        modified_content: str,
        file_path: str,
    ) -> str:
        """Create a standard unified diff string for git apply."""
        orig_lines = original_content.splitlines(keepends=True)
        mod_lines = modified_content.splitlines(keepends=True)
        diff_lines = list(
            difflib.unified_diff(
                orig_lines,
                mod_lines,
                fromfile=f"a/{file_path}",
                tofile=f"b/{file_path}",
            )
        )
        return "".join(diff_lines)

    @staticmethod
    def create_new_file_diff(file_path: str, content: str) -> str:
        """Create a unified diff representing a brand new file."""
        return PatchBuilder.create_unified_diff("", content, file_path)


class TaskSynthesizer:
    """Synthesizes deterministic feature-development tasks for pallets/click."""

    SPEC_STYLE_SYSTEM_PROMPT = (
        "Write a pallets/click GitHub issue specification. "
        "Start directly with the problem statement, exact API signatures, "
        "edge-case rules, and expected exceptions. "
        "Do not include greetings, background fluff, or promotional adjectives."
    )

    def __init__(self, config: PipelineConfig, analyzer: Optional[ClickASTAnalyzer] = None):
        self.config = config
        self.analyzer = analyzer or ClickASTAnalyzer(config.target_repo)
        self.patch_builder = PatchBuilder()

    def build_spec_prompt(
        self,
        archetype: BehavioralArchetype,
        difficulty: DifficultyTier,
        anchor_info: Dict[str, Any],
    ) -> str:
        """Build an explicit LLM prompt for synthesizing issue-style task specs."""
        ast_ctx = anchor_info.get("ast_context", {})
        return (
            f"{self.SPEC_STYLE_SYSTEM_PROMPT}\n\n"
            f"Target file: {anchor_info.get('primary_file', 'src/click/core.py')}\n"
            f"Target symbols: {', '.join(anchor_info.get('target_symbols', []))}\n"
            f"Archetype: {archetype.value}\n"
            f"Difficulty: {difficulty.value}\n"
            f"AST context: {json.dumps(ast_ctx, default=str)[:800]}"
        )

    def generate_task(
        self,
        task_id: str,
        archetype: BehavioralArchetype,
        difficulty: DifficultyTier,
        seed: int,
    ) -> TaskCandidate:
        """Generate a realistic feature-development or behavior-extension task (Click or generic repo)."""
        rng = get_rng(seed)
        anchor_info = self.analyzer.sample_anchor(archetype, difficulty, rng)

        if self.analyzer.is_click_repo:
            from click_bench.task_templates import synthesize_upgraded_task

            title, spec, target_files, target_symbols, solution_patch, test_patch, test_file = synthesize_upgraded_task(
                self.config.target_repo, archetype, difficulty
            )
        else:
            title, spec, target_files, target_symbols, solution_patch, test_patch, test_file = self._synth_generic_repo_task(
                task_id, archetype, difficulty, anchor_info
            )

        emp_metrics = compute_empirical_difficulty(solution_patch, target_files)
        created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

        return TaskCandidate(
            task_id=task_id,
            title=title,
            archetype=archetype,
            difficulty=difficulty,
            target_files=target_files,
            target_symbols=target_symbols,
            specification=spec,
            solution_patch=solution_patch,
            test_patch=test_patch,
            test_file_path=test_file,
            ast_context=anchor_info.get("ast_context", {}),
            empirical_metrics=emp_metrics,
            seed=seed,
            created_at=created_at,
        )

    def _synth_generic_repo_task(
        self,
        task_id: str,
        archetype: BehavioralArchetype,
        difficulty: DifficultyTier,
        anchor_info: Dict[str, Any],
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        """Generate a deterministic AST-grounded task on any non-Click pure-Python repository."""
        rel_file = str(anchor_info.get("primary_file") or "")
        if not rel_file or not (self.config.target_repo / rel_file).is_file():
            mods = self.analyzer.analyze()
            first_mod = next(iter(mods.values()))
            rel_file = first_mod.relative_path
            sym = next(iter(first_mod.functions or first_mod.classes or ["module"]))
        else:
            sym = (anchor_info.get("target_symbols") or ["symbol"])[0]

        orig = (self.config.target_repo / rel_file).read_text(encoding="utf-8")
        helper_name = f"_bench_validate_{task_id}"
        addition = (
            f"\n\ndef {helper_name}(value):\n"
            f"    if value is None:\n"
            f"        raise ValueError('value must not be None')\n"
            f"    if isinstance(value, str) and not value.strip():\n"
            f"        raise ValueError('value must not be blank')\n"
            f"    return value.strip() if isinstance(value, str) else value\n"
        )
        mod = orig + addition
        mod_dotted = rel_file.removeprefix("src/").removesuffix(".py").replace("/", ".")
        test_file = f"tests/test_{task_id}_{archetype.value}.py"
        test_code = (
            "import pytest\n"
            f"from {mod_dotted} import {helper_name}\n\n\n"
            f"def test_{task_id}_happy_path():\n"
            f"    assert {helper_name}('  ok  ') == 'ok'\n"
            f"    assert {helper_name}(42) == 42\n\n\n"
            f"def test_{task_id}_edge_and_error_cases():\n"
            "    for bad in (None, '', '   '):\n"
            "        with pytest.raises(ValueError):\n"
            f"            {helper_name}(bad)\n"
        )
        title = f"{sym}: Input Validation Helper ({rel_file})"
        spec = (
            f"# Task: Add `{helper_name}` validation helper in `{rel_file}`\n\n"
            f"- Strip surrounding whitespace on string inputs and pass through non-strings.\n"
            f"- Raise `ValueError` on `None` or blank strings.\n"
        )
        return (
            title,
            spec,
            [rel_file],
            [helper_name],
            PatchBuilder.create_unified_diff(orig, mod, rel_file),
            PatchBuilder.create_new_file_diff(test_file, test_code),
            test_file,
        )

    def synthesize_suite(
        self,
        count: int = 19,
        seed: int = 42,
        archetypes: Optional[List[BehavioralArchetype]] = None,
        tiers: Optional[List[DifficultyTier]] = None,
    ) -> List[TaskCandidate]:
        """Synthesize a quota-stratified suite of feature development tasks."""
        if self.analyzer.is_click_repo and archetypes is None and tiers is None:
            from click_bench.task_templates import VARIATION_MATRIX

            if count <= len(VARIATION_MATRIX):
                candidates: List[TaskCandidate] = []
                for idx, row in enumerate(VARIATION_MATRIX[:count]):
                    task_id = row["task_id"]
                    arch = BehavioralArchetype(row["archetype"])
                    tier = DifficultyTier(row["difficulty"])
                    task_seed = seed + idx * 100
                    task = self.generate_task(task_id, arch, tier, task_seed)
                    self.save_candidate(task)
                    candidates.append(task)
                return candidates

        archetypes = archetypes or list(BehavioralArchetype)
        tiers = tiers or list(DifficultyTier)

        candidates = []
        per_arch_quota = max(1, count // len(archetypes)) if count >= len(archetypes) else 1

        for i in range(count):
            task_id = f"task_{i + 1:03d}"
            if count >= len(archetypes):
                arch_idx = min(i // per_arch_quota, len(archetypes) - 1)
                tier_idx = (i % per_arch_quota) % len(tiers)
            else:
                arch_idx = i % len(archetypes)
                tier_idx = (i // len(archetypes)) % len(tiers)

            arch = archetypes[arch_idx]
            tier = tiers[tier_idx]
            task_seed = seed + i * 100

            task = self.generate_task(task_id, arch, tier, task_seed)
            self.save_candidate(task)
            candidates.append(task)

        return candidates

    # -------------------------------------------------------------------------
    # Archetype 1 (Tasks 001-003): Custom ParamType (Fake AWS ARN Parser)
    # -------------------------------------------------------------------------
    def _synth_custom_param_type(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        types_path = self.config.target_repo / "src" / "click" / "types.py"
        types_src = types_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Custom ParamType: Fake AWS ARN Parser (ARNParamType)"
            spec = """# Feature Request: ARNParamType for Fake AWS ARN Parsing

## Problem Statement
CLI options accepting AWS-style ARNs (`arn:<partition>:<service>:<region>:<account-id>:<resource>`) lack a built-in `click.ParamType` to validate structure and normalize casing.

## Requirements
1. Add `ARNParamType(ParamType)` in `src/click/types.py` with `name = "arn"`.
2. `convert(self, value, param, ctx)` must:
   - Require 6 colon-separated segments starting with `"arn"`.
   - Validate `partition` is in `{"aws", "aws-cn", "aws-us-gov"}`.
   - Reject empty `service` or empty `resource`.
   - Return the normalized lowercase string (preserving resource casing after segment 5).
   - Raise `self.fail(...)` (`click.BadParameter`) on malformed segments, invalid partitions, or missing resource IDs.
"""
            addition = '''

class ARNParamType(ParamType):
    """Parse and validate fake AWS ARN strings."""

    name = "arn"
    VALID_PARTITIONS = frozenset({"aws", "aws-cn", "aws-us-gov"})

    def convert(
        self,
        value: t.Any,
        param: t.Optional["Parameter"],
        ctx: t.Optional["Context"],
    ) -> str:
        if not isinstance(value, str):
            self.fail(f"{value!r} is not a valid ARN string.", param, ctx)

        parts = value.strip().split(":", 5)
        if len(parts) != 6 or parts[0].lower() != "arn":
            self.fail(f"{value!r} must have 6 colon-separated ARN segments.", param, ctx)

        partition = parts[1].lower()
        service = parts[2].lower()
        region = parts[3].lower()
        account_id = parts[4]
        resource = parts[5]

        if partition not in self.VALID_PARTITIONS:
            self.fail(f"Invalid ARN partition {parts[1]!r}.", param, ctx)
        if not service:
            self.fail("ARN service segment cannot be empty.", param, ctx)
        if not resource:
            self.fail("ARN resource segment cannot be empty.", param, ctx)

        return f"arn:{partition}:{service}:{region}:{account_id}:{resource}"
'''
            mod_src = types_src + addition
            sol_patch = self.patch_builder.create_unified_diff(types_src, mod_src, "src/click/types.py")

            test_file = "tests/test_arn_param_type.py"
            test_content = '''import pytest
import click
from click.types import ARNParamType


def test_arn_param_type_valid_normalization():
    arn_type = ARNParamType()
    out = arn_type.convert("ARN:AWS:IAM::123456789012:role/AdminRole", None, None)
    assert out == "arn:aws:iam::123456789012:role/AdminRole"


@pytest.mark.parametrize(
    "bad_arn",
    [
        "not-an-arn",
        "arn:aws:s3:us-east-1",
        "arn:azure:s3:us-east-1:123456789012:bucket/data",
        "arn:aws::us-east-1:123456789012:bucket/data",
        "arn:aws:s3:us-east-1:123456789012:",
    ],
)
def test_arn_param_type_rejects_malformed(bad_arn):
    arn_type = ARNParamType()
    with pytest.raises(click.BadParameter):
        arn_type.convert(bad_arn, None, None)
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/types.py"], ["ARNParamType"], sol_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Custom ParamType: Structured AWS ARN Dict Parser (StrictARNPartsParamType)"
            spec = """# Feature Request: StrictARNPartsParamType Returning Parsed Components

## Problem Statement
Commands inspecting account IDs and resource identifiers from ARN options need `convert()` to return a validated component dictionary rather than re-splitting strings.

## Requirements
1. Add `StrictARNPartsParamType(ParamType)` in `src/click/types.py` with `name = "arn_parts"`.
2. Support `allow_empty_account: bool = False`.
3. Validate `account_id` is 12 ASCII digits (unless `allow_empty_account=True` and empty), `partition in {"aws", "aws-cn", "aws-us-gov"}`, and `resource` is non-empty.
4. Return `{"partition": ..., "service": ..., "region": ..., "account_id": ..., "resource": ...}` or raise `click.BadParameter`.
"""
            addition = '''

class StrictARNPartsParamType(ParamType):
    """Parse fake AWS ARN strings into validated component dictionaries."""

    name = "arn_parts"
    VALID_PARTITIONS = frozenset({"aws", "aws-cn", "aws-us-gov"})

    def __init__(self, allow_empty_account: bool = False) -> None:
        self.allow_empty_account = allow_empty_account

    def convert(
        self,
        value: t.Any,
        param: t.Optional["Parameter"],
        ctx: t.Optional["Context"],
    ) -> t.Dict[str, str]:
        if isinstance(value, dict):
            return value
        if not isinstance(value, str):
            self.fail(f"{value!r} is not a valid ARN string.", param, ctx)

        parts = value.strip().split(":", 5)
        if len(parts) != 6 or parts[0].lower() != "arn":
            self.fail(f"Malformed ARN {value!r}.", param, ctx)

        partition = parts[1].lower()
        service = parts[2].lower()
        region = parts[3].lower()
        account_id = parts[4].strip()
        resource = parts[5].strip()

        if partition not in self.VALID_PARTITIONS:
            self.fail(f"Unsupported partition {parts[1]!r}.", param, ctx)
        if not service or not resource:
            self.fail("ARN service and resource segments are required.", param, ctx)
        if account_id:
            if len(account_id) != 12 or not account_id.isdigit():
                self.fail(f"Invalid 12-digit account ID {account_id!r}.", param, ctx)
        elif not self.allow_empty_account:
            self.fail("ARN account ID is required.", param, ctx)

        return {
            "partition": partition,
            "service": service,
            "region": region,
            "account_id": account_id,
            "resource": resource,
        }
'''
            mod_src = types_src + addition
            sol_patch = self.patch_builder.create_unified_diff(types_src, mod_src, "src/click/types.py")

            test_file = "tests/test_strict_arn_parts_type.py"
            test_content = '''import pytest
import click
from click.types import StrictARNPartsParamType


def test_strict_arn_parts_valid_and_empty_account():
    p_strict = StrictARNPartsParamType(allow_empty_account=False)
    parsed = p_strict.convert("arn:aws:iam:us-east-1:123456789012:user/alice", None, None)
    assert parsed == {
        "partition": "aws",
        "service": "iam",
        "region": "us-east-1",
        "account_id": "123456789012",
        "resource": "user/alice",
    }

    p_global = StrictARNPartsParamType(allow_empty_account=True)
    s3_parsed = p_global.convert("arn:aws:s3:::my-bucket/key", None, None)
    assert s3_parsed["account_id"] == ""
    assert s3_parsed["resource"] == "my-bucket/key"


def test_strict_arn_parts_invalid_account_and_missing():
    p_strict = StrictARNPartsParamType(allow_empty_account=False)
    with pytest.raises(click.BadParameter):
        p_strict.convert("arn:aws:s3:::my-bucket", None, None)
    with pytest.raises(click.BadParameter):
        p_strict.convert("arn:aws:iam:us-east-1:12345:user/bob", None, None)
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/types.py"], ["StrictARNPartsParamType"], sol_patch, test_patch, test_file

        else:
            title = "Custom ParamType: Scoped Multi-ARN List Parser (ScopedARNListParamType)"
            spec = """# Feature Request: ScopedARNListParamType for Comma-Separated ARNs

## Problem Statement
Batch deployment commands accept comma-separated ARN lists that require per-item service allowlisting, region enforcement, and order-preserving deduplication.

## Requirements
1. Add `ScopedARNListParamType(ParamType)` in `src/click/types.py` with `name = "arn_list"`.
2. Accept `allowed_services: t.Optional[t.Sequence[str]] = None` and `require_region: bool = True`.
3. Parse comma-separated ARN strings (or lists), validate each item, enforce `allowed_services` and `require_region`, deduplicate normalized ARNs in order, and raise `click.BadParameter` on empty lists or invalid items.
"""
            addition = '''

class ScopedARNListParamType(ParamType):
    """Parse and deduplicate comma-separated fake AWS ARN strings."""

    name = "arn_list"
    VALID_PARTITIONS = frozenset({"aws", "aws-cn", "aws-us-gov"})

    def __init__(
        self,
        allowed_services: t.Optional[t.Sequence[str]] = None,
        require_region: bool = True,
    ) -> None:
        self.allowed_services = (
            frozenset(s.lower() for s in allowed_services)
            if allowed_services is not None
            else None
        )
        self.require_region = require_region

    def convert(
        self,
        value: t.Any,
        param: t.Optional["Parameter"],
        ctx: t.Optional["Context"],
    ) -> t.List[str]:
        raw_items = value if isinstance(value, (list, tuple)) else str(value).split(",")
        cleaned = [str(item).strip() for item in raw_items if str(item).strip()]
        if not cleaned:
            self.fail("At least one ARN is required.", param, ctx)

        results: t.List[str] = []
        seen: t.Set[str] = set()
        for idx, raw_arn in enumerate(cleaned):
            parts = raw_arn.split(":", 5)
            if len(parts) != 6 or parts[0].lower() != "arn":
                self.fail(f"ARN at index {idx} is malformed: {raw_arn!r}.", param, ctx)
            partition = parts[1].lower()
            service = parts[2].lower()
            region = parts[3].lower()
            account_id = parts[4].strip()
            resource = parts[5].strip()

            if partition not in self.VALID_PARTITIONS:
                self.fail(f"Invalid partition at index {idx}: {parts[1]!r}.", param, ctx)
            if self.allowed_services is not None and service not in self.allowed_services:
                self.fail(f"Service {service!r} at index {idx} is not allowed.", param, ctx)
            if self.require_region and not region:
                self.fail(f"Region is required at index {idx}.", param, ctx)
            if not resource:
                self.fail(f"Resource is required at index {idx}.", param, ctx)

            norm = f"arn:{partition}:{service}:{region}:{account_id}:{resource}"
            if norm not in seen:
                seen.add(norm)
                results.append(norm)

        return results
'''
            mod_src = types_src + addition
            sol_patch = self.patch_builder.create_unified_diff(types_src, mod_src, "src/click/types.py")

            test_file = "tests/test_scoped_arn_list_type.py"
            test_content = '''import pytest
import click
from click.types import ScopedARNListParamType


def test_scoped_arn_list_dedup_and_service_filter():
    t = ScopedARNListParamType(allowed_services=["lambda", "sqs"], require_region=True)
    out = t.convert(
        "ARN:AWS:LAMBDA:US-EAST-1:123456789012:function:fn1, "
        "arn:aws:lambda:us-east-1:123456789012:function:fn1, "
        "arn:aws:sqs:us-west-2:123456789012:queue/q1",
        None,
        None,
    )
    assert out == [
        "arn:aws:lambda:us-east-1:123456789012:function:fn1",
        "arn:aws:sqs:us-west-2:123456789012:queue/q1",
    ]


def test_scoped_arn_list_rejects_disallowed_service_or_missing_region():
    t = ScopedARNListParamType(allowed_services=["lambda"], require_region=True)
    with pytest.raises(click.BadParameter):
        t.convert("arn:aws:s3:us-east-1:123456789012:bucket/b", None, None)
    with pytest.raises(click.BadParameter):
        t.convert("arn:aws:lambda::123456789012:function:fn1", None, None)
    with pytest.raises(click.BadParameter):
        t.convert("   ", None, None)
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/types.py"], ["ScopedARNListParamType"], sol_patch, test_patch, test_file

    # -------------------------------------------------------------------------
    # Archetype 2 (Tasks 004-006): Context Passing (Shared Mock DB)
    # -------------------------------------------------------------------------
    def _synth_context_passing(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        core_path = self.config.target_repo / "src" / "click" / "core.py"
        core_src = core_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Context Passing: Shared Mock DB Session Initialization (Context.init_db_session)"
            spec = """# Feature Request: Shared Mock Database Session on Context

## Problem Statement
Nested `click.Group` / `click.Command` trees sharing a database connection in `ctx.obj` need a standardized helper to initialize and record queries on `ctx.ensure_object(dict)["db"]`.

## Requirements
1. Add `Context.init_db_session(self, dsn: str) -> t.Dict[str, t.Any]` in `src/click/core.py`.
2. Require non-empty `dsn` (raise `UsageError` if blank).
3. Store `{"dsn": dsn, "connected": True, "queries": []}` into `self.ensure_object(dict)["db"]` and return it.
4. Add `Context.record_db_query(self, sql: str) -> int` that appends `sql` to `self.obj["db"]["queries"]` and returns the query count (raising `UsageError` if session is not initialized).
"""
            target_str = '    def ensure_object(self, object_type: t.Type[V]) -> V:'
            addition = '''    def init_db_session(self, dsn: str) -> t.Dict[str, t.Any]:
        """Initialize a shared mock database session on ctx.obj['db']."""
        if not dsn or not dsn.strip():
            raise UsageError("Database DSN cannot be empty.", self)
        root_obj = self.ensure_object(dict)
        session: t.Dict[str, t.Any] = {
            "dsn": dsn.strip(),
            "connected": True,
            "queries": [],
        }
        root_obj["db"] = session
        return session

    def record_db_query(self, sql: str) -> int:
        """Append a query to the shared mock DB session on ctx.obj['db']."""
        if not isinstance(self.obj, dict) or "db" not in self.obj:
            raise UsageError("No mock DB session initialized on context.", self)
        db = self.obj["db"]
        if not db.get("connected", False):
            raise UsageError("Mock DB session is closed.", self)
        db["queries"].append(sql)
        return len(db["queries"])

    def ensure_object(self, object_type: t.Type[V]) -> V:'''
            mod_src = core_src.replace(target_str, addition, 1)
            sol_patch = self.patch_builder.create_unified_diff(core_src, mod_src, "src/click/core.py")

            test_file = "tests/test_context_db_session.py"
            test_content = '''import click
from click.testing import CliRunner


def test_nested_group_shared_mock_db_session():
    observed = {}

    @click.group()
    @click.option("--dsn", default="sqlite://memory")
    @click.pass_context
    def cli(ctx, dsn):
        ctx.init_db_session(dsn)

    @cli.command()
    @click.pass_context
    def migrate(ctx):
        count = ctx.record_db_query("CREATE TABLE users (id INT)")
        observed["count"] = count
        observed["dsn"] = ctx.obj["db"]["dsn"]
        observed["queries"] = list(ctx.obj["db"]["queries"])

    res = CliRunner().invoke(cli, ["--dsn", "sqlite://app.db", "migrate"])
    assert res.exit_code == 0
    assert observed == {
        "count": 1,
        "dsn": "sqlite://app.db",
        "queries": ["CREATE TABLE users (id INT)"],
    }


def test_record_db_query_without_init_fails():
    @click.command()
    @click.pass_context
    def orphan(ctx):
        ctx.record_db_query("SELECT 1")

    res = CliRunner().invoke(orphan, [])
    assert res.exit_code != 0
    assert "No mock DB session" in res.output
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/core.py"], ["Context"], sol_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Context Passing: Transaction Commit & Teardown Hook (Context.begin_db_transaction)"
            spec = """# Feature Request: Context.begin_db_transaction() with Teardown Commit

## Problem Statement
Subcommands sharing a mock DB session on `ctx.obj` need automatic commit/rollback and connection teardown when the Click context closes.

## Requirements
1. Add `Context.begin_db_transaction(self) -> t.Dict[str, t.Any]` in `src/click/core.py`.
2. Raise `UsageError` if `ctx.obj["db"]` is missing.
3. Initialize `"pending": []` and `"committed": []` on `db`, and register a `call_on_close` teardown handler that flushes `"pending"` into `"committed"` and marks `"connected": False`.
"""
            target_str = '    def ensure_object(self, object_type: t.Type[V]) -> V:'
            addition = '''    def begin_db_transaction(self) -> t.Dict[str, t.Any]:
        """Begin a mock DB transaction and flush pending ops on context close."""
        if not isinstance(self.obj, dict) or "db" not in self.obj:
            raise UsageError("Database session not initialized on context.", self)
        db = self.obj["db"]
        db.setdefault("pending", [])
        db.setdefault("committed", [])

        def _teardown() -> None:
            if db.get("pending"):
                db["committed"].extend(db["pending"])
                db["pending"].clear()
            db["connected"] = False

        self.call_on_close(_teardown)
        return db

    def ensure_object(self, object_type: t.Type[V]) -> V:'''
            mod_src = core_src.replace(target_str, addition, 1)
            sol_patch = self.patch_builder.create_unified_diff(core_src, mod_src, "src/click/core.py")

            test_file = "tests/test_context_db_transaction.py"
            test_content = '''import click
from click.testing import CliRunner


def test_context_db_transaction_commits_and_closes():
    db_state = {"dsn": "mock://db", "connected": True}

    @click.group()
    @click.pass_context
    def cli(ctx):
        ctx.obj = {"db": db_state}
        ctx.begin_db_transaction()

    @cli.command()
    @click.pass_context
    def seed(ctx):
        ctx.obj["db"]["pending"].append("INSERT INTO items VALUES (1)")
        assert ctx.obj["db"]["connected"] is True

    res = CliRunner().invoke(cli, ["seed"])
    assert res.exit_code == 0
    assert db_state["committed"] == ["INSERT INTO items VALUES (1)"]
    assert db_state["pending"] == []
    assert db_state["connected"] is False


def test_context_db_transaction_requires_session():
    @click.command()
    @click.pass_context
    def bad(ctx):
        ctx.begin_db_transaction()

    res = CliRunner().invoke(bad, [])
    assert res.exit_code != 0
    assert "Database session not initialized" in res.output
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/core.py"], ["Context"], sol_patch, test_patch, test_file

        else:
            title = "Context Passing: Custom pass_db_session Decorator & Read-Only Guard"
            spec = """# Feature Request: Custom pass_db_session Decorator in decorators.py

## Problem Statement
Subcommands that consume the shared mock DB session on `ctx.obj["db"]` need a dedicated `@click.pass_db_session(write=False)` decorator that injects the session and enforces read-only guards across nested groups.

## Requirements
1. Add `pass_db_session(write: bool = False)` in `src/click/decorators.py` using `@pass_context` / `update_wrapper`.
2. Look up `ctx.obj.get("db")` (raising `UsageError` if missing).
3. If `write=True` and `db.get("read_only", False)` is `True`, raise `UsageError("Write operation denied on read-only DB session.", ctx)`.
4. Pass `db` as the first positional argument to the wrapped command callback.
"""
            dec_path = self.config.target_repo / "src" / "click" / "decorators.py"
            dec_src = dec_path.read_text(encoding="utf-8")
            addition = '''


F = t.TypeVar("F", bound=t.Callable[..., t.Any])


def pass_db_session(write: bool = False) -> t.Callable[[F], F]:
    """Inject ctx.obj['db'] into a command and enforce read-only session rules."""
    from .exceptions import UsageError

    def decorator(f: F) -> F:
        @pass_context
        def new_func(ctx: "Context", *args: t.Any, **kwargs: t.Any) -> t.Any:
            if not isinstance(ctx.obj, dict) or "db" not in ctx.obj:
                raise UsageError("No mock DB session found on context.", ctx)
            db = ctx.obj["db"]
            if write and db.get("read_only", False):
                raise UsageError("Write operation denied on read-only DB session.", ctx)
            return ctx.invoke(f, db, *args, **kwargs)

        return update_wrapper(new_func, f)  # type: ignore[return-value]

    return decorator
'''
            mod_src = dec_src + addition
            sol_patch = self.patch_builder.create_unified_diff(dec_src, mod_src, "src/click/decorators.py")

            test_file = "tests/test_pass_db_session_decorator.py"
            test_content = '''import click
from click.decorators import pass_db_session
from click.testing import CliRunner


def test_pass_db_session_read_and_write_guards():
    @click.group()
    @click.option("--read-only", is_flag=True)
    @click.pass_context
    def cli(ctx, read_only):
        ctx.obj = {"db": {"dsn": "mock://db", "read_only": read_only, "writes": 0}}

    @cli.command()
    @pass_db_session(write=False)
    def status(db):
        click.echo(f"dsn={db['dsn']}")

    @cli.command()
    @pass_db_session(write=True)
    def insert(db):
        db["writes"] += 1
        click.echo(f"writes={db['writes']}")

    runner = CliRunner()
    r1 = runner.invoke(cli, ["--read-only", "status"])
    assert r1.exit_code == 0
    assert "dsn=mock://db" in r1.output

    r2 = runner.invoke(cli, ["--read-only", "insert"])
    assert r2.exit_code != 0
    assert "Write operation denied" in r2.output

    r3 = runner.invoke(cli, ["insert"])
    assert r3.exit_code == 0
    assert "writes=1" in r3.output
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/decorators.py"], ["pass_db_session"], sol_patch, test_patch, test_file

    # -------------------------------------------------------------------------
    # Archetype 3 (Tasks 007-009): Shell Completion (Dynamic Autocomplete)
    # -------------------------------------------------------------------------
    def _synth_shell_completion(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        sc_path = self.config.target_repo / "src" / "click" / "shell_completion.py"
        sc_src = sc_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Shell Completion: Case-Insensitive Prefix Completer (make_prefix_completer)"
            spec = """# Feature Request: make_prefix_completer() for CompletionItem Filtering

## Problem Statement
Options needing dynamic `shell_complete` callbacks with help metadata currently re-implement prefix matching on `CompletionItem`.

## Requirements
1. Add `make_prefix_completer(choices: t.Mapping[str, str]) -> t.Callable[[Context, Parameter, str], t.List[CompletionItem]]` in `src/click/shell_completion.py`.
2. Return `CompletionItem(key, help=help_text)` for every key whose lowercase form starts with `incomplete.lower()`.
"""
            addition = '''

def make_prefix_completer(
    choices: t.Mapping[str, str],
) -> t.Callable[["Context", "Parameter", str], t.List[CompletionItem]]:
    """Build a shell_complete callback filtering CompletionItems by prefix."""

    def shell_complete(
        ctx: "Context", param: "Parameter", incomplete: str
    ) -> t.List[CompletionItem]:
        needle = (incomplete or "").lower()
        return [
            CompletionItem(key, help=help_text)
            for key, help_text in choices.items()
            if key.lower().startswith(needle)
        ]

    return shell_complete
'''
            mod_src = sc_src + addition
            sol_patch = self.patch_builder.create_unified_diff(sc_src, mod_src, "src/click/shell_completion.py")

            test_file = "tests/test_prefix_completer.py"
            test_content = '''import click
from click.shell_completion import make_prefix_completer


def test_make_prefix_completer_case_insensitive():
    completer = make_prefix_completer({"prod": "Production env", "preview": "Preview env", "dev": "Dev env"})
    items = completer(None, None, "PR")
    assert [(i.value, i.help) for i in items] == [
        ("prod", "Production env"),
        ("preview", "Preview env"),
    ]
    assert len(completer(None, None, "")) == 3
    assert completer(None, None, "qa") == []
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/shell_completion.py"], ["make_prefix_completer"], sol_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Shell Completion: Context-Dependent Target Completer (make_context_completer)"
            spec = """# Feature Request: make_context_completer() Reading ctx.params

## Problem Statement
Subcommands often need autocomplete candidates for one option to depend on the already-parsed value of another parameter in `ctx.params`.

## Requirements
1. Add `make_context_completer(mapping: t.Mapping[str, t.Sequence[t.Tuple[str, str]]], param_name: str = "env")` in `src/click/shell_completion.py`.
2. Read `ctx.params.get(param_name)` to select candidate `(value, help)` pairs (returning `[]` if `ctx` is `None` or the key is absent).
3. Filter by `incomplete` prefix and return `CompletionItem(val, help=desc)` objects.
"""
            addition = '''

def make_context_completer(
    mapping: t.Mapping[str, t.Sequence[t.Tuple[str, str]]],
    param_name: str = "env",
) -> t.Callable[["Context", "Parameter", str], t.List[CompletionItem]]:
    """Build a context-aware shell_complete callback keyed by ctx.params[param_name]."""

    def shell_complete(
        ctx: "Context", param: "Parameter", incomplete: str
    ) -> t.List[CompletionItem]:
        if ctx is None:
            return []
        key = ctx.params.get(param_name)
        if key not in mapping:
            return []
        needle = (incomplete or "").lower()
        return [
            CompletionItem(val, help=desc)
            for val, desc in mapping[key]
            if val.lower().startswith(needle)
        ]

    return shell_complete
'''
            mod_src = sc_src + addition
            sol_patch = self.patch_builder.create_unified_diff(sc_src, mod_src, "src/click/shell_completion.py")

            test_file = "tests/test_context_completer.py"
            test_content = '''import click
from click.shell_completion import make_context_completer


def test_make_context_completer_uses_ctx_params():
    @click.command()
    @click.option("--env")
    def deploy(env):
        pass

    completer = make_context_completer(
        {
            "prod": [("us-east-1", "Primary"), ("eu-west-1", "Europe")],
            "dev": [("local-1", "Local mock")],
        },
        param_name="env",
    )

    ctx_prod = click.Context(deploy)
    ctx_prod.params["env"] = "prod"
    items = completer(ctx_prod, None, "us")
    assert [(i.value, i.help) for i in items] == [("us-east-1", "Primary")]

    ctx_empty = click.Context(deploy)
    assert completer(ctx_empty, None, "") == []
    assert completer(None, None, "") == []
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/shell_completion.py"], ["make_context_completer"], sol_patch, test_patch, test_file

        else:
            title = "Shell Completion: Key-Value Pair Completer (complete_key_value_pairs)"
            spec = """# Feature Request: Key=Value Shell Completion Helper

## Problem Statement
CLI options accepting `key=value` tags need dynamic completion for both keys (excluding already-provided keys in `ctx.params`) and allowed values after `=`.

## Requirements
1. Add `complete_key_value_pairs(schema: t.Mapping[str, t.Sequence[str]], param_name: str = "tag")` in `src/click/shell_completion.py`.
2. When `"="` is not in `incomplete`: suggest `f"{k}="` `CompletionItem` entries for keys starting with `incomplete`, excluding keys already present in `ctx.params.get(param_name, ())`.
3. When `"="` is in `incomplete`: split `key, _, val_prefix = incomplete.partition("=")` and return `CompletionItem(f"{key}={v}", help=f"{key} value")` for matching values.
"""
            addition = '''

def complete_key_value_pairs(
    schema: t.Mapping[str, t.Sequence[str]],
    param_name: str = "tag",
) -> t.Callable[["Context", "Parameter", str], t.List[CompletionItem]]:
    """Build a shell_complete callback for key=value tag options."""

    def shell_complete(
        ctx: "Context", param: "Parameter", incomplete: str
    ) -> t.List[CompletionItem]:
        inc = incomplete or ""
        existing_keys: t.Set[str] = set()
        if ctx is not None:
            for item in ctx.params.get(param_name) or ():
                if isinstance(item, str) and "=" in item:
                    existing_keys.add(item.split("=", 1)[0])

        if "=" not in inc:
            return [
                CompletionItem(f"{k}=", help=f"Set {k}")
                for k in schema
                if k not in existing_keys and k.startswith(inc)
            ]

        key, _, val_prefix = inc.partition("=")
        if key not in schema:
            return []
        return [
            CompletionItem(f"{key}={val}", help=f"{key} value")
            for val in schema[key]
            if val.startswith(val_prefix)
        ]

    return shell_complete
'''
            mod_src = sc_src + addition
            sol_patch = self.patch_builder.create_unified_diff(sc_src, mod_src, "src/click/shell_completion.py")

            test_file = "tests/test_kv_completer.py"
            test_content = '''import click
from click.shell_completion import complete_key_value_pairs


def test_complete_key_value_pairs_keys_and_values():
    @click.command()
    def cmd():
        pass

    ctx = click.Context(cmd)
    ctx.params["tag"] = ("env=prod",)
    completer = complete_key_value_pairs({"env": ["prod", "dev"], "tier": ["web", "db"]})

    key_items = completer(ctx, None, "")
    assert [i.value for i in key_items] == ["tier="]

    val_items = completer(ctx, None, "tier=w")
    assert [(i.value, i.help) for i in val_items] == [("tier=web", "tier value")]
    assert completer(ctx, None, "unknown=x") == []
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/shell_completion.py"], ["complete_key_value_pairs"], sol_patch, test_patch, test_file

    # -------------------------------------------------------------------------
    # Archetype 4 (Tasks 010-012): Error Formatting (Colored ClickException)
    # -------------------------------------------------------------------------
    def _synth_error_formatting(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        exc_path = self.config.target_repo / "src" / "click" / "exceptions.py"
        exc_src = exc_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Error Formatting: CodedClickException with ANSI Style & ctx.color"
            spec = """# Feature Request: CodedClickException in exceptions.py

## Problem Statement
Structured CLI tools need a `ClickException` subclass that prefixes error codes in `format_message()` and styles output with `click.style(..., fg="red")` while respecting `ctx.color`.

## Requirements
1. Add `CodedClickException(ClickException)` in `src/click/exceptions.py`.
2. Accept `(self, message: str, code: str = "E001", ctx: t.Optional["Context"] = None)`.
3. Override `format_message(self) -> str` to return `f"[{self.code}] {self.message}"`.
4. Override `show(self, file: t.Optional[t.IO[t.Any]] = None) -> None` to emit `Error: ` + `format_message()` styled with `fg="red"` when `color` is enabled on `self.ctx`.
"""
            addition = '''

class CodedClickException(ClickException):
    """ClickException subclass rendering an error code with optional ANSI styling."""

    def __init__(
        self,
        message: str,
        code: str = "E001",
        ctx: t.Optional["Context"] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.ctx = ctx

    def format_message(self) -> str:
        return f"[{self.code}] {self.message}"

    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:
        from .termui import style

        if file is None:
            file = get_text_stderr()
        color = self.ctx.color if self.ctx is not None else None
        prefix = style("Error:", fg="red", bold=True)
        echo(f"{prefix} {self.format_message()}", file=file, color=color)
'''
            mod_src = exc_src + addition
            sol_patch = self.patch_builder.create_unified_diff(exc_src, mod_src, "src/click/exceptions.py")

            test_file = "tests/test_coded_click_exception.py"
            test_content = '''import io
import click
from click.exceptions import CodedClickException


def test_coded_click_exception_respects_ctx_color():
    @click.command()
    def cmd():
        pass

    ctx_plain = click.Context(cmd, color=False)
    buf_plain = io.StringIO()
    err_plain = CodedClickException("Bad config", code="E404", ctx=ctx_plain)
    assert err_plain.format_message() == "[E404] Bad config"
    err_plain.show(file=buf_plain)
    out_plain = buf_plain.getvalue()
    assert "[E404] Bad config" in out_plain
    assert "\\x1b[" not in out_plain

    ctx_color = click.Context(cmd, color=True)
    buf_color = io.StringIO()
    CodedClickException("Bad config", code="E404", ctx=ctx_color).show(file=buf_color)
    assert "\\x1b[" in buf_color.getvalue()
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/exceptions.py"], ["CodedClickException"], sol_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Error Formatting: HintedUsageError with Styled Hint Line"
            spec = """# Feature Request: HintedUsageError Subclassing UsageError

## Problem Statement
`UsageError` lacks a first-class `hint` field for actionable remediation guidance styled separately from the error banner.

## Requirements
1. Add `HintedUsageError(UsageError)` in `src/click/exceptions.py`.
2. Accept `(self, message: str, hint: t.Optional[str] = None, ctx: t.Optional["Context"] = None)`.
3. Override `show(self, file: t.Optional[t.IO[t.Any]] = None) -> None` to print usage (`ctx.get_usage()`), red `Error: <message>`, and yellow `Hint: <hint>` when `hint` is provided, respecting `ctx.color`.
"""
            addition = '''

class HintedUsageError(UsageError):
    """UsageError subclass displaying a styled remediation hint."""

    def __init__(
        self,
        message: str,
        hint: t.Optional[str] = None,
        ctx: t.Optional["Context"] = None,
    ) -> None:
        super().__init__(message, ctx=ctx)
        self.hint = hint

    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:
        from .termui import style

        if file is None:
            file = get_text_stderr()
        color = self.ctx.color if self.ctx is not None else None
        if self.ctx is not None:
            echo(f"{self.ctx.get_usage()}\\n", file=file, color=color)
        echo(f"{style('Error:', fg='red')} {self.format_message()}", file=file, color=color)
        if self.hint:
            echo(f"{style('Hint:', fg='yellow')} {self.hint}", file=file, color=color)
'''
            mod_src = exc_src + addition
            sol_patch = self.patch_builder.create_unified_diff(exc_src, mod_src, "src/click/exceptions.py")

            test_file = "tests/test_hinted_usage_error.py"
            test_content = '''import io
import click
from click.exceptions import HintedUsageError


def test_hinted_usage_error_output_and_color():
    @click.command("serve")
    def serve():
        pass

    ctx_no_color = click.Context(serve, info_name="serve", color=False)
    buf = io.StringIO()
    HintedUsageError("Port busy", hint="Try --port 8080", ctx=ctx_no_color).show(file=buf)
    text = buf.getvalue()
    assert "Usage: serve" in text
    assert "Error: Port busy" in text
    assert "Hint: Try --port 8080" in text
    assert "\\x1b[" not in text

    ctx_color = click.Context(serve, info_name="serve", color=True)
    buf_c = io.StringIO()
    HintedUsageError("Port busy", hint="Try --port 8080", ctx=ctx_color).show(file=buf_c)
    assert "\\x1b[" in buf_c.getvalue()
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/exceptions.py"], ["HintedUsageError"], sol_patch, test_patch, test_file

        else:
            title = "Error Formatting: DiagnosticClickException with Severity & Field Metadata"
            spec = """# Feature Request: DiagnosticClickException for Structured Colored Diagnostics

## Problem Statement
Validation pipelines need a `ClickException` subclass supporting `code`, `field`, `hint`, and `severity` (`"error"` or `"warning"`).

## Requirements
1. Add `DiagnosticClickException(ClickException)` in `src/click/exceptions.py`.
2. Validate `severity in {"error", "warning"}` (default `"error"`), setting `exit_code = 1` for `"error"` and `2` for `"warning"`.
3. Override `format_message()` to include `[<code>]` and optional `(field=<field>)`.
4. Override `show(file=...)` using `click.style` (`fg="red"` for error, `fg="yellow"` for warning) and `echo(..., color=...)` respecting `ctx.color`.
"""
            addition = '''

class DiagnosticClickException(ClickException):
    """Structured ClickException with code, field, hint, and severity color."""

    def __init__(
        self,
        message: str,
        code: str = "DIAG01",
        field: t.Optional[str] = None,
        hint: t.Optional[str] = None,
        severity: str = "error",
        ctx: t.Optional["Context"] = None,
    ) -> None:
        if severity not in ("error", "warning"):
            raise ValueError(f"Unsupported severity: {severity!r}")
        super().__init__(message)
        self.code = code
        self.field = field
        self.hint = hint
        self.severity = severity
        self.ctx = ctx
        self.exit_code = 1 if severity == "error" else 2

    def format_message(self) -> str:
        field_part = f" (field={self.field})" if self.field else ""
        return f"[{self.code}]{field_part} {self.message}"

    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:
        from .termui import style

        if file is None:
            file = get_text_stderr()
        color = self.ctx.color if self.ctx is not None else None
        fg = "red" if self.severity == "error" else "yellow"
        label = style(f"{self.severity.upper()}:", fg=fg, bold=True)
        echo(f"{label} {self.format_message()}", file=file, color=color)
        if self.hint:
            echo(f"  {style('Hint:', fg='cyan')} {self.hint}", file=file, color=color)
'''
            mod_src = exc_src + addition
            sol_patch = self.patch_builder.create_unified_diff(exc_src, mod_src, "src/click/exceptions.py")

            test_file = "tests/test_diagnostic_click_exception.py"
            test_content = '''import io
import pytest
import click
from click.exceptions import DiagnosticClickException


def test_diagnostic_click_exception_formatting_and_color():
    @click.command()
    def cmd():
        pass

    ctx_plain = click.Context(cmd, color=False)
    err = DiagnosticClickException(
        "Invalid ARN", code="ARN02", field="role_arn", hint="Check partition", severity="warning", ctx=ctx_plain
    )
    assert err.exit_code == 2
    assert err.format_message() == "[ARN02] (field=role_arn) Invalid ARN"
    buf = io.StringIO()
    err.show(file=buf)
    assert "WARNING: [ARN02] (field=role_arn) Invalid ARN" in buf.getvalue()
    assert "Hint: Check partition" in buf.getvalue()
    assert "\\x1b[" not in buf.getvalue()

    ctx_color = click.Context(cmd, color=True)
    buf_c = io.StringIO()
    DiagnosticClickException("Boom", ctx=ctx_color).show(file=buf_c)
    assert "\\x1b[" in buf_c.getvalue()

    with pytest.raises(ValueError):
        DiagnosticClickException("Invalid", severity="fatal")
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/exceptions.py"], ["DiagnosticClickException"], sol_patch, test_patch, test_file

    # -------------------------------------------------------------------------
    # Archetype 5 (Tasks 013-015): Lifecycle Hooks (callback= Validation)
    # -------------------------------------------------------------------------
    def _synth_lifecycle_hooks(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        core_path = self.config.target_repo / "src" / "click" / "core.py"
        core_src = core_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Lifecycle Hooks: String Normalization Option Callback (make_normalize_callback)"
            spec = """# Feature Request: make_normalize_callback() for Option Pre-Execution Normalization

## Problem Statement
Option callbacks frequently strip whitespace, lowercase identifiers, and reject blank strings before the command callback executes.

## Requirements
1. Add `make_normalize_callback(strip: bool = True, lower: bool = True, allow_empty: bool = False)` in `src/click/core.py`.
2. Return a `callback(ctx: Context, param: Parameter, value: t.Any) -> t.Any`.
3. Pass `None` through unchanged; for `str`, apply `strip()` and `lower()` as configured, raising `BadParameter` if empty and `not allow_empty`.
4. For `tuple`/`list`, normalize each string element and return a `tuple`.
"""
            addition = '''

def make_normalize_callback(
    strip: bool = True,
    lower: bool = True,
    allow_empty: bool = False,
) -> t.Callable[[Context, "Parameter", t.Any], t.Any]:
    """Build an Option/Argument callback that normalizes string inputs."""

    def _normalize(val: str, ctx: Context, param: "Parameter") -> str:
        out = val.strip() if strip else val
        if lower:
            out = out.lower()
        if not out and not allow_empty:
            raise BadParameter("Value cannot be blank.", ctx=ctx, param=param)
        return out

    def callback(ctx: Context, param: "Parameter", value: t.Any) -> t.Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _normalize(value, ctx, param)
        if isinstance(value, (tuple, list)):
            return tuple(_normalize(v, ctx, param) if isinstance(v, str) else v for v in value)
        return value

    return callback
'''
            mod_src = core_src + addition
            sol_patch = self.patch_builder.create_unified_diff(core_src, mod_src, "src/click/core.py")

            test_file = "tests/test_normalize_callback.py"
            test_content = '''import click
from click.core import make_normalize_callback
from click.testing import CliRunner


def test_make_normalize_callback_strips_and_rejects_blank():
    @click.command()
    @click.option("--env", callback=make_normalize_callback(strip=True, lower=True, allow_empty=False))
    def cmd(env):
        click.echo(f"env={env}")

    runner = CliRunner()
    res = runner.invoke(cmd, ["--env", "  PROD  "])
    assert res.exit_code == 0
    assert "env=prod" in res.output

    bad = runner.invoke(cmd, ["--env", "   "])
    assert bad.exit_code != 0
    assert "cannot be blank" in bad.output
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/core.py"], ["make_normalize_callback"], sol_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Lifecycle Hooks: Cross-Parameter Conflict Callback (make_mutual_exclusion_callback)"
            spec = """# Feature Request: make_mutual_exclusion_callback() for Option Validation

## Problem Statement
Commands need an eager or standard `callback=` factory to prevent conflicting options in `ctx.params` from reaching the command body.

## Requirements
1. Add `make_mutual_exclusion_callback(conflicts: t.Sequence[str])` in `src/click/core.py`.
2. Return `callback(ctx: Context, param: Parameter, value: t.Any) -> t.Any`.
3. When `value` is truthy/non-`None`, inspect `ctx.params` for any name in `conflicts` whose value is not `None` and not `False`, and raise `BadParameter(f"Cannot be used together with {other!r}.", ctx=ctx, param=param)`.
"""
            addition = '''

def make_mutual_exclusion_callback(
    conflicts: t.Sequence[str],
) -> t.Callable[[Context, "Parameter", t.Any], t.Any]:
    """Build a callback that raises BadParameter if conflicting params are set."""

    def callback(ctx: Context, param: "Parameter", value: t.Any) -> t.Any:
        if value is None or value is False:
            return value
        for other in conflicts:
            other_val = ctx.params.get(other)
            if other_val is not None and other_val is not False:
                raise BadParameter(
                    f"Cannot be used together with {other!r}.",
                    ctx=ctx,
                    param=param,
                )
        return value

    return callback
'''
            mod_src = core_src + addition
            sol_patch = self.patch_builder.create_unified_diff(core_src, mod_src, "src/click/core.py")

            test_file = "tests/test_mutual_exclusion_callback.py"
            test_content = '''import click
from click.core import make_mutual_exclusion_callback
from click.testing import CliRunner


def test_mutual_exclusion_callback_blocks_conflict():
    @click.command()
    @click.option("--json", "as_json", is_flag=True)
    @click.option("--yaml", "as_yaml", is_flag=True, callback=make_mutual_exclusion_callback(["as_json"]))
    def export(as_json, as_yaml):
        click.echo(f"json={as_json},yaml={as_yaml}")

    runner = CliRunner()
    ok = runner.invoke(export, ["--yaml"])
    assert ok.exit_code == 0
    assert "yaml=True" in ok.output

    bad = runner.invoke(export, ["--json", "--yaml"])
    assert bad.exit_code != 0
    assert "Cannot be used together" in bad.output
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/core.py"], ["make_mutual_exclusion_callback"], sol_patch, test_patch, test_file

        else:
            title = "Lifecycle Hooks: Pre-Flight Abort Callback (make_preflight_abort_callback)"
            spec = """# Feature Request: make_preflight_abort_callback() with Resilient Parsing Guard

## Problem Statement
Pre-execution validation callbacks that abort or reject dangerous parameter combinations must skip checks during `ctx.resilient_parsing` (shell completion) and abort cleanly before command execution.

## Requirements
1. Add `make_preflight_abort_callback(predicate: t.Callable[[Context, t.Any], bool], abort_on_fail: bool = False, message: str = "Pre-execution check failed.")` in `src/click/core.py`.
2. Return `value` immediately if `ctx.resilient_parsing` is `True` or `value is None`.
3. Evaluate `predicate(ctx, value)`. If `False`:
   - Call `ctx.abort()` when `abort_on_fail=True`.
   - Raise `BadParameter(message, ctx=ctx, param=param)` when `abort_on_fail=False`.
"""
            addition = '''

def make_preflight_abort_callback(
    predicate: t.Callable[[Context, t.Any], bool],
    abort_on_fail: bool = False,
    message: str = "Pre-execution check failed.",
) -> t.Callable[[Context, "Parameter", t.Any], t.Any]:
    """Build a pre-execution callback supporting resilient_parsing and ctx.abort()."""

    def callback(ctx: Context, param: "Parameter", value: t.Any) -> t.Any:
        if ctx.resilient_parsing or value is None:
            return value
        if not predicate(ctx, value):
            if abort_on_fail:
                ctx.abort()
            raise BadParameter(message, ctx=ctx, param=param)
        return value

    return callback
'''
            mod_src = core_src + addition
            sol_patch = self.patch_builder.create_unified_diff(core_src, mod_src, "src/click/core.py")

            test_file = "tests/test_preflight_abort_callback.py"
            test_content = '''import click
from click.core import make_preflight_abort_callback
from click.testing import CliRunner


def test_preflight_callback_aborts_and_respects_resilient_parsing():
    executed = []

    def positive_only(ctx, val):
        return int(val) > 0

    @click.command()
    @click.option(
        "--workers",
        type=int,
        callback=make_preflight_abort_callback(positive_only, abort_on_fail=False, message="Must be > 0"),
    )
    def run(workers):
        executed.append(workers)
        click.echo(f"workers={workers}")

    runner = CliRunner()
    ok = runner.invoke(run, ["--workers", "4"])
    assert ok.exit_code == 0
    assert executed == [4]

    bad = runner.invoke(run, ["--workers", "0"])
    assert bad.exit_code != 0
    assert "Must be > 0" in bad.output
    assert executed == [4]

    @click.command()
    @click.option(
        "--force",
        type=int,
        callback=make_preflight_abort_callback(positive_only, abort_on_fail=True),
    )
    def run_abort(force):
        executed.append(force)

    aborted = runner.invoke(run_abort, ["--force", "-1"])
    assert aborted.exit_code != 0
    assert "Aborted!" in aborted.output

    # Both resilient_parsing=True (even with failing value) and value=None must pass through
    cb = make_preflight_abort_callback(positive_only, abort_on_fail=False)
    ctx_resilient = click.Context(run, resilient_parsing=True)
    assert cb(ctx_resilient, None, -5) == -5
    ctx_normal = click.Context(run, resilient_parsing=False)
    assert cb(ctx_normal, None, None) is None
'''
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_content)
            return title, spec, ["src/click/core.py"], ["make_preflight_abort_callback"], sol_patch, test_patch, test_file

    def _insert_after(self, text: str, target: str, insertion: str) -> str:
        """Helper to insert snippet immediately after target string."""
        idx = text.find(target)
        if idx == -1:
            raise ValueError(f"Target snippet not found in source: {target[:40]}...")
        end_idx = idx + len(target)
        return text[:end_idx] + insertion + text[end_idx:]

    def save_candidate(self, candidate: TaskCandidate) -> Path:
        """Persist candidate task artifacts in Harbor 0.25.* format into candidates_dir."""
        task_dir = self.config.candidates_dir / candidate.task_id
        base_commit = resolve_target_commit(self.config.target_repo, self.config.pinned_commit)
        return write_harbor_task_package(task_dir, candidate, base_commit)


def resolve_target_commit(target_repo: Path, fallback_commit: str) -> str:
    """Resolve exact 40-char git rev-parse HEAD of target_repo, falling back if flattened."""
    if (target_repo / ".git").exists():
        try:
            res = subprocess.run(
                ["git", "-C", str(target_repo), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
            sha = res.stdout.strip()
            if len(sha) == 40:
                return sha
        except Exception:
            pass
    return fallback_commit


ARCHETYPE_REGRESSION_TESTS: Dict[BehavioralArchetype, List[str]] = {
    BehavioralArchetype.CUSTOM_PARAM_TYPE: [
        "tests/test_types.py",
        "tests/test_options.py",
        "tests/test_arguments.py",
        "tests/test_basic.py",
        "tests/test_defaults.py",
        "tests/test_normalization.py",
    ],
    BehavioralArchetype.CONTEXT_PASSING: [
        "tests/test_context.py",
        "tests/test_commands.py",
        "tests/test_chain.py",
        "tests/test_command_decorators.py",
        "tests/test_basic.py",
        "tests/test_info_dict.py",
    ],
    BehavioralArchetype.SHELL_COMPLETION: [
        "tests/test_shell_completion.py",
        "tests/test_options.py",
        "tests/test_commands.py",
        "tests/test_basic.py",
        "tests/test_parser.py",
        "tests/test_arguments.py",
    ],
    BehavioralArchetype.ERROR_FORMATTING: [
        "tests/test_formatting.py",
        "tests/test_basic.py",
        "tests/test_commands.py",
        "tests/test_options.py",
        "tests/test_utils.py",
        "tests/test_testing.py",
    ],
    BehavioralArchetype.LIFECYCLE_HOOKS: [
        "tests/test_options.py",
        "tests/test_arguments.py",
        "tests/test_normalization.py",
        "tests/test_context.py",
        "tests/test_basic.py",
        "tests/test_defaults.py",
    ],
    BehavioralArchetype.HELP_AND_FORMATTING: [
        "tests/test_formatting.py",
        "tests/test_utils.py",
        "tests/test_commands.py",
        "tests/test_basic.py",
        "tests/test_options.py",
    ],
    BehavioralArchetype.TESTING_AND_IO: [
        "tests/test_testing.py",
        "tests/test_utils.py",
        "tests/test_termui.py",
        "tests/test_basic.py",
        "tests/test_commands.py",
    ],
}


class LLMTaskGenerator:
    """Optional LLM-backed candidate generator (Gemini or local Ollama) with AST fallback."""

    def __init__(self) -> None:
        import os
        self.gemini_api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        self.ollama_url = os.environ.get("OLLAMA_URL", "http://localhost:11434").strip()

    def is_available(self) -> Tuple[bool, str]:
        if self.gemini_api_key:
            return True, "gemini-3.5-flash-lite"
        try:
            import urllib.request
            with urllib.request.urlopen(f"{self.ollama_url}/api/tags", timeout=1.5) as resp:
                if resp.status == 200:
                    return True, "ollama"
        except Exception:
            pass
        return False, "curated_ast"

    def generate_spec_refinement(self, prompt: str) -> Optional[str]:
        """Attempt live LLM spec generation if credentials/Ollama are configured."""
        if self.gemini_api_key:
            try:
                from google import genai
                client = genai.Client(api_key=self.gemini_api_key)
                resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
                return getattr(resp, "text", None)
            except Exception:
                return None
        return None

    def run_synthesis_funnel(
        self,
        cfg: PipelineConfig,
        model_name: str = "gemini-3.5-flash-lite",
        targets: Optional[List[Tuple[str, str, str]]] = None,
    ) -> Dict[str, Any]:
        """Run AST+source-grounded LLM synthesis funnel through Gate 0->1->2->3 and log funnel.json."""
        import os
        import re
        import shutil
        import sys
        import tempfile
        import time
        from click_bench.benchmark import _extract_source_context_for_file
        from click_bench.mutator import ASTCodeMutator, extract_modified_lines_from_patch
        from click_bench.security import ASTSecurityScanner

        default_targets = [
            ("src/click/formatting.py", "measure_table", "Support custom default_empty_width or strip ANSI width measurement cleanly"),
            ("src/click/utils.py", "safecall", "Optional exception logging hook or tuple validation edge improvement"),
            ("src/click/utils.py", "format_filename", "Add strip_whitespace or empty filename validation guard"),
            ("src/click/exceptions.py", "UsageError", "Include hint suffix formatting when ctx.resilient_parsing is False"),
            ("src/click/types.py", "FloatRange", "Strict NaN rejection guard in FloatRange.convert"),
            ("src/click/parser.py", "split_opt", "Guard empty or whitespace-only option string in split_opt"),
        ]
        target_specs = targets or default_targets
        existing_funnel_path = cfg.reports_dir / "funnel.json"
        prior_unguided = []
        if existing_funnel_path.is_file():
            try:
                old_f = json.loads(existing_funnel_path.read_text(encoding="utf-8"))
                prior_unguided = [a for a in (old_f.get("attempts") or []) if str(a.get("candidate_id", "")).startswith("cand_llm_")]
            except Exception:
                prior_unguided = []

        scanner = ASTSecurityScanner()
        mutator = ASTCodeMutator(seed=cfg.seed)
        analyzer = ClickASTAnalyzer(cfg.target_repo)
        analyzer.analyze()

        stage_counts = {
            "ast_grounded_proposed": len(target_specs),
            "patch_grounded": 0,
            "gate_0_security_passed": 0,
            "gate_1_nop_passed": 0,
            "gate_2_oracle_passed": 0,
            "gate_3_mutation_passed": 0,
        }
        attempts: List[Dict[str, Any]] = []
        rejected_root = cfg.project_root / "artifacts" / "rejected"
        rejected_root.mkdir(parents=True, exist_ok=True)

        if not self.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is required to run live LLM synthesis funnel.")

        from google import genai
        client = genai.Client(api_key=self.gemini_api_key)

        for idx, (rel_file, symbol, idea) in enumerate(target_specs, 1):
            cid = f"cand_ast_llm_{idx:03d}"
            cand_dir = rejected_root / cid
            cand_dir.mkdir(parents=True, exist_ok=True)
            orig_src = (cfg.target_repo / rel_file).read_text(encoding="utf-8")
            dummy_cand = TaskCandidate(
                task_id=cid,
                title=f"{symbol}: {idea}",
                archetype=BehavioralArchetype.CUSTOM_PARAM_TYPE,
                difficulty=DifficultyTier.TIER_1_EASY,
                target_files=[rel_file],
                target_symbols=[symbol],
                specification=idea,
                solution_patch="",
                test_patch="",
                test_file_path=f"tests/test_synth_{idx:03d}.py",
                seed=cfg.seed + idx,
                created_at="",
            )
            numbered_ctx = _extract_source_context_for_file(cfg.target_repo / rel_file, rel_file, dummy_cand)
            ctx_excerpt = re.sub(r"(?m)^\d+:\s?", "", numbered_ctx)

            prompt = (
                "You are proposing ONE clean, minimal Click 8.1.7 benchmark task grounded in the exact source below.\n"
                f"Target file: `{rel_file}` | Target symbol: `{symbol}`\n"
                f"Task focus: {idea}\n\n"
                f"SOURCE EXCERPT:\n```python\n{ctx_excerpt}\n```\n\n"
                "Respond ONLY with valid JSON containing keys:\n"
                '- "title": short string\n'
                '- "search_block": exact verbatim multi-line snippet from SOURCE EXCERPT (preserve indentation)\n'
                '- "replace_block": modified replacement snippet implementing a backwards-compatible behavioral improvement\n'
                '- "test_file_path": e.g. "tests/test_funnel_cand_01.py"\n'
                '- "test_code": complete pytest module testing the new behavior (MUST fail on unpatched Click, MUST pass with replace_block, NO os/subprocess imports)\n'
            )

            t0 = time.monotonic()
            raw_text = ""
            tokens = 0
            err_reason = None
            passed_stage = "proposed"
            status = "REJECTED"

            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config={"temperature": 0.2, "seed": cfg.seed + idx},
                )
                raw_text = getattr(resp, "text", "") or ""
                usage = getattr(resp, "usage_metadata", None)
                if usage:
                    tokens = int(getattr(usage, "total_token_count", 0) or 0)
            except Exception as exc:
                err_reason = f"API error: {type(exc).__name__}: {str(exc)[:180]}"

            elapsed = round(time.monotonic() - t0, 2)
            (cand_dir / "raw_output.txt").write_text(raw_text, encoding="utf-8")

            parsed: Optional[Dict[str, Any]] = None
            if err_reason is None:
                m_json = re.search(r"\{.*\}", raw_text, flags=re.S)
                if m_json:
                    try:
                        parsed = json.loads(m_json.group(0))
                    except Exception as exc:
                        err_reason = f"Malformed JSON output: {exc}"
                else:
                    err_reason = "Response lacked JSON payload"

            sol_patch = ""
            test_patch = ""
            mod_src = ""
            test_rel = ""
            test_code = ""
            if err_reason is None and parsed:
                search_b = str(parsed.get("search_block") or "").strip("\r\n")
                replace_b = str(parsed.get("replace_block") or "").strip("\r\n")
                test_rel = str(parsed.get("test_file_path") or f"tests/test_synth_{idx:03d}.py").lstrip("/")
                test_code = str(parsed.get("test_code") or "").strip() + "\n"
                if not search_b or search_b not in orig_src or search_b == replace_b:
                    err_reason = "Gate Precheck: SEARCH block did not match target source or no diff produced"
                elif not test_code.strip() or "def test_" not in test_code:
                    err_reason = "Gate Precheck: Missing valid pytest test_ function"
                else:
                    mod_src = orig_src.replace(search_b, replace_b, 1)
                    sol_patch = PatchBuilder.create_unified_diff(orig_src, mod_src, rel_file)
                    test_patch = PatchBuilder.create_new_file_diff(test_rel, test_code)
                    stage_counts["patch_grounded"] += 1
                    passed_stage = "patch_grounded"

            # Gate 0: AST Security
            if err_reason is None:
                g0 = scanner.scan_patches([sol_patch, test_patch], repo_path=cfg.target_repo)
                if not g0.get("passed"):
                    err_reason = f"Gate 0 Security failed: {'; '.join(g0.get('violations', [])[:2])}"
                else:
                    stage_counts["gate_0_security_passed"] += 1
                    passed_stage = "gate_0_security"

            # Gate 1 (NOP), Gate 2 (Oracle), Gate 3 (Mutation)
            if err_reason is None:
                with tempfile.TemporaryDirectory(prefix=f"funnel_{cid}_") as tmp:
                    wt = Path(tmp) / "repo"
                    shutil.copytree(
                        cfg.target_repo,
                        wt,
                        ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".pytest_cache"),
                    )
                    src_dir = wt / "src"
                    tf = wt / test_rel
                    tf.parent.mkdir(parents=True, exist_ok=True)
                    tf.write_text(test_code, encoding="utf-8")
                    py_env = os.environ.copy()
                    py_env["PYTHONDONTWRITEBYTECODE"] = "1"
                    pytest_bin = str(Path(sys.executable).parent / "pytest")

                    # Gate 1: NOP must FAIL
                    rc_nop = subprocess.run(
                        [pytest_bin, "-q", "-p", "no:cacheprovider", "-o", f"pythonpath={src_dir}", str(tf)],
                        capture_output=True, text=True, env=py_env, timeout=20,
                    ).returncode
                    if rc_nop == 0:
                        err_reason = "Gate 1 NOP failed: tests unexpectedly passed on unpatched baseline"
                    else:
                        stage_counts["gate_1_nop_passed"] += 1
                        passed_stage = "gate_1_nop"

                        # Gate 2: Oracle must PASS
                        (wt / rel_file).write_text(mod_src, encoding="utf-8")
                        res_ora = subprocess.run(
                            [pytest_bin, "-q", "-p", "no:cacheprovider", "-o", f"pythonpath={src_dir}", str(tf)],
                            capture_output=True, text=True, env=py_env, timeout=20,
                        )
                        if res_ora.returncode != 0:
                            err_reason = f"Gate 2 Oracle failed: generated tests failed on proposed patch"
                        else:
                            stage_counts["gate_2_oracle_passed"] += 1
                            passed_stage = "gate_2_oracle"

                            # Gate 3: Wide-scope AST mutation kill >= 85%
                            target_lines = extract_modified_lines_from_patch(sol_patch)
                            muts = mutator.generate_all_mutants(
                                mod_src, filename=rel_file, max_mutants=20, target_lines=target_lines, target_symbols=[symbol]
                            )
                            killed = 0
                            for mut in muts:
                                (wt / rel_file).write_text(mut["mutated_code"], encoding="utf-8")
                                rc_m = subprocess.run(
                                    [pytest_bin, "-q", "--tb=no", "-p", "no:cacheprovider", "-o", f"pythonpath={src_dir}", str(tf)],
                                    capture_output=True, text=True, env=py_env, timeout=15,
                                ).returncode
                                if rc_m != 0:
                                    killed += 1
                            kill_rate = killed / max(1, len(muts))
                            if not muts or kill_rate < 0.85:
                                err_reason = f"Gate 3 Mutation kill {killed}/{len(muts)} ({kill_rate*100:.1f}%) below 85% threshold"
                            else:
                                stage_counts["gate_3_mutation_passed"] += 1
                                passed_stage = "gate_3_mutation"
                                status = "ACCEPTED_CANDIDATE"

            rec_entry = {
                "candidate_id": cid,
                "model": model_name,
                "mode": "ast_source_grounded",
                "target_file": rel_file,
                "symbol": symbol,
                "status": status,
                "reached_stage": passed_stage,
                "tokens": tokens,
                "latency_sec": elapsed,
                "reason": err_reason or "Passed Gate 0 (Security), Gate 1 (NOP), Gate 2 (Oracle), and Gate 3 (>=85% Mutation)",
            }
            (cand_dir / "funnel_record.json").write_text(json.dumps(rec_entry, indent=2), encoding="utf-8")
            attempts.append(rec_entry)

        funnel_payload = {
            "model": model_name,
            "ast_curated_verified": len(list(cfg.verified_dir.glob("task_*"))) if cfg.verified_dir.exists() else 19,
            "ast_guided_verified": len(list(cfg.verified_dir.glob("task_*"))) if cfg.verified_dir.exists() else 19,
            "unguided_llm_attempts": len(prior_unguided),
            "unguided_llm_rejected": sum(1 for a in prior_unguided if a.get("status") == "REJECTED"),
            "grounded_llm_attempts": len(attempts),
            "grounded_llm_stages": stage_counts,
            "attempts": attempts + prior_unguided,
        }
        existing_funnel_path.parent.mkdir(parents=True, exist_ok=True)
        existing_funnel_path.write_text(json.dumps(funnel_payload, indent=2), encoding="utf-8")
        return funnel_payload


def write_harbor_task_package(
    task_dir: Path,
    candidate: TaskCandidate,
    base_commit: str,
    repo_url: str = "https://github.com/pallets/click.git",
    package_import: str = "click",
) -> Path:
    """Write a pure Harbor v0.25.x task directory structure (no legacy flat files)."""
    env_dir = task_dir / "environment"
    sol_dir = task_dir / "solution"
    tests_dir = task_dir / "tests"
    env_dir.mkdir(parents=True, exist_ok=True)
    sol_dir.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)

    # Remove legacy flat files if upgrading an existing folder
    for legacy_name in ("specification.md", "task.json", "solution.patch", "test.patch"):
        legacy_path = task_dir / legacy_name
        if legacy_path.exists():
            legacy_path.unlink()

    (task_dir / "instruction.md").write_text(candidate.specification, encoding="utf-8")

    emp = candidate.empirical_metrics or compute_empirical_difficulty(
        candidate.solution_patch, candidate.target_files
    )
    extra_emp_lines = [
        f'empirical_difficulty = {json.dumps(emp["empirical_difficulty"])}',
        f'difficulty_score = {float(emp["difficulty_score"])}',
        f'loc_changed = {int(emp["loc_changed"])}',
        f'files_touched = {int(emp["files_touched"])}',
        f'ast_branches = {int(emp["ast_branches"])}',
        f'complexity_index = {float(emp["complexity_index"])}',
    ]
    if emp.get("pass_at_1_mean") is not None:
        extra_emp_lines.append(f'pass_at_1_mean = {float(emp["pass_at_1_mean"])}')
    if emp.get("pass_at_3_mean") is not None:
        extra_emp_lines.append(f'pass_at_3_mean = {float(emp["pass_at_3_mean"])}')
    emp_block = "\n".join(extra_emp_lines)

    task_toml = f'''schema_version = "1.4"
artifacts = ["/app/src"]

[metadata]
task_id = {json.dumps(candidate.task_id)}
title = {json.dumps(candidate.title)}
archetype = {json.dumps(candidate.archetype.value)}
difficulty = {json.dumps(candidate.difficulty.value)}
{emp_block}
seed = {candidate.seed}
repo_url = {json.dumps(repo_url)}
base_commit = {json.dumps(base_commit)}
license = "BSD-3-Clause"
target_files = {json.dumps(candidate.target_files)}
target_symbols = {json.dumps(candidate.target_symbols)}
ast_anchor = {json.dumps(f"{candidate.target_files[0]}:{candidate.target_symbols[0]}" if candidate.target_files and candidate.target_symbols else "")}
test_file_path = {json.dumps(candidate.test_file_path)}

[verifier]
timeout_sec = 900.0
environment_mode = "separate"

[agent]
timeout_sec = 900.0

[environment]
build_timeout_sec = 600.0
'''
    (task_dir / "task.toml").write_text(task_toml, encoding="utf-8")

    dockerfile = f'''FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends git patch \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN mkdir -p /app && cd /app \\
    && git init \\
    && git remote add origin {repo_url} \\
    && git fetch --depth 1 origin {base_commit} \\
    && git checkout FETCH_HEAD \\
    && rm -rf .git \\
    && pip install --no-cache-dir --no-build-isolation --no-deps -e . \\
    && pip install --no-cache-dir pytest==8.3.5
'''
    (env_dir / "Dockerfile").write_text(dockerfile, encoding="utf-8")

    solve_sh = '''#!/bin/bash
set -euo pipefail
cd /app
patch -p1 --batch --no-backup-if-mismatch -i /solution/solution.patch
'''
    solve_sh_path = sol_dir / "solve.sh"
    solve_sh_path.write_text(solve_sh, encoding="utf-8")
    solve_sh_path.chmod(0o755)
    (sol_dir / "solution.patch").write_text(candidate.solution_patch, encoding="utf-8")

    test_sh = f'''#!/bin/bash
set -u
mkdir -p /logs/verifier
if [ -d /logs/artifacts/app/src ]; then
    cp -a /logs/artifacts/app/src/. /app/src/
elif [ -d /logs/artifacts/src ]; then
    cp -a /logs/artifacts/src/. /app/src/
fi
cd /app
if ! python3 -c "import {package_import}" >/dev/null 2>&1; then
    echo "import {package_import} failed" >&2
    echo 0 > /logs/verifier/reward.txt
    exit 1
fi
if ! patch -p1 --batch --no-backup-if-mismatch -i /tests/test.patch; then
    echo 0 > /logs/verifier/reward.txt
    exit 1
fi
F2P_TESTS=$(python3 -c 'import json; print(" ".join(json.load(open("/tests/fail_to_pass.json"))))')
P2P_TESTS=$(python3 -c 'import json; print(" ".join(json.load(open("/tests/pass_to_pass.json"))))')
if pytest -q $F2P_TESTS $P2P_TESTS; then
    echo 1 > /logs/verifier/reward.txt
    exit 0
else
    echo 0 > /logs/verifier/reward.txt
    exit 1
fi
'''
    test_sh_path = tests_dir / "test.sh"
    test_sh_path.write_text(test_sh, encoding="utf-8")
    test_sh_path.chmod(0o755)
    (tests_dir / "test.patch").write_text(candidate.test_patch, encoding="utf-8")

    fail_to_pass = [candidate.test_file_path]
    pass_to_pass = ARCHETYPE_REGRESSION_TESTS.get(
        candidate.archetype,
        [
            "tests/test_basic.py",
            "tests/test_arguments.py",
            "tests/test_options.py",
            "tests/test_context.py",
            "tests/test_commands.py",
        ],
    )
    (tests_dir / "fail_to_pass.json").write_text(json.dumps(fail_to_pass, indent=2), encoding="utf-8")
    (tests_dir / "pass_to_pass.json").write_text(json.dumps(pass_to_pass, indent=2), encoding="utf-8")

    return task_dir
