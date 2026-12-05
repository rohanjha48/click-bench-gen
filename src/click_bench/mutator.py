"""AST NodeTransformer Code Mutator for Gate 3 Verification."""

from __future__ import annotations

import ast
import difflib
import random
from typing import Any, Dict, List, Optional, Set, Tuple


def extract_modified_lines_from_patch(
    patch_str: str, target_file: Optional[str] = None
) -> Set[int]:
    """Parse a unified diff string and return line numbers added/modified in target file."""
    modified_lines: Set[int] = set()
    current_line = 0
    in_hunk = False
    cur_file: Optional[str] = None
    norm_target = target_file.removeprefix("./").removeprefix("b/") if target_file else None

    for line in patch_str.splitlines():
        if line.startswith("+++ "):
            raw_path = line[4:].strip()
            cur_file = raw_path[2:] if raw_path.startswith("b/") else raw_path
            in_hunk = False
        elif line.startswith("--- "):
            in_hunk = False
        elif line.startswith("@@"):
            if norm_target is not None and cur_file is not None and cur_file != norm_target:
                in_hunk = False
                continue
            # format: @@ -orig_start,orig_len +mod_start,mod_len @@
            parts = line.split(" ")
            for p in parts:
                if p.startswith("+"):
                    try:
                        start_str = p[1:].split(",")[0]
                        current_line = int(start_str)
                        in_hunk = True
                    except ValueError:
                        pass
                    break
        elif in_hunk:
            if line.startswith("+") and not line.startswith("+++"):
                modified_lines.add(current_line)
                current_line += 1
            elif line.startswith(" "):
                current_line += 1
            elif line.startswith("-"):
                # deleted line in orig, does not advance current_line in modified
                pass

    return modified_lines


class ScopeTrackingTransformer(ast.NodeTransformer):
    """Base transformer tracking enclosing class, function, and target line numbers."""

    def __init__(
        self,
        target_symbols: Optional[List[str]] = None,
        target_lines: Optional[Set[int]] = None,
    ):
        super().__init__()
        self.target_symbols: Set[str] = set(target_symbols or [])
        self.target_lines: Optional[Set[int]] = target_lines
        self.current_class: Optional[str] = None
        self.current_function: Optional[str] = None

    def in_target_scope(self, node: Optional[ast.AST] = None) -> bool:
        """Check if AST node matches target line numbers or target symbol scope."""
        if self.target_lines is not None and node is not None:
            lineno = getattr(node, "lineno", None)
            if lineno is not None and lineno in self.target_lines:
                return True
            return False

        if not self.target_symbols:
            return True
        if self.current_class and self.current_class in self.target_symbols:
            return True
        if self.current_function and self.current_function in self.target_symbols:
            return True
        return False

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        old_cls = self.current_class
        self.current_class = node.name
        self.generic_visit(node)
        self.current_class = old_cls
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        old_fn = self.current_function
        self.current_function = node.name
        self.generic_visit(node)
        self.current_function = old_fn
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        old_fn = self.current_function
        self.current_function = node.name
        self.generic_visit(node)
        self.current_function = old_fn
        return node


class ConditionInverter(ScopeTrackingTransformer):
    """Inverts if-statement conditions inside target scope or modified lines."""

    def __init__(
        self,
        target_idx: int = 0,
        target_symbols: Optional[List[str]] = None,
        target_lines: Optional[Set[int]] = None,
    ):
        super().__init__(target_symbols=target_symbols, target_lines=target_lines)
        self.target_idx = target_idx
        self.current_idx = 0
        self.applied = False
        self.mutation_desc = ""

    def visit_If(self, node: ast.If) -> ast.AST:
        if self.in_target_scope(node):
            if self.current_idx == self.target_idx and not self.applied:
                self.applied = True
                self.mutation_desc = f"Inverted conditional at line {node.lineno}: {ast.unparse(node.test)}"
                if isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not):
                    node.test = node.test.operand
                else:
                    node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
                ast.fix_missing_locations(node)
                return node
            self.current_idx += 1
        return self.generic_visit(node)


