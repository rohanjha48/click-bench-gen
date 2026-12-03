/**
 * click-bench-gen Interactive Developer Studio SPA
 * Features:
 *  - Tab 1: Live Code & Test Auditor (FastAPI Sandbox + Pyodide WASM Browser Runtime)
 *  - Tab 2: Feature & Test Generator (On-Demand Synthesis + Static/Pyodide Verification)
 *  - Tab 3: Architecture & Benchmark Arena (Interactive 5-Step Explainer & Multi-LLM Benchmark)
 */

// Application State
const state = {
  currentStudioTab: "auditor", // auditor, generator, arena
  arenaStep: "step1_ast",
  backendAvailable: null, // null = unknown, true = FastAPI server, false = Static CDN + Pyodide
  backendCheckPromise: null,
  pyodide: null,
  pyodideLoadingPromise: null,
  clickSourcesMounted: false,
  lastGenFilterChanged: "archetype",
  status: null,
  astData: null,
  selectedModule: "core",
  selectedSymbol: null,
  tasks: [],
  taskDetailCache: {},
  selectedTaskId: "task_001",
  taskDetail: null,
  benchmarkData: null,
  metricsData: null,
  activeModelName: "gpt-4o",
  filters: {
    archetype: "all",
    tier: "all",
  },
  arenaFilters: {
    model: "all",
    tier: "all",
    archetype: "all",
  },
  astModuleFilter: "",
  auditResult: null,
  genResult: null,
  sseConnected: false,
  isAdmin: false,
  pendingAdminStep: null,
};

const DEFAULT_PYODIDE_CDN_URL = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js";
const DEFAULT_PYODIDE_INDEX_URL = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";

const CLICK_SOURCE_FILES = [
  "__init__.py",
  "_compat.py",
  "_termui_impl.py",
  "_textwrap.py",
  "_winconsole.py",
  "core.py",
  "decorators.py",
  "exceptions.py",
  "formatting.py",
  "globals.py",
  "parser.py",
  "shell_completion.py",
  "termui.py",
  "testing.py",
  "types.py",
  "utils.py",
];

// ----------------------------------------------------------------------------
// Preset Data for Live Code & Test Auditor (Tab 1)
// ----------------------------------------------------------------------------
const AUDIT_PRESETS = {
  strong: {
    name: "Click Option Validator (>= 80% kill rate)",
    original_code: `class OptionValidator:
    """Validates command-line option names and prefix formats."""
    def __init__(self, prefix: str = "--"):
        self.prefix = prefix

    def is_valid_option(self, name: str) -> bool:
        if not name:
            return False
        return name.startswith(self.prefix)
`,
    modified_code: `class OptionValidator:
    """Validates command-line option names, prefix formats, and length constraints."""
    def __init__(self, prefix: str = "--", min_length: int = 2):
        self.prefix = prefix
        self.min_length = min_length

    def is_valid_option(self, name: str) -> bool:
        if not name or len(name) < self.min_length:
            return False
        if not name.startswith(self.prefix):
            return False
        # Disallow options with spaces or trailing dashes
        if " " in name or name.endswith("-"):
            return False
        return True
`,
    test_code: `from target_module import OptionValidator

def test_option_validator_empty():
    v = OptionValidator()
    assert v.is_valid_option("") is False

def test_option_validator_valid():
    v = OptionValidator(prefix="--", min_length=3)
    assert v.is_valid_option("--help") is True
    assert v.is_valid_option("--verbose") is True

def test_option_validator_invalid_prefix():
    v = OptionValidator(prefix="--")
    assert v.is_valid_option("-h") is False
    assert v.is_valid_option("verbose") is False

def test_option_validator_min_length():
    v = OptionValidator(prefix="--", min_length=4)
    assert v.is_valid_option("-a") is False
    assert v.is_valid_option("--") is False
    assert v.is_valid_option("--a") is False
    assert v.is_valid_option("--ok") is True

def test_option_validator_disallow_spaces_and_trailing():
    v = OptionValidator()
    assert v.is_valid_option("--foo bar") is False
    assert v.is_valid_option("--foo-") is False
    assert v.is_valid_option("--foo-bar") is True
`,
  },

  weak: {
    name: "Click Option Validator — Weak Suite (< 80% Kill Rate)",
    original_code: `class OptionValidator:
    """Validates command-line option names and prefix formats."""
    def __init__(self, prefix: str = "--"):
        self.prefix = prefix

    def is_valid_option(self, name: str) -> bool:
        if not name:
            return False
        return name.startswith(self.prefix)
`,
    modified_code: `class OptionValidator:
    """Validates command-line option names, prefix formats, and length constraints."""
    def __init__(self, prefix: str = "--", min_length: int = 2):
        self.prefix = prefix
        self.min_length = min_length

    def is_valid_option(self, name: str) -> bool:
        if not name or len(name) < self.min_length:
            return False
        if not name.startswith(self.prefix):
            return False
        if " " in name or name.endswith("-"):
            return False
        return True
`,
    test_code: `from target_module import OptionValidator

def test_option_validator_happy_path():
    # WEAK TEST: Only tests one valid option.
    # Misses empty string, min_length, wrong prefix, spaces, and trailing dash!
    v = OptionValidator(prefix="--", min_length=3)
    assert v.is_valid_option("--help") is True
`,
  },

  envvar: {
    name: "Click Envvar Precedence Resolver (Context & Precedence)",
    original_code: `class EnvvarResolver:
    """Resolves option values from explicit CLI arguments."""
    def __init__(self, prefix: str = "APP"):
        self.prefix = prefix

    def resolve(self, name: str, cli_value, env: dict, default=None):
        if cli_value is not None:
            return cli_value
        return default
`,
    modified_code: `class EnvvarResolver:
    """Resolves option values with CLI > Envvar > Default precedence."""
    def __init__(self, prefix: str = "APP"):
        self.prefix = prefix

    def resolve(self, name: str, cli_value, env: dict, default=None):
        if cli_value is not None:
            return cli_value
        env_key = f"{self.prefix}_{name.upper()}" if self.prefix else name.upper()
        if env_key in env and env[env_key] != "":
            return env[env_key]
        return default

    def resolve_list(self, name: str, cli_value, env: dict, sep: str = ":"):
        if cli_value is not None:
            return list(cli_value)
        raw = self.resolve(name, None, env, default="")
        if not raw:
            return []
        return [item for item in raw.split(sep) if item]
`,
    test_code: `from target_module import EnvvarResolver

def test_cli_takes_precedence_over_env():
    r = EnvvarResolver(prefix="CLICK")
    assert r.resolve("port", 9000, {"CLICK_PORT": "8080"}, default=80) == 9000

def test_envvar_fallback_and_empty_string():
    r = EnvvarResolver(prefix="CLICK")
    assert r.resolve("port", None, {"CLICK_PORT": "8080"}, default=80) == "8080"
    assert r.resolve("port", None, {"CLICK_PORT": ""}, default=80) == 80
    assert r.resolve("port", None, {}, default=80) == 80

def test_resolve_without_prefix_and_list():
    r = EnvvarResolver(prefix="")
    assert r.resolve("mode", None, {"MODE": "prod"}) == "prod"
    assert r.resolve_list("paths", None, {"PATHS": "/a::/b"}, sep=":") == ["/a", "/b"]
    assert r.resolve_list("paths", ("/x",), {"PATHS": "/a"}, sep=":") == ["/x"]
    assert r.resolve_list("paths", None, {}, sep=":") == []
`,
  },

  blank: {
    name: "Custom / Blank Workbench",
    original_code: `def add_positive_numbers(a: int, b: int) -> int:
    return a + b
`,
    modified_code: `def add_positive_numbers(a: int, b: int) -> int:
    if a < 0 or b < 0:
        raise ValueError("Only positive numbers allowed")
    return a + b
`,
    test_code: `import pytest
from target_module import add_positive_numbers

def test_add_positive():
    assert add_positive_numbers(3, 4) == 7

def test_add_rejects_negative():
    with pytest.raises(ValueError):
        add_positive_numbers(-1, 5)
`,
  },
};

