from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import User, UserSession
from app.schemas import UserCreate, UserLogin, UserResponse
from app.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    refresh_token_expires_at,
    verify_password,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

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

##   Create User
@router.post(
    "/register",
    response_model = UserResponse,
    status_code = status.HTTP_201_CREATED,
)
async def register(
    data: UserCreate,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    statement=(
        insert(User) # user creation same as db.add()
        .values(
            email = data.email.lower(),
            hashed_password = await hash_password(data.password)
        )
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User.id,User.email)  # same as db.refresh()
    )

    async with db.begin():
        user = (await db.execute(statement)).one_or_none() # db.execute executes the sql statement one_or_none return the inserted rows or
#                                                                     None if the inserion was skipped
        if user is None: # if duplicate exists
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered"
            )

    return user


##   Login Endpoint
@router.post("/login")
async def login(
    data: UserLogin,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession,Depends(get_db)]
):
    if request.headers.get("origin") != settings.app_origin:
        raise HTTPException(
            status_code = status.HTTP_403_FORBIDDEN,
            detail = "Untrusted origin"
        )

    async with db.begin():
        statement=select(User).where(
            User.email==data.email.lower()
        )
        user = await db.scalar(statement)

    stored_hash = user.hashed_password if user else None

    valid = await verify_password(data.password, stored_hash)

    if user is None or not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Email or Password"
        )

    # Generate tokens
    refresh_token = generate_refresh_token()

    # Calculate session expiration
    now = datetime.now(UTC)
    expires_at = refresh_token_expires_at(
        created_at=now,
        now=now
    )

    # Create refresh session
    session = UserSession(
        user_id=user.id,
        refresh_token_hash=hash_refresh_token(refresh_token),
        created_at=now,
        expires_at=expires_at
    )

    async with db.begin():
        db.add(session)

    set_auth_cookies(
        response,
        user_id=user.id,
        refresh_token=refresh_token,
        now=now,
        expires_at=expires_at
    )

    return {"message": "Login successful"}



@router.post("/refresh")
async def refresh(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    if request.headers.get("origin") != settings.app_origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Untrusted origin"
        )

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Login required"
    )

    token = request.cookies.get("refresh_token")

    if not token:
        raise unauthorized

    async with db.begin():
        statement = (
            select(UserSession)
            .where(
                UserSession.refresh_token_hash == hash_refresh_token(token)
            )
            .with_for_update()
        )

        session = await db.scalar(statement)

        now = datetime.now(UTC)

        if session is None:
            raise unauthorized

        if session.revoked_at is not None:
            raise unauthorized

        if session.expires_at <= now:
            raise unauthorized

        expires_at = refresh_token_expires_at(
            created_at=session.created_at,
            now=now
        )

        if expires_at <= now:
            raise unauthorized

        # Rotate refresh token
        new_token = generate_refresh_token()

        session.refresh_token_hash = hash_refresh_token(new_token)
        session.expires_at = expires_at

    set_auth_cookies(
        response,
        user_id=session.user_id,
        refresh_token=new_token,
        now=now,
        expires_at=expires_at
    )

    return {"message": "Session refreshed"}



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

@router.get("/me", response_model=UserResponse)
async def read_me(
    current_user: Annotated[User, Depends(get_current_user)],
    response: Response
):
    response.headers["Cache-Control"] = "no-store"
    return current_user



##   Logout Endpoint
@router.post("/logout")
async def logout(
    request: Request, 
    response: Response,
    db: Annotated[AsyncSession,Depends(get_db)]
):
    if request.headers.get("origin") != settings.app_origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Untrusted origin"
        )

    token = request.cookie.get("refresh_token")

    if token:
        async with db.begin():
            statement = (
                update(UserSession)
                .where(
                    UserSession.refresh_token_hash
                    == hash_refresh_token(token),
                    UserSession.revoked_at.is_(None)
                )
                .values(revoked_at=datetime.now(UTC))
            )
            await db.execute(statement)

    secure = settings.app_origin != "http://127.0.0.1:8000"

    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=secure
    )

    response.delete_cookie(
        key="refresh_token",
        path="/auth",
        httponly=True,
        secure=secure
    )

    return {"message": "Logout successful"}