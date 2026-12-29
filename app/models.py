from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Gender(StrEnum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


class PatientRelationship(StrEnum):
    SELF = "self"
    SPOUSE = "spouse"
    PARENT = "parent"
    CHILD = "child"
    SIBLING = "sibling"
    OTHER = "other"

class User(Base):
    __tablename__="users"

    id: Mapped[UUID]=mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str]=mapped_column(unique=True)
    hashed_password: Mapped[str]

    email_verified_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True))  # Null means unverified and if timestamp exists it is verified
    phone_number: Mapped[str | None]=mapped_column(String(16))

    patients: Mapped[list["Patient"]]=relationship(
        back_populates="user",
        lazy="raise"
    )

    doctor: Mapped["Doctor | None"] = relationship(
    back_populates="user",
    lazy="raise",
    )



class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        index=True,
    )

    full_name: Mapped[str] = mapped_column(String(100))

    date_of_birth: Mapped[date] = mapped_column(Date)

    gender: Mapped[Gender] = mapped_column(
        Enum(
            Gender,
            name="patient_gender",
            native_enum=False,
            create_constraint=True,
        )
    )

    relationship_to_user: Mapped[PatientRelationship] = mapped_column(
        Enum(
            PatientRelationship,
            name="patient_relationship",
            native_enum=False,
            create_constraint=True,
        )
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped["User"] = relationship(
        back_populates="patients",
        lazy="raise",
    )


class Specialization(Base):
    __tablename__="specializations"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4
    )
    name: Mapped[str] = mapped_column(String(100), unique=True)

    doctors: Mapped[list["Doctor"]] = relationship(
        back_populates="specialization",
        lazy="raise",
    )


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        unique=True,
    )

    specialization_id: Mapped[UUID] = mapped_column(
        ForeignKey("specializations.id"),
        index=True,
    )

    full_name: Mapped[str] = mapped_column(String(100))

    gender: Mapped[Gender] = mapped_column(
        Enum(
            Gender,
            name="doctor_gender",
            native_enum=False,
            create_constraint=True,
        )
    )
    qualification: Mapped[str] = mapped_column(String(255))

    registration_number: Mapped[str] = mapped_column(
        String(100),
        unique=True,
    )

    registration_certificate: Mapped[str] = mapped_column(String(500))
    practice_start_date: Mapped[date] = mapped_column(Date)
    consultation_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # 10-max number of digit 2-number of decimal place
    bio: Mapped[str | None] = mapped_column(Text)

    is_approved: Mapped[bool] = mapped_column(server_default=false(),)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
    user: Mapped["User"] = relationship(
        back_populates="doctor",
        lazy="raise",
    )
    specialization: Mapped["Specialization"] = relationship(
        back_populates="doctors",
        lazy="raise",
    )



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