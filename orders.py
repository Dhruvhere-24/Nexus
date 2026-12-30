import hashlib
import secrets
from decimal import Decimal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

import database as d


class Item(BaseModel):
    product_id: str = Field(min_length=1, max_length=128)
    qty: int = Field(strict=True, gt=0, le=1000)


class Order(BaseModel):
    request_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{16,64}$")
    items: list[Item] = Field(min_length=1, max_length=100)
    total: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


def notify(db, uid, message):
    n = d.notifications
    if not db.scalar(
        select(n.c.id).where(
            n.c.user_id == uid, n.c.message == message, n.c.is_read == "false"
        )
    ):
        db.execute(
            n.insert().values(
                user_id=uid, message=message, is_read="false", created_at=d.now()
            )
        )


def checkout(uid, order):
    oid = "ORD" + str(100000000000 + secrets.randbelow(900000000000))
    tx = "NX" + secrets.token_hex(10)
    if order.request_id:
        tx = (
            "NX" + hashlib.sha256(f"{uid}:{order.request_id}".encode()).hexdigest()[:60]
        )
    now = d.now()
    with d.transaction() as db:
        if order.request_id:
            db.execute(
                select(d.accounts.c.user_id)
                .where(d.accounts.c.user_id == uid)
                .with_for_update()
            )
            if db.scalar(
                select(d.orders.c.order_id)
                .where(d.orders.c.transaction_id == tx)
                .with_for_update()
            ):
                raise HTTPException(
                    409, "Order already processed. Check notifications."
                )
        lines = []
        total = Decimal(0)
        seen = set()
        p = d.products
        for item in sorted(order.items, key=lambda x: x.product_id):
            pid = item.product_id
            row = (
                db.execute(select(p).where(p.c.product_id == pid).with_for_update())
                .mappings()
                .first()
            )
            if (
                pid.strip() != pid
                or pid in seen
                or not row
                or row["discount_price"] <= 0
                or row["is_active"].lower() != "true"
                or row["stock_quantity"] < item.qty
            ):
                raise HTTPException(409, "Invalid cart or insufficient stock.")
            seen.add(pid)
            price = row["discount_price"]
            total += price * item.qty
            db.execute(
                p.update()
                .where(p.c.product_id == pid)
                .values(stock_quantity=p.c.stock_quantity - item.qty)
            )
            lines.append(
                dict(order_id=oid, product_id=pid, qty=item.qty, unit_price=price)
            )
        if total != order.total:
            raise HTTPException(409, "Cart total changed. Refresh your cart.")
        common = dict(user_id=uid, order_id=oid, updated_at=now)
        db.execute(
            d.orders.insert().values(
                **common,
                status="Payment approved",
                tracking_id="",
                total=total,
                transaction_id=tx,
            )
        )
        db.execute(d.items.insert(), lines)
        db.execute(d.monitoring.insert().values(**common, status="Waiting for stock"))
        notify(db, uid, f"Order {oid} is confirmed.")
    return dict(
        approved=True, order_id=oid, transaction_id=tx, message="Payment approved"
    )


def update_status(oid, status):
    if status not in {
        "Shipping",
        "Out of stock",
        "Waiting for stock",
        "Dispatch",
        "Delivered",
    }:
        raise HTTPException(400, "Invalid status.")
    m, w = d.monitoring, d.watchers
    with d.transaction() as db:
        current = (
            db.execute(select(m).where(m.c.order_id == oid).with_for_update())
            .mappings()
            .first()
        )
        if not current:
            raise HTTPException(404, "Order not found.")
        if current["status"] == status:
            return "Order already has this status."
        now = d.now()
        db.execute(
            m.update().where(m.c.order_id == oid).values(status=status, updated_at=now)
        )
        watched = db.execute(
            w.update()
            .where(w.c.order_id == oid, w.c.user_id == current["user_id"])
            .values(last_status=status, updated_at=now)
        )
        if watched.rowcount:
            notify(
                db,
                current["user_id"],
                f"Order {oid} changed from {current['status']} to {status}.",
            )
    return f"{oid} updated to {status}."
