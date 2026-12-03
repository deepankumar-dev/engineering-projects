"""Classify each file's architectural role using three tiers of signal.

Tier 1 (path/naming) -> tentative label only.
Tier 2 (AST structure) -> confirms or overrides tier 1.
Tier 3 (dependency direction) -> confirms layering role; strongest signal.

A label is only "confirmed" when a tier-2 or tier-3 signal backs it. Tier-1
alone yields a "tentative" label. Conflicts between tiers are surfaced as a
flagged mismatch rather than silently resolved.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from explainer.ast_analyzer import FileAnalysis
from explainer.graph_builder import DependencyGraph

ROLES = (
    "entry_point", "route", "model", "service", "config", "test", "utility", "unknown",
)

PATH_PATTERNS: list[tuple[str, str]] = [
    (r"(^|/)tests?(/|$)", "test"),
    (r"(^|/)test_[^/]+\.py$", "test"),
    (r"[^/]+_test\.py$", "test"),
    (r"(^|/)routes?(/|$)", "route"),
    (r"(^|/)views?(/|$)", "route"),
    (r"(^|/)api(/|$)", "route"),
    (r"(^|/)controllers?(/|$)", "route"),
    (r"(^|/)models?(/|$)", "model"),
    (r"(^|/)schemas?(/|$)", "model"),
    (r"(^|/)services?(/|$)", "service"),
    (r"(^|/)handlers?(/|$)", "service"),
    (r"(^|/)core(/|$)", "service"),
    (r"(^|/)utils?(/|$)", "utility"),
    (r"(^|/)helpers?(/|$)", "utility"),
    (r"(^|/)lib(/|$)", "utility"),
    (r"(^|/)config(uration)?(/|$)", "config"),
    (r"settings\.py$", "config"),
    (r"(^|/)(main|app|manage|cli|__main__)\.py$", "entry_point"),
    (r"(^|/)(index|main|server|app)\.(js|jsx|ts|tsx|mjs|cjs)$", "entry_point"),
    (r"\.(test|spec)\.(js|jsx|ts|tsx)$", "test"),
    (r"(^|/)__tests__(/|$)", "test"),
    (r"(^|/)(webpack|vite|next|jest|babel|tailwind|rollup)\.config\.(js|ts|cjs|mjs)$", "config"),
    (r"(^|/)tsconfig(\.\w+)?\.json$", "config"),
    (r"(^|/)\.eslintrc(\.\w+)?$", "config"),
]

MODEL_BASE_HINTS = {
    "model", "base", "basemodel", "db.model", "declarative_base",
    "sequelize.model", "model.model",
}
ROUTE_DECORATOR_HINTS = {
    "route", "get", "post", "put", "delete", "patch", "app_route", "router",
    "controller",
}
SERVICE_DECORATOR_HINTS = {"injectable", "service"}
CONFIG_DECORATOR_HINTS = {"module"}
TEST_NAME_HINTS_PREFIX = ("test_",)


@dataclass
class RoleAssignment:
    path: str
    role: str
    confidence: str  # "confirmed" or "tentative"
    tier1_guess: str | None
    tier2_guess: str | None
    tier3_guess: str | None
    mismatch: bool
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "role": self.role,
            "confidence": self.confidence,
            "signals": {
                "path_naming": self.tier1_guess,
                "ast_structure": self.tier2_guess,
                "dependency_direction": self.tier3_guess,
            },
            "mismatch": self.mismatch,
            "notes": self.notes,
        }


def _tier1_guess(rel_path: str) -> str | None:
    normalized = rel_path.replace("\\", "/")
    for pattern, role in PATH_PATTERNS:
        if re.search(pattern, normalized, re.IGNORECASE):
            return role
    return None


def _tier2_guess(analysis: FileAnalysis) -> str | None:
    for cls in analysis.classes:
        bases_lower = {b.lower() for b in cls.bases}
        decorators_lower = {d.lower() for d in cls.decorators}
        if bases_lower & MODEL_BASE_HINTS or any("model" in b for b in bases_lower):
            return "model"
        if "entity" in decorators_lower:
            return "model"
        if decorators_lower & ROUTE_DECORATOR_HINTS:
            return "route"
        if decorators_lower & SERVICE_DECORATOR_HINTS:
            return "service"
        if decorators_lower & CONFIG_DECORATOR_HINTS:
            return "config"

    for func in analysis.functions:
        decorators_lower = {d.lower() for d in func.decorators}
        if decorators_lower & ROUTE_DECORATOR_HINTS:
            return "route"
        # Only a module-level function named test_* looks like a pytest test;
        # a method named test_* (e.g. OllamaClient.test_connection) is just a
        # regularly named method and shouldn't be mistaken for one.
        if not func.is_method and func.name.startswith(TEST_NAME_HINTS_PREFIX):
            return "test"

    if analysis.is_entry_point:
        return "entry_point"

    # A file with only simple functions, no classes, no I/O-suggestive names -> utility guess.
    if analysis.classes == [] and analysis.functions:
        return "utility"

    return None


def _tier3_guess(path_str: str, graph: DependencyGraph, path_to_tier1: dict[str, str | None]) -> str | None:
    importers = graph.importers_of(path_str)
    imports = graph.imports_of(path_str)

    if not importers and not imports:
        return None

    # A file imported by many others but importing few/none -> looks like a
    # foundational layer (model/utility/config); a file that imports many
    # others but is imported by few -> looks like an orchestration layer
    # (route/entry_point/service).
    if len(importers) >= 2 and len(imports) == 0:
        return "utility"
    if len(imports) >= 2 and len(importers) == 0:
        return "route"

    return None


def classify_infra_files(root: Path, paths: list[Path]) -> list[RoleAssignment]:
    """Infra/deployment files (Dockerfile, docker-compose.yml, .env, etc.)
    are recognized by exact filename, not the tiered path/AST/dependency
    signals -- there's no code to parse, and the filename itself is already
    an unambiguous signal, so these are always "confirmed" with no tier2/3."""
    assignments = []
    for path in paths:
        rel = str(path.relative_to(root))
        assignments.append(RoleAssignment(
            path=rel,
            role="config",
            confidence="confirmed",
            tier1_guess="config",
            tier2_guess=None,
            tier3_guess=None,
            mismatch=False,
            notes=["Recognized as an infra/config file by exact filename."],
        ))
    return assignments


def classify_files(
    root: Path,
    analyses: list[FileAnalysis],
    graph: DependencyGraph,
) -> list[RoleAssignment]:
    assignments: list[RoleAssignment] = []
    path_to_tier1: dict[str, str | None] = {}

    for analysis in analyses:
        rel = str(analysis.path.relative_to(root))
        path_to_tier1[str(analysis.path)] = _tier1_guess(rel)

    for analysis in analyses:
        path_str = str(analysis.path)
        rel = str(analysis.path.relative_to(root))
        t1 = path_to_tier1[path_str]
        t2 = _tier2_guess(analysis)
        t3 = _tier3_guess(path_str, graph, path_to_tier1)

        notes: list[str] = []
        mismatch = False

        if t2 is not None:
            role = t2
            confidence = "confirmed"
            if t1 is not None and t1 != t2:
                mismatch = True
                notes.append(
                    f"Path suggests '{t1}' but code structure suggests '{t2}'; using structural signal."
                )
        elif t3 is not None:
            role = t3
            confidence = "confirmed"
            if t1 is not None and t1 != t3:
                mismatch = True
                notes.append(
                    f"Path suggests '{t1}' but dependency direction suggests '{t3}'; using dependency signal."
                )
        elif t1 is not None:
            role = t1
            confidence = "tentative"
            notes.append("Only a naming-convention signal was found; treat this label as a guess.")
        else:
            role = "unknown"
            confidence = "tentative"
            notes.append("No signal matched; role could not be determined.")

        assignments.append(RoleAssignment(
            path=rel,
            role=role,
            confidence=confidence,
            tier1_guess=t1,
            tier2_guess=t2,
            tier3_guess=t3,
            mismatch=mismatch,
            notes=notes,
        ))

    return assignments
