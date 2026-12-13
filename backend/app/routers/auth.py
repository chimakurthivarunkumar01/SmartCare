from datetime import datetime, timedelta, timezone
from hashlib import sha256
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import settings
from app.dependencies import get_current_user, set_session_cookie
from app.audit import record_audit
from app.models import LoginHistory, PasswordResetToken, PatientProfile, Role, User
from app.schemas import LoginRequest, PatientRegistration, StaffCreate, UserRead
from app.security import create_access_token, hash_password, verify_password
from app.notifications import add_in_app_notification, send_external_notification
from app.models import Notification


router = APIRouter(prefix="/auth", tags=["Authentication"])


def _start_session(response: Response, user: User) -> None:
    set_session_cookie(response, create_access_token(user.id, user.session_version))


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: PatientRegistration, response: Response, db: Session = Depends(get_db)):
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=Role.PATIENT.value,
        phone=payload.phone,
    )
    try:
        db.add(user)
        db.flush()
        db.add(
            PatientProfile(
                user_id=user.id,
                patient_number=f"SC-{user.id:08d}",
            )
        )
        record_audit(db, user, "patient.registered", "patient_profile", user.id)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from None
    _start_session(response, user)
    return user


@router.post("/login", response_model=UserRead)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    now = datetime.now(timezone.utc)
    if user is not None and user.lockout_until is not None:
        lockout_until = user.lockout_until
        if lockout_until.tzinfo is None:
            lockout_until = lockout_until.replace(tzinfo=timezone.utc)
        if lockout_until > now:
            db.add(LoginHistory(
                user_id=user.id,
                success=False,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
            ))
            db.commit()
            raise HTTPException(status_code=423, detail="Account is temporarily locked due to repeated failed sign-in attempts")
        user.lockout_until = None
        user.failed_login_count = 0
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        if user is not None:
            user.failed_login_count = int(user.failed_login_count or 0) + 1
            if user.failed_login_count >= 5:
                user.lockout_until = now + timedelta(minutes=15)
                record_audit(db, user, "account.login.locked", "user", user.id)
            db.add(LoginHistory(user_id=user.id, success=False, ip_address=request.client.host if request.client else None, user_agent=request.headers.get("user-agent")))
            db.commit()
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    user.failed_login_count = 0
    user.lockout_until = None
    db.add(LoginHistory(
        user_id=user.id,
        success=True,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    ))
    db.commit()
    _start_session(response, user)
    return user


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(payload: dict, db: Session = Depends(get_db)):
    email = str(payload.get("email", "")).lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is not None:
        raw_token = secrets.token_urlsafe(32)
        token_hash = sha256(raw_token.encode()).hexdigest()
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))
        add_in_app_notification(
            db,
            user.id,
            "password.reset.requested",
            "Password reset request",
            "A password reset was requested for this account.",
        )
        if settings.app_env == "production" and settings.email_api_url:
            status_value, delivery_error = send_external_notification(
                "email",
                user.email,
                "SmartCare password reset",
                f"A password reset was requested. Use this secure reset link: {settings.password_reset_url}?token={raw_token}",
            )
            db.add(Notification(
                user_id=user.id,
                channel="email",
                notification_type="password.reset.requested",
                title="Password reset request",
                message="Password reset delivery attempted.",
                delivery_status=status_value,
            ))
        db.commit()
        response = {"message": "If the account exists, password reset instructions have been queued."}
        if settings.app_env != "production":
            response["development_token"] = raw_token
        return response
    return {"message": "If the account exists, password reset instructions have been queued."}


@router.post("/reset-password")
def reset_password(payload: dict, db: Session = Depends(get_db)):
    raw_token = str(payload.get("token", ""))
    new_password = str(payload.get("new_password", ""))
    if len(new_password) < 12:
        raise HTTPException(status_code=422, detail="New password must contain at least 12 characters")
    token_hash = sha256(raw_token.encode()).hexdigest()
    reset = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))
    if reset is None or reset.used_at is not None:
        raise HTTPException(status_code=400, detail="Invalid or already used reset token")
    if reset.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Reset token has expired")
    user = db.get(User, reset.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    user.password_hash = hash_password(new_password)
    reset.used_at = datetime.now(timezone.utc)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({PasswordResetToken.used_at: datetime.now(timezone.utc)})
    user.session_version = int(user.session_version or 0) + 1
    user.failed_login_count = 0
    user.lockout_until = None
    record_audit(db, user, "password.reset", "user", user.id)
    db.commit()
    return {"message": "Password updated successfully"}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    response.delete_cookie("smartcare_session", path="/", httponly=True, samesite="strict")
    return response


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserRead)
def update_me(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    full_name = payload.get("full_name")
    phone = payload.get("phone")
    if full_name is not None:
        full_name = str(full_name).strip()
        if not 2 <= len(full_name) <= 160:
            raise HTTPException(status_code=422, detail="Full name must contain 2 to 160 characters")
        user.full_name = full_name
    if phone is not None:
        phone = str(phone).strip()
        if len(phone) > 32:
            raise HTTPException(status_code=422, detail="Phone number is too long")
        user.phone = phone or None
    record_audit(db, user, "account.profile.updated", "user", user.id)
    db.commit()
    db.refresh(user)
    return user


@router.post("/staff", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_staff(
    payload: StaffCreate,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if actor.role not in {Role.SUPER_ADMIN.value, Role.HOSPITAL_ADMIN.value}:
        raise HTTPException(status_code=403, detail="Only hospital administrators can create staff accounts")
    staff = payload
    if staff.role == Role.SUPER_ADMIN and actor.role != Role.SUPER_ADMIN.value:
        raise HTTPException(status_code=403, detail="Only a super admin can provision super admins")
    department = None
    if staff.role == Role.DOCTOR:
        from app.models import Department

        department = db.get(Department, staff.department_id)
        if department is None or not department.is_active:
            raise HTTPException(status_code=422, detail="A valid active department is required")
    user = User(
        email=staff.email.lower(),
        full_name=staff.full_name.strip(),
        password_hash=hash_password(staff.password),
        role=staff.role.value,
        phone=staff.phone,
    )
    try:
        db.add(user)
        db.flush()
        if staff.role == Role.DOCTOR:
            from app.models import DoctorProfile

            db.add(
                DoctorProfile(
                    user_id=user.id,
                    department_id=department.id,
                    specialization=staff.specialization,
                )
            )
        record_audit(db, actor, "staff.account.created", "user", user.id)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from None
    return user


@router.patch("/users/{user_id}/active", response_model=UserRead)
def set_account_active(user_id: int, payload: dict, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if actor.role not in {Role.SUPER_ADMIN.value, Role.HOSPITAL_ADMIN.value}:
        raise HTTPException(status_code=403, detail="Only administrators can change account status")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = bool(payload["is_active"])
    record_audit(db, actor, "account.status.updated", "user", user.id)
    db.commit()
    db.refresh(user)
    return user


@router.get("/login-history")
def login_history(actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if actor.role not in {Role.SUPER_ADMIN.value, Role.HOSPITAL_ADMIN.value}:
        raise HTTPException(status_code=403, detail="Only administrators can view login history")
    rows = db.scalars(select(LoginHistory).order_by(LoginHistory.created_at.desc()).limit(200)).all()
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "success": row.success,
            "ip_address": row.ip_address,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]
