"""Rubric compliance tests: 2 alternate valid solutions pass & 2 lazy stubs fail for all tasks."""

from __future__ import annotations

from pathlib import Path
import pytest

from click_bench.config import BehavioralArchetype, DifficultyTier, PipelineConfig
from click_bench.synthesizer import PatchBuilder, TaskSynthesizer
from click_bench.worktree_eval import GitWorktreeSandbox


ALL_PAIRS = [(arch, tier) for arch in BehavioralArchetype for tier in DifficultyTier]


def _patch(orig: str, mod: str, rel: str) -> str:
    return PatchBuilder.create_unified_diff(orig, mod, rel)


def _make_alternates_and_lazies(
    arch: BehavioralArchetype,
    tier: DifficultyTier,
    target_repo: Path,
) -> tuple[str, list[tuple[str, str]], list[tuple[str, str]]]:
    """Return (rel_path, [(name, alt_patch), ...], [(name, lazy_patch), ...]) for each task."""
    if arch == BehavioralArchetype.CUSTOM_PARAM_TYPE:
        rel = "src/click/types.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        if tier == DifficultyTier.TIER_1_EASY:
            alt1 = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\n'
                'class DurationParamType(ParamType):\n'
                '    name = "duration"\n'
                '    def convert(self, value, param, ctx):\n'
                '        import re\n'
                '        if isinstance(value, bool):\n'
                '            self.fail("invalid bool", param, ctx)\n'
                '        if isinstance(value, (int, float)):\n'
                '            if value < 0:\n'
                '                self.fail("neg", param, ctx)\n'
                '            return float(value)\n'
                '        if not isinstance(value, str) or not value.strip():\n'
                '            self.fail("empty", param, ctx)\n'
                '        m = re.fullmatch(r"\\s*([+-]?\\d+(?:\\.\\d+)?)\\s*(ms|s|m|h|d)?\\s*", value.lower())\n'
                '        if not m:\n'
                '            self.fail("bad", param, ctx)\n'
                '        mag = float(m.group(1))\n'
                '        if mag < 0:\n'
                '            self.fail("neg", param, ctx)\n'
                '        mult = {None: 1.0, "ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}[m.group(2)]\n'
                '        return mag * mult\n',
                1,
            )
            alt2 = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\n'
                'class DurationParamType(ParamType):\n'
                '    name = "duration"\n'
                '    _SCALE = (("ms", 0.001), ("d", 86400.0), ("h", 3600.0), ("m", 60.0), ("s", 1.0))\n'
                '    def convert(self, value, param, ctx):\n'
                '        if isinstance(value, (int, float)) and not isinstance(value, bool):\n'
                '            res = float(value)\n'
                '        elif isinstance(value, str) and value.strip():\n'
                '            text = value.strip().lower()\n'
                '            res = None\n'
                '            for suffix, mult in self._SCALE:\n'
                '                if text.endswith(suffix):\n'
                '                    try:\n'
                '                        res = float(text[:-len(suffix)].strip()) * mult\n'
                '                    except ValueError:\n'
                '                        self.fail("bad", param, ctx)\n'
                '                    break\n'
                '            if res is None:\n'
                '                try:\n'
                '                    res = float(text)\n'
                '                except ValueError:\n'
                '                    self.fail("bad", param, ctx)\n'
                '        else:\n'
                '            self.fail("bad type", param, ctx)\n'
                '        if res < 0:\n'
                '            self.fail("negative", param, ctx)\n'
                '        return res\n',
                1,
            )
            lazy1 = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\nclass DurationParamType(ParamType):\n    name = "duration"\n    def convert(self, value, param, ctx):\n        return 0.0\n',
                1,
            )
            lazy2 = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\nclass DurationParamType(ParamType):\n    name = "duration"\n    def convert(self, value, param, ctx):\n        return float(str(value).rstrip("smhd"))\n',
                1,
            )
        elif tier == DifficultyTier.TIER_2_MEDIUM:
            alt1 = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\n'
                'class KeyValueParamType(ParamType):\n'
                '    name = "key_value"\n'
                '    def __init__(self, sep="=", allow_empty_value=False):\n'
                '        if not sep:\n'
                '            raise ValueError("sep required")\n'
                '        self.sep = sep\n'
                '        self.allow_empty_value = allow_empty_value\n'
                '    def to_info_dict(self):\n'
                '        d = super().to_info_dict()\n'
                '        d.update({"sep": self.sep, "allow_empty_value": self.allow_empty_value})\n'
                '        return d\n'
                '    def convert(self, value, param, ctx):\n'
                '        if isinstance(value, tuple) and len(value) == 2:\n'
                '            k, v = str(value[0]).strip(), str(value[1])\n'
                '            if not k or (not v and not self.allow_empty_value):\n'
                '                self.fail("bad", param, ctx)\n'
                '            return (k, v)\n'
                '        if not isinstance(value, str) or self.sep not in value:\n'
                '            self.fail("bad", param, ctx)\n'
                '        parts = value.split(self.sep, 1)\n'
                '        k, v = parts[0].strip(), parts[1]\n'
                '        if not k or (not v and not self.allow_empty_value):\n'
                '            self.fail("bad", param, ctx)\n'
                '        return (k, v)\n',
                1,
            )
            alt2 = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\n'
                'class KeyValueParamType(ParamType):\n'
                '    name = "key_value"\n'
                '    def __init__(self, sep="=", allow_empty_value=False):\n'
                '        if not sep:\n'
                '            raise ValueError("empty sep")\n'
                '        self.sep = sep\n'
                '        self.allow_empty_value = allow_empty_value\n'
                '    def to_info_dict(self):\n'
                '        base = super().to_info_dict()\n'
                '        base["sep"] = self.sep\n'
                '        base["allow_empty_value"] = self.allow_empty_value\n'
                '        return base\n'
                '    def convert(self, value, param, ctx):\n'
                '        if isinstance(value, tuple):\n'
                '            if len(value) != 2:\n'
                '                self.fail("tuple len", param, ctx)\n'
                '            raw_k, raw_v = str(value[0]), str(value[1])\n'
                '        elif isinstance(value, str):\n'
                '            idx = value.find(self.sep)\n'
                '            if idx == -1:\n'
                '                self.fail("no sep", param, ctx)\n'
                '            raw_k, raw_v = value[:idx], value[idx + len(self.sep):]\n'
                '        else:\n'
                '            self.fail("bad type", param, ctx)\n'
                '        k = raw_k.strip()\n'
                '        if not k or (raw_v == "" and not self.allow_empty_value):\n'
                '            self.fail("empty", param, ctx)\n'
                '        return (k, raw_v)\n',
                1,
            )
            lazy1 = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\nclass KeyValueParamType(ParamType):\n    name = "key_value"\n    def __init__(self, sep="=", allow_empty_value=False):\n        self.sep = sep\n        self.allow_empty_value = allow_empty_value\n    def convert(self, value, param, ctx):\n        return ("k", "v")\n',
                1,
            )
            lazy2 = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\nclass KeyValueParamType(ParamType):\n    name = "key_value"\n    def __init__(self, sep="=", allow_empty_value=False):\n        self.sep = sep\n        self.allow_empty_value = allow_empty_value\n    def convert(self, value, param, ctx):\n        return tuple(str(value).split(self.sep, 1))\n',
                1,
            )
        else:
            alt1 = orig.replace(
                "    def __init__(self, choices: t.Sequence[str], case_sensitive: bool = True) -> None:\n        self.choices = choices\n        self.case_sensitive = case_sensitive",
                "    def __init__(self, choices: t.Sequence[str], case_sensitive: bool = True, prefix_match: bool = False) -> None:\n        self.choices = choices\n        self.case_sensitive = case_sensitive\n        self.prefix_match = prefix_match",
                1,
            ).replace(
                '        info_dict["case_sensitive"] = self.case_sensitive\n        return info_dict',
                '        info_dict["case_sensitive"] = self.case_sensitive\n        info_dict["prefix_match"] = self.prefix_match\n        return info_dict',
                1,
            ).replace(
                "        if normed_value in normed_choices:\n            return normed_choices[normed_value]",
                "        if normed_value in normed_choices:\n            return normed_choices[normed_value]\n        if getattr(self, 'prefix_match', False) and isinstance(normed_value, str) and len(normed_value) > 0:\n            hits = [orig_c for k_c, orig_c in normed_choices.items() if isinstance(k_c, str) and k_c.startswith(normed_value)]\n            if len(hits) == 1:\n                return hits[0]\n            if len(hits) > 1:\n                self.fail(f'Ambiguous prefix {value!r}: {hits}', param, ctx)",
                1,
            )
            alt2 = orig.replace(
                "    def __init__(self, choices: t.Sequence[str], case_sensitive: bool = True) -> None:\n        self.choices = choices\n        self.case_sensitive = case_sensitive",
                "    def __init__(self, choices: t.Sequence[str], case_sensitive: bool = True, prefix_match: bool = False) -> None:\n        self.choices = choices\n        self.case_sensitive = case_sensitive\n        self.prefix_match = prefix_match",
                1,
            ).replace(
                '        info_dict["case_sensitive"] = self.case_sensitive\n        return info_dict',
                '        info_dict.update({"case_sensitive": self.case_sensitive, "prefix_match": self.prefix_match})\n        return info_dict',
                1,
            ).replace(
                "        if normed_value in normed_choices:\n            return normed_choices[normed_value]",
                "        if normed_value in normed_choices:\n            return normed_choices[normed_value]\n        if self.prefix_match and isinstance(normed_value, str) and normed_value != '':\n            matched = []\n            for k, orig_choice in normed_choices.items():\n                if isinstance(k, str) and k[:len(normed_value)] == normed_value:\n                    matched.append(orig_choice)\n            if len(matched) == 1:\n                return matched[0]\n            if matched:\n                self.fail(f'Ambiguous prefix {value!r}: {matched}', param, ctx)",
                1,
            )
            lazy1 = orig.replace(
                "        if normed_value in normed_choices:\n            return normed_choices[normed_value]",
                "        if normed_value in normed_choices:\n            return normed_choices[normed_value]\n        return str(value)",
                1,
            )
            lazy2 = orig.replace(
                "    def __init__(self, choices: t.Sequence[str], case_sensitive: bool = True) -> None:\n        self.choices = choices\n        self.case_sensitive = case_sensitive",
                "    def __init__(self, choices: t.Sequence[str], case_sensitive: bool = True, prefix_match: bool = False) -> None:\n        self.choices = choices\n        self.case_sensitive = case_sensitive\n        self.prefix_match = prefix_match",
                1,
            ).replace(
                "        if normed_value in normed_choices:\n            return normed_choices[normed_value]",
                "        if normed_value in normed_choices:\n            return normed_choices[normed_value]\n        if self.prefix_match:\n            for orig_c in self.choices:\n                if str(orig_c).startswith(str(value)):\n                    return orig_c",
                1,
            )
        return rel, [("regex_or_split", _patch(orig, alt1, rel)), ("tuple_dispatch", _patch(orig, alt2, rel))], [("stub_noop", _patch(orig, lazy1, rel)), ("partial_stub", _patch(orig, lazy2, rel))]

    if arch == BehavioralArchetype.CONTEXT_PASSING:
        if tier == DifficultyTier.TIER_1_EASY:
            rel = "src/click/decorators.py"
            orig = (target_repo / rel).read_text(encoding="utf-8")
            alt1 = orig.replace(
                "def pass_meta_key(\n    key: str, *, doc_description: t.Optional[str] = None\n)",
                "def pass_meta_key(\n    key: str, *, doc_description: t.Optional[str] = None, required: bool = True, default: t.Any = None\n)",
                1,
            ).replace(
                "            obj = ctx.meta[key]",
                "            try:\n                obj = ctx.meta[key]\n            except KeyError as exc:\n                if required:\n                    raise RuntimeError(f'Missing key {key!r}') from exc\n                obj = default",
                1,
            )
            _sentinel = "object()"
            alt2 = orig.replace(
                "def pass_meta_key(\n    key: str, *, doc_description: t.Optional[str] = None\n)",
                "def pass_meta_key(\n    key: str, *, doc_description: t.Optional[str] = None, required: bool = True, default: t.Any = None\n)",
                1,
            ).replace(
                "            obj = ctx.meta[key]",
                f"            sentinel = {_sentinel}\n"
                "            val = ctx.meta.get(key, sentinel)\n"
                "            if val is sentinel:\n"
                "                if required:\n"
                "                    raise RuntimeError(f'Missing required key {key!r}')\n"
                "                obj = default\n"
                "            else:\n"
                "                obj = val",
                1,
            )
            lazy1 = orig.replace("            obj = ctx.meta[key]", "            obj = ctx.meta.get(key)", 1)
            lazy2 = orig.replace(
                "def pass_meta_key(\n    key: str, *, doc_description: t.Optional[str] = None\n)",
                "def pass_meta_key(\n    key: str, *, doc_description: t.Optional[str] = None, required: bool = True, default: t.Any = None\n)",
                1,
            ).replace("            obj = ctx.meta[key]", "            obj = ctx.meta.get(key, default)", 1)
            return rel, [("try_except", _patch(orig, alt1, rel)), ("sentinel_get", _patch(orig, alt2, rel))], [("get_none", _patch(orig, lazy1, rel)), ("ignore_required", _patch(orig, lazy2, rel))]

        if tier == DifficultyTier.TIER_2_MEDIUM:
            rel = "src/click/core.py"
            orig = (target_repo / rel).read_text(encoding="utf-8")
            alt1 = orig.replace(
                "        if self.default_map is not None:\n"
                "            value = self.default_map.get(name)\n\n"
                "            if call and callable(value):\n"
                "                return value()\n\n"
                "            return value\n\n"
                "        return None",
                "        cur = self\n"
                "        while cur is not None:\n"
                "            dm = cur.default_map\n"
                "            if dm is not None and name in dm:\n"
                "                val = dm[name]\n"
                "                return val() if (call and callable(val)) else val\n"
                "            cur = cur.parent\n"
                "        return None",
                1,
            )
            alt2 = orig.replace(
                "        if self.default_map is not None:\n"
                "            value = self.default_map.get(name)\n\n"
                "            if call and callable(value):\n"
                "                return value()\n\n"
                "            return value\n\n"
                "        return None",
                "        if self.default_map is not None and name in self.default_map:\n"
                "            val = self.default_map[name]\n"
                "            return val() if (call and callable(val)) else val\n"
                "        if self.parent is not None:\n"
                "            return self.parent.lookup_default(name, call=call)\n"
                "        return None",
                1,
            )
            lazy1 = orig.replace("        return None", "        return ''", 1)
            lazy2 = orig.replace(
                "        return None",
                "        return self.parent.default_map.get(name) if (self.parent and self.parent.default_map) else None",
                1,
            )
            return rel, [("iterative_walk", _patch(orig, alt1, rel)), ("recursive_parent", _patch(orig, alt2, rel))], [("bad_fallback", _patch(orig, lazy1, rel)), ("skip_none_shadow", _patch(orig, lazy2, rel))]

        rel = "src/click/core.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        alt1 = orig.replace(
            "    def with_resource(self, context_manager: t.ContextManager[V]) -> V:",
            "    def with_resource(self, context_manager: t.ContextManager[V], *, on_exit: t.Optional[t.Callable[[], t.Any]] = None) -> V:",
            1,
        ).replace(
            "        return self._exit_stack.enter_context(context_manager)",
            "        if not callable(getattr(context_manager, '__enter__', None)) or not callable(getattr(context_manager, '__exit__', None)):\n"
            "            raise TypeError('Expected context manager')\n"
            "        if on_exit is not None:\n"
            "            if not callable(on_exit):\n"
            "                raise TypeError('Expected callable on_exit')\n"
            "            self._exit_stack.callback(on_exit)\n"
            "        return self._exit_stack.enter_context(context_manager)",
            1,
        )
        alt2 = orig.replace(
            "    def with_resource(self, context_manager: t.ContextManager[V]) -> V:",
            "    def with_resource(self, context_manager: t.ContextManager[V], *, on_exit: t.Optional[t.Callable[[], t.Any]] = None) -> V:",
            1,
        ).replace(
            "        return self._exit_stack.enter_context(context_manager)",
            "        if on_exit is not None and not callable(on_exit):\n"
            "            raise TypeError('on_exit must be callable')\n"
            "        if not hasattr(context_manager, '__enter__') or not hasattr(context_manager, '__exit__'):\n"
            "            raise TypeError('Invalid context manager')\n"
            "        if on_exit is not None:\n"
            "            self._exit_stack.callback(on_exit)\n"
            "        return self._exit_stack.enter_context(context_manager)",
            1,
        )
        lazy1 = orig.replace(
            "    def with_resource(self, context_manager: t.ContextManager[V]) -> V:",
            "    def with_resource(self, context_manager: t.ContextManager[V], *, on_exit: t.Optional[t.Callable[[], t.Any]] = None) -> V:",
            1,
        ).replace(
            "        return self._exit_stack.enter_context(context_manager)",
            "        res = self._exit_stack.enter_context(context_manager)\n"
            "        if on_exit is not None:\n"
            "            self._exit_stack.callback(on_exit)\n"
            "        return res",
            1,
        )
        lazy2 = orig.replace(
            "        return self._exit_stack.enter_context(context_manager)",
            "        return None  # type: ignore[return-value]",
            1,
        )
        return rel, [("callable_proto_guard", _patch(orig, alt1, rel)), ("hasattr_guard", _patch(orig, alt2, rel))], [("wrong_lifo_order", _patch(orig, lazy1, rel)), ("return_none_stub", _patch(orig, lazy2, rel))]

    if arch == BehavioralArchetype.SHELL_COMPLETION:
        rel = "src/click/shell_completion.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        if tier == DifficultyTier.TIER_1_EASY:
            alt1 = orig.replace(
                "        ctx = _resolve_context(self.cli, self.ctx_args, self.prog_name, args)\n"
                "        obj, incomplete = _resolve_incomplete(ctx, args, incomplete)\n"
                "        return obj.shell_complete(ctx, incomplete)",
                "        ctx = _resolve_context(self.cli, self.ctx_args, self.prog_name, args)\n"
                "        obj, incomplete = _resolve_incomplete(ctx, args, incomplete)\n"
                "        items = list(obj.shell_complete(ctx, incomplete))\n"
                '        if not incomplete.startswith("--"):\n'
                '            return [x for x in items if x.type != "hidden"]\n'
                "        existing = {x.value for x in items}\n"
                '        for param in (ctx.command.get_params(ctx) if hasattr(ctx.command, "get_params") else []):\n'
                '            if getattr(param, "hidden", False):\n'
                '                items.extend(CompletionItem(o, help=param.help) for o in param.opts if o.startswith(incomplete) and o not in existing and not existing.add(o))\n'
                "        return items",
                1,
            )
            alt2 = orig.replace(
                "        ctx = _resolve_context(self.cli, self.ctx_args, self.prog_name, args)\n"
                "        obj, incomplete = _resolve_incomplete(ctx, args, incomplete)\n"
                "        return obj.shell_complete(ctx, incomplete)",
                "        ctx = _resolve_context(self.cli, self.ctx_args, self.prog_name, args)\n"
                "        obj, incomplete = _resolve_incomplete(ctx, args, incomplete)\n"
                "        items = obj.shell_complete(ctx, incomplete)\n"
                '        if not incomplete.startswith("--"):\n'
                '            return [i for i in items if i.type != "hidden"]\n'
                '        if not hasattr(ctx.command, "get_params"):\n'
                "            return items\n"
                "        known = {i.value for i in items}\n"
                "        hidden_opts = [o for p in ctx.command.get_params(ctx) if p.hidden for o in p.opts if o.startswith(incomplete) and o not in known]\n"
                "        for o in dict.fromkeys(hidden_opts):\n"
                "            items.append(CompletionItem(o))\n"
                "        return items",
                1,
            )
            lazy1 = orig.replace("        return obj.shell_complete(ctx, incomplete)", "        return []", 1)
            lazy2 = orig.replace(
                "        return obj.shell_complete(ctx, incomplete)",
                "        items = obj.shell_complete(ctx, incomplete)\n"
                '        return [i for i in items if i.type != "hidden"]',
                1,
            )
            return rel, [("comprehension_extend", _patch(orig, alt1, rel)), ("dict_dedupe", _patch(orig, alt2, rel))], [("empty_completions", _patch(orig, lazy1, rel)), ("always_hide_even_double_dash", _patch(orig, lazy2, rel))]

        if tier == DifficultyTier.TIER_2_MEDIUM:
            alt1 = orig.replace(
                "    def format_completion(self, item: CompletionItem) -> str:\n"
                '        return f"{item.type},{item.value}"',
                "    def format_completion(self, item: CompletionItem) -> str:\n"
                "        s = str(item.value)\n"
                '        if not bool(getattr(item, "raw", False)):\n'
                "            s = ''.join(('\\\\' + ch if ch in ('\\\\', ' ', ':') else ch) for ch in s)\n"
                '        return f"{item.type},{s}"',
                1,
            )
            alt2 = orig.replace(
                "    def format_completion(self, item: CompletionItem) -> str:\n"
                '        return f"{item.type},{item.value}"',
                "    def format_completion(self, item: CompletionItem) -> str:\n"
                "        s = str(item.value)\n"
                '        if not getattr(item, "raw", False):\n'
                '            for ch in ("\\\\", " ", ":"):\n'
                '                s = s.replace(ch, "\\\\" + ch)\n'
                '        return f"{item.type},{s}"',
                1,
            )
            lazy1 = orig.replace('        return f"{item.type},{item.value}"', '        return str(item.value)', 1)
            lazy2 = orig.replace('        return f"{item.type},{item.value}"', '        return f"{item.type},{str(item.value).replace(\' \', \'\\\\ \')}"', 1)
            return rel, [("char_loop_escape", _patch(orig, alt1, rel)), ("replace_table", _patch(orig, alt2, rel))], [("drop_type_prefix", _patch(orig, lazy1, rel)), ("forget_colon_backslash", _patch(orig, lazy2, rel))]

        alt1 = orig.replace(
            '    if incomplete == "=":\n'
            '        incomplete = ""\n'
            '    elif "=" in incomplete and _start_of_option(ctx, incomplete):\n'
            '        name, _, incomplete = incomplete.partition("=")\n'
            "        args.append(name)",
            '    if "--" in args:\n'
            "        pass\n"
            '    elif incomplete == "=":\n'
            '        incomplete = ""\n'
            '    elif "=" in incomplete and _start_of_option(ctx, incomplete):\n'
            '        name, _, incomplete = incomplete.partition("=")\n'
            "        args.append(name)",
            1,
        )
        alt2 = orig.replace(
            '    if incomplete == "=":\n'
            '        incomplete = ""\n'
            '    elif "=" in incomplete and _start_of_option(ctx, incomplete):\n'
            '        name, _, incomplete = incomplete.partition("=")\n'
            "        args.append(name)",
            '    allow_split = "--" not in args\n'
            '    if allow_split and incomplete == "=":\n'
            '        incomplete = ""\n'
            '    elif allow_split and "=" in incomplete and _start_of_option(ctx, incomplete):\n'
            '        name, _, incomplete = incomplete.partition("=")\n'
            "        args.append(name)",
            1,
        )
        lazy1 = orig.replace(
            '    if incomplete == "=":',
            '    if False:',
            1,
        )
        lazy2 = orig.replace(
            '    elif "=" in incomplete and _start_of_option(ctx, incomplete):',
            '    elif "=" in incomplete:',
            1,
        )
        return rel, [("elif_guard", _patch(orig, alt1, rel)), ("flag_guard", _patch(orig, alt2, rel))], [("break_eq", _patch(orig, lazy1, rel)), ("always_split_pos", _patch(orig, lazy2, rel))]

    if arch == BehavioralArchetype.ERROR_FORMATTING:
        rel = "src/click/exceptions.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        if tier == DifficultyTier.TIER_1_EASY:
            alt1 = orig.replace(
                "    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:\n"
                "        if file is None:\n"
                "            file = get_text_stderr()\n\n"
                '        echo(_("Error: {message}").format(message=self.format_message()), file=file)',
                "    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:\n"
                "        import os\n"
                "        if file is None:\n"
                "            file = get_text_stderr()\n"
                '        color = False if os.environ.get("NO_COLOR") else (self.ctx.color if getattr(self, "ctx", None) is not None else None)  # type: ignore[attr-defined]\n'
                '        echo(_("Error: {message}").format(message=self.format_message()), file=file, color=color)',
                1,
            )
            alt2 = orig.replace(
                "    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:\n"
                "        if file is None:\n"
                "            file = get_text_stderr()\n\n"
                '        echo(_("Error: {message}").format(message=self.format_message()), file=file)',
                "    def show(self, file: t.Optional[t.IO[t.Any]] = None) -> None:\n"
                "        from . import utils\n"
                "        out = get_text_stderr() if file is None else file\n"
                "        ctx_obj = getattr(self, 'ctx', None)\n"
                "        use_color = False if len(utils.os.environ.get('NO_COLOR', '')) > 0 else (ctx_obj.color if ctx_obj is not None else None)\n"
                '        echo(_("Error: {message}").format(message=self.format_message()), file=out, color=use_color)',
                1,
            )
            lazy1 = orig.replace('        echo(_("Error: {message}").format(message=self.format_message()), file=file)', '        echo(self.format_message(), file=file, color=False)', 1)
            lazy2 = orig.replace('        echo(_("Error: {message}").format(message=self.format_message()), file=file)', '        echo(_("Error: {message}").format(message=self.format_message()), file=file, color=True)', 1)
            return rel, [("os_environ_color", _patch(orig, alt1, rel)), ("len_no_color", _patch(orig, alt2, rel))], [("drop_error_prefix", _patch(orig, lazy1, rel)), ("force_color_true", _patch(orig, lazy2, rel))]

        if tier == DifficultyTier.TIER_2_MEDIUM:
            alt1 = orig.replace(
                '        possibility_str = ", ".join(sorted(self.possibilities))\n'
                "        suggest = ngettext(\n"
                '            "Did you mean {possibility}?",\n'
                '            "(Possible options: {possibilities})",\n'
                "            len(self.possibilities),\n"
                "        ).format(possibility=possibility_str, possibilities=possibility_str)",
                '        items = sorted(dict.fromkeys(self.possibilities), key=lambda s: (s.lower(), s))\n'
                '        possibility_str = ", ".join(items)\n'
                "        suggest = ngettext(\n"
                '            "Did you mean {possibility}?",\n'
                '            "(Possible options: {possibilities})",\n'
                "            len(items),\n"
                "        ).format(possibility=possibility_str, possibilities=possibility_str)",
                1,
            )
            alt2 = orig.replace(
                '        possibility_str = ", ".join(sorted(self.possibilities))\n'
                "        suggest = ngettext(\n"
                '            "Did you mean {possibility}?",\n'
                '            "(Possible options: {possibilities})",\n'
                "            len(self.possibilities),\n"
                "        ).format(possibility=possibility_str, possibilities=possibility_str)",
                '        ordered = sorted({x for x in self.possibilities}, key=lambda item: (item.casefold(), item))\n'
                '        possibility_str = ", ".join(ordered)\n'
                "        suggest = ngettext(\n"
                '            "Did you mean {possibility}?",\n'
                '            "(Possible options: {possibilities})",\n'
                "            len(ordered),\n"
                "        ).format(possibility=possibility_str, possibilities=possibility_str)",
                1,
            )
            lazy1 = orig.replace('        return f"{self.message} {suggest}"', '        return self.message', 1)
            lazy2 = orig.replace('        possibility_str = ", ".join(sorted(self.possibilities))', '        possibility_str = ", ".join(sorted(set(self.possibilities)))', 1)
            return rel, [("dict_fromkeys_lower", _patch(orig, alt1, rel)), ("casefold_set", _patch(orig, alt2, rel))], [("drop_suggestions", _patch(orig, lazy1, rel)), ("case_sensitive_sort", _patch(orig, lazy2, rel))]

        alt1 = orig.replace(
            '        return f"{missing}{param_hint}.{msg}"',
            '        rendered = f"{missing}{param_hint}.{msg}"\n'
            '        env = self.param.envvar if self.param is not None else None\n'
            '        if env:\n'
            '            txt = env if isinstance(env, str) else ", ".join(map(str, env))\n'
            '            if txt:\n'
            '                return f"{rendered} (or set {txt})"\n'
            '        return rendered',
            1,
        )
        alt2 = orig.replace(
            '        return f"{missing}{param_hint}.{msg}"',
            '        parts = [f"{missing}{param_hint}.{msg}"]\n'
            '        envvar = None if self.param is None else getattr(self.param, "envvar", None)\n'
            '        if envvar:\n'
            '            names = [envvar] if isinstance(envvar, str) else [str(v) for v in envvar]\n'
            '            if names:\n'
            '                parts.append(f"(or set {\', \'.join(names)})")\n'
            '        return " ".join(parts)',
            1,
        )
        lazy1 = orig.replace('        return f"{missing}{param_hint}.{msg}"', '        return "Missing."', 1)
        lazy2 = orig.replace('        return f"{missing}{param_hint}.{msg}"', '        return f"{missing}{param_hint}.{msg}"', 1)
        # Ensure lazy2 produces a real diff ignoring multiple envvar / formatting wrong
        lazy2 = orig.replace('        return f"{missing}{param_hint}.{msg}"', '        return f"{missing}{param_hint}.{msg} (or set {getattr(self.param, \'envvar\', \'\')})"', 1)
        return rel, [("map_str_join", _patch(orig, alt1, rel)), ("parts_join", _patch(orig, alt2, rel))], [("stub_short", _patch(orig, lazy1, rel)), ("broken_empty_or_list_envvar", _patch(orig, lazy2, rel))]

    if arch == BehavioralArchetype.HELP_AND_FORMATTING:
        if tier == DifficultyTier.TIER_1_EASY:
            rel_fmt, rel_core = "src/click/formatting.py", "src/click/core.py"
            orig_fmt = (target_repo / rel_fmt).read_text(encoding="utf-8")
            orig_core = (target_repo / rel_core).read_text(encoding="utf-8")
            alt1_fmt = orig_fmt.replace(
                "    def write_dl(\n        self,\n        rows: t.Sequence[t.Tuple[str, str]],\n        col_max: int = 30,\n        col_spacing: int = 2,\n    ) -> None:\n",
                "    def write_dl(\n        self,\n        rows: t.Sequence[t.Tuple[str, str]],\n        col_max: int = 30,\n        col_spacing: int = 2,\n        sort_keys: bool = False,\n    ) -> None:\n",
                1,
            ).replace(
                "        rows = list(rows)\n        widths = measure_table(rows)",
                "        rows = list(rows)\n        if len(rows) == 0:\n            return\n        if sort_keys:\n            rows = sorted(rows, key=lambda item: (item[0].lstrip('-/ ').casefold(), item[0]))\n        widths = measure_table(rows)",
                1,
            )
            alt1_core = orig_core.replace(
                "        if opts:\n            with formatter.section(_(\"Options\")):\n                formatter.write_dl(opts)",
                "        if opts:\n            with formatter.section(_(\"Options\")):\n                if ctx.meta.get('click.sort_help_options'):\n                    formatter.write_dl(opts, sort_keys=True)\n                else:\n                    formatter.write_dl(opts)",
                1,
            )
            alt2_fmt = orig_fmt.replace(
                "    def write_dl(\n        self,\n        rows: t.Sequence[t.Tuple[str, str]],\n        col_max: int = 30,\n        col_spacing: int = 2,\n    ) -> None:\n",
                "    def write_dl(\n        self,\n        rows: t.Sequence[t.Tuple[str, str]],\n        col_max: int = 30,\n        col_spacing: int = 2,\n        **extra_opts: t.Any,\n    ) -> None:\n",
                1,
            ).replace(
                "        rows = list(rows)\n        widths = measure_table(rows)",
                "        rows = list(rows)\n        if not rows:\n            return\n        if extra_opts.get('sort_keys'):\n            rows.sort(key=lambda r: (r[0].lstrip('-/ ').lower(), r[0]))\n        widths = measure_table(rows)",
                1,
            )
            alt2_core = orig_core.replace(
                "        if opts:\n            with formatter.section(_(\"Options\")):\n                formatter.write_dl(opts)",
                "        if opts:\n            kw = {'sort_keys': True} if bool(ctx.meta.get('click.sort_help_options')) else {}\n            with formatter.section(_(\"Options\")):\n                formatter.write_dl(opts, **kw)",
                1,
            )
            lazy1_fmt = orig_fmt.replace(
                "        rows = list(rows)\n        widths = measure_table(rows)",
                "        rows = list(rows)\n        if not rows:\n            return\n        widths = measure_table(rows)",
                1,
            )
            lazy2_fmt = orig_fmt.replace(
                "    def write_dl(\n        self,\n        rows: t.Sequence[t.Tuple[str, str]],\n        col_max: int = 30,\n        col_spacing: int = 2,\n    ) -> None:\n",
                "    def write_dl(\n        self,\n        rows: t.Sequence[t.Tuple[str, str]],\n        col_max: int = 30,\n        col_spacing: int = 2,\n        sort_keys: bool = False,\n    ) -> None:\n",
                1,
            ).replace(
                "        rows = list(rows)\n        widths = measure_table(rows)",
                "        rows = list(rows)\n        if sort_keys:\n            rows.sort(key=lambda x: x[0])\n        widths = measure_table(rows)",
                1,
            )
            return (
                rel_fmt,
                [
                    ("sorted_copy", _patch(orig_fmt, alt1_fmt, rel_fmt) + _patch(orig_core, alt1_core, rel_core)),
                    ("kwargs_inplace", _patch(orig_fmt, alt2_fmt, rel_fmt) + _patch(orig_core, alt2_core, rel_core)),
                ],
                [
                    ("skip_sorting", _patch(orig_fmt, lazy1_fmt, rel_fmt)),
                    ("no_empty_or_core", _patch(orig_fmt, lazy2_fmt, rel_fmt)),
                ],
            )
        if tier == DifficultyTier.TIER_2_MEDIUM:
            rel = "src/click/formatting.py"
            orig = (target_repo / rel).read_text(encoding="utf-8")
            alt1 = orig.replace(
                "def join_options(options: t.Sequence[str]) -> t.Tuple[str, bool]:",
                "def join_options(options: t.Sequence[str], dedupe: bool = False) -> t.Tuple[str, bool]:",
                1,
            ).replace(
                "    for opt in options:",
                "    if not options:\n        return '', False\n    seen_opts: t.Dict[str, None] = {}\n    for opt in options:\n        if dedupe:\n            opt = opt.strip()\n            if opt == '':\n                raise ValueError('blank option')\n            if opt in seen_opts:\n                continue\n            seen_opts[opt] = None",
                1,
            )
            alt2 = orig.replace(
                "def join_options(options: t.Sequence[str]) -> t.Tuple[str, bool]:",
                "def join_options(options: t.Sequence[str], dedupe: bool = False) -> t.Tuple[str, bool]:",
                1,
            ).replace(
                "    for opt in options:",
                "    if len(options) == 0:\n        return ('', False)\n    if dedupe:\n        cleaned = [o.strip() for o in options]\n        if any(not o for o in cleaned):\n            raise ValueError('empty opt')\n        options = list(dict.fromkeys(cleaned))\n    for opt in options:",
                1,
            )
            lazy1 = orig.replace("def join_options(options: t.Sequence[str]) -> t.Tuple[str, bool]:", "def join_options(options: t.Sequence[str], dedupe: bool = False) -> t.Tuple[str, bool]:", 1)
            lazy2 = orig.replace('    return ", ".join(x[1] for x in rv), any_prefix_is_slash', '    return "", False', 1)
            return rel, [("dict_seen", _patch(orig, alt1, rel)), ("fromkeys_clean", _patch(orig, alt2, rel))], [("ignore_dedupe", _patch(orig, lazy1, rel)), ("always_empty", _patch(orig, lazy2, rel))]

        rel = "src/click/utils.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        alt1 = orig.replace("    if not words:\n        return \"\"", "    if not words or max_length <= 0:\n        return \"\"", 1).replace(
            '    return " ".join(words[:i]) + "..."',
            '    if i == 0:\n        return (words[0][: max_length - 3] + "...") if max_length >= 4 else words[0][:max_length]\n    return " ".join(words[:i]) + "..."',
            1,
        )
        alt2 = orig.replace("    if not words:\n        return \"\"", "    if max_length < 1 or not words:\n        return \"\"", 1).replace(
            '    return " ".join(words[:i]) + "..."',
            '    prefix = " ".join(words[:i]) if i > 0 else words[0][: max(0, max_length - 3)]\n'
            '    if i == 0 and max_length < 4:\n'
            '        return words[0][:max_length]\n'
            '    return prefix + "..."',
            1,
        )
        lazy1 = orig.replace("    if not words:\n        return \"\"", "    if max_length <= 0:\n        return \"\"\n    if not words:\n        return \"\"", 1)
        lazy2 = orig.replace('    return " ".join(words[:i]) + "..."', '    return words[0][:max_length]', 1)
        return rel, [("exact_slice", _patch(orig, alt1, rel)), ("prefix_slice", _patch(orig, alt2, rel))], [("still_dots_for_long", _patch(orig, lazy1, rel)), ("drop_ellipsis", _patch(orig, lazy2, rel))]

    if arch == BehavioralArchetype.OPTION_PARSING_BUGFIX:
        rel = "src/click/parser.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        if tier == DifficultyTier.TIER_1_EASY:
            alt1 = orig.replace(
                "            possibilities = get_close_matches(opt, self._long_opt)",
                "            choices = [k for k, o in self._long_opt.items() if not bool(getattr(o.obj, 'hidden', False))]\n"
                "            possibilities = get_close_matches(opt, choices)",
                1,
            )
            alt2 = orig.replace(
                "            possibilities = get_close_matches(opt, self._long_opt)",
                "            visible = {k for k in self._long_opt if not getattr(self._long_opt[k].obj, 'hidden', False)}\n"
                "            possibilities = get_close_matches(opt, sorted(visible))",
                1,
            )
            lazy1 = orig.replace("            possibilities = get_close_matches(opt, self._long_opt)", "            possibilities = []", 1)
            lazy2 = orig.replace("            possibilities = get_close_matches(opt, self._long_opt)", "            possibilities = sorted(self._long_opt.keys())", 1)
            return rel, [("list_filter", _patch(orig, alt1, rel)), ("set_filter", _patch(orig, alt2, rel))], [("clear_all", _patch(orig, lazy1, rel)), ("suggest_hidden_and_all", _patch(orig, lazy2, rel))]

        if tier == DifficultyTier.TIER_2_MEDIUM:
            alt1 = orig.replace(
                '        if "=" in arg:\n            long_opt, explicit_value = arg.split("=", 1)',
                '        if "=" in arg:\n            long_opt, explicit_value = arg.split("=", 1)\n            if not split_opt(long_opt)[1]:\n                if self.ignore_unknown_options:\n                    state.largs.append(arg)\n                    return\n                raise BadOptionUsage(long_opt, f"Invalid empty option name in {arg!r}.")',
                1,
            )
            alt2 = orig.replace(
                '        if "=" in arg:\n            long_opt, explicit_value = arg.split("=", 1)',
                '        if "=" in arg:\n            long_opt, explicit_value = arg.split("=", 1)\n            _pfx, _name = split_opt(long_opt)\n            if len(_name) == 0:\n                if not self.ignore_unknown_options:\n                    raise BadOptionUsage(long_opt, f"Invalid empty option name in {arg!r}.")\n                state.largs.append(arg)\n                return',
                1,
            )
            lazy1 = orig.replace('        if "=" in arg:', '        if "=" in arg and False:', 1)
            lazy2 = orig.replace('        if "=" in arg:\n            long_opt, explicit_value = arg.split("=", 1)', '        if "=" in arg:\n            long_opt, explicit_value = arg.split("=", 1)\n            if not split_opt(long_opt)[1]:\n                state.largs.append(arg)\n                return', 1)
            return rel, [("not_split_opt", _patch(orig, alt1, rel)), ("len_name_zero", _patch(orig, alt2, rel))], [("break_equals", _patch(orig, lazy1, rel)), ("silently_ignore_error", _patch(orig, lazy2, rel))]

        alt1 = orig.replace(
            "            if option.takes_value:\n                # Any characters left in arg?  Pretend they're the\n                # next arg, and stop consuming characters of arg.\n                if i < len(arg):\n                    state.rargs.insert(0, arg[i:])\n                    stop = True\n\n                value = self._get_value_from_state(opt, option, state)\n\n            else:\n                value = None",
            "            if option.takes_value:\n                if i < len(arg):\n                    rest = arg[i:]\n                    state.rargs.insert(0, rest[1:] if rest.startswith('=') else rest)\n                    stop = True\n                value = self._get_value_from_state(opt, option, state)\n            else:\n                if i < len(arg) and arg[i] == '=':\n                    raise BadOptionUsage(opt, f'Option {opt!r} does not take a value.')\n                value = None",
            1,
        )
        alt2 = orig.replace(
            "            if option.takes_value:\n                # Any characters left in arg?  Pretend they're the\n                # next arg, and stop consuming characters of arg.\n                if i < len(arg):\n                    state.rargs.insert(0, arg[i:])\n                    stop = True\n\n                value = self._get_value_from_state(opt, option, state)\n\n            else:\n                value = None",
            "            if option.takes_value:\n                if i < len(arg):\n                    val_slice = arg[i:].removeprefix('=')\n                    state.rargs.insert(0, val_slice)\n                    stop = True\n                value = self._get_value_from_state(opt, option, state)\n            elif arg[i:i+1] == '=':\n                raise BadOptionUsage(opt, f'Option {opt!r} does not take a value.')\n            else:\n                value = None",
            1,
        )
        lazy1 = orig.replace("                    state.rargs.insert(0, arg[i:])", "                    state.rargs.insert(0, arg[i + 1:] if arg[i] == '=' else arg[i:])", 1)
        lazy2 = orig.replace("                value = None", "                if i < len(arg) and arg[i] == '=':\n                    raise BadOptionUsage(opt, f'Option {opt!r} does not take a value.')\n                value = None", 1)
        return rel, [("startswith_eq", _patch(orig, alt1, rel)), ("removeprefix_eq", _patch(orig, alt2, rel))], [("missing_flag_reject", _patch(orig, lazy1, rel)), ("missing_val_strip", _patch(orig, lazy2, rel))]

    if arch == BehavioralArchetype.TESTING_AND_IO:
        if tier == DifficultyTier.TIER_1_EASY:
            rel = "src/click/utils.py"
            orig = (target_repo / rel).read_text(encoding="utf-8")
            alt1 = orig.replace("        if self._f is not None:\n            self._f.close()", "        if self._f is not None:\n            try:\n                self._f.close()\n            finally:\n                if self.name != '-':\n                    self._f = None", 1)
            alt2 = orig.replace("        if self._f is not None:\n            self._f.close()", "        if self._f is None:\n            return\n        self._f.close()\n        if self.should_close and self.name != '-':\n            self._f = None", 1)
            lazy1 = orig.replace("        if self._f is not None:\n            self._f.close()", "        pass", 1)
            lazy2 = orig.replace("        if self._f is not None:\n            self._f.close()", "        self._f = None", 1)
            return rel, [("try_finally", _patch(orig, alt1, rel)), ("should_close_check", _patch(orig, alt2, rel))], [("noop_close", _patch(orig, lazy1, rel)), ("forget_close", _patch(orig, lazy2, rel))]

        if tier == DifficultyTier.TIER_2_MEDIUM:
            rel = "src/click/testing.py"
            orig = (target_repo / rel).read_text(encoding="utf-8")
            alt1 = orig.replace(
                "    def make_env(\n        self, overrides: t.Optional[t.Mapping[str, t.Optional[str]]] = None\n    ) -> t.Mapping[str, t.Optional[str]]:",
                "    def make_env(\n        self, overrides: t.Optional[t.Mapping[str, t.Optional[str]]] = None, *, unset_prefixes: t.Optional[t.Sequence[str]] = None\n    ) -> t.Mapping[str, t.Optional[str]]:",
                1,
            ).replace(
                "        rv = dict(self.env)",
                "        rv = dict(self.env)\n        if unset_prefixes:\n            prefixes = tuple(unset_prefixes)\n            if '' in prefixes:\n                raise ValueError('empty prefix')\n            for k in set(os.environ) | set(rv):\n                if k.startswith(prefixes):\n                    rv[k] = None",
                1,
            )
            alt2 = orig.replace(
                "    def make_env(\n        self, overrides: t.Optional[t.Mapping[str, t.Optional[str]]] = None\n    ) -> t.Mapping[str, t.Optional[str]]:",
                "    def make_env(\n        self, overrides: t.Optional[t.Mapping[str, t.Optional[str]]] = None, *, unset_prefixes: t.Optional[t.Sequence[str]] = None\n    ) -> t.Mapping[str, t.Optional[str]]:",
                1,
            ).replace(
                "        rv = dict(self.env)\n        if overrides:\n            rv.update(overrides)",
                "        rv = dict(self.env)\n        for pfx in (unset_prefixes or ()):\n            if not pfx:\n                raise ValueError('blank')\n            for k in list(os.environ) + list(rv):\n                if k.startswith(pfx):\n                    rv[k] = None\n        if overrides:\n            rv.update(overrides)",
                1,
            )
            lazy1 = orig.replace("    def make_env(\n        self, overrides: t.Optional[t.Mapping[str, t.Optional[str]]] = None\n    ) -> t.Mapping[str, t.Optional[str]]:", "    def make_env(\n        self, overrides: t.Optional[t.Mapping[str, t.Optional[str]]] = None, *, unset_prefixes: t.Optional[t.Sequence[str]] = None\n    ) -> t.Mapping[str, t.Optional[str]]:", 1)
            lazy2 = orig.replace("        rv = dict(self.env)\n        if overrides:\n            rv.update(overrides)\n        return rv", "        return {}", 1)
            return rel, [("tuple_startswith", _patch(orig, alt1, rel)), ("loop_prefixes", _patch(orig, alt2, rel))], [("ignore_prefixes", _patch(orig, lazy1, rel)), ("return_empty", _patch(orig, lazy2, rel))]

        rel = "src/click/termui.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        alt1 = orig.replace(
            '    if isinstance(color, int):\n        return f"{38 + offset};5;{color:d}"\n\n    if isinstance(color, (tuple, list)):\n        r, g, b = color\n        return f"{38 + offset};2;{r:d};{g:d};{b:d}"',
            '    if isinstance(color, bool):\n        raise KeyError(color)\n    if isinstance(color, int):\n        if not (0 <= color <= 255):\n            raise KeyError(color)\n        return f"{38 + offset};5;{color:d}"\n    if isinstance(color, (tuple, list)):\n        if len(color) != 3 or not all(type(c) is int and 0 <= c <= 255 for c in color):\n            raise KeyError(color)\n        r, g, b = color\n        return f"{38 + offset};2;{r:d};{g:d};{b:d}"\n    if isinstance(color, str) and color.startswith("#"):\n        h = color[1:]\n        if len(h) == 3:\n            h = h[0]*2 + h[1]*2 + h[2]*2\n        if len(h) != 6:\n            raise KeyError(color)\n        try:\n            vals = tuple(int(h[idx:idx+2], 16) for idx in (0, 2, 4))\n        except ValueError as e:\n            raise KeyError(color) from e\n        return f"{38 + offset};2;{vals[0]};{vals[1]};{vals[2]}"',
            1,
        )
        alt2 = orig.replace(
            '    if isinstance(color, int):\n        return f"{38 + offset};5;{color:d}"\n\n    if isinstance(color, (tuple, list)):\n        r, g, b = color\n        return f"{38 + offset};2;{r:d};{g:d};{b:d}"',
            '    if isinstance(color, bool):\n        raise KeyError(color)\n    if isinstance(color, int):\n        if color not in range(256):\n            raise KeyError(color)\n        return f"{38 + offset};5;{color}"\n    if isinstance(color, (tuple, list)):\n        if len(color) != 3:\n            raise KeyError(color)\n        r, g, b = color\n        if any(isinstance(v, bool) or not isinstance(v, int) or v not in range(256) for v in (r, g, b)):\n            raise KeyError(color)\n        return f"{38 + offset};2;{r};{g};{b}"\n    if isinstance(color, str) and color[:1] == "#":\n        raw = color[1:]\n        if len(raw) == 3:\n            raw = "".join(c + c for c in raw)\n        if len(raw) != 6 or not all(c in "0123456789abcdefABCDEF" for c in raw):\n            raise KeyError(color)\n        r, g, b = int(raw[:2], 16), int(raw[2:4], 16), int(raw[4:], 16)\n        return f"{38 + offset};2;{r};{g};{b}"',
            1,
        )
        lazy1 = orig.replace("    return str(_ansi_colors[color] + offset)", '    if isinstance(color, str) and color.startswith("#"):\n        return f"{38 + offset};2;0;0;0"\n    return str(_ansi_colors[color] + offset)', 1)
        lazy2 = orig.replace('    if isinstance(color, int):\n        return f"{38 + offset};5;{color:d}"', '    if isinstance(color, int) and not isinstance(color, bool):\n        return f"{38 + offset};5;{color:d}"', 1)
        return rel, [("slice_hex", _patch(orig, alt1, rel)), ("range_256", _patch(orig, alt2, rel))], [("always_black_hex", _patch(orig, lazy1, rel)), ("missing_hex_and_bounds", _patch(orig, lazy2, rel))]

    # LIFECYCLE_HOOKS
    rel = "src/click/core.py"
    orig = (target_repo / rel).read_text(encoding="utf-8")
    if tier == DifficultyTier.TIER_1_EASY:
        alt1 = orig.replace(
            "        if self.expose_value:\n"
            "            ctx.params[self.name] = value  # type: ignore\n\n"
            "        return value, args",
            '        if not ctx.resilient_parsing and self.callback is not None and ctx.meta.get("click.track_callbacks"):\n'
            '            log = ctx.meta.setdefault("click.callback_trace", [])\n'
            "            if isinstance(log, list) and self.name is not None:\n"
            "                log.append((self.name, bool(self.is_eager), bool(self.expose_value)))\n"
            "        if self.expose_value:\n"
            "            ctx.params[self.name] = value  # type: ignore\n\n"
            "        return value, args",
            1,
        )
        alt2 = orig.replace(
            "        if self.expose_value:\n"
            "            ctx.params[self.name] = value  # type: ignore\n\n"
            "        return value, args",
            '        if self.name is not None and ctx.meta.get("click.track_callbacks") and self.callback and not ctx.resilient_parsing:\n'
            '            if "click.callback_trace" not in ctx.meta:\n'
            '                ctx.meta["click.callback_trace"] = []\n'
            '            if isinstance(ctx.meta["click.callback_trace"], list):\n'
            '                ctx.meta["click.callback_trace"].append((self.name, bool(self.is_eager), bool(self.expose_value)))\n'
            "        if self.expose_value:\n"
            "            ctx.params[self.name] = value  # type: ignore\n\n"
            "        return value, args",
            1,
        )
        lazy1 = orig.replace(
            "        if self.expose_value:\n            ctx.params[self.name] = value  # type: ignore",
            '        ctx.meta.setdefault("click.callback_trace", []).append((self.name, True, True))',
            1,
        )
        lazy2 = orig.replace(
            "        if self.expose_value:\n            ctx.params[self.name] = value  # type: ignore",
            '        if ctx.meta.get("click.track_callbacks"):\n'
            '            ctx.meta.setdefault("click.callback_trace", []).append((self.name, False, True))\n'
            "        if self.expose_value:\n"
            "            ctx.params[self.name] = value  # type: ignore",
            1,
        )
        return rel, [("reordered_guard", _patch(orig, alt1, rel)), ("explicit_init_trace", _patch(orig, alt2, rel))], [("always_expose_false_stub", _patch(orig, lazy1, rel)), ("wrong_trace_flags", _patch(orig, lazy2, rel))]

    if tier == DifficultyTier.TIER_2_MEDIUM:
        alt1 = orig.replace(
            "    def call_on_close(self, f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:",
            "    def call_on_close(self, f: t.Callable[..., t.Any], *args: t.Any, **kwargs: t.Any) -> t.Callable[..., t.Any]:",
            1,
        ).replace(
            "        return self._exit_stack.callback(f)",
            "        if not callable(f):\n"
            "            raise TypeError('f must be callable')\n"
            "        if args or kwargs:\n"
            "            return self._exit_stack.callback(f, *args, **kwargs)\n"
            "        return self._exit_stack.callback(f)",
            1,
        )
        alt2 = orig.replace(
            "    def call_on_close(self, f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:",
            "    def call_on_close(self, f: t.Callable[..., t.Any], *args: t.Any, **kwargs: t.Any) -> t.Callable[..., t.Any]:",
            1,
        ).replace(
            "        return self._exit_stack.callback(f)",
            "        if not callable(f):\n"
            "            raise TypeError(f'{f!r} is not callable')\n"
            "        self._exit_stack.callback(f, *args, **kwargs)\n"
            "        return f",
            1,
        )
        lazy1 = orig.replace(
            "    def call_on_close(self, f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:",
            "    def call_on_close(self, f: t.Callable[..., t.Any], *args: t.Any, **kwargs: t.Any) -> t.Callable[..., t.Any]:",
            1,
        ).replace(
            "        return self._exit_stack.callback(f)",
            "        return self._exit_stack.callback(f)",
            1,
        ).replace(
            "        return self._exit_stack.callback(f)",
            "        return f",
            1,
        )
        lazy2 = orig.replace(
            "    def call_on_close(self, f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:",
            "    def call_on_close(self, f: t.Callable[..., t.Any], *args: t.Any, **kwargs: t.Any) -> t.Callable[..., t.Any]:",
            1,
        )
        return rel, [("branch_args_kwargs", _patch(orig, alt1, rel)), ("explicit_return_f", _patch(orig, alt2, rel))], [("drop_registration", _patch(orig, lazy1, rel)), ("drop_callable_guard_and_forward", _patch(orig, lazy2, rel))]

    alt1 = orig.replace(
        "        def _process_result(value: t.Any) -> t.Any:\n"
        "            if self._result_callback is not None:\n"
        "                value = ctx.invoke(self._result_callback, value, **ctx.params)\n"
        "            return value",
        "        def _process_result(value: t.Any) -> t.Any:\n"
        "            if self._result_callback is None:\n"
        "                return value\n"
        '            if self.chain and isinstance(value, list) and ctx.meta.get("click.filter_none_results"):\n'
        "                value = [item for item in value if item is not None]\n"
        '            ctx.meta["click.last_result_count"] = len(value) if isinstance(value, list) else (0 if value is None else 1)\n'
        "            return ctx.invoke(self._result_callback, value, **ctx.params)",
        1,
    )
    alt2 = orig.replace(
        "        def _process_result(value: t.Any) -> t.Any:\n"
        "            if self._result_callback is not None:\n"
        "                value = ctx.invoke(self._result_callback, value, **ctx.params)\n"
        "            return value",
        "        def _process_result(value: t.Any) -> t.Any:\n"
        "            if self._result_callback is not None:\n"
        "                filtered = value\n"
        '                if self.chain and ctx.meta.get("click.filter_none_results") and isinstance(filtered, list):\n'
        "                    filtered = list(filter(lambda x: x is not None, filtered))\n"
        '                count = len(filtered) if isinstance(filtered, list) else int(filtered is not None)\n'
        '                ctx.meta["click.last_result_count"] = count\n'
        "                value = ctx.invoke(self._result_callback, filtered, **ctx.params)\n"
        "            return value",
        1,
    )
    lazy1 = orig.replace(
        "            if self._result_callback is not None:\n                value = ctx.invoke(self._result_callback, value, **ctx.params)",
        "            if self._result_callback is not None:\n                value = [] if self.chain else value",
        1,
    )
    lazy2 = orig.replace(
        "            if self._result_callback is not None:\n                value = ctx.invoke(self._result_callback, value, **ctx.params)",
        "            if self._result_callback is not None:\n"
        '                ctx.meta["click.last_result_count"] = 999\n'
        "                value = ctx.invoke(self._result_callback, value, **ctx.params)",
        1,
    )
    return rel, [("early_return_ternary", _patch(orig, alt1, rel)), ("builtin_filter_count", _patch(orig, alt2, rel))], [("skip_callback", _patch(orig, lazy1, rel)), ("fake_count", _patch(orig, lazy2, rel))]


