from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import User, UserSession
from app.security import decode_access_token


async def verify_origin(request: Request) -> None:
    if request.headers.get("origin") != settings.app_origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Untrusted origin",
        )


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

    identity = decode_access_token(token)

    if identity is None:
        raise unauthorized

    user_id, session_id = identity
    statement = (
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            User.id == user_id,
            UserSession.id == session_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > func.now(),
        )
    )
    user = await db.scalar(statement)

    if user is None:
        raise unauthorized

    return user

CurrentUser = Annotated[User, Depends(get_current_user)]