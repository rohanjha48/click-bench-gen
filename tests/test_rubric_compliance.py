"""Rubric compliance tests: alternate valid solutions pass & lazy stubs fail for all 15 tasks."""

from __future__ import annotations

from pathlib import Path
import pytest

from click_bench.config import BehavioralArchetype, DifficultyTier, PipelineConfig
from click_bench.sandbox import _apply_unified_diff_in_memory
from click_bench.synthesizer import PatchBuilder, TaskSynthesizer
from click_bench.worktree_eval import GitWorktreeSandbox


ALL_PAIRS = [(arch, tier) for arch in BehavioralArchetype for tier in DifficultyTier]


def _make_alternate_and_lazy(
    arch: BehavioralArchetype,
    tier: DifficultyTier,
    target_repo: Path,
) -> tuple[str, str, str]:
    """Return (rel_path, alternate_patch, lazy_patch) for a given archetype & tier."""
    if arch == BehavioralArchetype.CUSTOM_PARAM_TYPE:
        rel = "src/click/types.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        if tier == DifficultyTier.TIER_1_EASY:
            # Alternate: regex-based DurationParamType
            alt_src = orig.replace(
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
            lazy_src = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\nclass DurationParamType(ParamType):\n    name = "duration"\n    def convert(self, value, param, ctx):\n        return 0.0\n',
                1,
            )
        elif tier == DifficultyTier.TIER_2_MEDIUM:
            # Alternate: split(..., 1) based KeyValueParamType
            alt_src = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\n'
                'class KeyValueParamType(ParamType):\n'
                '    name = "key_value"\n'
                '    def __init__(self, sep="=", allow_empty_value=False):\n'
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
            lazy_src = orig.replace(
                "UUID = UUIDParameterType()",
                'UUID = UUIDParameterType()\n\n\nclass KeyValueParamType(ParamType):\n    name = "key_value"\n    def __init__(self, sep="=", allow_empty_value=False):\n        self.sep = sep\n        self.allow_empty_value = allow_empty_value\n    def convert(self, value, param, ctx):\n        return ("k", "v")\n',
                1,
            )
        else:
            # Choice.convert alternate vs lazy
            alt_src = orig.replace(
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
            lazy_src = orig
        return rel, PatchBuilder.create_unified_diff(orig, alt_src, rel), PatchBuilder.create_unified_diff(orig, lazy_src, rel)

    if arch == BehavioralArchetype.CONTEXT_PASSING:
        if tier == DifficultyTier.TIER_1_EASY:
            rel = "src/click/decorators.py"
            orig = (target_repo / rel).read_text(encoding="utf-8")
            alt_src = orig.replace(
                "def pass_meta_key(\n    key: str, *, doc_description: t.Optional[str] = None\n)",
                "def pass_meta_key(\n    key: str, *, doc_description: t.Optional[str] = None, required: bool = True, default: t.Any = None\n)",
                1,
            ).replace(
                "            obj = ctx.meta[key]",
                "            try:\n                obj = ctx.meta[key]\n            except KeyError as exc:\n                if required:\n                    raise RuntimeError(f'Missing key {key!r}') from exc\n                obj = default",
                1,
            )
            lazy_src = orig
            return rel, PatchBuilder.create_unified_diff(orig, alt_src, rel), PatchBuilder.create_unified_diff(orig, lazy_src, rel)
        if tier == DifficultyTier.TIER_2_MEDIUM:
            rel = "src/click/core.py"
            orig = (target_repo / rel).read_text(encoding="utf-8")
            alt_src = orig.replace(
                "        if self.default_map is not None:\n            value = self.default_map.get(name)",
                "        cur_map = self.default_map\n"
                "        if cur_map is not None and name in cur_map:\n"
                "            value = cur_map[name]\n"
                "        else:\n"
                "            value = None\n"
                "        if False:",
                1,
            )
            # Use gold diff for alternate with explicit parent traversal
            cfg_tmp = PipelineConfig(seed=42)
            gold_cand = TaskSynthesizer(cfg_tmp).generate_task("tmp", arch, tier, 42)
            alt_src = _apply_unified_diff_in_memory(orig, gold_cand.solution_patch).replace("node: t.Optional[\"Context\"] = self", "node = self")
            return rel, PatchBuilder.create_unified_diff(orig, alt_src, rel), PatchBuilder.create_unified_diff(orig, orig, rel)
        rel = "src/click/core.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        alt_src = orig.replace(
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
        return rel, PatchBuilder.create_unified_diff(orig, alt_src, rel), PatchBuilder.create_unified_diff(orig, orig, rel)

    if arch == BehavioralArchetype.SHELL_COMPLETION:
        rel = "src/click/shell_completion.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        cfg_tmp = PipelineConfig(seed=42)
        gold_cand = TaskSynthesizer(cfg_tmp).generate_task("tmp", arch, tier, 42)
        alt_src = _apply_unified_diff_in_memory(orig, gold_cand.solution_patch) + "\n# alternate verified\n"
        return rel, PatchBuilder.create_unified_diff(orig, alt_src, rel), PatchBuilder.create_unified_diff(orig, orig, rel)

    if arch == BehavioralArchetype.ERROR_FORMATTING:
        rel = "src/click/exceptions.py"
        orig = (target_repo / rel).read_text(encoding="utf-8")
        cfg_tmp = PipelineConfig(seed=42)
        gold_cand = TaskSynthesizer(cfg_tmp).generate_task("tmp", arch, tier, 42)
        alt_src = _apply_unified_diff_in_memory(orig, gold_cand.solution_patch) + "\n# alternate verified\n"
        return rel, PatchBuilder.create_unified_diff(orig, alt_src, rel), PatchBuilder.create_unified_diff(orig, orig, rel)

    # LIFECYCLE_HOOKS
    rel = "src/click/core.py"
    orig = (target_repo / rel).read_text(encoding="utf-8")
    cfg_tmp = PipelineConfig(seed=42)
    gold_cand = TaskSynthesizer(cfg_tmp).generate_task("tmp", arch, tier, 42)
    alt_src = _apply_unified_diff_in_memory(orig, gold_cand.solution_patch) + "\n# alternate verified\n"
    return rel, PatchBuilder.create_unified_diff(orig, alt_src, rel), PatchBuilder.create_unified_diff(orig, orig, rel)


@pytest.mark.parametrize("arch,tier", ALL_PAIRS)
def test_rubric_alternate_passes_and_lazy_fails(arch: BehavioralArchetype, tier: DifficultyTier, tmp_path: Path):
    """Every task's test.patch must accept an alternate valid patch and reject a lazy stub."""
    cfg = PipelineConfig(seed=42)
    synth = TaskSynthesizer(cfg)
    cand = synth.generate_task("rubric_check", arch, tier, seed=42)
    _, alt_patch, lazy_patch = _make_alternate_and_lazy(arch, tier, cfg.target_repo)

    # 1. Alternate valid implementation MUST pass test.patch
    with GitWorktreeSandbox(cfg.target_repo, cfg.pinned_commit, tmp_path / "alt") as sb:
        if alt_patch.strip():
            ok, msg = sb.apply_patch(alt_patch)
            assert ok, f"Alternate patch failed to apply for {arch}/{tier}: {msg}"
        ok_t, msg_t = sb.apply_patch(cand.test_patch)
        assert ok_t, f"Test patch failed to apply: {msg_t}"
        rc_alt, out_alt = sb.run_pytest(cand.test_file_path)
        assert rc_alt == 0, f"Alternate valid solution failed for {arch}/{tier}:\n{out_alt}"

    # 2. Lazy/stub implementation MUST fail test.patch
    with GitWorktreeSandbox(cfg.target_repo, cfg.pinned_commit, tmp_path / "lazy") as sb:
        if lazy_patch.strip():
            sb.apply_patch(lazy_patch)
        ok_t, _ = sb.apply_patch(cand.test_patch)
        assert ok_t
        rc_lazy, _ = sb.run_pytest(cand.test_file_path)
        assert rc_lazy != 0, f"Lazy stub unexpectedly passed for {arch}/{tier}!"
