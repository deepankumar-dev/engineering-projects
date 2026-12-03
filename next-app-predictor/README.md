# Next-App Predictor

A personal, fully local model that predicts which app you will open next. Nothing leaves this laptop.

## What is logged (and what is not)

Logged, per app switch: a timestamp and the **executable name** of the foreground app (`chrome.exe`).
Time of day and weekday are derived from the timestamp.

Never logged: keystrokes, window titles, window text, screen content, URLs, file names.
The only "input" signal read is Windows' single "seconds since last input" number, used to detect idle;
it says nothing about which keys or where the mouse went. No keyboard hooks are installed.

Two non-app markers appear in the log: `idle` (away or locked) and `__logger_off__` (a gap: the logger
was started, paused, or stopped). Later stages treat these as sequence breaks.

## Using the logger

    pip install -r requirements.txt
    python logger.py --run                # Ctrl+C to stop
    pythonw logger.py --run               # same, with no console window

    python logger.py --pause              # records NOTHING until --resume
    python logger.py --resume
    python logger.py --stop               # flush and exit
    python logger.py --status

Settings (poll rate, minimum dwell, idle threshold, flush interval) are in `config.py`.
App switches shorter than `MIN_DWELL_S` (default 2s) are ignored.

## Reliability

- **Single instance:** the logger holds a named Windows mutex. A second `--run` refuses to start. The OS
  releases the mutex however the first process dies (Ctrl+C, `taskkill /f`, crash, power loss), so there is
  no stale lock to clean up.
- **Unclean shutdown detection:** a clean stop or pause always ends the log with a `__logger_off__` marker.
  On startup, if the newest event is a real app instead, the previous run was killed; a gap marker
  (`note = unclean_shutdown`) is written before logging resumes. The marker is stamped at restart time, so
  the last app before it should be treated as having an unknown end time, not as in use until the restart.
- **Error log:** `logger.errors.log` (next to the log, rotated at ~0.5 MB) holds start/stop/crash status
  and exception tracebacks only, never app names or events. Check it if `pythonw` seems to have died.
- **Flushing:** every 10 events or 60s, and on clean stop/pause. A hard kill loses at most ~60s of events.

## Storage and encryption

`%LOCALAPPDATA%\next-app-predictor\activity.log.enc` is append-only; each line is one Fernet-encrypted batch of events. The key is
stored in **Windows Credential Manager** (service `next-app-predictor`), not next to the log.
It lives outside the project folder on purpose: the project is under OneDrive, which would otherwise sync the log to the cloud. Override with the `NPP_DATA_DIR` environment variable.

Debugging: `python logger.py --export out.csv` writes a **decrypted** CSV. It is plain text; delete it when done.

## Back up your key (do this now)

If the key is lost (new Windows profile, credential store reset, reinstall), the log is **permanently
unreadable**. The tool refuses to create a new key while an old log exists, so it fails loudly rather
than orphaning your data.

    python logger.py --backup-key D:\safe-place\npp-key.txt
    python logger.py --restore-key D:\safe-place\npp-key.txt     # on a new profile/machine

The key file is the log's password. Keep it in a password manager or on an offline drive, not in
this project folder or cloud-synced next to the log. Back up `activity.log.enc` itself separately.

## Limits to know about

- Encryption protects the file at rest. Anything running as you can still read the key from Credential
  Manager. It defends against someone copying the log, not against malware on your account.
- Elevated (admin) windows can't be queried; they are skipped, so the previous app appears to stay in front.
- Microsoft Store/UWP apps may all appear as `applicationframehost.exe`.
- The logger sees only the foreground app, not background audio, second monitors, or what you do inside an app.

## Status and next steps

**Done:** config, encrypted storage, pause/stop switch, single-instance lock, unclean-shutdown marker,
error log, `logger.py` (stage 1). 12 tests pass.

**Your next steps (before any modelling):**
1. `python logger.py --run` (or `pythonw logger.py --run` for no console window).
2. Immediately: `python logger.py --backup-key <safe place off this folder>`.
3. After ~10 minutes: `python logger.py --export out.csv`, check the apps, `+05:30` timestamps and `idle`
   entries look right, then delete `out.csv` (it is plaintext).
4. Let it collect for 1-2 weeks of normal use. Check `python logger.py --status` now and then.
   Look at `logger.errors.log` if the logger seems to have died.

**Remaining stages (each in its own file; I scaffold, you write the core logic):**
- `features.py`: log -> (previous apps, hour, weekday) -> next app. TODO for you. Must break sequences at
  `__logger_off__`, treat the app before an `unclean_shutdown` marker as having an unknown end, and never
  use future data in a feature.
- `baseline.py`: most common next app, **excluding the current app** (only changes are logged).
- `model.py`: Markov/frequency model -> gradient boosting -> optional small sequence model. TODO for you.
- `feedback.py`: record accept/ignore per suggestion, **and whether each actual switch followed a shown
  suggestion**, so evaluation can separate organic from suggestion-influenced behaviour. Update rule is a
  TODO for you.
- `evaluate.py`: train on earlier days, test on later days only; top-1/top-3 accuracy vs the baseline,
  reported separately for organic and suggestion-influenced switches.

**Open ideas (not built):** global pause hotkey or tray icon; console-close/shutdown handler (skipped on
purpose, the startup gap marker covers it); backdating the `idle` event to when input actually stopped.
