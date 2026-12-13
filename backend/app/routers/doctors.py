from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models import (
    Appointment,
    AppointmentStatus,
    Department,
    DoctorProfile,
    DoctorSchedule,
    Role,
    User,
)
from app.schemas import DepartmentCreate, DepartmentRead, DoctorRead, ScheduleCreate, ScheduleRead


router = APIRouter(tags=["Doctors and schedules"])
ADMIN_ROLES = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN)
SCHEDULE_ADMIN_ROLES = (Role.SUPER_ADMIN, Role.HOSPITAL_ADMIN, Role.RECEPTIONIST)


@router.get("/departments", response_model=list[DepartmentRead])
def list_departments(db: Session = Depends(get_db)):
    return list(db.scalars(select(Department).where(Department.is_active.is_(True)).order_by(Department.name)))


@router.post("/departments", response_model=DepartmentRead, status_code=201)
def create_department(
    payload: DepartmentCreate,
    user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    department = Department(name=payload.name.strip(), description=payload.description)
    try:
        db.add(department)
        db.flush()
        record_audit(db, user, "department.created", "department", department.id)
        db.commit()
        db.refresh(department)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A department with this name already exists") from None
    return department


@router.get("/doctors", response_model=list[DoctorRead])
def list_doctors(db: Session = Depends(get_db)):
    rows = db.execute(
        select(User, DoctorProfile, Department)
        .join(DoctorProfile, DoctorProfile.user_id == User.id)
        .join(Department, Department.id == DoctorProfile.department_id)
        .where(User.is_active.is_(True), Department.is_active.is_(True))
        .order_by(User.full_name)
    ).all()
    return [
        DoctorRead(
            id=user.id,
            full_name=user.full_name,
            department=department.name,
            specialization=profile.specialization,
            consultation_minutes=profile.consultation_minutes,
        )
        for user, profile, department in rows
    ]


@router.get("/doctors/{doctor_id}/availability")
def get_availability(
    doctor_id: int,
    on: date = Query(alias="date"),
    db: Session = Depends(get_db),
):
    profile = db.get(DoctorProfile, doctor_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Doctor not found")
    if on < date.today():
        raise HTTPException(status_code=422, detail="Availability date must not be in the past")
    schedules = db.scalars(
        select(DoctorSchedule).where(
            DoctorSchedule.doctor_id == doctor_id,
            DoctorSchedule.weekday == on.weekday(),
            DoctorSchedule.is_active.is_(True),
        ).order_by(DoctorSchedule.start_time)
    ).all()
    booked = set(
        db.scalars(
            select(Appointment.appointment_time).where(
                Appointment.doctor_id == doctor_id,
                Appointment.appointment_date == on,
                Appointment.status != AppointmentStatus.CANCELLED.value,
            )
        ).all()
    )
    slots: list[str] = []
    for schedule in schedules:
        current = datetime.combine(on, schedule.start_time)
        end = datetime.combine(on, schedule.end_time)
        while current + timedelta(minutes=profile.consultation_minutes) <= end:
            if current.time() not in booked and (
                on > date.today() or current.time() > datetime.now().time()
            ):
                slots.append(current.strftime("%H:%M"))
            current += timedelta(minutes=profile.consultation_minutes)
    return {"doctor_id": doctor_id, "date": on.isoformat(), "slots": slots}


@router.get("/doctors/me/schedules", response_model=list[ScheduleRead])
def my_schedules(
    user: User = Depends(require_roles(Role.DOCTOR)),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(DoctorSchedule)
            .where(DoctorSchedule.doctor_id == user.id)
            .order_by(DoctorSchedule.weekday, DoctorSchedule.start_time)
        )
    )


@router.get("/doctors/{doctor_id}/schedules", response_model=list[ScheduleRead])
def doctor_schedules(
    doctor_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.DOCTOR.value:
        if user.id != doctor_id:
            raise HTTPException(status_code=403, detail="Doctors may only view their own schedule")
    elif user.role not in {role.value for role in SCHEDULE_ADMIN_ROLES}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if db.get(DoctorProfile, doctor_id) is None:
        raise HTTPException(status_code=404, detail="Doctor not found")
    return list(
        db.scalars(
            select(DoctorSchedule)
            .where(DoctorSchedule.doctor_id == doctor_id)
            .order_by(DoctorSchedule.weekday, DoctorSchedule.start_time)
        )
    )


@router.post("/doctors/me/schedules", response_model=ScheduleRead, status_code=201)
def create_schedule(
    payload: ScheduleCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.DOCTOR.value:
        doctor_id = user.id
    elif user.role in {role.value for role in SCHEDULE_ADMIN_ROLES}:
        if payload.doctor_id is None:
            raise HTTPException(status_code=422, detail="doctor_id is required for staff scheduling")
        doctor_id = payload.doctor_id
    else:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if db.get(DoctorProfile, doctor_id) is None:
        raise HTTPException(status_code=404, detail="Doctor not found")
    schedule = DoctorSchedule(
        doctor_id=doctor_id,
        weekday=payload.weekday,
        start_time=payload.start_time,
        end_time=payload.end_time,
    )
    try:
        db.add(schedule)
        db.flush()
        record_audit(db, user, "doctor.schedule.created", "doctor_schedule", schedule.id)
        db.commit()
        db.refresh(schedule)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A schedule already exists for this day and start time") from None
    return schedule
