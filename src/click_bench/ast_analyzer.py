"""Static AST Analyzer for pallets/click codebase."""

from __future__ import annotations

import ast
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from pydantic import BaseModel, Field

from click_bench.config import BehavioralArchetype, DifficultyTier


class ASTFunctionDef(BaseModel):
    """Extracted metadata for a function or method definition."""
    name: str
    args: List[str]
    defaults: List[str]
    has_vararg: bool
    has_kwarg: bool
    kwonlyargs: List[str]
    return_annotation: Optional[str] = None
    decorators: List[str] = Field(default_factory=list)
    docstring: Optional[str] = None
    lineno: int
    end_lineno: int
    node_count: int
    calls: List[str] = Field(default_factory=list)
    complexity_score: int = 1


class ASTClassDef(BaseModel):
    """Extracted metadata for a class definition."""
    name: str
    bases: List[str] = Field(default_factory=list)
    docstring: Optional[str] = None
    methods: Dict[str, ASTFunctionDef] = Field(default_factory=dict)
    lineno: int
    end_lineno: int
    node_count: int


class ASTModuleDef(BaseModel):
    """Extracted metadata for a Python module."""
    module_name: str
    relative_path: str
    docstring: Optional[str] = None
    classes: Dict[str, ASTClassDef] = Field(default_factory=dict)
    functions: Dict[str, ASTFunctionDef] = Field(default_factory=dict)
    imports: List[str] = Field(default_factory=list)
    total_lines: int
    total_nodes: int


class ASTVisitor(ast.NodeVisitor):
    """Node visitor to extract rich structural details from a Click source file."""

    def __init__(self, source_text: str, module_name: str, rel_path: str):
        self.source_text = source_text
        self.lines = source_text.splitlines()
        self.module_name = module_name
        self.rel_path = rel_path
        self.classes: Dict[str, ASTClassDef] = {}
        self.functions: Dict[str, ASTFunctionDef] = {}
        self.imports: List[str] = []
        self.current_class: Optional[str] = None

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        for alias in node.names:
            self.imports.append(f"{mod}.{alias.name}" if mod else alias.name)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases = []
        for base in node.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute):
                bases.append(f"{ast.unparse(base.value)}.{base.attr}")
            else:
                bases.append(ast.unparse(base))

        docstring = ast.get_docstring(node)
        node_count = sum(1 for _ in ast.walk(node))

        prev_class = self.current_class
        self.current_class = node.name

        cls_def = ASTClassDef(
            name=node.name,
            bases=bases,
            docstring=docstring,
            methods={},
            lineno=node.lineno,
            end_lineno=getattr(node, "end_lineno", node.lineno),
            node_count=node_count,
        )
        self.classes[node.name] = cls_def

        self.generic_visit(node)
        self.current_class = prev_class

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._record_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._record_function(node)

    def _record_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        args = [a.arg for a in node.args.args]
        defaults = [ast.unparse(d) for d in node.args.defaults]
        kwonly = [a.arg for a in node.args.kwonlyargs]
        has_vararg = node.args.vararg is not None
        has_kwarg = node.args.kwarg is not None

        return_ann = ast.unparse(node.returns) if node.returns else None
        decorators = [ast.unparse(d) for d in node.decorator_list]
        docstring = ast.get_docstring(node)
        node_count = sum(1 for _ in ast.walk(node))

        calls = []
        complexity = 1
        for child in ast.walk(node):
            if isinstance(child, (ast.If, ast.While, ast.For, ast.ExceptHandler, ast.With, ast.Assert)):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                complexity += len(child.values) - 1
            elif isinstance(child, ast.Call):
                if isinstance(child.func, ast.Name):
                    calls.append(child.func.id)
                elif isinstance(child.func, ast.Attribute):
                    calls.append(child.func.attr)

        fn_def = ASTFunctionDef(
            name=node.name,
            args=args,
            defaults=defaults,
            has_vararg=has_vararg,
            has_kwarg=has_kwarg,
            kwonlyargs=kwonly,
            return_annotation=return_ann,
            decorators=decorators,
            docstring=docstring,
            lineno=node.lineno,
            end_lineno=getattr(node, "end_lineno", node.lineno),
            node_count=node_count,
            calls=calls[:15],
            complexity_score=complexity,
        )

        if self.current_class and self.current_class in self.classes:
            self.classes[self.current_class].methods[node.name] = fn_def
        else:
            self.functions[node.name] = fn_def


