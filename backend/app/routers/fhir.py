from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Appointment, PatientProfile, User


router = APIRouter(prefix="/fhir", tags=["FHIR interoperability"])


@router.get("/Patient/{patient_id}")
def fhir_patient(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "patient" and user.id != patient_id:
        raise HTTPException(status_code=403, detail="You may only access your own FHIR Patient resource")
    if user.role not in {"patient", "doctor", "nurse", "receptionist", "hospital_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    profile = db.get(PatientProfile, patient_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="FHIR Patient not found")
    account = db.get(User, patient_id)
    if account is None:
        raise HTTPException(status_code=404, detail="FHIR Patient not found")
    return {
        "resourceType": "Patient",
        "id": str(patient_id),
        "identifier": [{"system": "urn:smartcare:patient-number", "value": profile.patient_number}],
        "active": account.is_active,
        "name": [{"text": account.full_name}],
        "telecom": (
            [{"system": "phone", "value": account.phone}]
            if account.phone
            else []
        ),
        "birthDate": profile.date_of_birth.isoformat() if profile.date_of_birth else None,
        "gender": profile.gender or "unknown",
        "address": [{"text": profile.address}] if profile.address else [],
    }


@router.get("/Appointment")
def fhir_appointments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    statement = select(Appointment)
    if user.role == "patient":
        statement = statement.where(Appointment.patient_id == user.id)
    elif user.role == "doctor":
        statement = statement.where(Appointment.doctor_id == user.id)
    elif user.role not in {"receptionist", "hospital_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    appointments = db.scalars(statement.order_by(Appointment.appointment_date.desc()).limit(500)).all()
    entries = []
    for appointment in appointments:
        entries.append({
            "resource": {
                "resourceType": "Appointment",
                "id": str(appointment.id),
                "status": "cancelled" if appointment.status == "cancelled" else "booked",
                "start": f"{appointment.appointment_date.isoformat()}T{appointment.appointment_time.isoformat()}",
                "participant": [
                    {"actor": {"reference": f"Patient/{appointment.patient_id}"}},
                    {"actor": {"reference": f"Practitioner/{appointment.doctor_id}"}},
                ],
                "description": appointment.reason,
            }
        })
    return {
        "resourceType": "Bundle",
        "type": "searchset",
        "total": len(entries),
        "entry": entries,
    }
