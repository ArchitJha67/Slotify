from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import User
from app.security import create_access_token, decode_access_token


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
    access_token: str,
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
        expires_at=access_expiry
    )

    secure = settings.app_origin != "http://127.0.0.1:8000"

    response.set_cookie(
        key="access_token",                                            # cookie name
        value=access_token,                                            # Generated JWT
        max_age=int((access_expiry - now).total_seconds()),               # cookie lifetime in seconds
        httponly=True,                                                 # prevents JS from reading cookie
        secure=secure,                                  # requires HTTPS outside our designated local development origin
        samesite="lax",                                              # restricts when cookie accompanies cross site request
        path="/"                                                    # makes the cookie available across application routes
    )

    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        max_age=int((expires_at - now).total_seconds()),
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/auth"
    )

    response.headers["Cache-Control"] = "no-store"


##   Get Current User
async def get_current_user(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)]
) -> User:

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required"
    )

    token = request.cookies.get("access_token")

    if not token:
        raise unauthorized

    user_id = decode_access_token(token)

    if user_id is None:
        raise unauthorized

    user = await db.get(User, user_id)

    if user is None:
        raise unauthorized

    return user