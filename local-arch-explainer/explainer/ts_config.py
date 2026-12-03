"""Parse tsconfig.json / jsconfig.json for `compilerOptions.baseUrl` and
`compilerOptions.paths`, so graph_builder can resolve alias imports like
`@/utils/db` the same way a TypeScript project resolves them at build time.

tsconfig.json is JSONC (comments + trailing commas allowed), which the
stdlib `json` module rejects, so this strips both before parsing. A
malformed or unreadable config yields no aliases rather than raising --
alias resolution is a nice-to-have on top of relative-import resolution,
never a requirement for a successful scan.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

_LINE_COMMENT_RE = re.compile(r"//[^\n]*")
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")


@dataclass
class TsConfig:
    base_dir: Path
    paths: dict[str, list[str]] = field(default_factory=dict)


def _strip_jsonc(text: str) -> str:
    text = _BLOCK_COMMENT_RE.sub("", text)
    text = _LINE_COMMENT_RE.sub("", text)
    text = _TRAILING_COMMA_RE.sub(r"\1", text)
    return text


def parse_tsconfig(path: Path) -> TsConfig | None:
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
        data = json.loads(_strip_jsonc(raw))
    except (OSError, json.JSONDecodeError):
        return None

    options = data.get("compilerOptions")
    if not isinstance(options, dict):
        return None

    paths = options.get("paths")
    if not isinstance(paths, dict) or not paths:
        return None

    base_url = options.get("baseUrl", ".")
    if not isinstance(base_url, str):
        base_url = "."
    base_dir = (path.parent / base_url).resolve()

    clean_paths: dict[str, list[str]] = {}
    for alias, targets in paths.items():
        if isinstance(targets, list):
            clean_paths[alias] = [t for t in targets if isinstance(t, str)]
    return TsConfig(base_dir=base_dir, paths=clean_paths)


def find_tsconfig(other_files: list[Path]) -> TsConfig | None:
    """First usable tsconfig.json/jsconfig.json among the scanned "other"
    files, tsconfig.json preferred if both are present."""
    by_name = {p.name: p for p in other_files if p.name in ("tsconfig.json", "jsconfig.json")}
    for name in ("tsconfig.json", "jsconfig.json"):
        if name in by_name:
            config = parse_tsconfig(by_name[name])
            if config is not None:
                return config
    return None
