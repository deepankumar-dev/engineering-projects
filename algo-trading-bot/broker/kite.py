"""Zerodha Kite Connect adapter. Requires `pip install kiteconnect` and a valid
API key + access token (obtained via Kite's login flow) — this file does not
implement the login flow itself, only order placement against an already
authenticated session."""
from __future__ import annotations

from broker.base import BrokerAdapter
from core.order import Order, OrderSide, OrderStatus


class KiteBroker(BrokerAdapter):
    def __init__(self, api_key: str, access_token: str, exchange: str = "NSE"):
        try:
            from kiteconnect import KiteConnect
        except ImportError as e:
            raise ImportError(
                "kiteconnect is not installed. Run `pip install kiteconnect` "
                "and complete Zerodha's login flow to obtain an access_token."
            ) from e
        self.exchange = exchange
        self.kite = KiteConnect(api_key=api_key)
        self.kite.set_access_token(access_token)

    def get_ltp(self, symbol: str) -> float:
        key = f"{self.exchange}:{symbol}"
        quote = self.kite.ltp([key])
        return quote[key]["last_price"]

    def get_positions(self) -> dict[str, int]:
        positions = self.kite.positions()["net"]
        return {p["tradingsymbol"]: p["quantity"] for p in positions}

    def get_cash(self) -> float:
        margins = self.kite.margins("equity")
        return margins["available"]["cash"]

    def place_order(self, order: Order) -> Order:
        from kiteconnect import KiteConnect  # noqa: F401  (import kept local to mirror __init__ guard)

        try:
            kite_order_id = self.kite.place_order(
                variety=self.kite.VARIETY_REGULAR,
                exchange=self.exchange,
                tradingsymbol=order.symbol,
                transaction_type=self.kite.TRANSACTION_TYPE_BUY
                if order.side == OrderSide.BUY
                else self.kite.TRANSACTION_TYPE_SELL,
                quantity=order.quantity,
                product=self.kite.PRODUCT_MIS,
                order_type=self.kite.ORDER_TYPE_MARKET,
            )
            order.status = OrderStatus.PENDING
            order.reject_reason = f"submitted to Kite, order_id={kite_order_id}"
        except Exception as e:  # Kite raises broker-specific exceptions
            order.status = OrderStatus.REJECTED
            order.reject_reason = str(e)
        return order
