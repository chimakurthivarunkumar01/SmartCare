from datetime import date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.audit import record_audit
from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models import (
    Appointment,
    AppointmentStatus,
    Department,
    DoctorProfile,
    DoctorSchedule,
    PatientProfile,
    QueueCounter,
    QueueToken,
    Role,
    User,
)
from app.notifications import add_in_app_notification
from app.schemas import (
    AppointmentCreate,
    AppointmentRead,
    AppointmentReschedule,
    AppointmentStatusUpdate,
    QueueRow,
    QueueSummary,
)


router = APIRouter(tags=["Appointments and queue"])
STAFF_APPOINTMENT_ROLES = (
    Role.SUPER_ADMIN,
    Role.HOSPITAL_ADMIN,
    Role.DOCTOR,
    Role.RECEPTIONIST,
)
ACTIVE_STATUSES = (
    AppointmentStatus.SCHEDULED.value,
    AppointmentStatus.CONFIRMED.value,
    AppointmentStatus.CHECKED_IN.value,
    AppointmentStatus.IN_PROGRESS.value,
)


def _next_queue_position(db: Session, doctor_id: int, service_date: date) -> int:
    values = {"doctor_id": doctor_id, "service_date": service_date, "last_position": 1}
    if db.bind.dialect.name == "postgresql":
        statement = pg_insert(QueueCounter).values(**values)
    elif db.bind.dialect.name == "sqlite":
        statement = sqlite_insert(QueueCounter).values(**values)
    else:
        raise HTTPException(status_code=503, detail="Queue token generation is unsupported by this database")
    statement = statement.on_conflict_do_update(
        index_elements=[QueueCounter.doctor_id, QueueCounter.service_date],
        set_={"last_position": QueueCounter.last_position + 1},
    ).returning(QueueCounter.last_position)
    return db.execute(statement).scalar_one()


def _check_slot(db: Session, doctor_id: int, appointment_date: date, appointment_time: time) -> DoctorProfile:
    doctor = db.get(DoctorProfile, doctor_id)
    if doctor is None:
        raise HTTPException(status_code=404, detail="Doctor not found")
    now = datetime.now()
    if appointment_date < date.today() or (
        appointment_date == date.today() and appointment_time <= now.time().replace(tzinfo=None)
    ):
        raise HTTPException(status_code=422, detail="Appointment must be scheduled for a future time")
    schedules = db.scalars(
        select(DoctorSchedule).where(
            DoctorSchedule.doctor_id == doctor_id,
            DoctorSchedule.weekday == appointment_date.weekday(),
            DoctorSchedule.is_active.is_(True),
        )
    ).all()
    matching = next(
        (
            schedule
            for schedule in schedules
            if schedule.start_time <= appointment_time < schedule.end_time
        ),
        None,
    )
    if matching is None:
        raise HTTPException(status_code=422, detail="The doctor is not available at this time")
    elapsed_minutes = (
        appointment_time.hour * 60 + appointment_time.minute
        - matching.start_time.hour * 60 - matching.start_time.minute
    )
    if elapsed_minutes % doctor.consultation_minutes != 0:
        raise HTTPException(status_code=422, detail="Choose a time matching the doctor's appointment slots")
    return doctor


def _appointment_read(appointment: Appointment) -> AppointmentRead:
    queue = None
    if appointment.queue_token is not None:
        queue = QueueSummary(
            token=f"Q{appointment.queue_token.position:03d}",
            position=appointment.queue_token.position,
            people_ahead=max(appointment.queue_token.position - 1, 0),
            estimated_wait_minutes=max(appointment.queue_token.position - 1, 0)
            * appointment.doctor.consultation_minutes,
            estimate_note="Approximate planning estimate using configured consultation time; not an ML prediction or a guarantee.",
        )
    return AppointmentRead(
        id=appointment.id,
        patient_id=appointment.patient_id,
        patient_name=appointment.patient.user.full_name,
        doctor_id=appointment.doctor_id,
        doctor_name=appointment.doctor.user.full_name,
        department=appointment.department.name,
        appointment_date=appointment.appointment_date,
        appointment_time=appointment.appointment_time,
        status=appointment.status,
        reason=appointment.reason,
        queue=queue,
    )


def _appointment_query():
    return select(Appointment).options(
        joinedload(Appointment.patient).joinedload(PatientProfile.user),
        joinedload(Appointment.doctor).joinedload(DoctorProfile.user),
        joinedload(Appointment.department),
        joinedload(Appointment.queue_token),
    )


