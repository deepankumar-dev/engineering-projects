"""#3 Strategy marketplace: publish a backtested strategy's results, let others
simulate the same strategy against their own symbol/date range. Reuses
trading-suite's Backtester/Strategy contract by duck-typing (any object with
generate_signals(df) works) so a published strategy is just its source + metrics."""
from __future__ import annotations

import importlib.util
import json
import os
from dataclasses import asdict, dataclass


@dataclass
class PublishedStrategy:
    name: str
    author: str
    description: str
    source_path: str
    published_metrics: dict


class StrategyMarketplace:
    def __init__(self, registry_path: str = "marketplace_registry.json"):
        self.registry_path = registry_path
        self._load()

    def _load(self):
        if os.path.exists(self.registry_path):
            with open(self.registry_path) as f:
                self.entries = json.load(f)
        else:
            self.entries = []

    def _save(self):
        with open(self.registry_path, "w") as f:
            json.dump(self.entries, f, indent=2)

    def publish(self, strategy: PublishedStrategy) -> None:
        self.entries = [e for e in self.entries if e["name"] != strategy.name]
        self.entries.append(asdict(strategy))
        self._save()

    def list_strategies(self) -> list[dict]:
        return sorted(self.entries, key=lambda e: e["published_metrics"].get("sharpe_ratio", 0), reverse=True)

    def load_strategy_class(self, name: str, class_name: str):
        """Dynamically import a published strategy's Strategy subclass by name."""
        entry = next((e for e in self.entries if e["name"] == name), None)
        if entry is None:
            raise ValueError(f"No published strategy named {name!r}")
        spec = importlib.util.spec_from_file_location(name, entry["source_path"])
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return getattr(module, class_name)