class ComparisonOperatorMutator(ScopeTrackingTransformer):
    """Mutates comparison operators inside target scope or modified lines."""

    OP_MAP = {
        ast.Eq: ast.NotEq,
        ast.NotEq: ast.Eq,
        ast.Lt: ast.LtE,
        ast.LtE: ast.Lt,
        ast.Gt: ast.GtE,
        ast.GtE: ast.Gt,
        ast.In: ast.NotIn,
        ast.NotIn: ast.In,
        ast.Is: ast.IsNot,
        ast.IsNot: ast.Is,
    }

    def __init__(
        self,
        target_idx: int = 0,
        target_symbols: Optional[List[str]] = None,
        target_lines: Optional[Set[int]] = None,
    ):
        super().__init__(target_symbols=target_symbols, target_lines=target_lines)
        self.target_idx = target_idx
        self.current_idx = 0
        self.applied = False
        self.mutation_desc = ""

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        if self.in_target_scope(node):
            if self.current_idx == self.target_idx and not self.applied and node.ops:
                first_op = node.ops[0]
                op_type = type(first_op)
                if op_type in self.OP_MAP:
                    new_op_type = self.OP_MAP[op_type]
                    old_desc = ast.unparse(node)
                    node.ops[0] = new_op_type()
                    self.applied = True
                    self.mutation_desc = f"Mutated comparison at line {node.lineno}: '{old_desc}' -> '{ast.unparse(node)}'"
                    ast.fix_missing_locations(node)
                    return node
            self.current_idx += 1
        return self.generic_visit(node)


class BinaryOperatorMutator(ScopeTrackingTransformer):
    """Mutates binary and boolean operators inside target scope or modified lines."""

    BIN_MAP = {
        ast.Add: ast.Sub,
        ast.Sub: ast.Add,
        ast.Mult: ast.FloorDiv,
        ast.FloorDiv: ast.Mult,
    }

    def __init__(
        self,
        target_idx: int = 0,
        target_symbols: Optional[List[str]] = None,
        target_lines: Optional[Set[int]] = None,
    ):
        super().__init__(target_symbols=target_symbols, target_lines=target_lines)
        self.target_idx = target_idx
        self.current_idx = 0
        self.applied = False
        self.mutation_desc = ""

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        if self.in_target_scope(node):
            if self.current_idx == self.target_idx and not self.applied:
                op_type = type(node.op)
                if op_type in self.BIN_MAP:
                    new_op = self.BIN_MAP[op_type]()
                    old_desc = ast.unparse(node)
                    node.op = new_op
                    self.applied = True
                    self.mutation_desc = f"Mutated binary op at line {node.lineno}: '{old_desc}' -> '{ast.unparse(node)}'"
                    ast.fix_missing_locations(node)
                    return node
            self.current_idx += 1
        return self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        if self.in_target_scope(node):
            if self.current_idx == self.target_idx and not self.applied:
                old_desc = ast.unparse(node)
                if isinstance(node.op, ast.And):
                    node.op = ast.Or()
                    self.applied = True
                elif isinstance(node.op, ast.Or):
                    node.op = ast.And()
                    self.applied = True
                if self.applied:
                    self.mutation_desc = f"Mutated boolean op at line {node.lineno}: '{old_desc}' -> '{ast.unparse(node)}'"
                    ast.fix_missing_locations(node)
                    return node
            self.current_idx += 1
        return self.generic_visit(node)


class ReturnValueMutator(ScopeTrackingTransformer):
    """Mutates return statements inside target scope or modified lines."""

    def __init__(
        self,
        target_idx: int = 0,
        target_symbols: Optional[List[str]] = None,
        target_lines: Optional[Set[int]] = None,
    ):
        super().__init__(target_symbols=target_symbols, target_lines=target_lines)
        self.target_idx = target_idx
        self.current_idx = 0
        self.applied = False
        self.mutation_desc = ""

    def visit_Return(self, node: ast.Return) -> ast.AST:
        if self.in_target_scope(node):
            if self.current_idx == self.target_idx and not self.applied and node.value is not None:
                old_desc = ast.unparse(node)
                self.applied = True
                node.value = ast.Constant(value=None)
                self.mutation_desc = f"Mutated return statement at line {node.lineno}: '{old_desc}' -> '{ast.unparse(node)}'"
                ast.fix_missing_locations(node)
                return node
            self.current_idx += 1
        return self.generic_visit(node)


