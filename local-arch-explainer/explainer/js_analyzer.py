"""Extract structural facts from JavaScript/TypeScript files via regex and
brace-balanced scanning -- there's no stdlib parser for JS/TS, and pulling in
a full JS toolchain would break the "no runtime deps beyond Ollama" premise.

This trades precision for zero dependencies: it produces the same
FileAnalysis shape ast_analyzer.py produces for Python, so graph_builder,
role_classifier, and profile_builder work on both languages unmodified.
Expect more false positives/negatives than the Python AST-based analyzer --
that's why every downstream signal here is still just one tier among three.
"""

from __future__ import annotations

import re
from pathlib import Path

from explainer.ast_analyzer import ClassInfo, FileAnalysis, FunctionInfo, ImportInfo

JS_SUFFIXES = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")

# "index" is deliberately excluded here: it's the standard filename for a
# barrel/re-export file in any subdirectory (e.g. utils/index.ts), not just
# a project entry point, so filename alone would false-positive on every
# barrel file. A real index.js entry point is still caught by the content
# signals below (app.listen, require.main === module, etc).
_ENTRY_FILENAMES = {"main", "server", "app"}

_CONTROL_KEYWORDS = {
    "if", "for", "while", "switch", "catch", "function", "return", "new",
    "typeof", "in", "of", "else", "do", "try", "finally", "with",
}

_ENTRY_CONTENT_PATTERNS = (
    re.compile(r"\.listen\s*\("),
    re.compile(r"require\.main\s*===\s*module"),
    re.compile(r"ReactDOM\.(render|createRoot)\s*\("),
    re.compile(r"\bcreateRoot\s*\("),
)

_IMPORT_FROM_RE = re.compile(
    r"""import\s+(?P<clause>[^;'"]+?)\s+from\s+['"](?P<spec>[^'"]+)['"]"""
)
_IMPORT_BARE_RE = re.compile(r"""^\s*import\s+['"](?P<spec>[^'"]+)['"]""", re.MULTILINE)
_EXPORT_FROM_RE = re.compile(
    r"""export\s+(?:\*|\{[^}]*\})\s*(?:as\s+\w+\s*)?from\s+['"](?P<spec>[^'"]+)['"]"""
)
_REQUIRE_RE = re.compile(r"""require\(\s*['"](?P<spec>[^'"]+)['"]\s*\)""")

_CLASS_OPEN_RE = re.compile(
    r"class\s+(?P<name>\w+)(?:\s+extends\s+(?P<base>[\w.$]+))?\s*\{"
)
_DECORATOR_RE = re.compile(r"^\s*@(\w+)")

_NAMED_FUNCTION_RE = re.compile(
    r"(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s+(?P<name>\w+)\s*\((?P<args>[^)]*)\)"
)
_ARROW_FUNCTION_RE = re.compile(
    r"(?:export\s+)?(?:const|let|var)\s+(?P<name>\w+)\s*=\s*(?P<async>async\s+)?"
    r"\((?P<args>[^)]*)\)\s*=>"
)
_METHOD_RE = re.compile(
    r"(?:^|\n)\s*(?:static\s+)?(?:async\s+)?(?:get\s+|set\s+)?(?P<name>[\w$]+)\s*\((?P<args>[^)]*)\)\s*\{"
)

# Express/Koa-style route registration: `app.get(...)`, `router.post(...)`.
# There's no decorator to catch here, so this is the JS equivalent of the
# Python analyzer's `@app.route` decorator signal.
_ROUTE_CALL_RE = re.compile(
    r"\b(?:app|router)\.(get|post|put|delete|patch)\s*\("
)


def _arg_count(args: str) -> int:
    args = args.strip()
    if not args:
        return 0
    return len([a for a in args.split(",") if a.strip()])


def _preceding_decorators(source: str, pos: int) -> list[str]:
    """Scan up to 3 non-empty lines immediately before `pos` for `@Decorator` lines."""
    before = source[:pos]
    lines = before.splitlines()
    decorators: list[str] = []
    checked = 0
    for line in reversed(lines):
        if not line.strip():
            continue
        match = _DECORATOR_RE.match(line)
        if match:
            decorators.append(match.group(1))
            checked += 1
            if checked >= 3:
                break
            continue
        break
    decorators.reverse()
    return decorators


def _find_class_spans(source: str) -> list[tuple[str, str | None, int, int, list[str]]]:
    """Return (name, base, body_start, body_end, decorators) for each top-level
    class found by balancing braces from the opening `{`."""
    spans = []
    for match in _CLASS_OPEN_RE.finditer(source):
        brace_start = match.end() - 1
        depth = 0
        end = None
        for i in range(brace_start, len(source)):
            if source[i] == "{":
                depth += 1
            elif source[i] == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        if end is None:
            end = len(source)
        decorators = _preceding_decorators(source, match.start())
        spans.append((match.group("name"), match.group("base"), brace_start + 1, end, decorators))
    return spans


