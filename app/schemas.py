from datetime import UTC, date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from app.models import Gender, PatientRelationship


class UserCreate(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=8)

class UserResponse(BaseModel):
    model_config= ConfigDict(from_attributes=True) # SQLAlchemy returns Python ORM objects. This configuration allows Pydantic to read their attributes directly.

    id: UUID
    email: EmailStr
    phone_number: str | None = None

class UserLogin(BaseModel):
    email: EmailStr
    password: SecretStr

class UserUpdate(BaseModel):
    phone_number: str = Field(
        pattern=r"^\+[1-9][0-9]{1,14}$"
    )


class PatientCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # Automatically removes leading and trailing whitespace. 
    #                                                       "   Archit Jha   "  →  "Archit Jha"

    full_name: str = Field(min_length=1, max_length=100)
    date_of_birth: date
    gender: Gender
    relationship_to_user: PatientRelationship

    @field_validator("date_of_birth")   # Allows us to implement custom validation logic for a specific field.
    @classmethod
    def validate_date_of_birth(cls, value: date) -> date:
        if value > datetime.now(UTC).date():
            raise ValueError("Date of birth cannot be in the future")

        return value

class PatientUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )
    date_of_birth: date | None = None
    gender: Gender | None = None
    relationship_to_user: PatientRelationship | None = None

    @field_validator("date_of_birth")
    @classmethod
    def validate_date_of_birth(cls, value: date | None) -> date | None:
        if value is not None and value > datetime.now(UTC).date():
            raise ValueError("Date of birth cannot be in the future")

        return value

    @field_validator("*", mode="before")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")

        return value


class PatientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    date_of_birth: date
    gender: Gender
    relationship_to_user: PatientRelationship
    created_at: datetime
    updated_at: datetime



class EmailVerification(BaseModel):
    token: SecretStr

class EmailRequest(BaseModel):
    email: EmailStr

class ResetPassword(BaseModel):
    token: SecretStr
    new_password: SecretStr = Field(min_length=8)

class ChangePassword(BaseModel):
    current_password: SecretStr
    new_password: SecretStr = Field(min_length=8)