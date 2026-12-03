# Code Plagiarism Detector (AST-based)

A command-line tool that detects **structural** plagiarism between Python
source files by comparing their Abstract Syntax Trees (ASTs) — not their raw
text. It catches renamed variables, reformatted whitespace, added comments,
and locally reordered statements, all of which defeat a plain text diff.

```
$ python detect.py --dir demo/
========================================================================
AST-BASED CODE SIMILARITY REPORT
========================================================================
File A                       File B                       Similarity  Flag
------------------------------------------------------------------------
solution_a.py                solution_b.py                    100.0%  LIKELY PLAGIARISM
solution_a.py                solution_c.py                     98.2%  LIKELY PLAGIARISM
solution_b.py                solution_c.py                     98.2%  LIKELY PLAGIARISM
solution_a.py                solution_f.py                     63.9%
...
solution_a.py                solution_e.py                     26.2%
------------------------------------------------------------------------
Threshold: 80%  |  Pairs flagged: 3 / 15
```

## Why AST-based detection beats text diffing

A plain text/line diff (or a naive string-similarity score) is easily fooled
by superficial edits that don't change what a program actually *does*:

| Trick                                   | Fools text diff? | Fools AST diff? |
|------------------------------------------|:---:|:---:|
| Rename variables (`x` → `total_sum`)      | Yes | No |
| Reformat whitespace / line breaks         | Yes | No |
| Add/remove comments                       | Yes | No |
| Reorder independent statements            | Mostly | No (largely) |
| Change literal values (`5` → `10`)        | Yes | No |

Because we parse each file into a Python `ast.AST` and then **normalize** it
(strip identifier names and literal values down to generic placeholder
tokens, keep everything else — control flow, operators, node types), two
files that are logically identical but textually very different collapse to
the *same normalized structure* and are correctly flagged as similar. This is
exactly what a plagiarism detector needs, since copying code and doing a
find-and-replace on variable names is the single most common way students (or
anyone) tries to disguise a copy.

## How the algorithm works

1. **Parse.** Each `.py` file is parsed with the standard library `ast`
   module into a full syntax tree. Comments and formatting never make it into
   the AST in the first place, so they're already ignored for free.

2. **Normalize.** A custom `ast.NodeVisitor` (`Normalizer` in `detect.py`)
   walks the tree and emits a flat list of string tokens:
   - Structural nodes (`For`, `If`, `While`, `FunctionDef`, `BinOp`, `Compare`,
     `Add`, `Mod`, `Return`, ...) are emitted **as their class name** — this
     is the "shape" of the program and is exactly what we want to compare.
   - `Name` nodes (variable/function references), function argument names,
     attribute names, and function/class names are replaced with a generic
     `NAME` / `ARG` token, so renaming identifiers doesn't change the token
     stream at all.
   - `Constant` nodes (numbers, strings, `True`/`False`/`None`) are replaced
     with a generic `LIT` token, so changing literal values doesn't matter
     either.

3. **Compare.** Every pair of files' normalized token sequences is compared
   with `difflib.SequenceMatcher(...).ratio()`. This is an LCS-family
   (longest-common-subsequence-based) matching-blocks algorithm: it finds the
   sum of all matching contiguous runs of tokens between the two sequences,
   which makes it tolerant of statements being locally reordered or of one
   file having a few extra/missing lines, while still being sensitive to
   overall structural similarity. The result is a similarity ratio in
   `[0.0, 1.0]`.

   This approach was chosen over full tree-edit-distance (e.g. Zhang-Shasha)
   because it is simple to implement correctly and reason about, runs in
   roughly linear-ish practical time for small/medium files via Python's
   highly optimized `difflib`, and — critically — normalized-token-sequence
   similarity is a well-established, effective technique used by real
   plagiarism detectors (e.g. MOSS-style tools rely on similar
   tokenize-then-match ideas). A single, correctly implemented approach was
   preferred over half-implementing several different similarity metrics.

4. **Report.** All pairs are ranked by similarity (highest first) and any
   pair at or above `--threshold` (default `0.80`) is flagged as
   `LIKELY PLAGIARISM`.

## Setup

Requires Python 3.8+. **No external dependencies** — the entire tool is
built on the standard library (`ast`, `difflib`, `argparse`, `pathlib`,
`itertools`). See `requirements.txt`.

```bash
# nothing to install
python detect.py --help
```

## CLI usage

```bash
python detect.py --dir submissions/
python detect.py --dir submissions/ --threshold 0.75
```

