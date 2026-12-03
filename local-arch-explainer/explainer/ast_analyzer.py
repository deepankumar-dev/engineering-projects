"""Parse each .py file with the stdlib `ast` module and extract structural facts:
classes (with base classes and decorators), functions (with decorators), imports,
and whether the file looks like an entry point (has `if __name__ == "__main__"`
or top-level executable statements).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ClassInfo:
    name: str
    bases: list[str]
    decorators: list[str]
    method_names: list[str]

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "bases": self.bases,
            "decorators": self.decorators,
            "method_names": self.method_names,
        }


@dataclass
class FunctionInfo:
    name: str
    decorators: list[str]
    is_async: bool
    arg_count: int
    is_method: bool = False  # True if defined directly inside a class body

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "decorators": self.decorators,
            "is_async": self.is_async,
            "arg_count": self.arg_count,
            "is_method": self.is_method,
        }


@dataclass
class ImportInfo:
    module: str  # dotted module name, "" for bare `import x`
    names: list[str]  # imported names (or the module itself for `import x`)
    is_relative: bool
    level: int  # relative import level (0 = absolute)

    def as_dict(self) -> dict:
        return {
            "module": self.module,
            "names": self.names,
            "is_relative": self.is_relative,
            "level": self.level,
        }


@dataclass
class FileAnalysis:
    path: Path
    classes: list[ClassInfo] = field(default_factory=list)
    functions: list[FunctionInfo] = field(default_factory=list)
    imports: list[ImportInfo] = field(default_factory=list)
    is_entry_point: bool = False
    has_syntax_error: bool = False
    line_count: int = 0

    def top_level_functions(self) -> list[FunctionInfo]:
        return [f for f in self.functions if not f.is_method]

    def top_level_import_roots(self) -> list[str]:
        roots = []
        for imp in self.imports:
            if imp.is_relative:
                continue
            if imp.module:
                roots.append(imp.module.split(".")[0])
            else:
                for n in imp.names:
                    roots.append(n.split(".")[0])
        return roots

    def as_dict(self) -> dict:
        return {
            "path": str(self.path),
            "classes": [c.as_dict() for c in self.classes],
            "functions": [f.as_dict() for f in self.functions],
            "imports": [i.as_dict() for i in self.imports],
            "is_entry_point": self.is_entry_point,
            "has_syntax_error": self.has_syntax_error,
            "line_count": self.line_count,
        }


def _decorator_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return _decorator_name(node.func)
    return ast.dump(node)


def _base_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ast.dump(node)


# Route registration via a method call rather than a decorator -- e.g. Flask
# Blueprints/apps calling `bp.add_url_rule(...)` instead of `@bp.route(...)`.
# Decorator-based routes are already caught by decorator-name matching
# regardless of the object they're called on (`@bp.route` -> "route"), but a
# call-based registration has no decorator at all, so it needs its own check
# -- the same gap Express's `app.get(...)` has in js_analyzer.py.
_ROUTE_REGISTRATION_METHODS = {"add_url_rule"}


def _is_main_guard(node: ast.stmt) -> bool:
    if not isinstance(node, ast.If):
        return False
    test = node.test
    if not isinstance(test, ast.Compare):
        return False
    left = test.left
    return isinstance(left, ast.Name) and left.id == "__name__"


def analyze_file(path: Path) -> FileAnalysis:
    result = FileAnalysis(path=path)
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        result.has_syntax_error = True
        return result

    result.line_count = source.count("\n") + 1

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        result.has_syntax_error = True
        return result

    top_level_calls = 0

    for node in tree.body:
        if _is_main_guard(node):
            result.is_entry_point = True
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            top_level_calls += 1

    if top_level_calls > 0 and not result.is_entry_point:
        # A script with top-level calls but no __main__ guard is still runnable directly.
        result.is_entry_point = True

    _collect_classes_and_functions(tree, result, inside_class=False)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result.imports.append(ImportInfo(
                    module="",
                    names=[alias.name],
                    is_relative=False,
                    level=0,
                ))
        elif isinstance(node, ast.ImportFrom):
            result.imports.append(ImportInfo(
                module=node.module or "",
                names=[alias.name for alias in node.names],
                is_relative=node.level > 0,
                level=node.level,
            ))

    has_route_registration = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in _ROUTE_REGISTRATION_METHODS
        for node in ast.walk(tree)
    )
    if has_route_registration:
        result.functions.append(FunctionInfo(
            name="route_registrations",
            decorators=["route"],
            is_async=False,
            arg_count=0,
            is_method=False,
        ))

    return result


def _collect_classes_and_functions(node: ast.AST, result: FileAnalysis, inside_class: bool) -> None:
    """Recursively collect classes/functions while tracking whether each
    function is a direct class member (a method) or not -- this distinction
    matters for role heuristics like "a function named test_* at module level
    looks like a pytest test" vs. a same-named method on an unrelated class."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            methods = [n.name for n in child.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            result.classes.append(ClassInfo(
                name=child.name,
                bases=[_base_name(b) for b in child.bases],
                decorators=[_decorator_name(d) for d in child.decorator_list],
                method_names=methods,
            ))
            _collect_classes_and_functions(child, result, inside_class=True)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result.functions.append(FunctionInfo(
                name=child.name,
                decorators=[_decorator_name(d) for d in child.decorator_list],
                is_async=isinstance(child, ast.AsyncFunctionDef),
                arg_count=len(child.args.args),
                is_method=inside_class,
            ))
            _collect_classes_and_functions(child, result, inside_class=False)
        else:
            # Non-class, non-function nodes (if/for/try/etc.) don't open a new
            # scope, so a class body's "insideness" carries through them.
            _collect_classes_and_functions(child, result, inside_class=inside_class)


def analyze_files(paths: list[Path]) -> list[FileAnalysis]:
    return [analyze_file(p) for p in paths]
