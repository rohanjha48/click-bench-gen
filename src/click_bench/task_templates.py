"""15 distinct, AST-grounded pallets/click task templates across 5 behavioral archetypes."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Dict, List, Tuple

from click_bench.config import BehavioralArchetype, DifficultyTier


VARIATION_MATRIX: List[Dict[str, str]] = [
    {"task_id": "task_001", "archetype": "custom_param_type", "difficulty": "tier_1_easy", "file": "src/click/types.py", "symbol": "DurationParamType", "failure_mode": "Unit-suffixed duration parsing & negative/empty input rejection"},
    {"task_id": "task_002", "archetype": "custom_param_type", "difficulty": "tier_2_medium", "file": "src/click/types.py", "symbol": "KeyValueParamType", "failure_mode": "Separator splitting, empty-key rejection & whitespace stripping"},
    {"task_id": "task_003", "archetype": "custom_param_type", "difficulty": "tier_3_hard", "file": "src/click/types.py", "symbol": "Choice.convert", "failure_mode": "Case-insensitive normalization & ambiguous prefix collision"},
    {"task_id": "task_004", "archetype": "context_passing", "difficulty": "tier_1_easy", "file": "src/click/decorators.py", "symbol": "pass_meta_key", "failure_mode": "FC-typed ctx.meta injection & missing-key RuntimeError guard"},
    {"task_id": "task_005", "archetype": "context_passing", "difficulty": "tier_2_medium", "file": "src/click/core.py", "symbol": "Context.lookup_default", "failure_mode": "default_map hierarchical precedence across nested Group levels"},
    {"task_id": "task_006", "archetype": "context_passing", "difficulty": "tier_3_hard", "file": "src/click/core.py", "symbol": "Context.with_resource", "failure_mode": "Context-manager protocol guard & LIFO on_exit teardown hook"},
    {"task_id": "task_007", "archetype": "shell_completion", "difficulty": "tier_1_easy", "file": "src/click/shell_completion.py", "symbol": "ShellComplete.get_completions", "failure_mode": "Excluding hidden=True options unless -- prefix is explicitly typed"},
    {"task_id": "task_008", "archetype": "shell_completion", "difficulty": "tier_2_medium", "file": "src/click/shell_completion.py", "symbol": "BashComplete.format_completion", "failure_mode": "Quoting/escaping whitespace and colons in CompletionItem.value"},
    {"task_id": "task_009", "archetype": "shell_completion", "difficulty": "tier_3_hard", "file": "src/click/shell_completion.py", "symbol": "ShellComplete._resolve_incomplete", "failure_mode": "Respecting -- end-of-options marker when splitting --opt=val"},
    {"task_id": "task_010", "archetype": "error_formatting", "difficulty": "tier_1_easy", "file": "src/click/exceptions.py", "symbol": "ClickException.show", "failure_mode": "Suppressing ANSI styling when ctx.color is False or NO_COLOR set"},
    {"task_id": "task_011", "archetype": "error_formatting", "difficulty": "tier_2_medium", "file": "src/click/exceptions.py", "symbol": "NoSuchOption.format_message", "failure_mode": "Deterministic case-insensitive sorting & dedupe of possibilities"},
    {"task_id": "task_012", "archetype": "error_formatting", "difficulty": "tier_3_hard", "file": "src/click/exceptions.py", "symbol": "MissingParameter.format_message", "failure_mode": "Appending envvar fallback hints when param.envvar is configured"},
    {"task_id": "task_013", "archetype": "lifecycle_hooks", "difficulty": "tier_1_easy", "file": "src/click/core.py", "symbol": "Option.handle_parse_result", "failure_mode": "Eager vs non-eager callback order when expose_value=False"},
    {"task_id": "task_014", "archetype": "lifecycle_hooks", "difficulty": "tier_2_medium", "file": "src/click/core.py", "symbol": "Context.call_on_close", "failure_mode": "Callable validation & *args/**kwargs forwarding on context close"},
    {"task_id": "task_015", "archetype": "lifecycle_hooks", "difficulty": "tier_3_hard", "file": "src/click/core.py", "symbol": "Group.invoke", "failure_mode": "result_callback invocation with chain=True vs single subcommand"},
]


def _diff(orig: str, mod: str, rel_path: str) -> str:
    return "".join(
        difflib.unified_diff(
            orig.splitlines(keepends=True),
            mod.splitlines(keepends=True),
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
            n=3,
        )
    )


def _new_file_diff(rel_path: str, content: str) -> str:
    return _diff("", content, rel_path)


def _replace_once(text: str, target: str, replacement: str) -> str:
    if target not in text:
        raise ValueError(f"Target not found: {target[:60]!r}")
    return text.replace(target, replacement, 1)


def synthesize_upgraded_task(
    target_repo: Path,
    archetype: BehavioralArchetype,
    difficulty: DifficultyTier,
) -> Tuple[str, str, List[str], List[str], str, str, str]:
    """Return (title, spec, target_files, target_symbols, sol_patch, test_patch, test_file)."""

    # ==================================================================
    # 1. CUSTOM_PARAM_TYPE (src/click/types.py)
    # ==================================================================
    if archetype == BehavioralArchetype.CUSTOM_PARAM_TYPE:
        types_src = (target_repo / "src" / "click" / "types.py").read_text(encoding="utf-8")

        if difficulty == DifficultyTier.TIER_1_EASY:
            title = "DurationParamType: Human-Readable Duration Parsing"
            spec = """# Task: Implement `DurationParamType` in `click.types`

Add `DurationParamType(ParamType)` to `src/click/types.py` (with `name = "duration"`).

