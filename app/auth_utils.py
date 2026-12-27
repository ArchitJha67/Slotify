from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import Response

from app.config import settings
from app.security import create_access_token

SECURE_COOKIE = settings.app_origin != "http://127.0.0.1:8000"


def email_verification_expires_at() -> datetime:
    lifetime = timedelta(hours=settings.email_verification_expire_hours)
    return datetime.now(UTC) + lifetime


def password_reset_expires_at() -> datetime:
    lifetime = timedelta(minutes=settings.password_reset_expire_minutes)
    return datetime.now(UTC) + lifetime


def set_auth_cookies(
    response: Response,
    *,
    user_id: UUID,
    session_id: UUID,
    refresh_token: str,
    now: datetime,
    expires_at: datetime,
) -> None:

    access_expiry = min(
        now + timedelta(minutes=settings.access_token_expire_minutes),
        expires_at
    )

    access_token = create_access_token(
        user_id,
        session_id=session_id,
        expires_at=access_expiry
    )

    response.set_cookie(
        key="access_token",                                            # cookie name
        value=access_token,                                            # Generated JWT
        max_age=int((access_expiry - now).total_seconds()),               # cookie lifetime in seconds
        httponly=True,                                                 # prevents JS from reading cookie
        secure=SECURE_COOKIE,                                  # requires HTTPS outside our designated local development origin
        samesite="lax",                                              # restricts when cookie accompanies cross site request
        path="/"                                                    # makes the cookie available across application routes
    )

    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        max_age=int((expires_at - now).total_seconds()),
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="lax",
        path="/auth"
    )

    response.headers["Cache-Control"] = "no-store"


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="lax",
    )

    response.delete_cookie(
        key="refresh_token",
        path="/auth",
        httponly=True,
        secure=SECURE_COOKIE,
        samesite="lax",
    )

    response.headers["Cache-Control"] = "no-store"