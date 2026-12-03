"""Run the bot in paper mode against live/delayed market data.

    python main.py --symbol RELIANCE.NS --fast 20 --slow 50 --iterations 3 --poll-seconds 60

Paper mode is the only mode enabled by default. Swap in broker.kite.KiteBroker
or broker.upstox.UpstoxBroker (both require real credentials) to go live —
nothing else in the engine needs to change.
"""
from __future__ import annotations

import argparse
import logging
import time

from broker.paper import PaperBroker
from core.engine import TradingEngine
from core.feed import YFinancePollingFeed
from core.portfolio import Portfolio
from core.risk import RiskLimits, RiskManager
from strategies.sma_crossover import SmaCrossover


def main():
    parser = argparse.ArgumentParser(description="Algo-trading bot (paper mode)")
    parser.add_argument("--symbol", default="RELIANCE.NS")
    parser.add_argument("--fast", type=int, default=20)
    parser.add_argument("--slow", type=int, default=50)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--order-qty", type=int, default=1)
    parser.add_argument("--iterations", type=int, default=1, help="How many bars to process before exiting")
    parser.add_argument("--poll-seconds", type=int, default=60, help="Delay between iterations")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    feed = YFinancePollingFeed()
    broker = PaperBroker(price_fetcher=feed.get_ltp, initial_cash=args.capital)
    portfolio = Portfolio(starting_cash=args.capital)
    risk = RiskManager(RiskLimits())
    strategy = SmaCrossover(fast=args.fast, slow=args.slow)
    engine = TradingEngine(args.symbol, strategy, broker, portfolio, risk, order_quantity=args.order_qty)

    for i in range(args.iterations):
        history = feed.get_history(args.symbol)
        engine.on_bar(history)
        if i < args.iterations - 1:
            time.sleep(args.poll_seconds)

    ltp = feed.get_ltp(args.symbol)
    unrealized = portfolio.unrealized_pnl({args.symbol: ltp})
    print(f"\nCash: {broker.get_cash():.2f}")
    print(f"Position: {portfolio.net_position(args.symbol)} @ ltp {ltp:.2f}")
    print(f"Realized P&L: {portfolio.realized_pnl():.2f}  Unrealized P&L: {unrealized:.2f}")


if __name__ == "__main__":
    main()