## Behavioral Contract
- Accept numeric `int`/`float` inputs directly (must be `>= 0`, returned as `float`).
- Parse string durations with optional whitespace and suffix units: `ms` (0.001s), `s` (1s), `m` (60s), `h` (3600s), `d` (86400s), or bare numeric strings (interpreted as seconds), returning `float` seconds.
- Reject empty strings, negative durations, and unknown units via `self.fail(..., param, ctx)` (`BadParameter`).
"""
            mod = _replace_once(
                types_src,
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\n'
                'class DurationParamType(ParamType):\n'
                '    """Convert human-readable duration strings (e.g. ``500ms``, ``30s``, ``5m``) into seconds."""\n\n'
                '    name = "duration"\n'
                '    _UNITS = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}\n\n'
                '    def convert(\n'
                '        self, value: t.Any, param: t.Optional["Parameter"], ctx: t.Optional["Context"]\n'
                '    ) -> float:\n'
                '        if isinstance(value, bool):\n'
                '            self.fail(f"{value!r} is not a valid duration.", param, ctx)\n'
                '        if isinstance(value, (int, float)):\n'
                '            if value < 0:\n'
                '                self.fail(f"Duration {value!r} must be non-negative.", param, ctx)\n'
                '            return float(value)\n'
                '        if not isinstance(value, str) or not value.strip():\n'
                '            self.fail(f"{value!r} is not a valid duration.", param, ctx)\n'
                '        raw = value.strip().lower()\n'
                '        for unit in ("ms", "s", "m", "h", "d"):\n'
                '            if raw.endswith(unit):\n'
                '                num_part = raw[: -len(unit)].strip()\n'
                '                if not num_part:\n'
                '                    self.fail(f"{value!r} is missing a numeric magnitude.", param, ctx)\n'
                '                try:\n'
                '                    num = float(num_part)\n'
                '                except ValueError:\n'
                '                    self.fail(f"{value!r} is not a valid duration.", param, ctx)\n'
                '                if num < 0:\n'
                '                    self.fail(f"Duration {value!r} must be non-negative.", param, ctx)\n'
                '                return num * self._UNITS[unit]\n'
                '        try:\n'
                '            num = float(raw)\n'
                '        except ValueError:\n'
                '            self.fail(f"{value!r} has an unsupported duration unit.", param, ctx)\n'
                '        if num < 0:\n'
                '            self.fail(f"Duration {value!r} must be non-negative.", param, ctx)\n'
                '        return num',
            )
            test_file = "tests/test_duration_param_type.py"
            test_content = '''import pytest
import click
from click.testing import CliRunner


def test_duration_param_type_happy_path():
    from click.types import DurationParamType

    dt = DurationParamType()
    assert dt.name == "duration"
    assert dt.convert("500ms", None, None) == pytest.approx(0.5)
    assert dt.convert("30s", None, None) == pytest.approx(30.0)
    assert dt.convert("2m", None, None) == pytest.approx(120.0)
    assert dt.convert("1.5h", None, None) == pytest.approx(5400.0)
    assert dt.convert("1d", None, None) == pytest.approx(86400.0)


def test_duration_param_type_edge_cases():
    from click.types import DurationParamType

    dt = DurationParamType()
    assert dt.convert("0", None, None) == pytest.approx(0.0)
    assert dt.convert(" 15 ", None, None) == pytest.approx(15.0)
    assert dt.convert(" 2.5 S ", None, None) == pytest.approx(2.5)
    assert dt.convert(0, None, None) == pytest.approx(0.0)
    assert dt.convert("0s", None, None) == pytest.approx(0.0)
    assert dt.convert(42, None, None) == pytest.approx(42.0)

    @click.command()
    @click.option("--timeout", type=DurationParamType())
    def cli(timeout):
        click.echo(f"{timeout:.1f}")

    res = CliRunner().invoke(cli, ["--timeout", "1.5m"])
    assert res.exit_code == 0 and res.output.strip() == "90.0"


def test_duration_param_type_error_and_regression_cases():
    from click.types import DurationParamType

    dt = DurationParamType()
    for bad in ("", "   ", "-5s", "-1", -1, -0.5, "10w", "abc", "abcs", "ms", True, False, None, [1]):
        with pytest.raises(click.BadParameter):
            dt.convert(bad, None, None)
'''
            return title, spec, ["src/click/types.py"], ["DurationParamType"], _diff(types_src, mod, "src/click/types.py"), _new_file_diff(test_file, test_content), test_file

        if difficulty == DifficultyTier.TIER_2_MEDIUM:
            title = "KeyValueParamType: Structured Key-Value Pair Parsing"
            spec = """# Task: Implement `KeyValueParamType` in `click.types`

Add `KeyValueParamType(ParamType)` to `src/click/types.py` (with `name = "key_value"`).

## Behavioral Contract
- Accept `sep: str = "="` and `allow_empty_value: bool = False` in `__init__`.
- Pass through an existing 2-tuple `(str, str)` when the key is non-empty (and value is non-empty unless `allow_empty_value=True`).
- Split string inputs on the first occurrence of `self.sep`, stripping whitespace from the key.
- Fail with `BadParameter` if `self.sep` is missing, the key is empty, or the value is empty when `allow_empty_value=False`.
- Expose `"sep"` and `"allow_empty_value"` in `to_info_dict()`.
"""
            mod = _replace_once(
                types_src,
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\n'
                'class KeyValueParamType(ParamType):\n'
                '    """Convert ``key=value`` strings into ``(key, value)`` tuples."""\n\n'
                '    name = "key_value"\n\n'
                '    def __init__(self, sep: str = "=", allow_empty_value: bool = False) -> None:\n'
                '        if not sep:\n'
                '            raise ValueError("sep must be a non-empty string.")\n'
                '        self.sep = sep\n'
                '        self.allow_empty_value = allow_empty_value\n\n'
                '    def to_info_dict(self) -> t.Dict[str, t.Any]:\n'
                '        info_dict = super().to_info_dict()\n'
                '        info_dict["sep"] = self.sep\n'
                '        info_dict["allow_empty_value"] = self.allow_empty_value\n'
                '        return info_dict\n\n'
                '    def convert(\n'
                '        self, value: t.Any, param: t.Optional["Parameter"], ctx: t.Optional["Context"]\n'
                '    ) -> t.Tuple[str, str]:\n'
                '        if isinstance(value, tuple) and len(value) == 2:\n'
                '            k, v = str(value[0]).strip(), str(value[1])\n'
                '            if not k or (not v and not self.allow_empty_value):\n'
                '                self.fail(f"{value!r} is not a valid key{self.sep}value pair.", param, ctx)\n'
                '            return (k, v)\n'
                '        if not isinstance(value, str) or self.sep not in value:\n'
                '            self.fail(f"{value!r} must contain separator {self.sep!r}.", param, ctx)\n'
                '        key, _, val = value.partition(self.sep)\n'
                '        key = key.strip()\n'
                '        if not key:\n'
                '            self.fail(f"Key cannot be empty in {value!r}.", param, ctx)\n'
                '        if not val and not self.allow_empty_value:\n'
                '            self.fail(f"Value cannot be empty in {value!r}.", param, ctx)\n'
                '        return (key, val)',
            )
            test_file = "tests/test_key_value_param_type.py"
            test_content = '''import pytest
import click


def test_key_value_param_type_happy_path():
    from click.types import KeyValueParamType

    kv = KeyValueParamType()
    assert kv.name == "key_value"
    assert kv.convert("env=prod", None, None) == ("env", "prod")
    assert kv.convert(" url = https://x.test?a=1 ", None, None) == ("url", " https://x.test?a=1 ")
    assert kv.convert(("host", "localhost"), None, None) == ("host", "localhost")
    info = kv.to_info_dict()
    assert info["sep"] == "="
    assert info["allow_empty_value"] is False


def test_key_value_param_type_edge_cases():
    from click.types import KeyValueParamType

    kv_colon = KeyValueParamType(sep=":", allow_empty_value=True)
    assert kv_colon.convert("flag:", None, None) == ("flag", "")
    assert kv_colon.convert("k:a:b", None, None) == ("k", "a:b")
    assert kv_colon.convert((" key ", ""), None, None) == ("key", "")
    assert kv_colon.to_info_dict()["allow_empty_value"] is True


def test_key_value_param_type_error_and_regression_cases():
    from click.types import KeyValueParamType

    with pytest.raises(ValueError):
        KeyValueParamType(sep="")

    kv = KeyValueParamType()
    for bad in ("no_sep", "=val", "   =val", "key=", ("", "v"), ("   ", "v"), ("k", ""), ("only_one",), 123, None):
        with pytest.raises(click.BadParameter):
            kv.convert(bad, None, None)
'''
            return title, spec, ["src/click/types.py"], ["KeyValueParamType"], _diff(types_src, mod, "src/click/types.py"), _new_file_diff(test_file, test_content), test_file

        title = "Choice.convert: Case-Insensitive Normalization & Ambiguous Prefix Collision"
        spec = """# Task: Unambiguous Prefix Matching in `click.Choice.convert`

Extend `click.Choice` (`src/click/types.py`) with an optional `prefix_match: bool = False` parameter.

## Behavioral Contract
- When `prefix_match=False` (default), exact choice matching behavior is unchanged.
- When `prefix_match=True` and input does not match a choice exactly:
  - Apply `ctx.token_normalize_func` (if set) and `case_sensitive` folding before prefix comparison.
  - Non-empty inputs matching **exactly one** choice prefix resolve to the original canonical choice string.
  - Inputs matching **multiple** choices fail with `BadParameter` reporting an ambiguous prefix and listing the matching candidates.
  - Empty inputs or inputs matching zero choices fail with `BadParameter`.
- Expose `prefix_match` in `Choice.to_info_dict()`.
"""
        mod = _replace_once(
            types_src,
            "    def __init__(self, choices: t.Sequence[str], case_sensitive: bool = True) -> None:\n"
            "        self.choices = choices\n"
            "        self.case_sensitive = case_sensitive",
            "    def __init__(\n"
            "        self,\n"
            "        choices: t.Sequence[str],\n"
            "        case_sensitive: bool = True,\n"
            "        prefix_match: bool = False,\n"
            "    ) -> None:\n"
            "        self.choices = choices\n"
            "        self.case_sensitive = case_sensitive\n"
            "        self.prefix_match = prefix_match",
        )
        mod = _replace_once(
            mod,
            '        info_dict["case_sensitive"] = self.case_sensitive\n        return info_dict',
            '        info_dict["case_sensitive"] = self.case_sensitive\n'
            '        info_dict["prefix_match"] = self.prefix_match\n'
            "        return info_dict",
        )
        mod = _replace_once(
            mod,
            "        if normed_value in normed_choices:\n"
            "            return normed_choices[normed_value]",
            "        if normed_value in normed_choices:\n"
            "            return normed_choices[normed_value]\n\n"
            "        if self.prefix_match and isinstance(normed_value, str) and normed_value:\n"
            "            matches = [\n"
            "                original\n"
            "                for key, original in normed_choices.items()\n"
            "                if isinstance(key, str) and key.startswith(normed_value)\n"
            "            ]\n"
            "            if len(matches) == 1:\n"
            "                return matches[0]\n"
            "            if matches:\n"
            "                ambiguous = ', '.join(map(repr, matches))\n"
            '                self.fail(f"Ambiguous prefix {value!r}; matches {ambiguous}.", param, ctx)',
        )
        test_file = "tests/test_choice_prefix_match.py"
        test_content = '''import pytest
import click
from click.testing import CliRunner


def test_choice_prefix_happy_path():
    runner = CliRunner()

    @click.command()
    @click.option("--mode", type=click.Choice(["deploy", "describe", "status"], case_sensitive=False, prefix_match=True))
    def cli(mode):
        click.echo(f"mode={mode}")

    assert runner.invoke(cli, ["--mode", "s"]).output.strip() == "mode=status"
    assert runner.invoke(cli, ["--mode", "ST"]).output.strip() == "mode=status"
    c_pre = click.Choice(["deploy", "describe", "status"], prefix_match=True)
    assert c_pre.convert("deploy", None, None) == "deploy"
    assert c_pre.convert("st", None, None) == "status"
    assert c_pre.to_info_dict()["prefix_match"] is True


def test_choice_prefix_edge_cases():
    @click.command()
    @click.option("--action", type=click.Choice(["Build-All", "Clean"], case_sensitive=True, prefix_match=True))
    def cli(action):
        return action

    ctx = click.Context(cli, token_normalize_func=str.lower)
    choice = click.Choice(["Build-All", "Clean"], case_sensitive=True, prefix_match=True)
    assert choice.convert("bui", None, ctx) == "Build-All"
    assert "Choice" in repr(choice)
    assert choice.get_metavar(click.Option(["--action"])) is not None


def test_choice_prefix_error_and_regression_cases():
    runner = CliRunner()

    @click.command()
    @click.option("--mode", type=click.Choice(["deploy", "describe", "status"], case_sensitive=False, prefix_match=True))
    def cli(mode):
        click.echo(f"mode={mode}")

    amb = runner.invoke(cli, ["--mode", "de"])
    assert amb.exit_code != 0 and "Ambiguous prefix" in amb.output
    assert runner.invoke(cli, ["--mode", ""]).exit_code != 0
    assert runner.invoke(cli, ["--mode", "xyz"]).exit_code != 0

    c_def = click.Choice(["Alpha", "Beta"])
    assert c_def.to_info_dict()["prefix_match"] is False
    assert c_def.to_info_dict()["case_sensitive"] is True
    with pytest.raises(click.BadParameter):
        c_def.convert("Al", None, None)
    with pytest.raises(click.BadParameter):
        c_def.convert("alpha", None, None)
'''
        return title, spec, ["src/click/types.py"], ["Choice"], _diff(types_src, mod, "src/click/types.py"), _new_file_diff(test_file, test_content), test_file

    # ==================================================================
    # 2. CONTEXT_PASSING (core.py: find_object, lookup_default; decorators.py: pass_meta_key)
    # ==================================================================
    if archetype == BehavioralArchetype.CONTEXT_PASSING:
        if difficulty == DifficultyTier.TIER_1_EASY:
            dec_src = (target_repo / "src" / "click" / "decorators.py").read_text(encoding="utf-8")
            title = "pass_meta_key: FC-Typed ctx.meta Injection & Missing-Key RuntimeError Guard"
            spec = """# Task: Default & Missing-Key Guard in `click.decorators.pass_meta_key`

Extend `pass_meta_key` (`src/click/decorators.py`) while preserving `FC` generic decorator typing.

## Behavioral Contract
- Add optional `required: bool = True` and `default: t.Any = None` keyword arguments to `pass_meta_key(key, *, doc_description=None, required=True, default=None)`.
- When `key` is missing from `ctx.meta`:
  - If `required=True` (default), raise `RuntimeError` with a clear message naming `key` (instead of a raw `KeyError`).
  - If `required=False`, pass `default` as the first argument to the wrapped function.
- When `key` is present in `ctx.meta`, pass `ctx.meta[key]` even if its value is `None` or `False`.
"""
            mod = _replace_once(
                dec_src,
                "def pass_meta_key(\n"
                "    key: str, *, doc_description: t.Optional[str] = None\n"
                ') -> "t.Callable[[t.Callable[te.Concatenate[t.Any, P], R]], t.Callable[P, R]]":',
                "def pass_meta_key(\n"
                "    key: str,\n"
                "    *,\n"
                "    doc_description: t.Optional[str] = None,\n"
                "    required: bool = True,\n"
                "    default: t.Any = None,\n"
                ') -> "t.Callable[[t.Callable[te.Concatenate[t.Any, P], R]], t.Callable[P, R]]":',
            )
            mod = _replace_once(
                mod,
                "        def new_func(*args: \"P.args\", **kwargs: \"P.kwargs\") -> R:\n"
                "            ctx = get_current_context()\n"
                "            obj = ctx.meta[key]\n"
                "            return ctx.invoke(f, obj, *args, **kwargs)",
                "        def new_func(*args: \"P.args\", **kwargs: \"P.kwargs\") -> R:\n"
                "            ctx = get_current_context()\n"
                "            if key not in ctx.meta:\n"
                "                if required:\n"
                '                    raise RuntimeError(f"Required context.meta key {key!r} is not set.")\n'
                "                obj = default\n"
                "            else:\n"
                "                obj = ctx.meta[key]\n"
                "            return ctx.invoke(f, obj, *args, **kwargs)",
            )
            test_file = "tests/test_pass_meta_key_guard.py"
            test_content = '''import pytest
import click
from click.decorators import pass_meta_key


def test_pass_meta_key_happy_path():
    @click.command()
    @pass_meta_key("trace_id")
    def greet(trace_id, target, prefix="hi"):
        return f"{prefix}:{target}:{trace_id}"

    ctx = click.Context(greet)
    ctx.meta["trace_id"] = "req-42"
    with ctx:
        assert greet.callback("world", prefix="yo") == "yo:world:req-42"


def test_pass_meta_key_edge_cases():
    dec_default = pass_meta_key("trace_id", required=False, default="none")
    dec_custom = pass_meta_key("trace_id", doc_description="the custom trace")
    assert "'trace_id'" in dec_default.__doc__
    assert "the custom trace" in dec_custom.__doc__

    @click.command()
    @dec_default
    def optional_cmd(trace_id):
        return trace_id

    ctx_opt = click.Context(optional_cmd)
    with ctx_opt:
        assert optional_cmd.callback() == "none"

    ctx_false = click.Context(optional_cmd)
    ctx_false.meta["trace_id"] = False
    with ctx_false:
        assert optional_cmd.callback() is False


def test_pass_meta_key_error_cases():
    @click.command()
    @pass_meta_key("trace_id")
    def strict_cmd(trace_id):
        return trace_id

    ctx_empty = click.Context(strict_cmd)
    with ctx_empty:
        with pytest.raises(RuntimeError) as exc:
            strict_cmd.callback()
        assert "trace_id" in str(exc.value)
'''
            return title, spec, ["src/click/decorators.py"], ["pass_meta_key"], _diff(dec_src, mod, "src/click/decorators.py"), _new_file_diff(test_file, test_content), test_file

        if difficulty == DifficultyTier.TIER_2_MEDIUM:
            core_src = (target_repo / "src" / "click" / "core.py").read_text(encoding="utf-8")
            title = "Context.lookup_default: Hierarchical default_map Precedence"
            spec = """# Task: Hierarchical `default_map` Precedence in `Context.lookup_default`

