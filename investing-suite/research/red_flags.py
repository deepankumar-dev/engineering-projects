"""#34 Red flag detector: Beneish M-score (earnings manipulation risk) and
Altman Z-score (bankruptcy risk), both standard published formulas."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class BeneishInputs:
    receivables_t: float
    receivables_t1: float
    sales_t: float
    sales_t1: float
    cogs_t: float
    cogs_t1: float
    current_assets_t: float
    current_assets_t1: float
    ppe_t: float
    ppe_t1: float
    securities_t: float
    securities_t1: float
    total_assets_t: float
    total_assets_t1: float
    depreciation_t: float
    depreciation_t1: float
    sga_t: float
    sga_t1: float
    net_income_t: float
    cfo_t: float
    total_liabilities_t: float
    total_liabilities_t1: float


def beneish_m_score(x: BeneishInputs) -> dict:
    dsri = (x.receivables_t / x.sales_t) / (x.receivables_t1 / x.sales_t1)
    gmi = ((x.sales_t1 - x.cogs_t1) / x.sales_t1) / ((x.sales_t - x.cogs_t) / x.sales_t)
    aqi = (1 - (x.current_assets_t + x.ppe_t + x.securities_t) / x.total_assets_t) / \
          (1 - (x.current_assets_t1 + x.ppe_t1 + x.securities_t1) / x.total_assets_t1)
    sgi = x.sales_t / x.sales_t1
    depi = (x.depreciation_t1 / (x.depreciation_t1 + x.ppe_t1)) / (x.depreciation_t / (x.depreciation_t + x.ppe_t))
    sgai = (x.sga_t / x.sales_t) / (x.sga_t1 / x.sales_t1)
    lvgi = (x.total_liabilities_t / x.total_assets_t) / (x.total_liabilities_t1 / x.total_assets_t1)
    tata = (x.net_income_t - x.cfo_t) / x.total_assets_t

    m_score = (-4.84 + 0.92 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi
               + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi)

    return {"m_score": round(m_score, 3), "likely_manipulator": m_score > -1.78,
            "components": {"dsri": round(dsri, 3), "gmi": round(gmi, 3), "aqi": round(aqi, 3),
                            "sgi": round(sgi, 3), "depi": round(depi, 3), "sgai": round(sgai, 3),
                            "lvgi": round(lvgi, 3), "tata": round(tata, 3)}}


@dataclass
class AltmanInputs:
    working_capital: float
    retained_earnings: float
    ebit: float
    market_value_equity: float
    sales: float
    total_assets: float
    total_liabilities: float


def altman_z_score(x: AltmanInputs) -> dict:
    a = x.working_capital / x.total_assets
    b = x.retained_earnings / x.total_assets
    c = x.ebit / x.total_assets
    d = x.market_value_equity / x.total_liabilities
    e = x.sales / x.total_assets

    z = 1.2 * a + 1.4 * b + 3.3 * c + 0.6 * d + 1.0 * e

    if z > 2.99:
        zone = "safe"
    elif z > 1.81:
        zone = "grey"
    else:
        zone = "distress"

    return {"z_score": round(z, 3), "zone": zone}
