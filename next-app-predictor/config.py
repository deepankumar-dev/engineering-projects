"""Central settings. Every tunable lives here so no other file hardcodes a number or path."""
import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Deliberately NOT inside the project folder: this project lives under OneDrive, which would sync
# the log to the cloud. %LOCALAPPDATA% is not synced. Override with the NPP_DATA_DIR env var.
DATA_DIR = Path(os.environ.get("NPP_DATA_DIR") or Path(os.environ["LOCALAPPDATA"]) / "next-app-predictor")
MODELS_DIR = DATA_DIR / "models"

# ---- files (all local, all under data/) ----
LOG_PATH = DATA_DIR / "activity.log.enc"      # encrypted, append-only, one token per line
FEEDBACK_PATH = DATA_DIR / "feedback.csv"     # used by feedback.py (stage 5)
PAUSE_FLAG = DATA_DIR / "PAUSED"              # exists  -> logger records nothing
STOP_FLAG = DATA_DIR / "STOP"                 # exists  -> logger exits cleanly
ERROR_LOG = DATA_DIR / "logger.errors.log"    # exceptions + lifecycle status ONLY, never activity content

# Single-instance lock: a named Windows mutex. The OS releases it however the process dies
# (Ctrl+C, taskkill /f, crash, power loss). Keyed on DATA_DIR so it guards exactly one log.
MUTEX_NAME = "Local\\npp-logger-" +hashlib.sha1(str(DATA_DIR).encode()).hexdigest()[:12]

# ---- encryption ----
KEYRING_SERVICE = os.environ.get("NPP_KEYRING_SERVICE", "next-app-predictor")  # env override is for tests
KEYRING_USERNAME = "log-encryption-key"

# ---- logger behaviour ----
POLL_INTERVAL_S = 0.5          # how often to look at the foreground app
MIN_DWELL_S = 2.0              # a switch shorter than this is ignored (alt-tab flicker)
IDLE_THRESHOLD_S = 300.0       # no mouse/keyboard for this long -> record "idle"
FLUSH_EVERY_N_EVENTS = int(os.environ.get("NPP_FLUSH_EVERY_N", 10))  # env override is for tests
                               # encrypt + append once this many events are buffered...
FLUSH_EVERY_S = 60.0           # ...or once the oldest buffered event is this old
                               # (a hard crash can lose at most this much; clean exit/pause/stop flush first)

# ---- special "app" values. Not real apps; features.py must treat them as sequence breaks/states. ----
IDLE_APP = "idle"              # user away or screen locked
OFF_APP = "__logger_off__"     # logger paused/stopped/started: the log has a gap here

# Foreground processes that mean "screen is locked", not an app the user chose.
LOCK_SCREEN_PROCESSES = {"lockapp.exe", "logonui.exe"}
