"""Aggregate scanner, fingerprint, AST analysis, graph, and role classification
results into one structured JSON-serializable "architecture profile"."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from explainer.ast_analyzer import FileAnalysis, analyze_files
from explainer.fingerprint import Fingerprint, build_fingerprint
from explainer.graph_builder import DependencyGraph, build_graph
from explainer.js_analyzer import analyze_files as analyze_js_files
from explainer.role_classifier import RoleAssignment, classify_files, classify_infra_files
from explainer.scanner import ScanResult, scan
from explainer.ts_config import find_tsconfig


def _detect_language(scan_result: ScanResult) -> str:
    has_py = bool(scan_result.python_files)
    has_js = bool(scan_result.js_files)
    if has_py and has_js:
        return "Python + JavaScript/TypeScript"
    if has_js:
        return "JavaScript/TypeScript"
    return "Python"


@dataclass
class ArchitectureProfile:
    root: Path
    scan: ScanResult
    fingerprint: Fingerprint
    analyses: list[FileAnalysis]
    graph: DependencyGraph
    roles: list[RoleAssignment]

    def as_dict(self) -> dict:
        role_counts: dict[str, int] = {}
        for r in self.roles:
            role_counts[r.role] = role_counts.get(r.role, 0) + 1

        mismatches = [r.as_dict() for r in self.roles if r.mismatch]
        entry_points = [
            str(a.path.relative_to(self.root))
            for a in self.analyses
            if a.is_entry_point
        ]

        infra_files = [str(p.relative_to(self.root)) for p in self.scan.infra_files]

        return {
            "root": str(self.root),
            "summary": {
                "python_file_count": len(self.scan.python_files),
                "js_file_count": len(self.scan.js_files),
                "file_count": len(self.scan.python_files) + len(self.scan.js_files),
                "total_lines": sum(a.line_count for a in self.analyses),
                "role_counts": role_counts,
                "entry_points": entry_points,
                "infra_files": infra_files,
                "flagged_mismatches": len(mismatches),
            },
            "fingerprint": self.fingerprint.as_dict(),
            "files": [a.as_dict() for a in self.analyses],
            "dependency_graph": self.graph.as_dict(),
            "roles": [r.as_dict() for r in self.roles],
            "mismatches": mismatches,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.as_dict(), indent=indent)


def build_profile(project_root: str | Path) -> ArchitectureProfile:
    root_path = Path(project_root).resolve()
    scan_result = scan(root_path)
    analyses = analyze_files(scan_result.python_files) + analyze_js_files(scan_result.js_files)

    all_import_roots: list[str] = []
    for a in analyses:
        all_import_roots.extend(a.top_level_import_roots())

    fp = build_fingerprint(scan_result.other_files, all_import_roots)
    fp.language = _detect_language(scan_result)
    ts_config = find_tsconfig(scan_result.other_files)
    graph = build_graph(root_path, analyses, ts_config=ts_config)
    roles = classify_files(root_path, analyses, graph) + classify_infra_files(root_path, scan_result.infra_files)

    return ArchitectureProfile(
        root=root_path,
        scan=scan_result,
        fingerprint=fp,
        analyses=analyses,
        graph=graph,
        roles=roles,
    )
