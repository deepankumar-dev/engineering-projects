"""#66 Document automation: generates quotes, proposals and agreements from
templates — plain Python string templates, no external service required."""
from __future__ import annotations

from datetime import date

QUOTE_TEMPLATE = """QUOTATION
Date: {date}
To: {client_name}

{line_items}

Total: Rs {total:,.2f}
Valid for {validity_days} days from the date above.
"""

PROPOSAL_TEMPLATE = """PROPOSAL: {title}
Prepared for: {client_name}
Date: {date}

Overview
--------
{overview}

Scope of Work
-------------
{scope}

Investment: Rs {price:,.2f}
"""

AGREEMENT_TEMPLATE = """SERVICE AGREEMENT

This agreement is made between {party_a} ("Service Provider") and {party_b} ("Client")
on {date}, for the following scope: {scope}.

Fees: Rs {fee:,.2f}, payable {payment_terms}.
Term: {term}.
"""


def generate_quote(client_name: str, line_items: list[tuple[str, float]], validity_days: int = 15) -> str:
    total = sum(price for _, price in line_items)
    items_text = "\n".join(f"- {name}: Rs {price:,.2f}" for name, price in line_items)
    return QUOTE_TEMPLATE.format(date=date.today().isoformat(), client_name=client_name,
                                  line_items=items_text, total=total, validity_days=validity_days)


def generate_proposal(title: str, client_name: str, overview: str, scope: str, price: float) -> str:
    return PROPOSAL_TEMPLATE.format(title=title, client_name=client_name, date=date.today().isoformat(),
                                     overview=overview, scope=scope, price=price)


def generate_agreement(party_a: str, party_b: str, scope: str, fee: float,
                        payment_terms: str = "monthly in advance", term: str = "12 months") -> str:
    return AGREEMENT_TEMPLATE.format(party_a=party_a, party_b=party_b, date=date.today().isoformat(),
                                      scope=scope, fee=fee, payment_terms=payment_terms, term=term)
