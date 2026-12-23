from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(str(settings.database_url))


AsyncSessionLocal = async_sessionmaker(
    engine,
    expire_on_commit=False,  # keeps the already loaded attributes accessible after commit which can be helpful in async 
)#                        generally expire on commit expires after each commit and accessing them again may require another db query


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session

        # Using return inside the context manager would exit the context immediately and close the session before the endpoint could use it.
        # Using yield keeps the context active while the endpoint uses the session.