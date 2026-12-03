#!/usr/bin/env python3
"""
detect.py - AST-based code plagiarism / similarity detector for Python source files.

Approach
--------
1. Parse each submitted .py file into a Python AST (via the standard `ast` module).
2. Normalize the AST into a flat token sequence:
   - Structural node types (For, If, While, FunctionDef, BinOp, Compare, ...) are kept
     as-is, since they represent the *shape* of the program.
   - Identifiers (variable names, function names, argument names) are replaced with a
     generic placeholder token ("NAME"), so renaming variables does not change the
     token stream.
   - Literal constants (numbers, strings, booleans, None) are replaced with a generic
     placeholder token ("LIT"), so changing a literal value does not change the token
     stream.
   - Comments and formatting/whitespace never enter the AST in the first place, so they
     are automatically ignored.
3. Compare the normalized token sequences for every pair of files using
   difflib.SequenceMatcher, which computes a similarity ratio based on the longest
   matching contiguous blocks (a well-known LCS-family algorithm). This is robust to
   locally reordered statements because the matcher finds multiple matching blocks
   rather than requiring one single contiguous match, while still being sensitive to
   the overall structural ordering of the program.
4. Report all pairs ranked by similarity, flagging any pair at or above a configurable
   threshold as "likely plagiarism".

Why AST-based detection beats plain text diffing
--------------------------------------------------
Plain text/line diffing (e.g. `diff` or naive string similarity) is fooled by:
  - Renaming variables (`x` -> `total_sum`)
  - Reformatting (whitespace, line breaks, blank lines)
  - Adding/removing comments
  - Reordering independent statements or function definitions
All of these change the *text* substantially while leaving the *logic* identical.
Because we parse to an AST and normalize away names/literals, two files that are
logically/structurally identical but textually very different will still produce
(near-)identical normalized token sequences, and will therefore be correctly flagged
as similar -- which is exactly what a plagiarism detector needs to catch.

Usage
-----
    python detect.py --dir demo/
    python detect.py --dir submissions/ --threshold 0.75
    python detect.py --dir submissions/ --ngram 5      (n-gram size only affects nothing
                                                          here; kept simple/LCS-based)

Zero external dependencies: only the Python standard library (`ast`, `difflib`,
`argparse`, `pathlib`, `itertools`) is used.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import itertools
import sys
from pathlib import Path
from typing import List, Tuple


# ---------------------------------------------------------------------------
# AST normalization
# ---------------------------------------------------------------------------

class Normalizer(ast.NodeVisitor):
    """
    Walks a Python AST and emits a flat list of normalized string tokens
    representing the *structure* of the program, discarding identifier names
    and literal values.
    """

    def __init__(self) -> None:
        self.tokens: List[str] = []

    def generic_visit(self, node: ast.AST) -> None:
        # Emit the node's class name (e.g. "For", "If", "BinOp", "Add", ...).
        # This captures control flow, operators, and overall shape.
        self.tokens.append(type(node).__name__)
        super().generic_visit(node)

    # --- Identifiers: normalize to a generic placeholder -------------------

    def visit_Name(self, node: ast.Name) -> None:
        self.tokens.append("NAME")
        # Do not descend further (a Name node has no interesting children).

    def visit_arg(self, node: ast.arg) -> None:
        self.tokens.append("ARG")
        # Skip the argument's own name; still visit annotation if present.
        if node.annotation is not None:
            self.visit(node.annotation)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.tokens.append("FunctionDef")
        # Skip node.name (the function's identifier) on purpose.
        for decorator in node.decorator_list:
            self.visit(decorator)
        self.visit(node.args)
        for stmt in node.body:
            self.visit(stmt)
        if node.returns is not None:
            self.visit(node.returns)

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.tokens.append("ClassDef")
        # Skip node.name on purpose.
        for base in node.bases:
            self.visit(base)
        for stmt in node.body:
            self.visit(stmt)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.tokens.append("Attribute")
        # Skip node.attr (the attribute name); still visit the value expr.
        self.visit(node.value)

    # --- Literals: normalize to a generic placeholder -----------------------

    def visit_Constant(self, node: ast.Constant) -> None:
        # None/True/False are Constant nodes too; treat all as generic literals.
        self.tokens.append("LIT")

    # --- Imports: names don't affect logic structure, so drop identifiers --

    def visit_Import(self, node: ast.Import) -> None:
        self.tokens.append("Import")

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.tokens.append("ImportFrom")


def normalize_source(source: str) -> List[str]:
    """Parse Python source and return its normalized structural token stream."""
    tree = ast.parse(source)
    normalizer = Normalizer()
    normalizer.visit(tree)
    return normalizer.tokens


# ---------------------------------------------------------------------------
# Similarity computation
# ---------------------------------------------------------------------------

def similarity_ratio(tokens_a: List[str], tokens_b: List[str]) -> float:
    """
    Compute a similarity ratio in [0.0, 1.0] between two normalized token
    sequences using difflib.SequenceMatcher (an LCS/matching-blocks based
    algorithm). This tolerates locally reordered/added statements because it
    finds the sum of all matching contiguous blocks, not just one.
    """
    matcher = difflib.SequenceMatcher(a=tokens_a, b=tokens_b, autojunk=False)
    return matcher.ratio()


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def collect_python_files(directory: Path) -> List[Path]:
    return sorted(p for p in directory.glob("*.py") if p.is_file())


def build_report(directory: Path, threshold: float) -> Tuple[List[Tuple[str, str, float]], List[str]]:
    files = collect_python_files(directory)
    token_streams = {}
    errors = []

    for f in files:
        try:
            source = f.read_text(encoding="utf-8")
            token_streams[f.name] = normalize_source(source)
        except (SyntaxError, UnicodeDecodeError) as exc:
            errors.append(f"Skipping {f.name}: could not parse ({exc})")

    names = sorted(token_streams.keys())
    results = []
    for name_a, name_b in itertools.combinations(names, 2):
        score = similarity_ratio(token_streams[name_a], token_streams[name_b])
        results.append((name_a, name_b, score))

    results.sort(key=lambda r: r[2], reverse=True)
    return results, errors


def print_report(results: List[Tuple[str, str, float]], errors: List[str], threshold: float) -> None:
    print("=" * 72)
    print("AST-BASED CODE SIMILARITY REPORT")
    print("=" * 72)

    for err in errors:
        print(f"[WARN] {err}")
    if errors:
        print("-" * 72)

    if not results:
        print("Not enough parseable .py files to compare (need at least 2).")
        return

    print(f"{'File A':<28} {'File B':<28} {'Similarity':>10}  Flag")
    print("-" * 72)
    for name_a, name_b, score in results:
        pct = score * 100
        flag = "LIKELY PLAGIARISM" if score >= threshold else ""
        print(f"{name_a:<28} {name_b:<28} {pct:>9.1f}%  {flag}")

    print("-" * 72)
    flagged = [r for r in results if r[2] >= threshold]
    print(f"Threshold: {threshold * 100:.0f}%  |  Pairs flagged: {len(flagged)} / {len(results)}")
    if flagged:
        print("\nFlagged pairs (likely plagiarism):")
        for name_a, name_b, score in flagged:
            print(f"  - {name_a}  <->  {name_b}   ({score * 100:.1f}% similar)")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Detect structural (AST-based) code similarity/plagiarism between Python files."
    )
    parser.add_argument(
        "--dir",
        required=True,
        type=str,
        help="Directory containing .py files to compare (non-recursive).",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.80,
        help="Similarity ratio (0.0-1.0) at or above which a pair is flagged as likely plagiarism. Default: 0.80",
    )
    args = parser.parse_args()

    directory = Path(args.dir)
    if not directory.is_dir():
        print(f"Error: '{directory}' is not a directory.", file=sys.stderr)
        sys.exit(1)

    results, errors = build_report(directory, args.threshold)
    print_report(results, errors, args.threshold)


if __name__ == "__main__":
    main()
