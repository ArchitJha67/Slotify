from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, verify_origin
from app.models import Patient, User
from app.schemas import PatientCreate, PatientResponse, PatientUpdate

router = APIRouter(
    prefix="/patients",
    tags=["Patients"],
)


##   Create Patient
@router.post(
    "",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_origin)],
)
async def create_patient(
    data: PatientCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if current_user.email_verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification required",
        )

    # Lock the user row
    statement = (
        select(User.id)
        .where(User.id == current_user.id)
        .with_for_update()
    )

    await db.execute(statement)

    # Count existing patient profiles
    statement = select(func.count(Patient.id)).where(
        Patient.user_id == current_user.id
    )

    patient_count = await db.scalar(statement)

    if patient_count is not None and patient_count >= 10:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Maximum of 10 patient profiles allowed",
        )

    # Create patient profile
    patient = Patient(
        user_id=current_user.id,
        full_name=data.full_name,
        date_of_birth=data.date_of_birth,
        gender=data.gender,
        relationship_to_user=data.relationship_to_user,
    )

    db.add(patient)

    await db.commit()
    await db.refresh(patient)

    return patient



##   Get All Patient
@router.get(
    "",
    response_model=list[PatientResponse],
)
async def get_patients(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)]
):
    statement=(
        select(Patient)
        .where(Patient.user_id == current_user.id)
        .order_by(Patient.created_at, Patient.id)
    )

    patients = await db.scalars(statement)

    return patients.all()


##   Get Indivisual Patient
@router.get(
    "/{patient_id}",
    response_model=PatientResponse
)
async def get_patient(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)]
):
    statement = select(Patient).where(
        Patient.id == patient_id,
        Patient.user_id == current_user.id
    )

    patient = await db.scalar(statement)

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient Not Found"
        )

    return patient


##   Partial Update Patient
@router.patch(
    "/{patient_id}",
    response_model=PatientResponse,
    dependencies=[Depends(verify_origin)]
)
async def update_patient(
    patient_id: UUID,
    data: PatientUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)]
):
    statement = select(Patient).where(
        Patient.id == patient_id,
        Patient.user_id == current_user.id
    )

    patient = await db.scalar(statement)

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No patient Found"
        )

    update_data = data.model_dump(exclude_unset=True)  # Only fields explicitly submitted by the user are included. 
    #                                                  This prevents accidentally overwriting existing database values.
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    for field, value in update_data.items():   # setattr(patient, "full_name", "Archit Kumar Jha")  Is equivalent to: patient.full_name = "Archit Kumar Jha"
        setattr(patient, field, value)   #  setattr() is a built-in Python function that dynamically assigns an object's attribute.

    await db.commit()
    await db.refresh(patient)

    return patient


##    Delete Patient
@router.delete(
    "/{patient_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_origin)]
)
async def delete_patient(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)]
):
    
    statement = select(Patient).where(
        Patient.id == patient_id,
        Patient.user_id == current_user.id,
    )

    patient = await db.scalar(statement)

    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )

    await db.delete(patient)
    await db.commit()