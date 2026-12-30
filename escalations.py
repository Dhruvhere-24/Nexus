"""Refund review queue. MariaDB owns decisions, CSV is a private snapshot."""

import csv
import io
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError

import database as d
from orders import notify

path = (
    d.ROOT
    / "Data"
    / ("escalations.test.csv" if os.getenv("NEXUS_TEST") == "1" else "escalations.csv")
)
lock = Lock()
fields = [
    "id",
    "user_id",
    "refund_order",
    "product_names",
    "total",
    "message",
    "created_at",
    "status",
]


def queue():
    e, o, i, p = d.escalations, d.orders, d.items, d.products
    names = (
        select(func.group_concat(p.c.product_name))
        .select_from(i.join(p))
        .where(i.c.order_id == o.c.order_id)
        .correlate(o)
        .scalar_subquery()
    )
    return d.rows(
        select(e, o.c.total, names.label("product_names"))
        .select_from(
            e.outerjoin(
                o, (e.c.refund_order == o.c.order_id) & (e.c.user_id == o.c.user_id)
            )
        )
        .order_by((e.c.status == "open").desc(), e.c.id.desc())
    )


def export():
    result = io.StringIO(newline="")
    writer = csv.writer(result)
    writer.writerow(fields)
    for row in queue():
        values = []
        for key in fields:
            value = row[key]
            if isinstance(value, str) and value.lstrip().startswith(
                ("=", "+", "-", "@")
            ):
                value = "'" + value
            values.append(value)
        writer.writerow(values)
    return result.getvalue()


def sync():
    # Never undo an accepted request because a spreadsheet has the file open.
    with lock:
        temp = None
        try:
            path.parent.mkdir(exist_ok=True)
            if path.exists():
                with path.open(encoding="utf-8-sig", newline="") as source:
                    rows = csv.reader(source)
                    if next(rows, None) != fields and any(rows):
                        logging.warning(
                            "Legacy escalation CSV preserved. Archive it before syncing."
                        )
                        return False
            content = export()
            with NamedTemporaryFile(
                mode="w",
                dir=path.parent,
                suffix=".tmp",
                delete=False,
                encoding="utf-8-sig",
                newline="",
            ) as output:
                temp = Path(output.name)
                output.write(content)
            temp.replace(path)
            return True
        except (OSError, UnicodeError, csv.Error, SQLAlchemyError):
            logging.warning("Escalation CSV refresh deferred")
            return False
        finally:
            if temp and temp.exists():
                try:
                    temp.unlink()
                except OSError:
                    logging.warning("Could not remove temporary CSV")


def decide(ticket, status, admin):
    e = d.escalations
    if status not in ("approved", "rejected"):
        raise HTTPException(400, "Choose approved or rejected.")
    with d.transaction() as db:
        row = (
            db.execute(select(e).where(e.c.id == ticket).with_for_update())
            .mappings()
            .first()
        )
        if not row:
            raise HTTPException(404, "Request not found.")
        if row["status"] != "open":
            raise HTTPException(409, "This request has already been reviewed.")
        oid = row["refund_order"]
        subject = f"Refund request for {oid}" if oid else f"Support request #{ticket}"
        db.execute(e.update().where(e.c.id == ticket).values(status=status))
        db.execute(
            d.audit.insert().values(
                user_id=admin,
                tool=f"escalation:{ticket}",
                outcome=status,
                created_at=d.now(),
            )
        )
        note = (
            " Payment processing is separate." if oid and status == "approved" else ""
        )
        notify(db, row["user_id"], f"{subject} was {status}.{note}")
    return {"status": status, "synced": sync()}


if __name__ == "__main__":
    if not sync():
        raise SystemExit("CSV refresh failed. Check file access and legacy data.")