Enhance `Context.lookup_default(self, name: str, call: bool = True)` (`src/click/core.py`) to support parent `default_map` fallback when a child context does not define `name`.

## Behavioral Contract
- If `self.default_map` contains `name`, return it (calling it if `call=True` and `callable(value)`), preserving exact local precedence even if the mapped value is `None` or falsy.
- If `name` is not in `self.default_map` (or `self.default_map is None`), walk `self.parent` up the context chain and check each ancestor's `default_map` for `name` (applying `call` if callable).
- Return `None` if no context in the chain defines `name` in `default_map`.
"""
            mod = _replace_once(
                core_src,
                "        if self.default_map is not None:\n"
                "            value = self.default_map.get(name)\n\n"
                "            if call and callable(value):\n"
                "                return value()\n\n"
                "            return value\n\n"
                "        return None",
                '        node: t.Optional["Context"] = self\n'
                "        while node is not None:\n"
                "            if node.default_map is not None and name in node.default_map:\n"
                "                value = node.default_map[name]\n"
                "                if call and callable(value):\n"
                "                    return value()\n"
                "                return value\n"
                "            node = node.parent\n\n"
                "        return None",
            )
            test_file = "tests/test_context_lookup_default_hierarchy.py"
            test_content = '''import click


def test_context_lookup_default_happy_path():
    root = click.Context(click.Command("root"), default_map={"retries": 3, "mode": "fast"})
    child = click.Context(click.Command("child"), parent=root, default_map={"retries": 7})
    assert child.lookup_default("retries") == 7
    assert child.lookup_default("mode") == "fast"


def test_context_lookup_default_edge_cases():
    root = click.Context(click.Command("root"), default_map={"token": lambda: "dyn-tok", "timeout": 30})
    mid = click.Context(click.Command("mid"), parent=root, default_map={"timeout": None})
    leaf = click.Context(click.Command("leaf"), parent=mid, default_map=None)

    assert leaf.lookup_default("timeout") is None
    assert leaf.lookup_default("token") == "dyn-tok"
    assert callable(leaf.lookup_default("token", call=False))


def test_context_lookup_default_missing_and_regression():
    root = click.Context(click.Command("root"))
    leaf = click.Context(click.Command("leaf"), parent=root, default_map={})
    assert leaf.lookup_default("missing") is None
    assert root.lookup_default("missing") is None
'''
            return title, spec, ["src/click/core.py"], ["Context"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file

        core_src = (target_repo / "src" / "click" / "core.py").read_text(encoding="utf-8")
        title = "Context.with_resource: Protocol Validation & LIFO on_exit Teardown Hook"
        spec = """# Task: Context-Manager Protocol Guard & `on_exit` Hook in `Context.with_resource`

Enhance `Context.with_resource` (`src/click/core.py`).

## Behavioral Contract
- Accept an optional keyword-only `on_exit: t.Optional[t.Callable[[], t.Any]] = None` parameter.
- Validate that `context_manager` implements both `__enter__` and `__exit__`; raise `TypeError` with a descriptive message if not.
- If `on_exit` is provided, validate that it is callable (raise `TypeError` otherwise) and register it on `self._exit_stack` BEFORE entering `context_manager`, so teardown executes `context_manager.__exit__` first and `on_exit()` second (LIFO).
- Return the value from `context_manager.__enter__()`.
"""
        mod = _replace_once(
            core_src,
            "    def with_resource(self, context_manager: t.ContextManager[V]) -> V:",
            "    def with_resource(\n"
            "        self,\n"
            "        context_manager: t.ContextManager[V],\n"
            "        *,\n"
            "        on_exit: t.Optional[t.Callable[[], t.Any]] = None,\n"
            "    ) -> V:",
        )
        mod = _replace_once(
            mod,
            "        return self._exit_stack.enter_context(context_manager)",
            '        if not (hasattr(context_manager, "__enter__") and hasattr(context_manager, "__exit__")):\n'
            '            raise TypeError("context_manager must implement __enter__ and __exit__.")\n'
            "        if on_exit is not None:\n"
            "            if not callable(on_exit):\n"
            '                raise TypeError("on_exit must be callable.")\n'
            "            self._exit_stack.callback(on_exit)\n"
            "        return self._exit_stack.enter_context(context_manager)",
        )
        test_file = "tests/test_context_with_resource_hook.py"
        test_content = '''import pytest
import click


def test_context_with_resource_happy_path():
    events = []

    class DummyRes:
        def __enter__(self):
            events.append("enter")
            return "handle"

        def __exit__(self, exc_type, exc, tb):
            events.append("exit")

    ctx = click.Context(click.Command("run"))
    with ctx:
        res = ctx.with_resource(DummyRes(), on_exit=lambda: events.append("on_exit"))
        assert res == "handle"
        assert events == ["enter"]

    assert events == ["enter", "exit", "on_exit"]


def test_context_with_resource_without_on_exit():
    events = []

    class SimpleRes:
        def __enter__(self):
            events.append("enter")
            return 123

        def __exit__(self, exc_type, exc, tb):
            events.append("exit")

    ctx = click.Context(click.Command("run"))
    with ctx:
        assert ctx.with_resource(SimpleRes()) == 123
    assert events == ["enter", "exit"]


def test_context_with_resource_error_cases():
    class DummyRes:
        def __enter__(self):
            return "ok"

        def __exit__(self, exc_type, exc, tb):
            return None

    class EnterOnly:
        def __enter__(self):
            return "bad"

    leaked = []
    ctx = click.Context(click.Command("run"))
    with pytest.raises(TypeError):
        ctx.with_resource("not_a_cm")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        ctx.with_resource(EnterOnly(), on_exit=lambda: leaked.append(1))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        ctx.with_resource(DummyRes(), on_exit="not_callable")  # type: ignore[arg-type]
    ctx.close()
    assert leaked == []
'''
        return title, spec, ["src/click/core.py"], ["Context"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file

    # ==================================================================
    # 3. SHELL_COMPLETION (shell_completion.py & core.py)
    # ==================================================================
    if archetype == BehavioralArchetype.SHELL_COMPLETION:
        if difficulty == DifficultyTier.TIER_1_EASY:
            sc_src = (target_repo / "src" / "click" / "shell_completion.py").read_text(encoding="utf-8")
            title = "ShellComplete.get_completions: Hidden Option Suppression"
            spec = """# Task: Suppress Hidden Options in `ShellComplete.get_completions`

Update `ShellComplete.get_completions` (`src/click/shell_completion.py`) so hidden options are excluded unless the user explicitly types a `--` prefix.

## Behavioral Contract
- When `incomplete` does not start with `"--"`:
  - Filter out any `CompletionItem` whose `type == "hidden"` or whose `value` corresponds to an option on the resolved command with `hidden=True`.
- When `incomplete` starts with `"--"` (length >= 2):
  - Include hidden options matching the `--` prefix normally so explicit long-option discovery still works.
