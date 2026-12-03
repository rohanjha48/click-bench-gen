"""AST NodeTransformer Code Mutator for Gate 3 Verification."""

from __future__ import annotations

import ast
import difflib
import random
from typing import Any, Dict, List, Optional, Set, Tuple


def extract_modified_lines_from_patch(patch_str: str) -> Set[int]:
    """Parse a unified diff string and return line numbers added/modified in target file."""
    modified_lines: Set[int] = set()
    current_line = 0
    in_hunk = False

    for line in patch_str.splitlines():
        if line.startswith("@@"):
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


class ASTCodeMutator:
    """Orchestrates scoped AST mutation passes for a Python source file or patch."""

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
    ) -> Tuple[str, str, str]:
        """Apply a scoped mutation to source_code.

        Returns:
            (mutated_source, mutation_description, unified_diff)
        """
        strategies = [
            ("decorator_strip", DecoratorStripper),
            ("comparison", ComparisonOperatorMutator),
            ("return_val", ReturnValueMutator),
            ("condition", ConditionInverter),
            ("binary_op", BinaryOperatorMutator),
            ("assign", AssignMutator),
        ]

        if strategy:
            selected_strategies = [s for s in strategies if s[0] == strategy]
            if not selected_strategies:
                selected_strategies = strategies
        else:
            selected_strategies = list(strategies)
            self.rng.shuffle(selected_strategies)

        if target_lines:
            for strat_name, strat_cls in selected_strategies:
                for target_idx in range(5):
                    try:
                        tree = ast.parse(source_code, filename=filename)
                        mutator = strat_cls(
                            target_idx=target_idx,
                            target_symbols=None,
                            target_lines=target_lines,
                        )
                        mutated_tree = mutator.visit(tree)
                        if mutator.applied:
                            mutated_code = ast.unparse(mutated_tree)
                            ast.parse(mutated_code)

                            diff = "".join(
                                difflib.unified_diff(
                                    source_code.splitlines(keepends=True),
                                    mutated_code.splitlines(keepends=True),
                                    fromfile=f"a/{filename}",
                                    tofile=f"b/{filename}",
                                )
                            )
                            return mutated_code, mutator.mutation_desc, diff
                    except Exception:
                        continue

        if target_symbols:
            for strat_name, strat_cls in selected_strategies:
                for target_idx in range(5):
                    try:
                        tree = ast.parse(source_code, filename=filename)
                        mutator = strat_cls(
                            target_idx=target_idx,
                            target_symbols=target_symbols,
                            target_lines=None,
                        )
                        mutated_tree = mutator.visit(tree)
                        if mutator.applied:
                            mutated_code = ast.unparse(mutated_tree)
                            ast.parse(mutated_code)

                            diff = "".join(
                                difflib.unified_diff(
                                    source_code.splitlines(keepends=True),
                                    mutated_code.splitlines(keepends=True),
                                    fromfile=f"a/{filename}",
                                    tofile=f"b/{filename}",
                                )
                            )
                            return mutated_code, mutator.mutation_desc, diff
                    except Exception:
                        continue

        for strat_name, strat_cls in selected_strategies:
            for target_idx in range(5):
                try:
                    tree = ast.parse(source_code, filename=filename)
                    mutator = strat_cls(target_idx=target_idx)
                    mutated_tree = mutator.visit(tree)
                    if mutator.applied:
                        mutated_code = ast.unparse(mutated_tree)
                        ast.parse(mutated_code)

                        diff = "".join(
                            difflib.unified_diff(
                                source_code.splitlines(keepends=True),
                                mutated_code.splitlines(keepends=True),
                                fromfile=f"a/{filename}",
                                tofile=f"b/{filename}",
                            )
                        )
                        return mutated_code, mutator.mutation_desc, diff
                except Exception:
                    continue

        fallback_mutated = self._fallback_mutation(source_code, target_symbols)
        diff = "".join(
            difflib.unified_diff(
                source_code.splitlines(keepends=True),
                fallback_mutated.splitlines(keepends=True),
                fromfile=f"a/{filename}",
                tofile=f"b/{filename}",
            )
        )
        return fallback_mutated, "Fallback mutant: injected assertion bypass", diff

    def _fallback_mutation(
        self,
        source_code: str,
        target_symbols: Optional[List[str]] = None,
    ) -> str:
        """Inject a minimal AST mutation into a target class or function."""
        tree = ast.parse(source_code)
        target_set = set(target_symbols or [])

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and (not target_set or node.name in target_set):
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.body:
                        item.body.insert(0, ast.Return(value=ast.Constant(value=None)))
                        ast.fix_missing_locations(tree)
                        return ast.unparse(tree)

            if isinstance(node, ast.FunctionDef) and (not target_set or node.name in target_set) and node.body:
                node.body.insert(0, ast.Return(value=ast.Constant(value=None)))
                ast.fix_missing_locations(tree)
                return ast.unparse(tree)

        return source_code + "\n# Mutated: syntax valid fallback\n"

    def generate_all_mutants(
        self,
        source_code: str,
        filename: str = "source.py",
        max_mutants: int = 10,
        target_lines: Optional[Set[int]] = None,
    ) -> List[Dict[str, Any]]:
        """Generate up to max_mutants distinct valid AST mutants."""
        strategies = [
            ("decorator_strip", DecoratorStripper),
            ("comparison", ComparisonOperatorMutator),
            ("return_val", ReturnValueMutator),
            ("condition", ConditionInverter),
            ("binary_op", BinaryOperatorMutator),
            ("assign", AssignMutator),
        ]
        mutants = []
        seen_codes = {source_code}

        for strat_name, strat_cls in strategies:
            for target_idx in range(15):
                if len(mutants) >= max_mutants:
                    break
                try:
                    tree = ast.parse(source_code, filename=filename)
                    mutator = strat_cls(
                        target_idx=target_idx,
                        target_symbols=None,
                        target_lines=target_lines,
                    )
                    mutated_tree = mutator.visit(tree)
                    if mutator.applied:
                        mutated_code = ast.unparse(mutated_tree)
                        ast.parse(mutated_code)  # Verify valid python syntax
                        if mutated_code not in seen_codes:
                            seen_codes.add(mutated_code)
                            diff = "".join(
                                difflib.unified_diff(
                                    source_code.splitlines(keepends=True),
                                    mutated_code.splitlines(keepends=True),
                                    fromfile=f"a/{filename}",
                                    tofile=f"b/{filename}",
                                )
                            )
                            lineno = None
                            if "line " in mutator.mutation_desc:
                                try:
                                    lineno = int(mutator.mutation_desc.split("line ")[1].split(":")[0])
                                except Exception:
                                    pass

                            mutants.append({
                                "id": f"mutant_{len(mutants)+1:02d}",
                                "strategy": strat_name,
                                "description": mutator.mutation_desc,
                                "lineno": lineno,
                                "mutated_code": mutated_code,
                                "diff": diff,
                            })
                except Exception:
                    continue

        return mutants


ASTMutator = ASTCodeMutator

