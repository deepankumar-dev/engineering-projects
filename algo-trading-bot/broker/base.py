"""Broker adapter interface. Every broker (paper, Kite, Upstox, ...) implements this
so the trading engine never needs to know which one it's talking to."""
from __future__ import annotations

from abc import ABC, abstractmethod

from core.order import Order


class BrokerAdapter(ABC):
    @abstractmethod
    def get_ltp(self, symbol: str) -> float:
        """Last traded price for a symbol."""

    @abstractmethod
    def place_order(self, order: Order) -> Order:
        """Submit an order and return it updated with status/fill info."""

    @abstractmethod
    def get_positions(self) -> dict[str, int]:
        """Map of symbol -> net quantity held."""

    @abstractmethod
    def get_cash(self) -> float:
        """Available cash balance."""