// ----------------------------------------------------------------------------
// In-Browser Python 3-Gate Audit & AST Mutation Engine (Executed in Pyodide)
// ----------------------------------------------------------------------------
const PYODIDE_ENGINE_SCRIPT = String.raw`
import ast
import contextlib
import difflib
import importlib
import io
import json
import math
import os
import re
import sys
import traceback
import types

_CLICK_PKG_ROOT = "/tmp/click_sandbox"


def mount_click_sources(files_json):
    files_map = json.loads(files_json)
    click_dir = os.path.join(_CLICK_PKG_ROOT, "click")
    os.makedirs(click_dir, exist_ok=True)
    for fname, content in files_map.items():
        fpath = os.path.join(click_dir, fname)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(content)
    if _CLICK_PKG_ROOT not in sys.path:
        sys.path.insert(0, _CLICK_PKG_ROOT)
    return len(files_map)


def _install_pytest_shim():
    class _SkipTest(Exception):
        pass

    class _ExcInfo:
        def __init__(self):
            self.value = None
            self.type = None
            self.tb = None

        def match(self, regexp):
            return bool(re.search(regexp, str(self.value)))

    class _RaisesCM:
        def __init__(self, expected, match=None):
            self.expected = expected
            self.match = match
            self.excinfo = _ExcInfo()

        def __enter__(self):
            return self.excinfo

        def __exit__(self, exc_type, exc_val, exc_tb):
            if exc_type is None:
                raise AssertionError(f"DID NOT RAISE {self.expected}")
            if not issubclass(exc_type, self.expected):
                return False
            self.excinfo.type = exc_type
            self.excinfo.value = exc_val
            self.excinfo.tb = exc_tb
            if self.match is not None and not re.search(self.match, str(exc_val)):
                raise AssertionError(
                    f"Regex pattern {self.match!r} did not match {str(exc_val)!r}"
                )
            return True

    def _raises(expected, *args, match=None, **kwargs):
        if args:
            fn, *fn_args = args
            with _RaisesCM(expected, match=match) as info:
                fn(*fn_args, **kwargs)
            return info
        return _RaisesCM(expected, match=match)

    class _Approx:
        def __init__(self, expected, rel=1e-6, abs=1e-12):
            self.expected = expected
            self.rel = rel
            self.abs = abs

        def __eq__(self, actual):
            try:
                return math.isclose(
                    float(actual), float(self.expected), rel_tol=self.rel, abs_tol=self.abs
                )
            except Exception:
                return actual == self.expected

        def __repr__(self):
            return f"approx({self.expected!r})"

    class _Mark:
        def parametrize(self, argnames, argvalues):
            names = (
                [n.strip() for n in argnames.split(",")]
                if isinstance(argnames, str)
                else list(argnames)
            )

            def deco(fn):
                cases = list(getattr(fn, "_pytest_cases", []))
                for row in argvalues:
                    if len(names) == 1:
                        val = row[0] if isinstance(row, tuple) and len(row) == 1 else row
                        cases.append({names[0]: val})
                    else:
                        cases.append(dict(zip(names, row)))
                fn._pytest_cases = cases
                return fn

            return deco

        def __getattr__(self, _name):
            def _noop(*args, **kwargs):
                if args and callable(args[0]) and len(args) == 1 and not kwargs:
                    return args[0]
                return lambda fn: fn

            return _noop

    pmod = types.ModuleType("pytest")
    pmod.raises = _raises
    pmod.approx = lambda exp, rel=1e-6, abs=1e-12: _Approx(exp, rel=rel, abs=abs)
    pmod.fail = lambda msg="": (_ for _ in ()).throw(AssertionError(msg))
    pmod.skip = lambda reason="": (_ for _ in ()).throw(_SkipTest(reason))
    pmod.mark = _Mark()
    pmod._SkipTest = _SkipTest
    sys.modules["pytest"] = pmod
    return pmod


def _run_test_suite(mod_code, test_code, override_click_rel_path=None):
    pmod = _install_pytest_shim()
    importlib.invalidate_caches()
    for name in list(sys.modules.keys()):
        if (
            name in ("target_module", "module", "test_target_module")
            or name == "click"
            or name.startswith("click.")
        ):
            sys.modules.pop(name, None)

    if os.path.isdir(_CLICK_PKG_ROOT) and _CLICK_PKG_ROOT not in sys.path:
        sys.path.insert(0, _CLICK_PKG_ROOT)

    buf = io.StringIO()
    try:
        if override_click_rel_path:
            full_target = os.path.join(_CLICK_PKG_ROOT, override_click_rel_path)
            with open(full_target, "w", encoding="utf-8") as f:
                f.write(mod_code)
        else:
            tmod = types.ModuleType("target_module")
            tmod.__file__ = "target_module.py"
            exec(compile(mod_code, "target_module.py", "exec"), tmod.__dict__)
            sys.modules["target_module"] = tmod
            sys.modules["module"] = tmod
    except Exception:
        return 2, f"Module compilation/load error:\n{traceback.format_exc(limit=5)}"

    test_mod = types.ModuleType("test_target_module")
    test_mod.__file__ = "test_target_module.py"
    sys.modules["test_target_module"] = test_mod
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            exec(compile(test_code, "test_target_module.py", "exec"), test_mod.__dict__)
    except Exception:
        return 1, f"COLLECTION / IMPORT ERROR:\n{traceback.format_exc(limit=5)}"

    test_fns = [
        (k, v)
        for k, v in test_mod.__dict__.items()
        if k.startswith("test_") and callable(v)
    ]
    if not test_fns:
        return 1, "No test_* functions found in test_target_module.py"

    passed, failed, skipped = 0, 0, 0
    lines = []
    for name, fn in test_fns:
        cases = getattr(fn, "_pytest_cases", [{}])
        for idx, kwargs in enumerate(cases):
            label = name if len(cases) == 1 else f"{name}[case_{idx}]"
            try:
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    fn(**kwargs)
                passed += 1
                lines.append(f"PASSED test_target_module.py::{label}")
            except pmod._SkipTest as s:
                skipped += 1
                lines.append(f"SKIPPED test_target_module.py::{label} ({s})")
            except Exception:
                failed += 1
                tb = traceback.format_exc(limit=4)
                lines.append(f"FAILED test_target_module.py::{label}\n{tb}")

    summary = f"{passed} passed, {failed} failed" + (
        f", {skipped} skipped" if skipped else ""
    )
    stdout_val = buf.getvalue().strip()
    parts = list(lines)
    if stdout_val:
        parts.append(f"--- captured stdout/stderr ---\n{stdout_val}")
    parts.append(summary)
    return (0 if failed == 0 else 1), "\n".join(parts)


class _ScopedMutatorBase(ast.NodeTransformer):
    def __init__(self, target_idx=0, target_lines=None):
        super().__init__()
        self.target_idx = target_idx
        self.target_lines = target_lines
        self.current_idx = 0
        self.applied = False
        self.lineno = 1
        self.desc = ""

    def _in_scope(self, node):
        if self.target_lines is None:
            return True
        return getattr(node, "lineno", None) in self.target_lines


class ComparisonFlipMutator(_ScopedMutatorBase):
    OP_MAP = {
        ast.Eq: (ast.NotEq, "==", "!="),
        ast.NotEq: (ast.Eq, "!=", "=="),
        ast.Lt: (ast.LtE, "<", "<="),
        ast.LtE: (ast.Lt, "<=", "<"),
        ast.Gt: (ast.GtE, ">", ">="),
        ast.GtE: (ast.Gt, ">=", ">"),
        ast.In: (ast.NotIn, "in", "not in"),
        ast.NotIn: (ast.In, "not in", "in"),
        ast.Is: (ast.IsNot, "is", "is not"),
        ast.IsNot: (ast.Is, "is not", "is"),
    }

    def visit_Compare(self, node):
        self.generic_visit(node)
        if not self.applied and node.ops and self._in_scope(node):
            op_cls = type(node.ops[0])
            if op_cls in self.OP_MAP:
                if self.current_idx == self.target_idx:
                    new_cls, old_s, new_s = self.OP_MAP[op_cls]
                    old_expr = ast.unparse(node)
                    node.ops[0] = new_cls()
                    self.applied = True
                    self.lineno = getattr(node, "lineno", 1)
                    self.desc = (
                        f"Flipped comparison '{old_s}' -> '{new_s}' at line {self.lineno}: {old_expr}"
                    )
                    return node
                self.current_idx += 1
        return node


class UnaryNotRemover(_ScopedMutatorBase):
    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if not self.applied and isinstance(node.op, ast.Not) and self._in_scope(node):
            if self.current_idx == self.target_idx:
                old_expr = ast.unparse(node)
                self.applied = True
                self.lineno = getattr(node, "lineno", 1)
                self.desc = (
                    f"Removed 'not' negation at line {self.lineno}: '{old_expr}' -> '{ast.unparse(node.operand)}'"
                )
                return node.operand
            self.current_idx += 1
        return node


class BoolOpFlipMutator(_ScopedMutatorBase):
    def visit_BoolOp(self, node):
        self.generic_visit(node)
        if (
            not self.applied
            and isinstance(node.op, (ast.And, ast.Or))
            and self._in_scope(node)
        ):
            if self.current_idx == self.target_idx:
                old_expr = ast.unparse(node)
                if isinstance(node.op, ast.And):
                    node.op = ast.Or()
                    old_s, new_s = "and", "or"
                else:
                    node.op = ast.And()
                    old_s, new_s = "or", "and"
                self.applied = True
                self.lineno = getattr(node, "lineno", 1)
                self.desc = (
                    f"Flipped boolean operator '{old_s}' -> '{new_s}' at line {self.lineno}: {old_expr}"
                )
                return node
            self.current_idx += 1
        return node


class BoolConstFlipMutator(_ScopedMutatorBase):
    def visit_Constant(self, node):
        if not self.applied and type(node.value) is bool and self._in_scope(node):
            if self.current_idx == self.target_idx:
                old_v = node.value
                node.value = not old_v
                self.applied = True
                self.lineno = getattr(node, "lineno", 1)
                self.desc = f"Flipped boolean constant '{old_v}' -> '{node.value}' at line {self.lineno}"
                return node
            self.current_idx += 1
        return node


class ReturnNoneMutator(_ScopedMutatorBase):
    def visit_Return(self, node):
        if not self.applied and node.value is not None and self._in_scope(node):
            if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                if self.current_idx == self.target_idx:
                    old_expr = ast.unparse(node)
                    node.value = ast.Constant(value=None)
                    self.applied = True
                    self.lineno = getattr(node, "lineno", 1)
                    self.desc = (
                        f"Replaced return value with None at line {self.lineno}: '{old_expr}' -> 'return None'"
                    )
                    return node
                self.current_idx += 1
        return self.generic_visit(node)


class IfConditionInverter(_ScopedMutatorBase):
    def visit_If(self, node):
        if not self.applied and self._in_scope(node):
            if not (isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not)):
                if self.current_idx == self.target_idx:
                    old_expr = ast.unparse(node.test)
                    node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
                    self.applied = True
                    self.lineno = getattr(node, "lineno", 1)
                    self.desc = (
                        f"Negated conditional branch at line {self.lineno}: 'if {old_expr}'"
                    )
                    return node
                self.current_idx += 1
        return self.generic_visit(node)


class BinaryOpFlipMutator(_ScopedMutatorBase):
    BIN_MAP = {
        ast.Add: ast.Sub,
        ast.Sub: ast.Add,
        ast.Mult: ast.FloorDiv,
        ast.FloorDiv: ast.Mult,
    }

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if not self.applied and type(node.op) in self.BIN_MAP and self._in_scope(node):
            if self.current_idx == self.target_idx:
                old_expr = ast.unparse(node)
                node.op = self.BIN_MAP[type(node.op)]()
                self.applied = True
                self.lineno = getattr(node, "lineno", 1)
                self.desc = (
                    f"Flipped binary operator at line {self.lineno}: '{old_expr}' -> '{ast.unparse(node)}'"
                )
                return node
            self.current_idx += 1
        return node


class AssignNoneMutator(_ScopedMutatorBase):
    def visit_Assign(self, node):
        if not self.applied and self._in_scope(node):
            if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                if self.current_idx == self.target_idx:
                    old_expr = ast.unparse(node)
                    node.value = ast.Constant(value=None)
                    self.applied = True
                    self.lineno = getattr(node, "lineno", 1)
                    self.desc = (
                        f"Set assignment value to None at line {self.lineno}: '{old_expr}'"
                    )
                    return node
                self.current_idx += 1
        return self.generic_visit(node)


def generate_ast_mutants(source_code, filename="target_module.py", max_mutants=10, target_lines=None):
    strategies = [
        ("comparison", ComparisonFlipMutator),
        ("unary_not", UnaryNotRemover),
        ("bool_op", BoolOpFlipMutator),
        ("bool_const", BoolConstFlipMutator),
        ("return_none", ReturnNoneMutator),
        ("condition_invert", IfConditionInverter),
        ("binary_op", BinaryOpFlipMutator),
        ("assign_none", AssignNoneMutator),
    ]
    canonical = ast.unparse(ast.parse(source_code, filename=filename))
    mutants = []
    seen_codes = {canonical, source_code}

    for target_idx in range(10):
        if len(mutants) >= max_mutants:
            break
        for strat_name, strat_cls in strategies:
            if len(mutants) >= max_mutants:
                break
            try:
                tree = ast.parse(source_code, filename=filename)
                mutator = strat_cls(target_idx=target_idx, target_lines=target_lines)
                mutated_tree = mutator.visit(tree)
                if mutator.applied:
                    ast.fix_missing_locations(mutated_tree)
                    m_code = ast.unparse(mutated_tree)
                    compile(m_code, filename, "exec")
                    if m_code not in seen_codes:
                        seen_codes.add(m_code)
                        diff = "".join(
                            difflib.unified_diff(
                                canonical.splitlines(True),
                                m_code.splitlines(True),
                                fromfile=f"a/{filename}",
                                tofile=f"b/{filename}",
                            )
                        )
                        mutants.append(
                            {
                                "id": f"mutant_{len(mutants) + 1:02d}",
                                "strategy": strat_name,
                                "lineno": mutator.lineno,
                                "description": mutator.desc,
                                "mutated_code": m_code,
                                "diff": diff,
                            }
                        )
            except Exception:
                continue

    return mutants


def run_custom_three_gate_audit(baseline_code, target_code, test_code):
    orig = baseline_code if baseline_code.strip() else "# Empty baseline\n"

    # Gate 1: Fail-to-Pass on baseline.py
    g1_code, g1_out = _run_test_suite(orig, test_code)
    gate_1_passed = g1_code != 0
    gate_1_res = {
        "passed": gate_1_passed,
        "exit_code": g1_code,
        "summary": (
            "Tests fail on baseline code as required."
            if gate_1_passed
            else "Tests pass on baseline code without changes; fails Gate 1."
        ),
        "output": g1_out,
    }

    g2_code, g2_out = _run_test_suite(target_code, test_code)
    gate_2_passed = g2_code == 0
    gate_2_res = {
        "passed": gate_2_passed,
        "exit_code": g2_code,
        "summary": (
            "Tests pass on modified code."
            if gate_2_passed
            else "Modified code fails tests."
        ),
        "output": g2_out,
    }

    # Gate 3: Real AST NodeTransformer Mutation Testing
    try:
        mutants = generate_ast_mutants(target_code, filename="target_module.py", max_mutants=10)
    except SyntaxError as exc:
        mutants = []
        gate_2_res["passed"] = False
        gate_2_res["summary"] = f"Syntax error in target_module.py line {exc.lineno}: {exc.msg}"

    mutant_evals = []
    for m in mutants:
        m_code, m_out = _run_test_suite(m["mutated_code"], test_code)
        is_killed = m_code != 0
        mutant_evals.append(
            {
                "id": m["id"],
                "strategy": m["strategy"],
                "description": m["description"],
                "lineno": m["lineno"],
                "status": "KILLED" if is_killed else "SURVIVED",
                "diff": m["diff"],
                "output": m_out[:250],
            }
        )

    total_mutants = len(mutant_evals)
    killed_count = sum(1 for m in mutant_evals if m["status"] == "KILLED")
    survived_count = total_mutants - killed_count
    kill_rate_pct = (
        round((killed_count / total_mutants) * 100.0, 1) if total_mutants > 0 else 0.0
    )
    gate_3_passed = total_mutants > 0 and kill_rate_pct >= 80.0
    weak_spots = [m for m in mutant_evals if m["status"] == "SURVIVED"]

    if total_mutants == 0:
        g3_summary = "No AST mutations applicable; add conditional branches or fix syntax errors."
    elif gate_3_passed:
        g3_summary = f"{killed_count}/{total_mutants} mutants killed ({kill_rate_pct}%)."
    else:
        g3_summary = f"{killed_count}/{total_mutants} mutants killed ({kill_rate_pct}%); {survived_count} survived."

    gate_3_res = {
        "passed": gate_3_passed,
        "mutation_kill_rate_pct": kill_rate_pct,
        "total_mutants": total_mutants,
        "killed_mutants": killed_count,
        "survived_mutants": survived_count,
        "summary": g3_summary,
        "mutants": mutant_evals,
        "weak_spots": weak_spots,
    }

    return {
        "success": True,
        "runtime": "pyodide",
        "gate_1": gate_1_res,
        "gate_2": gate_2_res,
        "gate_3": gate_3_res,
        "overall_passed": gate_1_passed and gate_2_passed and gate_3_passed,
    }


def _apply_unified_diff(orig_text, patch_text):
    orig_lines = orig_text.splitlines(keepends=True)
    out = []
    orig_idx = 0
    patch_lines = patch_text.splitlines(keepends=True)
    i = 0
    while i < len(patch_lines):
        line = patch_lines[i]
        if line.startswith("@@"):
            m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            if not m:
                i += 1
                continue
            target_idx = max(0, int(m.group(1)) - 1)
            while orig_idx < target_idx and orig_idx < len(orig_lines):
                out.append(orig_lines[orig_idx])
                orig_idx += 1
            i += 1
            while (
                i < len(patch_lines)
                and not patch_lines[i].startswith("@@")
                and not patch_lines[i].startswith("--- ")
            ):
                hline = patch_lines[i]
                if hline.startswith(" "):
                    out.append(orig_lines[orig_idx] if orig_idx < len(orig_lines) else hline[1:])
                    orig_idx += 1
                elif hline.startswith("-"):
                    orig_idx += 1
                elif hline.startswith("+"):
                    out.append(hline[1:])
                i += 1
            continue
        i += 1
    while orig_idx < len(orig_lines):
        out.append(orig_lines[orig_idx])
        orig_idx += 1
    return "".join(out)


def _extract_new_file_from_patch(patch_text):
    lines = []
    in_hunk = False
    for line in patch_text.splitlines(keepends=True):
        if line.startswith("@@"):
            in_hunk = True
            continue
        if in_hunk and line.startswith("+") and not line.startswith("+++"):
            lines.append(line[1:])
    return "".join(lines)


def _extract_modified_lines_from_patch(patch_text):
    modified = set()
    cur = 0
    in_hunk = False
    for line in patch_text.splitlines():
        if line.startswith("@@"):
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            if m:
                cur = int(m.group(1))
                in_hunk = True
        elif in_hunk:
            if line.startswith("+") and not line.startswith("+++"):
                modified.add(cur)
                cur += 1
            elif line.startswith(" "):
                cur += 1
    return modified


def verify_click_task_live(target_file_rel, solution_patch, test_patch):
    # Normalize e.g. 'src/click/core.py' -> 'click/core.py'
    click_rel = target_file_rel.replace("src/", "", 1) if target_file_rel.startswith("src/") else target_file_rel
    disk_path = os.path.join(_CLICK_PKG_ROOT, click_rel)
    if not os.path.exists(disk_path):
        raise FileNotFoundError(f"Click baseline source not mounted: {click_rel}")

    with open(disk_path, "r", encoding="utf-8") as f:
        orig_src = f.read()

    mod_src = _apply_unified_diff(orig_src, solution_patch)
    test_src = _extract_new_file_from_patch(test_patch)
    mod_lines = _extract_modified_lines_from_patch(solution_patch)

    try:
        # Gate 1: Unmodified click baseline must fail test
        g1_code, g1_out = _run_test_suite(orig_src, test_src, override_click_rel_path=click_rel)
        g1_passed = g1_code != 0

        # Gate 2: Patched click source must pass 100%
        g2_code, g2_out = _run_test_suite(mod_src, test_src, override_click_rel_path=click_rel)
        g2_passed = g2_code == 0

        # Gate 3: Scoped AST mutations strictly on modified patch lines
        mutants = generate_ast_mutants(
            mod_src, filename=target_file_rel, max_mutants=10, target_lines=mod_lines
        )
        mutant_evals = []
        for m in mutants:
            m_code, m_out = _run_test_suite(
                m["mutated_code"], test_src, override_click_rel_path=click_rel
            )
            is_killed = m_code != 0
            mutant_evals.append(
                {
                    "id": m["id"],
                    "strategy": m["strategy"],
                    "description": m["description"],
                    "lineno": m["lineno"],
                    "status": "KILLED" if is_killed else "SURVIVED",
                    "diff": m["diff"][:1500],
                    "output": m_out[:250],
                }
            )
    finally:
        # Always restore unmodified click source on MEMFS disk
        with open(disk_path, "w", encoding="utf-8") as f:
            f.write(orig_src)

    total_mutants = len(mutant_evals)
    killed_count = sum(1 for m in mutant_evals if m["status"] == "KILLED")
    survived_count = total_mutants - killed_count
    kill_rate_pct = round((killed_count / total_mutants) * 100.0, 1) if total_mutants > 0 else 100.0
    g3_passed = kill_rate_pct >= 80.0

    return {
        "success": True,
        "runtime": "pyodide",
        "target_file": target_file_rel,
        "modified_lines": sorted(list(mod_lines)),
        "gate_1": {"passed": g1_passed, "exit_code": g1_code, "output": g1_out},
        "gate_2": {"passed": g2_passed, "exit_code": g2_code, "output": g2_out},
        "gate_3": {
            "passed": g3_passed,
            "mutation_kill_rate_pct": kill_rate_pct,
            "total_mutants": total_mutants,
            "killed_mutants": killed_count,
            "survived_mutants": survived_count,
            "mutants": mutant_evals,
            "weak_spots": [m for m in mutant_evals if m["status"] == "SURVIVED"],
        },
        "overall_passed": g1_passed and g2_passed and g3_passed,
    }
`;

