"""#11 Crypto arbitrage scanner: compares a coin's price across exchanges using
CoinGecko's free public API (no key required) and flags spreads worth noting."""
from __future__ import annotations

from dataclasses import dataclass

import requests

COINGECKO_TICKERS_URL = "https://api.coingecko.com/api/v3/coins/{coin_id}/tickers"


@dataclass
class ExchangePrice:
    exchange: str
    price_usd: float


@dataclass
class ArbitrageOpportunity:
    coin_id: str
    buy_exchange: str
    buy_price: float
    sell_exchange: str
    sell_price: float
    spread_pct: float


def fetch_exchange_prices(coin_id: str, limit: int = 20) -> list[ExchangePrice]:
    resp = requests.get(COINGECKO_TICKERS_URL.format(coin_id=coin_id), timeout=10)
    resp.raise_for_status()
    data = resp.json()
    prices = []
    for t in data.get("tickers", [])[:limit]:
        if t.get("converted_last", {}).get("usd"):
            prices.append(ExchangePrice(exchange=t["market"]["name"], price_usd=t["converted_last"]["usd"]))
    return prices


def find_arbitrage(coin_id: str, min_spread_pct: float = 0.5) -> list[ArbitrageOpportunity]:
    prices = fetch_exchange_prices(coin_id)
    opportunities = []
    for buy in prices:
        for sell in prices:
            if buy.exchange == sell.exchange:
                continue
            spread_pct = (sell.price_usd / buy.price_usd - 1) * 100
            if spread_pct >= min_spread_pct:
                opportunities.append(ArbitrageOpportunity(
                    coin_id=coin_id, buy_exchange=buy.exchange, buy_price=buy.price_usd,
                    sell_exchange=sell.exchange, sell_price=sell.price_usd, spread_pct=round(spread_pct, 2),
                ))
    return sorted(opportunities, key=lambda o: o.spread_pct, reverse=True)
