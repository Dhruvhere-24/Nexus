import hashlib
import re
import secrets
import time
from collections import defaultdict
from threading import Lock

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import database as d

router = APIRouter()
hasher = PasswordHasher()
attempts = defaultdict(list)
guard = Lock()
COOKIE = "nexus_session"
TTL = 8 * 3600


class Credentials(BaseModel):
    user_id: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def throttle(request):
    ip = request.client.host if request.client else "local"
    with guard:
        t = time.monotonic()
        if len(attempts) >= 4096:
            for key in list(attempts):
                if attempts[key][-1] <= t - 60:
                    del attempts[key]
            if ip not in attempts and len(attempts) >= 4096:
                raise HTTPException(429, "Try again later.")
        attempts[ip] = [stamp for stamp in attempts[ip] if stamp > t - 60]
        if len(attempts[ip]) >= 10:
            raise HTTPException(429, "Try again in one minute.")
        attempts[ip].append(t)


def auth(request: Request):
    token = request.cookies.get(COOKIE, "")
    if not token:
        raise HTTPException(401, "Please sign in.")
    s = d.sessions.c
    found = d.rows(
        select(d.accounts.c.user_id, d.accounts.c.role)
        .join(d.sessions)
        .where(s.digest == digest(token), s.expires > int(time.time()))
    )
    if not found:
        raise HTTPException(401, "Session expired. Please sign in.")
    return found[0]


def admin_only(request: Request):
    user = auth(request)
    if user["role"] != "admin":
        raise HTTPException(403, "Admin access required.")
    return user


def issue(request, response, uid, role, verified_hash=None):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with d.transaction() as db:
        if verified_hash:
            table = d.admins if role == "admin" else d.users
            current = db.scalar(
                select(table.c.password_hash)
                .where(table.c.user_id == uid)
                .with_for_update()
            )
            if current != verified_hash:
                raise HTTPException(401, "Please sign in again.")
        s = d.sessions.c
        db.execute(
            d.sessions.delete().where(
                (s.expires <= now)
                | (s.digest == digest(request.cookies.get(COOKIE, "")))
            )
        )
        db.execute(
            d.sessions.insert().values(
                digest=digest(token), user_id=uid, expires=now + TTL
            )
        )
    response.set_cookie(
        COOKIE,
        token,
        max_age=TTL,
        httponly=True,
        secure=request.url.scheme == "https" or d.config.get("COOKIE_SECURE") == "1",
        samesite="strict",
    )
    return dict(user_id=uid, role=role)


def create(body, role):
    uid = body.user_id.strip()
    if not re.fullmatch(r"[\w.@-]{3,64}", uid) or len(body.password) < 10:
        raise HTTPException(
            400, "Use a 3-64 character ID and a password of at least 10 characters."
        )
    table = d.admins if role == "admin" else d.users
    encoded = hasher.hash(body.password)
    try:
        with d.transaction() as db:
            db.execute(
                d.accounts.insert().values(
                    user_id=uid, normalized=uid.casefold(), role=role
                )
            )
            db.execute(
                table.insert().values(
                    user_id=uid, password_hash=encoded, created_at=d.now()
                )
            )
    except IntegrityError:
        raise HTTPException(409, "This ID is already in use.")
    return uid


@router.post("/api/auth/signup")
def signup(body: Credentials, request: Request, response: Response):
    throttle(request)
    return issue(request, response, create(body, "user"), "user")


@router.post("/api/admin/create")
def create_admin(body: Credentials, request: Request):
    admin_only(request)
    create(body, "admin")
    return {"message": "Admin account created."}


@router.post("/api/auth/login")
def login(body: Credentials, request: Request, response: Response):
    throttle(request)
    uid = body.user_id.strip()
    with d.transaction() as db:
        role = db.scalar(select(d.accounts.c.role).where(d.accounts.c.user_id == uid))
        table = d.admins if role == "admin" else d.users
        stored = db.scalar(
            select(table.c.password_hash)
            .where(table.c.user_id == uid)
            .with_for_update()
        )
        valid = False
        if stored and stored.startswith("$argon2"):
            try:
                valid = hasher.verify(stored, body.password)
            except (VerificationError, InvalidHashError):
                pass
        else:
            legacy = hashlib.pbkdf2_hmac(
                "sha256", body.password.encode(), b"nexus-auth-v1", 120000
            ).hex()
            valid = stored is not None and secrets.compare_digest(stored, legacy)
            if valid:
                stored = hasher.hash(body.password)
                db.execute(
                    table.update()
                    .where(table.c.user_id == uid)
                    .values(password_hash=stored)
                )
        if not valid:
            raise HTTPException(401, "Incorrect ID or password.")
    return issue(request, response, uid, role, stored)


@router.get("/api/auth/session")
def session(request: Request):
    return auth(request)


@router.post("/api/auth/logout")
def logout(request: Request, response: Response):
    with d.transaction() as db:
        db.execute(
            d.sessions.delete().where(
                d.sessions.c.digest == digest(request.cookies.get(COOKIE, ""))
            )
        )
    response.delete_cookie(COOKIE)
    return {"message": "Signed out."}


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


@router.post("/api/auth/password")
def change_password(body: PasswordChange, request: Request, response: Response):
    user = auth(request)
    throttle(request)
    uid = user["user_id"]
    table = d.admins if user["role"] == "admin" else d.users
    with d.transaction() as db:
        stored = db.scalar(
            select(table.c.password_hash)
            .where(table.c.user_id == uid)
            .with_for_update()
        )
        try:
            hasher.verify(stored, body.current_password)
        except (VerificationError, InvalidHashError):
            raise HTTPException(401, "Incorrect password.")
        db.execute(
            table.update()
            .where(table.c.user_id == uid)
            .values(password_hash=hasher.hash(body.new_password))
        )
        db.execute(d.sessions.delete().where(d.sessions.c.user_id == uid))
    response.delete_cookie(COOKIE)
    return {"message": "Password changed. Please sign in again."}


if __name__ == "__main__":
    from getpass import getpass

    uid = input("Initial admin ID: ")
    password = getpass("New admin password: ")
    if (
        password != getpass("Confirm password: ")
        or not 10 <= len(password) <= 256
        or len(uid) > 128
    ):
        raise SystemExit("Invalid or mismatched credentials.")
    if d.rows(select(d.admins.c.user_id).limit(1)):
        raise SystemExit("Use the existing admin dashboard.")
    create(Credentials(user_id=uid, password=password), "admin")
