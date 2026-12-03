# Disk Failure Early-Warning System

Reads SMART data, learns the trend on wear/error attributes, and warns
before the drive fails so you can back up in time.

## How it works
- Uses [smartmontools](https://www.smartmontools.org/)' `smartctl -A -j` for
  real SMART attributes (reallocated sectors, pending sectors, CRC errors,
  SSD wear leveling / life-left) if installed.
- Falls back to the coarser Windows `MSStorageDriver_FailurePredictStatus`
  WMI class if smartctl isn't available.
- Stores every reading in `smart_history.db` (SQLite) and fits a linear
  trend on each attribute across runs, flagging attributes that are rising
  over time — not just attributes already past a danger threshold.

## Usage
```bash
pip install -r requirements.txt
python disk_early_warning.py
```
Install smartmontools and run as Administrator for full attribute access.
Schedule this weekly so the trend has enough data points to be meaningful.