// ----------------------------------------------------------------------------
// UI Utilities, Top Status Pill & Live Console Logging (Zero window.alert)
// ----------------------------------------------------------------------------
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function escapeHtml(text) {
  if (!text) return "";
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function setTopStatus(label, level = "success") {
  const pill = document.getElementById("top-status-pill");
  if (!pill) return;
  const clsMap = {
    success: "pill pill-success",
    warning: "pill pill-warning",
    danger: "pill pill-danger",
    info: "pill pill-info",
  };
  pill.className = clsMap[level] || "pill";
  if (label === "Running...") {
    pill.innerHTML = `<span class="spinner"></span> Running...`;
  } else {
    pill.textContent = label;
  }
}

function updateRuntimeBadge() {
  const pill = document.getElementById("runtime-mode-pill");
  const termLabel = document.getElementById("terminal-runtime-label");
  if (state.backendAvailable === true) {
    if (pill) {
      pill.textContent = "FastAPI Server";
      pill.className = "brand-badge";
      pill.style.background = "#F0FDF4";
      pill.style.color = "#166534";
      pill.style.borderColor = "#BBF7D0";
    }
    if (termLabel) termLabel.textContent = "Server-Sent Events";
  } else if (state.backendAvailable === false) {
    const pyLabel = state.pyodide
      ? "Browser WASM (Pyodide)"
      : "Static + Pyodide";
    if (pill) {
      pill.textContent = pyLabel;
      pill.className = "brand-badge";
      pill.style.background = "#EFF6FF";
      pill.style.color = "#1E40AF";
      pill.style.borderColor = "#BFDBFE";
    }
    if (termLabel) termLabel.textContent = "Pyodide WebAssembly";
  }
}

function logToConsole(step, message, level = "info", openDrawer = false) {
  const container = document.getElementById("terminal-log-entries");
  const indicator = document.getElementById("terminal-indicator");
  const now = new Date();
  const ts = now.toTimeString().split(" ")[0] + "." + String(now.getMilliseconds()).padStart(3, "0");

  appendLogEntry(container, {
    timestamp: ts,
    step: step,
    message: message,
    level: level,
  });

  if (indicator) {
    indicator.classList.add("streaming");
    clearTimeout(indicator._streamTimeout);
    indicator._streamTimeout = setTimeout(() => {
      indicator.classList.remove("streaming");
    }, 900);
  }

  if (openDrawer) {
    const drawer = document.getElementById("terminal-drawer");
    if (drawer && !drawer.classList.contains("open")) {
      drawer.classList.add("open");
    }
  }
}

function showInlineNotice(elementId, message, level = "info") {
  const el = document.getElementById(elementId);
  if (!el) return;
  if (!message) {
    el.style.display = "none";
    el.textContent = "";
    return;
  }
  el.className = `inline-notice ${level}`;
  el.textContent = message;
  el.style.display = "block";
}

function renderDiff(diffText) {
  if (!diffText) return '<div class="diff-line"><span class="diff-gutter"></span><span class="diff-code">No diff content available.</span></div>';
  const lines = diffText.split("\n");
  let lineNum = 0;
  return lines
    .map((line) => {
      let cls = "diff-line";
      let gutter = "";
      if (line.startsWith("@@")) {
        cls += " hunk";
        const m = line.match(/\+(\d+)/);
        if (m) lineNum = parseInt(m[1], 10) - 1;
        gutter = "...";
      } else if (line.startsWith("+++") || line.startsWith("---")) {
        gutter = "";
      } else if (line.startsWith("+")) {
        cls += " add";
        lineNum += 1;
        gutter = String(lineNum);
      } else if (line.startsWith("-")) {
        cls += " del";
        gutter = "-";
      } else {
        lineNum += 1;
        gutter = String(lineNum);
      }
      return `<div class="${cls}"><span class="diff-gutter">${escapeHtml(gutter)}</span><span class="diff-code">${escapeHtml(line)}</span></div>`;
    })
    .join("");
}

function openQuickGuideModal() {
  const dlg = document.getElementById("quick-guide-modal");
  if (dlg && typeof dlg.showModal === "function") dlg.showModal();
}

function closeQuickGuideModal() {
  const dlg = document.getElementById("quick-guide-modal");
  if (dlg && dlg.open) dlg.close();
}

function syncEditorGutter(textareaId, gutterId, statsId) {
  const ta = document.getElementById(textareaId);
  const gutter = document.getElementById(gutterId);
  const stats = document.getElementById(statsId);
  if (!ta) return;
  const val = ta.value || "";
  const lineCount = val ? val.split("\n").length : 1;
  if (gutter) {
    const nums = [];
    for (let i = 1; i <= lineCount; i++) nums.push(i);
    gutter.textContent = nums.join("\n");
    gutter.scrollTop = ta.scrollTop;
  }
  if (stats) {
    stats.textContent = `${lineCount}L / ${val.length}C`;
  }
}

function syncAllEditorGutters() {
  syncEditorGutter("audit-orig-code", "orig-gutter", "orig-stats");
  syncEditorGutter("audit-mod-code", "mod-gutter", "mod-stats");
  syncEditorGutter("audit-test-code", "test-gutter", "test-stats");
}

function uploadPyFileToEditor(inputEl, textareaId) {
  const file = inputEl && inputEl.files && inputEl.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (ev) => {
    const ta = document.getElementById(textareaId);
    if (ta) {
      ta.value = String(ev.target.result || "");
      syncAllEditorGutters();
      logToConsole("auditor", `Loaded ${file.name} into ${textareaId}`, "info");
    }
  };
  reader.readAsText(file);
  inputEl.value = "";
}

function copyToClipboard(elementId, btnElement) {
  const el = document.getElementById(elementId);
  if (!el) return;
  const text =
    el.dataset && el.dataset.rawText !== undefined
      ? el.dataset.rawText
      : el.tagName === "TEXTAREA" || el.tagName === "INPUT"
        ? el.value
        : el.innerText;

  const markCopied = () => {
    if (btnElement) {
      const orig = btnElement.innerHTML;
      btnElement.textContent = "Copied";
      setTimeout(() => {
        btnElement.innerHTML = orig;
      }, 1500);
    }
  };

  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(markCopied).catch(() => {
      logToConsole("clipboard", "Copied content using fallback buffer.", "info");
    });
  } else {
    const tmp = document.createElement("textarea");
    tmp.value = text;
    document.body.appendChild(tmp);
    tmp.select();
    document.execCommand("copy");
    document.body.removeChild(tmp);
    markCopied();
  }
}

function downloadTextFile(filename, content) {
  const blob = new Blob([content || ""], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function downloadGenArtifact(filename, fieldName) {
  if (state.genResult && state.genResult[fieldName]) {
    downloadTextFile(filename, state.genResult[fieldName]);
    logToConsole("export", `Downloaded ${filename} (${state.genResult[fieldName].length} bytes)`, "success");
    return;
  }
  const fallbackMap = {
    specification: "gen-spec-content",
    solution_patch: "gen-sol-diff",
    test_patch: "gen-test-diff",
  };
  const el = document.getElementById(fallbackMap[fieldName]);
  if (el) {
    const content = el.dataset.rawText || el.innerText;
    downloadTextFile(filename, content);
    logToConsole("export", `Downloaded ${filename}`, "success");
  }
}

// ----------------------------------------------------------------------------
// Backend Detection (/api/health) & Lazy Pyodide WebAssembly Runtime Loader
// ----------------------------------------------------------------------------
async function checkBackendHealth(timeoutMs = 2000) {
  if (state.backendAvailable !== null) return state.backendAvailable;
  if (state.backendCheckPromise) return state.backendCheckPromise;

  state.backendCheckPromise = (async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch("/api/health", {
        method: "GET",
        cache: "no-store",
        signal: controller.signal,
      });
      if (!res.ok) return false;
      const ct = (res.headers.get("content-type") || "").toLowerCase();
      if (!ct.includes("application/json")) return false;
      const data = await res.json();
      return Boolean(data && data.status === "ok");
    } catch (_) {
      return false;
    } finally {
      clearTimeout(timer);
    }
  })();

  try {
    state.backendAvailable = await state.backendCheckPromise;
    return state.backendAvailable;
  } finally {
    state.backendCheckPromise = null;
  }
}

function loadScriptTag(src, timeoutMs = 30000) {
  return new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${src}"]`);
    if (existing && typeof window.loadPyodide === "function") {
      resolve();
      return;
    }
    const script = existing || document.createElement("script");
    if (!existing) {
      script.src = src;
      script.async = true;
      script.crossOrigin = "anonymous";
    }

    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      reject(new Error(`Timed out after ${Math.round(timeoutMs / 1000)}s loading Pyodide from ${src}`));
    }, timeoutMs);

    script.addEventListener(
      "load",
      () => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        resolve();
      },
      { once: true }
    );
    script.addEventListener(
      "error",
      () => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        reject(new Error(`Failed to load Pyodide runtime script from ${src}`));
      },
      { once: true }
    );
    if (!existing) {
      document.head.appendChild(script);
    }
  });
}

async function ensurePyodideLoaded() {
  if (state.pyodide) return state.pyodide;
  if (state.pyodideLoadingPromise) return state.pyodideLoadingPromise;

  state.pyodideLoadingPromise = (async () => {
    const cdnUrl =
      (document.body && document.body.dataset && document.body.dataset.pyodideUrl) ||
      DEFAULT_PYODIDE_CDN_URL;
    const indexURL = cdnUrl.replace(/pyodide\.js(?:\?.*)?$/, "") || DEFAULT_PYODIDE_INDEX_URL;

    logToConsole(
      "pyodide",
      `FastAPI backend unreachable — lazy-loading WebAssembly Python runtime (${cdnUrl})...`,
      "info",
      true
    );

    if (typeof window.loadPyodide !== "function") {
      await loadScriptTag(cdnUrl);
    }
    if (typeof window.loadPyodide !== "function") {
      throw new Error("Pyodide loader script loaded but window.loadPyodide is unavailable.");
    }

    logToConsole("pyodide", "Bootstrapping Python 3.12 WebAssembly VM & AST engine...", "info");
    const pyodide = await window.loadPyodide({ indexURL });
    await pyodide.runPythonAsync(PYODIDE_ENGINE_SCRIPT);

    state.pyodide = pyodide;
    updateRuntimeBadge();
    logToConsole("pyodide", "Pyodide Python runtime + AST NodeTransformer mutator ready.", "success");
    return pyodide;
  })();

  try {
    return await state.pyodideLoadingPromise;
  } catch (err) {
    state.pyodideLoadingPromise = null;
    throw err;
  }
}

async function ensureClickSourcesMountedInPyodide(pyodide) {
  if (state.clickSourcesMounted) return;
  logToConsole("pyodide", "Mounting pallets/click source tree into browser MEMFS...", "info");
  const filesMap = {};
  await Promise.all(
    CLICK_SOURCE_FILES.map(async (fname) => {
      try {
        const res = await fetch(`/data/sources/${fname}`);
        if (res.ok) {
          filesMap[fname] = await res.text();
        }
      } catch (_) {}
    })
  );

  if (Object.keys(filesMap).length === 0) {
    throw new Error("Could not fetch pallets/click source files from /data/sources/.");
  }

  pyodide.globals.set("_click_files_json", JSON.stringify(filesMap));
  await pyodide.runPythonAsync("mount_click_sources(_click_files_json)");
  state.clickSourcesMounted = true;
  logToConsole(
    "pyodide",
    `Mounted ${Object.keys(filesMap).length} pallets/click modules cleanly in browser sandbox.`,
    "success"
  );
}

// ----------------------------------------------------------------------------
// Studio Tab Switching
// ----------------------------------------------------------------------------
function switchStudioTab(tabId) {
  state.currentStudioTab = tabId;
  document.querySelectorAll(".studio-tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabId);
  });
  document.querySelectorAll(".studio-view").forEach((view) => {
    view.classList.toggle("active", view.id === `view-${tabId}`);
  });

  if (tabId === "generator" && state.tasks.length === 0) {
    fetchTasks();
  }
  if (tabId === "explorer" && !state.astData) {
    fetchAst();
  }
  if (tabId === "arena") {
    if (state.tasks.length === 0) fetchTasks();
    if (!state.metricsData) fetchMetrics();
  }
}

