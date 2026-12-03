"""Detect the tech stack (frameworks/libraries) used by a project.

Sources, in order of trust:
1. requirements.txt / pyproject.toml declared dependencies (explicit, strongest)
2. Top-level imports actually used across the scanned .py files (fallback / confirmation)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

# Known libraries/frameworks mapped to a human-readable category, used to
# turn a raw import/dependency name into something narratable.
KNOWN_LIBRARIES = {
    "flask": "web framework",
    "django": "web framework",
    "fastapi": "web framework",
    "starlette": "web framework (ASGI)",
    "click": "CLI framework",
    "argparse": "CLI framework (stdlib)",
    "typer": "CLI framework",
    "requests": "HTTP client",
    "httpx": "HTTP client",
    "sqlalchemy": "ORM / database toolkit",
    "pydantic": "data validation",
    "numpy": "numerical computing",
    "pandas": "data analysis",
    "torch": "machine learning (PyTorch)",
    "tensorflow": "machine learning (TensorFlow)",
    "sklearn": "machine learning (scikit-learn)",
    "scikit-learn": "machine learning (scikit-learn)",
    "pytest": "testing framework",
    "unittest": "testing framework (stdlib)",
    "ollama": "local LLM client",
    "openai": "LLM API client",
    "networkx": "graph library",
    "streamlit": "web app framework",
    "celery": "task queue",
    "redis": "cache / data store client",
    "psycopg2": "PostgreSQL driver",
    "pymongo": "MongoDB driver",
    "boto3": "AWS SDK",
    "jinja2": "templating engine",
    "pygame": "game development",
    "tkinter": "GUI toolkit (stdlib)",
    "kivy": "GUI toolkit",
    "speech_recognition": "speech recognition",
    "pyttsx3": "text-to-speech",
    # JavaScript / TypeScript ecosystem
    "react": "UI library",
    "react-dom": "UI library",
    "vue": "UI framework",
    "@angular/core": "UI framework",
    "next": "web framework (React/Next.js)",
    "express": "web framework",
    "koa": "web framework",
    "@nestjs/core": "web framework (NestJS)",
    "fastify": "web framework",
    "axios": "HTTP client",
    "node-fetch": "HTTP client",
    "lodash": "utility library",
    "redux": "state management",
    "@reduxjs/toolkit": "state management",
    "mongoose": "ORM / database toolkit (MongoDB)",
    "sequelize": "ORM / database toolkit",
    "typeorm": "ORM / database toolkit",
    "prisma": "ORM / database toolkit",
    "@prisma/client": "ORM / database toolkit",
    "jest": "testing framework",
    "mocha": "testing framework",
    "chai": "testing framework",
    "vitest": "testing framework",
    "webpack": "build tool",
    "vite": "build tool",
    "babel": "build tool",
    "@babel/core": "build tool",
    "eslint": "linter",
    "typescript": "language (TypeScript)",
    "tailwindcss": "CSS framework",
    "styled-components": "CSS-in-JS",
    "graphql": "API query language",
    "apollo-server": "GraphQL server",
    "@apollo/client": "GraphQL client",
    "socket.io": "realtime / websockets",
}

REQUIREMENT_NAME_RE = re.compile(r"^([A-Za-z0-9_.\-]+)")
PYPROJECT_DEP_RE = re.compile(r'^\s*"([A-Za-z0-9_.\-]+)')


@dataclass
class Fingerprint:
    language: str = "Python"
    declared_dependencies: list[str] = field(default_factory=list)
    observed_imports: list[str] = field(default_factory=list)
    libraries: dict[str, str] = field(default_factory=dict)  # name -> category

    def as_dict(self) -> dict:
        return {
            "language": self.language,
            "declared_dependencies": self.declared_dependencies,
            "observed_imports": self.observed_imports,
            "libraries": self.libraries,
        }


def _normalize(name: str) -> str:
    return name.strip().lower().replace("_", "-")


def _parse_requirements_txt(path: Path) -> list[str]:
    names = []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return names
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        match = REQUIREMENT_NAME_RE.match(line)
        if match:
            names.append(match.group(1))
    return names


def _parse_pyproject_toml(path: Path) -> list[str]:
    names = []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return names
    # Cheap heuristic parse: grab quoted deps under [project] dependencies or
    # [tool.poetry.dependencies]-style "name = ..." lines. Avoids a toml dependency.
    in_deps_block = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("dependencies") and ("[" in stripped or "=" in stripped):
            in_deps_block = True
            match = PYPROJECT_DEP_RE.match(stripped.split("=", 1)[-1].strip())
            if match:
                names.append(match.group(1))
            continue
        if stripped.startswith("["):
            if "dependencies" in stripped:
                in_deps_block = "poetry" in stripped or "project" in stripped or True
                continue
            in_deps_block = False
            continue
        if in_deps_block:
            match = PYPROJECT_DEP_RE.match(stripped)
            if match:
                names.append(match.group(1))
            else:
                m2 = re.match(r"^([A-Za-z0-9_.\-]+)\s*=", stripped)
                if m2:
                    names.append(m2.group(1))
    return names


def _parse_package_json(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, json.JSONDecodeError):
        return []
    names: list[str] = []
    for key in ("dependencies", "devDependencies"):
        deps = data.get(key)
        if isinstance(deps, dict):
            names.extend(deps.keys())
    return names


def build_fingerprint(other_files: list[Path], observed_top_level_imports: list[str]) -> Fingerprint:
    declared: list[str] = []
    for path in other_files:
        if path.name == "requirements.txt":
            declared.extend(_parse_requirements_txt(path))
        elif path.name == "pyproject.toml":
            declared.extend(_parse_pyproject_toml(path))
        elif path.name == "package.json":
            declared.extend(_parse_package_json(path))

    declared_norm = sorted({_normalize(n) for n in declared if n})
    observed_norm = sorted({_normalize(n) for n in observed_top_level_imports if n})

    libraries: dict[str, str] = {}
    for name in set(declared_norm) | set(observed_norm):
        key = name.replace("-", "_")
        if name in KNOWN_LIBRARIES:
            libraries[name] = KNOWN_LIBRARIES[name]
        elif key in KNOWN_LIBRARIES:
            libraries[name] = KNOWN_LIBRARIES[key]

    return Fingerprint(
        declared_dependencies=declared_norm,
        observed_imports=observed_norm,
        libraries=libraries,
    )
