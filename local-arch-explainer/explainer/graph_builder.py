"""Build a file-to-file dependency graph from per-file import data.

Only resolves imports that point at other files inside the scanned project
(external library imports are dropped from the graph itself, though they are
still visible in each file's analysis for fingerprinting).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from explainer.ast_analyzer import FileAnalysis
from explainer.js_analyzer import JS_SUFFIXES
from explainer.ts_config import TsConfig

_JS_RESOLUTION_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")


@dataclass
class DependencyGraph:
    root: Path
    # module dotted-path (relative to root) -> file path
    module_to_path: dict[str, Path] = field(default_factory=dict)
    # file path (str) -> set of file paths (str) it imports from, within the project
    edges: dict[str, set[str]] = field(default_factory=dict)

    def imports_of(self, file_path: str) -> set[str]:
        return self.edges.get(file_path, set())

    def importers_of(self, file_path: str) -> set[str]:
        return {src for src, dsts in self.edges.items() if file_path in dsts}

    def as_dict(self) -> dict:
        return {
            "edges": {src: sorted(dsts) for src, dsts in sorted(self.edges.items())},
        }


def _path_to_module(path: Path, root: Path) -> str:
    rel = path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _build_module_index(files: list[Path], root: Path) -> dict[str, Path]:
    index: dict[str, Path] = {}
    for path in files:
        module = _path_to_module(path, root)
        if module:
            index[module] = path
    return index


def _try_resolve(base: Path, existing_files: set[str]) -> str | None:
    candidates = [str(base)]
    for ext in _JS_RESOLUTION_EXTENSIONS:
        candidates.append(str(base) + ext)
    for ext in _JS_RESOLUTION_EXTENSIONS:
        candidates.append(str(base / f"index{ext}"))
    for candidate in candidates:
        if candidate in existing_files:
            return candidate
    return None


def _resolve_js_specifier(importing_file: Path, specifier: str, existing_files: set[str]) -> str | None:
    base = (importing_file.parent / specifier).resolve()
    return _try_resolve(base, existing_files)


def _resolve_ts_alias(specifier: str, ts_config: TsConfig, existing_files: set[str]) -> str | None:
    for alias_pattern, targets in ts_config.paths.items():
        if alias_pattern.endswith("*"):
            prefix = alias_pattern[:-1]
            if not specifier.startswith(prefix):
                continue
            remainder = specifier[len(prefix):]
            for target in targets:
                base = (ts_config.base_dir / target.replace("*", remainder)).resolve()
                resolved = _try_resolve(base, existing_files)
                if resolved is not None:
                    return resolved
        elif specifier == alias_pattern:
            for target in targets:
                base = (ts_config.base_dir / target).resolve()
                resolved = _try_resolve(base, existing_files)
                if resolved is not None:
                    return resolved
    return None


def build_graph(
    root: Path,
    analyses: list[FileAnalysis],
    ts_config: TsConfig | None = None,
) -> DependencyGraph:
    files = [a.path for a in analyses]
    python_files = [p for p in files if not p.name.endswith(JS_SUFFIXES)]
    module_to_path = _build_module_index(python_files, root)
    existing_files = {str(p) for p in files}
    graph = DependencyGraph(root=root, module_to_path=module_to_path)

    for analysis in analyses:
        src_key = str(analysis.path)
        resolved: set[str] = set()

        if analysis.path.name.endswith(JS_SUFFIXES):
            for imp in analysis.imports:
                target = None
                if imp.is_relative:
                    target = _resolve_js_specifier(analysis.path, imp.module, existing_files)
                elif ts_config is not None:
                    target = _resolve_ts_alias(imp.module, ts_config, existing_files)
                if target is not None and target != src_key:
                    resolved.add(target)
            graph.edges[src_key] = resolved
            continue

        for imp in analysis.imports:
            candidates: list[str] = []
            if imp.is_relative:
                # Resolve relative to the importing file's package.
                pkg_parts = list(analysis.path.relative_to(root).parent.parts)
                # level=1 means "current package"; each extra level goes up one.
                up = imp.level - 1
                base_parts = pkg_parts[: len(pkg_parts) - up] if up <= len(pkg_parts) else []
                if imp.module:
                    base_parts = base_parts + imp.module.split(".")
                candidates.append(".".join(base_parts))
                for name in imp.names:
                    candidates.append(".".join(base_parts + [name]))
            else:
                if imp.module:
                    candidates.append(imp.module)
                    for name in imp.names:
                        candidates.append(f"{imp.module}.{name}")
                else:
                    candidates.extend(imp.names)

            for candidate in candidates:
                target = module_to_path.get(candidate)
                if target is not None and str(target) != src_key:
                    resolved.add(str(target))

        graph.edges[src_key] = resolved

    return graph
