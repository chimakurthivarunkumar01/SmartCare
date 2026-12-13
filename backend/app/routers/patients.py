from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models import Appointment, PatientProfile, Role, User
from app.schemas import PatientProfileRead, PatientProfileUpdate


router = APIRouter(prefix="/patients", tags=["Patients"])
PATIENT_LOOKUP_ROLES = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.RECEPTIONIST, Role.DOCTOR)


def _profile_payload(profile: PatientProfile, user: User) -> dict:
    return {
        **{field: getattr(profile, field) for field in PatientProfileUpdate.model_fields},
        "patient_number": profile.patient_number,
        "user_id": profile.user_id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
    }


@router.get("/me", response_model=PatientProfileRead)
def get_my_profile(
    user: User = Depends(require_roles(Role.PATIENT)),
    db: Session = Depends(get_db),
):
    profile = db.get(PatientProfile, user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Patient profile not found")
    return _profile_payload(profile, user)


@router.patch("/me", response_model=PatientProfileRead)
def update_my_profile(
    payload: PatientProfileUpdate,
    user: User = Depends(require_roles(Role.PATIENT)),
    db: Session = Depends(get_db),
):
    profile = db.get(PatientProfile, user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Patient profile not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    record_audit(db, user, "patient.profile.updated", "patient_profile", user.id)
    db.commit()
    db.refresh(profile)
    return _profile_payload(profile, user)


@router.get("", response_model=list[PatientProfileRead])
def search_patients(
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_roles(*PATIENT_LOOKUP_ROLES)),
    db: Session = Depends(get_db),
):
    statement = select(PatientProfile, User).join(User, User.id == PatientProfile.user_id)
    if user.role == Role.DOCTOR.value:
        statement = statement.join(Appointment, Appointment.patient_id == PatientProfile.user_id).where(
            Appointment.doctor_id == user.id
        )
    if q:
        term = f"%{q.strip()}%"
        statement = statement.where(
            or_(User.full_name.ilike(term), User.email.ilike(term), PatientProfile.patient_number.ilike(term))
        )
    rows = db.execute(statement.distinct().order_by(User.full_name).offset(offset).limit(limit)).all()
    return [_profile_payload(profile, patient) for profile, patient in rows]


@router.get("/{patient_id}", response_model=PatientProfileRead)
def get_patient(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.PATIENT.value and user.id != patient_id:
        raise HTTPException(status_code=403, detail="You may only view your own profile")
    if user.role not in {role.value for role in PATIENT_LOOKUP_ROLES} | {Role.PATIENT.value}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if user.role == Role.DOCTOR.value:
        has_care_relationship = db.scalar(
            select(Appointment.id).where(
                Appointment.patient_id == patient_id,
                Appointment.doctor_id == user.id,
            ).limit(1)
        )
        if has_care_relationship is None:
            raise HTTPException(status_code=403, detail="No care relationship exists for this patient")
    profile = db.get(PatientProfile, patient_id)
    patient = db.get(User, patient_id)
    if profile is None or patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return _profile_payload(profile, patient)
