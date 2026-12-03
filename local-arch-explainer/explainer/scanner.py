"""Walk a project directory and list Python source files, filtering out noise."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

NOISE_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", ".tox", ".venv", "venv", "env", ".env", "node_modules",
    "build", "dist", ".idea", ".vscode", "site-packages", "egg-info",
}

NOISE_SUFFIXES = (".egg-info",)

JS_SUFFIXES = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")

# Infra/deployment/config files: not source code, not parsed, but a strong,
# unambiguous "this is a config file" signal in their own right -- an exact
# filename match, not a path-convention guess. Surfaced as their own
# category rather than pushed through the tiered role classifier, which
# assumes files it can parse.
INFRA_FILENAMES = {
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
    "Makefile", "Procfile",
}
INFRA_PREFIXES = (".env",)


@dataclass(frozen=True)
class ScanResult:
    root: Path
    python_files: list[Path]
    js_files: list[Path]
    infra_files: list[Path]  # Dockerfile, docker-compose.yml, .env*, Makefile, etc.
    other_files: list[Path]  # requirements.txt, package.json, etc., relevant for fingerprinting


def _is_noise_dir(dirname: str) -> bool:
    if dirname in NOISE_DIRS:
        return True
    return any(dirname.endswith(suffix) for suffix in NOISE_SUFFIXES)


def _is_infra_file(name: str) -> bool:
    if name in INFRA_FILENAMES:
        return True
    return name.startswith(INFRA_PREFIXES)


def scan(root: str | Path) -> ScanResult:
    root = Path(root).resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    python_files: list[Path] = []
    js_files: list[Path] = []
    infra_files: list[Path] = []
    other_files: list[Path] = []
    interesting_names = {
        "requirements.txt", "pyproject.toml", "setup.py", "setup.cfg", "Pipfile",
        "package.json", "tsconfig.json", "jsconfig.json",
    }

    for dirpath, dirnames, filenames in _walk(root):
        dirnames[:] = [d for d in dirnames if not _is_noise_dir(d)]
        for name in filenames:
            path = Path(dirpath) / name
            if name.endswith(".py"):
                python_files.append(path)
            elif name.endswith(JS_SUFFIXES) and not name.endswith(".d.ts"):
                js_files.append(path)
            elif _is_infra_file(name):
                infra_files.append(path)
            elif name in interesting_names:
                other_files.append(path)

    python_files.sort()
    js_files.sort()
    infra_files.sort()
    other_files.sort()
    return ScanResult(
        root=root,
        python_files=python_files,
        js_files=js_files,
        infra_files=infra_files,
        other_files=other_files,
    )


def _walk(root: Path):
    import os
    yield from os.walk(root)
