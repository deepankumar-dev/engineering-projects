"""Sandboxed grading core: runs submitted code against a problem's test cases
inside isolated Docker containers (no network, memory-capped, pids-capped).

Docker on this host is a snap-confined daemon that can only bind-mount paths
under $HOME, so submitted code is staged there before each run.

Compiled languages are compiled once per submission (writable mount), then
the resulting binary is executed once per test case (read-only mount) -
recompiling per test case wastes most of the time budget on the compiler.
"""
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from languages import COMPILE_TIMEOUT_SECONDS, DEFAULT_LANGUAGE, LANGUAGES

STAGING_ROOT = Path.home() / ".codejudge" / "runs"


def docker_available() -> bool:
    return shutil.which("docker") is not None


def _compile(container_name, staging_dir, language):
    cmd = [
        "docker", "run",
        "--name", container_name,
        "--network", "none",
        "--memory", "512m",
        "--cpus", "1.0",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=256m",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--user", "1000:1000",
        "-v", f"{staging_dir}:/submission:rw",
        language["image"],
        *language["compile_cmd"],
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=COMPILE_TIMEOUT_SECONDS)
        timed_out = False
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", container_name], capture_output=True)
        result = None
        timed_out = True
    subprocess.run(["docker", "rm", "-f", container_name], capture_output=True)

    if timed_out:
        return {"success": False, "stderr": "compilation timed out"}
    if result.returncode != 0:
        return {"success": False, "stderr": result.stderr.strip()[:2000]}
    return {"success": True, "stderr": ""}


def _run_one(container_name, staging_dir, language, memory_limit, stdin_data, timeout_seconds):
    cmd = [
        "docker", "run",
        "-i",
        "--name", container_name,
        "--network", "none",
        "--memory", memory_limit,
        "--cpus", "0.5",
        "--pids-limit", "64",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--user", "1000:1000",
        "-v", f"{staging_dir}:/submission:ro",
        language["image"],
        *language["run_cmd"],
    ]
    try:
        result = subprocess.run(
            cmd,
            input=stdin_data,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
        timed_out = False
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", container_name], capture_output=True)
        result = None
        timed_out = True

    inspect = subprocess.run(
        ["docker", "inspect", container_name,
         "--format", "{{.State.ExitCode}} {{.State.OOMKilled}}"],
        capture_output=True, text=True,
    )
    subprocess.run(["docker", "rm", "-f", container_name], capture_output=True)

    exit_code, oom_killed = None, False
    if inspect.returncode == 0 and inspect.stdout.strip():
        parts = inspect.stdout.strip().split()
        exit_code = int(parts[0])
        oom_killed = parts[1] == "true"

    return {
        "timed_out": timed_out,
        "exit_code": exit_code,
        "oom_killed": oom_killed,
        "stdout": result.stdout if result else "",
        "stderr": result.stderr if result else "",
    }


def cleanup_stale_containers():
    """Remove leftover judge-* containers; a buildup of stopped containers
    measurably slows down every subsequent `docker run` (seen: ~1s -> ~15s)."""
    if not docker_available():
        return
    listed = subprocess.run(
        ["docker", "ps", "-a", "-q", "--filter", "name=judge-"],
        capture_output=True, text=True,
    )
    ids = listed.stdout.split()
    if ids:
        subprocess.run(["docker", "rm", "-f", *ids], capture_output=True)


def judge_submission(code: str, problem: dict, language_id: str = DEFAULT_LANGUAGE) -> dict:
    """Run `code` against every test case in `problem` and return a verdict report."""
    if language_id not in LANGUAGES:
        raise ValueError(f"unknown language '{language_id}'")
    language = LANGUAGES[language_id]

    if not docker_available():
        return {
            "passed": 0,
            "total": len(problem["test_cases"]),
            "overall": "FAIL",
            "results": [{
                "test_case": None,
                "verdict": "SANDBOX_UNAVAILABLE",
                "elapsed_seconds": 0,
                "exit_code": None,
                "expected": "",
                "actual": "",
                "stderr": "Docker is not installed or not on PATH; the judge cannot run submissions.",
            }],
        }

    run_id = uuid.uuid4().hex[:8]
    staging_dir = STAGING_ROOT / run_id
    staging_dir.mkdir(parents=True, exist_ok=True)
    (staging_dir / language["filename"]).write_text(code)

    results = []
    passed = 0
    total = len(problem["test_cases"])
    try:
        if language["compile_cmd"]:
            compile_outcome = _compile(f"judge-{run_id}-compile", staging_dir, language)
            if not compile_outcome["success"]:
                return {
                    "passed": 0,
                    "total": total,
                    "overall": "FAIL",
                    "results": [{
                        "test_case": None,
                        "verdict": "COMPILE_ERROR",
                        "elapsed_seconds": 0,
                        "exit_code": None,
                        "expected": "",
                        "actual": "",
                        "stderr": compile_outcome["stderr"],
                    }],
                }

        for i, case in enumerate(problem["test_cases"], start=1):
            container_name = f"judge-{run_id}-{i}"
            start = time.time()
            outcome = _run_one(
                container_name,
                staging_dir,
                language,
                problem.get("memory_limit", "256m"),
                case["input"],
                problem.get("time_limit_seconds", 5),
            )
            elapsed = time.time() - start

            actual = outcome["stdout"].strip()
            expected = case["expected_output"].strip()

            if outcome["timed_out"]:
                verdict = "TIME_LIMIT_EXCEEDED"
            elif outcome["oom_killed"]:
                verdict = "MEMORY_LIMIT_EXCEEDED"
            elif outcome["exit_code"] != 0:
                verdict = "RUNTIME_ERROR"
            elif actual == expected:
                verdict = "PASS"
                passed += 1
            else:
                verdict = "WRONG_ANSWER"

            results.append({
                "test_case": i,
                "verdict": verdict,
                "elapsed_seconds": round(elapsed, 3),
                "exit_code": outcome["exit_code"],
                "expected": expected,
                "actual": actual,
                "stderr": outcome["stderr"].strip()[:2000],
            })
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)

    return {
        "passed": passed,
        "total": total,
        "overall": "PASS" if passed == total else "FAIL",
        "results": results,
    }
