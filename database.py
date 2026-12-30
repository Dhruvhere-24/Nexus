import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import (
    Column,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    select,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parent
config = dotenv_values(
    ROOT / (".env.test" if os.getenv("NEXUS_TEST") == "1" else ".env")
)
engine = create_engine(
    config["DATABASE_URL"],
    pool_pre_ping=True,
    pool_recycle=1800,
    hide_parameters=True,
    pool_timeout=5,
    connect_args={
        "connect_timeout": 5,
        "read_timeout": 10,
        "write_timeout": 10,
        "init_command": "SET SESSION innodb_lock_wait_timeout=5",
    },
)
transaction = sessionmaker(engine).begin
metadata = MetaData()


def table(name, *columns):
    return Table(
        name,
        metadata,
        *columns,
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_bin",
    )


def key():
    return Column("id", Integer, primary_key=True)


def field(name, kind=String(128), **kw):
    return Column(name, kind, nullable=False, **kw)


def uid():
    return Column(
        "user_id",
        String(128),
        ForeignKey("accounts.user_id"),
        nullable=False,
        index=True,
    )


def oid():
    return Column(
        "order_id",
        String(128),
        ForeignKey("orders.order_id"),
        nullable=False,
        index=True,
    )


def created():
    return field("created_at")


def updated():
    return field("updated_at")


def now():
    return datetime.now(timezone.utc).isoformat()


accounts = table(
    "accounts",
    field("user_id", primary_key=True),
    field("normalized", String(384), unique=True),
    field("role"),
)


def credentials(name):
    return table(
        name,
        uid(),
        field("password_hash", String(255)),
        created(),
        UniqueConstraint("user_id"),
    )


users = credentials("users")
admins = credentials("admins")
sessions = table(
    "sessions",
    field("digest", primary_key=True),
    uid(),
    field("expires", Integer, index=True),
)
products = table(
    "products",
    field("product_id", primary_key=True),
    field("category_id", index=True),
    field("product_name", Text),
    field("brand"),
    field("description", Text),
    field("price", Numeric(14, 2)),
    field("discount_price", Numeric(14, 2)),
    field("stock_quantity", Integer),
    field("image_url", Text),
    field("rating", Numeric(4, 2)),
    field("total_reviews", Integer),
    field("is_active"),
    created(),
)
orders = table(
    "orders",
    field("order_id", primary_key=True),
    uid(),
    field("status"),
    field("tracking_id"),
    updated(),
    Column("total", Numeric(14, 2)),
    Column("transaction_id", String(64), unique=True),
)
items = table(
    "order_items",
    key(),
    oid(),
    Column(
        "product_id", String(128), ForeignKey("products.product_id"), nullable=False
    ),
    field("qty", Integer),
    field("unit_price", Numeric(14, 2)),
    UniqueConstraint("order_id", "product_id"),
)
monitoring = table(
    "monitoring", oid(), uid(), field("status"), updated(), UniqueConstraint("order_id")
)
watchers = table(
    "follow_ups",
    uid(),
    oid(),
    field("last_status"),
    created(),
    updated(),
    UniqueConstraint("order_id", "user_id"),
)
notifications = table(
    "notifications", key(), uid(), field("message", Text), created(), field("is_read")
)
escalations = table(
    "escalations",
    key(),
    uid(),
    field("message", Text),
    created(),
    field("status"),
    Column("refund_order", String(128), ForeignKey("orders.order_id")),
    Index("refund_status", "refund_order", "status"),
)
memory = table(
    "chat_memory",
    key(),
    uid(),
    field("user_message", LONGTEXT),
    field("assistant_reply", LONGTEXT),
    created(),
)
logs = table(
    "agent_logs",
    key(),
    uid(),
    field("role"),
    field("query", LONGTEXT),
    field("reply", LONGTEXT),
    field("source", Text),
    created(),
)
audit = table("tool_events", key(), uid(), field("tool"), field("outcome"), created())


def rows(stmt):
    with transaction() as db:
        return [dict(r) for r in db.execute(stmt).mappings()]


def catalog():
    result = rows(
        select(products).where(products.c.is_active.in_(["TRUE", "true", "True"]))
    )
    for p in result:
        for k in ("price", "discount_price", "rating"):
            p[k] = float(p[k])
    return result
