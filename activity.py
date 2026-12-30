"""SQL activity metadata. Never persist raw prompts or replies in the audit log."""

import csv
import io
from sqlalchemy import select
import database as d

fields = ["user_id", "role", "query", "reply", "source", "created_at"]


def append(row):
    with d.transaction() as db:
        db.execute(
            d.logs.insert().values(
                user_id=row["user_id"],
                role=row["role"],
                source=row["source"],
                query="[private]",
                reply="[private]",
                created_at=row["created_at"],
            )
        )


def read(limit=200):
    logs = d.logs
    # Suppress historical free text as well.
    stmt = (
        select(logs.c.role, logs.c.source, logs.c.created_at)
        .order_by(logs.c.id.desc())
        .limit(limit)
    )
    return [
        dict(row, user_id="[private]", query="[private]", reply="[private]")
        for row in reversed(d.rows(stmt))
    ]


def export():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(fields)
    for row in read(None):
        writer.writerow(
            [
                "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in (row[k] for k in fields)
            ]
        )
    return out.getvalue()
