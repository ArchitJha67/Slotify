from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.schemas import UserCreate, UserResponse
from app.security import hash_password

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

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
