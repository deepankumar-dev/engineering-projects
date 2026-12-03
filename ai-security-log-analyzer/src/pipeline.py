"""Run the whole pipeline end to end with one command: generate -> ingest ->
detect (rules + ML) -> summarize -> ready for the dashboard.
"""
from __future__ import annotations

import os
from pathlib import Path

from src.detect import run_detection
from src.generate_logs import main as generate_logs
from src.parser import ingest_file
from src.summarize import run as summarize_alerts


def main():
    Path("data").mkdir(exist_ok=True)

    if not Path("data/auth.log").exists():
        print("Generating synthetic log data...")
        generate_logs()
    else:
        print("data/auth.log already exists, skipping generation.")

    if Path("data/logs.db").exists():
        os.remove("data/logs.db")  # clean run for the demo pipeline

    print("Ingesting log file...")
    print(ingest_file("data/auth.log"))

    print("Running rule + ML detection...")
    print(run_detection())

    print("Generating alert summaries (LLM if configured, template otherwise)...")
    print(summarize_alerts())

    print("\nPipeline complete. Run `python -m src.evaluate` for precision/recall, "
          "or `streamlit run src/dashboard.py` to view the dashboard.")


if __name__ == "__main__":
    main()
