from typing import Annotated

from asyncpg import PostgresError
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.routers import auth, doctors, patients, specializations, users

app = FastAPI(title="Slotify")

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(patients.router)
app.include_router(specializations.router)
app.include_router(doctors.router)


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/health/db")
async def database_health(db: Annotated[AsyncSession,Depends(get_db)]):
    try:
        await db.execute(text("SELECT 1"))
    except (OSError, PostgresError, SQLAlchemyError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable"
        ) from None

    return {"database": "connected"}

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc: RequestValidationError):
    errors=[
        {
            "loc": error["loc"],
            "msg": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": errors
        }
    )