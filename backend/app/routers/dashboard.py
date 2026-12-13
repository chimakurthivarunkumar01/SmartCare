import csv
import io
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import (
    Admission,
    Appointment,
    AppointmentStatus,
    Bed,
    Bill,
    Complaint,
    DischargeRecord,
    DoctorProfile,
    LaboratoryOrder,
    MedicineBatch,
    PatientProfile,
    Role,
    User,
)
from app.schemas import DashboardMetric, DashboardSummary


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

PLANNED_BY_ROLE = {
    Role.NURSE.value: [],
    Role.PHARMACIST.value: [],
    Role.LAB_TECHNICIAN.value: [],
    Role.RECEPTIONIST.value: [],
    Role.SUPER_ADMIN.value: [],
    Role.HOSPITAL_ADMIN.value: [],
}


@router.get("/summary", response_model=DashboardSummary)
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = date.today()
    metrics: list[DashboardMetric] = []
    enabled: list[str] = []
    planned = PLANNED_BY_ROLE.get(user.role, [])
    if user.role == Role.PATIENT.value:
        upcoming = db.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.patient_id == user.id,
                Appointment.appointment_date >= today,
                Appointment.status.not_in([AppointmentStatus.CANCELLED.value, AppointmentStatus.COMPLETED.value]),
            )
        ) or 0
        completed = db.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.patient_id == user.id,
                Appointment.status == AppointmentStatus.COMPLETED.value,
            )
        ) or 0
        metrics = [
            DashboardMetric(label="Upcoming visits", value=upcoming, detail="Scheduled from today"),
            DashboardMetric(label="Completed visits", value=completed, detail="Your visit history"),
        ]
        enabled = ["Appointments", "Profile", "Queue status"]
    elif user.role == Role.DOCTOR.value:
        today_total = db.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.doctor_id == user.id,
                Appointment.appointment_date == today,
                Appointment.status != AppointmentStatus.CANCELLED.value,
            )
        ) or 0
        waiting = db.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.doctor_id == user.id,
                Appointment.appointment_date == today,
                Appointment.status.in_([AppointmentStatus.SCHEDULED.value, AppointmentStatus.CONFIRMED.value]),
            )
        ) or 0
        metrics = [
            DashboardMetric(label="Today's appointments", value=today_total, detail="Excludes cancelled visits"),
            DashboardMetric(label="Awaiting care", value=waiting, detail="Scheduled or confirmed"),
        ]
        enabled = ["Appointments", "Availability"]
        planned = []
    elif user.role in {Role.SUPER_ADMIN.value, Role.HOSPITAL_ADMIN.value, Role.RECEPTIONIST.value}:
        patients = db.scalar(select(func.count(PatientProfile.user_id))) or 0
        doctors = db.scalar(select(func.count(DoctorProfile.user_id))) or 0
        today_total = db.scalar(
            select(func.count(Appointment.id)).where(Appointment.appointment_date == today)
        ) or 0
        pending = db.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.status == AppointmentStatus.SCHEDULED.value
            )
        ) or 0
        metrics = [
            DashboardMetric(label="Patients", value=patients, detail="Registered patient profiles"),
            DashboardMetric(label="Doctors", value=doctors, detail="Active doctor profiles"),
            DashboardMetric(label="Today's visits", value=today_total, detail="All appointment statuses"),
            DashboardMetric(label="Needs confirmation", value=pending, detail="Scheduled appointments"),
        ]
        enabled = ["Appointments", "Patient directory", "Doctor schedules", "Hospital operations"]
        planned = PLANNED_BY_ROLE.get(user.role, [])
    elif user.role == Role.NURSE.value:
        metrics = [
            DashboardMetric(label="Care workspace", value="Active", detail="Role-approved clinical operations"),
        ]
        enabled = ["Appointments", "Bed status", "Care tasks", "Hospital operations"]
    elif user.role == Role.PHARMACIST.value:
        metrics = [
            DashboardMetric(label="Pharmacy workspace", value="Active", detail="Inventory and prescription operations"),
        ]
        enabled = ["Medicine inventory", "Hospital operations", "Notifications"]
    elif user.role == Role.LAB_TECHNICIAN.value:
        metrics = [
            DashboardMetric(label="Laboratory workspace", value="Active", detail="Test and result operations"),
        ]
        enabled = ["Laboratory orders", "Hospital operations", "Document verification"]
    else:
        metrics = [
            DashboardMetric(label="Workspace", value="Active", detail="This role is permitted to use authorized SmartCare modules.")
        ]
    return DashboardSummary(
        role=Role(user.role),
        greeting=user.full_name,
        metrics=metrics,
        enabled_modules=enabled,
        planned_modules=planned,
    )


