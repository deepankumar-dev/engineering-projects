"""A shared call counter so one orchestrator run cannot spend unbounded free-tier quota."""

from __future__ import annotations

from reelfactory.providers.llm.base import LLMBudgetExceeded, LLMProvider


class CallBudget:
    def __init__(self, max_calls: int) -> None:
        self.max_calls = max_calls
        self.used = 0

    def spend(self) -> None:
        if self.used >= self.max_calls:
            raise LLMBudgetExceeded(f"LLM call budget of {self.max_calls} calls for this run is spent")
        self.used += 1


class BudgetedProvider:
    """Wraps a provider; every `generate` call (retries included) costs one unit of the shared budget."""

    def __init__(self, inner: LLMProvider, budget: CallBudget) -> None:
        self._inner = inner
        self._budget = budget
        self.name = inner.name

    def generate(self, prompt: str, timeout_sec: float) -> str:
        self._budget.spend()
        return self._inner.generate(prompt, timeout_sec)