"""
            mod = _replace_once(
                sc_src,
                "        ctx = _resolve_context(self.cli, self.ctx_args, self.prog_name, args)\n"
                "        obj, incomplete = _resolve_incomplete(ctx, args, incomplete)\n"
                "        return obj.shell_complete(ctx, incomplete)",
                "        ctx = _resolve_context(self.cli, self.ctx_args, self.prog_name, args)\n"
                "        obj, incomplete = _resolve_incomplete(ctx, args, incomplete)\n"
                "        items = obj.shell_complete(ctx, incomplete)\n"
                '        if not incomplete.startswith("--"):\n'
                "            return [item for item in items if item.type != \"hidden\"]\n"
                '        if hasattr(ctx.command, "get_params"):\n'
                "            seen = {i.value for i in items}\n"
                "            for p in ctx.command.get_params(ctx):\n"
                '                if getattr(p, "hidden", False):\n'
                "                    for opt in getattr(p, \"opts\", []):\n"
                "                        if opt.startswith(incomplete) and opt not in seen:\n"
                "                            items.append(CompletionItem(opt, help=getattr(p, \"help\", None)))\n"
                "                            seen.add(opt)\n"
                "        return items",
            )
            test_file = "tests/test_shell_completion_hidden_filter.py"
            test_content = '''import click
from click.shell_completion import ShellComplete


def test_shell_complete_happy_path_filters_hidden():
    @click.command()
    @click.option("--visible", help="Normal opt")
    @click.option("--secret-flag", hidden=True, help="Hidden opt")
    def cli(visible, secret_flag):
        pass

    sc = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    no_prefix = [i.value for i in sc.get_completions([], "-")]
    assert "--visible" in no_prefix
    assert "--secret-flag" not in no_prefix


def test_shell_complete_edge_case_double_dash_prefix():
    @click.command()
    @click.option("--visible", help="Normal opt")
    @click.option("--secret-flag", hidden=True, help="Hidden opt")
    def cli(visible, secret_flag):
        pass

    sc = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    with_prefix = [i.value for i in sc.get_completions([], "--")]
    assert "--visible" in with_prefix
    assert "--secret-flag" in with_prefix

    filtered_prefix = [i.value for i in sc.get_completions([], "--s")]
    assert filtered_prefix == ["--secret-flag"]
    filtered_vis = [i.value for i in sc.get_completions([], "--v")]
    assert filtered_vis == ["--visible"]


def test_shell_complete_no_duplicate_hidden_on_subcommand():
    @click.group()
    def root():
        pass

    @root.command()
    @click.option("--hidden-sub", hidden=True, help="Sub hidden")
    def sub(hidden_sub):
        pass

    sc = ShellComplete(root, {}, "root", "_ROOT_COMPLETE")
    vals = [i.value for i in sc.get_completions(["sub"], "--hidden")]
    assert vals.count("--hidden-sub") == 1
'''
            return title, spec, ["src/click/shell_completion.py"], ["ShellComplete"], _diff(sc_src, mod, "src/click/shell_completion.py"), _new_file_diff(test_file, test_content), test_file

        if difficulty == DifficultyTier.TIER_2_MEDIUM:
            sc_src = (target_repo / "src" / "click" / "shell_completion.py").read_text(encoding="utf-8")
            title = "BashComplete.format_completion: Safe Escaping for Spaces & Colons"
            spec = """# Task: Safe Whitespace & Colon Escaping in `BashComplete.format_completion`

Update `BashComplete.format_completion(self, item)` (`src/click/shell_completion.py`) to escape shell-sensitive whitespace and colon characters in `item.value`.

## Behavioral Contract
- Convert `item.value` to `str`.
- When `item.type == "plain"` (or any non-empty value containing spaces, tabs, or colons), escape backslashes (`\\` -> `\\\\`), spaces (` ` -> `\\ `), and colons (`:` -> `\\:`) unless `getattr(item, "raw", False)` is `True`.
- Format as `f"{item.type},{escaped_value}"`.
"""
            mod = _replace_once(
                sc_src,
                "    def format_completion(self, item: CompletionItem) -> str:\n"
                '        return f"{item.type},{item.value}"',
                "    def format_completion(self, item: CompletionItem) -> str:\n"
                "        val = str(item.value)\n"
                '        if not getattr(item, "raw", None):\n'
                '            val = val.replace("\\\\", "\\\\\\\\").replace(" ", "\\\\ ").replace(":", "\\\\:")\n'
                '        return f"{item.type},{val}"',
            )
            test_file = "tests/test_bash_complete_escaping.py"
            test_content = r'''import click
from click.shell_completion import BashComplete, CompletionItem


def test_bash_format_completion_happy_path():
    @click.command()
    def cli():
        pass

    bc = BashComplete(cli, {}, "cli", "_CLI_COMPLETE")
    assert bc.format_completion(CompletionItem("simple")) == "plain,simple"
    assert bc.format_completion(CompletionItem("hello world")) == r"plain,hello\ world"


def test_bash_format_completion_edge_cases():
    @click.command()
    def cli():
        pass

    bc = BashComplete(cli, {}, "cli", "_CLI_COMPLETE")
    assert bc.format_completion(CompletionItem("arn:aws:s3")) == r"plain,arn\:aws\:s3"
    assert bc.format_completion(CompletionItem("a\\b c:d")) == r"plain,a\\b\ c\:d"
    assert bc.format_completion(CompletionItem("")) == "plain,"


def test_bash_format_completion_raw_and_types():
    @click.command()
    def cli():
        pass

    bc = BashComplete(cli, {}, "cli", "_CLI_COMPLETE")
    assert bc.format_completion(CompletionItem("keep raw:val", raw=True)) == "plain,keep raw:val"
    assert bc.format_completion(CompletionItem("my dir", type="dir")) == r"dir,my\ dir"
'''
            return title, spec, ["src/click/shell_completion.py"], ["BashComplete"], _diff(sc_src, mod, "src/click/shell_completion.py"), _new_file_diff(test_file, test_content), test_file

        sc_src = (target_repo / "src" / "click" / "shell_completion.py").read_text(encoding="utf-8")
        title = "ShellComplete._resolve_incomplete: Respect -- End-of-Options Marker"
        spec = """# Task: Respect `--` End-of-Options Marker in `_resolve_incomplete`

Update `_resolve_incomplete` (`src/click/shell_completion.py`).

