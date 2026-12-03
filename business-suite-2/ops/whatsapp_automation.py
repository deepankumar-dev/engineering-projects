"""#58 WhatsApp business automation: catalog message templating and an order
status state machine. Actually sending needs the WhatsApp Business Cloud API
(Meta) with a verified number — this builds the message payloads and tracks
state; wire the send call in where marked.
"""
from __future__ import annotations

from dataclasses import dataclass, field

ORDER_STATES = ["placed", "confirmed", "packed", "shipped", "delivered", "cancelled"]
VALID_TRANSITIONS = {
    "placed": {"confirmed", "cancelled"},
    "confirmed": {"packed", "cancelled"},
    "packed": {"shipped", "cancelled"},
    "shipped": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}

STATUS_MESSAGES = {
    "confirmed": "Your order #{order_id} has been confirmed! We'll notify you once it ships.",
    "packed": "Your order #{order_id} has been packed and is ready for dispatch.",
    "shipped": "Your order #{order_id} is on its way! Track it here: {tracking_link}",
    "delivered": "Your order #{order_id} has been delivered. Thanks for shopping with us!",
    "cancelled": "Your order #{order_id} has been cancelled. Contact us if this was unexpected.",
}


@dataclass
class WhatsAppOrder:
    order_id: str
    customer_phone: str
    status: str = "placed"

    def transition(self, new_status: str) -> str:
        if new_status not in VALID_TRANSITIONS.get(self.status, set()):
            raise ValueError(f"Cannot go from {self.status!r} to {new_status!r}")
        self.status = new_status
        message = STATUS_MESSAGES.get(new_status, "").format(order_id=self.order_id, tracking_link="https://track.example.com")
        # Extension point: whatsapp_client.send_template(self.customer_phone, message)
        return message


def build_catalog_message(products: list[dict]) -> str:
    lines = ["Here's what we have in stock today:"]
    for p in products:
        lines.append(f"- {p['name']}: Rs {p['price']:.2f}")
    lines.append("Reply with the item name to order!")
    return "\n".join(lines)