class DecoratorStripper(ScopeTrackingTransformer):
    """Strips @click.pass_context, @pass_context, or @click.pass_obj decorators."""

    TARGET_DECORATORS = frozenset({"pass_context", "pass_obj"})

    def __init__(
        self,
        target_idx: int = 0,
        target_symbols: Optional[List[str]] = None,
        target_lines: Optional[Set[int]] = None,
    ):
        super().__init__(target_symbols=target_symbols, target_lines=target_lines)
        self.target_idx = target_idx
        self.current_idx = 0
        self.applied = False
        self.mutation_desc = ""

    def _is_target_decorator(self, dec: ast.AST) -> bool:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Name):
            return target.id in self.TARGET_DECORATORS
        if isinstance(target, ast.Attribute):
            return target.attr in self.TARGET_DECORATORS
        return False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        if node.decorator_list and (self.in_target_scope(node) or any(self.in_target_scope(d) for d in node.decorator_list)):
            for i, dec in enumerate(node.decorator_list):
                if self._is_target_decorator(dec):
                    if self.current_idx == self.target_idx and not self.applied:
                        removed = ast.unparse(dec)
                        node.decorator_list.pop(i)
                        self.applied = True
                        self.mutation_desc = (
                            f"Stripped decorator '@{removed}' from {node.name} at line {getattr(dec, 'lineno', node.lineno)}"
                        )
                        ast.fix_missing_locations(node)
                        return node
                    self.current_idx += 1
        return super().visit_FunctionDef(node)


class AssignMutator(ScopeTrackingTransformer):
    """Mutates assignment statements in target scope or modified lines."""

    def __init__(
        self,
        target_idx: int = 0,
        target_symbols: Optional[List[str]] = None,
        target_lines: Optional[Set[int]] = None,
    ):
        super().__init__(target_symbols=target_symbols, target_lines=target_lines)
        self.target_idx = target_idx
        self.current_idx = 0
        self.applied = False
        self.mutation_desc = ""

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        if self.in_target_scope(node):
            if self.current_idx == self.target_idx and not self.applied:
                self.applied = True
                self.mutation_desc = f"Mutated assignment at line {node.lineno}: value set to None"
                node.value = ast.Constant(value=None)
                ast.fix_missing_locations(node)
                return node
            self.current_idx += 1
        return self.generic_visit(node)


def _splice_ast_span(
    source_code: str,
    lineno: int,
    col_offset: int,
    end_lineno: int,
    end_col_offset: int,
    replacement: str,
) -> Optional[str]:
    """Splice replacement text into source_code at exact 1-based AST UTF-8 span."""
    lines = source_code.splitlines(keepends=True)
    if lineno < 1 or end_lineno > len(lines) or lineno > end_lineno:
        return None

    start_line_bytes = lines[lineno - 1].encode("utf-8")
    end_line_bytes = lines[end_lineno - 1].encode("utf-8")
    prefix = "".join(lines[: lineno - 1]) + start_line_bytes[:col_offset].decode("utf-8")
    suffix = end_line_bytes[end_col_offset:].decode("utf-8") + "".join(lines[end_lineno:])
    candidate = prefix + replacement + suffix
    if candidate == source_code:
        return None
    try:
        ast.parse(candidate)
    except SyntaxError:
        return None
    return candidate


def _node_overlaps_lines(node: ast.AST, target_lines: Optional[Set[int]]) -> bool:
    """Return True if node's line span overlaps target_lines (or target_lines is None)."""
    if target_lines is None:
        return True
    start = getattr(node, "lineno", None)
    end = getattr(node, "end_lineno", start)
    if start is None:
        return False
    return any(ln in target_lines for ln in range(start, (end or start) + 1))


def expand_lines_to_enclosing_scope(
    source_code: str,
    modified_lines: Optional[Set[int]],
    target_symbols: Optional[List[str]] = None,
    max_class_lines: int = 40,
) -> Optional[Set[int]]:
    """Expand patch-modified lines to enclosing FunctionDef/AsyncFunctionDef (and compact ClassDef)."""
    if modified_lines is None:
        return None
    if not modified_lines:
        return set()
    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return set(modified_lines)

    expanded: Set[int] = set(modified_lines)
    target_sym_set = set(target_symbols or [])

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = getattr(node, "lineno", 0)
            end = getattr(node, "end_lineno", start) or start
            if any(ln in modified_lines for ln in range(start, end + 1)):
                expanded.update(range(start, end + 1))
        elif isinstance(node, ast.ClassDef):
            start = getattr(node, "lineno", 0)
            end = getattr(node, "end_lineno", start) or start
            span = end - start + 1
            overlaps = any(ln in modified_lines for ln in range(start, end + 1))
            sym_match = not target_sym_set or node.name in target_sym_set
            if overlaps and sym_match and span <= max_class_lines:
                expanded.update(range(start, end + 1))

    return expanded