## Behavioral Contract
- When `"--"` is already present in `args`, do NOT split `incomplete` on `"="` or treat `incomplete == "="` as an option-value boundary; treat `incomplete` as a positional/argument value for the command.
- When `"--"` is NOT in `args`, preserve existing `=` splitting for `--opt=val` and option-name completion when `_start_of_option(ctx, incomplete)` is true.
"""
        mod = _replace_once(
            sc_src,
            '    if incomplete == "=":\n'
            '        incomplete = ""\n'
            '    elif "=" in incomplete and _start_of_option(ctx, incomplete):\n'
            '        name, _, incomplete = incomplete.partition("=")\n'
            "        args.append(name)",
            '    if "--" not in args:\n'
            '        if incomplete == "=":\n'
            '            incomplete = ""\n'
            '        elif "=" in incomplete and _start_of_option(ctx, incomplete):\n'
            '            name, _, incomplete = incomplete.partition("=")\n'
            "            args.append(name)",
        )
        test_file = "tests/test_resolve_incomplete_double_dash.py"
        test_content = '''import click
from click.shell_completion import _resolve_context, _resolve_incomplete


def test_resolve_incomplete_happy_path():
    @click.command()
    @click.option("--mode")
    @click.argument("items", nargs=-1)
    def cli(mode, items):
        pass

    ctx = _resolve_context(cli, {}, "cli", [])
    obj1, inc1 = _resolve_incomplete(ctx, [], "--mode=slow")
    assert getattr(obj1, "name", None) == "mode"
    assert inc1 == "slow"

    obj_eq, inc_eq = _resolve_incomplete(ctx, [], "=")
    assert getattr(obj_eq, "name", None) == "items"
    assert inc_eq == ""


def test_resolve_incomplete_edge_cases():
    @click.command()
    @click.option("--mode")
    @click.argument("items", nargs=-1)
    def cli(mode, items):
        pass

    ctx = _resolve_context(cli, {}, "cli", [])
    args_pos = []
    obj_pos, inc_pos = _resolve_incomplete(ctx, args_pos, "foo=bar")
    assert getattr(obj_pos, "name", None) == "items"
    assert inc_pos == "foo=bar"
    assert args_pos == []

    _, inc_eq = _resolve_incomplete(ctx, [], "=")
    assert inc_eq == ""

    obj_opt, inc_opt = _resolve_incomplete(ctx, ["--mode"], "fast")
    assert getattr(obj_opt, "name", None) == "mode"
    assert inc_opt == "fast"

    obj_plain, inc_plain = _resolve_incomplete(ctx, [], "--mo")
    assert obj_plain is cli
    assert inc_plain == "--mo"


def test_resolve_incomplete_after_double_dash():
    @click.command()
    @click.option("--mode")
    @click.argument("items", nargs=-1)
    def cli(mode, items):
        pass

    ctx = _resolve_context(cli, {}, "cli", [])
    args_after_dash = ["--"]
    obj2, inc2 = _resolve_incomplete(ctx, args_after_dash, "--foo=bar")
    assert getattr(obj2, "name", None) == "items"
    assert inc2 == "--foo=bar"
    assert args_after_dash == ["--"]
'''
        return title, spec, ["src/click/shell_completion.py"], ["_resolve_incomplete"], _diff(sc_src, mod, "src/click/shell_completion.py"), _new_file_diff(test_file, test_content), test_file

    # ==================================================================
    # 4. ERROR_FORMATTING (exceptions.py & formatting.py)
    # ==================================================================
    if archetype == BehavioralArchetype.ERROR_FORMATTING:
        if difficulty == DifficultyTier.TIER_1_EASY:
            exc_src = (target_repo / "src" / "click" / "exceptions.py").read_text(encoding="utf-8")
            title = "ClickException.show: Respect ctx.color=False & NO_COLOR"
            spec = """# Task: Respect `ctx.color=False` and `NO_COLOR` in `ClickException.show`

Update `ClickException.show(self, file=None)` (`src/click/exceptions.py`) to suppress ANSI escape codes when color output is disabled.

## Behavioral Contract
- Determine `color`:
  - If `os.environ.get("NO_COLOR", "") != ""` (non-empty), force `color = False`.
  - Otherwise, if `getattr(self, "ctx", None)` is not `None`, use `self.ctx.color`.
  - Otherwise `color = None`.
- Pass `color=color` to `echo(..., file=file, color=color)` so ANSI codes are stripped when disabled.
"""
            mod = _replace_once(
                exc_src,
                "    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:\n"
                "        if file is None:\n"
                "            file = get_text_stderr()\n\n"
                '        echo(_("Error: {message}").format(message=self.format_message()), file=file)',
                "    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:\n"
                "        from . import utils\n\n"
                "        if file is None:\n"
                "            file = get_text_stderr()\n\n"
                "        color: t.Optional[bool] = (\n"
                "            False\n"
                '            if utils.os.environ.get("NO_COLOR", "") != ""\n'
                '            else (self.ctx.color if getattr(self, "ctx", None) is not None else None)  # type: ignore[attr-defined]\n'
                "        )\n\n"
                '        echo(_("Error: {message}").format(message=self.format_message()), file=file, color=color)',
            )
            test_file = "tests/test_click_exception_no_color.py"
            test_content = '''import io
import click
from click.exceptions import ClickException


def test_click_exception_show_happy_path(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    styled = click.style("boom", fg="red")
    exc = ClickException(styled)
    assert exc.exit_code == 1
    assert exc.args == (styled,)
    assert str(exc) == styled
    assert exc.format_message() == styled

    exc.ctx = click.Context(click.Command("c"), color=False)
    buf = io.StringIO()
    exc.show(file=buf)
    assert "\\x1b[" not in buf.getvalue()
    assert "Error: boom" in buf.getvalue()


def test_click_exception_show_env_no_color(monkeypatch):
    styled = click.style("boom", fg="red")
    monkeypatch.setenv("NO_COLOR", "1")
    exc2 = ClickException(styled)
    exc2.ctx = click.Context(click.Command("c"), color=True)
    buf2 = io.StringIO()
    exc2.show(file=buf2)
    assert "\\x1b[" not in buf2.getvalue()

    monkeypatch.setenv("NO_COLOR", "")
    exc3 = ClickException(styled)
    exc3.ctx = click.Context(click.Command("c"), color=True)
    buf3 = io.StringIO()
    exc3.show(file=buf3)
    assert "\\x1b[" in buf3.getvalue()


def test_click_exception_show_stderr_default_and_no_ctx(monkeypatch, capsys):
    styled = click.style("boom", fg="red")
    monkeypatch.setenv("NO_COLOR", "1")
    exc_no_ctx = ClickException(styled)
    exc_no_ctx.show()
    captured = capsys.readouterr()
    assert "\\x1b[" not in captured.err
    assert "Error: boom" in captured.err
'''
            return title, spec, ["src/click/exceptions.py"], ["ClickException"], _diff(exc_src, mod, "src/click/exceptions.py"), _new_file_diff(test_file, test_content), test_file

        if difficulty == DifficultyTier.TIER_2_MEDIUM:
            exc_src = (target_repo / "src" / "click" / "exceptions.py").read_text(encoding="utf-8")
            title = "NoSuchOption.format_message: Deterministic Case-Insensitive Possibility Sorting"
            spec = """# Task: Deterministic Case-Insensitive Sorting & Deduplication in `NoSuchOption.format_message`

Update `NoSuchOption.format_message(self)` (`src/click/exceptions.py`).

## Behavioral Contract
- When `self.possibilities` is non-empty:
  - Deduplicate possibilities while preserving deterministic ordering.
  - Sort possibilities using `(p.lower(), p)` so mixed-case options (e.g., `--Alpha` and `--beta`) are ordered case-insensitively and deterministically.
  - Format singular (`"Did you mean ...?"`) vs plural (`"(Possible options: ...)"`) using the deduplicated count.
"""
            mod = _replace_once(
                exc_src,
                "    def format_message(self) -> str:\n"
                "        if not self.possibilities:\n"
                "            return self.message\n\n"
                '        possibility_str = ", ".join(sorted(self.possibilities))\n'
                "        suggest = ngettext(\n"
                '            "Did you mean {possibility}?",\n'
                '            "(Possible options: {possibilities})",\n'
                "            len(self.possibilities),\n"
                "        ).format(possibility=possibility_str, possibilities=possibility_str)\n"
                '        return f"{self.message} {suggest}"',
                "    def format_message(self) -> str:\n"
                "        if not self.possibilities:\n"
                "            return self.message\n\n"
                "        unique_sorted = sorted(set(self.possibilities), key=lambda p: (p.lower(), p))\n"
                '        possibility_str = ", ".join(unique_sorted)\n'
                "        suggest = ngettext(\n"
                '            "Did you mean {possibility}?",\n'
                '            "(Possible options: {possibilities})",\n'
                "            len(unique_sorted),\n"
                "        ).format(possibility=possibility_str, possibilities=possibility_str)\n"
                '        return f"{self.message} {suggest}"',
            )
            test_file = "tests/test_no_such_option_sorting.py"
            test_content = '''from click.exceptions import NoSuchOption


def test_no_such_option_happy_path():
    plain = NoSuchOption("--foo")
    assert plain.option_name == "--foo"
    assert plain.format_message() == "No such option: --foo"


def test_no_such_option_edge_cases():
    dup = NoSuchOption("--foo", possibilities=["--for", "--for"])
    assert "Did you mean --for?" in dup.format_message()

    mixed = NoSuchOption("--v", possibilities=["--zeta", "--Beta", "--alpha"])
    msg = mixed.format_message()
    assert "(Possible options: --alpha, --Beta, --zeta)" in msg


def test_no_such_option_custom_message_and_empty_possibilities():
    custom = NoSuchOption("--bad", message="Custom missing opt", possibilities=[])
    assert custom.option_name == "--bad"
    assert custom.format_message() == "Custom missing opt"
'''
            return title, spec, ["src/click/exceptions.py"], ["NoSuchOption"], _diff(exc_src, mod, "src/click/exceptions.py"), _new_file_diff(test_file, test_content), test_file

        exc_src = (target_repo / "src" / "click" / "exceptions.py").read_text(encoding="utf-8")
        title = "MissingParameter.format_message: Envvar Fallback Hint Formatting"
        spec = """# Task: Surface Environment Variable Hints in `MissingParameter.format_message`