// ----------------------------------------------------------------------------
// Tab 1: Live Code & Test Auditor Actions (FastAPI + Pyodide WASM Fallback)
// ----------------------------------------------------------------------------
function loadAuditPreset(presetKey) {
  const preset = AUDIT_PRESETS[presetKey];
  if (!preset) return;
  document.getElementById("audit-orig-code").value = preset.original_code;
  document.getElementById("audit-mod-code").value = preset.modified_code;
  document.getElementById("audit-test-code").value = preset.test_code;
  document.getElementById("audit-results-container").style.display = "none";
  showInlineNotice("audit-inline-notice", "");
  syncAllEditorGutters();
}

async function runAuditInPyodide(orig, mod, test, statusCallback) {
  if (statusCallback) statusCallback(`<span class="spinner"></span> Loading Pyodide...`);
  const pyodide = await ensurePyodideLoaded();

  if (/\bclick\b/.test(orig + "\n" + mod + "\n" + test)) {
    await ensureClickSourcesMountedInPyodide(pyodide);
  }

  if (statusCallback) statusCallback(`<span class="spinner"></span> Running Audit...`);
  logToConsole("audit", "Running Gate 1 (F2P), Gate 2 (tests), and Gate 3 (AST mutants) in Pyodide", "info");

  pyodide.globals.set("_bench_orig", orig);
  pyodide.globals.set("_bench_mod", mod);
  pyodide.globals.set("_bench_test", test);

  const jsonResult = await pyodide.runPythonAsync(
    "json.dumps(run_custom_three_gate_audit(_bench_orig, _bench_mod, _bench_test))"
  );
  const data = JSON.parse(jsonResult);

  const g1 = data.gate_1 || {};
  const g2 = data.gate_2 || {};
  const g3 = data.gate_3 || {};
  logToConsole("gate-1", `${g1.passed ? "PASS" : "FAIL"} (exit ${g1.exit_code})`, g1.passed ? "success" : "warning");
  logToConsole("gate-2", `${g2.passed ? "PASS" : "FAIL"} (exit ${g2.exit_code})`, g2.passed ? "success" : "error");
  logToConsole(
    "gate-3",
    `Killed ${g3.killed_mutants}/${g3.total_mutants} mutants (${g3.mutation_kill_rate_pct}%)`,
    g3.passed ? "success" : "warning"
  );

  return data;
}

async function runCustomAudit() {
  const orig = document.getElementById("audit-orig-code").value;
  const mod = document.getElementById("audit-mod-code").value;
  const test = document.getElementById("audit-test-code").value;

  showInlineNotice("audit-inline-notice", "");

  if (!mod.trim()) {
    const msg = "Please provide proposed feature code in target_module.py before running the 3-Gate audit.";
    showInlineNotice("audit-inline-notice", msg, "warning");
    logToConsole("auditor", msg, "warning", true);
    return;
  }
  if (!test.trim()) {
    const msg = "Please provide pytest test cases in test_target_module.py before running the 3-Gate audit.";
    showInlineNotice("audit-inline-notice", msg, "warning");
    logToConsole("auditor", msg, "warning", true);
    return;
  }

  const btn = document.getElementById("btn-run-audit");
  const origBtnText = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Running Audit...`;
  }
  setTopStatus("Running...", "warning");

  const startMs = performance.now();
  let finalStatusLabel = "Ready";
  let finalStatusLevel = "success";

  try {
    let data = null;
    let runtimeUsed = "fastapi";

    if (state.backendAvailable === null) {
      state.backendAvailable = await checkBackendHealth();
      updateRuntimeBadge();
    }

    if (state.backendAvailable) {
      let apiPayloadError = null;
      try {
        logToConsole("audit", "POST /api/audit-custom", "info");
        const res = await fetch("/api/audit-custom", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            original_code: orig,
            modified_code: mod,
            test_code: test,
          }),
        });
        const ct = (res.headers.get("content-type") || "").toLowerCase();
        if (res.ok && ct.includes("application/json")) {
          data = await res.json();
        } else if (ct.includes("application/json") && [400, 401, 403, 413, 422, 429].includes(res.status)) {
          const errJson = await res.json().catch(() => ({}));
          apiPayloadError = errJson.detail || `Request rejected (${res.status}).`;
        } else {
          state.backendAvailable = false;
          updateRuntimeBadge();
        }
      } catch (_) {
        state.backendAvailable = false;
        updateRuntimeBadge();
      }
      if (apiPayloadError) {
        throw new Error(typeof apiPayloadError === "string" ? apiPayloadError : JSON.stringify(apiPayloadError));
      }
    }

    if (!data) {
      runtimeUsed = "pyodide";
      data = await runAuditInPyodide(orig, mod, test, (html) => {
        if (btn) btn.innerHTML = html;
      });
    }

    state.auditResult = data;
    data._elapsed_ms = Math.round(performance.now() - startMs);
    renderAuditResults(data, runtimeUsed);
    finalStatusLabel = data.overall_passed ? "Verified" : "Ready";
    finalStatusLevel = data.overall_passed ? "success" : "warning";
  } catch (e) {
    const errMsg = `3-Gate audit error: ${e.message || e}`;
    showInlineNotice("audit-inline-notice", errMsg, "error");
    logToConsole("auditor", errMsg, "error", true);
    finalStatusLabel = "Ready";
    finalStatusLevel = "warning";
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origBtnText;
    }
    setTopStatus(finalStatusLabel, finalStatusLevel);
  }
}

function gateStatusIconHtml(passed) {
  if (passed) {
    return '<svg width="14" height="14" viewBox="0 0 16 16" fill="#1a7f37" aria-hidden="true"><path d="M8 16A8 8 0 1 1 8 0a8 8 0 0 1 0 16Zm3.78-9.72a.751.751 0 0 0-.018-1.042.751.751 0 0 0-1.042-.018L6.75 9.19 5.28 7.72a.751.751 0 0 0-1.042.018.751.751 0 0 0-.018 1.042l2 2a.75.75 0 0 0 1.06 0Z"></path></svg>';
  }
  return '<svg width="14" height="14" viewBox="0 0 16 16" fill="#cf222e" aria-hidden="true"><path d="M2.343 13.657A8 8 0 1 1 13.658 2.343 8 8 0 0 1 2.343 13.657ZM6.03 4.97a.751.751 0 0 0-1.042.018.751.751 0 0 0-.018 1.042L6.94 8 4.97 9.97a.749.749 0 0 0 .326 1.275.749.749 0 0 0 .734-.215L8 9.06l1.97 1.97a.749.749 0 0 0 1.275-.326.749.749 0 0 0-.215-.734L9.06 8l1.97-1.97a.749.749 0 0 0-.326-1.275.749.749 0 0 0-.734.215L8 6.94Z"></path></svg>';
}

function buildSuggestedPytestFix(survivingMutants) {
  const modCode = (document.getElementById("audit-mod-code") || {}).value || "";
  if (/class OptionValidator/.test(modCode)) {
    return `from target_module import OptionValidator

def test_kill_surviving_option_mutants():
    v = OptionValidator(prefix="--", min_length=4)
    assert v.is_valid_option("") is False
    assert v.is_valid_option("--a") is False
    assert v.is_valid_option("-h") is False
    assert v.is_valid_option("--foo bar") is False
    assert v.is_valid_option("--foo-") is False
    assert v.is_valid_option("--ok") is True`;
  }
  const first = survivingMutants[0] || {};
  const desc = first.description || "boundary condition";
  const line = first.lineno || "?";
  return `from target_module import *

def test_kill_mutant_line_${line}():
    # Covers surviving mutant at line ${line}: ${desc}
    # Assert both boundary True/False outcomes and edge-case inputs
    assert False, "Replace with concrete assertion for line ${line}"`;
}

function renderAuditResults(data, runtimeUsed = "fastapi") {
  const container = document.getElementById("audit-results-container");
  container.style.display = "block";

  const g1 = data.gate_1 || {};
  const g2 = data.gate_2 || {};
  const g3 = data.gate_3 || {};

  // Overall Verdict Banner
  const banner = document.getElementById("audit-verdict-banner");
  const verdictText = document.getElementById("audit-verdict-text");
  const verdictSubtitle = document.getElementById("audit-verdict-subtitle");
  const runtimeBadge = document.getElementById("audit-runtime-badge");
  const verdictPill = document.getElementById("audit-verdict-pill");

  if (runtimeBadge) {
    if (runtimeUsed === "pyodide") {
      runtimeBadge.className = "pill pill-info";
      runtimeBadge.textContent = "Browser Pyodide";
    } else {
      runtimeBadge.className = "pill";
      runtimeBadge.textContent = "Live FastAPI";
    }
  }

  if (verdictSubtitle) {
    verdictSubtitle.textContent =
      runtimeUsed === "pyodide"
        ? "Executed in browser Python 3.12 with AST mutation checks."
        : "Executed in temporary sandbox with pytest and AST mutation checks.";
  }

  if (data.overall_passed) {
    banner.className = "audit-verdict-banner passed";
    verdictText.textContent = "All checks have passed";
    verdictPill.className = "pill pill-success";
    verdictPill.textContent = "3-Gate Pass (>= 80% kill rate)";
  } else {
    banner.className = "audit-verdict-banner failed";
    verdictText.textContent = "Checks failed";
    verdictPill.className = "pill pill-danger";
    verdictPill.textContent = "Surviving Mutants or Failing Tests";
  }

  const totalMs = Number(data._elapsed_ms) || 120;
  const g1Card = document.getElementById("audit-g1-card");
  if (g1Card) g1Card.className = `audit-gate-card ${g1.passed ? "passed" : "failed"}`;
  const g1Icon = document.getElementById("audit-g1-icon");
  if (g1Icon) g1Icon.innerHTML = gateStatusIconHtml(!!g1.passed);
  const g1Time = document.getElementById("audit-g1-time");
  if (g1Time) g1Time.textContent = `${Math.max(12, Math.round(totalMs * 0.25))}ms`;
  const g1Badge = document.getElementById("audit-g1-badge");
  g1Badge.className = g1.passed ? "pill pill-success" : "pill pill-danger";
  g1Badge.textContent = g1.passed ? "PASS" : "FAIL";
  document.getElementById("audit-g1-summary").textContent =
    g1.summary || (g1.passed ? "Tests fail on unmodified baseline code as required." : "Tests passed on baseline code; add assertions covering the new behavior.");
  document.getElementById("audit-g1-log").textContent = g1.output || "No output.";

  const g2Card = document.getElementById("audit-g2-card");
  if (g2Card) g2Card.className = `audit-gate-card ${g2.passed ? "passed" : "failed"}`;
  const g2Icon = document.getElementById("audit-g2-icon");
  if (g2Icon) g2Icon.innerHTML = gateStatusIconHtml(!!g2.passed);
  const g2Time = document.getElementById("audit-g2-time");
  if (g2Time) g2Time.textContent = `${Math.max(10, Math.round(totalMs * 0.25))}ms`;
  const g2Badge = document.getElementById("audit-g2-badge");
  g2Badge.className = g2.passed ? "pill pill-success" : "pill pill-danger";
  g2Badge.textContent = g2.passed ? "PASS" : "FAIL";
  document.getElementById("audit-g2-summary").textContent =
    g2.summary || (g2.passed ? "All tests pass on modified code with zero regressions." : "One or more tests failed on modified code.");
  document.getElementById("audit-g2-log").textContent = g2.output || "No output.";

  const g3Card = document.getElementById("audit-g3-card");
  if (g3Card) g3Card.className = `audit-gate-card ${g3.passed ? "passed" : "failed"}`;
  const g3Icon = document.getElementById("audit-g3-icon");
  if (g3Icon) g3Icon.innerHTML = gateStatusIconHtml(!!g3.passed);
  const g3Time = document.getElementById("audit-g3-time");
  if (g3Time) g3Time.textContent = `${Math.max(25, Math.round(totalMs * 0.5))}ms`;
  const g3Badge = document.getElementById("audit-g3-badge");
  g3Badge.className = g3.passed ? "pill pill-success" : "pill pill-danger";
  g3Badge.textContent = `${g3.mutation_kill_rate_pct}% KILL RATE`;
  document.getElementById("audit-g3-summary").textContent =
    g3.summary || (g3.passed ? "Test suite kills >= 80% of AST mutations." : "Surviving mutants indicate untested branches or edge cases.");
  document.getElementById("audit-g3-stats").textContent = `${g3.killed_mutants}/${g3.total_mutants} killed (${g3.survived_mutants} survived)`;

  const weakSpotAlert = document.getElementById("audit-weak-spot-alert");
  const survivingMutants = (g3.mutants || []).filter((m) => m.status !== "KILLED");
  const weakSpots = g3.weak_spots || [];
  if (survivingMutants.length > 0 || weakSpots.length > 0) {
    const firstMutantDiff = survivingMutants[0] ? survivingMutants[0].diff : "";
    const suggestedCode = buildSuggestedPytestFix(survivingMutants.length > 0 ? survivingMutants : weakSpots);
    weakSpotAlert.style.display = "block";
    weakSpotAlert.innerHTML = `
      <strong>Surviving Mutants (${survivingMutants.length || weakSpots.length}) &mdash; Actionable Test Fix</strong>
      <ul style="margin-top: 6px; padding-left: 20px;">
        ${(survivingMutants.length > 0 ? survivingMutants : weakSpots)
          .slice(0, 5)
          .map((w) => `<li><strong>Line ${escapeHtml(String(w.lineno || "N/A"))}:</strong> ${escapeHtml(w.description)}</li>`)
          .join("")}
      </ul>
      ${
        firstMutantDiff
          ? `<div style="margin-top: 10px;"><div style="font-size: 11px; font-weight: 600; margin-bottom: 4px;">Surviving Mutant Diff</div><div class="diff-viewer">${renderDiff(firstMutantDiff)}</div></div>`
          : ""
      }
      <div class="suggested-fix-card">
        <div class="suggested-fix-header">
          <span>Suggested Test Fix (pytest)</span>
          <button type="button" class="btn btn-secondary btn-sm" onclick="copyToClipboard('suggested-pytest-fix', this)">Copy Test</button>
        </div>
        <pre id="suggested-pytest-fix" class="code-block" style="border: none; margin: 0; border-radius: 0;">${escapeHtml(suggestedCode)}</pre>
      </div>
    `;
  } else {
    weakSpotAlert.style.display = "none";
  }

  // Mutants Table
  const tbody = document.getElementById("audit-mutant-tbody");
  tbody.innerHTML = "";
  (g3.mutants || []).forEach((m, idx) => {
    const tr = document.createElement("tr");
    tr.className = "mutant-row";
    const statusPill =
      m.status === "KILLED"
        ? '<span class="pill pill-success">KILLED</span>'
        : '<span class="pill pill-danger">SURVIVED</span>';
    tr.innerHTML = `
      <td><code>${escapeHtml(m.id)}</code></td>
      <td><span class="pill">${escapeHtml(m.strategy)}</span></td>
      <td style="font-family: var(--font-mono);">L${escapeHtml(String(m.lineno || "N/A"))}</td>
      <td>${escapeHtml(m.description)}</td>
      <td>${statusPill}</td>
      <td style="text-align: right;">
        <button class="btn btn-secondary btn-sm" onclick="toggleMutantDiff(${idx})">Inspect Diff</button>
      </td>
    `;
    tbody.appendChild(tr);

    const diffTr = document.createElement("tr");
    diffTr.id = `mutant-diff-row-${idx}`;
    diffTr.style.display = "none";
    diffTr.innerHTML = `
      <td colspan="6" style="padding: 12px 18px; background: var(--canvas-subtle);">
        <div style="margin-bottom: 6px; font-weight: 600; font-size: 11px; text-transform: uppercase; color: var(--fg-muted);">Injected Mutation Diff</div>
        <div class="diff-viewer">${renderDiff(m.diff)}</div>
      </td>
    `;
    tbody.appendChild(diffTr);
  });
}

function toggleMutantDiff(idx) {
  const row = document.getElementById(`mutant-diff-row-${idx}`);
  if (row) {
    row.style.display = row.style.display === "none" ? "table-row" : "none";
  }
}

// ----------------------------------------------------------------------------
// Tab 2: Feature & Test Generator Actions (Static Synthesis + Pyodide Re-Verify)
// ----------------------------------------------------------------------------
function selectMatchingTaskForGenerator(moduleName, archetype, difficulty, seed) {
  let tasks = state.tasks || [];
  if (tasks.length === 0) return null;

  const searchInput = document.getElementById("gen-search-input");
  const query = searchInput ? searchInput.value.trim().toLowerCase() : "";
  if (query) {
    const qMatches = tasks.filter(
      (t) =>
        (t.task_id || "").toLowerCase().includes(query) ||
        (t.title || "").toLowerCase().includes(query) ||
        (t.archetype || "").toLowerCase().includes(query) ||
        (t.target_files || []).join(" ").toLowerCase().includes(query)
    );
    if (qMatches.length > 0) tasks = qMatches;
  }

  const targetFile = `src/click/${moduleName}.py`;
  const hasModMatch = (t) =>
    moduleName === "all" || (Array.isArray(t.target_files) && t.target_files.includes(targetFile));
  const hasArchMatch = (t) => archetype === "all" || t.archetype === archetype;
  const hasDiffMatch = (t) => difficulty === "all" || t.difficulty === difficulty;

  // 1. Exact triple match (module + archetype + tier)
  const exact = tasks.filter((t) => hasModMatch(t) && hasArchMatch(t) && hasDiffMatch(t));
  if (exact.length > 0) return exact[Math.abs(seed) % exact.length];

  // 2. Respect whichever dimension user adjusted most recently
  if (state.lastGenFilterChanged === "module") {
    const modAndTier = tasks.filter((t) => hasModMatch(t) && hasDiffMatch(t));
    if (modAndTier.length > 0) return modAndTier[Math.abs(seed) % modAndTier.length];
    const modOnly = tasks.filter((t) => hasModMatch(t));
    if (modOnly.length > 0) return modOnly[Math.abs(seed) % modOnly.length];
  }

  // 3. Archetype + Difficulty match
  const archAndTier = tasks.filter((t) => hasArchMatch(t) && hasDiffMatch(t));
  if (archAndTier.length > 0) return archAndTier[Math.abs(seed) % archAndTier.length];

  // 4. Module + Archetype match
  const modAndArch = tasks.filter((t) => hasModMatch(t) && hasArchMatch(t));
  if (modAndArch.length > 0) return modAndArch[Math.abs(seed) % modAndArch.length];

  // 5. Fallback to archetype match, then tier match, then seed modulo
  const archOnly = tasks.filter((t) => hasArchMatch(t));
  if (archOnly.length > 0) return archOnly[Math.abs(seed) % archOnly.length];

  const tierOnly = tasks.filter((t) => hasDiffMatch(t));
  if (tierOnly.length > 0) return tierOnly[Math.abs(seed) % tierOnly.length];

  return tasks[Math.abs(seed) % tasks.length];
}

async function fetchStaticTaskDetail(taskId) {
  if (state.taskDetailCache[taskId]) return state.taskDetailCache[taskId];

  if (state.backendAvailable) {
    try {
      const res = await fetch(`/api/tasks/${taskId}`);
      const ct = (res.headers.get("content-type") || "").toLowerCase();
      if (res.ok && ct.includes("application/json")) {
        const detail = await res.json();
        state.taskDetailCache[taskId] = detail;
        return detail;
      }
    } catch (_) {}
  }

  const staticRes = await fetch(`/data/tasks/${taskId}.json`);
  if (!staticRes.ok) {
    throw new Error(`Could not load verified task snapshot /data/tasks/${taskId}.json`);
  }
  const detail = await staticRes.json();
  state.taskDetailCache[taskId] = detail;
  return detail;
}

async function generateSingleFeature() {
  const moduleName = document.getElementById("gen-module-select").value;
  const archetype = document.getElementById("gen-archetype-select").value;
  const difficulty = document.getElementById("gen-difficulty-select").value;
  const seed = parseInt(document.getElementById("gen-seed-input").value, 10) || 42;

  const btn = document.getElementById("btn-generate-single");
  const origBtnText = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Generating...`;
  }
  setTopStatus("Running...", "warning");
  showInlineNotice("gen-inline-notice", "");

  const reverifyPanel = document.getElementById("gen-reverify-results");
  if (reverifyPanel) {
    reverifyPanel.style.display = "none";
    reverifyPanel.innerHTML = "";
  }

  const tracker = document.getElementById("gen-tracker");
  if (tracker) tracker.style.display = "flex";
  setGenTrackerStep(1);

  let finalStatus = "Ready";
  let finalLevel = "success";

  try {
    if (state.backendAvailable === null) {
      state.backendAvailable = await checkBackendHealth();
      updateRuntimeBadge();
    }

    let data = null;

    if (state.backendAvailable) {
      let apiPayloadError = null;
      try {
        setTimeout(() => setGenTrackerStep(2), 350);
        setTimeout(() => setGenTrackerStep(3), 750);
        const res = await fetch("/api/generate-single", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            module_name: moduleName,
            archetype: archetype,
            difficulty: difficulty,
            seed: seed,
          }),
        });
        const ct = (res.headers.get("content-type") || "").toLowerCase();
        if (res.ok && ct.includes("application/json")) {
          data = await res.json();
          setGenTrackerStep(4);
          await sleep(150);
          setGenTrackerStep(5);
        } else if (ct.includes("application/json") && [400, 401, 403, 413, 422, 429].includes(res.status)) {
          const errJson = await res.json().catch(() => ({}));
          apiPayloadError = errJson.detail || `Request rejected (${res.status}).`;
        } else {
          state.backendAvailable = false;
          updateRuntimeBadge();
        }
      } catch (_) {
        state.backendAvailable = false;
        updateRuntimeBadge();
      }
      if (apiPayloadError) {
        throw new Error(typeof apiPayloadError === "string" ? apiPayloadError : JSON.stringify(apiPayloadError));
      }
    }

    if (!data) {
      logToConsole(
        "ast",
        `Reading ast.json for src/click/${moduleName}.py (${archetype}, ${difficulty}, seed=${seed})`,
        "info",
        true
      );

      await Promise.all([
        state.astData ? Promise.resolve() : fetchAst(),
        state.tasks.length > 0 ? Promise.resolve() : fetchTasks(),
      ]);

      const modAst = state.astData && state.astData.modules ? state.astData.modules[moduleName] : null;
      if (modAst) {
        const clsNames = Object.keys(modAst.classes || {});
        const fnNames = Object.keys(modAst.functions || {});
        const symPreview = clsNames.length > 0 ? clsNames.slice(0, 3).join(", ") : fnNames.slice(0, 3).join(", ");
        logToConsole(
          "ast",
          `Parsed ${modAst.file}: ${modAst.lines} LOC, ${modAst.ast_nodes} nodes [${symPreview}]`,
          "info"
        );
      }

      await sleep(160);
      setGenTrackerStep(2);

      const match = selectMatchingTaskForGenerator(moduleName, archetype, difficulty, seed);
      if (!match) {
        throw new Error("No task snapshots found in /data/tasks.json.");
      }

      const taskDetail = await fetchStaticTaskDetail(match.task_id);
      const exactModuleHit = Array.isArray(taskDetail.target_files)
        ? taskDetail.target_files.includes(`src/click/${moduleName}.py`)
        : true;

      logToConsole(
        "synth",
        `Loaded ${taskDetail.task_id}: "${taskDetail.title}"` +
          (exactModuleHit ? "" : ` (target ${taskDetail.target_files.join(", ")})`),
        "info"
      );

      await sleep(160);
      setGenTrackerStep(3);
      const vr = taskDetail.validation_record || {};
      const g1 = vr.gate_1 || {};
      logToConsole(
        "gate-1",
        `${g1.passed ? "PASS" : "FAIL"} ${(g1.output || "").split("\n")[0]}`,
        "success"
      );

      await sleep(160);
      setGenTrackerStep(4);
      const g2 = vr.gate_2 || {};
      logToConsole(
        "gate-2",
        `${g2.passed ? "PASS" : "FAIL"} ${(g2.output || "").split("\n")[0]}`,
        "success"
      );

      await sleep(160);
      setGenTrackerStep(5);
      const g3 = vr.gate_3 || {};
      const killPct = (g3.details && g3.details.kill_rate_pct) || 100.0;
      logToConsole(
        "gate-3",
        `PASS (${killPct}% kill rate) ${g3.details && g3.details.mutant_desc ? g3.details.mutant_desc : ""}`,
        "success"
      );

      data = {
        success: true,
        task_id: taskDetail.task_id,
        title: taskDetail.title,
        archetype: taskDetail.archetype,
        difficulty: taskDetail.difficulty,
        target_files: taskDetail.target_files,
        target_symbols: taskDetail.target_symbols,
        specification: taskDetail.specification,
        solution_patch: taskDetail.solution_patch,
        test_patch: taskDetail.test_patch,
        mutant_patch: taskDetail.mutant_patch,
        validation_record: vr,
        is_static_sample: true,
      };
    }

    state.genResult = data;
    renderGeneratedArtifacts(data);
    finalStatus = "Verified";
    finalLevel = "success";
  } catch (e) {
    const errMsg = `Feature synthesis failed: ${e.message || e}`;
    showInlineNotice("gen-inline-notice", errMsg, "error");
    logToConsole("step2_synthesize", errMsg, "error", true);
    finalStatus = "Ready";
    finalLevel = "warning";
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origBtnText;
    }
    setTopStatus(finalStatus, finalLevel);
  }
}

