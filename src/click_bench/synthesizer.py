"""Feature-development task synthesizer and difflib patch builder."""

from __future__ import annotations

import datetime
import difflib
import json
import os
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from click_bench.ast_analyzer import ClickASTAnalyzer
from click_bench.config import (
    BehavioralArchetype,
    DifficultyTier,
    PipelineConfig,
    TaskCandidate,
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

    def __init__(self, config: PipelineConfig, analyzer: Optional[ClickASTAnalyzer] = None):
        self.config = config
        self.analyzer = analyzer or ClickASTAnalyzer(config.target_repo)
        self.patch_builder = PatchBuilder()

    def generate_task(
        self,
        task_id: str,
        archetype: BehavioralArchetype,
        difficulty: DifficultyTier,
        seed: int,
    ) -> TaskCandidate:
        """Generate a realistic feature development task for click."""
        rng = get_rng(seed)
        anchor_info = self.analyzer.sample_anchor(archetype, difficulty, rng)

        generator_methods = {
            BehavioralArchetype.OPTION_ARGUMENT_EXTENSIONS: self._synth_option_argument,
            BehavioralArchetype.CONTEXT_INVOCATION_FLOW: self._synth_context_flow,
            BehavioralArchetype.FORMATTING_STYLING_OUTPUT: self._synth_formatting_styling,
            BehavioralArchetype.TYPES_COERCION_PROTOCOLS: self._synth_types_coercion,
            BehavioralArchetype.SHELL_COMPLETION_INTROSPECTION: self._synth_shell_introspection,
        }

        synth_fn = generator_methods[archetype]
        title, spec, target_files, target_symbols, solution_patch, test_patch, test_file = synth_fn(
            difficulty, anchor_info, rng, seed
        )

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
            seed=seed,
            created_at=created_at,
        )

    def synthesize_suite(
        self,
        count: int = 5,
        seed: int = 42,
        archetypes: Optional[List[BehavioralArchetype]] = None,
        tiers: Optional[List[DifficultyTier]] = None,
    ) -> List[TaskCandidate]:
        """Synthesize a balanced suite of feature development tasks."""
        archetypes = archetypes or list(BehavioralArchetype)
        tiers = tiers or list(DifficultyTier)

        candidates: List[TaskCandidate] = []
        for i in range(count):
            task_id = f"task_{i + 1:03d}"
            arch = archetypes[i % len(archetypes)]
            tier = tiers[(i // len(archetypes)) % len(tiers)]
            task_seed = seed + i * 100

            task = self.generate_task(task_id, arch, tier, task_seed)
            self.save_candidate(task)
            candidates.append(task)

        return candidates

    # -------------------------------------------------------------------------
    # 1. OPTION_ARGUMENT_EXTENSIONS
    # -------------------------------------------------------------------------
    def _synth_option_argument(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        core_py_path = self.config.target_repo / "src" / "click" / "core.py"
        core_src = core_py_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Mutually Exclusive Options via mutually_exclusive parameter"
            spec = """# Feature: Mutually Exclusive Options Support

## Context & Motivation
CLI users frequently need options that cannot be used together (e.g. `--json` vs `--plain`, or `--dry-run` vs `--force`). Currently, developers must manually check `ctx.params` inside command callbacks.

## Requirements
1. Add an optional `mutually_exclusive` parameter to `click.Option` (`src/click/core.py`).
   - Signature in `Option.__init__`: `mutually_exclusive: Optional[Sequence[str]] = None`
   - Store as `self.mutually_exclusive = list(mutually_exclusive or [])`
2. In `Parameter.handle_parse_result`, after resolving and exposing the value:
   - Check if `getattr(self, "mutually_exclusive", None)` has entries and `value` is truthy:
   - If any conflicting option name in `self.mutually_exclusive` is already in `ctx.params` with a truthy value:
     Raise `click.UsageError(f"Option '{self.name}' is mutually exclusive with '{conflict}'.")`.
3. Ensure backward compatibility: when `mutually_exclusive` is omitted or empty, behavior remains completely unchanged.
"""
            mod_code = core_src.replace(
                "show_choices: bool = True,\n        show_envvar: bool = False,\n        **attrs: t.Any,",
                "show_choices: bool = True,\n        show_envvar: bool = False,\n        mutually_exclusive: t.Optional[t.Sequence[str]] = None,\n        **attrs: t.Any,",
            )
            mod_code = self._insert_after(
                mod_code,
                "self.hide_input = hide_input\n        self.hidden = hidden",
                "\n        self.mutually_exclusive = list(mutually_exclusive or [])",
            )
            conflict_check = """
        if getattr(self, "mutually_exclusive", None) and value:
            for conflict in self.mutually_exclusive:
                if ctx.params.get(conflict):
                    raise UsageError(
                        f"Option '{self.name}' is mutually exclusive with '{conflict}'."
                    )
"""
            mod_code = self._insert_after(
                mod_code,
                "ctx.params[self.name] = value  # type: ignore",
                conflict_check,
            )

            test_src = """import click
from click.testing import CliRunner

def test_mutually_exclusive_options():
    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["as_plain"])
    @click.option("--plain", "as_plain", is_flag=True, mutually_exclusive=["as_json"])
    def cli(as_json, as_plain):
        click.echo(f"json={as_json}, plain={as_plain}")

    runner = CliRunner()
    
    # Passing single flag works cleanly
    res1 = runner.invoke(cli, ["--json"])
    assert res1.exit_code == 0
    assert "json=True, plain=False" in res1.output

    res2 = runner.invoke(cli, ["--plain"])
    assert res2.exit_code == 0
    assert "json=False, plain=True" in res2.output

    # Passing both flags raises UsageError
    res3 = runner.invoke(cli, ["--json", "--plain"])
    assert res3.exit_code != 0
    assert "is mutually exclusive with" in res3.output
"""
            solution_patch = self.patch_builder.create_unified_diff(core_src, mod_code, "src/click/core.py")
            test_file = "tests/test_feature_mutually_exclusive.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/core.py"], ["Option", "Parameter"], solution_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Conditional Required Option via required_if Parameter"
            spec = """# Feature: Conditional Required Options (required_if)

## Requirements
1. Add `required_if: Optional[Tuple[str, Any]] = None` to `click.Option` in `src/click/core.py`.
2. In `Parameter.handle_parse_result`, if `getattr(self, "required_if", None)` is specified:
   - Tuple format: `(other_param_name, expected_value)`
   - If `ctx.params.get(other_param_name) == expected_value` and value is None:
     Raise `click.MissingParameter(ctx=ctx, param=self, message=f"'{self.name}' is required when '{other_param_name}' is '{expected_value}'.")`
"""
            mod_code = core_src.replace(
                "show_choices: bool = True,\n        show_envvar: bool = False,\n        **attrs: t.Any,",
                "show_choices: bool = True,\n        show_envvar: bool = False,\n        required_if: t.Optional[t.Tuple[str, t.Any]] = None,\n        **attrs: t.Any,",
            )
            mod_code = self._insert_after(
                mod_code,
                "self.hide_input = hide_input\n        self.hidden = hidden",
                "\n        self.required_if = required_if",
            )
            req_check = """
        if getattr(self, "required_if", None) and value is None:
            dep_name, dep_val = self.required_if
            if ctx.params.get(dep_name) == dep_val:
                raise MissingParameter(
                    ctx=ctx,
                    param=self,
                    message=f"'{self.name}' is required when '{dep_name}' is '{dep_val}'.",
                )
"""
            mod_code = self._insert_after(
                mod_code,
                "ctx.params[self.name] = value  # type: ignore",
                req_check,
            )
            test_src = """import click
from click.testing import CliRunner

def test_required_if_option():
    @click.command()
    @click.option("--output-format", type=click.Choice(["json", "csv", "table"]), default="table")
    @click.option("--schema-file", required_if=("output_format", "json"))
    def cli(output_format, schema_file):
        click.echo(f"format={output_format}, schema={schema_file}")

    runner = CliRunner()
    
    # Table format does not require schema-file
    res = runner.invoke(cli, ["--output-format", "table"])
    assert res.exit_code == 0
    assert "format=table" in res.output

    # JSON format requires schema-file
    res_err = runner.invoke(cli, ["--output-format", "json"])
    assert res_err.exit_code != 0
    assert "is required when 'output_format' is 'json'" in res_err.output

    # JSON format with schema-file succeeds
    res_ok = runner.invoke(cli, ["--output-format", "json", "--schema-file", "schema.json"])
    assert res_ok.exit_code == 0
    assert "schema=schema.json" in res_ok.output
"""
            solution_patch = self.patch_builder.create_unified_diff(core_src, mod_code, "src/click/core.py")
            test_file = "tests/test_feature_required_if.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/core.py"], ["Option", "Parameter"], solution_patch, test_patch, test_file

        else:  # TIER_3_HARD
            title = "Dependent Options Chain with depends_on Validation"
            spec = """# Feature: Dependent Options Chain with depends_on Validation

## Requirements
1. Add `depends_on: Optional[Sequence[str]] = None` to `click.Option` in `src/click/core.py`.
2. In `Parameter.handle_parse_result`, if `getattr(self, "depends_on", None)` is specified and `value` is truthy:
   - For each dependency name in `self.depends_on`:
     If not `ctx.params.get(dep)`:
       Raise `click.UsageError(f"Option '{self.name}' requires '--{dep}' to be specified.")`
"""
            mod_code = core_src.replace(
                "show_choices: bool = True,\n        show_envvar: bool = False,\n        **attrs: t.Any,",
                "show_choices: bool = True,\n        show_envvar: bool = False,\n        depends_on: t.Optional[t.Sequence[str]] = None,\n        **attrs: t.Any,",
            )
            mod_code = self._insert_after(
                mod_code,
                "self.hide_input = hide_input\n        self.hidden = hidden",
                "\n        self.depends_on = list(depends_on or [])",
            )
            chain_check = """
        if getattr(self, "depends_on", None) and value:
            for dep in self.depends_on:
                if not ctx.params.get(dep):
                    raise UsageError(f"Option '{self.name}' requires '--{dep}' to be specified.")
"""
            mod_code = self._insert_after(
                mod_code,
                "ctx.params[self.name] = value  # type: ignore",
                chain_check,
            )
            test_src = """import click
from click.testing import CliRunner

def test_dependent_options_chain():
    @click.command()
    @click.option("--auth", is_flag=True)
    @click.option("--token", depends_on=["auth"])
    def cli(auth, token):
        click.echo(f"auth={auth}, token={token}")

    runner = CliRunner()
    
    # Token without auth fails
    res1 = runner.invoke(cli, ["--token", "secret123"])
    assert res1.exit_code != 0
    assert "requires '--auth'" in res1.output

    # Auth + valid token passes
    res2 = runner.invoke(cli, ["--auth", "--token", "secret123"])
    assert res2.exit_code == 0
    assert "token=secret123" in res2.output
"""
            solution_patch = self.patch_builder.create_unified_diff(core_src, mod_code, "src/click/core.py")
            test_file = "tests/test_feature_dependent_options.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/core.py"], ["Option", "Parameter"], solution_patch, test_patch, test_file

    # -------------------------------------------------------------------------
    # 2. CONTEXT_INVOCATION_FLOW
    # -------------------------------------------------------------------------
    def _synth_context_flow(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        core_py_path = self.config.target_repo / "src" / "click" / "core.py"
        core_src = core_py_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Context Error Callbacks via call_on_error"
            spec = """# Feature: Context Error Callbacks (call_on_error)

## Motivation
Click provides `call_on_close` which triggers unconditionally on context teardown. However, CLI developers frequently need error-specific hooks (e.g. error reporting, logging, telemetry) that execute only when an exception occurs during callback execution.

## Requirements
1. In `Context.__init__` (`src/click/core.py`), initialize `self._error_callbacks: List[Callable[[Context, Exception], Any]] = []`.
2. Add method `Context.call_on_error(self, f: Callable[..., Any]) -> Callable[..., Any]`:
   - Appends callback to `self._error_callbacks`.
   - Returns `f` for decorator usage.
3. In `Context.invoke`:
   - Catch unhandled exceptions around `__callback(*args, **kwargs)`.
   - When an exception occurs, invoke each registered callback as `cb(__self, exc)` before re-raising.
"""
            mod_code = self._insert_after(
                core_src,
                'self._meta: t.Dict[str, t.Any] = getattr(parent, "meta", {})',
                "\n        self._error_callbacks: t.List[t.Callable[..., t.Any]] = []",
            )
            callback_methods = """
    def call_on_error(self, f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:
        \"\"\"Register a callback to be called if an error occurs during execution.\"\"\"
        self._error_callbacks.append(f)
        return f
"""
            mod_code = self._insert_after(
                mod_code,
                "return self._exit_stack.callback(f)",
                callback_methods,
            )
            old_invoke_block = """        with augment_usage_errors(__self):
            with ctx:
                return __callback(*args, **kwargs)"""
            new_invoke_block = """        with augment_usage_errors(__self):
            with ctx:
                try:
                    return __callback(*args, **kwargs)
                except Exception as exc:
                    for cb in __self._error_callbacks:
                        try:
                            cb(__self, exc)
                        except Exception:
                            pass
                    raise"""
            mod_code = mod_code.replace(old_invoke_block, new_invoke_block)

            test_src = """import click
from click.testing import CliRunner

def test_context_call_on_error():
    caught_errors = []

    @click.command(name="failing_cli")
    @click.pass_context
    def failing_cli(ctx):
        @ctx.call_on_error
        def on_err(ctx, exc):
            caught_errors.append(f"{ctx.command.name}:{type(exc).__name__}")

        assert callable(on_err)
        raise RuntimeError("Service failure")

    runner = CliRunner()
    res = runner.invoke(failing_cli)
    assert res.exit_code != 0
    assert caught_errors == ["failing_cli:RuntimeError"]
"""
            solution_patch = self.patch_builder.create_unified_diff(core_src, mod_code, "src/click/core.py")
            test_file = "tests/test_feature_context_error_callbacks.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/core.py"], ["Context"], solution_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Context Scoped Meta Context Manager (Context.scoped)"
            spec = """# Feature: Scoped Context Metadata Manager (Context.scoped)

## Requirements
1. Add context manager method `Context.scoped(self, **kwargs: Any)` to `src/click/core.py`.
2. Temporarily updates `ctx.meta` with `kwargs` during the `with` block, and restores original values on exit.
"""
            scoped_method = """
    def scoped(self, **kwargs: t.Any) -> t.Iterator[None]:
        \"\"\"Context manager to temporarily override ctx.meta keys.\"\"\"
        import contextlib
        @contextlib.contextmanager
        def _scoped():
            saved = {k: self._meta.get(k) for k in kwargs}
            had = {k: (k in self._meta) for k in kwargs}
            self._meta.update(kwargs)
            try:
                yield
            finally:
                for k in kwargs:
                    if had[k]:
                        self._meta[k] = saved[k]
                    else:
                        self._meta.pop(k, None)
        return _scoped()
"""
            mod_code = self._insert_after(
                core_src,
                "return self._exit_stack.callback(f)",
                scoped_method,
            )
            test_src = """import click
from click.testing import CliRunner

def test_context_scoped_meta():
    observed = []

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.meta["env"] = "production"
        observed.append(f"init:{ctx.meta.get('env')}")
        
        with ctx.scoped(env="staging", temp_id=42):
            observed.append(f"inner:{ctx.meta.get('env')}:{ctx.meta.get('temp_id')}")
            
        observed.append(f"outer:{ctx.meta.get('env')}:{ctx.meta.get('temp_id')}")

    runner = CliRunner()
    res = runner.invoke(cli)
    assert res.exit_code == 0
    assert observed == ["init:production", "inner:staging:42", "outer:production:None"]
"""
            solution_patch = self.patch_builder.create_unified_diff(core_src, mod_code, "src/click/core.py")
            test_file = "tests/test_feature_context_scoped.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/core.py"], ["Context"], solution_patch, test_patch, test_file

        else:  # TIER_3_HARD
            title = "Context Execution Result Interceptor Pipeline"
            spec = """# Feature: Context Execution Result Interceptors

## Requirements
1. Add `Context.add_result_interceptor(self, fn: Callable[[Context, Any], Any]) -> None`.
2. Intercept and transform the return value of `Context.invoke`.
"""
            interceptor_init = "\n        self._result_interceptors: t.List[t.Callable[..., t.Any]] = []"
            mod_code = self._insert_after(
                core_src,
                'self._meta: t.Dict[str, t.Any] = getattr(parent, "meta", {})',
                interceptor_init,
            )
            interceptor_method = """
    def add_result_interceptor(self, fn: t.Callable[..., t.Any]) -> None:
        \"\"\"Register a return value transformation interceptor.\"\"\"
        self._result_interceptors.append(fn)
"""
            mod_code = self._insert_after(
                mod_code,
                "return self._exit_stack.callback(f)",
                interceptor_method,
            )
            old_invoke = "return __callback(*args, **kwargs)"
            new_invoke = """rv = __callback(*args, **kwargs)
                for interceptor in __self._result_interceptors:
                    rv = interceptor(__self, rv)
                return rv"""
            mod_code = mod_code.replace(old_invoke, new_invoke)

            test_src = """import click
from click.testing import CliRunner

def test_context_result_interceptors():
    received = []

    def interceptor(ctx, res):
        received.append((ctx.command.name, res))
        return f"intercepted_{res}"

    @click.command(name="my_cmd")
    @click.pass_context
    def cli(ctx):
        ctx.add_result_interceptor(interceptor)
        return "data"

    runner = CliRunner()
    res = runner.invoke(cli, standalone_mode=False)
    assert res.exit_code == 0
    assert res.return_value == "intercepted_data"
    assert received == [("my_cmd", "data")]
"""
            solution_patch = self.patch_builder.create_unified_diff(core_src, mod_code, "src/click/core.py")
            test_file = "tests/test_feature_result_interceptors.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/core.py"], ["Context"], solution_patch, test_patch, test_file

    # -------------------------------------------------------------------------
    # 3. FORMATTING_STYLING_OUTPUT
    # -------------------------------------------------------------------------
    def _synth_formatting_styling(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        fmt_py_path = self.config.target_repo / "src" / "click" / "formatting.py"
        fmt_src = fmt_py_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "HelpFormatter Boxed Text Banner Formatter (write_box)"
            spec = """# Feature: HelpFormatter Boxed Text Banner Formatter (write_box)

## Requirements
1. Add method `write_box(self, text: str, title: Optional[str] = None) -> None` to `HelpFormatter` in `src/click/formatting.py`.
2. Format:
   - Calculate maximum line length of `text.splitlines()`.
   - Wrap with border:
     - Top border: `+---...---+` (or `+- [ Title ] ---+` if title is provided)
     - Side borders: `| line |`
     - Bottom border: `+---...---+`
3. Write rendered box to buffer via `self.write(box_str)`.
"""
            target_anchor = "    def write_paragraph(self) -> None:\n        \"\"\"Writes a paragraph into the buffer.\"\"\"\n        if self.buffer:\n            self.write(\"\\n\")"
            box_method = """

    def write_box(
        self,
        text: str,
        title: t.Optional[str] = None,
    ) -> None:
        \"\"\"Render text inside an ASCII framed box.\"\"\"
        lines = text.splitlines() or [""]
        max_len = max(len(line) for line in lines)
        if title:
            max_len = max(max_len, len(title) + 6)
        
        inner_width = max_len + 2
        top = f"+-{f' [ {title} ] ' if title else ''}".ljust(inner_width + 1, "-") + "+"
        bottom = "+" + ("-" * inner_width) + "+"
        
        box_lines = [top]
        for line in lines:
            box_lines.append(f"| {line.ljust(max_len)} |")
        box_lines.append(bottom)
        
        self.write("\\n".join(box_lines) + "\\n")"""
            mod_code = self._insert_after(fmt_src, target_anchor, box_method)

            test_src = """from click.formatting import HelpFormatter

def test_help_formatter_write_box():
    fmt = HelpFormatter()
    fmt.write_box("Hello World\\nWelcome to Click", title="Notice")
    out = fmt.getvalue()
    
    assert "+- [ Notice ]" in out
    assert "| Hello World" in out
    assert "| Welcome to Click" in out
    assert out.endswith("+\\n")
"""
            solution_patch = self.patch_builder.create_unified_diff(fmt_src, mod_code, "src/click/formatting.py")
            test_file = "tests/test_feature_write_box.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/formatting.py"], ["HelpFormatter"], solution_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "HelpFormatter Structured Key-Value Grid (write_grid)"
            spec = """# Feature: HelpFormatter Key-Value Grid Formatter (write_grid)

## Requirements
1. Add `write_grid(self, rows: Sequence[Tuple[str, str]], col_spacing: int = 4) -> None` to `HelpFormatter`.
2. Format columns evenly based on maximum left-column width, with current indentation.
"""
            target_anchor = "    def write_paragraph(self) -> None:\n        \"\"\"Writes a paragraph into the buffer.\"\"\"\n        if self.buffer:\n            self.write(\"\\n\")"
            grid_method = """

    def write_grid(
        self,
        rows: t.Sequence[t.Tuple[str, str]],
        col_spacing: int = 4,
    ) -> None:
        \"\"\"Format aligned key-value pairs in columns.\"\"\"
        if not rows:
            return
        col1_w = max(len(r[0]) for r in rows)
        indent = " " * self.current_indent
        spacing = " " * col_spacing
        for k, v in rows:
            self.write(f"{indent}{k.ljust(col1_w)}{spacing}{v}\\n")"""
            mod_code = self._insert_after(fmt_src, target_anchor, grid_method)

            test_src = """from click.formatting import HelpFormatter

def test_help_formatter_write_grid():
    fmt = HelpFormatter()
    fmt.indent()
    fmt.write_grid([
        ("user", "System username"),
        ("timeout", "Network socket timeout in seconds"),
    ])
    out = fmt.getvalue()
    lines = out.splitlines()
    assert len(lines) == 2
    assert "user" in lines[0] and "System username" in lines[0]
    assert "timeout" in lines[1] and "socket timeout" in lines[1]
"""
            solution_patch = self.patch_builder.create_unified_diff(fmt_src, mod_code, "src/click/formatting.py")
            test_file = "tests/test_feature_write_grid.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/formatting.py"], ["HelpFormatter"], solution_patch, test_patch, test_file

        else:  # TIER_3_HARD
            title = "HelpFormatter Raw Text Section Bypass (write_raw_section)"
            spec = """# Feature: HelpFormatter Raw Text Section Bypass (write_raw_section)

## Requirements
1. Add `write_raw_section(self, name: str, raw_content: str) -> None` to `HelpFormatter`.
2. Formats a section heading and writes unmodified raw content preserving exact user formatting.
"""
            target_anchor = "    def write_paragraph(self) -> None:\n        \"\"\"Writes a paragraph into the buffer.\"\"\"\n        if self.buffer:\n            self.write(\"\\n\")"
            raw_sec_method = """

    def write_raw_section(self, name: str, raw_content: str) -> None:
        \"\"\"Writes a section with unformatted raw content.\"\"\"
        self.write_heading(name)
        indent = " " * self.current_indent
        for line in raw_content.splitlines():
            self.write(f"{indent}{line}\\n")"""
            mod_code = self._insert_after(fmt_src, target_anchor, raw_sec_method)

            test_src = """from click.formatting import HelpFormatter

def test_help_formatter_raw_section():
    fmt = HelpFormatter()
    raw = "  --line1: value\\n    --line2: nested"
    fmt.write_raw_section("Custom Config", raw)
    out = fmt.getvalue()
    assert "Custom Config:" in out
    assert "  --line1: value" in out
"""
            solution_patch = self.patch_builder.create_unified_diff(fmt_src, mod_code, "src/click/formatting.py")
            test_file = "tests/test_feature_raw_section.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/formatting.py"], ["HelpFormatter"], solution_patch, test_patch, test_file

    # -------------------------------------------------------------------------
    # 4. TYPES_COERCION_PROTOCOLS
    # -------------------------------------------------------------------------
    def _synth_types_coercion(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        types_py_path = self.config.target_repo / "src" / "click" / "types.py"
        types_src = types_py_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Regex-Validated String ParamType (RegexParamType)"
            spec = """# Feature: Regex-Validated String ParamType (RegexParamType)

## Requirements
1. Add `RegexParamType` class subclassing `ParamType` to `src/click/types.py`.
   - Constructor: `__init__(self, pattern: str, flags: int = 0, name: Optional[str] = None)`
   - Compile pattern with `re.compile(pattern, flags)`.
   - Name attribute defaults to `"regex"`.
2. Implement `convert(self, value: Any, param: Optional[Parameter], ctx: Optional[Context]) -> str`:
   - If `self.compiled.fullmatch(str(value))` is None:
     `self.fail(f"Value '{value}' does not match regex pattern '{self.pattern}'.", param, ctx)`
   - Return matched value.
3. Export alias `Regex = RegexParamType` in `types.py`.
"""
            regex_class = """

class RegexParamType(ParamType):
    \"\"\"A parameter type that validates string values against a regular expression.\"\"\"
    name = "regex"

    def __init__(
        self,
        pattern: str,
        flags: int = 0,
        name: t.Optional[str] = None,
    ) -> None:
        import re
        self.pattern = pattern
        self.compiled = re.compile(pattern, flags)
        if name is not None:
            self.name = name

    def convert(
        self,
        value: t.Any,
        param: t.Optional["Parameter"],
        ctx: t.Optional["Context"],
    ) -> str:
        s_val = str(value)
        if not self.compiled.fullmatch(s_val):
            self.fail(
                f"Value '{value}' does not match regex pattern '{self.pattern}'.",
                param,
                ctx,
            )
        return s_val


Regex = RegexParamType
"""
            mod_code = types_src + regex_class
            test_src = """import click
from click.testing import CliRunner

def test_regex_param_type():
    default_type = click.types.Regex(r"\\w+")
    assert default_type.name == "regex"

    semver_type = click.types.Regex(r"\\d+\\.\\d+\\.\\d+", name="semver")

    @click.command()
    @click.option("--release", type=semver_type)
    def cli(release):
        click.echo(f"release={release}")

    runner = CliRunner()
    
    # Matching value passes
    res1 = runner.invoke(cli, ["--release", "1.2.3"])
    assert res1.exit_code == 0
    assert "release=1.2.3" in res1.output

    # Non-matching value fails
    res2 = runner.invoke(cli, ["--release", "alpha"])
    assert res2.exit_code != 0
    assert "does not match regex pattern" in res2.output
"""
            solution_patch = self.patch_builder.create_unified_diff(types_src, mod_code, "src/click/types.py")
            test_file = "tests/test_feature_regex_param_type.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/types.py"], ["ParamType", "Regex"], solution_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Bounded Numeric Range ParamType (BoundedNumber)"
            spec = """# Feature: Bounded Numeric Range ParamType (BoundedNumber)

## Requirements
1. Add `BoundedNumber` subclassing `ParamType` in `src/click/types.py`.
   - Arguments: `min_val: Optional[float] = None`, `max_val: Optional[float] = None`, `num_type: type = int`.
2. Convert value to `self.num_type`.
3. If `< min_val` or `> max_val`, raise `self.fail()`.
"""
            bounded_class = """

class BoundedNumber(ParamType):
    \"\"\"Validate numeric value falls within inclusive min and max bounds.\"\"\"
    name = "bounded_number"

    def __init__(
        self,
        min_val: t.Optional[float] = None,
        max_val: t.Optional[float] = None,
        num_type: t.Type = int,
    ) -> None:
        self.min_val = min_val
        self.max_val = max_val
        self.num_type = num_type

    def convert(
        self,
        value: t.Any,
        param: t.Optional["Parameter"],
        ctx: t.Optional["Context"],
    ) -> t.Any:
        try:
            num = self.num_type(value)
        except (ValueError, TypeError):
            self.fail(f"'{value}' is not a valid {self.num_type.__name__}.", param, ctx)
        if self.min_val is not None and num < self.min_val:
            self.fail(f"Value {num} is below minimum {self.min_val}.", param, ctx)
        if self.max_val is not None and num > self.max_val:
            self.fail(f"Value {num} exceeds maximum {self.max_val}.", param, ctx)
        return num
"""
            mod_code = types_src + bounded_class
            test_src = """import click
from click.testing import CliRunner

def test_bounded_number_param_type():
    port_type = click.types.BoundedNumber(min_val=1024, max_val=65535)

    @click.command()
    @click.option("--port", type=port_type)
    def cli(port):
        click.echo(f"port={port}")

    runner = CliRunner()
    
    # Valid port
    res1 = runner.invoke(cli, ["--port", "8080"])
    assert res1.exit_code == 0
    assert "port=8080" in res1.output

    # Below min
    res2 = runner.invoke(cli, ["--port", "80"])
    assert res2.exit_code != 0
    assert "is below minimum 1024" in res2.output

    # Above max
    res3 = runner.invoke(cli, ["--port", "70000"])
    assert res3.exit_code != 0
    assert "exceeds maximum 65535" in res3.output
"""
            solution_patch = self.patch_builder.create_unified_diff(types_src, mod_code, "src/click/types.py")
            test_file = "tests/test_feature_bounded_number.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/types.py"], ["ParamType", "BoundedNumber"], solution_patch, test_patch, test_file

        else:  # TIER_3_HARD
            title = "JSON Structured ParamType (JSONParamType)"
            spec = """# Feature: JSON Structured ParamType (JSONParamType)

## Requirements
1. Add `JSONParamType` to `src/click/types.py`. Parses valid JSON strings, returns deserialized dict/list.
"""
            json_class = """

class JSONParamType(ParamType):
    \"\"\"Parses a JSON string into a Python dict/list.\"\"\"
    name = "json"

    def convert(
        self,
        value: t.Any,
        param: t.Optional["Parameter"],
        ctx: t.Optional["Context"],
    ) -> t.Any:
        import json
        if isinstance(value, (dict, list)):
            return value
        try:
            return json.loads(value)
        except Exception as e:
            self.fail(f"Invalid JSON string '{value}': {e}", param, ctx)
"""
            mod_code = types_src + json_class
            test_src = """import click
from click.testing import CliRunner

def test_json_param_type():
    json_type = click.types.JSONParamType()

    @click.command()
    @click.option("--payload", type=json_type)
    def cli(payload):
        click.echo(f"key={payload.get('key')}")

    runner = CliRunner()
    res = runner.invoke(cli, ["--payload", '{"key": "value"}'])
    assert res.exit_code == 0
    assert "key=value" in res.output
"""
            solution_patch = self.patch_builder.create_unified_diff(types_src, mod_code, "src/click/types.py")
            test_file = "tests/test_feature_json_param.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/types.py"], ["ParamType", "JSONParamType"], solution_patch, test_patch, test_file

    # -------------------------------------------------------------------------
    # 5. SHELL_COMPLETION_INTROSPECTION
    # -------------------------------------------------------------------------
    def _synth_shell_introspection(
        self,
        tier: DifficultyTier,
        anchor_info: Dict[str, Any],
        rng: random.Random,
        seed: int,
    ) -> Tuple[str, str, List[str], List[str], str, str, str]:
        core_py_path = self.config.target_repo / "src" / "click" / "core.py"
        core_src = core_py_path.read_text(encoding="utf-8")

        if tier == DifficultyTier.TIER_1_EASY:
            title = "Command Schema Introspection via Command.to_dict()"
            spec = """# Feature: Command Schema Introspection via Command.to_dict()

## Motivation
Automated tooling, web UI generators, and IDE plugins need a JSON-serializable dictionary representation of a Click command hierarchy.

## Requirements
1. Add `to_dict(self) -> Dict[str, Any]` to `Command` (`src/click/core.py`).
   - Returns:
     ```python
     {
         "name": self.name,
         "help": self.help,
         "hidden": self.hidden,
         "params": [
             {
                 "name": p.name,
                 "param_type_name": p.param_type_name,
                 "opts": list(p.opts),
                 "required": p.required,
                 "type": getattr(p.type, "name", str(p.type)),
             }
             for p in self.params
         ],
     }
     ```
2. Override `to_dict(self) -> Dict[str, Any]` in `Group`:
   - Include all `Command.to_dict()` keys.
   - Add `"commands": {name: cmd.to_dict() for name, cmd in self.commands.items()}`.
"""
            cmd_anchor = "        self.format_options(ctx, formatter)\n        self.format_epilog(ctx, formatter)"
            cmd_to_dict = """

    def to_dict(self) -> t.Dict[str, t.Any]:
        \"\"\"Export command schema metadata as a dictionary.\"\"\"
        return {
            "name": self.name,
            "help": self.help,
            "hidden": self.hidden,
            "params": [
                {
                    "name": p.name,
                    "param_type_name": p.param_type_name,
                    "opts": list(p.opts),
                    "required": p.required,
                    "type": getattr(p.type, "name", str(p.type)),
                }
                for p in self.params
            ],
        }"""
            mod_code = self._insert_after(core_src, cmd_anchor, cmd_to_dict)

            group_anchor = "return cmd_name if cmd else None, cmd, args[1:]"
            group_to_dict = """

    def to_dict(self) -> t.Dict[str, t.Any]:
        \"\"\"Export group and subcommand schema metadata as a dictionary.\"\"\"
        data = super().to_dict()
        data["commands"] = {name: cmd.to_dict() for name, cmd in getattr(self, "commands", {}).items()}
        return data"""
            mod_code = self._insert_after(mod_code, group_anchor, group_to_dict)

            test_src = """import click
import json

def test_command_to_dict_introspection():
    @click.group(name="root_cli", help="Main CLI application")
    @click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
    def cli(verbose):
        pass

    @cli.command(name="serve", help="Start web server")
    @click.option("--port", type=int, default=8000, required=True)
    def serve(port):
        pass

    schema = cli.to_dict()
    assert schema["name"] == "root_cli"
    assert schema["help"] == "Main CLI application"
    assert len(schema["params"]) == 1
    assert schema["params"][0]["name"] == "verbose"
    
    assert "commands" in schema
    assert "serve" in schema["commands"]
    serve_schema = schema["commands"]["serve"]
    assert serve_schema["name"] == "serve"
    assert serve_schema["params"][0]["name"] == "port"
    assert serve_schema["params"][0]["required"] is True

    # Check JSON serializability
    serialized = json.dumps(schema)
    assert "root_cli" in serialized
"""
            solution_patch = self.patch_builder.create_unified_diff(core_src, mod_code, "src/click/core.py")
            test_file = "tests/test_feature_command_introspection.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/core.py"], ["Command", "Group"], solution_patch, test_patch, test_file

        elif tier == DifficultyTier.TIER_2_MEDIUM:
            title = "Dynamic Completion Item Query Matcher"
            spec = """# Feature: Dynamic Completion Item Query Matcher

## Requirements
1. Add `matches_query(self, query: str, case_sensitive: bool = False) -> bool` to `CompletionItem` in `src/click/shell_completion.py`.
"""
            sc_py_path = self.config.target_repo / "src" / "click" / "shell_completion.py"
            sc_src = sc_py_path.read_text(encoding="utf-8")
            match_method = """

    def matches_query(self, query: str, case_sensitive: bool = False) -> bool:
        \"\"\"Check if completion item matches a search query.\"\"\"
        target = self.value if case_sensitive else self.value.lower()
        q = query if case_sensitive else query.lower()
        return q in target"""
            mod_code = self._insert_after(
                sc_src,
                "self.help: t.Optional[str] = help",
                match_method,
            )
            test_src = """from click.shell_completion import CompletionItem

def test_completion_item_matches_query():
    item = CompletionItem("deploy-production", help="Deploy to production")
    assert item.matches_query("deploy")
    assert item.matches_query("PROD")
    assert not item.matches_query("staging")
"""
            solution_patch = self.patch_builder.create_unified_diff(sc_src, mod_code, "src/click/shell_completion.py")
            test_file = "tests/test_feature_completion_match.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/shell_completion.py"], ["CompletionItem"], solution_patch, test_patch, test_file

        else:  # TIER_3_HARD
            title = "Command Tree Schema Export (Command.get_schema_summary)"
            spec = """# Feature: Command Tree Schema Export

## Requirements
1. Add `get_schema_summary(self) -> Dict[str, Any]` to `Command`.
"""
            cmd_anchor = "        self.format_options(ctx, formatter)\n        self.format_epilog(ctx, formatter)"
            schema_method = """

    def get_schema_summary(self) -> t.Dict[str, t.Any]:
        return {
            "name": self.name,
            "param_count": len(self.params),
            "has_callback": self.callback is not None,
        }"""
            mod_code = self._insert_after(core_src, cmd_anchor, schema_method)
            test_src = """import click

def test_command_schema_summary():
    @click.command(name="cli_app")
    @click.option("--count", type=int)
    def cli(count):
        pass
    summary = cli.get_schema_summary()
    assert summary["name"] == "cli_app"
    assert summary["param_count"] == 1
    assert summary["has_callback"] is True
"""
            solution_patch = self.patch_builder.create_unified_diff(core_src, mod_code, "src/click/core.py")
            test_file = "tests/test_feature_schema_summary.py"
            test_patch = self.patch_builder.create_new_file_diff(test_file, test_src)
            return title, spec, ["src/click/core.py"], ["Command"], solution_patch, test_patch, test_file

    def _insert_after(self, text: str, target: str, insertion: str) -> str:
        """Helper to insert snippet immediately after target string."""
        idx = text.find(target)
        if idx == -1:
            raise ValueError(f"Target snippet not found in source: {target[:40]}...")
        end_idx = idx + len(target)
        return text[:end_idx] + insertion + text[end_idx:]

    def save_candidate(self, candidate: TaskCandidate) -> Path:
        """Persist candidate task artifacts into candidates_dir."""
        task_dir = self.config.candidates_dir / candidate.task_id
        task_dir.mkdir(parents=True, exist_ok=True)

        (task_dir / "task.json").write_text(
            candidate.model_dump_json(indent=2), encoding="utf-8"
        )
        (task_dir / "specification.md").write_text(
            candidate.specification, encoding="utf-8"
        )
        (task_dir / "solution.patch").write_text(
            candidate.solution_patch, encoding="utf-8"
        )
        (task_dir / "test.patch").write_text(
            candidate.test_patch, encoding="utf-8"
        )

        return task_dir
