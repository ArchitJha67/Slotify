from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import UploadFile
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    computed_field,
    field_validator,
)

from app.models import Gender, PatientRelationship


##   User Schemas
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


##   Patient related Schemas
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


##    Doctor related Schemas
class SpecializationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str

class DoctorPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    gender: Gender
    specialization: SpecializationResponse
    qualification: str
    consultation_fee: Decimal
    bio: str | None
    practice_start_date: date = Field(exclude=True) # Pydantic recieves this field for internal calculation but exclude it fromt he response

    @computed_field   # instructs Pydantic to include that calculated value in its serialized output.
    @property   # allows us to access a calculated value like an ordinary attribute.
    def experience_years(self) -> int:
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

        years = today.year - self.practice_start_date.year

        if (today.month, today.day) < (
            self.practice_start_date.month,
            self.practice_start_date.day,
        ):
            years -= 1

        return years

class PaginatedDoctorResponse(BaseModel):
    total: int
    page: int
    limit: int
    total_pages: int
    items: list[DoctorPublic]


class DoctorCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )
    full_name: str = Field(min_length=1, max_length=100)
    gender: Gender
    specialization_id: UUID
    qualification: str = Field(min_length=1, max_length=255)
    registration_number: str = Field(min_length=1, max_length=100)
    practice_start_date: date
    consultation_fee: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2,
    )
    bio: str | None = Field(default=None, max_length=1000)

    @field_validator("practice_start_date")
    @classmethod
    def validate_practice_start_date(cls, value: date) -> date:
        if value > datetime.now(ZoneInfo("Asia/Kolkata")).date():
            raise ValueError("Practice start date cannot be in the future")

        return value

class DoctorRegistration(DoctorCreate):
    registration_certificate: UploadFile

class DoctorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    gender: Gender
    specialization_id: UUID
    qualification: str
    registration_number: str
    practice_start_date: date
    consultation_fee: Decimal
    bio: str | None
    is_approved: bool
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime

class DoctorUpdate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    full_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    gender: Gender | None = None

    specialization_id: UUID | None = None

    qualification: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
    )

    registration_number: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    practice_start_date: date | None = None

    consultation_fee: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2,
    )

    bio: str | None = Field(
        default=None,
        max_length=1000,
    )

    registration_certificate: UploadFile | None = None

    @field_validator("practice_start_date")
    @classmethod
    def validate_practice_start_date(cls, value: date | None):
        if value is not None and value > datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).date():
            raise ValueError(
                "Practice start date cannot be in the future"
            )

        return value

##   Verification Schemas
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