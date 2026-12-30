import csv
import secrets
from collections import Counter
from decimal import Decimal

from argon2 import PasswordHasher
from sqlalchemy import Numeric, select

import database as d

DEMO_HASH = "5cdccb2b88fc3f07bcb41f299929c70a840e5812f381008e8a0c06be6fcac7c5"
sources = [
    d.users,
    d.admins,
    d.products,
    d.orders,
    d.monitoring,
    d.notifications,
    d.watchers,
    d.escalations,
    d.memory,
    d.logs,
]


def migrate(folder):
    counts = {}
    with d.transaction() as db:
        for t in sources:
            if db.execute(select(t).limit(1)).first():
                raise RuntimeError(f"{t.name} already populated. Import cancelled.")
            with (folder / (t.name + ".csv")).open(
                encoding="utf-8-sig", newline=""
            ) as f:
                reader = csv.DictReader(f)
                keys = reader.fieldnames
                data = list(reader)
            for row in data:
                if t in (d.users, d.admins):
                    uid = row["user_id"]
                    db.execute(
                        d.accounts.insert().values(
                            user_id=uid,
                            normalized=uid.casefold(),
                            role="admin" if t is d.admins else "user",
                        )
                    )
                    if t is d.admins and row["password_hash"] == DEMO_HASH:
                        password = secrets.token_urlsafe(20)
                        if d.engine.url.database != "nexus_store_test":
                            with (d.ROOT / ".env").open("a", encoding="utf8") as out:
                                out.write("\nINITIAL_ADMIN_PASSWORD=" + password + "\n")
                        row["password_hash"] = PasswordHasher().hash(password)
                for k, v in row.items():
                    if isinstance(t.c[k].type, Numeric):
                        row[k] = Decimal(v)
                    elif isinstance(t.c[k].type, d.Integer):
                        row[k] = int(v)
                db.execute(t.insert().values(**row))
            expected = Counter(tuple(row[k] for k in keys) for row in data)
            actual = Counter(
                tuple(r) for r in db.execute(select(*(t.c[k] for k in keys)))
            )
            if expected != actual:
                raise ValueError("Verification failed: " + t.name)
            counts[t.name] = len(data)
    return counts


if __name__ == "__main__":
    print(migrate(d.ROOT / "Data"))
