"""#56 Payroll calculator: PF, ESI and TDS deductions plus a payslip, using
India's statutory formulas. Rates/slabs are parameters with FY2024-25 new-regime
defaults — like the tax module in investing-suite, update the defaults when
the Budget changes them rather than trusting them blindly.
"""
from __future__ import annotations

from dataclasses import dataclass

PF_EMPLOYEE_RATE_PCT = 12.0
PF_WAGE_CEILING = 15_000.0
ESI_EMPLOYEE_RATE_PCT = 0.75
ESI_ELIGIBILITY_CEILING = 21_000.0

# New tax regime FY2024-25 annual slabs (Rs)
TDS_SLABS = [
    (300_000, 0.0), (700_000, 5.0), (1_000_000, 10.0),
    (1_200_000, 15.0), (1_500_000, 20.0), (float("inf"), 30.0),
]


@dataclass
class Payslip:
    employee: str
    basic: float
    hra: float
    other_allowances: float
    gross: float
    pf_deduction: float
    esi_deduction: float
    monthly_tds: float
    net_pay: float


def compute_pf(basic: float) -> float:
    pf_wage = min(basic, PF_WAGE_CEILING)
    return round(pf_wage * PF_EMPLOYEE_RATE_PCT / 100, 2)


def compute_esi(gross: float) -> float:
    if gross > ESI_ELIGIBILITY_CEILING:
        return 0.0
    return round(gross * ESI_EMPLOYEE_RATE_PCT / 100, 2)


def annual_tds(annual_taxable_income: float, standard_deduction: float = 75_000.0) -> float:
    income = max(0.0, annual_taxable_income - standard_deduction)
    tax, lower = 0.0, 0.0
    for upper, rate in TDS_SLABS:
        if income > lower:
            taxed_in_slab = min(income, upper) - lower
            tax += taxed_in_slab * rate / 100
        lower = upper
        if income <= upper:
            break
    return round(tax, 2)


def generate_payslip(employee: str, basic: float, hra: float, other_allowances: float,
                      annual_ctc_for_tds: float) -> Payslip:
    gross = basic + hra + other_allowances
    pf = compute_pf(basic)
    esi = compute_esi(gross)
    monthly_tds = round(annual_tds(annual_ctc_for_tds) / 12, 2)
    net = round(gross - pf - esi - monthly_tds, 2)
    return Payslip(employee, basic, hra, other_allowances, round(gross, 2), pf, esi, monthly_tds, net)
