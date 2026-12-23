from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr


class UserCreate(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=8)

class UserResponse(BaseModel):
    model_config= ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr