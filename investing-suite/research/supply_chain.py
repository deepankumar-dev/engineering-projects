"""#35 Supply chain mapper: links a company to its suppliers/customers and
flags concentration risk (e.g. over-reliance on one supplier or customer)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SupplyChainNode:
    name: str
    relationship: str  # "supplier" or "customer"
    revenue_dependency_pct: float | None = None  # % of that node's revenue tied to the focal company (or vice versa)


@dataclass
class SupplyChainMap:
    company: str
    nodes: list[SupplyChainNode] = field(default_factory=list)

    def suppliers(self) -> list[SupplyChainNode]:
        return [n for n in self.nodes if n.relationship == "supplier"]

    def customers(self) -> list[SupplyChainNode]:
        return [n for n in self.nodes if n.relationship == "customer"]

    def concentration_risk(self, threshold_pct: float = 20.0) -> list[SupplyChainNode]:
        """Nodes above the dependency threshold — a supply shock or lost customer
        there materially affects the focal company."""
        return [n for n in self.nodes if n.revenue_dependency_pct and n.revenue_dependency_pct >= threshold_pct]
