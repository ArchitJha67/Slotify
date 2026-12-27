from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class User(Base):
    __tablename__="users"

    id: Mapped[UUID]=mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str]=mapped_column(unique=True)
    hashed_password: Mapped[str]

    email_verified_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))  # Null means unverified and if timestamp exists it is verified



class UserSession(Base):
    __tablename__="user_sessions"

    id: Mapped[UUID]=mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))

    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), 
        server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))



class AccountToken(Base):
    __tablename__="account_tokens"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64),unique=True)
    purpose: Mapped[str] = mapped_column(
        Enum(
            "EMAIL_VERIFICATION",
            "PASSWORD_RESET",
            name="account_token_purpose",
            native_enum=False,
            create_constraint=True
        )
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))