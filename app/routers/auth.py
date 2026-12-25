from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import UserCreate, UserLogin, UserResponse
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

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
            status_code = status.HTTP_403_FORBDIDDEDN,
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

    access_token = create_access_token(user.id)

    response.set_cookie(
        key="access_token",                                            # cookie name
        value=access_token,                                            # Generated JWT
        max_age=settings.access_token_expire_minutes*60,               # cookie lifetime in seconds
        httponly=True,                                                 # prevents JS from reading cookie
        secure=settings.app_origin != "http://127.0.0.1:8000",         # requires HTTPS outside our designated local development origin
        samesite="lax",                                              # restricts when cookie accompanies cross site request
        path="/"                                                    # makes the cookie available across application routes
    )

    response.headers["Cache-Control"] = "no-store"

    return {"message": "Login successful"}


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
async def logout(request: Request, response: Response):
    if request.headers.get("origin") != settings.app_origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Untrusted origin"
        )

    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=settings.app_origin != "http://127.0.0.1:8000",
        samesite="lax"
    )

    return {"message": "Logout successful"}