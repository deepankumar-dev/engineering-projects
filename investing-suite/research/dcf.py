"""#29 DCF valuation tool: projects free cash flows, discounts to present value,
and builds a sensitivity table over discount rate x terminal growth rate."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DcfResult:
    projected_fcf: list[float]
    pv_of_fcf: list[float]
    terminal_value: float
    pv_of_terminal_value: float
    enterprise_value: float
    equity_value: float
    value_per_share: float | None


def project_fcf(base_fcf: float, growth_rate_pct: float, years: int) -> list[float]:
    return [round(base_fcf * (1 + growth_rate_pct / 100) ** y, 2) for y in range(1, years + 1)]


def discount_cash_flows(cash_flows: list[float], discount_rate_pct: float) -> list[float]:
    r = discount_rate_pct / 100
    return [round(cf / (1 + r) ** (i + 1), 2) for i, cf in enumerate(cash_flows)]


def terminal_value(final_year_fcf: float, discount_rate_pct: float, terminal_growth_pct: float) -> float:
    r, g = discount_rate_pct / 100, terminal_growth_pct / 100
    if r <= g:
        raise ValueError("discount rate must exceed terminal growth rate")
    return round(final_year_fcf * (1 + g) / (r - g), 2)


def run_dcf(base_fcf: float, growth_rate_pct: float, years: int, discount_rate_pct: float,
            terminal_growth_pct: float, net_debt: float = 0.0, shares_outstanding: float | None = None) -> DcfResult:
    fcfs = project_fcf(base_fcf, growth_rate_pct, years)
    pv_fcfs = discount_cash_flows(fcfs, discount_rate_pct)
    tv = terminal_value(fcfs[-1], discount_rate_pct, terminal_growth_pct)
    pv_tv = round(tv / (1 + discount_rate_pct / 100) ** years, 2)

    enterprise_value = round(sum(pv_fcfs) + pv_tv, 2)
    equity_value = round(enterprise_value - net_debt, 2)
    value_per_share = round(equity_value / shares_outstanding, 2) if shares_outstanding else None

    return DcfResult(fcfs, pv_fcfs, tv, pv_tv, enterprise_value, equity_value, value_per_share)


def sensitivity_table(base_fcf: float, growth_rate_pct: float, years: int, net_debt: float,
                       shares_outstanding: float, discount_rates_pct: list[float],
                       terminal_growth_rates_pct: list[float]) -> dict[float, dict[float, float]]:
    table = {}
    for dr in discount_rates_pct:
        row = {}
        for tg in terminal_growth_rates_pct:
            if dr <= tg:
                row[tg] = None
                continue
            result = run_dcf(base_fcf, growth_rate_pct, years, dr, tg, net_debt, shares_outstanding)
            row[tg] = result.value_per_share
        table[dr] = row
    return table