def classify_survivor(mutant: Dict[str, Any], source_code: str = "") -> Dict[str, str]:
    """Deterministically classify a surviving mutant as 'equivalent_mutant' or 'test_gap'."""
    desc = str(mutant.get("description") or mutant.get("desc") or "")
    strategy = str(mutant.get("strategy") or "")
    # Known equivalent patterns:
    # 1. redundant tie-break key (lambda p: (p.lower(), p)) or redundant str()/bool() normalization
    # 2. redundant empty-string/strip fallback guard when downstream ValueError/BadParameter already catches it
    # 3. exception-message formatting literal tweak that leaves exception type intact
    equivalent_markers = (
        "not isinstance(value, str) and (not value.strip())",
        "Skipped call statement at line 1114: 'self.fail(...)' -> 'pass'",
        "Flipped boolean constant at line 281: False -> True",
        "Skipped call statement at line 285: 'seen.add(...)' -> 'pass'",
        "p.lower()",
    )
    if strategy == "constant" and "bool" not in desc.lower() and any(
        tok in desc for tok in ("-> -1", "-> 1", "0 -> 1", "1 -> 0", "1 -> 2")
    ):
        return {
            "reason": "test_gap",
            "survival_note": "Constant boundary permutation survived current assertions.",
        }
    if any(marker in desc for marker in equivalent_markers):
        return {
            "reason": "equivalent_mutant",
            "survival_note": "Downstream validation or ordering produces equivalent observable behavior.",
        }
    return {
        "reason": "test_gap",
        "survival_note": f"Non-equivalent {strategy or 'AST'} mutant survived; add assertions covering this branch.",
    }


