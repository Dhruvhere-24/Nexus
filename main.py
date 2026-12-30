from fastapi.exceptions import RequestValidationError
import re

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

import activity
import escalations
import database as d
import knowledge_base as kb
from agent_service import respond
from knowledge_base import KNOWLEDGE, lock
from orders import Order, checkout, update_status
from security import admin_only, auth, router

app = FastAPI(title="Nexus Store")
app.include_router(router)
app.mount("/static", StaticFiles(directory=d.ROOT / "static"), name="static")


@app.middleware("http")
async def protect(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith(
        "/api/"
    ):
        if (
            (origin is not None and origin != str(request.base_url).rstrip("/"))
            or request.headers.get("x-nexus") != "1"
            or request.headers.get("sec-fetch-site", "same-origin")
            not in ("same-origin", "none")
        ):
            return secured(
                JSONResponse({"detail": "Same-origin request required."}, 403)
            )
    return secured(await call_next(request))


def secured(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'; img-src 'self' https://images.unsplash.com; "
        "style-src 'self' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"detail": "Invalid request data."}, 422)


@app.exception_handler(SQLAlchemyError)
async def unavailable(request, exc):
    return JSONResponse(
        {
            "detail": "Database operation failed. Check the current status before retrying."
        },
        503,
    )


class AssistantMessage(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class KnowledgeFile(BaseModel):
    filename: str
    content: str = Field(min_length=1, max_length=100000)


class StatusUpdate(BaseModel):
    status: str


@app.get("/")
def home():
    return FileResponse(d.ROOT / "static" / "index.html")


def knowledge_path(filename):
    path = KNOWLEDGE / filename
    if (
        not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_ .-]{0,100}\.txt", filename)
        or path.is_symlink()
        or re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]) *\..*", filename, re.I)
    ):
        raise HTTPException(400, "Only safe .txt knowledge files are allowed.")
    return path


@app.get("/api/admin/knowledge")
def list_knowledge(request: Request):
    admin_only(request)
    with lock:
        return [
            dict(filename=p.name, content=p.read_text(encoding="utf8"))
            for p in sorted(KNOWLEDGE.glob("*.txt"))
            if not p.is_symlink()
        ]


def save(filename, content):
    path = knowledge_path(filename)
    if not content.strip() or len(content.encode()) > 100000:
        raise HTTPException(400, "Use a nonempty UTF-8 file up to 100 KB.")
    with lock:
        path.write_text(content, encoding="utf8")
        return refresh_vectors(filename, "saved")


def refresh_vectors(filename, action):
    try:
        kb.refresh()
        return {
            "message": f"{filename} {action}. Vector index updated.",
            "indexed": True,
        }
    except Exception:
        return {
            "message": f"{filename} {action}. Index unavailable. Retry using Sync index.",
            "indexed": False,
        }


@app.post("/api/admin/knowledge/sync")
def sync_index(request: Request):
    admin_only(request)
    return refresh_vectors("Knowledge", "synced")


@app.post("/api/admin/knowledge")
def save_knowledge(body: KnowledgeFile, request: Request):
    admin_only(request)
    return save(body.filename, body.content)


@app.post("/api/admin/knowledge/upload")
def upload_knowledge(request: Request, file: UploadFile = File(...)):
    admin_only(request)
    try:
        return save(file.filename or "", file.file.read(100001).decode("utf8"))
    except UnicodeDecodeError:
        raise HTTPException(400, "Upload a UTF-8 .txt file.")


@app.delete("/api/admin/knowledge/{filename}")
def delete_knowledge(filename: str, request: Request):
    admin_only(request)
    with lock:
        path = knowledge_path(filename)
        if not path.is_file():
            raise HTTPException(404, "Knowledge file not found.")
        path.unlink()
        return refresh_vectors(filename, "deleted")


@app.get("/api/admin/monitoring")
def monitoring(request: Request):
    admin_only(request)
    return d.rows(select(d.monitoring).order_by(d.monitoring.c.updated_at.desc()))


@app.post("/api/admin/monitoring/{order_id}")
def update_monitoring(order_id: str, body: StatusUpdate, request: Request):
    admin_only(request)
    return {"message": update_status(order_id, body.status)}


@app.get("/api/admin/escalations")
def list_escalations(request: Request):
    admin_only(request)
    return escalations.queue()


@app.get("/api/admin/escalations/download")
def export_escalations(request: Request):
    admin_only(request)
    return Response(
        escalations.export(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=escalations.csv"},
    )


@app.post("/api/admin/escalations/{ticket}")
def review_escalation(ticket: int, body: StatusUpdate, request: Request):
    admin = admin_only(request)
    return escalations.decide(ticket, body.status, admin["user_id"])


@app.get("/api/admin/agent-logs")
def agent_logs(request: Request):
    admin_only(request)
    return activity.read()


@app.get("/api/admin/agent-logs/download")
def download_agent_logs(request: Request):
    admin_only(request)
    return Response(
        activity.export().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nexus-agent-logs.csv"},
    )


@app.get("/api/products")
def products(q: str = "", category: str = "all"):
    return [
        p
        for p in d.catalog()
        if (not category or category in ("all", p["category_id"]))
        and q.lower() in (p["product_name"] + p["brand"] + p["description"]).lower()
    ]


@app.post("/api/checkout")
def pay(order: Order, request: Request):
    return checkout(auth(request)["user_id"], order)


@app.get("/api/notifications")
def notifications(request: Request):
    n = d.notifications
    return d.rows(
        select(n).where(n.c.user_id == auth(request)["user_id"]).order_by(n.c.id)
    )


@app.post("/api/notifications/read")
def mark_notifications_read(request: Request):
    uid = auth(request)["user_id"]
    n = d.notifications
    with d.transaction() as db:
        db.execute(
            n.update()
            .where(n.c.user_id == uid, n.c.is_read == "false")
            .values(is_read="true")
        )
    return {"message": "Notifications marked as read."}


@app.post("/api/assistant")
def assistant(body: AssistantMessage, request: Request):
    return respond(auth(request), body.message.strip())
