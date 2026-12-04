"""15 distinct, AST-grounded pallets/click task templates across 5 behavioral archetypes."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Dict, List, Tuple

from click_bench.config import BehavioralArchetype, DifficultyTier


VARIATION_MATRIX: List[Dict[str, str]] = [
    {"task_id": "task_001", "archetype": "custom_param_type", "difficulty": "tier_1_easy", "file": "src/click/types.py", "symbol": "IntRange._clamp", "failure_mode": "Open-ended range clamping & step-aligned boundary rejection"},
    {"task_id": "task_002", "archetype": "custom_param_type", "difficulty": "tier_2_medium", "file": "src/click/types.py", "symbol": "Choice.convert", "failure_mode": "Case-insensitive normalization & ambiguous prefix collision"},
    {"task_id": "task_003", "archetype": "custom_param_type", "difficulty": "tier_3_hard", "file": "src/click/types.py", "symbol": "Tuple.convert", "failure_mode": "Composite arity mismatch & per-element BadParameter index"},
    {"task_id": "task_004", "archetype": "context_passing", "difficulty": "tier_1_easy", "file": "src/click/core.py", "symbol": "Context.find_object", "failure_mode": "Nested subcommand parent-scope lookup & resilient_parsing isolation"},
    {"task_id": "task_005", "archetype": "context_passing", "difficulty": "tier_2_medium", "file": "src/click/core.py", "symbol": "Context.lookup_default", "failure_mode": "default_map hierarchical precedence across nested Group levels"},
    {"task_id": "task_006", "archetype": "context_passing", "difficulty": "tier_3_hard", "file": "src/click/decorators.py", "symbol": "pass_meta_key", "failure_mode": "FC-typed ctx.meta injection & missing-key RuntimeError guard"},
    {"task_id": "task_007", "archetype": "shell_completion", "difficulty": "tier_1_easy", "file": "src/click/shell_completion.py", "symbol": "ShellComplete.get_completions", "failure_mode": "Excluding hidden=True options unless -- prefix is explicitly typed"},
    {"task_id": "task_008", "archetype": "shell_completion", "difficulty": "tier_2_medium", "file": "src/click/shell_completion.py", "symbol": "BashComplete.format_completion", "failure_mode": "Quoting/escaping whitespace and colons in CompletionItem.value"},
    {"task_id": "task_009", "archetype": "shell_completion", "difficulty": "tier_3_hard", "file": "src/click/core.py", "symbol": "Parameter.shell_complete", "failure_mode": "Forwarding parsed sibling ctx.params into completion callbacks"},
    {"task_id": "task_010", "archetype": "error_formatting", "difficulty": "tier_1_easy", "file": "src/click/exceptions.py", "symbol": "ClickException.show", "failure_mode": "Suppressing ANSI styling when ctx.color is False or NO_COLOR set"},
    {"task_id": "task_011", "archetype": "error_formatting", "difficulty": "tier_2_medium", "file": "src/click/formatting.py", "symbol": "HelpFormatter.write_dl", "failure_mode": "Multi-paragraph definition wrapping under narrow max_width"},
    {"task_id": "task_012", "archetype": "error_formatting", "difficulty": "tier_3_hard", "file": "src/click/exceptions.py", "symbol": "NoSuchOption.format_message", "failure_mode": "Deterministic case-insensitive sorting & dedupe of possibilities"},
    {"task_id": "task_013", "archetype": "lifecycle_hooks", "difficulty": "tier_1_easy", "file": "src/click/core.py", "symbol": "Parameter.handle_parse_result", "failure_mode": "Eager vs non-eager callback order when expose_value=False"},
    {"task_id": "task_014", "archetype": "lifecycle_hooks", "difficulty": "tier_2_medium", "file": "src/click/parser.py", "symbol": "_OptionParser._match_long_opt", "failure_mode": "Secondary --no-<flag> prefix collision & ambiguous match error"},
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
            title = "IntRange._clamp: Open-Ended Boundary Clamping & Step Alignment"
            spec = """# Task: Open-Ended Range Clamping & Step Alignment in `click.IntRange`

Extend `click.IntRange` (`src/click/types.py`) with an optional `step: int = 1` parameter and strict boundary clamping.

