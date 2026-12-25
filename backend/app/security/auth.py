"""Interviewer sign-in (PBKDF2 passwords, JWT sessions) and candidate invite links.

A candidate has no account. Their invite link carries a random token; only its SHA-256 hash is stored, and the link
works for one interview until it ends or expires.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db.models import Interview, User
from ..db.session import get_db

ITERATIONS = 240_000


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt_b64, dk_b64 = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iters))
        return hmac.compare_digest(dk, base64.b64decode(dk_b64))
    except Exception:
        return False


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": user.id, "role": user.role, "name": user.name, "iat": now,
                       "exp": now + timedelta(minutes=settings.jwt_expire_minutes)}, settings.jwt_secret,
                      algorithm="HS256")


def user_from_token(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    user = db.get(User, payload.get("sub"))
    if not user or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return user


bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user_from_token(creds.credentials, db)


def require(*roles: str) -> Callable[..., User]:
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {', '.join(roles)}")
        return user
    return check


# --- candidate invite links ---------------------------------------------------------------------------------
def new_invite() -> tuple[str, str]:
    token = secrets.token_urlsafe(24)
    return token, hash_invite(token)


def hash_invite(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def interview_for_invite(token: str, db: Session) -> Interview:
    iv = db.execute(select(Interview).where(Interview.invite_hash == hash_invite(token or ""))).scalar_one_or_none()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if iv is None:
        raise HTTPException(404, "This interview link is not valid")
    if iv.status in ("completed", "cancelled"):
        raise HTTPException(410, "This interview has ended")
    if iv.invite_expires_at < now:
        raise HTTPException(410, "This interview link has expired")
    return iv
