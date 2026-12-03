"""CLI entry point: python run.py --symbol RELIANCE.NS --start 2018-01-01 --fast 20 --slow 50"""
from __future__ import annotations

import argparse
import json

from engine.backtester import Backtester
from engine.data import load_ohlcv
from strategies.sma_crossover import SmaCrossover


def main():
    parser = argparse.ArgumentParser(description="Run a backtest and print returns/drawdown/Sharpe.")
    parser.add_argument("--symbol", default="RELIANCE.NS", help="Ticker symbol (yfinance format)")
    parser.add_argument("--start", default="2018-01-01")
    parser.add_argument("--end", default=None)
    parser.add_argument("--fast", type=int, default=20)
    parser.add_argument("--slow", type=int, default=50)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--plot", action="store_true", help="Show the equity curve chart")
    args = parser.parse_args()

    df = load_ohlcv(args.symbol, args.start, args.end)
    strategy = SmaCrossover(fast=args.fast, slow=args.slow)
    bt = Backtester(initial_capital=args.capital)
    result = bt.run(df, strategy)

    print(f"\nBacktest: {args.symbol}  SMA({args.fast}/{args.slow})  {args.start} -> {args.end or 'today'}")
    print(json.dumps(result.metrics, indent=2))
    print(f"Trades: {len(result.trades)}")

    if args.plot:
        import matplotlib.pyplot as plt
        result.equity_curve.plot(title=f"{args.symbol} equity curve")
        plt.ylabel("Portfolio value")
        plt.show()


if __name__ == "__main__":
    main()