## Behavioral Contract
- Passing `step <= 0` must raise `ValueError`.
- When `clamp=True` and `min_open=True` or `max_open=True`, `_clamp` must shift the clamped value inward by `dir * step` (e.g., `bound + 1` when `step=1` and `dir=1`, `bound - 1` when `dir=-1`) so open bounds are never returned as clamped values.
- If `min is not None` and `max is not None` and clamping across an open bound would cross the opposite bound (making `clamped > max` or `clamped < min`), fail with `BadParameter`.
- When `step > 1` and `min is not None`, values where `(rv - min) % step != 0` must fail with `BadParameter`.
- Include `"step"` in `IntRange.to_info_dict()`.
"""
            mod = _replace_once(
                types_src,
                "    name = \"integer range\"\n\n"
                "    def _clamp(  # type: ignore\n"
                "        self, bound: int, dir: \"te.Literal[1, -1]\", open: bool\n"
                "    ) -> int:\n"
                "        if not open:\n"
                "            return bound\n\n"
                "        return bound + dir",
                "    name = \"integer range\"\n\n"
                "    def __init__(\n"
                "        self,\n"
                "        min: t.Optional[int] = None,\n"
                "        max: t.Optional[int] = None,\n"
                "        min_open: bool = False,\n"
                "        max_open: bool = False,\n"
                "        clamp: bool = False,\n"
                "        step: int = 1,\n"
                "    ) -> None:\n"
                "        if step <= 0:\n"
                '            raise ValueError("step must be a positive integer.")\n'
                "        super().__init__(min=min, max=max, min_open=min_open, max_open=max_open, clamp=clamp)\n"
                "        self.step = step\n\n"
                "    def to_info_dict(self) -> t.Dict[str, t.Any]:\n"
                "        info_dict = super().to_info_dict()\n"
                '        info_dict["step"] = self.step\n'
                "        return info_dict\n\n"
                "    def convert(\n"
                '        self, value: t.Any, param: t.Optional["Parameter"], ctx: t.Optional["Context"]\n'
                "    ) -> t.Any:\n"
                "        rv = super().convert(value, param, ctx)\n"
                "        if self.min is not None and self.max is not None and (rv < self.min or rv > self.max):\n"
                '            self.fail(f"{rv} is outside clamped bounds.", param, ctx)\n'
                "        if self.step > 1 and self.min is not None:\n"
                "            if (rv - self.min) % self.step != 0:\n"
                '                self.fail(f"{rv} is not aligned to step {self.step} from {self.min}.", param, ctx)\n'
                "        return rv\n\n"
                "    def _clamp(  # type: ignore\n"
                "        self, bound: int, dir: \"te.Literal[1, -1]\", open: bool\n"
                "    ) -> int:\n"
                "        if not open:\n"
                "            return bound\n"
                "        step_val = getattr(self, \"step\", 1)\n"
                "        return bound + (dir * step_val)",
            )
            test_file = "tests/test_intrange_clamp_step.py"
            test_content = '''import pytest
import click


def test_intrange_open_clamp_and_step():
    with pytest.raises(ValueError):
        click.IntRange(min=0, max=10, step=0)
    with pytest.raises(ValueError):
        click.IntRange(min=0, max=10, step=-1)

    r_open = click.IntRange(min=0, max=10, min_open=True, max_open=True, clamp=True, step=2)
    assert r_open.convert("0", None, None) == 2
    assert r_open.convert("10", None, None) == 8
    assert r_open.convert("4", None, None) == 4
    assert r_open.to_info_dict()["step"] == 2

    with pytest.raises(click.BadParameter):
        r_open.convert("5", None, None)

    r_closed = click.IntRange(min=0, max=10, clamp=True)
    assert r_closed.convert("-5", None, None) == 0
    assert r_closed.convert("99", None, None) == 10

    r_impossible = click.IntRange(min=5, max=6, min_open=True, clamp=True, step=2)
    with pytest.raises(click.BadParameter):
        r_impossible.convert("1", None, None)
'''
            return title, spec, ["src/click/types.py"], ["IntRange"], _diff(types_src, mod, "src/click/types.py"), _new_file_diff(test_file, test_content), test_file

        if difficulty == DifficultyTier.TIER_2_MEDIUM:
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


def test_choice_prefix_collision():
    runner = CliRunner()

    @click.command()
    @click.option("--mode", type=click.Choice(["deploy", "describe", "status"], case_sensitive=False, prefix_match=True))
    def cli(mode):
        click.echo(f"mode={mode}")

    assert runner.invoke(cli, ["--mode", "s"]).output.strip() == "mode=status"
    assert runner.invoke(cli, ["--mode", "ST"]).output.strip() == "mode=status"

    amb = runner.invoke(cli, ["--mode", "de"])
    assert amb.exit_code != 0 and "Ambiguous prefix" in amb.output

    assert runner.invoke(cli, ["--mode", ""]).exit_code != 0
    assert runner.invoke(cli, ["--mode", "xyz"]).exit_code != 0

    c_pre = click.Choice(["deploy", "describe", "status"], prefix_match=True)
    assert c_pre.convert("deploy", None, None) == "deploy"
    assert c_pre.convert("st", None, None) == "status"

    c_def = click.Choice(["Alpha", "Beta"])
    assert c_def.to_info_dict()["prefix_match"] is False
    assert c_def.to_info_dict()["case_sensitive"] is True
    with pytest.raises(click.BadParameter):
        c_def.convert("Al", None, None)
    with pytest.raises(click.BadParameter):
        c_def.convert("alpha", None, None)
'''
            return title, spec, ["src/click/types.py"], ["Choice"], _diff(types_src, mod, "src/click/types.py"), _new_file_diff(test_file, test_content), test_file

        title = "Tuple.convert: Composite Arity Mismatch & Per-Element BadParameter Context"
        spec = """# Task: Per-Element `BadParameter` Context Propagation in `click.Tuple.convert`

