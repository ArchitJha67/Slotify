from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Specialization
from app.schemas import SpecializationResponse

router = APIRouter(
    prefix="/specializations",
    tags=["Specializations"],
)

@router.get(
    "",
    response_model=list[SpecializationResponse]
)
async def get_specialization(
    db: Annotated[AsyncSession, Depends(get_db)]
):
    statement = select(Specialization).order_by(Specialization.name)

    specializations = await db.scalars(statement)

    return specializations.all()