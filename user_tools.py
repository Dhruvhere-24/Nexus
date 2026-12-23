import csv
import re
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).parent / "Data"


def rows(name):
    path = DATA / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def append(name, row):
    with (DATA / name).open("a", encoding="utf-8", newline="") as file:
        csv.DictWriter(file, fieldnames=row.keys()).writerow(row)


def write_rows(name, fieldnames, data):
    with (DATA / name).open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)


class UserTools:
    def __init__(self, user_id):
        self.user_id = user_id

    def recommend_products(self, preference: str) -> str:
        words = preference.lower().split()
        products = rows("products.csv")
        found = [
            product["product_name"]
            for product in products
            if any(
                word in (
                    product["product_name"]
                    + product["description"]
                    + product["category_id"]
                ).lower()
                for word in words
            )
        ][:3]

        if not found:
            found = [product["product_name"] for product in products[:3]]

        return "Recommended: " + ", ".join(found)

    def _monitoring_order(self, order_id: str):
        return next(
            (
                row
                for row in rows("monitoring.csv")
                if row["order_id"].upper() == order_id.upper()
                and row["user_id"] == self.user_id
            ),
            None,
        )

    def track_order(self, order_id: str) -> str:
        """Track an order using Data/monitoring.csv."""
        order = self._monitoring_order(order_id)
        if not order:
            return "Order not found for your account. Please check the order ID."

        return (
            f"Order {order['order_id']} status: {order['status']}. "
            f"Last updated: {order['updated_at']}."
        )

    def follow_up(self, order_id: str) -> str:
        """Watch an order and notify the user when monitoring.csv status changes."""
        order = self._monitoring_order(order_id)
        if not order:
            return "Order not found for your account. Please check the order ID."

        watchers = rows("follow_ups.csv")
        existing = next(
            (
                row
                for row in watchers
                if row["user_id"] == self.user_id
                and row["order_id"] == order["order_id"]
            ),
            None,
        )
        now = datetime.now(timezone.utc).isoformat()

        if existing:
            existing["last_status"] = order["status"]
            existing["updated_at"] = now
        else:
            watchers.append(
                {
                    "user_id": self.user_id,
                    "order_id": order["order_id"],
                    "last_status": order["status"],
                    "created_at": now,
                    "updated_at": now,
                }
            )

        write_rows(
            "follow_ups.csv",
            ["user_id", "order_id", "last_status", "created_at", "updated_at"],
            watchers,
        )

        return (
            f"I am following order {order['order_id']}. Current status is "
            f"{order['status']}. I will notify you on the website when it changes."
        )

    def request_refund(self, order_id: str, reason: str = "Refund requested") -> str:
        """Create a refund escalation only for an order owned by this user."""
        order = self._monitoring_order(order_id)
        if not order:
            return "I could not find that order on your account. Please check the order ID."

        escalations = rows("escalations.csv")
        marker = f"Refund request for {order['order_id']}"
        duplicate = any(
            row["user_id"] == self.user_id
            and marker.lower() in row["message"].lower()
            and row["status"].lower() == "open"
            for row in escalations
        )

        if not duplicate:
            append(
                "escalations.csv",
                {
                    "user_id": self.user_id,
                    "message": f"{marker}: {reason.strip() or 'Refund requested'}",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "status": "open",
                },
            )

        return (
            "Your refund request has been sent to our support team. "
            "A team member will contact you shortly with the next steps."
        )

    def resolve_complaint(self, details: str) -> str:
        return (
            "I can help with your complaint. Returns are accepted within 7 days "
            "for eligible unused items. Share the order ID for order-specific help."
        )

    def escalate_to_human(self, issue: str) -> str:
        return (
            "I can help route refund requests to the support team. "
            "If you want a refund, please share the order ID."
        )

    def functions(self):
        return [
            self.recommend_products,
            self.track_order,
            self.follow_up,
            self.request_refund,
            self.resolve_complaint,
            self.escalate_to_human,
        ]

    def local_reply(self, message, context):
        msg = message.lower()
        order_match = re.search(r"\bORD\d+\b", message, re.IGNORECASE)
        order_id = order_match.group(0).upper() if order_match else None

        refund_words = ("refund", "money back", "return my money")
        follow_words = ("follow up", "follow-up", "notify me", "update me")
        track_words = ("track", "where is my order", "order status")

        if any(word in msg for word in refund_words):
            if not order_id:
                return "Please share your order ID so I can send the refund request to the support team."
            return self.request_refund(order_id, message)

        if any(word in msg for word in follow_words):
            if not order_id:
                return "Please share your order ID so I can follow its status for you."
            return self.follow_up(order_id)

        if any(word in msg for word in track_words):
            if not order_id:
                return "Please share your order ID so I can check monitoring for you."
            return self.track_order(order_id)

        if "complaint" in msg or "return" in msg:
            return self.resolve_complaint(message)

        if "human" in msg or "agent" in msg:
            return self.escalate_to_human(message)

        return self.recommend_products(message) + "\n\n" + context
