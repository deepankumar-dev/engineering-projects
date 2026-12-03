# Backtesting Engine

Write a strategy in Python, run it against historical OHLCV data, and get
total return, CAGR, max drawdown and Sharpe ratio.

## Structure

- `engine/data.py` — pulls OHLCV via yfinance, or loads from CSV
- `engine/strategy.py` — `Strategy` base class; subclass and implement `generate_signals(df) -> pd.Series` (values in [-1, 1])
- `engine/backtester.py` — turns signals into lagged positions (no lookahead), applies commission/slippage costs, produces an equity curve
- `engine/metrics.py` — total return, CAGR, max drawdown, Sharpe ratio
- `strategies/sma_crossover.py` — example fast/slow SMA crossover strategy
- `run.py` — CLI to run a backtest

## Usage

```bash
pip install -r requirements.txt
python run.py --symbol RELIANCE.NS --start 2018-01-01 --fast 20 --slow 50 --plot
```

## Writing your own strategy

```python
from engine.strategy import Strategy
import pandas as pd

class MyStrategy(Strategy):
    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        # return a Series aligned to df.index: 1 = long, 0 = flat, -1 = short
        ...
```

Then run it:

```python
from engine.backtester import Backtester
from engine.data import load_ohlcv

df = load_ohlcv("TCS.NS", "2019-01-01")
result = Backtester(initial_capital=100_000).run(df, MyStrategy())
print(result.metrics)
```

## Tests

```bash
pytest tests/
```
