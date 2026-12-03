# Algo-Trading Bot Framework

Broker-agnostic trading engine that runs a strategy against live/delayed market
data, in paper mode by default, with pluggable adapters for Zerodha Kite and
Upstox for when you're ready to go live.

## Architecture

- `broker/base.py` — `BrokerAdapter` interface: `get_ltp`, `place_order`, `get_positions`, `get_cash`
- `broker/paper.py` — simulated fills against a live price feed, in-memory cash/positions, no real orders sent
- `broker/kite.py`, `broker/upstox.py` — thin real adapters over `kiteconnect` / `upstox-python-sdk` (need real API credentials; not included)
- `core/order.py` — `Order` / `OrderSide` / `OrderStatus`
- `core/portfolio.py` — position tracking, average cost, realized/unrealized P&L
- `core/risk.py` — pre-trade checks: max order notional, max position size, daily loss cap
- `core/engine.py` — `TradingEngine.on_bar()`: strategy signal -> order -> risk check -> broker -> portfolio update
- `core/feed.py` — polling OHLCV feed via yfinance for paper-mode runs
- `strategies/` — `LiveStrategy` interface; ships an SMA crossover example

Swapping from paper to live trading only means constructing a different
`BrokerAdapter` — nothing in `core/engine.py` changes.

## Usage

```bash
pip install -r requirements.txt
python main.py --symbol RELIANCE.NS --fast 20 --slow 50 --iterations 3 --poll-seconds 60
```

## Going live (not exercised by default)

```python
from broker.kite import KiteBroker
broker = KiteBroker(api_key="...", access_token="...")  # from Kite's login flow
```

## Tests

```bash
pytest tests/
```