- `--dir` (required): directory containing the `.py` files to compare
  (non-recursive; only top-level `*.py` files are scanned).
- `--threshold` (optional, default `0.80`): similarity ratio (0.0–1.0) at or
  above which a pair is flagged as `LIKELY PLAGIARISM`.

Files that fail to parse (syntax errors) are skipped with a warning and
excluded from comparison.

## Demo: proving it works

The `demo/` folder contains six independent solutions to the same simple
problem — "is a number prime?":

| File               | Description |
|--------------------|--------------|
| `solution_a.py`     | Original trial-division implementation. |
| `solution_b.py`     | **Plagiarized from A**: variables renamed (`n`→`number`, `i`→`divisor`), comments added. Textually different, structurally identical. |
| `solution_c.py`     | **Plagiarized from A**: further renamed (`determine_if_prime`, `candidate_value`, `possible_factor`), a module docstring added, blank lines inserted throughout. This is the **key demo case**: it looks nothing like A or B in a text diff, but the AST normalizer reduces it to (almost) the same token stream. |
| `solution_d.py`     | Genuinely independent: trial division up to `math.isqrt(n)` with a `while` loop, an even/odd short-circuit, and a list-comprehension helper. |
| `solution_e.py`     | Genuinely independent: Sieve of Eratosthenes wrapped in a class. |
| `solution_f.py`     | Genuinely independent: recursive primality check. |

Run the detector:

```bash
python detect.py --dir demo/
```

Expected (actual, captured output — see below) result: `solution_a.py`,
`solution_b.py`, and `solution_c.py` are all flagged as
`LIKELY PLAGIARISM` against each other (98–100% similarity), while every pair
involving `solution_d.py`, `solution_e.py`, or `solution_f.py` scores well
below the default 80% threshold and is **not** flagged, correctly reflecting
that they are independent implementations.

### Actual output

```
========================================================================
AST-BASED CODE SIMILARITY REPORT
========================================================================
File A                       File B                       Similarity  Flag
------------------------------------------------------------------------
solution_a.py                solution_b.py                    100.0%  LIKELY PLAGIARISM
solution_a.py                solution_c.py                     98.2%  LIKELY PLAGIARISM
solution_b.py                solution_c.py                     98.2%  LIKELY PLAGIARISM
solution_a.py                solution_f.py                     63.9%
solution_b.py                solution_f.py                     63.9%
solution_c.py                solution_f.py                     62.8%
solution_d.py                solution_f.py                     55.6%
solution_a.py                solution_d.py                     52.8%
solution_b.py                solution_d.py                     52.8%
solution_c.py                solution_d.py                     52.1%
solution_d.py                solution_e.py                     52.0%
solution_e.py                solution_f.py                     45.5%
solution_a.py                solution_e.py                     26.2%
solution_b.py                solution_e.py                     26.2%
solution_c.py                solution_e.py                     25.9%
------------------------------------------------------------------------
Threshold: 80%  |  Pairs flagged: 3 / 15

Flagged pairs (likely plagiarism):
  - solution_a.py  <->  solution_b.py   (100.0% similar)
  - solution_a.py  <->  solution_c.py   (98.2% similar)
  - solution_b.py  <->  solution_c.py   (98.2% similar)
```

Note that a plain `diff solution_a.py solution_c.py` would report almost
every line as changed (different function name, different variable names, a
docstring, extra blank lines) — a text-similarity tool would likely score
this pair low. The AST-based approach correctly sees through the disguise.

## Project structure

```
code-plagiarism-detector/
├── detect.py           # CLI tool: parse, normalize, compare, report
├── requirements.txt    # stdlib-only, documented
├── README.md
└── demo/
    ├── solution_a.py    # original
    ├── solution_b.py    # plagiarized copy (renamed vars + comments)
    ├── solution_c.py    # plagiarized copy (heavier rename/reformat — key demo case)
    ├── solution_d.py    # independent (sqrt + while loop)
    ├── solution_e.py    # independent (sieve of Eratosthenes)
    └── solution_f.py    # independent (recursion)
```

## Scope & limitations

- Supports Python-to-Python comparison only (uses Python's own `ast` module).
  Extending to other languages would require a language-specific parser per
  language, which is out of scope for this MVP.
- Scans a single directory non-recursively; point `--dir` at the folder
  containing the submissions to compare.
- Whole-file similarity only — it does not (yet) localize *which* function or
  line pair is most similar within a larger file. For an MVP focused on
  flagging suspicious submission pairs, whole-file structural similarity is
  sufficient and keeps the implementation simple and correct.