class ClickASTAnalyzer:
    """Repo-agnostic static AST extractor (defaults to pallets/click when present)."""

    def __init__(self, target_repo_path: Path, package_rel_dir: Optional[str] = None):
        self.target_repo_path = Path(target_repo_path)
        self.src_path = self._discover_source_root(package_rel_dir)
        self.is_click_repo = (self.target_repo_path / "src" / "click").is_dir()
        self.modules: Dict[str, ASTModuleDef] = {}
        self._analyzed = False

    def _discover_source_root(self, package_rel_dir: Optional[str]) -> Path:
        if package_rel_dir:
            return self.target_repo_path / package_rel_dir
        click_dir = self.target_repo_path / "src" / "click"
        if click_dir.is_dir():
            return click_dir
        src_dir = self.target_repo_path / "src"
        if src_dir.is_dir():
            pkg_dirs = [p for p in sorted(src_dir.iterdir()) if p.is_dir() and (p / "__init__.py").is_file()]
            if pkg_dirs:
                return pkg_dirs[0]
            return src_dir
        top_pkgs = [
            p
            for p in sorted(self.target_repo_path.iterdir())
            if p.is_dir()
            and not p.name.startswith(".")
            and p.name not in ("tests", "test", "docs", "doc", "build", "dist", "scripts", "examples")
            and (p / "__init__.py").is_file()
        ]
        if top_pkgs:
            return top_pkgs[0]
        return self.target_repo_path

    def _iter_python_files(self) -> List[Path]:
        if not self.src_path.exists():
            raise FileNotFoundError(f"Source path not found at: {self.src_path}")
        skip_parts = {"tests", "test", "docs", "build", "dist", "__pycache__", ".venv", ".git"}
        files: List[Path] = []
        for py_file in sorted(self.src_path.rglob("*.py")):
            rel_parts = set(py_file.relative_to(self.target_repo_path).parts)
            if rel_parts & skip_parts or py_file.name == "setup.py":
                continue
            files.append(py_file)
        return files

    def analyze(self) -> Dict[str, ASTModuleDef]:
        """Parse all Python source files under discovered source root and build structural registry."""
        if self._analyzed:
            return self.modules

        for py_file in self._iter_python_files():
            rel_path = py_file.relative_to(self.target_repo_path).as_posix()
            module_name = py_file.stem if self.is_click_repo else rel_path.replace("/", ".").removesuffix(".py")
            source_text = py_file.read_text(encoding="utf-8")

            try:
                tree = ast.parse(source_text, filename=str(py_file))
            except SyntaxError:
                continue

            visitor = ASTVisitor(source_text, module_name, rel_path)
            visitor.visit(tree)

            docstring = ast.get_docstring(tree)
            total_lines = len(source_text.splitlines())
            total_nodes = sum(1 for _ in ast.walk(tree))

            self.modules[module_name] = ASTModuleDef(
                module_name=module_name,
                relative_path=rel_path,
                docstring=docstring,
                classes=visitor.classes,
                functions=visitor.functions,
                imports=visitor.imports,
                total_lines=total_lines,
                total_nodes=total_nodes,
            )

        self._analyzed = True
        return self.modules

    def get_symbol_context(self, module_name: str, symbol_name: str) -> Optional[Dict[str, Any]]:
        """Retrieve AST context for a specific class or function."""
        if not self._analyzed:
            self.analyze()

        mod = self.modules.get(module_name)
        if not mod:
            return None

        if symbol_name in mod.classes:
            cls = mod.classes[symbol_name]
            return {
                "kind": "class",
                "module": module_name,
                "file": mod.relative_path,
                "name": cls.name,
                "bases": cls.bases,
                "docstring": cls.docstring,
                "lines": [cls.lineno, cls.end_lineno],
                "methods": {
                    m_name: {
                        "args": m.args,
                        "decorators": m.decorators,
                        "docstring": m.docstring,
                        "complexity": m.complexity_score,
                    }
                    for m_name, m in cls.methods.items()
                },
            }
        elif symbol_name in mod.functions:
            fn = mod.functions[symbol_name]
            return {
                "kind": "function",
                "module": module_name,
                "file": mod.relative_path,
                "name": fn.name,
                "args": fn.args,
                "defaults": fn.defaults,
                "decorators": fn.decorators,
                "docstring": fn.docstring,
                "lines": [fn.lineno, fn.end_lineno],
                "complexity": fn.complexity_score,
            }
        return None

    def get_archetype_anchors(self, archetype: BehavioralArchetype) -> List[Dict[str, Any]]:
        """Return candidate AST anchors mapped to a behavioral archetype (repo-agnostic fallback included)."""
        if not self.is_click_repo:
            if not self._analyzed:
                self.analyze()
            generic: List[Dict[str, Any]] = []
            for mod_name, mod in sorted(self.modules.items()):
                for cls_name in sorted(mod.classes):
                    generic.append({"module": mod_name, "symbol": cls_name, "file": mod.relative_path})
                for fn_name in sorted(mod.functions):
                    generic.append({"module": mod_name, "symbol": fn_name, "file": mod.relative_path})
            return generic[:12]

        mapping = {
            BehavioralArchetype.CUSTOM_PARAM_TYPE: [
                {"module": "types", "symbol": "ParamType", "file": "src/click/types.py"},
                {"module": "types", "symbol": "CompositeParamType", "file": "src/click/types.py"},
                {"module": "types", "symbol": "Choice", "file": "src/click/types.py"},
            ],
            BehavioralArchetype.CONTEXT_PASSING: [
                {"module": "core", "symbol": "Context", "file": "src/click/core.py"},
                {"module": "core", "symbol": "Group", "file": "src/click/core.py"},
                {"module": "decorators", "symbol": "pass_context", "file": "src/click/decorators.py"},
            ],
            BehavioralArchetype.SHELL_COMPLETION: [
                {"module": "shell_completion", "symbol": "CompletionItem", "file": "src/click/shell_completion.py"},
                {"module": "shell_completion", "symbol": "ShellComplete", "file": "src/click/shell_completion.py"},
                {"module": "core", "symbol": "Parameter", "file": "src/click/core.py"},
            ],
            BehavioralArchetype.ERROR_FORMATTING: [
                {"module": "exceptions", "symbol": "ClickException", "file": "src/click/exceptions.py"},
                {"module": "exceptions", "symbol": "UsageError", "file": "src/click/exceptions.py"},
                {"module": "termui", "symbol": "style", "file": "src/click/termui.py"},
            ],
            BehavioralArchetype.LIFECYCLE_HOOKS: [
                {"module": "core", "symbol": "Option", "file": "src/click/core.py"},
                {"module": "core", "symbol": "Argument", "file": "src/click/core.py"},
                {"module": "core", "symbol": "Parameter", "file": "src/click/core.py"},
            ],
            BehavioralArchetype.HELP_AND_FORMATTING: [
                {"module": "formatting", "symbol": "HelpFormatter", "file": "src/click/formatting.py"},
                {"module": "formatting", "symbol": "join_options", "file": "src/click/formatting.py"},
                {"module": "utils", "symbol": "make_default_short_help", "file": "src/click/utils.py"},
            ],
            BehavioralArchetype.OPTION_PARSING_BUGFIX: [
                {"module": "parser", "symbol": "OptionParser", "file": "src/click/parser.py"},
                {"module": "parser", "symbol": "split_opt", "file": "src/click/parser.py"},
                {"module": "core", "symbol": "Option", "file": "src/click/core.py"},
            ],
            BehavioralArchetype.TESTING_AND_IO: [
                {"module": "utils", "symbol": "LazyFile", "file": "src/click/utils.py"},
                {"module": "testing", "symbol": "CliRunner", "file": "src/click/testing.py"},
                {"module": "termui", "symbol": "_interpret_color", "file": "src/click/termui.py"},
            ],
        }
        return mapping.get(archetype, [])

    def sample_anchor(
        self,
        archetype: BehavioralArchetype,
        difficulty: DifficultyTier,
        rng: random.Random,
    ) -> Dict[str, Any]:
        """Deterministically sample an AST anchor and enrich with structural context."""
        anchors = self.get_archetype_anchors(archetype)
        if not anchors:
            raise ValueError(f"No anchors configured for archetype: {archetype}")

        selected = rng.choice(anchors)
        ctx = self.get_symbol_context(selected["module"], selected["symbol"]) or {}

        secondary_files = []
        if difficulty == DifficultyTier.TIER_2_MEDIUM:
            candidates = [a["file"] for a in anchors if a["file"] != selected["file"]]
            if candidates:
                secondary_files.append(rng.choice(candidates))
        elif difficulty == DifficultyTier.TIER_3_HARD:
            candidates = [a["file"] for a in anchors if a["file"] != selected["file"]]
            secondary_files.extend(candidates[:2])

        return {
            "primary_anchor": selected,
            "primary_file": selected["file"],
            "secondary_files": secondary_files,
            "target_symbols": [selected["symbol"]],
            "ast_context": ctx,
        }

    def summary(self) -> Dict[str, Any]:
        """Return high-level AST metrics for the click codebase."""
        if not self._analyzed:
            self.analyze()

        total_classes = sum(len(m.classes) for m in self.modules.values())
        total_functions = sum(len(m.functions) for m in self.modules.values())
        total_methods = sum(
            sum(len(c.methods) for c in m.classes.values()) for m in self.modules.values()
        )
        total_lines = sum(m.total_lines for m in self.modules.values())
        total_nodes = sum(m.total_nodes for m in self.modules.values())

        if self.src_path.is_relative_to(self.target_repo_path):
            rel_inside = self.src_path.relative_to(self.target_repo_path).as_posix()
            repo_label = self.target_repo_path.name or "target_repo"
            src_path_str = repo_label if rel_inside == "." else f"{repo_label}/{rel_inside}"
        else:
            src_path_str = self.src_path.name or "src"

        return {
            "modules_count": len(self.modules),
            "classes_count": total_classes,
            "functions_count": total_functions,
            "methods_count": total_methods,
            "total_lines_of_code": total_lines,
            "total_ast_nodes": total_nodes,
            "src_path": src_path_str,
            "is_click_repo": self.is_click_repo,
            "modules": {
                name: {
                    "classes": list(m.classes.keys()),
                    "functions": list(m.functions.keys()),
                    "lines": m.total_lines,
                    "ast_nodes": m.total_nodes,
                }
                for name, m in self.modules.items()
            },
        }


RepoASTAnalyzer = ClickASTAnalyzer