def _collect_functions(text: str, is_method: bool) -> list[FunctionInfo]:
    functions: list[FunctionInfo] = []
    seen_spans: set[tuple[int, int]] = set()

    for match in _NAMED_FUNCTION_RE.finditer(text):
        decorators = _preceding_decorators(text, match.start())
        functions.append(FunctionInfo(
            name=match.group("name"),
            decorators=decorators,
            is_async="async" in match.group(0),
            arg_count=_arg_count(match.group("args")),
            is_method=is_method,
        ))
        seen_spans.add(match.span())

    for match in _ARROW_FUNCTION_RE.finditer(text):
        decorators = _preceding_decorators(text, match.start())
        functions.append(FunctionInfo(
            name=match.group("name"),
            decorators=decorators,
            is_async=bool(match.group("async")),
            arg_count=_arg_count(match.group("args")),
            is_method=is_method,
        ))

    if is_method:
        for match in _METHOD_RE.finditer(text):
            name = match.group("name")
            if name in _CONTROL_KEYWORDS:
                continue
            decorators = _preceding_decorators(text, match.start())
            functions.append(FunctionInfo(
                name=name,
                decorators=decorators,
                is_async="async" in match.group(0),
                arg_count=_arg_count(match.group("args")),
                is_method=True,
            ))

    return functions


def _package_root(specifier: str) -> str:
    """Reduce a bare import specifier to its top-level package name, e.g.
    'lodash/debounce' -> 'lodash', '@scope/pkg/sub' -> '@scope/pkg'.

    Left untouched when it looks like a tsconfig path alias rather than an
    npm package: '@/services/greeter' (bare '@' scope) is the common
    baseUrl-relative alias convention, not a scoped package -- truncating it
    to '@/services' would break alias resolution in graph_builder.
    """
    if specifier.startswith("@") and not specifier.startswith("@/"):
        parts = specifier.split("/")
        return "/".join(parts[:2]) if len(parts) >= 2 else specifier
    if specifier.startswith("@/"):
        return specifier
    return specifier.split("/")[0]


def _collect_imports(source: str) -> list[ImportInfo]:
    imports: list[ImportInfo] = []
    seen: set[str] = set()

    def add(spec: str, names: list[str]) -> None:
        is_relative = spec.startswith(".")
        module = spec if is_relative else _package_root(spec)
        key = f"{module}:{','.join(names)}"
        if key in seen:
            return
        seen.add(key)
        imports.append(ImportInfo(module=module, names=names, is_relative=is_relative, level=0))

    for match in _IMPORT_FROM_RE.finditer(source):
        clause = match.group("clause").strip()
        names: list[str] = []
        if "{" in clause:
            named = re.search(r"\{([^}]*)\}", clause)
            if named:
                for piece in named.group(1).split(","):
                    piece = piece.strip()
                    if not piece:
                        continue
                    names.append(piece.split(" as ")[0].strip())
            default_part = clause.split("{")[0].strip().strip(",").strip()
            if default_part:
                names.append(default_part)
        elif clause.startswith("*"):
            alias = clause.split(" as ")[-1].strip()
            if alias:
                names.append(alias)
        else:
            names.append(clause.strip())
        add(match.group("spec"), names)

    for match in _IMPORT_BARE_RE.finditer(source):
        add(match.group("spec"), [])

    for match in _EXPORT_FROM_RE.finditer(source):
        add(match.group("spec"), [])

    for match in _REQUIRE_RE.finditer(source):
        add(match.group("spec"), [])

    return imports


def _is_entry_point(path: Path, source: str) -> bool:
    stem = path.stem.lower()
    if stem in _ENTRY_FILENAMES:
        return True
    return any(pattern.search(source) for pattern in _ENTRY_CONTENT_PATTERNS)


def analyze_file(path: Path) -> FileAnalysis:
    result = FileAnalysis(path=path)
    try:
        source = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        result.has_syntax_error = True
        return result

    result.line_count = source.count("\n") + 1
    result.is_entry_point = _is_entry_point(path, source)
    result.imports = _collect_imports(source)

    class_spans = _find_class_spans(source)
    consumed = []
    for name, base, body_start, body_end, decorators in class_spans:
        body = source[body_start:body_end]
        methods = _collect_functions(body, is_method=True)
        result.classes.append(ClassInfo(
            name=name,
            bases=[base] if base else [],
            decorators=decorators,
            method_names=[m.name for m in methods],
        ))
        result.functions.extend(methods)
        consumed.append((body_start, body_end))

    remainder = source
    for start, end in sorted(consumed, reverse=True):
        remainder = remainder[:start] + " " * (end - start) + remainder[end:]

    result.functions.extend(_collect_functions(remainder, is_method=False))

    route_verbs = sorted({m.group(1) for m in _ROUTE_CALL_RE.finditer(source)})
    if route_verbs:
        result.functions.append(FunctionInfo(
            name="route_registrations",
            decorators=route_verbs,
            is_async=False,
            arg_count=0,
            is_method=False,
        ))

    return result


def analyze_files(paths: list[Path]) -> list[FileAnalysis]:
    return [analyze_file(p) for p in paths]
