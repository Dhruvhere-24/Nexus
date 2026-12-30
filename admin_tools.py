import re

from sqlalchemy import select

import database as d
from knowledge_base import KNOWLEDGE
from orders import notify, update_status
from user_tools import UserTools, audited


class AdminTools(UserTools):
    def __init__(self, user_id):
        super().__init__(user_id)
        if not d.rows(select(d.admins.c.user_id).where(d.admins.c.user_id == user_id)):
            raise PermissionError("Admin required")

    @audited
    def pending_orders(self) -> str:
        found = d.rows(select(d.monitoring).where(d.monitoring.c.status != "Delivered"))
        return "Pending orders: " + (", ".join(x["order_id"] for x in found) or "none")

    @audited
    def unshipped_orders(self) -> str:
        found = d.rows(
            select(d.monitoring).where(
                d.monitoring.c.status.in_(["Waiting for stock", "Out of stock"])
            )
        )
        return "Not shipped: " + (", ".join(x["order_id"] for x in found) or "none")

    @audited
    def completed_today(self) -> str:
        m = d.monitoring
        return "Completed today: " + str(
            len(
                d.rows(
                    select(m.c.order_id).where(
                        m.c.status == "Delivered",
                        m.c.updated_at.startswith(d.now()[:10]),
                    )
                )
            )
        )

    @audited
    def notify_delayed_customers(self) -> str:
        m = d.monitoring
        with d.transaction() as db:
            delayed = (
                db.execute(
                    select(m)
                    .where(m.c.status.in_(["Delayed", "Out of stock"]))
                    .with_for_update()
                )
                .mappings()
                .all()
            )
            for row in delayed:
                notify(
                    db,
                    row["user_id"],
                    f"Update: {row['order_id']} is delayed. We are working on it.",
                )
        return f"Processed {len(delayed)} delayed order(s)."

    @audited
    def order_status_dashboard(self) -> str:
        return "Order monitoring: " + "; ".join(
            f"{x['order_id']} - {x['status']}" for x in d.rows(select(d.monitoring))
        )

    @audited
    def update_order_status(self, order_id: str, status: str) -> str:
        return update_status(order_id, status)

    @audited
    def list_knowledge_files(self) -> str:
        return "RAG files: " + ", ".join(p.name for p in KNOWLEDGE.glob("*.txt"))

    def functions(self):
        return super().functions() + [
            self.pending_orders,
            self.unshipped_orders,
            self.completed_today,
            self.order_status_dashboard,
            self.list_knowledge_files,
        ]

    def command(self, message):
        if message.strip().lower() == "notify delayed customers":
            return self.notify_delayed_customers()
        match = re.fullmatch(
            r"update (ORD\d+) to (Shipping|Waiting for stock|Out of stock|Dispatch|Delivered)",
            message.strip(),
        )
        if match:
            return self.update_order_status(*match.groups())
        return super().command(message)

    def local_reply(self, message, context):
        msg = message.lower()
        if "pending" in msg:
            return self.pending_orders()
        if "not shipped" in msg or "haven't been shipped" in msg:
            return self.unshipped_orders()
        if "completed today" in msg:
            return self.completed_today()
        if "dashboard" in msg or "monitor" in msg:
            return self.order_status_dashboard()
        return super().local_reply(message, context)
