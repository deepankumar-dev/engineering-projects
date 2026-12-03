# Caretaker Module for Lakshiya

Local wellbeing companion module with privacy-first approach. Stages 1-2 complete, Stages 3-5 pending design approval.

## Completed: Stage 1 & 2

### Stage 1: Local Data Store ✓
- **File:** `caretaker_store.py`
- **Storage:** SQLite (`caretaker.db`)
- **Schema:** `wellbeing_entries` table with 4 pillars (1-5 rating each) + note + timestamp
- **API:**
  - `insert_entry(communication, discipline, social, mindset, note)` → row_id
  - `get_entries(days_back=7)` → list of entries (newest first)
  - `get_today()` → today's entry or None
  - `get_stats(days_back=7)` → dict with avg per pillar + overall
  - `delete_entries_before(days_back=90)` → cleanup old entries
- **Thread-safe:** Uses `companion_state._lock`
- **Tests:** `test_caretaker_store.py` (16 tests)
  - Valid/invalid entry insertion
  - Retrieval, ordering, statistics
  - Thread-safety with concurrent operations

### Stage 2: Background Scheduler ✓
- **File:** `caretaker_scheduler.py`
- **Library:** APScheduler (lightweight, composable)
- **Features:**
  - Time-based jobs (e.g., daily at 8:00 AM)
  - Interval-based jobs (e.g., every 45 minutes)
  - Quiet hours enforcement (10 PM - 8 AM by default)
  - Snooze/pause/resume controls
  - Callback registration
- **API:**
  - `add_daily_job(name, hour, minute, enabled=True)`
  - `add_interval_job(name, minutes, enabled=True)`
  - `register_callback(name, callback_fn)`
  - `start()`, `stop()`, `pause()`, `resume()`
  - `snooze_job(name, minutes=15)`
  - `list_jobs()`, `get_next_job_time(name)`
- **Thread-safe:** Uses `companion_state._lock`
- **Logging:** All job fires logged with timestamp
- **Tests:** `test_caretaker_scheduler.py` (16 tests)
  - Job creation, validation, scheduling
  - Callback execution, quiet hours suppression
  - Job lifecycle (pause, resume, snooze)
  - Thread-safety

### Integration with CLI
- **File:** `cli.py` (updated)
- **Mode:** Daemon mode now starts scheduler
  - Reads `CARETAKER_JOBS` from config
  - Registers `_on_job_fired` callback
  - Starts/stops scheduler with daemon lifecycle
- **One-shot mode:** Unaffected (no scheduler)

### Configuration
- **File:** `config.py` (updated)
- Added:
  ```python
  CARETAKER_ENABLED = True
  CARETAKER_QUIET_HOURS_START = 22  # 10 PM
  CARETAKER_QUIET_HOURS_END = 8     # 8 AM
  CARETAKER_JOBS = {
      "morning_checkin": {"time": "08:00", "enabled": True},
      "evening_reflection": {"time": "20:00", "enabled": True},
  }
  ```

## Running Tests

```bash
# Test Stage 1 (store)
python -m unittest test_caretaker_store.TestCaretakerStore -v
python -m unittest test_caretaker_store.TestCaretakerStoreThreadSafety -v

# Test Stage 2 (scheduler)
python -m unittest test_caretaker_scheduler.TestCaretakerScheduler -v
python -m unittest test_caretaker_scheduler.TestCaretakerSchedulerJobs -v
python -m unittest test_caretaker_scheduler.TestCaretakerSchedulerQuietHours -v

# All Caretaker tests
python -m unittest discover -p "test_caretaker_*.py" -v
```

## Running Lakshiya

```bash
# One-shot mode (listen 10s, respond, exit)
python cli.py one-shot

# Daemon mode (persistent, runs scheduler)
python cli.py daemon
```

## Architecture Notes

- **Companion State Lock:** All data access is synchronized via `companion_state._lock`
- **Scheduler Thread:** APScheduler runs jobs in background threads; callbacks must be async-safe
- **Logging:** All actions logged to `lakshiya.log` + console
- **No Cloud Calls:** SQLite local, Ollama local, Vosk local
- **Lightweight:** phi3:mini on 8GB RAM with i3-1115G4

## Pending Stages (Design approval needed)

### Stage 3: Activity Awareness
- Monitor active window/app on Windows (30s poll)
- Track continuous focus time
- Estimate idle time
- No keystroke logging or content capture

### Stage 4: Voice Check-in Flow
- Voice prompt: "How's today going? Rate your focus 1-5"
- Listen and parse rating (1-5 or yes/no slots)
- 3-attempt error-aware retry loop
- Save to caretaker_store
- Fallback to text input if voice fails

### Stage 5: Wellbeing Nudges
- Simple templated nudges (hydration, posture, break)
- Spoken one-line (no LLM call)
- Triggered by scheduler jobs
- Interruptible by voice or keypress

---

**Status:** Stages 1-2 complete with full test coverage. Ready for Stages 3-5 design proposals.