@pytest.mark.parametrize("arch,tier", ALL_PAIRS)
def test_rubric_alternate_passes_and_lazy_fails(arch: BehavioralArchetype, tier: DifficultyTier, tmp_path: Path):
    """Every task's test.patch must accept 2 distinct valid patches and reject 2 distinct lazy stubs."""
    cfg = PipelineConfig(seed=42)
    synth = TaskSynthesizer(cfg)
    cand = synth.generate_task("rubric_check", arch, tier, seed=42)
    _, alts, lazies = _make_alternates_and_lazies(arch, tier, cfg.target_repo)
    assert len(alts) >= 2 and len(lazies) >= 2

    # 1. Both distinct alternate valid implementations MUST pass test.patch
    for idx, (alt_name, alt_patch) in enumerate(alts):
        assert alt_patch.strip(), f"Alternate '{alt_name}' produced empty diff for {arch}/{tier}"
        with GitWorktreeSandbox(cfg.target_repo, cfg.pinned_commit, tmp_path / f"alt_{idx}") as sb:
            ok, msg = sb.apply_patch(alt_patch)
            assert ok, f"Alternate '{alt_name}' failed to apply for {arch}/{tier}: {msg}"
            ok_t, msg_t = sb.apply_patch(cand.test_patch)
            assert ok_t, f"Test patch failed to apply: {msg_t}"
            rc_alt, out_alt = sb.run_pytest(cand.test_file_path)
            assert rc_alt == 0, f"Alternate '{alt_name}' failed for {arch}/{tier}:\n{out_alt}"

    # 2. Both distinct lazy/stub implementations MUST fail test.patch
    for idx, (lazy_name, lazy_patch) in enumerate(lazies):
        assert lazy_patch.strip(), f"Lazy stub '{lazy_name}' produced empty diff for {arch}/{tier}"
        with GitWorktreeSandbox(cfg.target_repo, cfg.pinned_commit, tmp_path / f"lazy_{idx}") as sb:
            ok, msg = sb.apply_patch(lazy_patch)
            assert ok, f"Lazy stub '{lazy_name}' failed to apply for {arch}/{tier}: {msg}"
            ok_t, _ = sb.apply_patch(cand.test_patch)
            assert ok_t
            rc_lazy, _ = sb.run_pytest(cand.test_file_path)
            assert rc_lazy != 0, f"Lazy stub '{lazy_name}' unexpectedly passed for {arch}/{tier}!"
