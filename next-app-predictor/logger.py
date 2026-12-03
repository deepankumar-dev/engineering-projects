"""Stage 1: record which app is in the foreground, and when it changed.

Logs ONLY {timestamp, app executable name}. No keystrokes, no window titles/text, no screenshots.

    python logger.py --run                  start logging (Ctrl+C stops it)
    python logger.py --pause / --resume     toggle recording without stopping the process
    python logger.py --stop                 ask a running logger to flush and exit
    python logger.py --status               running? paused? how much is logged?
    python logger.py --export out.csv       write a DECRYPTED csv (debugging; delete afterwards)
    python logger.py --backup-key key.txt   save the encryption key  (see README)
    python logger.py --restore-key key.txt  load a saved key

Background (no console window):  pythonw logger.py --run
"""
import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import config
from common import errlog, pause, storage, windows_api


# ------------------------------------------------------------------ pure logic (no OS calls; unit-tested)
class SwitchDetector:
    """Turns a stream of 'what is in front right now' observations into committed app switches.

    A new app only counts once it has stayed in front for MIN_DWELL_S; the switch is stamped with
    the moment it first appeared, not the moment it was confirmed. Alt-tabbing through three
    windows in one second therefore logs nothing for the two you passed through.
    """

    def __init__(self, min_dwell_s: float):
        self.min_dwell_s = min_dwell_s
        self.reset()

    def reset(self):
        self.committed = None   # last app written to the log
        self._cand = None       # app currently being timed
        self._cand_since = 0.0

    def update(self, app: str | None, now: float):
        """Feed one observation. Returns (switch_time, app) when a switch is confirmed, else None.
        app=None means 'could not tell' (e.g. elevated window) and is ignored."""
        if app is None:
            return None
        if app == self.committed:
            self._cand = None          # came back before the dwell elapsed: forget the blip
            return None
        if app != self._cand:
            self._cand, self._cand_since = app, now
        if now - self._cand_since >= self.min_dwell_s:
            self.committed, self._cand = app, None
            return self._cand_since, app
        return None


def classify(foreground: str | None, idle_s: float) -> str | None:
    """Map raw OS readings to the app label that goes in the log."""
    if idle_s >= config.IDLE_THRESHOLD_S:
        return config.IDLE_APP
    if foreground in config.LOCK_SCREEN_PROCESSES:
        return config.IDLE_APP
    return foreground


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


# ------------------------------------------------------------------ the running logger
class _Buffer:
    """Collects events and writes them as one encrypted batch."""

    def __init__(self, last_app: str | None = None):
        self.events, self.oldest = [], 0.0
        self.last_app = last_app    # newest app known to be in the log (stored or buffered)

    def add(self, epoch: float, app: str, note: str | None = None):
        if not self.events:
            self.oldest = time.time()
        event = {"ts": iso(epoch), "app": app}
        if note:
            event["note"] = note
        self.events.append(event)
        self.last_app = app

    def mark_gap(self, epoch: float, note: str | None = None):
        """Gap marker; skipped if the log is empty or already ends in one."""
        if self.last_app is not None and self.last_app != config.OFF_APP:
            self.add(epoch, config.OFF_APP, note)

    def due(self) -> bool:
        return bool(self.events) and (
            len(self.events) >= config.FLUSH_EVERY_N_EVENTS
            or time.time() - self.oldest >= config.FLUSH_EVERY_S)

    def flush(self):
        if self.events:
            storage.append_events(self.events)
            self.events = []


def run():
    """Take the single-instance lock, then log. Crashes are recorded in the error log (status only)."""
    log = errlog.get_logger()
    lock = windows_api.acquire_single_instance(config.MUTEX_NAME)   # held until the process dies
    if lock is None:
        log.warning("start refused: another logger already holds the lock")
        sys.exit("A logger is already running. Use --status / --stop.")
    try:
        _run(log)
    except Exception:
        log.exception("logger crashed")
        raise


def _run(log):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    storage.get_key()                       # fail fast on key problems, before the loop starts
    pause.clear_stop()

    # A clean exit always leaves a gap marker as the newest event. If the newest event is a real app,
    # the last run died without shutting down (taskkill, crash, closed window, power loss).
    last = storage.read_last_event()
    buf = _Buffer(last["app"] if last else None)
    if last and last["app"] != config.OFF_APP:
        buf.mark_gap(time.time(), note="unclean_shutdown")
        buf.flush()                         # persist the marker before anything new is logged
        log.warning("previous run did not shut down cleanly; wrote a gap marker")

    detector = SwitchDetector(config.MIN_DWELL_S)
    was_paused = False
    log.info("logger started (pid %d)", os.getpid())
    print("Logging started. Pause: --pause   Stop: --stop or Ctrl+C", flush=True)
    try:
        while not pause.stop_requested():
            if pause.is_paused():
                if not was_paused:          # entering pause: close out, then go completely quiet
                    buf.mark_gap(time.time())
                    buf.flush()
                    detector.reset()
                    was_paused = True
                time.sleep(config.POLL_INTERVAL_S)
                continue
            was_paused = False

            app = classify(windows_api.get_foreground_app(), windows_api.get_idle_seconds())
            switch = detector.update(app, time.time())
            if switch:
                buf.add(*switch)
            if buf.due():
                buf.flush()
            time.sleep(config.POLL_INTERVAL_S)
    except KeyboardInterrupt:
        pass
    finally:
        buf.mark_gap(time.time())           # the "clean shutdown" marker
        buf.flush()
        pause.clear_stop()
        log.info("logger stopped cleanly")
        print("Logging stopped.", flush=True)


# ------------------------------------------------------------------ CLI
def status():
    print("logger:  ", "running" if windows_api.instance_running(config.MUTEX_NAME) else "not running")
    print("paused:  ", "YES (nothing is being recorded)" if pause.is_paused() else "no")
    events = storage.read_events()
    real = [e for e in events if e["app"] != config.OFF_APP]
    print("events:  ", f"{len(real)} app switches")
    print("errors:  ", config.ERROR_LOG if config.ERROR_LOG.exists() else "none logged")
    if real:
        print("range:   ", f"{real[0]['ts']}  ->  {real[-1]['ts']}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true")
    g.add_argument("--pause", action="store_true")
    g.add_argument("--resume", action="store_true")
    g.add_argument("--stop", action="store_true")
    g.add_argument("--status", action="store_true")
    g.add_argument("--export", metavar="CSV")
    g.add_argument("--backup-key", metavar="FILE")
    g.add_argument("--restore-key", metavar="FILE")
    a = p.parse_args()

    if a.run:
        run()
    elif a.pause:
        pause.pause()
        print("Paused. The logger records nothing until you run --resume.")
    elif a.resume:
        pause.resume()
        print("Resumed.")
    elif a.stop:
        if windows_api.instance_running(config.MUTEX_NAME):
            pause.request_stop()
            print("Stop requested; the logger exits within a second.")
        else:
            print("No logger is running.")
    elif a.status:
        status()
    elif a.export:
        n = storage.export_csv(Path(a.export))
        print(f"Wrote {n} rows to {a.export}. This file is NOT encrypted; delete it when done.")
    elif a.backup_key:
        storage.backup_key(Path(a.backup_key))
        print(f"Key written to {a.backup_key}. Store it somewhere safe and OFF this laptop's log folder.")
    elif a.restore_key:
        storage.restore_key(Path(a.restore_key))
        print("Key restored.")


if __name__ == "__main__":
    main()
