"""
Laptop Health Toolkit — single entry point for all six health tools plus
the combined dashboard.

Each tool still lives in its own sibling project folder (unchanged, still
runnable standalone) — this just gives one command and one requirements.txt
instead of six, by importing each sibling script and calling its existing
main() with the leftover CLI args passed straight through.

Usage:
  python toolkit.py                      # combined dashboard (default)
  python toolkit.py dashboard --skip Thermal
  python toolkit.py storage "C:\\Users\\me\\Downloads" --top 20
  python toolkit.py storage --delete
  python toolkit.py startup
  python toolkit.py battery
  python toolkit.py security
  python toolkit.py thermal
  python toolkit.py disk --device \\\\.\\PhysicalDrive0
"""
import sys

import dashboard

TOOLS = {
    "storage": ("smart-storage-doctor/storage_doctor.py", "storage_doctor"),
    "startup": ("startup-bloat-auditor/startup_auditor.py", "startup_auditor"),
    "battery": ("battery-health-predictor/battery_health.py", "battery_health"),
    "security": ("laptop-security-scorecard/security_scorecard.py", "security_scorecard"),
    "thermal": ("thermal-guardian/thermal_guardian.py", "thermal_guardian"),
    "disk": ("disk-failure-early-warning/disk_early_warning.py", "disk_early_warning"),
    "diagnose": ("ai-performance-diagnostician/diagnose.py", "diagnose"),
    "anomaly": ("anomaly-malware-detector/anomaly_detector.py", "anomaly_detector"),
}


def main():
    args = sys.argv[1:]
    if not args or args[0] == "dashboard":
        sys.argv = ["dashboard.py"] + args[1:]
        dashboard.main()
        return

    command, rest = args[0], args[1:]
    if command not in TOOLS:
        print(f"Unknown command '{command}'. Choose from: dashboard, {', '.join(TOOLS)}")
        sys.exit(1)

    rel_path, name = TOOLS[command]
    mod = dashboard.load_sibling_module(rel_path, name)
    if mod is None:
        print(f"Could not load {command} tool.")
        sys.exit(1)

    sys.argv = [f"{name}.py"] + rest
    mod.main()


if __name__ == "__main__":
    main()