@router.get("/analytics")
def analytics(
    from_date: date | None = None,
    to_date: date | None = None,
    department: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role not in {Role.SUPER_ADMIN.value, Role.HOSPITAL_ADMIN.value, Role.RECEPTIONIST.value}:
        raise HTTPException(status_code=403, detail="Only authorized administrators may view analytics")

    appointment_statement = select(Appointment)
    if from_date:
        appointment_statement = appointment_statement.where(Appointment.appointment_date >= from_date)
    if to_date:
        appointment_statement = appointment_statement.where(Appointment.appointment_date <= to_date)
    if department:
        appointment_statement = appointment_statement.join(Appointment.department).where(
            Appointment.department.has(name=department)
        )
    appointments = db.scalars(appointment_statement).all()

    today = date.today()
    return {
        "total_registered_patients": db.scalar(select(func.count(PatientProfile.user_id))) or 0,
        "active_doctors": db.scalar(select(func.count(DoctorProfile.user_id))) or 0,
        "current_admissions": db.scalar(select(func.count(Admission.id)).where(Admission.status == "active")) or 0,
        "available_beds": db.scalar(select(func.count(Bed.id)).where(Bed.status == "available")) or 0,
        "pending_lab_reports": db.scalar(select(func.count(LaboratoryOrder.id)).where(LaboratoryOrder.status.in_(["processing", "awaiting_verification"]))) or 0,
        "pending_bills": db.scalar(select(func.count(Bill.id)).where(Bill.status != "paid")) or 0,
        "pending_discharges": db.scalar(select(func.count(DischargeRecord.id)).where(DischargeRecord.status.in_(["requested", "in_review"]))) or 0,
        "unresolved_complaints": db.scalar(select(func.count(Complaint.id)).where(Complaint.status != "resolved")) or 0,
        "expiring_medicine_batches": db.scalar(
            select(func.count(MedicineBatch.id)).where(
                MedicineBatch.expiry_date >= today,
                MedicineBatch.expiry_date <= today + timedelta(days=30),
            )
        ) or 0,
        "filtered_appointments": len(appointments),
        "appointment_statuses": {
            status: sum(1 for appointment in appointments if appointment.status == status)
            for status in ["scheduled", "confirmed", "checked_in", "in_progress", "completed", "cancelled"]
        },
        "filters": {
            "from_date": from_date.isoformat() if from_date else None,
            "to_date": to_date.isoformat() if to_date else None,
            "department": department,
        },
    }


@router.get("/export/csv")
def export_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role not in {Role.SUPER_ADMIN.value, Role.HOSPITAL_ADMIN.value, Role.RECEPTIONIST.value}:
        raise HTTPException(status_code=403, detail="Only authorized administrators may export dashboard data")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["patient_id", "patient_number", "full_name", "email", "phone"])
    patients = db.scalars(select(PatientProfile)).all()
    for patient in patients:
        writer.writerow([
            patient.user_id,
            patient.patient_number,
            patient.user.full_name,
            patient.user.email,
            patient.user.phone or "",
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="smartcare-patients.csv"'},
    )
