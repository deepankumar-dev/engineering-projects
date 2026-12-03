"""#38 Dividend income planner: projects annual cash flow from a dividend
portfolio, using real trailing dividend yields via yfinance."""
from __future__ import annotations

from dataclasses import dataclass

import yfinance as yf


@dataclass
class DividendHolding:
    symbol: str
    quantity: int


def trailing_dividend_yield_pct(symbol: str) -> float:
    info = yf.Ticker(symbol).info
    yield_pct = info.get("dividendYield")
    return round(yield_pct * 100, 2) if yield_pct else 0.0


def project_dividend_income(holdings: list[DividendHolding], growth_rate_pct: float = 0.0,
                             years: int = 5) -> dict:
    per_symbol = []
    total_current_price_value = 0.0
    total_year1_income = 0.0

    for h in holdings:
        info = yf.Ticker(h.symbol).info
        price = info.get("currentPrice") or info.get("regularMarketPrice") or 0.0
        yield_pct = trailing_dividend_yield_pct(h.symbol)
        annual_income = h.quantity * price * yield_pct / 100
        total_current_price_value += h.quantity * price
        total_year1_income += annual_income
        per_symbol.append({"symbol": h.symbol, "quantity": h.quantity, "yield_pct": yield_pct,
                            "annual_income": round(annual_income, 2)})

    projection = []
    income = total_year1_income
    for year in range(1, years + 1):
        projection.append({"year": year, "projected_income": round(income, 2)})
        income *= (1 + growth_rate_pct / 100)

    return {
        "portfolio_value": round(total_current_price_value, 2),
        "year1_income": round(total_year1_income, 2),
        "portfolio_yield_pct": round(100 * total_year1_income / total_current_price_value, 2) if total_current_price_value else 0.0,
        "per_symbol": per_symbol,
        "projection": projection,
    }
