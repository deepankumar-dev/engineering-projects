"""Per-language sandbox configuration.

`compile_cmd` (optional) runs once per submission, writable mount, to produce
a binary at /submission/solution. `run_cmd` executes once per test case,
read-only mount, and must not recompile."""

LANGUAGES = {
    "python": {
        "label": "Python 3",
        "image": "python:3.11-slim",
        "filename": "solution.py",
        "compile_cmd": None,
        "run_cmd": ["python3", "/submission/solution.py"],
    },
    "cpp": {
        "label": "C++17",
        "image": "gcc:13",
        "filename": "solution.cpp",
        "compile_cmd": ["g++", "-O2", "-std=c++17", "-o", "/submission/solution", "/submission/solution.cpp"],
        "run_cmd": ["/submission/solution"],
    },
}

DEFAULT_LANGUAGE = "python"
COMPILE_TIMEOUT_SECONDS = 20
