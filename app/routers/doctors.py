import logging
from math import ceil
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.database import get_db
from app.dependencies import get_current_user, verify_origin
from app.models import Doctor, Specialization, User
from app.schemas import (
    DoctorPublic,
    DoctorRegistration,
    DoctorResponse,
    DoctorUpdate,
    PaginatedDoctorResponse,
)
from app.storage import delete_certificate, save_certificate

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/doctors",
    tags=["Doctors"],
)

##  Register Docotr
@router.post(
    "/register",
    response_model=DoctorResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin)]
)
async def register_doctor(
    data: Annotated[
        DoctorRegistration,
        Form(media_type="multipart/form-data"),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Check email verification
    if current_user.email_verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required",
        )

    # Check existing docotor profile
    statement = select(Doctor.id).where(
        Doctor.user_id == current_user.id
    )
    existing_doctor = await db.scalar(statement)

    if existing_doctor is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Doctor profile already exists"
        )

    # Check specialization
    specialization = await db.get(
        Specialization,
        data.specialization_id,
    )

    if specialization is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Specialization not found",
        )

    # Validate and save certificate
    certificate_path = await save_certificate(
        data.registration_certificate
    )

    # Create doctor profile
    statement = (
        insert(Doctor)
        .values(
            user_id=current_user.id,
            full_name=data.full_name,
            gender=data.gender,
            specialization_id=data.specialization_id,
            qualification=data.qualification,
            registration_number=data.registration_number,
            registration_certificate=certificate_path,
            practice_start_date=data.practice_start_date,
            consultation_fee=data.consultation_fee,
            bio=data.bio,
        )
        .on_conflict_do_nothing()
        .returning(Doctor)
    )

    try:
        doctor = await db.scalar(statement)

    except SQLAlchemyError:
        await db.rollback()
        await delete_certificate(certificate_path)
        raise

    if doctor is None:
        await db.rollback()
        await delete_certificate(certificate_path)

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Doctor profile or registration number already exists",
        )

    await db.commit()

    return doctor


##    Current Doctor 
@router.get(
    "/me",
    response_model=DoctorResponse
)
async def get_doctor_profile(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)]
):
    statement = select(Doctor).where(
        Doctor.user_id == current_user.id
    )
    doctor = await db.scalar(statement)

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )

    return doctor


##  Update Doctor endpoint
@router.patch(
    "/me",
    response_model=DoctorResponse,
    dependencies=[Depends(verify_origin)],
)
async def update_doctor_profile(
    data: Annotated[
        DoctorUpdate,
        Form(media_type="multipart/form-data"),
    ],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Retrieve and lock doctor profile
    statement = (
        select(Doctor)
        .where(Doctor.user_id == current_user.id)
        .with_for_update()
    )

    doctor = await db.scalar(statement)

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found",
        )

    update_data = data.model_dump(
    exclude_unset=True,
    exclude_none=True,
    exclude={"registration_certificate"},
    )

    if not update_data and data.registration_certificate is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    # Validate specialization
    if "specialization_id" in update_data:
        specialization = await db.get(
            Specialization,
            update_data["specialization_id"],
        )

        if specialization is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Specialization not found",
            )

    requires_reapproval = False

    # Update changed fields
    for field, value in update_data.items():
        if getattr(doctor, field) != value:
            setattr(doctor, field, value)

            if field != "bio":
                requires_reapproval = True

    # Handle certificate replacement
    old_certificate = doctor.registration_certificate
    new_certificate = None

    if data.registration_certificate is not None:
        new_certificate = await save_certificate(
            data.registration_certificate
        )

        doctor.registration_certificate = new_certificate
        requires_reapproval = True

    # Reset approval
    if requires_reapproval:
        doctor.is_approved = False
        doctor.rejection_reason = None

    try:
        await db.flush()

    except SQLAlchemyError as exc:
        await db.rollback()

        if new_certificate is not None:
            await delete_certificate(new_certificate)

        if (
            isinstance(exc, IntegrityError)
            and getattr(exc.orig, "sqlstate", None) == "23505"
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Registration number already exists",
            ) from None

        raise

    await db.commit()

    # Delete previous certificate after successful commit
    if new_certificate is not None:
        try:
            await delete_certificate(old_certificate)
        except (OSError, ValueError):
            logger.exception("Failed to delete previous certificate")

    await db.refresh(doctor)

    return doctor


##   Paginated Doctor Response 
@router.get(
    "",
    response_model=PaginatedDoctorResponse,
)
async def get_doctors(
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    specialization_id: UUID | None = None,
):
    offset = (page - 1) * limit

    # Build filters
    filters = [Doctor.is_approved.is_(True)]

    if specialization_id is not None:
        filters.append(
            Doctor.specialization_id == specialization_id
        )

    # Count matching doctors
    count_statement = select(func.count(Doctor.id)).where(
        *filters
    )

    total = await db.scalar(count_statement)

    if total is None:
        total = 0

    # Retrieve matching doctors
    statement = (
        select(Doctor)
        .options(joinedload(Doctor.specialization))
        .where(*filters)
        .order_by(Doctor.full_name, Doctor.id)
        .offset(offset)
        .limit(limit)
    )

    result = await db.scalars(statement)
    doctors = result.all()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": ceil(total / limit),
        "items": doctors,
    }


##   Get Individual Doctor
@router.get(
    "/{doctor_id}",
    response_model=DoctorPublic
)
async def get_doctor(
    doctor_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    statement = (
        select(Doctor)
        .options(joinedload(Doctor.specialization))
        .where(
            Doctor.id == doctor_id,
            Doctor.is_approved == True,
        )
    )
    doctor = await db.scalar(statement)

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found",
        )

    return doctor

# We generally define fixed path before dynamic path as fastapi can try to covert me into uuid which can cause error