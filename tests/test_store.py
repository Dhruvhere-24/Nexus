import os

os.environ["NEXUS_TEST"] = "1"
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import agent_service
import database as d
import knowledge_base as kb
import security
from admin_tools import AdminTools
from main import app
from migrate_csv import migrate
from user_tools import UserTools

creds = dict(user_id="tester", password="nexus-example-123")
headers = {"X-Nexus": "1"}


@pytest.fixture(autouse=True)
def clean():
    if (
        d.engine.url.database != "nexus_store_test"
        or d.engine.url.username != "nexus_test"
    ):
        raise RuntimeError("Use isolated test DB only")

    def reset():
        with d.transaction() as db:
            for table in reversed(d.metadata.sorted_tables):
                db.execute(table.delete())
        security.attempts.clear()

    reset()
    yield
    reset()


@pytest.fixture
def client():
    with TestClient(app, headers=headers) as c:
        response = c.post("/api/auth/signup", json=creds)
        assert response.status_code == 200, response.text
        assert "httponly" in response.headers["set-cookie"].lower()
        assert "token" not in response.json()
        yield c


@pytest.fixture
def cart(client):
    with d.transaction() as db:
        db.execute(
            d.products.insert().values(
                product_id="demo",
                category_id="A",
                product_name="Phone",
                brand="Test",
                description="",
                price=50,
                discount_price=45,
                stock_quantity=1,
                image_url="",
                rating=4,
                total_reviews=1,
                is_active="TRUE",
                created_at=d.now(),
            )
        )
    return dict(items=[dict(product_id="demo", qty=1)], total=45)


def test_auth(client):
    assert client.get("/api/auth/session").json()["role"] == "user"
    assert client.post("/api/auth/signup", json=creds).status_code == 409
    assert client.get("/api/admin/monitoring").status_code == 403
    assert client.post("/api/admin/create", json=creds).status_code == 403
    with pytest.raises(PermissionError):
        AdminTools("tester")
    old = client.cookies.get(security.COOKIE)
    assert client.post("/api/auth/logout").is_success
    client.cookies.set(security.COOKIE, old)
    assert client.get("/api/notifications").status_code == 401
    assert (
        client.post("/api/auth/login", json={**creds, "password": "wrong"}).status_code
        == 401
    )
    assert client.post("/api/auth/login", json=creds).is_success
    with d.transaction() as db:
        db.execute(d.sessions.update().values(expires=1))
    assert client.get("/api/auth/session").status_code == 401


def test_csrf_and_throttle():
    c = TestClient(app)
    assert c.post("/api/auth/signup", json=creds).status_code == 403
    assert (
        c.post(
            "/api/auth/signup",
            headers={**headers, "Sec-Fetch-Site": "cross-site"},
            json=creds,
        ).status_code
        == 403
    )
    for _ in range(10):
        assert c.post("/api/auth/login", headers=headers, json=creds).status_code == 401
    assert c.post("/api/auth/login", headers=headers, json=creds).status_code == 429


def test_checkout(client, cart):
    assert client.get("/api/products?q=phone").json()[0]["discount_price"] == 45
    assert client.post("/api/checkout", json={**cart, "total": 1}).status_code == 409
    assert d.catalog()[0]["stock_quantity"] == 1
    assert client.post("/api/checkout", json=cart).is_success
    assert client.post("/api/checkout", json=cart).status_code == 409
    assert len(d.rows(select(d.items))) == 1
    assert len(client.get("/api/notifications").json()) == 1
    assert client.post("/api/notifications/read").is_success
    assert client.get("/api/notifications").json()[0]["is_read"] == "true"


def test_concurrent_checkout(client, cart):
    token = client.cookies.get(security.COOKIE)

    def purchase(i):
        with TestClient(app, headers=headers, cookies={security.COOKIE: token}) as c:
            return c.post("/api/checkout", json=cart).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(purchase, range(2))) == [200, 409]
    assert len(d.rows(select(d.orders))) == 1


