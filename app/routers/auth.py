from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth_utils import (
    email_verification_expires_at,
    get_current_user,
    password_reset_expires_at,
    set_auth_cookies,
)
from app.config import settings
from app.database import get_db
from app.email import send_password_reset_email, send_verification_email
from app.models import AccountToken, User, UserSession
from app.schemas import (
    ChangePassword,
    EmailRequest,
    EmailVerification,
    ResetPassword,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.security import (
    generate_token,
    hash_password,
    hash_token,
    refresh_token_expires_at,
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
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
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

        # Generate verification token
        verification_token = generate_token()

        # Create verification token record
        account_token = AccountToken(
            user_id=user.id,
            token_hash=hash_token(verification_token),
            purpose="EMAIL_VERIFICATION",
            expires_at=email_verification_expires_at()
        )
        db.add(account_token)

        # Schedule email after successful transaction
        background_tasks.add_task(
            send_verification_email,
            user.email,
            verification_token,
        )

    return user



##  Verify email
@router.post("/verify-email")
async def verify_email(
    data: EmailVerification,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    token_hash = hash_token(data.token.get_secret_value())

    async with db.begin():
        statement = (
            select(AccountToken)
            .where(
                AccountToken.token_hash == token_hash,
                AccountToken.purpose == "EMAIL_VERIFICATION",
            )
            .with_for_update()
        )

        account_token = await db.scalar(statement)

        now = datetime.now(UTC)

        if (
            account_token is None
            or account_token.used_at is not None
            or account_token.expires_at <= now
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification token",
            )

        user = await db.get(User, account_token.user_id)

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification token",
            )

        user.email_verified_at = now
        account_token.used_at = now

    return {"message": "Email verified successfully"}


##   Resened Verification email
@router.post("/resend-verification")
async def resend_verification(
    data: EmailRequest,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    message = {
        "message": "If your account requires verification, an email will be sent."
    }

    async with db.begin():
        statement = (
            select(User)
            .where(User.email == data.email.lower())
            .with_for_update()
        )

        user = await db.scalar(statement)

        if user is None or user.email_verified_at is not None:
            return message

        now = datetime.now(UTC)

        # Check resend cooldown
        cooldown = timedelta(
            seconds=settings.email_cooldown_seconds
        )

        statement = select(AccountToken.id).where(
            AccountToken.user_id == user.id,
            AccountToken.purpose == "EMAIL_VERIFICATION",
            AccountToken.created_at > now - cooldown,
        ).limit(1)

        recent_token = await db.scalar(statement)

        if recent_token is not None:
            return message

        # Invalidate previous verification tokens
        await db.execute(
            update(AccountToken)
            .where(
                AccountToken.user_id == user.id,
                AccountToken.purpose == "EMAIL_VERIFICATION",
                AccountToken.used_at.is_(None),
            )
            .values(used_at=now)
        )

        # Generate new verification token
        verification_token = generate_token()

        account_token = AccountToken(
            user_id=user.id,
            token_hash=hash_token(verification_token),
            purpose="EMAIL_VERIFICATION",
            expires_at=email_verification_expires_at(),
        )

        db.add(account_token)

    background_tasks.add_task(
        send_verification_email,
        user.email,
        verification_token,
    )

    return message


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

    if user.email_verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before logging in",
        )

    # Generate tokens
    refresh_token = generate_token()

    # Calculate session expiration
    now = datetime.now(UTC)
    expires_at = refresh_token_expires_at(
        created_at=now,
        now=now
    )

    # Create refresh session
    session = UserSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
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


##  Refresh Token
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
                UserSession.refresh_token_hash == hash_token(token)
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
        new_token = generate_token()

        session.refresh_token_hash = hash_token(new_token)
        session.expires_at = expires_at

    set_auth_cookies(
        response,
        user_id=session.user_id,
        refresh_token=new_token,
        now=now,
        expires_at=expires_at
    )

    return {"message": "Session refreshed"}


##   Current User Endpoint
@router.get("/me", response_model=UserResponse)
async def read_me(
    current_user: Annotated[User, Depends(get_current_user)],
    response: Response
):
    response.headers["Cache-Control"] = "no-store"
    return current_user



##    Forgot Password Endpoint
@router.post("/forgot-password")
async def forgot_password(
    data: EmailRequest,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    message = {
        "message": "If an eligible account exists, a password reset email will be sent."
    }

    async with db.begin():
        statement = (
            select(User)
            .where(User.email == data.email.lower())
            .with_for_update()
        )

        user = await db.scalar(statement)

        if user is None or user.email_verified_at is None:
            return message

        now = datetime.now(UTC)

        # Check cooldown
        cooldown = timedelta(
            seconds=settings.email_cooldown_seconds
        )

        statement = (
            select(AccountToken.id)
            .where(
                AccountToken.user_id == user.id,
                AccountToken.purpose == "PASSWORD_RESET",
                AccountToken.created_at > now - cooldown,
            )
            .limit(1)
        )

        recent_token = await db.scalar(statement)

        if recent_token is not None:
            return message

        # Invalidate previous password reset tokens
        await db.execute(
            update(AccountToken)
            .where(
                AccountToken.user_id == user.id,
                AccountToken.purpose == "PASSWORD_RESET",
                AccountToken.used_at.is_(None),
            )
            .values(used_at=now)
        )

        # Generate new password reset token
        reset_token = generate_token()

        account_token = AccountToken(
            user_id=user.id,
            token_hash=hash_token(reset_token),
            purpose="PASSWORD_RESET",
            expires_at=password_reset_expires_at(),
        )

        db.add(account_token)

    background_tasks.add_task(
        send_password_reset_email,
        user.email,
        reset_token,
    )

    return message



##   Reset Password
@router.post("/reset-password")
async def reset_password(
    data: ResetPassword,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    token_hash = hash_token(data.token.get_secret_value())

    invalid_token = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid or expired reset token",
    )

    # Check whether the token is valid
    async with db.begin():
        statement = select(AccountToken.user_id).where(
            AccountToken.token_hash == token_hash,
            AccountToken.purpose == "PASSWORD_RESET",
            AccountToken.used_at.is_(None),
            AccountToken.expires_at > datetime.now(UTC),
        )

        user_id = await db.scalar(statement)

        if user_id is None:
            raise invalid_token

    # Hash the new password
    hashed_password = await hash_password(data.new_password)

    async with db.begin():
        # Lock the user
        statement = (
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        )

        user = await db.scalar(statement)

        if user is None:
            raise invalid_token

        now = datetime.now(UTC)

        # Validate and consume the token
        statement = (
            update(AccountToken)
            .where(
                AccountToken.user_id == user.id,
                AccountToken.token_hash == token_hash,
                AccountToken.purpose == "PASSWORD_RESET",
                AccountToken.used_at.is_(None),
                AccountToken.expires_at > now,
            )
            .values(used_at=now)
            .returning(AccountToken.id)
        )

        token_id = await db.scalar(statement)

        if token_id is None:
            raise invalid_token

        # Update password
        user.hashed_password = hashed_password

        # Revoke all active refresh sessions
        await db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user.id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    return {"message": "Password reset successfully"}



##   Change Password
@router.patch("/change-password")
@router.post("/change-password")
async def change_password(
    data: ChangePassword,
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if request.headers.get("origin") != settings.app_origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Untrusted origin",
        )

    # Verify current password
    valid = await verify_password(
        data.current_password,
        current_user.hashed_password,
    )

    if not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    # Prevent password reuse
    if data.current_password == data.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from current password",
        )

    hashed_password = await hash_password(data.new_password)

    now = datetime.now(UTC)

    # Update password if it hasn't changed concurrently
    statement = (
        update(User)
        .where(
            User.id == current_user.id,
            User.hashed_password == current_user.hashed_password,
        )
        .values(hashed_password=hashed_password)
        .returning(User.id)
    )

    user_id = await db.scalar(statement)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Password has already changed. Please log in again",
        )

    # Revoke all refresh sessions
    await db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    # Invalidate outstanding password reset tokens
    await db.execute(
        update(AccountToken)
        .where(
            AccountToken.user_id == user_id,
            AccountToken.purpose == "PASSWORD_RESET",
            AccountToken.used_at.is_(None),
        )
        .values(used_at=now)
    )

    await db.commit()

    # Remove authentication cookies
    secure = settings.app_origin != "http://127.0.0.1:8000"

    response.delete_cookie(
        "access_token",
        path="/",
        httponly=True,
        secure=secure,
    )
    response.delete_cookie(
        "refresh_token",
        path="/auth",
        httponly=True,
        secure=secure,
    )
    return {"message": "Password changed successfully. Please log in again"}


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
                    == hash_token(token),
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