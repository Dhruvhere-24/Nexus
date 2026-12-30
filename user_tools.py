import logging
import re
from functools import wraps

from sqlalchemy import select

import database as d


def audited(fn):
    @wraps(fn)
    def run(self, *args, **kwargs):
        outcome = "error"
        try:
            result = fn(self, *args, **kwargs)
            outcome = "denied" if result.startswith("Order not found") else "ok"
            return result
        except Exception as exc:
            logging.warning("Tool %s failed: %s", fn.__name__, type(exc).__name__)
            return (
                "Unable to complete that action. Check its status before trying again."
            )
        finally:
            try:
                with d.transaction() as db:
                    db.execute(
                        d.audit.insert().values(
                            user_id=self.user_id,
                            tool=fn.__name__,
                            outcome=outcome,
                            created_at=d.now(),
                        )
                    )
            except Exception:
                logging.error("Tool audit unavailable")

    return run


class UserTools:
    def __init__(self, user_id):
        self.user_id = user_id

    @audited
    def recommend_products(self, preference: str) -> str:
        """Find matching products from the active catalog."""
        products = d.catalog()
        words = preference.lower().split()
        matches = [
            p
            for p in products
            if any(
                word
                in (p["product_name"] + p["description"] + p["category_id"]).lower()
                for word in words
            )
        ]
        return "Recommended: " + ", ".join(
            p["product_name"] for p in (matches or products)[:3]
        )

    def _order(self, db, oid):
        m = d.monitoring
        return (
            db.execute(
                select(m)
                .where(m.c.order_id == oid.upper(), m.c.user_id == self.user_id)
                .with_for_update()
            )
            .mappings()
            .first()
        )

    @audited
    def track_order(self, order_id: str) -> str:
        """Get the authenticated user's current shipment status."""
        with d.transaction() as db:
            order = self._order(db, order_id)
            if not order:
                return "Order not found for your account."
            return f"Order {order['order_id']} status: {order['status']}. Last updated: {order['updated_at']}."

    @audited
    def follow_up(self, order_id: str) -> str:
        with d.transaction() as db:
            order = self._order(db, order_id)
            if not order:
                return "Order not found for your account."
            oid = order["order_id"]
            w = d.watchers
            if not db.scalar(
                select(w.c.order_id).where(
                    w.c.order_id == oid, w.c.user_id == self.user_id
                )
            ):
                db.execute(
                    w.insert().values(
                        user_id=self.user_id,
                        order_id=oid,
                        last_status=order["status"],
                        created_at=d.now(),
                        updated_at=d.now(),
                    )
                )
            return f"I am following order {oid}. Current status is {order['status']}. I will notify you when it changes."

    @audited
    def request_refund(self, order_id: str, reason: str = "Refund requested") -> str:
        with d.transaction() as db:
            order = self._order(db, order_id)
            if not order:
                return "Order not found for your account."
            oid = order["order_id"]
            e = d.escalations
            if db.scalar(
                select(e.c.id).where(
                    e.c.user_id == self.user_id,
                    e.c.refund_order == oid,
                    e.c.status == "open",
                )
            ):
                return "Your refund request is already open."
            db.execute(
                e.insert().values(
                    user_id=self.user_id,
                    refund_order=oid,
                    message=f"Refund request for {oid}: {reason[:1000]}",
                    status="open",
                    created_at=d.now(),
                )
            )
            return "Your refund request has been sent to our support team."

    def functions(self):
        # The model never receives write capabilities.
        return [self.recommend_products, self.track_order]

    def command(self, message):
        match = re.fullmatch(
            r"(?:please )?(?:i (?:want|need) (?:a )?)?(?:request (?:a )?)?(refund|follow[ -]up|notify me|update me|track)(?: (?:for|on|about))?(?: my)?(?: order)? (ORD\d+)[.!]?",
            message.strip(),
            re.I,
        )
        if match:
            action, oid = match.groups()
            if action.lower() == "refund":
                return self.request_refund(oid, message)
            if action.lower() == "track":
                return self.track_order(oid)
            return self.follow_up(oid)
        if re.search(
            r"\b(policy|eligible|eligibility|how long|when|rules)\b", message, re.I
        ) and re.search(r"refund|money back", message, re.I):
            return None
        if re.search(
            r"\b(refund|money back|notify me|follow[ -]up|update me)\b", message, re.I
        ):
            return 'No action taken. To submit a request, type "refund ORD123" or "notify me ORD123" with your order ID.'
        if re.search(r"\b(track|order status|where is my order)\b", message, re.I):
            oid = re.search(r"\bORD\d+\b", message, re.I)
            return (
                self.track_order(oid.group()) if oid else "Please share your order ID."
            )

    def local_reply(self, message, context):
        if re.search("complaint|return|paise|policy|refund|money back", message, re.I):
            return context
        if re.search(r"\b(human|agent)\b", message, re.I):
            return "For refund support, type refund followed by your order ID."
        return self.recommend_products(message) + "\n\n" + context