Update `MissingParameter.format_message(self)` (`src/click/exceptions.py`).

## Behavioral Contract
- Preserve all existing formatting when `self.param` is `None` or `self.param.envvar` is `None`.
- When `self.param` has a non-empty `envvar` (either a `str` or sequence of `str`):
  - Append ` (or set <ENVVAR>)` (joining multiple envvar names with `", "`) to the formatted missing-parameter message.
"""
        mod = _replace_once(
            exc_src,
            '        return f"{missing}{param_hint}.{msg}"',
            '        out = f"{missing}{param_hint}.{msg}"\n'
            '        envvar = getattr(self.param, "envvar", None) if self.param is not None else None\n'
            "        if envvar:\n"
            "            env_str = envvar if isinstance(envvar, str) else \", \".join(str(e) for e in envvar)\n"
            "            if env_str:\n"
            '                out = f"{out} (or set {env_str})"\n'
            "        return out",
        )
        test_file = "tests/test_missing_parameter_envvar_hint.py"
        test_content = '''import click
from click.exceptions import MissingParameter


def test_missing_parameter_envvar_happy_path():
    opt_plain = click.Option(["--token"], required=True)
    assert MissingParameter(param=opt_plain).format_message() == "Missing option '--token'."

    opt_env = click.Option(["--token"], required=True, envvar="API_TOKEN")
    assert MissingParameter(param=opt_env).format_message() == "Missing option '--token'. (or set API_TOKEN)"


def test_missing_parameter_edge_cases():
    opt_multi = click.Option(["--token"], required=True, envvar=["PRIMARY_TOKEN", "ALT_TOKEN"])
    assert "(or set PRIMARY_TOKEN, ALT_TOKEN)" in MissingParameter(param=opt_multi).format_message()

    arg = click.Argument(["src_path"], required=True, envvar="SRC_PATH")
    arg_msg = MissingParameter(param=arg).format_message()
    assert "Missing argument 'SRC_PATH'" in arg_msg
    assert "(or set SRC_PATH)" in arg_msg

    opt_empty_env = click.Option(["--empty"], required=True, envvar=[])
    assert "(or set" not in MissingParameter(param=opt_empty_env).format_message()


def test_missing_parameter_hint_message_and_regression():
    err = MissingParameter(message="Needed now.", param_hint="--key", param_type="option")
    assert err.format_message() == "Missing option --key. Needed now."

    choice_opt = click.Option(["--env"], type=click.Choice(["dev", "prod"]), required=True, envvar="APP_ENV")
    choice_msg = MissingParameter(message="Pick one", param=choice_opt).format_message()
    assert "Choose from" in choice_msg
    assert "(or set APP_ENV)" in choice_msg

    choice_no_msg = MissingParameter(param=choice_opt).format_message()
    assert "Choose from" in choice_no_msg

    custom_err = MissingParameter(param_hint="cfg", param_type="widget")
    assert custom_err.format_message() == "Missing widget cfg."

    bare = MissingParameter(param_type="parameter")
    assert bare.format_message() == "Missing parameter."
    assert str(bare) == "Missing parameter: None"
'''
        return title, spec, ["src/click/exceptions.py"], ["MissingParameter"], _diff(exc_src, mod, "src/click/exceptions.py"), _new_file_diff(test_file, test_content), test_file

    # ==================================================================
    # 5. LIFECYCLE_HOOKS (core.py & parser.py)
    # ==================================================================
    if difficulty == DifficultyTier.TIER_1_EASY:
        core_src = (target_repo / "src" / "click" / "core.py").read_text(encoding="utf-8")
        title = "Parameter.handle_parse_result: Eager vs Non-Eager Callback Metadata Tracking"
        spec = """# Task: Eager/Non-Eager Callback Order Tracking in `Parameter.handle_parse_result`

Update `Parameter.handle_parse_result` (`src/click/core.py`) to record callback execution order on `ctx.meta` when `ctx.meta.get("click.track_callbacks")` is enabled, even when `expose_value=False`.

## Behavioral Contract
- When `ctx.meta.get("click.track_callbacks")` is truthy and `self.callback is not None` (and `not ctx.resilient_parsing`):
  - Append `(self.name, bool(self.is_eager), bool(self.expose_value))` to `ctx.meta.setdefault("click.callback_trace", [])`.
- Ensure `ctx.params` is still **not** populated when `expose_value=False`, while `callback` still executes and receives the processed value.
"""
        mod = _replace_once(
            core_src,
            "        if self.expose_value:\n"
            "            ctx.params[self.name] = value  # type: ignore\n\n"
            "        return value, args",
            '        if ctx.meta.get("click.track_callbacks") and self.callback is not None and not ctx.resilient_parsing:\n'
            '            trace = ctx.meta.setdefault("click.callback_trace", [])\n'
            "            if isinstance(trace, list) and self.name is not None:\n"
            "                trace.append((self.name, bool(self.is_eager), bool(self.expose_value)))\n\n"
            "        if self.expose_value:\n"
            "            ctx.params[self.name] = value  # type: ignore\n\n"
            "        return value, args",
        )
        test_file = "tests/test_parameter_callback_trace.py"
        test_content = '''import pytest
import click


def test_parameter_callback_trace_happy_path():
    def on_eager(ctx, param, value):
        return value

    def on_normal(ctx, param, value):
        return value

    @click.command(add_help_option=False)
    @click.option("--normal", callback=on_normal, expose_value=False)
    @click.option("--eager", is_eager=True, callback=on_eager, expose_value=False)
    def cli():
        pass

    ctx = click.Context(cli)
    ctx.meta["click.track_callbacks"] = True
    with ctx:
        cli.parse_args(ctx, ["--normal", "a", "--eager", "b"])
        assert ctx.meta["click.callback_trace"] == [
            ("eager", True, False),
            ("normal", False, False),
        ]
        assert "eager" not in ctx.params and "normal" not in ctx.params


def test_parameter_callback_trace_edge_cases():
    @click.command(add_help_option=False)
    @click.option("--flag", default="def", expose_value=True, callback=lambda c, p, v: v.upper())
    def cli(flag):
        return flag

    ctx = click.Context(cli)
    ctx.meta["click.track_callbacks"] = True
    with ctx:
        cli.parse_args(ctx, ["--flag", "hi"])
        assert ctx.params["flag"] == "HI"
        assert ctx.meta["click.callback_trace"] == [("flag", False, True)]
        assert ctx.get_parameter_source("flag") == click.core.ParameterSource.COMMANDLINE

    ctx_no_track = click.Context(cli)
    with ctx_no_track:
        cli.parse_args(ctx_no_track, [])
        assert "click.callback_trace" not in ctx_no_track.meta


def test_parameter_callback_resilient_and_error_cases():
    @click.command(add_help_option=False)
    @click.option("--num", type=int, callback=lambda c, p, v: v)
    def cli(num):
        return num

    ctx_err = click.Context(cli)
    with ctx_err:
        with pytest.raises(click.BadParameter):
            cli.parse_args(ctx_err, ["--num", "not_int"])

    ctx_res = click.Context(cli, resilient_parsing=True)
    ctx_res.meta["click.track_callbacks"] = True
    with ctx_res:
        cli.parse_args(ctx_res, ["--num", "not_int"])
        assert ctx_res.params["num"] is None
        assert "click.callback_trace" not in ctx_res.meta
'''
        return title, spec, ["src/click/core.py"], ["Parameter"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file

    if difficulty == DifficultyTier.TIER_2_MEDIUM:
        core_src = (target_repo / "src" / "click" / "core.py").read_text(encoding="utf-8")
        title = "Context.call_on_close: Callable Validation & Argument Forwarding"
        spec = """# Task: Callable Guard & `*args/**kwargs` Forwarding in `Context.call_on_close`

