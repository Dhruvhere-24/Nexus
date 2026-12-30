"""Run once on local XAMPP. Never store root credentials."""

import os
import secrets
from pathlib import Path

import pymysql
from sqlalchemy import create_engine


def root_engine(name):
    return create_engine(
        "mysql+pymysql://",
        hide_parameters=True,
        creator=lambda: pymysql.connect(
            host="127.0.0.1",
            user="root",
            password=os.getenv("MYSQL_ROOT_PASSWORD", ""),
            database=name,
            charset="utf8mb4",
        ),
    )


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    with root_engine(None).begin() as db:
        for stmt in Path("setup.sql").read_text(encoding="utf-8-sig").splitlines():
            if stmt.startswith("CREATE"):
                db.exec_driver_sql(stmt)
        for name, user, file in [
            ("nexus_store", "nexus_app", ".env"),
            ("nexus_store_test", "nexus_test", ".env.test"),
        ]:
            if Path(file).exists():
                continue
            secret = secrets.token_urlsafe(32)
            db.exec_driver_sql(
                f"CREATE USER '{user}'@'localhost' IDENTIFIED BY %s", (secret,)
            )
            rights = (
                "SELECT, INSERT, UPDATE, DELETE" if file == ".env" else "ALL PRIVILEGES"
            )
            scope = name.replace("_", r"\_")
            db.exec_driver_sql(f"GRANT {rights} ON `{scope}`.* TO '{user}'@'localhost'")
            Path(file).write_text(
                f"DATABASE_URL=mysql+pymysql://{user}:{secret}@127.0.0.1:3306/{name}?charset=utf8mb4\n",
                encoding="utf8",
            )
    from database import metadata

    metadata.create_all(root_engine("nexus_store"))
    metadata.create_all(root_engine("nexus_store_test"))
    print("Schema ready")
