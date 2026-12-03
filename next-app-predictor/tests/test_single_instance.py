"""Integration test with REAL processes: single-instance lock, kill -9 recovery, unclean-shutdown marker.

Uses a throwaway data dir and a throwaway keyring entry, never your real log or key.
"""
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import keyring
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows-only")


@pytest.fixture
def env(tmp_path):
    service = f"npp-test-{uuid.uuid4().hex[:8]}"
    e = {**os.environ, "NPP_DATA_DIR": str(tmp_path), "NPP_KEYRING_SERVICE": service, "NPP_FLUSH_EVERY_N": "1"}
    yield e
    try:
        keyring.delete_password(service, "log-encryption-key")
    except Exception:
        pass


def cli(env, *args):
    return subprocess.run([sys.executable, "logger.py", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=30)


def start(env):
    return subprocess.Popen([sys.executable, "logger.py", "--run"], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)


def wait_for(cond, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.2)
    return False


def running(env):
    return "running" in cli(env, "--status").stdout.split("logger:")[1].splitlines()[0] \
        and "not running" not in cli(env, "--status").stdout.split("logger:")[1].splitlines()[0]


def test_lock_kill_recover_and_gap_marker(env, tmp_path):
    p1 = start(env)
    try:
        assert wait_for(lambda: running(env)), "first logger never took the lock"

        # a second logger must refuse
        p2 = start(env)
        assert p2.wait(timeout=15) != 0
        assert "already running" in p2.stderr.read()
        assert running(env), "first logger should be unaffected"

        # let the first one log at least one real app event (dwell is 2s), then kill it hard
        time.sleep(4)
        subprocess.run(["taskkill", "/f", "/t", "/pid", str(p1.pid)], capture_output=True)
        p1.wait(timeout=10)
        assert wait_for(lambda: not running(env)), "lock should be released when the process is killed"

        # a new logger can start, and records that the previous run never shut down
        p3 = start(env)
        assert wait_for(lambda: running(env)), "new logger could not start after kill"
        time.sleep(1)
        assert cli(env, "--stop").returncode == 0
        assert p3.wait(timeout=15) == 0

        out = tmp_path / "out.csv"
        assert cli(env, "--export", str(out)).returncode == 0
        rows = out.read_text().splitlines()[1:]
        assert any("unclean_shutdown" in r for r in rows), rows
        assert rows[-1].split(",")[1] == "__logger_off__", "clean stop must end with a gap marker"
        # no timezone-naive timestamps
        assert all(r.split(",")[0][-6] in "+-" for r in rows)
        # the error log exists and holds status only
        log = (tmp_path / "logger.errors.log").read_text()
        assert "did not shut down cleanly" in log and "stopped cleanly" in log
        assert ".exe" not in log
    finally:
        for p in (p1,):
            if p.poll() is None:
                p.kill()