Enhance `click.Tuple.convert` (`src/click/types.py`) to validate iterable inputs safely and attach 1-based element position context on element conversion failures.

## Behavioral Contract
- If `value` is not an iterable (or is a bare `str`/`bytes` when `len(self.types) != 1`), fail with `BadParameter`.
- When `len(value) != len(self.types)`, preserve the standard arity mismatch `BadParameter`.
- Convert each `(ty, item)` element in order. If an element raises `BadParameter`, re-raise a `BadParameter` whose message includes the 1-based element index (e.g., `"Element 2: ..."`) and preserves `param` and `ctx`.
"""
        mod = _replace_once(
            types_src,
            "    def convert(\n"
            '        self, value: t.Any, param: t.Optional["Parameter"], ctx: t.Optional["Context"]\n'
            "    ) -> t.Any:\n"
            "        len_type = len(self.types)\n"
            "        len_value = len(value)\n\n"
            "        if len_value != len_type:\n"
            "            self.fail(\n"
            "                ngettext(\n"
            '                    "{len_type} values are required, but {len_value} was given.",\n'
            '                    "{len_type} values are required, but {len_value} were given.",\n'
            "                    len_value,\n"
            "                ).format(len_type=len_type, len_value=len_value),\n"
            "                param=param,\n"
            "                ctx=ctx,\n"
            "            )\n\n"
            "        return tuple(ty(x, param, ctx) for ty, x in zip(self.types, value))",
            "    def convert(\n"
            '        self, value: t.Any, param: t.Optional["Parameter"], ctx: t.Optional["Context"]\n'
            "    ) -> t.Any:\n"
            "        if isinstance(value, (str, bytes)) or not hasattr(value, \"__len__\"):\n"
            '            self.fail("Value must be a sized sequence for Tuple.", param=param, ctx=ctx)\n'
            "        len_type = len(self.types)\n"
            "        len_value = len(value)\n\n"
            "        if len_value != len_type:\n"
            "            self.fail(\n"
            "                ngettext(\n"
            '                    "{len_type} values are required, but {len_value} was given.",\n'
            '                    "{len_type} values are required, but {len_value} were given.",\n'
            "                    len_value,\n"
            "                ).format(len_type=len_type, len_value=len_value),\n"
            "                param=param,\n"
            "                ctx=ctx,\n"
            "            )\n\n"
            "        out = []\n"
            "        for idx, (ty, x) in enumerate(zip(self.types, value), 1):\n"
            "            try:\n"
            "                out.append(ty(x, param, ctx))\n"
            "            except BadParameter as exc:\n"
            '                raise BadParameter(f"Element {idx}: {exc.format_message()}", ctx=ctx, param=param) from exc\n'
            "        return tuple(out)",
        )
        test_file = "tests/test_tuple_element_context.py"
        test_content = '''import pytest
import click


def test_tuple_arity_and_element_context():
    tup = click.Tuple([click.STRING, click.INT, click.FLOAT])
    assert tup.convert(["ok", "42", "3.5"], None, None) == ("ok", 42, 3.5)

    with pytest.raises(click.BadParameter) as exc_str:
        tup.convert("abc", None, None)
    assert "sized sequence" in exc_str.value.format_message()

    with pytest.raises(click.BadParameter) as exc_arity:
        tup.convert(["only_one"], None, None)
    assert "3 values are required" in exc_arity.value.format_message()

    ctx = click.Context(click.Command("run"), info_name="run")
    param = click.Option(["--pair"], type=tup)
    with pytest.raises(click.BadParameter) as exc_elem:
        tup.convert(["ok", "not_int", "1.0"], param, ctx)
    assert "Element 2:" in exc_elem.value.format_message()
    assert exc_elem.value.param is param
    assert exc_elem.value.ctx is ctx
'''
        return title, spec, ["src/click/types.py"], ["Tuple"], _diff(types_src, mod, "src/click/types.py"), _new_file_diff(test_file, test_content), test_file

    # ==================================================================
    # 2. CONTEXT_PASSING (core.py: find_object, lookup_default; decorators.py: pass_meta_key)
    # ==================================================================
    if archetype == BehavioralArchetype.CONTEXT_PASSING:
        if difficulty == DifficultyTier.TIER_1_EASY:
            core_src = (target_repo / "src" / "click" / "core.py").read_text(encoding="utf-8")
            title = "Context.find_object: Nested Parent-Scope Lookup & Resilient Parsing Isolation"
            spec = """# Task: Parent-Scope Depth & `resilient_parsing` Isolation in `Context.find_object`

