"""assets/MANIFEST.json: every font and voice file the project relies on, with its SHA-256 and license.

Why: fonts and voice models are binary files nobody reviews. Recording their hash means a swapped or
corrupted file is noticed, and recording the license file means no asset arrives without one.

The manifest only records what you give it. `assets add` hashes a file you already placed under assets/;
nothing here downloads anything.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from reelfactory.media import sha256_file
from reelfactory.style import PROJECT_ROOT

MANIFEST_PATH = PROJECT_ROOT / "assets" / "MANIFEST.json"
# Files of these kinds under assets/ MUST be listed (an unlisted binary has no recorded hash or license).
TRACKED_SUFFIXES = (".ttf", ".otf", ".onnx")


class AssetEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1)  # relative to the project root, forward slashes
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    license_file: str = (
        ""  # relative path of the license text kept next to the asset ("" only if `license_note`)
    )
    license_note: str = (
        ""  # a license string, for assets whose license lives at a URL (e.g. a voice model card)
    )
    source: str = Field(min_length=1)  # where it came from (URL or a plain description)
    added: str = ""
    # False for large files that are not committed (voices): absent is fine, present must match.
    required: bool = True


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assets: list[AssetEntry] = Field(default_factory=list)


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    return Manifest.model_validate_json(path.read_text(encoding="utf-8"))


def check_manifest(root: Path = PROJECT_ROOT, manifest_path: Path | None = None) -> list[str]:
    """Problems found (empty list = every listed file matches and every tracked file is listed)."""
    manifest = load_manifest(manifest_path or root / "assets" / "MANIFEST.json")
    problems: list[str] = []
    listed = {e.path for e in manifest.assets}
    for entry in manifest.assets:
        file = root / entry.path
        if not file.is_file():
            if entry.required:
                problems.append(f"{entry.path}: listed in the manifest but missing")
            continue
        if sha256_file(file) != entry.sha256:
            problems.append(f"{entry.path}: SHA-256 does not match the manifest (file changed or corrupted)")
        if not entry.license_file and not entry.license_note:
            problems.append(f"{entry.path}: no license recorded (license_file or license_note)")
        if entry.license_file and not (root / entry.license_file).is_file():
            problems.append(f"{entry.path}: license file {entry.license_file} is missing")
    assets_dir = root / "assets"
    if assets_dir.is_dir():
        for file in sorted(assets_dir.rglob("*")):
            rel = file.relative_to(root).as_posix()
            if file.is_file() and file.suffix.lower() in TRACKED_SUFFIXES and rel not in listed:
                problems.append(f"{rel}: not in the manifest (no recorded hash or license); use `assets add`")
    return problems


def add_entry(
    file: Path,
    *,
    source: str,
    license_file: str = "",
    license_note: str = "",
    required: bool = True,
    root: Path = PROJECT_ROOT,
    manifest_path: Path | None = None,
) -> AssetEntry:
    """Hash a file that already sits under assets/ and record it (replacing any older entry for it)."""
    rel = file.resolve().relative_to(root.resolve()).as_posix()
    if not (root / rel).is_file():
        raise FileNotFoundError(rel)
    if not (license_file or license_note):
        raise ValueError("give --license-file (a license text next to the asset) or --license-note")
    if license_file and not (root / license_file).is_file():
        raise FileNotFoundError(f"license file {license_file}")
    path = manifest_path or root / "assets" / "MANIFEST.json"
    manifest = load_manifest(path) if path.is_file() else Manifest()
    entry = AssetEntry(
        path=rel,
        sha256=sha256_file(root / rel),
        license_file=license_file,
        license_note=license_note,
        source=source,
        added=date.today().isoformat(),
        required=required,
    )
    kept = [e for e in manifest.assets if e.path != rel]
    manifest = Manifest(assets=sorted([*kept, entry], key=lambda e: e.path))
    path.write_text(json.dumps(manifest.model_dump(), indent=2) + "\n", encoding="utf-8", newline="\n")
    return entry