def test_agent(client, cart):
    oid = client.post("/api/checkout", json=cart).json()["order_id"]

    def ask(msg):
        return client.post("/api/assistant", json={"message": msg + " " + oid}).json()[
            "reply"
        ]

    assert "Waiting" in ask("track")
    assert "No action" in ask("do not refund")
    assert not d.rows(select(d.escalations))
    assert "support team" in ask("refund")
    assert "already" in ask("refund")
    assert "following" in ask("notify me")
    assert "following" in ask("notify me")
    assert len(d.rows(select(d.memory))) == 5
    assert len(d.rows(select(d.watchers))) == 1
    assert len(d.rows(select(d.escalations))) == 1
    assert client.post(
        "/api/auth/signup", json={**creds, "user_id": "another"}
    ).is_success
    for command in ("refund", "notify me", "track"):
        assert "not found" in ask(command)
    assert client.get("/api/notifications").json() == []
    assert len(d.rows(select(d.audit).where(d.audit.c.outcome == "denied"))) == 3
    security.create(security.Credentials(**{**creds, "user_id": "operator"}), "admin")
    assert client.post(
        "/api/auth/login", json={**creds, "user_id": "operator"}
    ).is_success
    for _ in range(2):
        assert client.post(
            "/api/admin/monitoring/" + oid, json={"status": "Delivered"}
        ).is_success
    assert len(d.rows(select(d.notifications))) == 2
    assert client.get("/api/admin/agent-logs/download").is_success
    assert (
        client.post(
            "/api/admin/knowledge", json={"filename": "../bad.txt", "content": "test"}
        ).status_code
        == 400
    )


def test_fallback(client, monkeypatch):
    def fail(*args):
        raise TimeoutError()

    monkeypatch.setattr(agent_service, "ask_model", fail)
    monkeypatch.setattr(kb, "semantic", fail)
    result = client.post("/api/assistant", json={"message": "return policy"}).json()
    assert result["source"] == "Local fallback"
    assert "7 days" in result["reply"]
    monkeypatch.setattr(d, "catalog", fail)
    assert "Unable" in UserTools("tester").recommend_products("laptop")
    assert d.rows(select(d.audit))[0]["outcome"] == "error"


def test_migration():
    counts = migrate(d.ROOT / "Data")
    assert len(counts) == 10 and counts["products"] == len(d.catalog())
    with pytest.raises(RuntimeError):
        migrate(d.ROOT / "Data")


def test_rag(monkeypatch):
    from tempfile import TemporaryDirectory
    from pathlib import Path

    with TemporaryDirectory(dir=d.ROOT) as folder:
        check_index(Path(folder), monkeypatch)


def check_index(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "KNOWLEDGE", tmp_path)
    monkeypatch.setattr(kb, "versions", {})
    (tmp_path / "admin_rules.txt").write_text("admin only")
    public = tmp_path / "policy.txt"
    public.write_text("public returns")
    (tmp_path / "other.txt").write_text("Bluetooth headphones")
    import chromadb

    model, _ = kb.backend()
    client = chromadb.EphemeralClient()
    monkeypatch.setattr(kb, "backend", lambda: (model, client))
    assert kb.retrieve_context("return an item", "user").startswith("public returns")
    assert "admin only" not in kb.retrieve_context("admin", "user")
    assert "admin only" in kb.retrieve_context("admin", "admin")
    public.write_text("changed policy")
    assert "changed policy" in kb.retrieve_context("returns", "user")
    public.unlink()
    assert "changed policy" not in kb.retrieve_context("returns", "user")
    assert len(kb.versions) == 2


def test_agno_error_response(client, monkeypatch):
    from agno.agent import Agent
    from agno.run.agent import RunStatus
    from types import SimpleNamespace

    monkeypatch.setattr(
        Agent,
        "run",
        lambda *args: SimpleNamespace(
            status=RunStatus.error, content="Connection error."
        ),
    )
    monkeypatch.setattr(
        agent_service, "retrieve_context", lambda *args: "Return within 7 days"
    )
    result = client.post(
        "/api/assistant", json={"message": "What is your refund policy?"}
    ).json()
    assert result == dict(source="Local fallback", reply="Return within 7 days")
    assert not d.rows(select(d.escalations))


def test_legacy_login():
    import hashlib

    uid = creds["user_id"]
    old = hashlib.pbkdf2_hmac(
        "sha256", creds["password"].encode(), b"nexus-auth-v1", 120000
    ).hex()
    with d.transaction() as db:
        db.execute(d.accounts.insert().values(user_id=uid, normalized=uid, role="user"))
        db.execute(
            d.users.insert().values(user_id=uid, password_hash=old, created_at=d.now())
        )
    c = TestClient(app, headers=headers)
    assert c.post("/api/auth/login", json=creds).is_success
    assert d.rows(select(d.users))[0]["password_hash"].startswith("$argon2")
