"""#50 Receivables chaser: finds overdue invoices and drafts follow-up
messages with escalating tone. Actually sending over WhatsApp/email needs the
WhatsApp Business API / an SMTP account — this generates the message content
and schedule; wire either send API in at the point marked below."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class Invoice:
    invoice_no: str
    customer_name: str
    amount_due: float
    due_date: date

    @property
    def days_overdue(self) -> int:
        return max(0, (date.today() - self.due_date).days)


TEMPLATES = {
    "gentle": "Hi {name}, a friendly reminder that invoice {invoice_no} for Rs {amount:,.2f} was due on {due_date}. "
              "Could you let us know when we can expect payment?",
    "firm": "Hi {name}, invoice {invoice_no} for Rs {amount:,.2f} is now {days} days overdue. "
            "Please arrange payment at the earliest to avoid any disruption to service.",
    "final": "Hi {name}, this is a final notice for invoice {invoice_no} (Rs {amount:,.2f}), "
             "now {days} days overdue. Please settle immediately or contact us to discuss a payment plan.",
}


def draft_reminder(invoice: Invoice) -> dict:
    days = invoice.days_overdue
    tone = "final" if days > 30 else "firm" if days > 14 else "gentle"
    message = TEMPLATES[tone].format(
        name=invoice.customer_name, invoice_no=invoice.invoice_no,
        amount=invoice.amount_due, due_date=invoice.due_date.isoformat(), days=days,
    )
    # Extension point: send via WhatsApp Business API or SMTP here, e.g.
    #   whatsapp_client.send_message(customer_phone, message)
    return {"invoice_no": invoice.invoice_no, "tone": tone, "days_overdue": days, "message": message}


def chase_overdue_invoices(invoices: list[Invoice]) -> list[dict]:
    overdue = [i for i in invoices if i.days_overdue > 0]
    return [draft_reminder(i) for i in sorted(overdue, key=lambda i: i.days_overdue, reverse=True)]
