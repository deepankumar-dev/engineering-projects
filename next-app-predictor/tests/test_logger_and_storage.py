import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from common import storage
from logger import SwitchDetector, classify


# ---------------------------------------------------------------- SwitchDetector
def test_switch_commits_after_dwell_with_original_timestamp():
    d = SwitchDetector(2.0)
    assert d.update("a.exe", 100.0) is None
    assert d.update("a.exe", 101.0) is None
    assert d.update("a.exe", 102.0) == (100.0, "a.exe")
    assert d.update("a.exe", 103.0) is None          # no repeat


def test_short_blip_is_ignored():
    d = SwitchDetector(2.0)
    d.update("a.exe", 0.0); d.update("a.exe", 2.0)    # committed a
    assert d.update("b.exe", 10.0) is None
    assert d.update("a.exe", 11.0) is None            # back to a after 1s: forgotten
    assert d.update("a.exe", 20.0) is None            # nothing new logged


def test_alt_tab_through_windows_logs_only_the_landing_app():
    d = SwitchDetector(2.0)
    d.update("a.exe", 0.0); d.update("a.exe", 2.0)
    assert d.update("b.exe", 10.0) is None
    assert d.update("c.exe", 10.5) is None
    assert d.update("d.exe", 11.0) is None
    assert d.update("d.exe", 13.0) == (11.0, "d.exe")


def test_none_observation_is_ignored_and_reset_forgets_state():
    d = SwitchDetector(2.0)
    d.update("a.exe", 0.0)
    assert d.update(None, 1.0) is None
    assert d.update("a.exe", 2.0) == (0.0, "a.exe")
    d.reset()
    assert d.update("a.exe", 5.0) is None             # must be re-confirmed after reset


def test_zero_dwell_commits_immediately():
    assert SwitchDetector(0.0).update("a.exe", 1.0) == (1.0, "a.exe")


def test_classify():
    assert classify("chrome.exe", 1.0) == "chrome.exe"
    assert classify("chrome.exe", config.IDLE_THRESHOLD_S + 1) == config.IDLE_APP
    assert classify("lockapp.exe", 1.0) == config.IDLE_APP
    assert classify(None, 1.0) is None


# ---------------------------------------------------------------- storage (key held in memory, no keyring)
@pytest.fixture
def fake_key(monkeypatch):
    key = Fernet.generate_key()
    monkeypatch.setattr(storage, "get_key", lambda: key)
    return key


def test_roundtrip_and_append(tmp_path, fake_key):
    p = tmp_path / "log.enc"
    storage.append_events([{"ts": "2026-10-01T09:00:00+05:30", "app": "code.exe"}], p)
    storage.append_events([{"ts": "2026-10-01T09:05:00+05:30", "app": "chrome.exe"}], p)
    assert [e["app"] for e in storage.read_events(p)] == ["code.exe", "chrome.exe"]


def test_file_contains_no_plaintext(tmp_path, fake_key):
    p = tmp_path / "log.enc"
    storage.append_events([{"ts": "2026-10-01T09:00:00+05:30", "app": "secretapp.exe"}], p)
    assert b"secretapp" not in p.read_bytes()


def test_truncated_last_line_is_skipped(tmp_path, fake_key, capsys):
    p = tmp_path / "log.enc"
    storage.append_events([{"ts": "2026-10-01T09:00:00+05:30", "app": "a.exe"}], p)
    storage.append_events([{"ts": "2026-10-01T09:05:00+05:30", "app": "b.exe"}], p)
    p.write_bytes(p.read_bytes()[:-20])               # simulate crash mid-write
    assert [e["app"] for e in storage.read_events(p)] == ["a.exe"]
    assert "skipped 1" in capsys.readouterr().err


def test_wrong_key_raises(tmp_path, monkeypatch):
    p = tmp_path / "log.enc"
    monkeypatch.setattr(storage, "get_key", lambda: Fernet.generate_key())
    storage.append_events([{"ts": "2026-10-01T09:00:00+05:30", "app": "a.exe"}], p)
    monkeypatch.setattr(storage, "get_key", lambda: Fernet.generate_key())
    with pytest.raises(RuntimeError):
        storage.read_events(p)


def test_export_csv(tmp_path, fake_key):
    p, out = tmp_path / "log.enc", tmp_path / "out.csv"
    storage.append_events([{"ts": "2026-10-01T09:00:00+05:30", "app": "a.exe"}], p)
    assert storage.export_csv(out, p) == 1
    assert out.read_text().splitlines()[1] == "2026-10-01T09:00:00+05:30,a.exe,09:00:00,Thursday,"
