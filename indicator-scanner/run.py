"""Nightly scan CLI: python run.py --symbols RELIANCE.NS,TCS.NS,INFY.NS
Or with a watchlist file: python run.py --symbols-file nifty500.txt"""
from __future__ import annotations

import argparse
import logging

from scanner import run_parallel


def main():
    parser = argparse.ArgumentParser(description="Scan symbols for technical setups")
    parser.add_argument("--symbols", help="Comma-separated symbols")
    parser.add_argument("--symbols-file", help="Path to a file with one symbol per line")
    parser.add_argument("--max-workers", type=int, default=10)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.symbols_file:
        with open(args.symbols_file) as f:
            symbols = [line.strip() for line in f if line.strip()]
    elif args.symbols:
        symbols = [s.strip() for s in args.symbols.split(",")]
    else:
        symbols = ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS"]

    alerts = run_parallel(symbols, max_workers=args.max_workers)

    if not alerts:
        print(f"Scanned {len(symbols)} symbols. No setups triggered.")
        return

    print(f"Scanned {len(symbols)} symbols. {len(alerts)} alert(s):\n")
    for a in alerts:
        print(f"  {a.symbol:15s}  {a.rule}")


if __name__ == "__main__":
    main()