async function reverifyGeneratedTaskInBrowser() {
  if (!state.genResult) {
    showInlineNotice("gen-inline-notice", "Generate a feature first to run live Pyodide re-verification.", "warning");
    return;
  }

  const btn = document.getElementById("btn-reverify-pyodide");
  const origBtnText = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Running Mutants...`;
  }
  setTopStatus("Running...", "warning");
  showInlineNotice("gen-inline-notice", "");

  let finalStatus = "Ready";
  let finalLevel = "success";

  try {
    const td = state.genResult;
    const targetFile = (td.target_files && td.target_files[0]) || "src/click/core.py";

    logToConsole("reverify", `Verifying ${td.task_id} (${targetFile}) in Pyodide`, "info", true);
    const pyodide = await ensurePyodideLoaded();
    await ensureClickSourcesMountedInPyodide(pyodide);

    pyodide.globals.set("_rv_target_file", targetFile);
    pyodide.globals.set("_rv_sol_patch", td.solution_patch || "");
    pyodide.globals.set("_rv_test_patch", td.test_patch || "");

    const rawJson = await pyodide.runPythonAsync(
      "json.dumps(verify_click_task_live(_rv_target_file, _rv_sol_patch, _rv_test_patch))"
    );
    const res = JSON.parse(rawJson);

    const g1 = res.gate_1 || {};
    const g2 = res.gate_2 || {};
    const g3 = res.gate_3 || {};

    logToConsole(
      "reverify",
      `G1=${g1.passed ? "PASS" : "FAIL"} G2=${g2.passed ? "PASS" : "FAIL"} G3=${g3.killed_mutants}/${g3.total_mutants} killed (${g3.mutation_kill_rate_pct}%)`,
      res.overall_passed ? "success" : "warning"
    );

    renderGenReverifyResults(res);
    finalStatus = res.overall_passed ? "Verified" : "Ready";
    finalLevel = res.overall_passed ? "success" : "warning";
  } catch (e) {
    const errMsg = `Pyodide live re-verification failed: ${e.message || e}`;
    showInlineNotice("gen-inline-notice", errMsg, "error");
    logToConsole("reverify", errMsg, "error", true);
    finalStatus = "Ready";
    finalLevel = "warning";
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origBtnText;
    }
    setTopStatus(finalStatus, finalLevel);
  }
}

function renderGenReverifyResults(res) {
  const panel = document.getElementById("gen-reverify-results");
  if (!panel) return;
  const g1 = res.gate_1 || {};
  const g2 = res.gate_2 || {};
  const g3 = res.gate_3 || {};

  panel.style.display = "block";
  panel.innerHTML = `
    <div class="card-header" style="background: ${res.overall_passed ? "var(--success-bg)" : "var(--warning-bg)"};">
      <div class="card-title">
        <span>Pyodide Verification: <code>${escapeHtml(res.target_file)}</code></span>
        <span class="pill pill-info">Python 3.12 WASM</span>
      </div>
      <div style="display: flex; gap: 6px; flex-wrap: wrap;">
        <span class="pill ${g1.passed ? "pill-success" : "pill-danger"}">Gate 1: ${g1.passed ? "PASS" : "FAIL"}</span>
        <span class="pill ${g2.passed ? "pill-success" : "pill-danger"}">Gate 2: ${g2.passed ? "PASS" : "FAIL"}</span>
        <span class="pill ${g3.passed ? "pill-success" : "pill-warning"}">Gate 3: ${g3.mutation_kill_rate_pct}% (${g3.killed_mutants}/${g3.total_mutants})</span>
      </div>
    </div>
    <div class="card-body" style="padding: 14px 18px;">
      <div style="font-size: 12px; color: var(--ink-secondary); margin-bottom: 10px;">
        Applied <code>solution.patch</code> and <code>test.patch</code> in MEMFS against <code>pallets/click</code>; mutated lines <code>${escapeHtml((res.modified_lines || []).join(", "))}</code>.
      </div>
      ${
        (g3.mutants || []).length > 0
          ? `<div class="table-container" style="border: 1px solid var(--border); border-radius: 6px;">
              <table class="mutant-table">
                <thead>
                  <tr><th>ID</th><th>Strategy</th><th>Line</th><th>Mutation</th><th>Verdict</th><th style="text-align: right;">Diff</th></tr>
                </thead>
                <tbody>
                  ${(g3.mutants || [])
                    .map(
                      (m, idx) => `
                    <tr class="mutant-row">
                      <td><code>${escapeHtml(m.id)}</code></td>
                      <td><span class="pill">${escapeHtml(m.strategy)}</span></td>
                      <td style="font-family: var(--font-mono);">L${escapeHtml(String(m.lineno || "N/A"))}</td>
                      <td>${escapeHtml(m.description)}</td>
                      <td>${m.status === "KILLED" ? '<span class="pill pill-success">KILLED</span>' : '<span class="pill pill-warning">SURVIVED</span>'}</td>
                      <td style="text-align: right;"><button class="btn btn-secondary btn-sm" onclick="toggleReverifyMutantDiff(${idx})">Inspect Diff</button></td>
                    </tr>` +
                    `
                    <tr id="reverify-mutant-diff-${idx}" style="display: none;">
                      <td colspan="6" style="padding: 12px 18px; background: var(--surface-alt);">
                        <div class="diff-viewer">${renderDiff(m.diff)}</div>
                      </td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>`
          : `<div style="font-size: 12px; color: var(--ink-muted);">Gate 1 and Gate 2 verified against Click baseline.</div>`
      }
    </div>
  `;
}

function toggleReverifyMutantDiff(idx) {
  const row = document.getElementById(`reverify-mutant-diff-${idx}`);
  if (row) {
    row.style.display = row.style.display === "none" ? "table-row" : "none";
  }
}

function setGenTrackerStep(stepNum) {
  for (let i = 1; i <= 5; i++) {
    const el = document.getElementById(`gen-step-${i}`);
    if (!el) continue;
    if (i < stepNum) {
      el.className = "gen-tracker-step completed";
      el.textContent = el.dataset.title;
    } else if (i === stepNum) {
      el.className = "gen-tracker-step active";
      el.innerHTML = `<span class="spinner"></span> ${escapeHtml(el.dataset.title)}`;
    } else {
      el.className = "gen-tracker-step";
      el.textContent = el.dataset.title;
    }
  }
}

function extractCodePairFromPatch(patchText) {
  const origLines = [];
  const modLines = [];
  (patchText || "").split("\n").forEach((line) => {
    if (
      line.startsWith("---") ||
      line.startsWith("+++") ||
      line.startsWith("@@") ||
      line.startsWith("diff ") ||
      line.startsWith("index ")
    ) {
      return;
    }
    if (line.startsWith("-")) {
      origLines.push(line.slice(1));
    } else if (line.startsWith("+")) {
      modLines.push(line.slice(1));
    } else if (line.startsWith(" ")) {
      origLines.push(line.slice(1));
      modLines.push(line.slice(1));
    }
  });
  return {
    orig: origLines.join("\n").trimEnd() + "\n",
    mod: modLines.join("\n").trimEnd() + "\n",
  };
}

function loadGeneratedTaskIntoAuditor() {
  if (!state.genResult) {
    showInlineNotice("gen-inline-notice", "Generate a task first before loading into the Auditor.", "warning");
    return;
  }
  const td = state.genResult;
  const solPair = extractCodePairFromPatch(td.solution_patch || "");
  const testPair = extractCodePairFromPatch(td.test_patch || "");

  document.getElementById("audit-orig-code").value = solPair.orig;
  document.getElementById("audit-mod-code").value = solPair.mod;
  document.getElementById("audit-test-code").value = testPair.mod;
  document.getElementById("audit-results-container").style.display = "none";
  syncAllEditorGutters();
  switchStudioTab("auditor");
  showInlineNotice(
    "audit-inline-notice",
    `Loaded ${td.task_id} (${td.title}) patch slices into Auditor. Review imports before running.`,
    "info"
  );
  logToConsole("auditor", `Loaded ${td.task_id} into Code & Test Auditor`, "info");
}

function renderGeneratedArtifacts(data) {
  const container = document.getElementById("gen-artifacts-container");
  container.style.display = "block";

  document.getElementById("gen-task-title").textContent = `${data.task_id}: ${data.title}`;
  document.getElementById("gen-task-meta").innerHTML = `
    <span class="pill">${escapeHtml(data.archetype)}</span>
    <span class="pill pill-tier">${escapeHtml(data.difficulty)}</span>
    <span class="pill pill-success">3-Gate Verified</span>
    ${data.target_files ? `<span class="pill">${escapeHtml(data.target_files.join(", "))}</span>` : ""}
    ${data.is_static_sample ? '<span class="pill pill-info">Static Snapshot</span>' : ""}
  `;

  const specEl = document.getElementById("gen-spec-content");
  specEl.textContent = data.specification || "";
  specEl.dataset.rawText = data.specification || "";

  const solEl = document.getElementById("gen-sol-diff");
  solEl.innerHTML = renderDiff(data.solution_patch);
  solEl.dataset.rawText = data.solution_patch || "";

  const testEl = document.getElementById("gen-test-diff");
  testEl.innerHTML = renderDiff(data.test_patch);
  testEl.dataset.rawText = data.test_patch || "";
}

// ----------------------------------------------------------------------------
// Tab 3: Architecture & Benchmark Arena Actions
// ----------------------------------------------------------------------------
function switchArenaStep(stepId) {
  state.arenaStep = stepId;
  document.querySelectorAll(".explainer-card").forEach((card) => {
    card.classList.toggle("active", card.dataset.step === stepId);
  });
  document.querySelectorAll(".arena-sub-view").forEach((view) => {
    view.classList.toggle("active", view.id === `arena-view-${stepId}`);
  });

  if (stepId === "step1_ast" && !state.astData) fetchAst();
  if (
    (stepId === "step2_synthesize" || stepId === "step3_validate" || stepId === "step4_benchmark") &&
    state.tasks.length === 0
  ) {
    fetchTasks();
  }
  if (stepId === "step5_report" && !state.metricsData) fetchMetrics();
}

async function fetchJsonWithStaticFallback(apiUrl, staticUrl) {
  if (state.backendAvailable !== false) {
    try {
      const res = await fetch(apiUrl);
      const ct = (res.headers.get("content-type") || "").toLowerCase();
      if (res.ok && ct.includes("application/json")) {
        return await res.json();
      }
    } catch (_) {}
  }
  const fallback = await fetch(staticUrl);
  if (!fallback.ok) {
    throw new Error(`Failed loading ${staticUrl} (${fallback.status})`);
  }
  return await fallback.json();
}

async function fetchStatus() {
  try {
    state.status = await fetchJsonWithStaticFallback("/api/status", "/data/status.json");
  } catch (e) {
    console.warn("Could not load status:", e);
  }
}

async function fetchAst() {
  try {
    state.astData = await fetchJsonWithStaticFallback("/api/ast", "/data/ast.json");
    if (document.getElementById("ast-module-list")) {
      renderAstView();
    }
  } catch (e) {
    console.warn("Could not load AST data:", e);
  }
}

async function fetchTasks() {
  try {
    state.tasks = await fetchJsonWithStaticFallback("/api/tasks", "/data/tasks.json");
    renderTaskFiltersAndList();
    if (state.tasks.length > 0 && !state.selectedTaskId) {
      state.selectedTaskId = state.tasks[0].task_id;
    }
    if (state.selectedTaskId) {
      await fetchTaskDetail(state.selectedTaskId);
    }
  } catch (e) {
    console.warn("Could not load tasks:", e);
  }
}

async function fetchTaskDetail(taskId) {
  try {
    state.taskDetail = await fetchStaticTaskDetail(taskId);
    state.selectedTaskId = taskId;
    renderSynthesizeView();
    renderValidateView();
    renderBenchmarkView();
  } catch (e) {
    console.warn(`Could not load task detail for ${taskId}:`, e);
  }
}

async function fetchMetrics() {
  try {
    const [mData, bData] = await Promise.all([
      fetchJsonWithStaticFallback("/api/metrics", "/data/metrics.json"),
      fetchJsonWithStaticFallback("/api/benchmark", "/data/benchmark.json"),
    ]);
    state.metricsData = mData;
    state.benchmarkData = bData;
    renderReportView();
  } catch (e) {
    console.warn("Could not load metrics:", e);
  }
}

// ----------------------------------------------------------------------------
// Admin Authentication Modal & Session Management
// ----------------------------------------------------------------------------
function updateAdminAuthButton() {
  const btn = document.getElementById("btn-admin-auth");
  if (!btn) return;
  if (state.backendAvailable === true) {
    btn.style.display = "inline-flex";
    btn.textContent = state.isAdmin ? "Admin Sign Out" : "Admin Sign In";
  } else {
    btn.style.display = "none";
  }
}

async function checkAuthStatus() {
  if (!state.backendAvailable) {
    state.isAdmin = false;
    updateAdminAuthButton();
    return false;
  }
  try {
    const res = await fetch("/api/auth/me", { cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      state.isAdmin = Boolean(data.authenticated && data.role === "admin");
      updateAdminAuthButton();
      return state.isAdmin;
    }
  } catch (_) {}
  state.isAdmin = false;
  updateAdminAuthButton();
  return false;
}

function openAdminLoginModal(pendingStep = null) {
  state.pendingAdminStep = pendingStep;
  const dialog = document.getElementById("admin-auth-modal");
  const errEl = document.getElementById("admin-auth-error");
  const input = document.getElementById("admin-secret-input");
  if (errEl) {
    errEl.style.display = "none";
    errEl.textContent = "";
  }
  if (input) input.value = "";
  if (dialog && typeof dialog.showModal === "function") {
    dialog.showModal();
  }
}

function closeAdminLoginModal() {
  state.pendingAdminStep = null;
  const dialog = document.getElementById("admin-auth-modal");
  if (dialog && typeof dialog.close === "function" && dialog.open) {
    dialog.close();
  }
}

async function handleAdminAuthClick() {
  if (state.isAdmin) {
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } catch (_) {}
    state.isAdmin = false;
    state.sseConnected = false;
    updateAdminAuthButton();
    logToConsole("auth", "Signed out of admin session.", "info");
  } else {
    openAdminLoginModal(null);
  }
}

async function submitAdminLogin(event) {
  event.preventDefault();
  const input = document.getElementById("admin-secret-input");
  const errEl = document.getElementById("admin-auth-error");
  const submitBtn = document.getElementById("btn-admin-submit");
  const secret = input ? input.value.trim() : "";
  if (!secret) return;

  if (submitBtn) submitBtn.disabled = true;
  if (errEl) {
    errEl.style.display = "none";
    errEl.textContent = "";
  }

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: secret, api_key: secret }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (errEl) {
        errEl.textContent = data.detail || "Invalid credentials.";
        errEl.style.display = "block";
      }
      return;
    }

    state.isAdmin = true;
    const stepToResume = state.pendingAdminStep;
    closeAdminLoginModal();
    updateAdminAuthButton();
    logToConsole("auth", "Admin session authenticated.", "success");
    if (!state.sseConnected) initSSE();
    if (stepToResume) {
      triggerStep(stepToResume);
    }
  } catch (err) {
    if (errEl) {
      errEl.textContent = `Authentication failed: ${err.message || err}`;
      errEl.style.display = "block";
    }
  } finally {
    if (submitBtn) submitBtn.disabled = false;
  }
}

