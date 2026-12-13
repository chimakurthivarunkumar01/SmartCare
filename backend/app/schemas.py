from datetime import date, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models import AppointmentStatus, Role


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: Role
    phone: str | None = None


class PatientRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=128)
    phone: str | None = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class StaffCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=128)
    role: Role
    phone: str | None = Field(default=None, max_length=32)
    department_id: int | None = None
    specialization: str | None = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def doctor_requires_department(self):
        if self.role == Role.DOCTOR and (self.department_id is None or not self.specialization):
            raise ValueError("Doctor accounts require department_id and specialization")
        if self.role == Role.PATIENT:
            raise ValueError("Use patient registration for patient accounts")
        return self


class PatientProfileUpdate(BaseModel):
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=40)
    blood_group: str | None = Field(default=None, max_length=8)
    allergies: str | None = Field(default=None, max_length=2000)
    conditions: str | None = Field(default=None, max_length=2000)
    emergency_contact_name: str | None = Field(default=None, max_length=160)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)
    address: str | None = Field(default=None, max_length=500)


class PatientProfileRead(PatientProfileUpdate):
    model_config = ConfigDict(from_attributes=True)

    patient_number: str
    user_id: int
    full_name: str
    email: EmailStr
    phone: str | None = None


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class DepartmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None


class ScheduleCreate(BaseModel):
    doctor_id: int | None = None
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time


class ScheduleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    doctor_id: int
    weekday: int
    start_time: time
    end_time: time
    is_active: bool


class DoctorRead(BaseModel):
    id: int
    full_name: str
    department: str
    specialization: str
    consultation_minutes: int


class AppointmentCreate(BaseModel):
    doctor_id: int
    patient_id: int | None = None
    appointment_date: date
    appointment_time: time
    reason: str | None = Field(default=None, max_length=1000)


class AppointmentReschedule(BaseModel):
    appointment_date: date
    appointment_time: time


class AppointmentStatusUpdate(BaseModel):
    status: AppointmentStatus


class QueueSummary(BaseModel):
    token: str
    position: int
    people_ahead: int
    estimated_wait_minutes: int
    estimate_note: str


class QueueRow(BaseModel):
    token: str
    position: int
    status: AppointmentStatus
    appointment_time: time
    patient_name: str
    estimated_wait_minutes: int


class AppointmentRead(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    doctor_id: int
    doctor_name: str
    department: str
    appointment_date: date
    appointment_time: time
    status: AppointmentStatus
    reason: str | None = None
    queue: QueueSummary | None = None


class DashboardMetric(BaseModel):
    label: str
    value: int | str
    detail: str


class DashboardSummary(BaseModel):
    role: Role
    greeting: str
    metrics: list[DashboardMetric]
    enabled_modules: list[str]
    planned_modules: list[str]


class LaboratoryTestCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    price: float = Field(default=0, ge=0, le=1_000_000)
    reference_note: str | None = Field(default=None, max_length=2000)


class LaboratoryOrderCreate(BaseModel):
    patient_id: int = Field(gt=0)
    test_id: int = Field(gt=0)


class LaboratoryStatusUpdate(BaseModel):
    status: str


class LaboratoryResultCreate(BaseModel):
    values: str = Field(min_length=1, max_length=20_000)
    extracted_text: str | None = Field(default=None, max_length=20_000)
    released: bool = False


class MedicineCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    manufacturer: str | None = Field(default=None, max_length=160)
    reorder_level: int = Field(default=10, ge=0, le=1_000_000)
    unit: str = Field(default="unit", min_length=1, max_length=32)


class MedicineBatchCreate(BaseModel):
    medicine_id: int = Field(gt=0)
    supplier_id: int | None = Field(default=None, gt=0)
    batch_number: str = Field(min_length=1, max_length=80)
    purchase_price: float = Field(ge=0, le=1_000_000)
    selling_price: float = Field(ge=0, le=1_000_000)
    quantity: int = Field(ge=0, le=1_000_000)
    expiry_date: date


class InventoryTransactionCreate(BaseModel):
    transaction_type: str
    quantity: int = Field(gt=0, le=1_000_000)
    reference: str | None = Field(default=None, max_length=160)


class PrescriptionReview(BaseModel):
    status: str
    notes: str | None = Field(default=None, max_length=2000)


class WardCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=120)


class BedCreate(BaseModel):
    ward_id: int = Field(gt=0)
    bed_number: str = Field(min_length=1, max_length=32)


class BedStatusUpdate(BaseModel):
    status: Literal["available", "occupied", "cleaning", "maintenance"]


class AdmissionCreate(BaseModel):
    patient_id: int = Field(gt=0)
    bed_id: int = Field(gt=0)
    reason: str = Field(min_length=2, max_length=4000)


class DischargeRequest(BaseModel):
    admission_id: int = Field(gt=0)


class DischargeApproval(BaseModel):
    approved_summary: str = Field(min_length=5, max_length=20_000)
    patient_instructions: str | None = Field(default=None, max_length=20_000)
    follow_up_date: date | None = None


class DischargeClearance(BaseModel):
    clearance: Literal["doctor", "nurse", "lab", "pharmacy", "billing"]
    status: Literal["complete"]
    note: str | None = Field(default=None, max_length=1000)


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    method: Literal["mock", "cash", "bank_transfer", "paypal"] = "mock"
    reference: str | None = Field(default=None, max_length=160)


class BillItemCreate(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=2, max_length=255)
    quantity: int = Field(default=1, gt=0, le=1_000_000)
    unit_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)

    @field_validator("category", "description")
    @classmethod
    def require_non_whitespace(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field must contain non-whitespace characters")
        return value


class BillCreate(BaseModel):
    patient_id: int = Field(gt=0)
    discount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    items: list[BillItemCreate] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def discount_cannot_exceed_subtotal(self):
        subtotal = sum(
            (item.unit_price * item.quantity for item in self.items),
            start=Decimal("0.00"),
        )
        if subtotal > Decimal("9999999999.99"):
            raise ValueError("Bill subtotal exceeds the supported maximum")
        if self.discount > subtotal:
            raise ValueError("Discount cannot exceed the bill subtotal")
        return self


class InsuranceClaimCreate(BaseModel):
    patient_id: int = Field(gt=0)
    bill_id: int | None = Field(default=None, gt=0)
    provider: str = Field(min_length=2, max_length=160)
    policy_number: str = Field(min_length=4, max_length=160)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("provider", "policy_number")
    @classmethod
    def normalize_claim_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field must contain non-whitespace characters")
        return value


class InsuranceClaimStatusUpdate(BaseModel):
    status: Literal["under_review", "approved", "rejected"]
    notes: str | None = Field(default=None, max_length=2000)


class NotificationCreate(BaseModel):
    user_id: int = Field(gt=0)
    channel: Literal["in_app", "email", "sms"] = "in_app"
    notification_type: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=1, max_length=4000)
