"""Demo script: Run Caretaker Stage 1-2 end-to-end."""

import time
import sys
from companion_state import CompanionState
from caretaker_store import CaretakerStore
from caretaker_scheduler import CaretakerScheduler


def main():
    """Run interactive demo."""
    print("\n" + "=" * 60)
    print("LAKSHIYA CARETAKER - STAGE 1-2 DEMO")
    print("=" * 60 + "\n")

    # Initialize components
    state = CompanionState()
    store = CaretakerStore("demo_caretaker.db", state=state)
    scheduler = CaretakerScheduler(state)

    print("[OK] Initialized: CompanionState, Store, Scheduler\n")

    # === STAGE 1: STORE DEMO ===
    print("-" * 60)
    print("STAGE 1: LOCAL DATA STORE")
    print("-" * 60)

    print("\n[1] Inserting wellbeing entries...")
    store.insert_entry(
        communication=5, discipline=4, social=3, mindset=4, note="Great morning!"
    )
    store.insert_entry(
        communication=4, discipline=3, social=4, mindset=3, note="Good afternoon"
    )
    store.insert_entry(communication=3, discipline=2, social=3, mindset=2, note="Tired evening")
    print("[OK] Inserted 3 entries\n")

    print("[2] Retrieving entries (last 7 days)...")
    entries = store.get_entries(days_back=7)
    for i, entry in enumerate(entries, 1):
        print(
            f"  Entry {i}: {entry['communication']}/{entry['discipline']}/{entry['social']}/{entry['mindset']} - {entry['note']}"
        )
    print()

    print("[3] Today's entry...")
    today = store.get_today()
    if today:
        print(f"[OK] Found: {today['note']}")
    else:
        print("[--] No entry yet today")
    print()

    print("[4] Computing statistics (7-day average)...")
    stats = store.get_stats(days_back=7)
    print(f"  Communication: {stats.get('communication', 0)}/5")
    print(f"  Discipline:    {stats.get('discipline', 0)}/5")
    print(f"  Social:        {stats.get('social', 0)}/5")
    print(f"  Mindset:       {stats.get('mindset', 0)}/5")
    print(f"  Overall:       {stats.get('avg_overall', 0)}/5")
    print()

    # === STAGE 2: SCHEDULER DEMO ===
    print("-" * 60)
    print("STAGE 2: BACKGROUND SCHEDULER")
    print("-" * 60)

    job_events = []

    def morning_callback(job_name):
        msg = f"[JOB] '{job_name}' fired at {time.strftime('%H:%M:%S')}"
        print(f"\n  {msg}")
        job_events.append(msg)
        # Simulate saving check-in result to store
        store.insert_entry(5, 4, 3, 2, f"Auto check-in from {job_name}")

    def evening_callback(job_name):
        msg = f"[JOB] '{job_name}' fired at {time.strftime('%H:%M:%S')}"
        print(f"\n  {msg}")
        job_events.append(msg)
        store.insert_entry(4, 3, 2, 1, f"Auto check-in from {job_name}")

    print("\n[1] Registering jobs...")
    scheduler.register_callback("morning_checkin", morning_callback)
    scheduler.register_callback("evening_reflection", evening_callback)
    print("[OK] Callbacks registered")

    print("\n[2] Adding daily jobs...")
    scheduler.add_daily_job("morning_checkin", hour=8, minute=0, enabled=True)
    scheduler.add_daily_job("evening_reflection", hour=20, minute=0, enabled=True)
    print("[OK] Jobs configured (8:00 AM, 8:00 PM)")

    print("\n[3] Listing scheduled jobs...")
    scheduler.start()
    jobs = scheduler.list_jobs()
    for job in jobs:
        print(f"  - {job['name']}: next run @ {job['next_run_time']}")
    print()

    print("[4] Simulating job fires (manual trigger)...")
    scheduler._job_wrapper("morning_checkin")
    time.sleep(0.1)
    scheduler._job_wrapper("evening_reflection")
    print()

    print("[5] Testing snooze...")
    before = scheduler.get_next_job_time('morning_checkin')
    print(f"  Before snooze: {before}")
    scheduler.snooze_job("morning_checkin", minutes=5)
    after = scheduler.get_next_job_time('morning_checkin')
    print(f"  After snooze:  {after}")
    print()

    print("[6] Testing pause/resume...")
    scheduler.pause()
    print("  Scheduler PAUSED")
    time.sleep(0.5)
    scheduler.resume()
    print("  Scheduler RESUMED")
    print()

    # === WORKFLOW INTEGRATION ===
    print("-" * 60)
    print("INTEGRATION: SCHEDULER -> STORE")
    print("-" * 60)

    print("\n[1] Checking store after scheduled callbacks...")
    all_entries = store.get_entries(days_back=7)
    print(f"[OK] Total entries: {len(all_entries)}")

    print("\n[2] Updated statistics...")
    updated_stats = store.get_stats(days_back=7)
    print(f"  Overall: {updated_stats.get('avg_overall', 0)}/5")

    print("\n[3] Job execution log...")
    for event in job_events:
        print(f"  {event}")
    print()

    # === CLEANUP ===
    print("-" * 60)
    print("CLEANUP")
    print("-" * 60)
    scheduler.stop()
    print("[OK] Scheduler stopped")
    print("[OK] Demo complete!\n")

    print("Files created:")
    print("  - demo_caretaker.db (SQLite database)")
    print("  - lakshiya.log (application log)")
    print("\nNext: Implement Stage 3 (Activity Monitor)")


if __name__ == "__main__":
    main()