Enhance `Context.call_on_close` (`src/click/core.py`).

## Behavioral Contract
- Accept `f: t.Callable[..., t.Any], *args: t.Any, **kwargs: t.Any`.
- Validate that `f` is callable; raise `TypeError` immediately if not.
- Register `f(*args, **kwargs)` with `self._exit_stack.callback(f, *args, **kwargs)` so teardown invokes `f` with the provided positional and keyword arguments in LIFO order, and return `f`.
"""
        mod = _replace_once(
            core_src,
            "    def call_on_close(self, f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:",
            "    def call_on_close(\n"
            "        self, f: t.Callable[..., t.Any], *args: t.Any, **kwargs: t.Any\n"
            "    ) -> t.Callable[..., t.Any]:",
        )
        mod = _replace_once(
            mod,
            "        return self._exit_stack.callback(f)",
            "        if not callable(f):\n"
            '            raise TypeError("call_on_close requires a callable.")\n'
            "        return self._exit_stack.callback(f, *args, **kwargs)",
        )
        test_file = "tests/test_context_call_on_close_args.py"
        test_content = '''import pytest
import click


def test_call_on_close_happy_path_and_args():
    closed = []

    def cleanup(name, *, force=False):
        closed.append((name, force))

    ctx = click.Context(click.Command("run"))
    with ctx:
        ret = ctx.call_on_close(cleanup, "db", force=True)
        assert ret is cleanup
        ctx.call_on_close(cleanup, "cache")
        assert closed == []

    assert closed == [("cache", False), ("db", True)]


def test_call_on_close_edge_case_zero_extra_args():
    hits = []
    ctx = click.Context(click.Command("run"))
    with ctx:
        ret = ctx.call_on_close(lambda: hits.append("done"))
        assert callable(ret)
    assert hits == ["done"]


def test_call_on_close_error_non_callable():
    ctx2 = click.Context(click.Command("run2"))
    with pytest.raises(TypeError):
        ctx2.call_on_close("not_callable", 1, force=True)  # type: ignore[arg-type]
'''
        return title, spec, ["src/click/core.py"], ["Context"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file

    core_src = (target_repo / "src" / "click" / "core.py").read_text(encoding="utf-8")
    title = "Group.invoke: result_callback Chain Aggregation & Empty List Guard"
    spec = """# Task: Result Callback Aggregation & Filter Guard in `Group.invoke`

Enhance `_process_result` inside `Group.invoke` (`src/click/core.py`).

## Behavioral Contract
- When `self.chain` is `True` and `self._result_callback is not None`:
  - If `ctx.meta.get("click.filter_none_results")` is truthy and `value` is a `list`, filter out `None` elements before passing `value` to `self._result_callback`.
  - Record `ctx.meta["click.last_result_count"] = len(value)` when `isinstance(value, list)`, or `1` for single non-`None` subcommand returns (`0` for `None`).
- Preserve standard `result_callback` invocation and return value.
"""
    mod = _replace_once(
        core_src,
        "        def _process_result(value: t.Any) -> t.Any:\n"
        "            if self._result_callback is not None:\n"
        "                value = ctx.invoke(self._result_callback, value, **ctx.params)\n"
        "            return value",
        "        def _process_result(value: t.Any) -> t.Any:\n"
        "            if self._result_callback is not None:\n"
        '                if self.chain and isinstance(value, list) and ctx.meta.get("click.filter_none_results"):\n'
        "                    value = [v for v in value if v is not None]\n"
        "                if isinstance(value, list):\n"
        '                    ctx.meta["click.last_result_count"] = len(value)\n'
        "                else:\n"
        '                    ctx.meta["click.last_result_count"] = 0 if value is None else 1\n'
        "                value = ctx.invoke(self._result_callback, value, **ctx.params)\n"
        "            return value",
    )
    test_file = "tests/test_group_invoke_result_callback.py"
    test_content = '''import pytest
import click


def test_group_invoke_chain_happy_path():
    group_hits = []

    @click.group(chain=True)
    @click.option("--tag", default="v1")
    def chained(tag):
        group_hits.append(f"group:{tag}")

    @chained.result_callback()
    def process_chain(results, tag):
        return [f"{tag}:{r}" for r in results]

    @chained.command()
    def step_a():
        return "A"

    @chained.command()
    def step_none():
        return None

    ctx = click.Context(chained)
    ctx.meta["click.filter_none_results"] = True
    with ctx:
        chained.parse_args(ctx, ["--tag", "x", "step-a", "step-none"])
        rv = chained.invoke(ctx)
        assert rv == ["x:A"]
        assert ctx.meta["click.last_result_count"] == 1
        assert group_hits == ["group:x"]
        assert ctx.invoked_subcommand == "*"
        assert ctx.args == []

    ctx_keep = click.Context(chained)
    with ctx_keep:
        chained.parse_args(ctx_keep, ["step-a", "step-none"])
        rv_keep = chained.invoke(ctx_keep)
        assert len(rv_keep) == 2
        assert ctx_keep.meta["click.last_result_count"] == 2
        assert ctx_keep.protected_args == []


def test_group_invoke_single_and_invoke_without_command():
    single_hits = []

    @click.group(invoke_without_command=True)
    def single():
        single_hits.append("body")
        return "base"

    @single.result_callback()
    def process_single(res):
        return f"got:{res}"

    @single.command()
    def ping():
        return None

    @single.command()
    def pong():
        return "ok"

    ctx_empty = click.Context(single)
    ctx_empty.meta["click.filter_none_results"] = True
    with ctx_empty:
        single.parse_args(ctx_empty, [])
        assert single.invoke(ctx_empty) == "got:base"
        assert ctx_empty.meta["click.last_result_count"] == 1

    ctx_s = click.Context(single)
    ctx_s.meta["click.filter_none_results"] = True
    with ctx_s:
        single.parse_args(ctx_s, ["ping"])
        assert single.invoke(ctx_s) == "got:None"
        assert ctx_s.meta["click.last_result_count"] == 0
        assert "body" in single_hits

    ctx_s2 = click.Context(single)
    with ctx_s2:
        single.parse_args(ctx_s2, ["pong"])
        assert single.invoke(ctx_s2) == "got:ok"
        assert ctx_s2.meta["click.last_result_count"] == 1


def test_group_invoke_missing_subcommand_error():
    @click.group()
    def strict():
        pass

    @strict.command()
    def ok():
        return "ok"

    ctx = click.Context(strict)
    ctx.protected_args = []
    with pytest.raises(click.UsageError):
        strict.invoke(ctx)
'''
    return title, spec, ["src/click/core.py"], ["Group"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file
