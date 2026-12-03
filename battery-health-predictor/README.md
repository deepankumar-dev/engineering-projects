# Battery Health Predictor

Tracks battery capacity over time and forecasts when it will need replacing.

## How it works
1. Runs `powercfg /batteryreport /xml` (built into Windows) to pull monthly
   design-capacity vs. full-charge-capacity history.
2. Falls back to sampling the live battery percentage via `psutil` if the
   report isn't available (e.g. desktop, or first run).
3. Appends readings to `data/capacity_history.csv` so a trend builds up run
   over run.
4. Fits a linear regression (health% vs. time) with scikit-learn and
   extrapolates the date health drops below 60% (the usual "time to
   replace" threshold).
5. Prints charging-habit tips, weighted by current health.

## Usage
```bash
pip install -r requirements.txt
python battery_health.py
```

For a real trend, schedule this weekly (Task Scheduler) so the history file
accumulates multiple data points — a single run can't forecast a slope.