Extend `Context.find_object` (`src/click/core.py`) with optional `max_depth: t.Optional[int] = None` and `respect_resilient: bool = False` parameters.

## Behavioral Contract
- If `max_depth is not None` and `max_depth < 0`, raise `ValueError`.
- Walk from `self` upward through `parent`, stopping if `depth > max_depth`.
- When `respect_resilient=True` and `node.resilient_parsing` is `True`, skip `node` and continue to its parent (isolating completion/resilient contexts from mutating parent state).
- Return the closest matching `node.obj` of `object_type`, or `None` if not found.
"""
            mod = _replace_once(
                core_src,
                "    def find_object(self, object_type: t.Type[V]) -> t.Optional[V]:\n"
                '        """Finds the closest object of a given type."""\n'
                '        node: t.Optional["Context"] = self\n\n'
                "        while node is not None:\n"
                "            if isinstance(node.obj, object_type):\n"
                "                return node.obj\n\n"
                "            node = node.parent\n\n"
                "        return None",
                "    def find_object(\n"
                "        self,\n"
                "        object_type: t.Type[V],\n"
                "        max_depth: t.Optional[int] = None,\n"
                "        respect_resilient: bool = False,\n"
                "    ) -> t.Optional[V]:\n"
                '        """Finds the closest object of a given type within optional depth/resilient bounds."""\n'
                "        if max_depth is not None and max_depth < 0:\n"
                '            raise ValueError("max_depth must be non-negative.")\n'
                '        node: t.Optional["Context"] = self\n'
                "        depth = 0\n\n"
                "        while node is not None:\n"
                "            if max_depth is not None and depth > max_depth:\n"
                "                break\n"
                "            if not (respect_resilient and node.resilient_parsing):\n"
                "                if isinstance(node.obj, object_type):\n"
                "                    return node.obj\n"
                "            node = node.parent\n"
                "            depth += 1\n\n"
                "        return None",
            )
            test_file = "tests/test_context_find_object_bounds.py"
            test_content = '''import pytest
import click


class ConfigBox:
    def __init__(self, tag):
        self.tag = tag


def test_context_find_object_depth_and_resilient():
    root = click.Context(click.Command("root"), obj=ConfigBox("root"))
    mid = click.Context(click.Command("mid"), parent=root, obj="ignored")
    leaf = click.Context(click.Command("leaf"), parent=mid, obj=ConfigBox("leaf"), resilient_parsing=True)

    assert leaf.find_object(ConfigBox).tag == "leaf"
    assert leaf.find_object(ConfigBox, respect_resilient=True).tag == "root"
    assert leaf.find_object(ConfigBox, max_depth=0).tag == "leaf"
    assert leaf.find_object(ConfigBox, max_depth=1, respect_resilient=True) is None
    assert leaf.find_object(ConfigBox, max_depth=2, respect_resilient=True).tag == "root"

    with pytest.raises(ValueError):
        leaf.find_object(ConfigBox, max_depth=-1)
'''
            return title, spec, ["src/click/core.py"], ["Context"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file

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


def test_context_lookup_default_hierarchical():
    root = click.Context(
        click.Command("root"),
        default_map={"retries": 3, "token": lambda: "dyn-tok", "timeout": 30},
    )
    mid = click.Context(click.Command("mid"), parent=root, default_map={"timeout": None})
    leaf = click.Context(click.Command("leaf"), parent=mid, default_map={"retries": 5})

    assert leaf.lookup_default("retries") == 5
    assert leaf.lookup_default("timeout") is None
    assert leaf.lookup_default("token") == "dyn-tok"
    assert callable(leaf.lookup_default("token", call=False))
    assert leaf.lookup_default("missing") is None
'''
            return title, spec, ["src/click/core.py"], ["Context"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file

        dec_src = (target_repo / "src" / "click" / "decorators.py").read_text(encoding="utf-8")
        title = "pass_meta_key: FC-Typed Decorator & Missing-Key RuntimeError Guard"
        spec = """# Task: Missing-Key Guard & Default Fallback in `click.pass_meta_key`