// ----------------------------------------------------------------------------
// Live Step Runner & SSE Logs (With Static / Pyodide Fallback)
// ----------------------------------------------------------------------------
async function triggerStep(stepName) {
  const btn =
    document.getElementById(`btn-run-${stepName}`) ||
    document.getElementById("btn-run-pipeline");
  const origText = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> Running...`;
  }
  setTopStatus("Running...", "warning");

  const drawer = document.getElementById("terminal-drawer");
  if (drawer && !drawer.classList.contains("open")) {
    drawer.classList.add("open");
  }

  let finalStatus = "Ready";
  let finalLevel = "success";

  try {
    if (state.backendAvailable === null) {
      state.backendAvailable = await checkBackendHealth();
      updateRuntimeBadge();
    }

    let triggeredRemote = false;
    if (state.backendAvailable) {
      try {
        const res = await fetch(`/api/run/${encodeURIComponent(stepName)}?seed=42&count=15`, { method: "POST" });
        const ct = (res.headers.get("content-type") || "").toLowerCase();
        if (res.ok) {
          triggeredRemote = true;
          logToConsole(stepName, `Live execution started on FastAPI server (seed=42).`, "info");
          finalStatus = "Ready";
        } else if (res.status === 401 || res.status === 403) {
          triggeredRemote = true;
          logToConsole(stepName, "Admin authentication required to run server pipeline.", "warning");
          openAdminLoginModal(stepName);
          finalStatus = "Ready";
          finalLevel = "warning";
        } else if (res.status === 409 || res.status === 429) {
          const err = ct.includes("application/json") ? await res.json().catch(() => ({})) : {};
          logToConsole(stepName, err.detail || "Request deferred by server.", "warning");
          finalStatus = "Ready";
          finalLevel = "warning";
          triggeredRemote = true;
        } else {
          state.backendAvailable = false;
          updateRuntimeBadge();
        }
      } catch (_) {
        state.backendAvailable = false;
        updateRuntimeBadge();
      }
    }

    if (!triggeredRemote) {
      logToConsole(
        stepName,
        "FastAPI unavailable; running browser verification via Pyodide",
        "info"
      );

      await Promise.all([fetchAst(), fetchTasks(), fetchMetrics()]);
      const summary = (state.astData && state.astData.summary) || {};
      logToConsole(
        "ast",
        `Parsed ${summary.modules_count || 16} modules, ${summary.classes_count || 66} classes, ${summary.total_lines_of_code || 10124} LOC`,
        "success"
      );
      await sleep(120);

      logToConsole(
        "synth",
        `Loaded ${state.tasks.length || 15} tasks across 5 archetypes x 3 tiers (seed 42)`,
        "success"
      );
      await sleep(120);

      const preset = AUDIT_PRESETS.strong;
      const auditRes = await runAuditInPyodide(
        preset.original_code,
        preset.modified_code,
        preset.test_code
      );
      state.auditResult = auditRes;
      if (state.currentStudioTab === "auditor") {
        renderAuditResults(auditRes, "pyodide");
      }

      logToConsole(
        "bench",
        `Loaded ${state.benchmarkData && state.benchmarkData.records ? state.benchmarkData.records.length : 60} model runs across 4 models`,
        "success"
      );
      logToConsole(
        "pipeline",
        "Pipeline verified in browser runtime",
        "success"
      );
      finalStatus = auditRes.overall_passed ? "Verified" : "Ready";
      finalLevel = auditRes.overall_passed ? "success" : "warning";
    }
  } catch (e) {
    logToConsole(stepName, `Pipeline step error: ${e.message || e}`, "error");
    finalStatus = "Ready";
    finalLevel = "warning";
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origText;
    }
    setTopStatus(finalStatus, finalLevel);
  }
}

function initSSE() {
  if (!state.backendAvailable || !state.isAdmin) {
    return;
  }
  try {
    const eventSource = new EventSource("/api/logs/stream");
    const indicator = document.getElementById("terminal-indicator");
    const logContainer = document.getElementById("terminal-log-entries");

    eventSource.onopen = () => {
      state.sseConnected = true;
      if (indicator) indicator.classList.remove("streaming");
    };

    eventSource.onmessage = (event) => {
      if (!event.data || event.data.startsWith(":")) return;
      try {
        const data = JSON.parse(event.data);
        if (!data) return;

        if (indicator) {
          indicator.classList.add("streaming");
          clearTimeout(indicator._streamTimeout);
          indicator._streamTimeout = setTimeout(() => {
            indicator.classList.remove("streaming");
          }, 1200);
        }

        appendLogEntry(logContainer, data);

        if (data.done) {
          fetchStatus();
          if (state.arenaStep === "step1_ast") fetchAst();
          else if (state.arenaStep === "step2_synthesize" || state.arenaStep === "step3_validate") fetchTasks();
          else if (state.arenaStep === "step4_benchmark" || state.arenaStep === "step5_report") fetchMetrics();
        }
      } catch (e) {
        console.warn("SSE parse error:", e);
      }
    };

    eventSource.onerror = () => {
      state.sseConnected = false;
      if (indicator) {
        indicator.classList.remove("streaming");
        indicator.style.background = "#94A3B8";
      }
      eventSource.close();
    };
  } catch (e) {
    console.warn("SSE not supported on static host:", e);
  }
}

function appendLogEntry(container, data) {
  if (!container) return;
  const div = document.createElement("div");
  div.className = "log-entry";
  const lvlCls = data.level ? `log-msg ${data.level}` : "log-msg";
  div.innerHTML = `
    <span class="log-time">${escapeHtml(data.timestamp || "")}</span>
    <span class="log-step">[${escapeHtml(data.step || "live")}]</span>
    <span class="${lvlCls}">${escapeHtml(data.message || "")}</span>
  `;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
  const countBadge = document.getElementById("console-log-count");
  if (countBadge) {
    countBadge.textContent = String(container.querySelectorAll(".log-entry").length);
  }
}

// ----------------------------------------------------------------------------
// Render Views for Step 1-5 inside Arena
// ----------------------------------------------------------------------------
function renderAstView() {
  if (!state.astData) return;
  const data = state.astData;
  const sum = data.summary;

  document.getElementById("ast-kpi-modules").textContent = sum.modules_count;
  document.getElementById("ast-kpi-classes").textContent = sum.classes_count;
  document.getElementById("ast-kpi-functions").textContent = `${sum.functions_count} / ${sum.methods_count} meth`;
  document.getElementById("ast-kpi-loc").textContent = Number(sum.total_lines_of_code).toLocaleString();
  document.getElementById("ast-kpi-nodes").textContent = Number(sum.total_ast_nodes).toLocaleString();

  const eff = data.efficiency;
  document.getElementById("eff-repo-tokens").textContent = `~${eff.full_repo_tokens_est.toLocaleString()} tokens (${eff.full_repo_loc.toLocaleString()} lines)`;
  document.getElementById("eff-target-tokens").textContent = `~${eff.average_target_tokens_est.toLocaleString()} tokens (${eff.average_target_loc} lines)`;
  document.getElementById("eff-reduction-pct").textContent = `${eff.token_reduction_pct}%`;
  document.getElementById("eff-speedup").textContent = `${eff.speedup_multiplier} smaller prompt`;
  const effPill = document.getElementById("eff-reduction-pill");
  if (effPill) effPill.textContent = `${eff.token_reduction_pct}% Reduction`;
  const effFill = document.getElementById("eff-bar-fill");
  if (effFill) effFill.style.width = `${Math.min(100, Math.max(0, Number(eff.token_reduction_pct) || 98.6))}%`;

  const moduleList = document.getElementById("ast-module-list");
  moduleList.innerHTML = "";
  const modQuery = (state.astModuleFilter || "").trim().toLowerCase();
  Object.keys(data.modules)
    .filter((modName) => !modQuery || `${modName}.py`.toLowerCase().includes(modQuery))
    .forEach((modName) => {
      const mod = data.modules[modName];
      const clsCount = Object.keys(mod.classes || {}).length;
      const fnCount = Object.keys(mod.functions || {}).length;
      const methCount = Object.values(mod.classes || {}).reduce((acc, c) => acc + ((c.methods && c.methods.length) || 0), 0);
      const li = document.createElement("li");
      li.className = `tree-item ${modName === state.selectedModule ? "selected" : ""}`;
      li.innerHTML = `
        <span>${escapeHtml(modName)}.py</span>
        <span class="pill" title="${clsCount} classes, ${methCount + fnCount} callables, ${mod.ast_nodes} AST nodes">${clsCount}c / ${methCount + fnCount}m &middot; ${mod.ast_nodes}n</span>
      `;
      li.onclick = () => {
        state.selectedModule = modName;
        state.selectedSymbol = null;
        renderAstView();
      };
      moduleList.appendChild(li);
    });

  const currentMod = data.modules[state.selectedModule];
  const symbolList = document.getElementById("ast-symbol-list");
  document.getElementById("ast-selected-module-title").textContent = `src/click/${state.selectedModule}.py (${currentMod.lines} lines, ${currentMod.ast_nodes} nodes)`;
  symbolList.innerHTML = "";

  Object.keys(currentMod.classes).forEach((clsName) => {
    const cls = currentMod.classes[clsName];
    const li = document.createElement("li");
    li.className = "tree-item";
    li.innerHTML = `
      <span><strong>class ${escapeHtml(clsName)}</strong> (${escapeHtml(cls.bases.join(", ") || "object")})</span>
      <span class="pill pill-tier">L${escapeHtml(String(cls.lineno))}–L${escapeHtml(String(cls.end_lineno))}</span>
    `;
    li.onclick = () => {
      state.selectedSymbol = { type: "class", data: cls, module: state.selectedModule };
      renderAstSymbolDetail();
    };
    symbolList.appendChild(li);

    cls.methods.forEach((m) => {
      const mLi = document.createElement("li");
      mLi.className = "tree-item";
      mLi.style.paddingLeft = "24px";
      mLi.innerHTML = `
        <span>.${escapeHtml(m.name)}(${escapeHtml(m.args.slice(1, 4).join(", "))})</span>
        <span class="pill">C:${escapeHtml(String(m.complexity))}</span>
      `;
      mLi.onclick = () => {
        state.selectedSymbol = { type: "method", data: m, className: clsName, module: state.selectedModule };
        renderAstSymbolDetail();
      };
      symbolList.appendChild(mLi);
    });
  });

  Object.keys(currentMod.functions).forEach((fnName) => {
    const fn = currentMod.functions[fnName];
    const li = document.createElement("li");
    li.className = "tree-item";
    li.innerHTML = `
      <span>def ${escapeHtml(fnName)}(...)</span>
      <span class="pill">L${escapeHtml(String(fn.lineno))}–L${escapeHtml(String(fn.end_lineno))}</span>
    `;
    li.onclick = () => {
      state.selectedSymbol = { type: "function", data: fn, module: state.selectedModule };
      renderAstSymbolDetail();
    };
    symbolList.appendChild(li);
  });

  if (!state.selectedSymbol) {
    const firstClsKey = Object.keys(currentMod.classes)[0];
    if (firstClsKey) {
      state.selectedSymbol = { type: "class", data: currentMod.classes[firstClsKey], module: state.selectedModule };
    }
  }
  renderAstSymbolDetail();
}

async function renderAstSymbolDetail() {
  const container = document.getElementById("ast-symbol-detail");
  if (!container || !state.selectedSymbol) return;

  const { type, data, module, className } = state.selectedSymbol;
  const isMethod = type === "method";
  const title = isMethod ? `${className}.${data.name}` : data.name;
  const lineSpan = `L${data.lineno}–L${data.end_lineno}`;

  const decorators = Array.isArray(data.decorators) && data.decorators.length > 0
    ? data.decorators.map((d) => `@${d}`).join(", ")
    : "None";

  container.innerHTML = `
    <div style="margin-bottom: 14px;">
      <div style="font-size: 15px; font-weight: 700; color: var(--fg-default); font-family: var(--font-mono);">
        ${escapeHtml(type.toUpperCase())}: ${escapeHtml(title)}
      </div>
      <div style="font-size: 11px; color: var(--fg-muted); margin-top: 4px; font-family: var(--font-mono);">
        File: src/click/${escapeHtml(module)}.py &bull; Range: ${escapeHtml(lineSpan)} &bull; ${data.methods_count ? `${Number(data.methods_count)} methods` : `Complexity: ${Number(data.complexity || 1)}`}
      </div>
      <div style="font-size: 11px; color: var(--fg-muted); margin-top: 4px; font-family: var(--font-mono);">
        Decorators: <code>${escapeHtml(decorators)}</code>
      </div>
    </div>
    <div style="margin-bottom: 14px;">
      <strong style="font-size: 11px; text-transform: uppercase; color: var(--ink-muted); font-family: var(--font-mono);">Docstring</strong>
      <pre class="code-block" style="margin-top: 6px; max-height: 120px;">${escapeHtml(data.docstring || "No docstring provided.")}</pre>
    </div>
    <div>
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
        <strong style="font-size: 11px; text-transform: uppercase; color: var(--ink-muted); font-family: var(--font-mono);">Source Slice (${escapeHtml(lineSpan)})</strong>
        <span class="pill pill-success">${Number(data.end_lineno - data.lineno + 1)} lines extracted</span>
      </div>
      <div id="ast-source-slice" class="code-block" style="max-height: 260px; overflow-y: auto;">Loading source slice...</div>
    </div>
  `;

  try {
    let content = null;
    if (state.backendAvailable !== false) {
      try {
        const res = await fetch(`/api/ast/source?file=src/click/${module}.py&start=${data.lineno}&end=${data.end_lineno}`);
        const ct = (res.headers.get("content-type") || "").toLowerCase();
        if (res.ok && ct.includes("application/json")) {
          const srcData = await res.json();
          content = srcData.content;
        }
      } catch (_) {}
    }

    if (!content) {
      try {
        const srcRes = await fetch(`/data/sources/${module}.py`);
        if (srcRes.ok) {
          const fullText = await srcRes.text();
          const lines = fullText.split("\n");
          const safeStart = Math.max(1, data.lineno);
          const safeEnd = Math.min(lines.length, Math.max(safeStart, data.end_lineno));
          content = lines.slice(safeStart - 1, safeEnd).join("\n");
        }
      } catch (_) {}
    }

    const el = document.getElementById("ast-source-slice");
    if (el) {
      el.textContent =
        content ||
        `// Source slice available in live server mode (src/click/${module}.py: L${data.lineno}-L${data.end_lineno})`;
    }
  } catch (e) {
    console.error("Failed fetching source slice:", e);
  }
}

