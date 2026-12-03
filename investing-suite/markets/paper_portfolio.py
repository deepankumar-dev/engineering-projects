"""#1 Paper-trading simulator: a full portfolio P&L engine driven by real
NSE/BSE prices (via common.data), independent of the algo-bot's engine in
trading-suite — this one is for manual/discretionary paper trading."""
from __future__ import annotations

from dataclasses import dataclass, field

from common.data import get_ltp


@dataclass
class Holding:
    quantity: int = 0
    avg_price: float = 0.0


@dataclass
class PaperPortfolio:
    cash: float
    holdings: dict[str, Holding] = field(default_factory=dict)
    realized_pnl: float = 0.0

    def buy(self, symbol: str, quantity: int, price: float) -> None:
        cost = quantity * price
        if cost > self.cash:
            raise ValueError(f"Insufficient cash: need {cost:.2f}, have {self.cash:.2f}")
        h = self.holdings.setdefault(symbol, Holding())
        new_qty = h.quantity + quantity
        h.avg_price = (h.avg_price * h.quantity + cost) / new_qty
        h.quantity = new_qty
        self.cash -= cost

    def sell(self, symbol: str, quantity: int, price: float) -> None:
        h = self.holdings.get(symbol)
        if h is None or h.quantity < quantity:
            raise ValueError(f"Insufficient holding of {symbol}")
        self.realized_pnl += quantity * (price - h.avg_price)
        h.quantity -= quantity
        self.cash += quantity * price
        if h.quantity == 0:
            del self.holdings[symbol]

    def mark_to_market(self, price_fetcher=get_ltp) -> dict:
        positions = []
        unrealized = 0.0
        for symbol, h in self.holdings.items():
            ltp = price_fetcher(symbol)
            pnl = h.quantity * (ltp - h.avg_price)
            unrealized += pnl
            positions.append({"symbol": symbol, "quantity": h.quantity, "avg_price": h.avg_price,
                               "ltp": ltp, "unrealized_pnl": round(pnl, 2)})
        equity = self.cash + sum(p["quantity"] * p["ltp"] for p in positions)
        return {"cash": round(self.cash, 2), "equity": round(equity, 2),
                "realized_pnl": round(self.realized_pnl, 2), "unrealized_pnl": round(unrealized, 2),
                "positions": positions}
