"""Admin-only activity with redaction before storage and display."""

import re

import csv
import io
from sqlalchemy import select
import database as d

fields = ["user_id", "role", "query", "reply", "source", "created_at"]


SENSITIVE = re.compile(
    r"(?i)\b(?:password|passcode|otp|pin|cvv|api[ _-]?key|(?:access[ _-]?)?token|secret|bearer|authorization|nexus_session)\b"
    r"|(?:sk-|ghp_|AKIA)[A-Za-z0-9_-]{12,}|://\S+:\S+@"
)
CONTACT = re.compile(r"[\w.+-]+@[\w.-]+|(?<![\w])\+?(?:\d[ .()-]?){9,18}\d(?!\w)")


def redact(value):
    if not value or value == "[private]":
        return "Text unavailable"
    if SENSITIVE.search(value):
        return "Sensitive content hidden"
    return CONTACT.sub("[redacted]", value)


def append(row):
    with d.transaction() as db:
        db.execute(
            d.logs.insert().values(
                user_id=row["user_id"],
                role=row["role"],
                source=row["source"],
                query=redact(row.get("query")),
                reply=redact(row.get("reply")),
                created_at=row["created_at"],
            )
        )


def read(limit=None):
    logs = d.logs
    stmt = select(logs).order_by(logs.c.id.desc()).limit(limit)
    return [
        dict(
            row,
            user_id=CONTACT.sub("[redacted]", row["user_id"]),
            query=redact(row["query"]),
            reply=redact(row["reply"]),
            source=redact(row["source"]),
        )
        for row in d.rows(stmt)
    ]


def export():
    out = io.StringIO(newline="")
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