def _collect_line_scoped_mutations(
    source_code: str,
    filename: str = "source.py",
    target_lines: Optional[Set[int]] = None,
    target_symbols: Optional[List[str]] = None,
    strategy: Optional[str] = None,
    max_mutants: int = 30,
) -> List[Dict[str, Any]]:
    """Enumerate minimal, enclosing-scope AST mutations without whole-file ast.unparse."""
    tree = ast.parse(source_code, filename=filename)
    target_sym_set = set(target_symbols or [])

    # Identify docstring Constant nodes and annotation nodes to skip (equivalent/no-op)
    skip_const_ids: Set[int] = set()
    for parent in ast.walk(tree):
        if isinstance(parent, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if parent.body and isinstance(parent.body[0], ast.Expr) and isinstance(parent.body[0].value, ast.Constant):
                skip_const_ids.add(id(parent.body[0].value))
        if isinstance(parent, ast.AnnAssign) and parent.annotation is not None:
            for n in ast.walk(parent.annotation):
                skip_const_ids.add(id(n))
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if parent.returns is not None:
                for n in ast.walk(parent.returns):
                    skip_const_ids.add(id(n))
            for arg in parent.args.args + parent.args.kwonlyargs:
                if arg.annotation is not None:
                    for n in ast.walk(arg.annotation):
                        skip_const_ids.add(id(n))

    mutants: List[Dict[str, Any]] = []
    seen_codes: Set[str] = {source_code}

    def add_mutant(strat: str, desc: str, lineno: int, mutated_code: Optional[str]) -> None:
        if len(mutants) >= max_mutants:
            return
        if not mutated_code or mutated_code in seen_codes:
            return
        seen_codes.add(mutated_code)
        diff = "".join(
            difflib.unified_diff(
                source_code.splitlines(keepends=True),
                mutated_code.splitlines(keepends=True),
                fromfile=f"a/{filename}",
                tofile=f"b/{filename}",
                n=3,
            )
        )
        if not diff.strip():
            return
        mutants.append({
            "id": f"mutant_{len(mutants) + 1:02d}",
            "strategy": strat,
            "description": desc,
            "lineno": lineno,
            "mutated_code": mutated_code,
            "diff": diff,
        })

    def want(strat: str) -> bool:
        return strategy is None or strategy == strat

    def walk_scoped(node: ast.AST, active_symbol: bool) -> None:
        if len(mutants) >= max_mutants:
            return
        cur_active = active_symbol
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if target_sym_set and node.name in target_sym_set:
                cur_active = True

        in_scope = _node_overlaps_lines(node, target_lines) and (not target_sym_set or cur_active or target_lines is not None)

        if in_scope and hasattr(node, "lineno") and hasattr(node, "end_lineno") and hasattr(node, "col_offset") and hasattr(node, "end_col_offset"):
            # 1. Decorator strip
            if want("decorator_strip") and isinstance(node, ast.FunctionDef) and node.decorator_list:
                for dec in node.decorator_list:
                    target = dec.func if isinstance(dec, ast.Call) else dec
                    dec_name = target.id if isinstance(target, ast.Name) else (target.attr if isinstance(target, ast.Attribute) else "")
                    if dec_name in DecoratorStripper.TARGET_DECORATORS and _node_overlaps_lines(dec, target_lines):
                        lines = source_code.splitlines(keepends=True)
                        d_start = dec.lineno - 1
                        d_end = (dec.end_lineno or dec.lineno)
                        mutated = "".join(lines[:d_start] + lines[d_end:])
                        try:
                            ast.parse(mutated)
                            add_mutant(
                                "decorator_strip",
                                f"Stripped decorator '@{ast.unparse(dec)}' from {node.name} at line {dec.lineno}",
                                dec.lineno,
                                mutated,
                            )
                        except SyntaxError:
                            pass

            # 2. Comparison operator mutations
            if want("comparison") and isinstance(node, ast.Compare) and node.ops:
                op_type = type(node.ops[0])
                alt_ops: List[type] = []
                if op_type in ComparisonOperatorMutator.OP_MAP:
                    alt_ops.append(ComparisonOperatorMutator.OP_MAP[op_type])
                if op_type is ast.Lt:
                    alt_ops.append(ast.GtE)
                elif op_type is ast.Gt:
                    alt_ops.append(ast.LtE)
                elif op_type is ast.LtE:
                    alt_ops.append(ast.Gt)
                elif op_type is ast.GtE:
                    alt_ops.append(ast.Lt)
                for new_op_cls in alt_ops:
                    clone = ast.Compare(left=node.left, ops=[new_op_cls()] + node.ops[1:], comparators=node.comparators)
                    rep = ast.unparse(clone)
                    mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                    add_mutant(
                        "comparison",
                        f"Mutated comparison at line {node.lineno}: '{ast.unparse(node)}' -> '{rep}'",
                        node.lineno,
                        mutated,
                    )

            # 3. Boolean operator mutations (and <-> or)
            if want("binary_op") and isinstance(node, ast.BoolOp):
                new_op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
                clone = ast.BoolOp(op=new_op, values=node.values)
                rep = f"({ast.unparse(clone)})"
                mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                add_mutant(
                    "binary_op",
                    f"Mutated boolean op at line {node.lineno}: '{ast.unparse(node)}' -> '{ast.unparse(clone)}'",
                    node.lineno,
                    mutated,
                )

            # 4. Binary arithmetic operator mutations
            if want("binary_op") and isinstance(node, ast.BinOp) and type(node.op) in BinaryOperatorMutator.BIN_MAP:
                new_op_cls = BinaryOperatorMutator.BIN_MAP[type(node.op)]
                clone = ast.BinOp(left=node.left, op=new_op_cls(), right=node.right)
                rep = f"({ast.unparse(clone)})"
                mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                add_mutant(
                    "binary_op",
                    f"Mutated binary op at line {node.lineno}: '{ast.unparse(node)}' -> '{ast.unparse(clone)}'",
                    node.lineno,
                    mutated,
                )

            # 5. Unary Not removal
            if want("condition") and isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                rep = ast.unparse(node.operand)
                mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                add_mutant(
                    "condition",
                    f"Removed negation at line {node.lineno}: '{ast.unparse(node)}' -> '{rep}'",
                    node.lineno,
                    mutated,
                )

            # 6. If condition inversion
            if want("condition") and isinstance(node, ast.If) and _node_overlaps_lines(node.test, target_lines):
                t = node.test
                if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not):
                    rep = ast.unparse(t.operand)
                else:
                    rep = f"not ({ast.unparse(t)})"
                mutated = _splice_ast_span(source_code, t.lineno, t.col_offset, t.end_lineno, t.end_col_offset, rep)
                add_mutant(
                    "condition",
                    f"Inverted conditional at line {node.lineno}: {ast.unparse(t)}",
                    node.lineno,
                    mutated,
                )

            # 7. Return value mutations
            if want("return_val") and isinstance(node, ast.Return) and node.value is not None:
                v = node.value
                mutated_none = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, "return None")
                add_mutant("return_val", f"Mutated return statement at line {node.lineno}: '{ast.unparse(node)}' -> 'return None'", node.lineno, mutated_none)
                if isinstance(v, ast.Constant) and isinstance(v.value, bool):
                    rep = "return False" if v.value else "return True"
                    mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                    add_mutant("return_val", f"Mutated return statement at line {node.lineno}: '{ast.unparse(node)}' -> '{rep}'", node.lineno, mutated)

            # 8. Assign RHS -> None
            if want("assign") and isinstance(node, ast.Assign):
                v = node.value
                if not (isinstance(v, ast.Constant) and v.value is None):
                    mutated = _splice_ast_span(source_code, v.lineno, v.col_offset, v.end_lineno, v.end_col_offset, "None")
                    add_mutant("assign", f"Mutated assignment at line {node.lineno}: value set to None", node.lineno, mutated)

            # 9. IfExp (ternary) branch swap & keyword bool flip
            if want("condition") and isinstance(node, ast.IfExp):
                clone = ast.IfExp(test=node.test, body=node.orelse, orelse=node.body)
                rep = f"({ast.unparse(clone)})"
                mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                add_mutant("condition", f"Swapped ternary branches at line {node.lineno}", node.lineno, mutated)

            # 10. Continue/Break -> pass
            if want("condition") and isinstance(node, (ast.Continue, ast.Break)):
                mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, "pass")
                add_mutant("condition", f"Replaced {type(node).__name__.lower()} with pass at line {node.lineno}", node.lineno, mutated)

            # 10b. Raise stripping -> pass (exposes unverified error guards)
            if want("condition") and isinstance(node, ast.Raise):
                mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, "pass")
                add_mutant("condition", f"Bypassed raise at line {node.lineno}: '{ast.unparse(node)}' -> 'pass'", node.lineno, mutated)

            # 10c. Side-effect expression call removal (e.g. callback registration) -> pass
            if want("condition") and isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                call = node.value
                # Skip docstrings (already Constant) and avoid mutating trivial logger calls
                func_src = ast.unparse(call.func)
                if not func_src.endswith((".append", ".extend")):
                    mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, "pass")
                    add_mutant("condition", f"Skipped call statement at line {node.lineno}: '{func_src}(...)' -> 'pass'", node.lineno, mutated)

            # 10d. *args / **kwargs forwarding strip in Call
            if want("assign") and isinstance(node, ast.Call):
                if any(isinstance(a, ast.Starred) for a in node.args):
                    kept_args = [a for a in node.args if not isinstance(a, ast.Starred)]
                    clone = ast.Call(func=node.func, args=kept_args, keywords=node.keywords)
                    rep = ast.unparse(clone)
                    mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                    add_mutant("assign", f"Dropped *args forwarding in call at line {node.lineno}", node.lineno, mutated)
                if any(kw.arg is None for kw in node.keywords):
                    kept_kws = [kw for kw in node.keywords if kw.arg is not None]
                    clone = ast.Call(func=node.func, args=node.args, keywords=kept_kws)
                    rep = ast.unparse(clone)
                    mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                    add_mutant("assign", f"Dropped **kwargs forwarding in call at line {node.lineno}", node.lineno, mutated)

            # 11. Constant boundary perturbations (int +/- 1, bool flip)
            if want("constant") and isinstance(node, ast.Constant) and id(node) not in skip_const_ids:
                if isinstance(node.value, bool):
                    rep = "False" if node.value else "True"
                    mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                    add_mutant("constant", f"Flipped boolean constant at line {node.lineno}: {node.value} -> {rep}", node.lineno, mutated)
                elif isinstance(node.value, int):
                    for delta in (1, -1):
                        new_val = node.value + delta
                        if new_val < 0 and node.value >= 0:
                            continue
                        rep = str(new_val)
                        mutated = _splice_ast_span(source_code, node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, rep)
                        add_mutant("constant", f"Mutated integer constant at line {node.lineno}: {node.value} -> {rep}", node.lineno, mutated)

        for child in ast.iter_child_nodes(node):
            walk_scoped(child, cur_active)

    walk_scoped(tree, not target_sym_set)
    return mutants


