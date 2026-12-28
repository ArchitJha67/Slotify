from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, verify_origin
from app.models import User
from app.schemas import UserResponse, UserUpdate

router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


@router.patch(
    "/me",
    response_model=UserResponse,
    dependencies=[Depends(verify_origin)],
)
async def update_user(
    data: UserUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    current_user.phone_number = data.phone_number

    await db.commit()

    return current_user