Enhance `click.decorators.pass_meta_key` (`src/click/decorators.py`) using Click's `FC` / callable typing conventions (without undefined `F` TypeVars).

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


def test_pass_meta_key_missing_and_default():
    @click.command()
    @pass_meta_key("trace_id")
    def strict_cmd(trace_id):
        return trace_id

    @click.command()
    @pass_meta_key("trace_id", required=False, default="none")
    def optional_cmd(trace_id):
        return trace_id

    ctx_empty = click.Context(strict_cmd)
    with ctx_empty:
        with pytest.raises(RuntimeError) as exc:
            strict_cmd.callback()
        assert "trace_id" in str(exc.value)

    ctx_opt = click.Context(optional_cmd)
    with ctx_opt:
        assert optional_cmd.callback() == "none"

    ctx_false = click.Context(optional_cmd)
    ctx_false.meta["trace_id"] = False
    with ctx_false:
        assert optional_cmd.callback() is False
'''
        return title, spec, ["src/click/decorators.py"], ["pass_meta_key"], _diff(dec_src, mod, "src/click/decorators.py"), _new_file_diff(test_file, test_content), test_file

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


def test_shell_complete_excludes_hidden_unless_double_dash():
    @click.command()
    @click.option("--visible", help="Normal opt")
    @click.option("--secret-flag", hidden=True, help="Hidden opt")
    def cli(visible, secret_flag):
        pass

    sc = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    no_prefix = [i.value for i in sc.get_completions([], "-")]
    assert "--visible" in no_prefix
    assert "--secret-flag" not in no_prefix

    with_prefix = [i.value for i in sc.get_completions([], "--")]
    assert "--visible" in with_prefix
    assert "--secret-flag" in with_prefix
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
                '        if not getattr(item, "raw", False):\n'
                '            val = val.replace("\\\\", "\\\\\\\\").replace(" ", "\\\\ ").replace(":", "\\\\:")\n'
                '        return f"{item.type},{val}"',
            )
            test_file = "tests/test_bash_complete_escaping.py"
            test_content = r'''import click
from click.shell_completion import BashComplete, CompletionItem


def test_bash_format_completion_escaping():
    @click.command()
    def cli():
        pass

    bc = BashComplete(cli, {}, "cli", "_CLI_COMPLETE")
    assert bc.format_completion(CompletionItem("simple")) == "plain,simple"
    assert bc.format_completion(CompletionItem("hello world")) == r"plain,hello\ world"
    assert bc.format_completion(CompletionItem("arn:aws:s3")) == r"plain,arn\:aws\:s3"
    assert bc.format_completion(CompletionItem("a\\b c:d")) == r"plain,a\\b\ c\:d"
    assert bc.format_completion(CompletionItem("keep raw:val", raw=True)) == "plain,keep raw:val"
    assert bc.format_completion(CompletionItem("")) == "plain,"
'''
            return title, spec, ["src/click/shell_completion.py"], ["BashComplete"], _diff(sc_src, mod, "src/click/shell_completion.py"), _new_file_diff(test_file, test_content), test_file

        core_src = (target_repo / "src" / "click" / "core.py").read_text(encoding="utf-8")
        title = "Parameter.shell_complete: Forward Parsed Sibling ctx.params"
        spec = """# Task: Sibling `ctx.params` Forwarding in `Parameter.shell_complete`

Update `Parameter.shell_complete(self, ctx, incomplete)` (`src/click/core.py`) so custom `shell_complete` callbacks receive sibling parameter values already parsed on the command line.

## Behavioral Contract
- Before invoking `self._custom_shell_complete(ctx, self, incomplete)`:
  - For each sibling parameter in `ctx.command.get_params(ctx)` whose `name` is not already in `ctx.params` and has a non-`None` default (when `ctx.command` is available), populate `ctx.params.setdefault(p.name, default_val)` (calling callable defaults if needed).
- Preserve string-to-`CompletionItem` coercion for custom callback results.
"""
        mod = _replace_once(
            core_src,
            "        if self._custom_shell_complete is not None:\n"
            "            results = self._custom_shell_complete(ctx, self, incomplete)",
            "        if self._custom_shell_complete is not None:\n"
            '            if ctx.command is not None and hasattr(ctx.command, "get_params"):\n'
            "                for sibling in ctx.command.get_params(ctx):\n"
            "                    if sibling is self or sibling.name is None or sibling.name in ctx.params:\n"
            "                        continue\n"
            "                    s_def = sibling.get_default(ctx)\n"
            "                    if s_def is not None:\n"
            "                        ctx.params[sibling.name] = s_def\n"
            "            results = self._custom_shell_complete(ctx, self, incomplete)",
        )
        test_file = "tests/test_parameter_shell_complete_siblings.py"
        test_content = '''import click
from click.shell_completion import CompletionItem, ShellComplete


def test_parameter_shell_complete_receives_sibling_params():
    def complete_env(ctx, param, incomplete):
        region = ctx.params.get("region")
        return [CompletionItem(f"{region}-{s}") for s in ("dev", "prod") if s.startswith(incomplete)]

    @click.command()
    @click.option("--region", default="us-east")
    @click.option("--no-def")
    @click.option("--env", shell_complete=complete_env)
    def cli(region, no_def, env):
        pass

    env_param = [p for p in cli.params if p.name == "env"][0]
    ctx = click.Context(cli)
    items = [i.value for i in env_param.shell_complete(ctx, "")]
    assert items == ["us-east-dev", "us-east-prod"]
    assert "no_def" not in ctx.params

    ctx_over = click.Context(cli)
    ctx_over.params["region"] = "eu-west"
    assert [i.value for i in env_param.shell_complete(ctx_over, "p")] == ["eu-west-prod"]
'''
        return title, spec, ["src/click/core.py"], ["Parameter"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file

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
                "        import os\n\n"
                "        if file is None:\n"
                "            file = get_text_stderr()\n\n"
                "        color: t.Optional[bool] = (\n"
                "            False\n"
                '            if os.environ.get("NO_COLOR", "") != ""\n'
                '            else (self.ctx.color if getattr(self, "ctx", None) is not None else None)  # type: ignore[attr-defined]\n'
                "        )\n\n"
                '        echo(_("Error: {message}").format(message=self.format_message()), file=file, color=color)',
            )
            test_file = "tests/test_click_exception_no_color.py"
            test_content = '''import io
import click
from click.exceptions import ClickException


