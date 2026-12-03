"""#36 Sector thesis builder and #45 research note generator: both assemble a
structured report from this suite's other analysis functions (comps, DCF,
screener, moat score, macro snapshot). Output is a structured dict/markdown —
plug an LLM in at the end to turn the structured findings into flowing prose
if you want a written narrative rather than a data-backed outline.
"""
from __future__ import annotations

from datetime import date

from research.dcf import DcfResult
from research.moat_analysis import MoatScore
from research.peer_comparison import build_comps_table
from research.statement_screener import fetch_fundamentals


def build_research_note(symbol: str, comps_symbols: list[str], moat_score: MoatScore | None = None,
                         dcf_result: DcfResult | None = None) -> str:
    fundamentals = fetch_fundamentals(symbol)
    comps = build_comps_table(comps_symbols)

    lines = [f"# Research Note: {symbol}", f"_Generated {date.today().isoformat()}_", ""]
    lines.append("## Fundamentals")
    lines.append(f"- ROE: {fundamentals.roe_pct}%")
    lines.append(f"- Debt/Equity: {fundamentals.debt_to_equity}")
    lines.append(f"- Revenue growth: {fundamentals.revenue_growth_pct}%")
    lines.append(f"- Profit margin: {fundamentals.profit_margin_pct}%")
    lines.append("")

    lines.append("## Peer Comparison")
    for c in comps:
        lines.append(f"- {c['symbol']}: P/E {c.get('pe_ratio')}, P/B {c.get('pb_ratio')}, ROE {c.get('roe_pct')}%")
    lines.append("")

    if moat_score:
        lines.append("## Competitive Moat")
        lines.append(f"- Strength: {moat_score.moat_strength}")
        lines.append(f"- Categories present: {', '.join(moat_score.categories_present) or 'none detected'}")
        lines.append("")

    if dcf_result:
        lines.append("## DCF Valuation")
        lines.append(f"- Enterprise value: {dcf_result.enterprise_value:,.0f}")
        lines.append(f"- Equity value: {dcf_result.equity_value:,.0f}")
        if dcf_result.value_per_share:
            lines.append(f"- Value per share: {dcf_result.value_per_share:,.2f}")

    return "\n".join(lines)


def build_sector_thesis(sector_name: str, symbols: list[str], narrative_hooks: list[str] | None = None) -> str:
    comps = build_comps_table(symbols)
    avg_roe = sum(c["roe_pct"] for c in comps if c.get("roe_pct")) / max(1, sum(1 for c in comps if c.get("roe_pct")))

    lines = [f"# Sector Thesis: {sector_name}", f"_Generated {date.today().isoformat()}_", ""]
    lines.append(f"Universe: {', '.join(symbols)}")
    lines.append(f"Average ROE across universe: {avg_roe:.1f}%")
    lines.append("")
    lines.append("## Company Snapshot")
    for c in comps:
        lines.append(f"- {c['symbol']}: P/E {c.get('pe_ratio')}, ROE {c.get('roe_pct')}%, "
                      f"revenue growth {c.get('revenue_growth_pct')}%")
    if narrative_hooks:
        lines.append("")
        lines.append("## Thesis Points")
        for hook in narrative_hooks:
            lines.append(f"- {hook}")
    return "\n".join(lines)
