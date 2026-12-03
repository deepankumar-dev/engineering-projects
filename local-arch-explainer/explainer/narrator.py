"""Feed a condensed architecture profile into a local Ollama model for narration.

The LLM never sees raw source code or the full profile JSON -- only a compact,
pre-digested summary built by static analysis. This keeps prompts small (good
for a 1.5B model on modest hardware) and keeps "understanding" fully
deterministic; the LLM's only job is turning facts into prose.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from explainer.profile_builder import ArchitectureProfile

DEFAULT_MODEL = "qwen2.5-coder:1.5b"

DEPTH_LEVELS = ("simple", "intermediate", "deep")

# Caps keep the prompt bounded on large projects -- a 1.5B model on modest
# hardware needs a small, focused context, not every file in a 300-file repo.
MAX_FILES_LISTED = 60
MAX_EDGES_LISTED = 80

SYSTEM_PROMPT = (
    "You are an assistant that explains a codebase's architecture based "
    "ONLY on the structured facts given to you. Never invent files, classes, "
    "libraries, or behavior that isn't in the facts. Be concise and concrete."
)

DEPTH_INSTRUCTIONS = {
    "simple": (
        "Explain this project in one short paragraph (4-6 sentences) for a "
        "non-technical person. Say what kind of project it is and what it "
        "roughly does, in plain language. Avoid jargon, file names, and "
        "library names."
    ),
    "intermediate": (
        "Explain this project for someone who codes but hasn't seen this "
        "repo before. Cover: the tech stack, the overall shape of the code "
        "(how files relate to each other), and the role of the 3-5 most "
        "important files. Use short paragraphs or bullet points. Aim for "
        "150-250 words."
    ),
    "deep": (
        "Write an in-depth architectural walkthrough for a developer about "
        "to work in this codebase. Cover: the tech stack and why it fits "
        "the project's shape; the layering implied by the dependency "
        "graph (what depends on what, and in which direction); the role of "
        "each significant file/module; the entry point(s) and how control "
        "flows from them; and any flagged role mismatches, explained as "
        "open questions rather than confirmed problems. Only describe the "
        "layering behavior you can see in the facts -- do not confidently "
        "name a canonical pattern (MVC, layered, etc.) unless the evidence "
        "clearly supports it, and hedge if it doesn't. Use headings and "
        "bullet points. Aim for 350-550 words."
    ),
}


@dataclass
class CondensedProfile:
    text: str


def _relativize(path_str: str, root: str) -> str:
    try:
        return str(Path(path_str).relative_to(root))
    except ValueError:
        return path_str


def _condense(profile: ArchitectureProfile) -> CondensedProfile:
    data = profile.as_dict()
    root = data["root"]
    lines: list[str] = []

    summary = data["summary"]
    lines.append(f"Project root: {data['root']}")
    lines.append(f"Language: {data['fingerprint']['language']}")
    lines.append(
        f"Source files: {summary['file_count']} "
        f"({summary['python_file_count']} Python, {summary['js_file_count']} JS/TS), "
        f"total lines: {summary['total_lines']}"
    )
    lines.append(f"Entry points: {', '.join(summary['entry_points']) or 'none detected'}")
    if summary["infra_files"]:
        lines.append(f"Infra/config files: {', '.join(summary['infra_files'])}")
    lines.append(f"Role counts: {summary['role_counts']}")

    fp = data["fingerprint"]
    if fp["libraries"]:
        lib_lines = [f"{name} ({category})" for name, category in sorted(fp["libraries"].items())]
        lines.append("Detected libraries: " + "; ".join(lib_lines))
    else:
        lines.append("Detected libraries: none recognized (stdlib-only or unrecognized deps)")

    lines.append("")
    lines.append("Files and roles (confirmed vs tentative):")
    for role in data["roles"]:
        flag = " [MISMATCH: path naming disagrees with code structure]" if role["mismatch"] else ""
        lines.append(f"- {role['path']}: role={role['role']} ({role['confidence']}){flag}")

    lines.append("")
    lines.append("Per-file structure (classes, functions, entry-point flag):")
    files = data["files"]
    for f in files[:MAX_FILES_LISTED]:
        rel = _relativize(f["path"], root)
        classes = ", ".join(c["name"] for c in f["classes"]) or "none"
        funcs = ", ".join(fn["name"] for fn in f["functions"][:8]) or "none"
        extra = " (+more)" if len(f["functions"]) > 8 else ""
        entry = " [ENTRY POINT]" if f["is_entry_point"] else ""
        lines.append(f"- {rel}{entry}: classes=[{classes}], functions=[{funcs}{extra}]")
    if len(files) > MAX_FILES_LISTED:
        lines.append(f"... and {len(files) - MAX_FILES_LISTED} more files (omitted for brevity)")

    lines.append("")
    lines.append("File dependency edges (importer -> imported):")
    graph_edges = data["dependency_graph"]["edges"]
    edge_lines = []
    for src, dsts in graph_edges.items():
        if dsts:
            rel_src = _relativize(src, root)
            rel_dsts = ", ".join(_relativize(d, root) for d in dsts)
            edge_lines.append(f"- {rel_src} -> {rel_dsts}")
    if edge_lines:
        lines.extend(edge_lines[:MAX_EDGES_LISTED])
        if len(edge_lines) > MAX_EDGES_LISTED:
            lines.append(f"... and {len(edge_lines) - MAX_EDGES_LISTED} more edges (omitted for brevity)")
    else:
        lines.append("(no internal file-to-file imports detected)")

    if data["mismatches"]:
        lines.append("")
        lines.append("Flagged role mismatches (path naming vs. structural/dependency signal):")
        for m in data["mismatches"]:
            lines.append(f"- {m['path']}: {'; '.join(m['notes'])}")

    return CondensedProfile(text="\n".join(lines))


def build_prompt(profile: ArchitectureProfile, depth: str) -> tuple[str, str]:
    if depth not in DEPTH_INSTRUCTIONS:
        raise ValueError(f"Unknown depth '{depth}', expected one of {DEPTH_LEVELS}")

    condensed = _condense(profile)
    user_prompt = (
        f"{DEPTH_INSTRUCTIONS[depth]}\n\n"
        "Here are the facts about the project, extracted by static analysis:\n\n"
        f"{condensed.text}"
    )
    return SYSTEM_PROMPT, user_prompt


def narrate(profile: ArchitectureProfile, depth: str, model: str = DEFAULT_MODEL, timeout: float = 120.0) -> str:
    """Generate a narrated explanation via a local Ollama model.

    Raises RuntimeError with a clear message if Ollama isn't reachable or the
    model isn't pulled -- callers (CLI) should catch this and degrade gracefully.
    """
    try:
        import ollama
    except ImportError as exc:
        raise RuntimeError(
            "The 'ollama' Python package isn't installed. Install it with "
            "'pip install ollama'."
        ) from exc

    system_prompt, user_prompt = build_prompt(profile, depth)

    try:
        response = ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            options={"temperature": 0.2},
        )
    except Exception as exc:
        raise RuntimeError(
            f"Failed to reach Ollama or run model '{model}'. Is 'ollama serve' "
            f"running and is the model pulled ('ollama pull {model}')? "
            f"Underlying error: {exc}"
        ) from exc

    return response["message"]["content"].strip()
