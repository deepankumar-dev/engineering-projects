# Local Architecture Explainer

Point it at a Python and/or JavaScript/TypeScript project folder and get a
layered explanation of what the code is and how it's put together — tech
stack, dependency structure, and a role for every file — entirely offline.
No API keys, no cloud calls.

## Why

Revisiting an old project months later, it's hard to quickly recall what
stack it used, how the code is organized, and why. This scans the codebase
with deterministic static analysis and only uses a local LLM to turn the
resulting facts into prose.

## Requirements

- Python 3.10+
- [Ollama](https://ollama.com) running locally with `qwen2.5-coder:1.5b` pulled:
  ```
  ollama pull qwen2.5-coder:1.5b
  ```
- `pip install -r requirements.txt`, or `pip install -e .` to also get the
  `explain` console command (see below)

## Usage

```
python explain.py /path/to/project --depth simple|intermediate|deep
```

Or, after `pip install -e .`:

```
explain /path/to/project --depth simple|intermediate|deep
```

Options:

- `--depth` — explanation depth (default: `intermediate`)
- `--model` — Ollama model to use (default: `qwen2.5-coder:1.5b`)
- `--no-narration` — skip the LLM step, print only the structured summary
- `--json` — print the full architecture profile as JSON
- `--export FILE.md` — write the narrated explanation to a Markdown file

## How it works

```
scanner.py        walk the folder, filter out venv/node_modules/.git/__pycache__/etc.
fingerprint.py     detect stack from requirements.txt/pyproject.toml/package.json + imports
ast_analyzer.py     parse each .py file with stdlib ast: classes, functions, imports, entry points
js_analyzer.py       parse each .js/.jsx/.ts/.tsx file with regex + brace-balancing (no stdlib parser for JS)
graph_builder.py    resolve imports into a file-to-file dependency graph
role_classifier.py  tag each file's architectural role, tiered by signal confidence
profile_builder.py  aggregate everything into one structured JSON profile
narrator.py         condense the profile and narrate it via a local Ollama model
cli.py               entry point
```

### Python vs. JavaScript/TypeScript analysis

Python files are parsed with the stdlib `ast` module, which gives exact,
syntax-level facts. JS/TS files have no equivalent in the standard library,
and pulling in a full JS toolchain would break the "no runtime deps beyond
Ollama" premise, so `js_analyzer.py` uses regex + brace-balancing instead:
classes are found by matching `class X extends Y {` and walking forward to
the matching `}`; methods and top-level functions come from regex over that
span; imports cover ES `import`/`export ... from`, side-effect imports, and
CommonJS `require(...)`. This means JS/TS facts are heuristic where Python's
are exact — expect more tier-1/tier-2 disagreement (surfaced as flagged
mismatches, same as Python) on unusual code shapes. Since Express/Koa routes
are registered via method calls (`app.get(...)`) rather than decorators,
`js_analyzer.py` treats that call pattern as its own tier-2 signal, the JS
equivalent of a Python `@app.route` decorator. The same gap exists on the
Python side for Flask Blueprints registered via `bp.add_url_rule(...)`
instead of `@bp.route(...)`; `ast_analyzer.py` catches that call pattern too.

### TypeScript path aliases

`graph_builder.py` resolves relative imports (`./foo`, `../bar/baz`) by
walking the filesystem directly, but alias imports (`@/utils/db`) need
`tsconfig.json`/`jsconfig.json`'s `compilerOptions.baseUrl` and `paths` to
mean anything. `ts_config.py` parses that config (tolerating the comments
and trailing commas real tsconfig files have, which plain `json.loads`
rejects) and `graph_builder.py` matches both wildcard (`"@/*": ["src/*"]`)
and exact (`"@utils": ["src/utils/index.ts"]`) alias patterns against it.
Without a resolvable tsconfig, alias imports are simply left unresolved in
the graph rather than guessed at.

### Infra/config files

Dockerfile, `docker-compose.yml`/`.yaml`, `.env*`, `Makefile`, and `Procfile`
are recognized by exact filename and always reported as `config`,
`confirmed` -- they're not source code, so they skip the tiered signal
system entirely (there's nothing to parse, and the filename itself is
already unambiguous). They show up in the summary's `infra_files` and in
the roles table alongside every source file.

### Role classification

Each file gets a role (`entry_point`, `route`, `model`, `service`, `config`,
`test`, `utility`, `unknown`) from three tiers of signal:

1. **Path/naming** (weak) — folder and filename patterns. Tentative only.
2. **AST structure** (strong) — base classes, decorators, function shape.
3. **Dependency direction** (strongest) — who imports whom.

A role is only marked `confirmed` when a tier-2 or tier-3 signal backs it;
tier-1 alone stays `tentative`. When tiers disagree (e.g. a file under
`utils/` that structurally looks like a route), it's surfaced as a flagged
mismatch in the report rather than silently resolved.

## Python tutor mode

A from-scratch, offline Python curriculum -- 13 fundamentals lessons through
12 data-structures-and-algorithms lessons covering the patterns LeetCode
problems actually test (two pointers, hashing, sliding window, recursion,
binary search, linked lists, trees, graphs, heaps, dynamic programming).
No project path needed.

Lesson content itself is hand-authored, not LLM-generated -- see
[Design decisions](#design-decisions) below for why. The local model's only
job is giving feedback on your exercise answers, grounded in that lesson's
own text.

```
explain --list-topics                    # see every lesson id, grouped by track
explain --export-curriculum ./lessons     # write every lesson as a Markdown file you can read anytime
explain --learn                            # walk the whole curriculum interactively, in order
explain --learn two-pointers               # run just one lesson interactively
```

Each interactive lesson shows the explanation and an example, asks you to
solve a small exercise, and gives feedback from the local model. Type
`skip` to move on without answering.

### Suggested pace: fundamentals to LeetCode-ready in about a month

| Week | Focus | Lessons |
|---|---|---|
| 1 | Core syntax | variables → error-handling (10 lessons, ~1-2/day) |
| 2 | Rest of fundamentals + Big O + easy patterns | modules, comprehensions, args-kwargs, big-o, two-pointers, hashing |
| 3 | Core patterns | sliding-window, stacks-queues, recursion, binary-search, linked-lists |
| 4 | Trees, graphs, and beyond | trees, graphs, heaps, dynamic-programming, then start solving actual LeetCode "Easy"/"Medium" problems, revisiting lessons as needed |

This is a starting pace, not a fixed schedule -- some lessons (recursion,
dynamic programming) are worth spending two or three days on. The real
learning happens once you start applying each pattern to real LeetCode
problems, not just finishing the lesson list.

### Design decisions

**How mismatches are displayed.** Hybrid, not either/or: each file row in the
role table gets an inline `[MISMATCH]` tag so it's visible in context
(`cli.py:_print_summary`), and a separate "Flagged mismatches" section at the
end lists every one with the reason, so they're also scannable as a group
(`profile_builder.py` exposes them as `mismatches` in the JSON profile too).
An inline-only flag gets lost in a long file list; a separate-section-only
view loses the "where" at a glance. Both together cost nothing extra since
the data already carries a boolean + notes per file.

**Whether "deep" names a pattern.** No confident naming by default. The deep
prompt (`narrator.py:DEPTH_INSTRUCTIONS["deep"]`) is explicitly told to
describe the layering it can see in the dependency graph and file roles, and
to only name a canonical pattern (MVC, layered, etc.) when the evidence
clearly supports it — hedging otherwise. A 1.5B model narrating from a
partial static analysis is exactly the situation where a wrong confident
label (calling a script-style project "MVC" because it happens to have a
`models/` folder) is worse than no label. Layering behavior is always true;
a pattern name is a claim that can be wrong.

## Testing

```
pip install -r requirements-dev.txt
pytest                    # everything, including live-Ollama tests if available
pytest -m "not integration"   # skip the live-Ollama end-to-end tests (fast)
```

`test_narrator_integration.py` calls a running Ollama instance for real and
is auto-skipped (not failed) if it isn't reachable or `qwen2.5-coder:1.5b`
isn't pulled. Every other test is pure static analysis and needs neither
Ollama nor network access.

## Scope (v1)

Python and JavaScript/TypeScript, one-shot scans, no refactoring suggestions, CLI only.