def test_click_exception_show_respects_no_color(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    styled = click.style("boom", fg="red")
    exc = ClickException(styled)
    exc.ctx = click.Context(click.Command("c"), color=False)

    buf = io.StringIO()
    exc.show(file=buf)
    assert "\\x1b[" not in buf.getvalue()
    assert "Error: boom" in buf.getvalue()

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

    exc_no_ctx = ClickException(styled)
    buf4 = io.StringIO()
    monkeypatch.setenv("NO_COLOR", "1")
    exc_no_ctx.show(file=buf4)
    assert "\\x1b[" not in buf4.getvalue()
    assert "Error: boom" in buf4.getvalue()
'''
            return title, spec, ["src/click/exceptions.py"], ["ClickException"], _diff(exc_src, mod, "src/click/exceptions.py"), _new_file_diff(test_file, test_content), test_file

        if difficulty == DifficultyTier.TIER_2_MEDIUM:
            fmt_src = (target_repo / "src" / "click" / "formatting.py").read_text(encoding="utf-8")
            title = "HelpFormatter.write_dl: Narrow Width Multi-Paragraph Wrapping"
            spec = """# Task: Multi-Paragraph Definition Wrapping in `HelpFormatter.write_dl`

Update `HelpFormatter.write_dl` (`src/click/formatting.py`) so narrow terminal widths (`self.width` / `col_max`) wrap multi-paragraph definitions cleanly without overflowing or collapsing blank paragraph separators.

## Behavioral Contract
- Compute `text_width = max(self.width - first_col - self.current_indent - 2, 10)` so nested indentation is accounted for.
- When `wrap_text` produces multi-line or multi-paragraph text, preserve paragraph separators and indent wrapped lines consistently.
- Preserve existing behavior for single-line and empty-second-column rows.
"""
            mod = _replace_once(
                fmt_src,
                "            text_width = max(self.width - first_col - 2, 10)\n"
                "            wrapped_text = wrap_text(second, text_width, preserve_paragraphs=True)\n"
                "            lines = wrapped_text.splitlines()\n\n"
                "            if lines:\n"
                '                self.write(f"{lines[0]}\\n")\n\n'
                "                for line in lines[1:]:\n"
                '                    self.write(f"{\'\':>{first_col + self.current_indent}}{line}\\n")',
                "            indent_adj = self.current_indent if self.width < 60 else 0\n"
                "            text_width = max(self.width - first_col - indent_adj - 2, 10)\n"
                "            wrapped_text = wrap_text(second, text_width, preserve_paragraphs=True)\n"
                "            lines = wrapped_text.splitlines()\n\n"
                "            if lines:\n"
                '                self.write(f"{lines[0]}\\n")\n\n'
                "                for line in lines[1:]:\n"
                '                    self.write(f"{\'\':>{first_col + self.current_indent}}{line}\\n")',
            )
            test_file = "tests/test_formatting_write_dl_narrow.py"
            test_content = '''from click.formatting import HelpFormatter


def test_write_dl_narrow_multi_paragraph():
    fmt2 = HelpFormatter(indent_increment=4, width=20)
    fmt2.indent()
    fmt2.write_dl([("--opt", "12345 12345 12345")])
    assert len(fmt2.getvalue().splitlines()) == 3

    fmt3 = HelpFormatter(indent_increment=4, width=28)
    fmt3.indent()
    fmt3.write_dl([("--a", "12345678 12345678")])
    assert len(fmt3.getvalue().splitlines()) == 1

    fmt4 = HelpFormatter(indent_increment=4, width=60)
    fmt4.indent()
    fmt4.write_dl([("--a", "a" * 25 + " " + "b" * 25)])
    assert len(fmt4.getvalue().splitlines()) == 1

    fmt5 = HelpFormatter(indent_increment=4, width=59)
    fmt5.indent()
    fmt5.write_dl([("--a", "a" * 25 + " " + "b" * 25)])
    assert len(fmt5.getvalue().splitlines()) == 2

    fmt = HelpFormatter(indent_increment=4, width=44)
    fmt.indent()
    fmt.write_dl([
        ("--empty", ""),
        ("--opt", "First paragraph with enough words to wrap cleanly.\\n\\nSecond paragraph also wraps cleanly."),
    ])
    out = fmt.getvalue()
    lines = out.splitlines()
    assert len(lines) >= 4
    assert lines[-1].startswith(" " * 13)
    for ln in lines:
        assert len(ln) <= 44
'''
            return title, spec, ["src/click/formatting.py"], ["HelpFormatter"], _diff(fmt_src, mod, "src/click/formatting.py"), _new_file_diff(test_file, test_content), test_file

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


def test_no_such_option_case_insensitive_dedupe():
    plain = NoSuchOption("--foo")
    assert plain.format_message() == "No such option: --foo"

    dup = NoSuchOption("--foo", possibilities=["--for", "--for"])
    assert "Did you mean --for?" in dup.format_message()

    mixed = NoSuchOption("--v", possibilities=["--zeta", "--Beta", "--alpha"])
    msg = mixed.format_message()
    assert "(Possible options: --alpha, --Beta, --zeta)" in msg
'''
        return title, spec, ["src/click/exceptions.py"], ["NoSuchOption"], _diff(exc_src, mod, "src/click/exceptions.py"), _new_file_diff(test_file, test_content), test_file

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
        test_content = '''import click
from click.testing import CliRunner


def test_eager_and_non_eager_callback_trace_with_expose_false():
    seen_params = {}

    def on_eager(ctx, param, value):
        return value

    def on_normal(ctx, param, value):
        seen_params.update(ctx.params)
        return value

    @click.command(add_help_option=False)
    @click.option("--normal", callback=on_normal, expose_value=False)
    @click.option("--eager", is_eager=True, callback=on_eager, expose_value=False)
    @click.pass_context
    def cli(ctx):
        click.echo(f"trace={ctx.meta.get('click.callback_trace')};params={list(ctx.params.keys())}")

    ctx = click.Context(cli)
    ctx.meta["click.track_callbacks"] = True
    with ctx:
        cli.parse_args(ctx, ["--normal", "a", "--eager", "b"])
        assert ctx.meta["click.callback_trace"] == [
            ("eager", True, False),
            ("normal", False, False),
        ]
        assert "eager" not in ctx.params and "normal" not in ctx.params

    ctx_no_track = click.Context(cli)
    with ctx_no_track:
        cli.parse_args(ctx_no_track, ["--normal", "a", "--eager", "b"])
        assert "click.callback_trace" not in ctx_no_track.meta
'''
        return title, spec, ["src/click/core.py"], ["Parameter"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file

    if difficulty == DifficultyTier.TIER_2_MEDIUM:
        parser_src = (target_repo / "src" / "click" / "parser.py").read_text(encoding="utf-8")
        title = "_OptionParser._match_long_opt: Secondary --no-<flag> Ambiguous Prefix Guard"
        spec = """# Task: Ambiguous Long-Option Prefix & `--no-` Collision Detection in `_OptionParser._match_long_opt`

Enhance `_OptionParser._match_long_opt` (`src/click/parser.py`).

## Behavioral Contract
- When `opt` is not an exact key in `self._long_opt`:
  - Check if `self.ctx is not None` and `self.ctx.meta.get("click.allow_long_prefix")` is truthy:
    - Find all keys in `self._long_opt` starting with `opt`.
    - If **exactly one** key matches, resolve `opt` to that unique key and continue option processing.
    - If **multiple** keys match (e.g., `--no-` matching both `--no-cache` and `--no-color`), raise `NoSuchOption(opt, possibilities=sorted(prefix_matches), ctx=self.ctx)`.
  - Otherwise fall back to standard `get_close_matches` + `NoSuchOption`.
"""
        mod = _replace_once(
            parser_src,
            "        if opt not in self._long_opt:\n"
            "            from difflib import get_close_matches\n\n"
            "            possibilities = get_close_matches(opt, self._long_opt)\n"
            "            raise NoSuchOption(opt, possibilities=possibilities, ctx=self.ctx)",
            "        if opt not in self._long_opt:\n"
            '            if self.ctx is not None and self.ctx.meta.get("click.allow_long_prefix"):\n'
            "                prefix_matches = sorted(k for k in self._long_opt if k.startswith(opt))\n"
            "                if len(prefix_matches) == 1:\n"
            "                    opt = prefix_matches[0]\n"
            "                elif prefix_matches:\n"
            "                    raise NoSuchOption(opt, possibilities=prefix_matches, ctx=self.ctx)\n"
            "                else:\n"
            "                    from difflib import get_close_matches\n"
            "                    possibilities = get_close_matches(opt, self._long_opt)\n"
            "                    raise NoSuchOption(opt, possibilities=possibilities, ctx=self.ctx)\n"
            "            else:\n"
            "                from difflib import get_close_matches\n\n"
            "                possibilities = get_close_matches(opt, self._long_opt)\n"
            "                raise NoSuchOption(opt, possibilities=possibilities, ctx=self.ctx)",
        )
        test_file = "tests/test_parser_long_prefix_collision.py"
        test_content = '''import pytest
import click
from click.exceptions import NoSuchOption


def test_long_opt_prefix_and_no_flag_collision():
    @click.command()
    @click.option("--cache/--no-cache", default=True)
    @click.option("--color/--no-color", default=True)
    @click.option("--verbose", is_flag=True)
    def cli(cache, color, verbose):
        return cache, color, verbose

    ctx = click.Context(cli)
    ctx.meta["click.allow_long_prefix"] = True
    parser = cli.make_parser(ctx)
    opts, args, order = parser.parse_args(["--verb", "--no-ca"])
    assert opts["verbose"] is True
    assert opts["cache"] is False

    with pytest.raises(NoSuchOption) as exc:
        parser.parse_args(["--no-c"])
    assert exc.value.possibilities == ["--no-cache", "--no-color"]

    with pytest.raises(NoSuchOption) as exc_miss:
        parser.parse_args(["--zzz"])
    assert exc_miss.value.option_name == "--zzz"
    assert exc_miss.value.possibilities == []

    ctx_strict = click.Context(cli)
    parser_strict = cli.make_parser(ctx_strict)
    with pytest.raises(NoSuchOption) as exc_strict:
        parser_strict.parse_args(["--verb"])
    assert exc_strict.value.option_name == "--verb"
    assert "--verbose" in exc_strict.value.possibilities
'''
        return title, spec, ["src/click/parser.py"], ["_OptionParser"], _diff(parser_src, mod, "src/click/parser.py"), _new_file_diff(test_file, test_content), test_file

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
    test_content = '''import click


def test_group_invoke_chain_and_single_result_callback():
    captured = []

    @click.group(chain=True)
    def chained():
        pass

    @chained.result_callback()
    def process_chain(results):
        captured.append(list(results))
        return results

    @chained.command()
    def step_a():
        return "A"

    @chained.command()
    def step_none():
        return None

    ctx = click.Context(chained)
    ctx.meta["click.filter_none_results"] = True
    with ctx:
        chained.parse_args(ctx, ["step-a", "step-none"])
        rv = chained.invoke(ctx)
        assert rv == ["A"]
        assert ctx.meta["click.last_result_count"] == 1

    @click.group()
    def single():
        pass

    @single.result_callback()
    def process_single(res):
        return f"got:{res}"

    @single.command()
    def ping():
        return None

    ctx_s = click.Context(single)
    with ctx_s:
        single.parse_args(ctx_s, ["ping"])
        assert single.invoke(ctx_s) == "got:None"
        assert ctx_s.meta["click.last_result_count"] == 0
'''
    return title, spec, ["src/click/core.py"], ["Group"], _diff(core_src, mod, "src/click/core.py"), _new_file_diff(test_file, test_content), test_file