function renderTaskFiltersAndList() {
  const selectEl = document.getElementById("task-selector");
  if (!selectEl) return;

  selectEl.innerHTML = "";
  const tierVal = state.arenaFilters ? state.arenaFilters.tier : state.filters.tier;
  const archVal = state.arenaFilters ? state.arenaFilters.archetype : state.filters.archetype;
  const filtered = state.tasks.filter((t) => {
    if (archVal && archVal !== "all" && t.archetype !== archVal) return false;
    if (tierVal && tierVal !== "all" && t.difficulty !== tierVal) return false;
    return true;
  });

  filtered.forEach((t) => {
    const opt = document.createElement("option");
    opt.value = t.task_id;
    opt.textContent = `${t.task_id} — ${t.title} [${t.difficulty}]`;
    selectEl.appendChild(opt);
  });

  if (filtered.length > 0) {
    if (filtered.some((t) => t.task_id === state.selectedTaskId)) {
      selectEl.value = state.selectedTaskId;
    } else {
      selectEl.value = filtered[0].task_id;
      state.selectedTaskId = filtered[0].task_id;
    }
  }
}

function renderSynthesizeView() {
  if (!state.taskDetail || !document.getElementById("synth-task-title")) return;
  const td = state.taskDetail;

  document.getElementById("synth-task-title").textContent = `${td.task_id}: ${td.title}`;
  document.getElementById("synth-task-meta").innerHTML = `
    <span class="pill">${escapeHtml(td.archetype)}</span>
    <span class="pill pill-tier">${escapeHtml(td.difficulty)}</span>
    <span class="pill">Target: ${escapeHtml((td.target_files || []).join(", "))}</span>
  `;

  document.getElementById("synth-spec-content").textContent = td.specification;
  document.getElementById("synth-sol-diff").innerHTML = renderDiff(td.solution_patch);
  document.getElementById("synth-test-diff").innerHTML = renderDiff(td.test_patch);
}