@router.get("/appointments", response_model=list[AppointmentRead])
def list_appointments(
    from_date: date | None = None,
    to_date: date | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = _appointment_query()
    if user.role == Role.PATIENT.value:
        statement = statement.where(Appointment.patient_id == user.id)
    elif user.role == Role.DOCTOR.value:
        statement = statement.where(Appointment.doctor_id == user.id)
    elif user.role not in {role.value for role in STAFF_APPOINTMENT_ROLES}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if from_date:
        statement = statement.where(Appointment.appointment_date >= from_date)
    if to_date:
        statement = statement.where(Appointment.appointment_date <= to_date)
    appointments = db.scalars(
        statement.order_by(Appointment.appointment_date, Appointment.appointment_time)
    ).unique().all()
    return [_appointment_read(item) for item in appointments]


@router.post("/appointments", response_model=AppointmentRead, status_code=201)
def create_appointment(
    payload: AppointmentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.PATIENT.value:
        patient_id = user.id
        if payload.patient_id not in (None, user.id):
            raise HTTPException(status_code=403, detail="Patients can only book for themselves")
    elif user.role in {Role.RECEPTIONIST.value, Role.HOSPITAL_ADMIN.value, Role.SUPER_ADMIN.value}:
        if payload.patient_id is None:
            raise HTTPException(status_code=422, detail="patient_id is required when booking for a patient")
        patient_id = payload.patient_id
    else:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if db.get(PatientProfile, patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    doctor = _check_slot(db, payload.doctor_id, payload.appointment_date, payload.appointment_time)
    appointment = Appointment(
        patient_id=patient_id,
        doctor_id=payload.doctor_id,
        department_id=doctor.department_id,
        appointment_date=payload.appointment_date,
        appointment_time=payload.appointment_time,
        reason=payload.reason,
        status=AppointmentStatus.SCHEDULED.value,
    )
    try:
        db.add(appointment)
        db.flush()
        position = _next_queue_position(db, doctor.user_id, payload.appointment_date)
        db.add(
            QueueToken(
                appointment_id=appointment.id,
                doctor_id=doctor.user_id,
                service_date=payload.appointment_date,
                position=position,
            )
        )
        add_in_app_notification(
            db,
            patient_id,
            "appointment.created",
            "Appointment booked",
            f"Your appointment with Dr. {doctor.user.full_name} is scheduled for {payload.appointment_date.isoformat()} at {payload.appointment_time.strftime('%H:%M')}.",
        )
        record_audit(db, user, "appointment.created", "appointment", appointment.id)
        db.commit()
        appointment = db.scalar(_appointment_query().where(Appointment.id == appointment.id))
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="That appointment slot is no longer available. Choose another time.",
        ) from None
    return _appointment_read(appointment)


@router.post("/appointments/{appointment_id}/reschedule", response_model=AppointmentRead)
def reschedule_appointment(
    appointment_id: int,
    payload: AppointmentReschedule,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appointment = db.scalar(_appointment_query().where(Appointment.id == appointment_id))
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    can_manage = user.role in {
        Role.SUPER_ADMIN.value,
        Role.HOSPITAL_ADMIN.value,
        Role.RECEPTIONIST.value,
    }
    if user.role == Role.PATIENT.value:
        if appointment.patient_id != user.id:
            raise HTTPException(status_code=403, detail="You may only reschedule your own appointments")
    elif not can_manage:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if appointment.status not in {AppointmentStatus.SCHEDULED.value, AppointmentStatus.CONFIRMED.value}:
        raise HTTPException(status_code=409, detail="This appointment can no longer be rescheduled")
    if (
        appointment.appointment_date == payload.appointment_date
        and appointment.appointment_time == payload.appointment_time
    ):
        return _appointment_read(appointment)
    _check_slot(db, appointment.doctor_id, payload.appointment_date, payload.appointment_time)
    try:
        appointment.appointment_date = payload.appointment_date
        appointment.appointment_time = payload.appointment_time
        position = _next_queue_position(db, appointment.doctor_id, payload.appointment_date)
        appointment.queue_token.service_date = payload.appointment_date
        appointment.queue_token.position = position
        add_in_app_notification(
            db,
            appointment.patient_id,
            "appointment.rescheduled",
            "Appointment rescheduled",
            f"Your appointment is now scheduled for {payload.appointment_date.isoformat()} at {payload.appointment_time.strftime('%H:%M')}.",
        )
        record_audit(db, user, "appointment.rescheduled", "appointment", appointment.id)
        db.commit()
        appointment = db.scalar(_appointment_query().where(Appointment.id == appointment.id))
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="That appointment slot is no longer available") from None
    return _appointment_read(appointment)


@router.patch("/appointments/{appointment_id}/status", response_model=AppointmentRead)
def update_appointment_status(
    appointment_id: int,
    payload: AppointmentStatusUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appointment = db.scalar(_appointment_query().where(Appointment.id == appointment_id))
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    target = payload.status.value
    is_patient = user.role == Role.PATIENT.value
    if is_patient:
        if appointment.patient_id != user.id or target != AppointmentStatus.CANCELLED.value:
            raise HTTPException(status_code=403, detail="Patients may only cancel their own appointments")
        if appointment.status not in {AppointmentStatus.SCHEDULED.value, AppointmentStatus.CONFIRMED.value}:
            raise HTTPException(status_code=409, detail="This appointment can no longer be cancelled")
    elif user.role == Role.DOCTOR.value:
        if appointment.doctor_id != user.id:
            raise HTTPException(status_code=403, detail="Doctors may only update their own appointments")
        allowed = {
            AppointmentStatus.SCHEDULED.value: {AppointmentStatus.CONFIRMED.value, AppointmentStatus.CANCELLED.value},
            AppointmentStatus.CONFIRMED.value: {AppointmentStatus.CHECKED_IN.value, AppointmentStatus.CANCELLED.value},
            AppointmentStatus.CHECKED_IN.value: {AppointmentStatus.IN_PROGRESS.value},
            AppointmentStatus.IN_PROGRESS.value: {AppointmentStatus.COMPLETED.value},
        }
        if target not in allowed.get(appointment.status, set()):
            raise HTTPException(status_code=409, detail="Invalid appointment status transition")
    elif user.role in {
        Role.SUPER_ADMIN.value,
        Role.HOSPITAL_ADMIN.value,
        Role.RECEPTIONIST.value,
    }:
        allowed = {
            AppointmentStatus.SCHEDULED.value: {AppointmentStatus.CONFIRMED.value, AppointmentStatus.CANCELLED.value},
            AppointmentStatus.CONFIRMED.value: {AppointmentStatus.CHECKED_IN.value, AppointmentStatus.CANCELLED.value},
        }
        if target not in allowed.get(appointment.status, set()):
            raise HTTPException(status_code=409, detail="Invalid appointment status transition")
    else:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    appointment.status = target
    recipient_id = appointment.doctor_id if is_patient else appointment.patient_id
    actor = "the patient" if is_patient else "hospital staff"
    add_in_app_notification(
        db,
        recipient_id,
        f"appointment.{target}",
        "Appointment updated",
        f"Appointment #{appointment.id} status changed to {target.replace('_', ' ')} by {actor}.",
    )
    record_audit(db, user, "appointment.status.updated", "appointment", appointment.id)
    db.commit()
    appointment = db.scalar(_appointment_query().where(Appointment.id == appointment.id))
    return _appointment_read(appointment)


@router.get("/queue/me", response_model=QueueSummary | None)
def my_queue(
    user: User = Depends(require_roles(Role.PATIENT)),
    db: Session = Depends(get_db),
):
    appointment = db.scalar(
        _appointment_query()
        .join(QueueToken, QueueToken.appointment_id == Appointment.id)
        .where(
            Appointment.patient_id == user.id,
            Appointment.appointment_date == date.today(),
            Appointment.status.in_(ACTIVE_STATUSES),
        )
        .order_by(Appointment.appointment_time)
        .limit(1)
    )
    if appointment is None or appointment.queue_token is None:
        return None
    token = appointment.queue_token
    ahead = db.scalar(
        select(func.count(QueueToken.id))
        .join(Appointment, Appointment.id == QueueToken.appointment_id)
        .where(
            QueueToken.doctor_id == token.doctor_id,
            QueueToken.service_date == token.service_date,
            QueueToken.position < token.position,
            Appointment.status.in_(ACTIVE_STATUSES),
        )
    ) or 0
    duration = appointment.doctor.consultation_minutes
    return QueueSummary(
        token=f"Q{token.position:03d}",
        position=ahead + 1,
        people_ahead=ahead,
        estimated_wait_minutes=ahead * duration,
        estimate_note=f"Approximate estimate based on {duration}-minute configured appointments; not an ML prediction or a guarantee.",
    )


@router.get("/queue/doctor/{doctor_id}", response_model=list[QueueRow])
def doctor_queue(
    doctor_id: int,
    on: date = Query(default_factory=date.today, alias="date"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.DOCTOR.value:
        if user.id != doctor_id:
            raise HTTPException(status_code=403, detail="Doctors may only view their own queue")
    elif user.role not in {
        Role.SUPER_ADMIN.value,
        Role.HOSPITAL_ADMIN.value,
        Role.RECEPTIONIST.value,
    }:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    profile = db.get(DoctorProfile, doctor_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Doctor not found")
    rows = db.execute(
        select(QueueToken, Appointment, User)
        .join(Appointment, Appointment.id == QueueToken.appointment_id)
        .join(User, User.id == Appointment.patient_id)
        .where(
            QueueToken.doctor_id == doctor_id,
            QueueToken.service_date == on,
            Appointment.status.in_(ACTIVE_STATUSES),
        )
        .order_by(QueueToken.position)
    ).all()
    return [
        QueueRow(
            token=f"Q{token.position:03d}",
            position=token.position,
            status=appointment.status,
            appointment_time=appointment.appointment_time,
            patient_name=patient.full_name,
            estimated_wait_minutes=(index - 1) * profile.consultation_minutes,
        )
        for index, (token, appointment, patient) in enumerate(rows, start=1)
    ]
