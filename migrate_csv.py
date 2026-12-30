import csv
import argparse
from pathlib import Path
from collections import Counter
from decimal import Decimal

from argon2 import PasswordHasher
from sqlalchemy import Numeric, select

import database as d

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
]


def migrate(folder, tables=None):
    counts = {}
    with d.transaction() as db:
        for t in tables or sources:
            if db.execute(select(t).limit(1)).first():
                raise RuntimeError(f"{t.name} already populated. Import cancelled.")
            with (folder / (t.name + ".csv")).open(
                encoding="utf-8-sig", newline=""
            ) as f:
                reader = csv.DictReader(f)
                keys = reader.fieldnames
                if t is d.escalations and "product_names" in keys:
                    keys = [key for key in keys if key in t.c]
                data = list(reader)
            for row in data:
                if t is d.escalations:
                    row.pop("product_names", None)
                    row.pop("total", None)
                    if "refund_order" in row and not row["refund_order"]:
                        row["refund_order"] = None
                if t in (d.users, d.admins):
                    uid = row["user_id"]
                    db.execute(
                        d.accounts.insert().values(
                            user_id=uid,
                            normalized=uid.casefold(),
                            role="admin" if t is d.admins else "user",
                        )
                    )
                    if t is d.admins:
                        # Historical admin hashes may have been published.
                        from getpass import getpass

                        password = getpass(
                            "New password for imported administrator " + uid + ": "
                        )
                        if not 10 <= len(password) <= 256 or password != getpass(
                            "Confirm: "
                        ):
                            raise ValueError("Invalid admin credentials")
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
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--legacy", type=Path, help="Trusted directory containing all nine CSV files"
    )
    args = parser.parse_args()
    print(
        migrate(args.legacy) if args.legacy else migrate(d.ROOT / "Data", [d.products])
    )
