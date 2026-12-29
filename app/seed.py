import asyncio

from sqlalchemy.dialects.postgresql import insert

from app.database import AsyncSessionLocal, engine
from app.models import Specialization

SPECIALIZATIONS = [
    "Cardiology",
    "Dermatology",
    "Neurology",
    "Orthopedics",
    "Pediatrics",
    "General Medicine",
    "General Surgery",
    "Gynecology",
    "Ophthalmology",
    "Psychiatry",
    "Gastroenterology",
    "Endocrinology",
    "Nephrology",
    "Pulmonology",
    "Urology",
    "Oncology",
    "ENT",
    "Dentistry",
]


async def seed_specializations() -> None:
    async with AsyncSessionLocal() as db, db.begin():
        statement = (
            insert(Specialization)
            .values([
                {"name": name}
                for name in SPECIALIZATIONS
            ])
            .on_conflict_do_nothing(
                index_elements=[Specialization.name]
            )
        )

        await db.execute(statement)

    print("Specializations seeded successfully")


async def main() -> None:
    try:
        await seed_specializations()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())