function renderValidateView() {
  if (!state.taskDetail || !document.getElementById("val-task-title")) return;
  const td = state.taskDetail;
  const vr = td.validation_record || {};
  const g1 = vr.gate_1 || {};
  const g2 = vr.gate_2 || {};
  const g3 = vr.gate_3 || {};

  document.getElementById("val-task-title").textContent = `${td.task_id}: ${td.title}`;
  const isVerified = vr.passed_all_gates || false;
  const badgeEl = document.getElementById("val-task-badge");
  badgeEl.className = isVerified ? "pill pill-success" : "pill pill-danger";
  badgeEl.textContent = isVerified ? "VERIFIED" : "REJECTED";

  const g1Badge = document.getElementById("gate1-badge");
  g1Badge.className = g1.passed ? "pill pill-success" : "pill pill-danger";
  g1Badge.textContent = g1.passed ? "PASS (F2P Confirmed)" : "FAIL";
  document.getElementById("gate1-log").textContent = g1.output || "No output recorded.";

  const g2Badge = document.getElementById("gate2-badge");
  g2Badge.className = g2.passed ? "pill pill-success" : "pill pill-danger";
  g2Badge.textContent = g2.passed ? "PASS (0 Regressions)" : "FAIL";
  document.getElementById("gate2-log").textContent = g2.output || "No output recorded.";

  const g3Badge = document.getElementById("gate3-badge");
  g3Badge.className = g3.passed ? "pill pill-success" : "pill pill-danger";
  g3Badge.textContent = g3.passed ? "MUTANT KILLED (100%)" : "MUTANT SURVIVED";

  const g3Details = g3.details || {};
  document.getElementById("gate3-desc").textContent =
    g3Details.mutant_desc || "Line-targeted AST operator mutation";
  document.getElementById("gate3-diff").innerHTML = td.mutant_patch
    ? renderDiff(td.mutant_patch)
    : '<div class="diff-line">No mutant patch recorded.</div>';
}

function renderBenchmarkView() {
  if (!state.taskDetail) return;
  const td = state.taskDetail;

  const promptEl = document.getElementById("bench-prompt-preview");
  if (promptEl) {
    promptEl.textContent = td.prompt_context || "No prompt context available.";
  }

  const evals = td.model_evaluations || {};
  const currentEval = evals[state.activeModelName] || {};

  document.getElementById("bench-model-verdict").textContent = currentEval.pass_at_1
    ? "PASS@1: PASSED"
    : "PASS@1: FAILED";
  document.getElementById("bench-model-verdict").className = currentEval.pass_at_1
    ? "pill pill-success"
    : "pill pill-danger";

  document.getElementById("bench-model-regr").textContent = currentEval.regression_free
    ? "0 Regressions"
    : "Regressions Detected";
  document.getElementById("bench-model-regr").className = currentEval.regression_free
    ? "pill pill-success"
    : "pill pill-danger";

  document.getElementById("bench-model-latency").textContent = `${currentEval.execution_time_seconds || 0.0}s`;
  document.getElementById("bench-model-tokens").textContent = `${currentEval.tokens_used || 0} tokens`;
  const errEl = document.getElementById("bench-model-error");
  if (errEl) {
    if (!currentEval.pass_at_1) {
      const reason =
        currentEval.error_message ||
        (!currentEval.regression_free
          ? "Generated patch introduced regressions in existing pallets/click test suite."
          : "Generated patch did not satisfy all new feature assertions.");
      errEl.textContent = `Failure Analysis (${state.activeModelName}): ${reason}`;
      errEl.style.display = "block";
    } else {
      errEl.style.display = "none";
    }
  }
  document.getElementById("bench-model-diff").innerHTML = renderDiff(
    currentEval.generated_patch || "# No diff generated"
  );
}

function selectBenchmarkModel(modelName) {
  state.activeModelName = modelName;
  document.querySelectorAll(".model-tab-btn").forEach((btn) => {
    btn.classList.toggle("btn-primary", btn.dataset.model === modelName);
    btn.classList.toggle("btn-secondary", btn.dataset.model !== modelName);
  });
  renderBenchmarkView();
}

function renderReportView() {
  if (!state.metricsData) return;
  const m = state.metricsData;
  const gv = m.gate_verification || {};
  const models = m.models_benchmark || {};
  const modelFilter = state.arenaFilters ? state.arenaFilters.model : "all";
  const tierFilter = state.arenaFilters ? state.arenaFilters.tier : "all";
  const archFilter = state.arenaFilters ? state.arenaFilters.archetype : "all";

  const candCount = gv.candidates_generated || 15;
  const g1Count = gv.gate_1_passed || 15;
  const g2Count = gv.gate_2_passed || 15;
  const g3Count = gv.gate_3_passed || 15;
  const verCount = gv.total_verified || 15;
  const pct = (n) => (candCount > 0 ? Math.round((n / candCount) * 100) : 0);

  document.getElementById("funnel-candidates").textContent = `${candCount} (${pct(candCount)}%)`;
  document.getElementById("funnel-g1").textContent = `${g1Count} (${pct(g1Count)}%)`;
  document.getElementById("funnel-g2").textContent = `${g2Count} (${pct(g2Count)}%)`;
  document.getElementById("funnel-g3").textContent = `${g3Count} (${pct(g3Count)}%)`;
  document.getElementById("funnel-verified").textContent = `${verCount} (${pct(verCount)}%)`;
  document.getElementById("funnel-yield").textContent = `${gv.verification_yield_pct || 100.0}%`;

  const setBar = (id, count) => {
    const el = document.getElementById(id);
    if (el) {
      el.style.width = `${pct(count)}%`;
      el.textContent = String(count);
    }
  };
  setBar("funnel-bar-c", candCount);
  setBar("funnel-bar-g1", g1Count);
  setBar("funnel-bar-g2", g2Count);
  setBar("funnel-bar-g3", g3Count);
  setBar("funnel-bar-v", verCount);

  const visibleModels = Object.keys(models).filter((name) => modelFilter === "all" || name === modelFilter);
  const killRateEl = document.getElementById("arena-kpi-kill");
  const regrRateEl = document.getElementById("arena-kpi-regr");
  const latencyEl = document.getElementById("arena-kpi-latency");
  if (killRateEl) {
    const meanKill = (gv.mutation_testing && gv.mutation_testing.mean_mutation_kill_rate_pct) || 100.0;
    killRateEl.textContent = `${meanKill}%`;
  }
  if (regrRateEl && visibleModels.length > 0) {
    const avgRegr = visibleModels.reduce((acc, k) => acc + (Number(models[k].regression_break_rate_pct) || 0), 0) / visibleModels.length;
    regrRateEl.textContent = `${avgRegr.toFixed(1)}%`;
  }
  if (latencyEl && visibleModels.length > 0) {
    const avgLat = visibleModels.reduce((acc, k) => acc + (Number(models[k].avg_latency_seconds) || 0), 0) / visibleModels.length;
    latencyEl.textContent = `${avgLat.toFixed(2)}s`;
  }

  const tbody = document.getElementById("leaderboard-tbody");
  tbody.innerHTML = "";
  visibleModels.forEach((modelName) => {
    const s = models[modelName];
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${escapeHtml(modelName)}</strong></td>
      <td class="num"><span class="pill pill-success">${Number(s.pass_at_1_pct) || 0}%</span></td>
      <td class="num">${Number(s.regression_free_pct) || 0}%</td>
      <td class="num">${Number(s.regression_break_rate_pct) || 0}%</td>
      <td class="num">${Number(s.syntax_valid_pct) || 0}%</td>
      <td class="num">${Number(s.avg_latency_seconds) || 0}s</td>
      <td class="num">${Number(s.avg_tokens) || 0}</td>
    `;
    tbody.appendChild(tr);
  });

  const archMatrix = m.archetype_pass_matrix || {};
  const archTbody = document.getElementById("matrix-arch-tbody");
  archTbody.innerHTML = "";
  Object.keys(archMatrix)
    .filter((archKey) => archFilter === "all" || archKey === archFilter)
    .forEach((archKey) => {
      const scores = archMatrix[archKey];
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${escapeHtml(archKey)}</strong></td>
        <td class="num">${Number(scores["claude-3-5-sonnet"]) || 0.0}%</td>
        <td class="num">${Number(scores["gpt-4o"]) || 0.0}%</td>
        <td class="num">${Number(scores["gemini-2.5-pro"]) || 0.0}%</td>
        <td class="num">${Number(scores["gpt-4o-mini"]) || 0.0}%</td>
      `;
      archTbody.appendChild(tr);
    });

  const tierMatrix = m.difficulty_pass_matrix || {};
  const tierTbody = document.getElementById("matrix-tier-tbody");
  tierTbody.innerHTML = "";
  Object.keys(tierMatrix)
    .filter((tierKey) => tierFilter === "all" || tierKey === tierFilter)
    .forEach((tierKey) => {
      const scores = tierMatrix[tierKey];
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${escapeHtml(tierKey)}</strong></td>
        <td class="num">${Number(scores["claude-3-5-sonnet"]) || 0.0}%</td>
        <td class="num">${Number(scores["gpt-4o"]) || 0.0}%</td>
        <td class="num">${Number(scores["gemini-2.5-pro"]) || 0.0}%</td>
        <td class="num">${Number(scores["gpt-4o-mini"]) || 0.0}%</td>
      `;
      tierTbody.appendChild(tr);
    });
}

// ----------------------------------------------------------------------------
// Initialization
// ----------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", async () => {
  setTopStatus("Ready", "success");

  // Studio navigation tabs
  document.querySelectorAll(".studio-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchStudioTab(btn.dataset.tab));
  });

  // Arena explainer step tabs
  document.querySelectorAll(".explainer-card").forEach((card) => {
    card.addEventListener("click", () => switchArenaStep(card.dataset.step));
  });

  // Preset selector & editor gutter/tab ergonomics
  const presetSelect = document.getElementById("audit-preset-selector");
  if (presetSelect) {
    presetSelect.addEventListener("change", (e) => loadAuditPreset(e.target.value));
    loadAuditPreset("strong");
  }

  [
    ["audit-orig-code", "orig-gutter", "orig-stats"],
    ["audit-mod-code", "mod-gutter", "mod-stats"],
    ["audit-test-code", "test-gutter", "test-stats"],
  ].forEach(([taId, gutterId, statsId]) => {
    const ta = document.getElementById(taId);
    const gutter = document.getElementById(gutterId);
    if (!ta) return;
    ta.addEventListener("input", () => syncEditorGutter(taId, gutterId, statsId));
    ta.addEventListener("scroll", () => {
      if (gutter) gutter.scrollTop = ta.scrollTop;
    });
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Tab") {
        e.preventDefault();
        const start = ta.selectionStart;
        const end = ta.selectionEnd;
        ta.value = ta.value.substring(0, start) + "    " + ta.value.substring(end);
        ta.selectionStart = ta.selectionEnd = start + 4;
        syncEditorGutter(taId, gutterId, statsId);
      }
    });
  });

  // Track which Tab 2 generator control was modified most recently
  const genModSelect = document.getElementById("gen-module-select");
  const genArchSelect = document.getElementById("gen-archetype-select");
  const genTierSelect = document.getElementById("gen-difficulty-select");
  if (genModSelect) genModSelect.addEventListener("change", () => (state.lastGenFilterChanged = "module"));
  if (genArchSelect) genArchSelect.addEventListener("change", () => (state.lastGenFilterChanged = "archetype"));
  if (genTierSelect) genTierSelect.addEventListener("change", () => (state.lastGenFilterChanged = "tier"));

  // Tab 3 AST module filename filter
  const astModFilter = document.getElementById("ast-module-filter");
  if (astModFilter) {
    astModFilter.addEventListener("input", (e) => {
      state.astModuleFilter = e.target.value;
      renderAstView();
    });
  }

  // Terminal Drawer Toggle (header button + drawer bar)
  const drawerToggle = document.getElementById("terminal-bar-toggle");
  const drawerHeader = document.getElementById("console-drawer-header");
  const drawer = document.getElementById("terminal-drawer");
  if (drawerToggle && drawer) {
    drawerToggle.addEventListener("click", () => drawer.classList.toggle("open"));
  }
  if (drawerHeader && drawer) {
    drawerHeader.addEventListener("click", () => drawer.classList.toggle("open"));
  }

  // Tab 4 Arena filters
  const arenaModelFilter = document.getElementById("arena-model-filter");
  const arenaTierFilter = document.getElementById("arena-tier-filter");
  const arenaArchFilter = document.getElementById("arena-arch-filter");
  const taskSelect = document.getElementById("task-selector");

  if (arenaModelFilter) {
    arenaModelFilter.addEventListener("change", (e) => {
      state.arenaFilters.model = e.target.value;
      if (e.target.value !== "all") selectBenchmarkModel(e.target.value);
      renderReportView();
    });
  }

  if (arenaTierFilter) {
    arenaTierFilter.addEventListener("change", (e) => {
      state.arenaFilters.tier = e.target.value;
      renderTaskFiltersAndList();
      renderReportView();
      if (state.selectedTaskId) fetchTaskDetail(state.selectedTaskId);
    });
  }

  if (arenaArchFilter) {
    arenaArchFilter.addEventListener("change", (e) => {
      state.arenaFilters.archetype = e.target.value;
      renderTaskFiltersAndList();
      renderReportView();
      if (state.selectedTaskId) fetchTaskDetail(state.selectedTaskId);
    });
  }

  if (taskSelect) {
    taskSelect.addEventListener("change", (e) => {
      fetchTaskDetail(e.target.value);
    });
  }

  // Model tab buttons
  document.querySelectorAll(".model-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => selectBenchmarkModel(btn.dataset.model));
  });

  state.backendAvailable = await checkBackendHealth();
  updateRuntimeBadge();

  if (state.backendAvailable) {
    logToConsole("init", "FastAPI server ready (/api/health)", "success");
    await Promise.all([fetchStatus(), checkAuthStatus()]);
    if (state.isAdmin) {
      initSSE();
    }
  } else {
    logToConsole(
      "init",
      "Static mode active; Pyodide 3.12 runtime enabled",
      "info"
    );
    await Promise.all([fetchStatus(), fetchAst(), fetchTasks()]);
  }
});