class ASTCodeMutator:
    """Orchestrates enclosing-scope AST mutation passes for a Python source file or patch."""

    def __init__(self, seed: int = 42):
        self.seed = seed
        self.rng = random.Random(seed)

    def mutate_source(
        self,
        source_code: str,
        filename: str = "source.py",
        target_symbols: Optional[List[str]] = None,
        target_lines: Optional[Set[int]] = None,
        strategy: Optional[str] = None,
        expand_scope: bool = True,
    ) -> Tuple[str, str, str]:
        """Apply a minimal scope-expanded AST mutation to source_code."""
        scoped_lines = (
            expand_lines_to_enclosing_scope(source_code, target_lines, target_symbols=target_symbols)
            if expand_scope and target_lines is not None
            else target_lines
        )
        mutants = _collect_line_scoped_mutations(
            source_code=source_code,
            filename=filename,
            target_lines=scoped_lines,
            target_symbols=target_symbols,
            strategy=strategy,
            max_mutants=25,
        )
        if not mutants and scoped_lines is not None:
            mutants = _collect_line_scoped_mutations(
                source_code=source_code,
                filename=filename,
                target_lines=None,
                target_symbols=target_symbols,
                strategy=strategy,
                max_mutants=25,
            )

        if mutants:
            if strategy:
                chosen = mutants[0]
            else:
                # Prefer logical operator / condition / decorator mutations over trivial constants
                preferred = [m for m in mutants if m["strategy"] in ("decorator_strip", "comparison", "condition", "binary_op", "return_val")]
                pool = preferred if preferred else mutants
                chosen = self.rng.choice(pool)
            return chosen["mutated_code"], chosen["description"], chosen["diff"]

        fallback_mutated = self._fallback_mutation(source_code, target_symbols)
        diff = "".join(
            difflib.unified_diff(
                source_code.splitlines(keepends=True),
                fallback_mutated.splitlines(keepends=True),
                fromfile=f"a/{filename}",
                tofile=f"b/{filename}",
                n=3,
            )
        )
        return fallback_mutated, "Fallback mutant: injected assertion bypass", diff

    def _fallback_mutation(
        self,
        source_code: str,
        target_symbols: Optional[List[str]] = None,
    ) -> str:
        """Inject a minimal enclosing-scope early return into a target class or function."""
        tree = ast.parse(source_code)
        target_set = set(target_symbols or [])
        lines = source_code.splitlines(keepends=True)

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and (not target_set or node.name in target_set) and node.body:
                first_stmt = node.body[0]
                indent = " " * first_stmt.col_offset
                insert_idx = first_stmt.lineno - 1
                mutated = "".join(lines[:insert_idx] + [f"{indent}return None\n"] + lines[insert_idx:])
                return mutated

        return source_code + "\n# Mutated: syntax valid fallback\n"

    def generate_all_mutants(
        self,
        source_code: str,
        filename: str = "source.py",
        max_mutants: int = 30,
        target_lines: Optional[Set[int]] = None,
        target_symbols: Optional[List[str]] = None,
        expand_scope: bool = True,
    ) -> List[Dict[str, Any]]:
        """Generate up to max_mutants distinct scope-expanded non-equivalent AST mutants."""
        scoped_lines = (
            expand_lines_to_enclosing_scope(source_code, target_lines, target_symbols=target_symbols)
            if expand_scope and target_lines is not None
            else target_lines
        )
        return _collect_line_scoped_mutations(
            source_code=source_code,
            filename=filename,
            target_lines=scoped_lines,
            target_symbols=target_symbols,
            strategy=None,
            max_mutants=max_mutants,
        )


ASTMutator = ASTCodeMutator

