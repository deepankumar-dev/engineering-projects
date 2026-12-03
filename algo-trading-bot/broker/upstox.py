"""Upstox adapter. Requires `pip install upstox-python-sdk` and an access token
obtained via Upstox's OAuth login flow (not implemented here)."""
from __future__ import annotations

from broker.base import BrokerAdapter
from core.order import Order, OrderSide, OrderStatus


class UpstoxBroker(BrokerAdapter):
    def __init__(self, access_token: str):
        try:
            import upstox_client
        except ImportError as e:
            raise ImportError(
                "upstox-python-sdk is not installed. Run `pip install upstox-python-sdk` "
                "and complete Upstox's OAuth flow to obtain an access_token."
            ) from e
        config = upstox_client.Configuration()
        config.access_token = access_token
        self._client = upstox_client.ApiClient(config)
        self._order_api = upstox_client.OrderApi(self._client)
        self._market_api = upstox_client.MarketQuoteApi(self._client)
        self._portfolio_api = upstox_client.PortfolioApi(self._client)
        self._user_api = upstox_client.UserApi(self._client)

    def get_ltp(self, symbol: str) -> float:
        resp = self._market_api.ltp(symbol=symbol, api_version="2.0")
        return next(iter(resp.data.values())).last_price

    def get_positions(self) -> dict[str, int]:
        positions = self._portfolio_api.get_positions(api_version="2.0").data
        return {p.trading_symbol: p.quantity for p in positions}

    def get_cash(self) -> float:
        funds = self._user_api.get_user_fund_margin(api_version="2.0").data
        return funds["equity"].available_margin

    def place_order(self, order: Order) -> Order:
        import upstox_client

        body = upstox_client.PlaceOrderRequest(
            quantity=order.quantity,
            product="I",
            validity="DAY",
            price=0,
            instrument_token=order.symbol,
            order_type="MARKET",
            transaction_type="BUY" if order.side == OrderSide.BUY else "SELL",
        )
        try:
            resp = self._order_api.place_order(body, api_version="2.0")
            order.status = OrderStatus.PENDING
            order.reject_reason = f"submitted to Upstox, order_id={resp.data.order_id}"
        except Exception as e:
            order.status = OrderStatus.REJECTED
            order.reject_reason = str(e)
        return order
