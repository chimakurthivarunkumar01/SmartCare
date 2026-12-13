from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from uuid import uuid4
import io
import httpx

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import record_audit
from app.database import get_db
from app.dependencies import get_current_user
from app.models import (
    Admission,
    Bed,
    Bill,
    BillItem,
    Complaint,
    ComplaintCategory,
    ConsentRecord,
    DischargeRecord,
    EmergencyAlert,
    HospitalFloorMap,
    HospitalLocation,
    InsuranceClaim,
    LaboratoryOrder,
    LaboratoryResult,
    LaboratoryTest,
    InventoryTransaction,
    MedicalRecord,
    MedicationAdministration,
    Medicine,
    MedicineBatch,
    MLPrediction,
    MLModelVersion,
    Notification,
    NursingTask,
    PatientProfile,
    Payment,
    Prescription,
    PrescriptionItem,
    Role,
    UploadedDocument,
    User,
    Ward,
)
from app.config import settings
from app.ml import predict
from app.notifications import add_in_app_notification, send_external_notification
from app.payment_providers import (
    capture_paypal_order,
    create_paypal_order,
    paypal_configured,
    payer_configured,
    submit_approved_payer_claim,
)
from app.report_extraction import extract_image_text, extract_structured_values
from app.drug_safety import check_prescription
from app.rag import retrieve_approved_hospital_knowledge
from app.schemas import (
    InventoryTransactionCreate,
    LaboratoryOrderCreate,
    LaboratoryResultCreate,
    LaboratoryStatusUpdate,
    LaboratoryTestCreate,
    AdmissionCreate,
    BedCreate,
    BedStatusUpdate,
    BillCreate,
    DischargeApproval,
    DischargeClearance,
    DischargeRequest,
    InsuranceClaimCreate,
    InsuranceClaimStatusUpdate,
    MedicineBatchCreate,
    MedicineCreate,
    NotificationCreate,
    PaymentCreate,
    PrescriptionReview,
    WardCreate,
)


router = APIRouter(tags=["Hospital operations"])
DOCUMENT_ROOT = Path(__file__).resolve().parents[2] / "private_documents"
DOCUMENT_ROOT.mkdir(parents=True, exist_ok=True)
ALLOWED_DOCUMENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}


def _require(user: User, roles: set[str]) -> None:
    if user.role not in roles:
        raise HTTPException(status_code=403, detail="Insufficient permissions")


def _require_patient_record_access(db: Session, user: User, patient_id: int) -> None:
    if user.role == "patient":
        if user.id != patient_id:
            raise HTTPException(status_code=403, detail="You may only access your own health records")
        return
    if user.role in {"hospital_admin", "super_admin"}:
        return
    if user.role == "doctor":
        from app.models import Appointment
        relationship = db.scalar(
            select(Appointment.id).where(
                Appointment.patient_id == patient_id,
                Appointment.doctor_id == user.id,
            )
        )
        if relationship is not None:
            return
    if user.role == "nurse":
        assigned_task = db.scalar(
            select(NursingTask.id).where(
                NursingTask.patient_id == patient_id,
                NursingTask.assigned_to == user.id,
            )
        )
        if assigned_task is not None:
            return
    raise HTTPException(status_code=403, detail="You are not authorized for this patient's records")


@router.post("/medical-records")
def create_medical_record(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"super_admin", "hospital_admin", "doctor", "nurse"})
    patient_id = int(payload["patient_id"])
    if user.role == "doctor":
        from app.models import Appointment
        relationship = db.scalar(select(Appointment.id).where(Appointment.patient_id == patient_id, Appointment.doctor_id == user.id))
        if relationship is None:
            raise HTTPException(status_code=403, detail="No care relationship exists for this patient")
    record = MedicalRecord(
        patient_id=patient_id,
        appointment_id=payload.get("appointment_id"),
        record_type=payload["record_type"],
        title=payload["title"],
        content=payload["content"],
        created_by=user.id,
    )
    db.add(record)
    record_audit(db, user, "medical_record.created", "medical_record", str(patient_id))
    db.commit()
    db.refresh(record)
    return {"id": record.id, "patient_id": record.patient_id, "record_type": record.record_type, "title": record.title, "content": record.content, "created_at": record.created_at.isoformat()}


@router.get("/patients/{patient_id}/timeline")
def patient_timeline(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_patient_record_access(db, user, patient_id)
    if db.get(PatientProfile, patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    record_audit(db, user, "patient_timeline.viewed", "patient_profile", str(patient_id))
    db.commit()
    records = db.scalars(select(MedicalRecord).where(MedicalRecord.patient_id == patient_id).order_by(MedicalRecord.created_at.desc())).all()
    documents = db.scalars(select(UploadedDocument).where(UploadedDocument.patient_id == patient_id).order_by(UploadedDocument.created_at.desc())).all()
    return {
        "records": [{"id": r.id, "type": r.record_type, "title": r.title, "content": r.content, "created_at": r.created_at.isoformat()} for r in records],
        "documents": [{"id": d.id, "category": d.category, "name": d.original_name, "created_at": d.created_at.isoformat()} for d in documents],
    }


@router.post("/documents")
async def upload_document(
    patient_id: int = Form(...),
    category: str = Form("medical_report"),
    language: str = Form("en"),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "patient" and user.id != patient_id:
        raise HTTPException(status_code=403, detail="Patients may only upload their own documents")
    if user.role not in {"patient", "doctor", "nurse", "receptionist", "hospital_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if db.get(PatientProfile, patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    if file.content_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(status_code=415, detail="Only PDF and PNG/JPEG/WEBP images are accepted")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Document exceeds the 10 MB limit")
    stored_name = f"{uuid4().hex}_{Path(file.filename or 'document').name}"
    stored_path = DOCUMENT_ROOT / stored_name
    stored_path.write_bytes(content)
    document = UploadedDocument(
        patient_id=patient_id,
        uploaded_by=user.id,
        category=category,
        original_name=file.filename or "document",
        stored_name=stored_name,
        mime_type=file.content_type,
        size_bytes=len(content),
        language=language,
        explanation="Extraction not performed. This document requires authorized clinical or laboratory verification.",
    )
    db.add(document)
    record_audit(db, user, "document.uploaded", "uploaded_document", str(patient_id))
    db.commit()
    db.refresh(document)
    return {"id": document.id, "category": document.category, "name": document.original_name, "explanation": document.explanation, "safety_notice": "Never use this explanation as a diagnosis or for changing treatment."}


@router.get("/documents/{document_id}")
def download_document(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    document = db.get(UploadedDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    _require_patient_record_access(db, user, document.patient_id)
    stored_path = DOCUMENT_ROOT / document.stored_name
    if not stored_path.is_file():
        raise HTTPException(status_code=404, detail="Stored document is unavailable")
    record_audit(db, user, "document.downloaded", "uploaded_document", str(document.id))
    db.commit()
    return FileResponse(
        stored_path,
        media_type=document.mime_type,
        filename=document.original_name,
    )


@router.post("/documents/{document_id}/extract")
def extract_document(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    document = db.get(UploadedDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    _require_patient_record_access(db, user, document.patient_id)

    stored_path = DOCUMENT_ROOT / document.stored_name
    if not stored_path.is_file():
        raise HTTPException(status_code=404, detail="Stored document is unavailable")

    extracted_text = ""
    uncertain = True
    if document.mime_type == "application/pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(stored_path))
            extracted_text = "\n".join(page.extract_text() or "" for page in reader.pages)
            uncertain = len(extracted_text.strip()) == 0
        except Exception:
            uncertain = True
    else:
        extracted_text, uncertain = extract_image_text(stored_path)

    record_audit(db, user, "document.extracted", "uploaded_document", str(document.id))
    db.commit()
    structured_values = extract_structured_values(extracted_text)
    explanation_lines = [
        f"{row['name']}: {row['value']}" + (f" {row['unit']}" if row.get("unit") else "")
        for row in structured_values[:20]
    ]
    summary = (
        "Extracted values require professional interpretation. "
        + ("No test values were clearly extracted." if not explanation_lines else "Extracted values: " + "; ".join(explanation_lines))
    )
    summary_te = (
        "ఎక్స్‌ట్రాక్ట్ చేసిన విలువలు వైద్య నిపుణుల వివరణ అవసరం. "
        + ("స్పష్టమైన పరీక్ష విలువలు గుర్తించబడలేదు." if not explanation_lines else "ఎక్స్‌ట్రాక్ట్ చేసిన విలువలు: " + "; ".join(explanation_lines))
    )
    document.explanation = summary
    db.commit()
    return {
        "document_id": document.id,
        "original_text": extracted_text,
        "structured_values": structured_values,
        "summary": summary if document.language != "te" else summary_te,
        "summary_en": summary,
        "summary_te": summary_te,
        "uncertain_extraction": uncertain,
        "language": document.language,
        "safety_notice": "Extracted text is not a diagnosis. Reference ranges are not invented. Professional interpretation is required.",
    }


@router.post("/prescriptions")
def create_prescription(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"super_admin", "doctor"})
    prescription = Prescription(
        patient_id=int(payload["patient_id"]),
        doctor_id=user.id,
        appointment_id=payload.get("appointment_id"),
        status="pending_review",
        notes=payload.get("notes"),
    )
    db.add(prescription)
    db.flush()
    allergies = payload.get("allergy_names", [])
    for item in payload["items"]:
        db.add(PrescriptionItem(
            prescription_id=prescription.id,
            medicine_name=item["medicine_name"],
            dosage=item["dosage"],
            schedule=item["schedule"],
            duration=item["duration"],
            instructions=item.get("instructions"),
        ))
    record_audit(db, user, "prescription.created", "prescription", str(prescription.id))
    db.commit()
    db.refresh(prescription)
    safety = check_prescription(
        [item["medicine_name"] for item in payload["items"]],
        [str(item).strip() for item in allergies if str(item).strip()],
    )
    return {
        "id": prescription.id,
        "status": prescription.status,
        "safety_flags": safety,
        "clinical_notice": "Prescriptions require authorized pharmacist and doctor review.",
    }


@router.get("/patients/{patient_id}/prescriptions")
def list_prescriptions(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_patient_record_access(db, user, patient_id)
    prescriptions = db.scalars(select(Prescription).where(Prescription.patient_id == patient_id).order_by(Prescription.created_at.desc())).all()
    result = []
    for prescription in prescriptions:
        items = db.scalars(select(PrescriptionItem).where(PrescriptionItem.prescription_id == prescription.id)).all()
        result.append({"id": prescription.id, "status": prescription.status, "notes": prescription.notes, "created_at": prescription.created_at.isoformat(), "items": [{"medicine_name": i.medicine_name, "dosage": i.dosage, "schedule": i.schedule, "duration": i.duration} for i in items]})
    return result


@router.get("/laboratory/tests")
def list_lab_tests(
    q: str | None = Query(default=None, max_length=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require(user, {"patient", "doctor", "receptionist", "lab_technician", "hospital_admin", "super_admin"})
    statement = select(LaboratoryTest).order_by(LaboratoryTest.name)
    if q and q.strip():
        statement = statement.where(LaboratoryTest.name.ilike(f"%{q.strip()}%"))
    tests = db.scalars(statement.limit(100)).all()
    return [
        {
            "id": test.id,
            "name": test.name,
            "category": test.category,
            "price": float(test.price),
            "reference_note": test.reference_note,
        }
        for test in tests
    ]


@router.post("/laboratory/tests")
def create_lab_test(payload: LaboratoryTestCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"lab_technician", "hospital_admin", "super_admin"})
    test = LaboratoryTest(**payload.model_dump())
    db.add(test)
    record_audit(db, user, "laboratory_test.created", "laboratory_test", payload.name)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A laboratory test with this name already exists") from None
    db.refresh(test)
    return {"id": test.id, "name": test.name, "category": test.category}


@router.post("/laboratory/orders")
def create_lab_order(payload: LaboratoryOrderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"doctor", "receptionist", "hospital_admin", "super_admin"})
    if db.get(PatientProfile, payload.patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    if db.get(LaboratoryTest, payload.test_id) is None:
        raise HTTPException(status_code=404, detail="Laboratory test not found")
    if user.role == "doctor":
        from app.models import Appointment
        has_care_relationship = db.scalar(
            select(Appointment.id).where(
                Appointment.patient_id == payload.patient_id,
                Appointment.doctor_id == user.id,
            )
        )
        if has_care_relationship is None:
            raise HTTPException(status_code=403, detail="No care relationship exists for this patient")
    order = LaboratoryOrder(patient_id=payload.patient_id, test_id=payload.test_id, ordered_by=user.id)
    db.add(order)
    db.flush()
    record_audit(db, user, "laboratory_order.created", "laboratory_order", str(order.id))
    db.commit()
    db.refresh(order)
    return {"id": order.id, "status": order.status}


@router.get("/laboratory/orders")
def list_lab_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"patient", "doctor", "receptionist", "lab_technician", "hospital_admin", "super_admin"})
    statement = select(LaboratoryOrder)
    if user.role == "patient":
        statement = statement.where(LaboratoryOrder.patient_id == user.id)
    elif user.role in {"doctor", "receptionist"}:
        statement = statement.where(LaboratoryOrder.ordered_by == user.id)
    orders = db.scalars(statement.order_by(LaboratoryOrder.created_at.desc()).limit(200)).all()
    result = []
    for order in orders:
        test = db.get(LaboratoryTest, order.test_id)
        lab_result = db.scalar(select(LaboratoryResult).where(LaboratoryResult.order_id == order.id))
        if user.role == "patient" and lab_result is not None and not lab_result.released:
            lab_result = None
        result.append({
            "id": order.id,
            "patient_id": order.patient_id if user.role != "patient" else None,
            "test_id": order.test_id,
            "test_name": test.name if test else "Unknown test",
            "status": order.status,
            "created_at": order.created_at.isoformat(),
            "result": {
                "values": lab_result.values,
                "created_at": lab_result.created_at.isoformat(),
                "disclaimer": lab_result.interpretation_disclaimer,
            } if lab_result is not None else None,
        })
    return result


@router.patch("/laboratory/orders/{order_id}/status")
def update_lab_order(order_id: int, payload: LaboratoryStatusUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"lab_technician", "hospital_admin", "super_admin"})
    order = db.get(LaboratoryOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Laboratory order not found")
    transitions = {
        "requested": {"sample_collected", "cancelled"},
        "sample_collected": {"processing", "cancelled"},
        "processing": {"awaiting_verification", "cancelled"},
        "awaiting_verification": {"processing", "cancelled"},
    }
    if payload.status not in transitions.get(order.status, set()):
        raise HTTPException(status_code=422, detail="Invalid laboratory status transition")
    order.status = payload.status
    record_audit(db, user, "laboratory_order.status.updated", "laboratory_order", str(order.id))
    db.commit()
    return {"id": order.id, "status": order.status}


@router.post("/laboratory/orders/{order_id}/result")
def verify_lab_result(order_id: int, payload: LaboratoryResultCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"lab_technician", "hospital_admin", "super_admin"})
    order = db.get(LaboratoryOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Laboratory order not found")
    if order.status != "awaiting_verification":
        raise HTTPException(status_code=409, detail="Move the order to awaiting verification before entering results")
    if db.scalar(select(LaboratoryResult.id).where(LaboratoryResult.order_id == order_id)) is not None:
        raise HTTPException(status_code=409, detail="A result already exists for this order")
    if payload.released:
        raise HTTPException(status_code=422, detail="Create the result first, then release it after verification")
    result = LaboratoryResult(
        order_id=order_id,
        values=payload.values,
        extracted_text=payload.extracted_text,
        released=False,
    )
    db.add(result)
    order.status = "awaiting_verification"
    record_audit(db, user, "laboratory_result.verified", "laboratory_result", str(order_id))
    db.commit()
    db.refresh(result)
    return {"id": result.id, "released": result.released, "status": order.status, "disclaimer": result.interpretation_disclaimer}


@router.patch("/laboratory/orders/{order_id}/result/release")
def release_lab_result(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"lab_technician", "hospital_admin", "super_admin"})
    order = db.get(LaboratoryOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Laboratory order not found")
    result = db.scalar(select(LaboratoryResult).where(LaboratoryResult.order_id == order_id))
    if result is None:
        raise HTTPException(status_code=404, detail="Laboratory result has not been entered")
    if result.released:
        raise HTTPException(status_code=409, detail="Laboratory result is already released")
    result.released = True
    result.verified_by = user.id
    order.status = "completed"
    record_audit(db, user, "laboratory_result.released", "laboratory_result", str(order_id))
    db.commit()
    return {
        "order_id": order.id,
        "released": result.released,
        "status": order.status,
        "disclaimer": result.interpretation_disclaimer,
    }


@router.post("/medicines")
def create_medicine(payload: MedicineCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"pharmacist", "hospital_admin", "super_admin"})
    medicine = Medicine(**payload.model_dump())
    db.add(medicine)
    record_audit(db, user, "medicine.created", "medicine", medicine.name)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A medicine with this name already exists") from None
    db.refresh(medicine)
    return {"id": medicine.id, "name": medicine.name, "category": medicine.category}


@router.post("/medicine-batches")
def create_medicine_batch(payload: MedicineBatchCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"pharmacist", "hospital_admin", "super_admin"})
    if db.get(Medicine, payload.medicine_id) is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    if payload.quantity > 0 and payload.expiry_date <= date.today():
        raise HTTPException(status_code=422, detail="Cannot receive stock for an expired batch")
    if db.scalar(
        select(MedicineBatch.id).where(
            MedicineBatch.medicine_id == payload.medicine_id,
            MedicineBatch.batch_number == payload.batch_number,
        )
    ) is not None:
        raise HTTPException(status_code=409, detail="Batch number already exists for this medicine")
    from app.models import Supplier
    if payload.supplier_id is not None and db.get(Supplier, payload.supplier_id) is None:
        raise HTTPException(status_code=404, detail="Supplier not found")
    batch = MedicineBatch(
        **payload.model_dump(),
    )
    db.add(batch)
    db.flush()
    if batch.quantity:
        db.add(InventoryTransaction(
            batch_id=batch.id,
            transaction_type="received",
            quantity=batch.quantity,
            reference="initial batch receipt",
            created_by=user.id,
        ))
    record_audit(db, user, "medicine_batch.created", "medicine_batch", batch.batch_number)
    db.commit()
    db.refresh(batch)
    return {"id": batch.id, "batch_number": batch.batch_number, "quantity": batch.quantity}


@router.get("/inventory")
def inventory(
    q: str | None = Query(default=None, max_length=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require(user, {"pharmacist", "hospital_admin", "super_admin"})
    statement = select(Medicine).order_by(Medicine.name)
    if q and q.strip():
        statement = statement.where(Medicine.name.ilike(f"%{q.strip()}%"))
    medicines = db.scalars(statement.limit(200)).all()
    result = []
    today = date.today()
    for medicine in medicines:
        batches = db.scalars(select(MedicineBatch).where(MedicineBatch.medicine_id == medicine.id)).all()
        quantity = sum(batch.quantity for batch in batches)
        expiring = [batch.batch_number for batch in batches if batch.expiry_date <= today + timedelta(days=30)]
        result.append({
            "id": medicine.id,
            "name": medicine.name,
            "category": medicine.category,
            "quantity": quantity,
            "reorder_level": medicine.reorder_level,
            "low_stock": quantity <= medicine.reorder_level,
            "expiring_batches": expiring,
            "batches": [
                {
                    "id": batch.id,
                    "batch_number": batch.batch_number,
                    "quantity": batch.quantity,
                    "expiry_date": batch.expiry_date.isoformat(),
                    "selling_price": float(batch.selling_price),
                }
                for batch in batches
            ],
        })
    return result


@router.post("/medicine-batches/{batch_id}/transactions")
def create_inventory_transaction(
    batch_id: int,
    payload: InventoryTransactionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require(user, {"pharmacist", "hospital_admin", "super_admin"})
    if payload.transaction_type not in {"received", "dispensed"}:
        raise HTTPException(status_code=422, detail="Transaction type must be received or dispensed")
    batch = db.scalar(select(MedicineBatch).where(MedicineBatch.id == batch_id).with_for_update())
    if batch is None:
        raise HTTPException(status_code=404, detail="Medicine batch not found")
    if batch.expiry_date <= date.today():
        raise HTTPException(status_code=409, detail="Expired stock cannot be received or dispensed")
    if payload.transaction_type == "dispensed":
        if batch.quantity < payload.quantity:
            raise HTTPException(status_code=409, detail="Insufficient batch quantity")
        batch.quantity -= payload.quantity
    else:
        batch.quantity += payload.quantity
    transaction = InventoryTransaction(
        batch_id=batch.id,
        transaction_type=payload.transaction_type,
        quantity=payload.quantity,
        reference=payload.reference,
        created_by=user.id,
    )
    db.add(transaction)
    record_audit(db, user, f"inventory.{payload.transaction_type}", "medicine_batch", str(batch.id))
    db.commit()
    db.refresh(transaction)
    return {
        "id": transaction.id,
        "batch_id": batch.id,
        "type": transaction.transaction_type,
        "quantity": transaction.quantity,
        "remaining": batch.quantity,
    }


@router.post("/medication-administration")
def record_medication_administration(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "doctor", "hospital_admin", "super_admin"})
    prescription_item = db.get(PrescriptionItem, int(payload["prescription_item_id"]))
    if prescription_item is None:
        raise HTTPException(status_code=404, detail="Prescription item not found")
    patient_id = int(payload["patient_id"])
    prescription = db.get(Prescription, prescription_item.prescription_id)
    if prescription is None or prescription.patient_id != patient_id:
        raise HTTPException(status_code=409, detail="Prescription item does not belong to this patient")
    try:
        scheduled_at = datetime.fromisoformat(str(payload["scheduled_at"]).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="A valid scheduled_at timestamp is required")
    row = MedicationAdministration(
        prescription_item_id=prescription_item.id,
        patient_id=patient_id,
        administered_by=user.id if payload.get("status") in {"given", "missed"} else None,
        scheduled_at=scheduled_at,
        status=str(payload.get("status", "scheduled")),
        acknowledgement=payload.get("acknowledgement"),
    )
    if row.status not in {"scheduled", "given", "missed", "refused"}:
        raise HTTPException(status_code=422, detail="Invalid medication administration status")
    db.add(row)
    record_audit(db, user, "medication_administration.recorded", "medication_administration", str(patient_id))
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "medicine_name": prescription_item.medicine_name,
        "dosage": prescription_item.dosage,
        "schedule": prescription_item.schedule,
        "status": row.status,
        "scheduled_at": row.scheduled_at.isoformat(),
    }


@router.get("/medication-administration")
def list_medication_administration(
    patient_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require(user, {"patient", "nurse", "doctor", "hospital_admin", "super_admin"})
    statement = select(MedicationAdministration)
    if user.role == "patient":
        statement = statement.where(MedicationAdministration.patient_id == user.id)
    elif patient_id is not None:
        _require_patient_record_access(db, user, patient_id)
        statement = statement.where(MedicationAdministration.patient_id == patient_id)
    rows = db.scalars(statement.order_by(MedicationAdministration.scheduled_at.desc()).limit(300)).all()
    output = []
    for row in rows:
        item = db.get(PrescriptionItem, row.prescription_item_id)
        output.append({
            "id": row.id,
            "patient_id": row.patient_id,
            "medicine_name": item.medicine_name if item else "Unknown",
            "dosage": item.dosage if item else "",
            "schedule": item.schedule if item else "",
            "status": row.status,
            "scheduled_at": row.scheduled_at.isoformat(),
            "acknowledgement": row.acknowledgement,
        })
    return output


@router.get("/nursing/handover")
def nursing_handover(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "doctor", "hospital_admin", "super_admin"})
    tasks = db.scalars(
        select(NursingTask)
        .where(NursingTask.status.in_(["pending", "acknowledged", "in_progress", "escalated"]))
        .order_by(NursingTask.priority.desc(), NursingTask.created_at.desc())
        .limit(100)
    ).all()
    admissions = db.scalars(select(Admission).where(Admission.status == "active").limit(100)).all()
    task_lines = [f"{task.priority.upper()}: {task.title} ({task.status})" for task in tasks]
    admission_lines = [f"Patient #{admission.patient_id}, bed #{admission.bed_id}: {admission.reason}" for admission in admissions]
    draft = "Shift handover draft\n\nPending care tasks:\n" + (
        "\n".join(task_lines) if task_lines else "No pending care tasks."
    ) + "\n\nActive admissions:\n" + (
        "\n".join(admission_lines) if admission_lines else "No active admissions."
    )
    return {
        "draft_summary": draft,
        "pending_tasks": len(tasks),
        "active_admissions": len(admissions),
        "review_notice": "Generated from authorized operational records. Authorized staff must review before handover.",
    }


@router.get("/inventory/transactions")
def list_inventory_transactions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"pharmacist", "hospital_admin", "super_admin"})
    rows = db.scalars(select(InventoryTransaction).order_by(InventoryTransaction.created_at.desc()).limit(200)).all()
    return [
        {
            "id": row.id,
            "batch_id": row.batch_id,
            "type": row.transaction_type,
            "quantity": row.quantity,
            "reference": row.reference,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@router.get("/pharmacy/prescriptions")
def pharmacy_prescriptions(
    status_filter: str = Query(default="pending_review", alias="status", max_length=24),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require(user, {"pharmacist", "hospital_admin", "super_admin"})
    if status_filter not in {"pending_review", "verified", "rejected"}:
        raise HTTPException(status_code=422, detail="Invalid prescription status filter")
    prescriptions = db.scalars(
        select(Prescription).where(Prescription.status == status_filter).order_by(Prescription.created_at.desc()).limit(100)
    ).all()
    result = []
    for prescription in prescriptions:
        items = db.scalars(select(PrescriptionItem).where(PrescriptionItem.prescription_id == prescription.id)).all()
        result.append({
            "id": prescription.id,
            "patient_id": prescription.patient_id,
            "doctor_id": prescription.doctor_id,
            "status": prescription.status,
            "notes": prescription.notes,
            "created_at": prescription.created_at.isoformat(),
            "items": [
                {
                    "medicine_name": item.medicine_name,
                    "dosage": item.dosage,
                    "schedule": item.schedule,
                    "duration": item.duration,
                }
                for item in items
            ],
        })
    return result


@router.patch("/pharmacy/prescriptions/{prescription_id}/review")
def review_pharmacy_prescription(
    prescription_id: int,
    payload: PrescriptionReview,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require(user, {"pharmacist", "hospital_admin", "super_admin"})
    if payload.status not in {"verified", "rejected"}:
        raise HTTPException(status_code=422, detail="Prescription review must be verified or rejected")
    prescription = db.get(Prescription, prescription_id)
    if prescription is None:
        raise HTTPException(status_code=404, detail="Prescription not found")
    if prescription.status != "pending_review":
        raise HTTPException(status_code=409, detail="Only pending prescriptions may be reviewed")
    prescription.status = payload.status
    if payload.notes:
        prescription.notes = f"{prescription.notes or ''}\nPharmacy review: {payload.notes}".strip()
    record_audit(db, user, f"prescription.{payload.status}", "prescription", str(prescription.id))
    db.commit()
    return {"id": prescription.id, "status": prescription.status}


@router.post("/bills")
def create_bill(payload: BillCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"receptionist", "hospital_admin", "super_admin"})
    if db.get(PatientProfile, payload.patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    bill = Bill(patient_id=payload.patient_id, discount=payload.discount)
    db.add(bill)
    db.flush()
    subtotal = Decimal("0.00")
    for item in payload.items:
        amount = item.quantity * item.unit_price
        db.add(BillItem(
            bill_id=bill.id,
            category=item.category.strip(),
            description=item.description.strip(),
            quantity=item.quantity,
            unit_price=item.unit_price,
            amount=amount,
        ))
        subtotal += amount
    bill.subtotal = subtotal
    bill.total = subtotal - bill.discount
    if bill.total == 0:
        bill.status = "paid"
    add_in_app_notification(
        db,
        bill.patient_id,
        "bill.created",
        "New bill available",
        f"Invoice #{bill.id} is available. Total: {bill.total:.2f}.",
    )
    record_audit(db, user, "bill.created", "bill", str(bill.id))
    db.commit()
    db.refresh(bill)
    return {"id": bill.id, "subtotal": float(bill.subtotal), "discount": float(bill.discount), "total": float(bill.total), "status": bill.status}


@router.get("/patients/{patient_id}/bills")
def patient_bills(patient_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "patient" and user.id != patient_id:
        raise HTTPException(status_code=403, detail="You may only view your own bills")
    if user.role not in {"patient", "receptionist", "hospital_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    bills = db.scalars(select(Bill).where(Bill.patient_id == patient_id).order_by(Bill.created_at.desc())).all()
    result = []
    for bill in bills:
        items = db.scalars(select(BillItem).where(BillItem.bill_id == bill.id)).all()
        payments = db.scalars(select(Payment).where(Payment.bill_id == bill.id, Payment.status == "completed")).all()
        result.append({
            "id": bill.id,
            "subtotal": float(bill.subtotal),
            "discount": float(bill.discount),
            "total": float(bill.total),
            "paid": sum(float(payment.amount) for payment in payments),
            "status": bill.status,
            "created_at": bill.created_at.isoformat(),
            "items": [
                {
                    "category": item.category,
                    "description": item.description,
                    "quantity": item.quantity,
                    "unit_price": float(item.unit_price),
                    "amount": float(item.amount),
                }
                for item in items
            ],
        })
    return result


@router.get("/bills/{bill_id}/pdf")
def download_bill_pdf(bill_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(status_code=404, detail="Bill not found")
    if user.role == "patient" and user.id != bill.patient_id:
        raise HTTPException(status_code=403, detail="You may only download your own bill")
    if user.role not in {"patient", "receptionist", "hospital_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    items = db.scalars(select(BillItem).where(BillItem.bill_id == bill.id).order_by(BillItem.id)).all()
    paid_rows = db.scalars(select(Payment).where(Payment.bill_id == bill.id, Payment.status == "completed")).all()
    paid = sum((payment.amount for payment in paid_rows), start=Decimal("0.00"))
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 60
    pdf.setTitle(f"SmartCare invoice #{bill.id}")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(50, y, "SmartCare AI - Itemized Invoice")
    y -= 40
    pdf.setFont("Helvetica", 11)
    pdf.drawString(50, y, f"Invoice: #{bill.id}")
    y -= 18
    pdf.drawString(50, y, f"Status: {bill.status}")
    y -= 18
    pdf.drawString(50, y, f"Created: {bill.created_at.isoformat()}")
    y -= 32
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(50, y, "Description")
    pdf.drawRightString(width - 50, y, "Amount")
    y -= 16
    pdf.setFont("Helvetica", 10)
    for item in items:
        if y < 80:
            pdf.showPage()
            y = height - 60
        pdf.drawString(50, y, f"{item.description} ({item.quantity} x {item.unit_price:.2f})")
        pdf.drawRightString(width - 50, y, f"{item.amount:.2f}")
        y -= 18
    y -= 12
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(50, y, f"Subtotal: {bill.subtotal:.2f}")
    y -= 18
    pdf.drawString(50, y, f"Discount: {bill.discount:.2f}")
    y -= 18
    pdf.drawString(50, y, f"Total: {bill.total:.2f}")
    y -= 18
    pdf.drawString(50, y, f"Paid: {paid:.2f}")
    y -= 18
    pdf.drawString(50, y, f"Balance: {bill.total - paid:.2f}")
    pdf.save()
    record_audit(db, user, "bill.pdf.downloaded", "bill", str(bill.id))
    db.commit()
    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="smartcare-bill-{bill.id}.pdf"'},
    )


@router.get("/payments/providers")
def payment_provider_status(user: User = Depends(get_current_user)):
    _require(user, {"patient", "receptionist", "hospital_admin", "super_admin"})
    return {
        "paypal": {
            "configured": paypal_configured(),
            "sandbox": settings.paypal_base_url.endswith("sandbox.paypal.com"),
            "currency": settings.paypal_currency,
        },
        "mock": {"configured": True, "sandbox": True},
    }


@router.get("/integrations/status")
def integration_status(user: User = Depends(get_current_user)):
    _require(user, {"hospital_admin", "super_admin"})
    return {
        "environment": settings.app_env,
        "providers": {
            "paypal": {
                "configured": paypal_configured(),
                "sandbox": settings.paypal_base_url.endswith("sandbox.paypal.com"),
            },
            "payer": {"configured": payer_configured()},
            "ocr": {"configured": bool(settings.ocr_api_url)},
            "email": {"configured": bool(settings.email_api_url)},
            "sms": {"configured": bool(settings.sms_api_url)},
            "llm": {
                "configured": bool(settings.llm_api_url and settings.llm_api_key),
                "consent_required": True,
            },
        },
        "notices": [
            "Provider credentials must be supplied by deployment secret management.",
            "External services are disabled when their adapter is not configured.",
        ],
    }


@router.post("/bills/{bill_id}/payments")
def record_payment(
    bill_id: int,
    payload: PaymentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bill = db.scalar(select(Bill).where(Bill.id == bill_id).with_for_update())
    if bill is None:
        raise HTTPException(status_code=404, detail="Bill not found")
    if user.role == "patient":
        if user.id != bill.patient_id:
            raise HTTPException(status_code=403, detail="You may only pay your own bill")
        if payload.method not in {"mock", "paypal"}:
            raise HTTPException(status_code=422, detail="This payment method is not enabled for patient payments")
    elif user.role not in {"receptionist", "hospital_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if bill.status == "paid":
        raise HTTPException(status_code=409, detail="Bill is already fully paid")
    previous_payments = db.scalars(
        select(Payment).where(Payment.bill_id == bill.id, Payment.status == "completed")
    ).all()
    paid = sum((payment.amount for payment in previous_payments), start=Decimal("0.00"))
    remaining = bill.total - paid
    if payload.amount > remaining:
        raise HTTPException(status_code=422, detail="Payment cannot exceed the remaining balance")
    payment = Payment(
        bill_id=bill.id,
        amount=payload.amount,
        method=payload.method,
        status="completed",
        reference=payload.reference,
    )
    db.add(payment)
    if payload.amount == remaining:
        bill.status = "paid"
    record_audit(db, user, "bill.payment.recorded", "bill", str(bill.id))
    db.commit()
    db.refresh(payment)
    return {
        "id": payment.id,
        "bill_id": bill.id,
        "amount": float(payment.amount),
        "paid_total": float(paid + payment.amount),
        "balance": float(remaining - payment.amount),
        "bill_status": bill.status,
        "payment_provider": "mock",
        "notice": "Development payment record only; no external payment provider was charged.",
    }


@router.post("/bills/{bill_id}/paypal/create")
def create_bill_paypal_order(
    bill_id: int,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(status_code=404, detail="Bill not found")
    if user.role == "patient" and user.id != bill.patient_id:
        raise HTTPException(status_code=403, detail="You may only pay your own bill")
    if user.role not in {"patient", "receptionist", "hospital_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if not paypal_configured():
        raise HTTPException(status_code=503, detail="PayPal sandbox is not configured")

    previous_payments = db.scalars(
        select(Payment).where(Payment.bill_id == bill.id, Payment.status == "completed")
    ).all()
    paid = sum((payment.amount for payment in previous_payments), start=Decimal("0.00"))
    remaining = bill.total - paid
    amount = Decimal(str(payload.get("amount", remaining)))
    if amount <= 0 or amount > remaining:
        raise HTTPException(status_code=422, detail="Payment amount must be positive and no greater than the remaining balance")

    try:
        order = create_paypal_order(f"{amount:.2f}", bill.id)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="PayPal could not create the checkout order") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    record_audit(db, user, "paypal.checkout.created", "bill", str(bill.id))
    db.commit()
    return {
        **order,
        "amount": f"{amount:.2f}",
        "currency": settings.paypal_currency,
        "sandbox": settings.paypal_base_url.endswith("sandbox.paypal.com"),
    }


@router.post("/bills/{bill_id}/paypal/capture")
def capture_bill_paypal_order(
    bill_id: int,
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bill = db.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(status_code=404, detail="Bill not found")
    if user.role == "patient" and user.id != bill.patient_id:
        raise HTTPException(status_code=403, detail="You may only pay your own bill")
    if user.role not in {"patient", "receptionist", "hospital_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    order_id = str(payload.get("order_id", "")).strip()
    if not order_id:
        raise HTTPException(status_code=422, detail="PayPal order_id is required")
    try:
        capture = capture_paypal_order(order_id)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="PayPal could not capture the checkout order") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if capture["status"] != "COMPLETED" or capture["amount"] is None:
        raise HTTPException(status_code=409, detail="PayPal payment was not completed")
    if capture["currency"] not in {None, settings.paypal_currency}:
        raise HTTPException(status_code=409, detail="PayPal capture currency does not match the configured bill currency")

    amount = Decimal(str(capture["amount"]))
    existing_capture = db.scalar(
        select(Payment.id).where(
            Payment.bill_id == bill.id,
            Payment.method == "paypal",
            Payment.reference == capture["capture_id"],
            Payment.status == "completed",
        )
    )
    if existing_capture is not None:
        raise HTTPException(status_code=409, detail="PayPal capture has already been recorded")
    previous_payments = db.scalars(
        select(Payment).where(Payment.bill_id == bill.id, Payment.status == "completed")
    ).all()
    paid = sum((payment.amount for payment in previous_payments), start=Decimal("0.00"))
    remaining = bill.total - paid
    if amount <= 0 or amount > remaining:
        raise HTTPException(status_code=409, detail="Captured amount does not match the remaining bill balance")

    payment = Payment(
        bill_id=bill.id,
        amount=amount,
        method="paypal",
        status="completed",
        reference=capture["capture_id"],
    )
    db.add(payment)
    if amount == remaining:
        bill.status = "paid"
    record_audit(db, user, "paypal.payment.captured", "bill", str(bill.id))
    db.commit()
    db.refresh(payment)
    return {
        "id": payment.id,
        "bill_id": bill.id,
        "amount": float(amount),
        "bill_status": bill.status,
        "provider": "paypal",
        "capture_id": capture["capture_id"],
    }


@router.post("/insurance/claims")
def create_insurance_claim(
    payload: InsuranceClaimCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "patient":
        if payload.patient_id != user.id:
            raise HTTPException(status_code=403, detail="You may only submit your own insurance claim")
    else:
        _require(user, {"receptionist", "hospital_admin", "super_admin"})
    if db.get(PatientProfile, payload.patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    if payload.bill_id is not None:
        bill = db.get(Bill, payload.bill_id)
        if bill is None:
            raise HTTPException(status_code=404, detail="Bill not found")
        if bill.patient_id != payload.patient_id:
            raise HTTPException(status_code=422, detail="The selected bill does not belong to this patient")
    claim = InsuranceClaim(
        patient_id=payload.patient_id,
        bill_id=payload.bill_id,
        provider=payload.provider.strip(),
        # Full policy numbers are not retained until a secure payer integration exists.
        policy_number=payload.policy_number.strip()[-4:],
        status="submitted",
        notes=payload.notes,
    )
    db.add(claim)
    db.flush()
    add_in_app_notification(
        db,
        claim.patient_id,
        "insurance_claim.submitted",
        "Insurance claim submitted",
        f"Your claim with {claim.provider} has been submitted for manual review.",
    )
    record_audit(db, user, "insurance_claim.submitted", "insurance_claim", str(claim.id))
    db.commit()
    return {"id": claim.id, "patient_id": claim.patient_id, "bill_id": claim.bill_id, "provider": claim.provider, "status": claim.status}


@router.get("/insurance/claims")
def list_insurance_claims(
    patient_id: int | None = Query(default=None, gt=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "patient":
        if patient_id is not None and patient_id != user.id:
            raise HTTPException(status_code=403, detail="You may only view your own insurance claims")
        patient_id = user.id
    else:
        _require(user, {"receptionist", "hospital_admin", "super_admin"})
    statement = select(InsuranceClaim)
    if patient_id is not None:
        statement = statement.where(InsuranceClaim.patient_id == patient_id)
    claims = db.scalars(statement.order_by(InsuranceClaim.id.desc()).limit(200)).all()
    return [
        {
            "id": claim.id,
            "patient_id": claim.patient_id,
            "bill_id": claim.bill_id,
            "provider": claim.provider,
            "policy_number_masked": f"****{claim.policy_number}",
            "status": claim.status,
            "notes": claim.notes if user.role != "patient" else None,
        }
        for claim in claims
    ]


@router.patch("/insurance/claims/{claim_id}/status")
def update_insurance_claim_status(
    claim_id: int,
    payload: InsuranceClaimStatusUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require(user, {"receptionist", "hospital_admin", "super_admin"})
    claim = db.get(InsuranceClaim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Insurance claim not found")
    allowed_transitions = {
        "submitted": {"under_review", "rejected"},
        "under_review": {"approved", "rejected"},
    }
    if payload.status not in allowed_transitions.get(claim.status, set()):
        raise HTTPException(status_code=409, detail=f"Cannot move an insurance claim from {claim.status} to {payload.status}")
    claim.status = payload.status
    if payload.notes:
        claim.notes = f"{claim.notes or ''}\n{payload.notes}".strip()
    add_in_app_notification(
        db,
        claim.patient_id,
        f"insurance_claim.{claim.status}",
        "Insurance claim updated",
        f"Your claim with {claim.provider} is now {claim.status.replace('_', ' ')}.",
    )
    record_audit(db, user, f"insurance_claim.{payload.status}", "insurance_claim", str(claim.id))
    db.commit()
    return {"id": claim.id, "status": claim.status}


@router.post("/insurance/claims/{claim_id}/submit")
def submit_insurance_claim_to_payer(
    claim_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require(user, {"receptionist", "hospital_admin", "super_admin"})
    claim = db.get(InsuranceClaim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Insurance claim not found")
    if not payer_configured():
        raise HTTPException(status_code=503, detail="Approved payer API is not configured")

    bill = db.get(Bill, claim.bill_id) if claim.bill_id is not None else None
    payload = {
        "claim_id": claim.id,
        "payer": claim.provider,
        "bill_id": claim.bill_id,
        "total_amount": float(bill.total) if bill else None,
        "status": "submitted",
    }
    try:
        payer_response = submit_approved_payer_claim(payload)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Approved payer API submission failed") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    external_id = payer_response.get("claim_id") or payer_response.get("id")
    claim.status = "under_review"
    claim.notes = f"{claim.notes or ''}\nPayer reference: {external_id}".strip() if external_id else claim.notes
    record_audit(db, user, "insurance_claim.payer.submitted", "insurance_claim", str(claim.id))
    db.commit()
    add_in_app_notification(
        db,
        claim.patient_id,
        "insurance_claim.under_review",
        "Insurance claim submitted to payer",
        "Your claim is under review by the configured payer.",
    )
    db.commit()
    return {
        "id": claim.id,
        "status": claim.status,
        "payer_reference": external_id,
        "payer_response_status": payer_response.get("status"),
    }


@router.get("/wards")
def list_wards(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "receptionist", "doctor", "hospital_admin", "super_admin"})
    wards = db.scalars(select(Ward).order_by(Ward.name)).all()
    return [{"id": ward.id, "name": ward.name, "department": ward.department} for ward in wards]


@router.post("/wards")
def create_ward(payload: WardCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin"})
    ward = Ward(name=payload.name.strip(), department=payload.department)
    db.add(ward)
    try:
        db.flush()
        record_audit(db, user, "ward.created", "ward", str(ward.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A ward with this name already exists") from None
    db.refresh(ward)
    return {"id": ward.id, "name": ward.name, "department": ward.department}


@router.post("/beds")
def create_bed(payload: BedCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "receptionist", "hospital_admin", "super_admin"})
    if db.get(Ward, payload.ward_id) is None:
        raise HTTPException(status_code=404, detail="Ward not found")
    bed = Bed(ward_id=payload.ward_id, bed_number=payload.bed_number.strip(), status="available")
    db.add(bed)
    try:
        db.flush()
        record_audit(db, user, "bed.created", "bed", str(bed.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This bed number already exists in the ward") from None
    db.refresh(bed)
    return {"id": bed.id, "ward_id": bed.ward_id, "bed_number": bed.bed_number, "status": bed.status}


@router.get("/beds")
def list_beds(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "receptionist", "hospital_admin", "super_admin", "doctor"})
    beds = db.scalars(select(Bed).order_by(Bed.ward_id, Bed.bed_number)).all()
    return [
        {
            "id": bed.id,
            "ward_id": bed.ward_id,
            "ward_name": db.get(Ward, bed.ward_id).name,
            "bed_number": bed.bed_number,
            "status": bed.status,
        }
        for bed in beds
    ]


@router.patch("/beds/{bed_id}/status")
def update_bed_status(bed_id: int, payload: BedStatusUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "receptionist", "hospital_admin", "super_admin"})
    bed = db.get(Bed, bed_id)
    if bed is None:
        raise HTTPException(status_code=404, detail="Bed not found")
    active_admission = db.scalar(
        select(Admission.id).where(Admission.bed_id == bed.id, Admission.status == "active")
    )
    if payload.status == "occupied":
        raise HTTPException(status_code=422, detail="Use the admission workflow to occupy a bed")
    if active_admission is not None:
        raise HTTPException(status_code=409, detail="An active admission occupies this bed")
    if bed.status == "occupied" and payload.status == "available":
        raise HTTPException(status_code=409, detail="Occupied beds must be discharged into cleaning first")
    bed.status = payload.status
    record_audit(db, user, "bed.status.updated", "bed", str(bed.id))
    db.commit()
    return {"id": bed.id, "status": bed.status}


@router.post("/admissions")
def create_admission(payload: AdmissionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "receptionist", "hospital_admin", "super_admin", "doctor"})
    if db.get(PatientProfile, payload.patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    if db.scalar(select(Admission.id).where(Admission.patient_id == payload.patient_id, Admission.status == "active")) is not None:
        raise HTTPException(status_code=409, detail="Patient already has an active admission")
    bed = db.scalar(select(Bed).where(Bed.id == payload.bed_id).with_for_update())
    if bed is None or bed.status != "available":
        raise HTTPException(status_code=409, detail="The selected bed is not available")
    admission = Admission(patient_id=payload.patient_id, bed_id=bed.id, admitted_by=user.id, reason=payload.reason)
    bed.status = "occupied"
    db.add(admission)
    db.flush()
    record_audit(db, user, "admission.created", "admission", str(admission.id))
    db.commit()
    db.refresh(admission)
    return {"id": admission.id, "patient_id": admission.patient_id, "bed_id": admission.bed_id, "status": admission.status}


@router.get("/admissions")
def list_admissions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"patient", "nurse", "doctor", "receptionist", "hospital_admin", "super_admin"})
    statement = select(Admission)
    if user.role == "patient":
        statement = statement.where(Admission.patient_id == user.id)
    elif user.role == "nurse":
        statement = statement.where(
            (Admission.admitted_by == user.id)
            | (Admission.patient_id.in_(select(NursingTask.patient_id).where(NursingTask.assigned_to == user.id)))
        )
    elif user.role == "doctor":
        from app.models import Appointment
        statement = statement.where(
            Admission.patient_id.in_(select(Appointment.patient_id).where(Appointment.doctor_id == user.id))
        )
    admissions = db.scalars(statement.order_by(Admission.admitted_at.desc()).limit(200)).all()
    rows = []
    for admission in admissions:
        bed = db.get(Bed, admission.bed_id)
        ward = db.get(Ward, bed.ward_id) if bed else None
        patient = db.get(User, admission.patient_id)
        rows.append({
            "id": admission.id,
            "patient_id": admission.patient_id if user.role != "patient" else None,
            "patient_name": patient.full_name if patient else "Unknown patient",
            "bed_id": admission.bed_id,
            "bed_number": bed.bed_number if bed else "Unknown bed",
            "ward_name": ward.name if ward else "Unknown ward",
            "reason": admission.reason,
            "status": admission.status,
            "admitted_at": admission.admitted_at.isoformat(),
            "discharged_at": admission.discharged_at.isoformat() if admission.discharged_at else None,
        })
    return rows


@router.post("/nursing/tasks")
def create_nursing_task(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "doctor", "hospital_admin", "super_admin"})
    task = NursingTask(
        patient_id=payload.get("patient_id"),
        assigned_to=payload.get("assigned_to"),
        title=payload["title"],
        description=payload.get("description"),
        priority=payload.get("priority", "normal"),
        due_at=datetime.fromisoformat(payload["due_at"]) if payload.get("due_at") else None,
    )
    db.add(task)
    record_audit(db, user, "nursing_task.created", "nursing_task", str(task.id))
    db.commit()
    db.refresh(task)
    return {"id": task.id, "title": task.title, "status": task.status, "priority": task.priority}


@router.get("/nursing/tasks")
def list_nursing_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "doctor", "hospital_admin", "super_admin"})
    statement = select(NursingTask)
    if user.role == "nurse":
        statement = statement.where((NursingTask.assigned_to == user.id) | (NursingTask.assigned_to.is_(None)))
    tasks = db.scalars(statement.order_by(NursingTask.created_at.desc())).all()
    return [{"id": t.id, "title": t.title, "status": t.status, "priority": t.priority, "assigned_to": t.assigned_to, "patient_id": t.patient_id} for t in tasks]


@router.patch("/nursing/tasks/{task_id}")
def update_nursing_task(task_id: int, payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "doctor", "hospital_admin", "super_admin"})
    task = db.get(NursingTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if "status" in payload:
        if payload["status"] not in {"pending", "acknowledged", "in_progress", "completed", "escalated"}:
            raise HTTPException(status_code=422, detail="Invalid task status")
        task.status = payload["status"]
    if "assigned_to" in payload:
        task.assigned_to = payload["assigned_to"]
    record_audit(db, user, "nursing_task.updated", "nursing_task", str(task.id))
    db.commit()
    return {"id": task.id, "status": task.status, "assigned_to": task.assigned_to}


@router.post("/discharge")
def request_discharge(payload: DischargeRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"doctor", "nurse", "hospital_admin", "super_admin"})
    admission = db.get(Admission, payload.admission_id)
    if admission is None:
        raise HTTPException(status_code=404, detail="Admission not found")
    if admission.status != "active":
        raise HTTPException(status_code=409, detail="Only active admissions can enter discharge")
    if user.role == "doctor":
        from app.models import Appointment
        is_care_team = db.scalar(
            select(Appointment.id).where(
                Appointment.patient_id == admission.patient_id,
                Appointment.doctor_id == user.id,
            )
        )
        if is_care_team is None:
            raise HTTPException(status_code=403, detail="No care relationship exists for this patient")
    if user.role == "nurse" and admission.admitted_by != user.id:
        assigned_task = db.scalar(
            select(NursingTask.id).where(
                NursingTask.patient_id == admission.patient_id,
                NursingTask.assigned_to == user.id,
            )
        )
        if assigned_task is None:
            raise HTTPException(status_code=403, detail="You are not assigned to this patient's care")
    existing = db.scalar(select(DischargeRecord).where(DischargeRecord.admission_id == admission.id))
    if existing:
        if existing.status == "completed":
            raise HTTPException(status_code=409, detail="Discharge is already complete")
        return {"id": existing.id, "status": existing.status}
    draft = f"Admission reason: {admission.reason}\nStay summary: Admission at {admission.admitted_at.isoformat()}.\nClinical and discharge instructions require doctor review."
    record = DischargeRecord(admission_id=admission.id, draft_summary=draft, status="requested", checklist='{"doctor":"pending","nurse":"pending","lab":"pending","pharmacy":"pending","billing":"pending"}')
    db.add(record)
    db.flush()
    record_audit(db, user, "discharge.requested", "discharge_record", str(admission.id))
    db.commit()
    db.refresh(record)
    return {"id": record.id, "status": record.status, "draft_summary": record.draft_summary}


@router.get("/discharge")
def list_discharge_records(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"patient", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician", "hospital_admin", "super_admin"})
    statement = select(DischargeRecord).join(Admission, DischargeRecord.admission_id == Admission.id)
    if user.role == "patient":
        statement = statement.where(Admission.patient_id == user.id)
    elif user.role == "doctor":
        from app.models import Appointment
        statement = statement.where(
            Admission.patient_id.in_(select(Appointment.patient_id).where(Appointment.doctor_id == user.id))
        )
    elif user.role == "nurse":
        statement = statement.where(
            (Admission.admitted_by == user.id)
            | (Admission.patient_id.in_(select(NursingTask.patient_id).where(NursingTask.assigned_to == user.id)))
        )
    records = db.scalars(statement.order_by(DischargeRecord.created_at.desc()).limit(200)).all()
    output = []
    for record in records:
        admission = db.get(Admission, record.admission_id)
        patient = db.get(User, admission.patient_id) if admission else None
        output.append({
            "id": record.id,
            "admission_id": record.admission_id,
            "patient_id": admission.patient_id if admission and user.role != "patient" else None,
            "patient_name": patient.full_name if patient else "Unknown patient",
            "status": record.status,
            "draft_summary": record.draft_summary if user.role in {"doctor", "nurse", "hospital_admin", "super_admin"} else None,
            "approved_summary": record.approved_summary if user.role in {"patient", "doctor", "nurse", "hospital_admin", "super_admin"} else None,
            "patient_instructions": record.patient_instructions if user.role in {"patient", "doctor", "nurse", "hospital_admin", "super_admin"} else None,
            "follow_up_date": record.follow_up_date.isoformat() if record.follow_up_date and user.role in {"patient", "doctor", "nurse", "hospital_admin", "super_admin"} else None,
            "checklist": json.loads(record.checklist or "{}"),
        })
    return output


@router.patch("/discharge/{discharge_id}/approve")
def approve_discharge(discharge_id: int, payload: DischargeApproval, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"doctor"})
    record = db.get(DischargeRecord, discharge_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Discharge record not found")
    admission = db.get(Admission, record.admission_id)
    if admission is None or admission.status != "active":
        raise HTTPException(status_code=409, detail="Discharge is available only for an active admission")
    if user.role == "doctor":
        from app.models import Appointment
        is_care_team = db.scalar(
            select(Appointment.id).where(
                Appointment.patient_id == admission.patient_id,
                Appointment.doctor_id == user.id,
            )
        )
        if is_care_team is None:
            raise HTTPException(status_code=403, detail="No care relationship exists for this patient")
    if record.status == "completed":
        raise HTTPException(status_code=409, detail="Discharge is already complete")
    checklist = json.loads(record.checklist or "{}")
    checklist["doctor"] = "complete"
    record.checklist = json.dumps(checklist)
    record.approved_summary = payload.approved_summary
    record.patient_instructions = payload.patient_instructions
    record.follow_up_date = payload.follow_up_date
    record.doctor_approved_by = user.id
    record.status = "in_review"
    record_audit(db, user, "discharge.approved", "discharge_record", str(record.id))
    db.commit()
    return {"id": record.id, "status": record.status, "patient_instructions": record.patient_instructions}


@router.patch("/discharge/{discharge_id}/clearance")
def update_discharge_clearance(
    discharge_id: int,
    payload: DischargeClearance,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_clearances = {
        "nurse": "nurse",
        "lab_technician": "lab",
        "pharmacist": "pharmacy",
        "receptionist": "billing",
    }
    if user.role not in {"hospital_admin", "super_admin"} and allowed_clearances.get(user.role) != payload.clearance:
        raise HTTPException(status_code=403, detail="Your role cannot complete this discharge clearance")
    record = db.get(DischargeRecord, discharge_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Discharge record not found")
    if record.status == "completed":
        raise HTTPException(status_code=409, detail="Discharge is already complete")
    admission = db.get(Admission, record.admission_id)
    if admission is None or admission.status != "active":
        raise HTTPException(status_code=409, detail="Discharge requires an active admission")
    if user.role == "nurse" and admission.admitted_by != user.id:
        assigned_task = db.scalar(
            select(NursingTask.id).where(
                NursingTask.patient_id == admission.patient_id,
                NursingTask.assigned_to == user.id,
            )
        )
        if assigned_task is None:
            raise HTTPException(status_code=403, detail="You are not assigned to this patient's care")

    if payload.clearance == "nurse":
        unfinished_tasks = db.scalar(
            select(func.count(NursingTask.id)).where(
                NursingTask.patient_id == admission.patient_id,
                NursingTask.status.in_(["pending", "acknowledged", "in_progress"]),
            )
        ) or 0
        if unfinished_tasks:
            raise HTTPException(status_code=409, detail="Complete or escalate outstanding nursing tasks first")
    elif payload.clearance == "lab":
        pending_orders = db.scalar(
            select(func.count(LaboratoryOrder.id)).where(
                LaboratoryOrder.patient_id == admission.patient_id,
                LaboratoryOrder.status.not_in(["completed", "cancelled"]),
            )
        ) or 0
        if pending_orders:
            raise HTTPException(status_code=409, detail="Resolve pending laboratory orders first")
    elif payload.clearance == "pharmacy":
        pending_prescriptions = db.scalar(
            select(func.count(Prescription.id)).where(
                Prescription.patient_id == admission.patient_id,
                Prescription.status == "pending_review",
            )
        ) or 0
        if pending_prescriptions:
            raise HTTPException(status_code=409, detail="Review pending prescriptions first")
    elif payload.clearance == "billing":
        pending_bills = db.scalar(
            select(func.count(Bill.id)).where(
                Bill.patient_id == admission.patient_id,
                Bill.status != "paid",
            )
        ) or 0
        if pending_bills:
            raise HTTPException(status_code=409, detail="Settle outstanding bills before billing clearance")

    checklist = json.loads(record.checklist or "{}")
    checklist[payload.clearance] = "complete"
    if payload.note:
        checklist[f"{payload.clearance}_note"] = payload.note
    record.checklist = json.dumps(checklist)
    record.status = "in_review"
    record_audit(db, user, f"discharge.clearance.{payload.clearance}", "discharge_record", str(record.id))
    db.commit()
    return {"id": record.id, "status": record.status, "checklist": checklist}


@router.post("/discharge/{discharge_id}/complete")
def complete_discharge(discharge_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"doctor", "hospital_admin", "super_admin"})
    record = db.get(DischargeRecord, discharge_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Discharge record not found")
    if record.status == "completed":
        raise HTTPException(status_code=409, detail="Discharge is already complete")
    admission = db.get(Admission, record.admission_id)
    if admission is None or admission.status != "active":
        raise HTTPException(status_code=409, detail="Discharge requires an active admission")
    if user.role == "doctor":
        from app.models import Appointment
        is_care_team = db.scalar(
            select(Appointment.id).where(
                Appointment.patient_id == admission.patient_id,
                Appointment.doctor_id == user.id,
            )
        )
        if is_care_team is None:
            raise HTTPException(status_code=403, detail="No care relationship exists for this patient")
    checklist = json.loads(record.checklist or "{}")
    required = {"doctor", "nurse", "lab", "pharmacy", "billing"}
    missing = sorted(key for key in required if checklist.get(key) != "complete")
    if missing:
        raise HTTPException(status_code=409, detail={"message": "Required discharge clearances are incomplete", "missing": missing})
    if not record.approved_summary or record.doctor_approved_by is None:
        raise HTTPException(status_code=409, detail="Doctor approval is required before discharge")
    bed = db.scalar(select(Bed).where(Bed.id == admission.bed_id).with_for_update())
    if bed is None:
        raise HTTPException(status_code=409, detail="Admission bed is unavailable")
    admission.status = "discharged"
    admission.discharged_at = datetime.now(timezone.utc)
    bed.status = "cleaning"
    record.status = "completed"
    record_audit(db, user, "discharge.completed", "discharge_record", str(record.id))
    db.commit()
    return {"id": record.id, "status": record.status, "admission_status": admission.status, "bed_status": bed.status}


@router.post("/complaints")
def submit_complaint(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    text = f"{payload['subject']} {payload['description']}".lower()
    categories = {
        "waiting": "Long waiting times",
        "bill": "Billing problems",
        "staff": "Staff behaviour",
        "clean": "Cleanliness",
        "appointment": "Appointment issues",
        "pharmacy": "Pharmacy issues",
        "laboratory": "Laboratory delays",
    }
    matched = "Other complaints"
    for keyword, name in categories.items():
        if keyword in text:
            matched = name
            break
    category = db.scalar(select(ComplaintCategory).where(ComplaintCategory.name == matched))
    if category is None:
        category = ComplaintCategory(name=matched)
        db.add(category)
        db.flush()
    if any(word in text for word in ("angry", "unsafe", "unacceptable", "terrible")):
        sentiment, priority = "negative", "high"
    elif any(word in text for word in ("thank", "good", "helpful")):
        sentiment, priority = "positive", "low"
    else:
        sentiment, priority = "neutral", "normal"
    complaint = Complaint(
        patient_id=user.id if user.role == "patient" else payload.get("patient_id"),
        category_id=category.id,
        department=payload.get("department"),
        subject=payload["subject"],
        description=payload["description"],
        sentiment=sentiment,
        priority_suggestion=priority,
    )
    db.add(complaint)
    record_audit(db, user, "complaint.submitted", "complaint", str(complaint.id))
    db.commit()
    db.refresh(complaint)
    return {"id": complaint.id, "category": matched, "sentiment": complaint.sentiment, "priority_suggestion": complaint.priority_suggestion, "status": complaint.status}


@router.get("/complaints")
def list_complaints(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin", "receptionist"})
    complaints = db.scalars(select(Complaint).order_by(Complaint.created_at.desc())).all()
    return [{"id": c.id, "subject": c.subject, "department": c.department, "sentiment": c.sentiment, "priority_suggestion": c.priority_suggestion, "status": c.status, "created_at": c.created_at.isoformat()} for c in complaints]


@router.patch("/complaints/{complaint_id}/resolve")
def resolve_complaint(complaint_id: int, payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin", "receptionist"})
    complaint = db.get(Complaint, complaint_id)
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")
    resolution = str(payload.get("resolution", "")).strip()
    if len(resolution) < 3:
        raise HTTPException(status_code=422, detail="A resolution summary is required")
    complaint.status = "resolved"
    complaint.resolution = resolution
    complaint.resolved_at = datetime.now(timezone.utc)
    record_audit(db, user, "complaint.resolved", "complaint", str(complaint.id))
    db.commit()
    if complaint.patient_id:
        add_in_app_notification(
            db,
            complaint.patient_id,
            "complaint.resolved",
            "Complaint status updated",
            "Your complaint has been reviewed and marked resolved.",
        )
        db.commit()
    return {"id": complaint.id, "status": complaint.status, "priority_suggestion": complaint.priority_suggestion}


@router.post("/notifications")
def create_notification(payload: NotificationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin", "receptionist", "doctor", "nurse", "pharmacist", "lab_technician"})
    recipient = db.get(User, payload.user_id)
    if recipient is None:
        raise HTTPException(status_code=404, detail="Notification recipient not found")
    delivery_status = "sent" if payload.channel == "in_app" else "queued"
    delivery_error = None
    if payload.channel in {"email", "sms"}:
        consent_type = "email_notifications" if payload.channel == "email" else "sms_notifications"
        consent = db.scalar(
            select(ConsentRecord.id).where(
                ConsentRecord.patient_id == recipient.id,
                ConsentRecord.consent_type == consent_type,
                ConsentRecord.granted.is_(True),
            )
        )
        if consent is None:
            delivery_status = "blocked"
            delivery_error = "Recipient consent for this communication channel is not recorded"
        else:
            external_recipient = recipient.email if payload.channel == "email" else recipient.phone
            if not external_recipient:
                delivery_status = "blocked"
                delivery_error = f"Recipient has no {payload.channel} address"
            else:
                delivery_status, delivery_error = send_external_notification(
                    payload.channel,
                    external_recipient,
                    payload.title,
                    payload.message,
                )
    notification = Notification(
        user_id=payload.user_id,
        channel=payload.channel,
        notification_type=payload.notification_type,
        title=payload.title,
        message=payload.message,
        delivery_status=delivery_status,
    )
    db.add(notification)
    db.flush()
    record_audit(db, user, "notification.created", "notification", str(notification.id))
    db.commit()
    db.refresh(notification)
    response = {"id": notification.id, "delivery_status": notification.delivery_status}
    if payload.channel != "in_app":
        response["notice"] = delivery_error or "External notification delivery attempted."
    return response


@router.get("/notifications/me")
def my_notifications(
    unread_only: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        statement = statement.where(Notification.read_at.is_(None))
    notifications = db.scalars(statement.order_by(Notification.created_at.desc()).limit(100)).all()
    return [{"id": n.id, "title": n.title, "message": n.message, "channel": n.channel, "delivery_status": n.delivery_status, "read_at": n.read_at.isoformat() if n.read_at else None, "created_at": n.created_at.isoformat()} for n in notifications]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"id": notification.id, "read_at": notification.read_at.isoformat()}


@router.post("/notifications/read-all")
def mark_all_notifications_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notifications = db.scalars(
        select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    ).all()
    read_at = datetime.now(timezone.utc)
    for notification in notifications:
        notification.read_at = read_at
    db.commit()
    return {"updated": len(notifications)}


@router.post("/emergency-alerts")
def create_emergency_alert(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "receptionist", "doctor", "hospital_admin", "super_admin"})
    alert = EmergencyAlert(location=payload["location"], description=payload["description"], assigned_to=payload.get("assigned_to"))
    db.add(alert)
    record_audit(db, user, "emergency_alert.created", "emergency_alert", str(alert.id))
    db.commit()
    db.refresh(alert)
    return {"id": alert.id, "status": alert.status, "notice": "Clinical response priority must be determined by qualified staff."}


@router.get("/emergency-alerts")
def emergency_alerts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "receptionist", "doctor", "hospital_admin", "super_admin"})
    alerts = db.scalars(select(EmergencyAlert).order_by(EmergencyAlert.created_at.desc())).all()
    return [{"id": a.id, "location": a.location, "description": a.description, "status": a.status, "assigned_to": a.assigned_to, "created_at": a.created_at.isoformat()} for a in alerts]


@router.post("/emergency-alerts/{alert_id}/acknowledge")
def acknowledge_emergency_alert(alert_id: int, payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"nurse", "receptionist", "doctor", "hospital_admin", "super_admin"})
    alert = db.get(EmergencyAlert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Emergency alert not found")
    alert.status = "acknowledged"
    alert.acknowledged_at = datetime.now(timezone.utc)
    alert.assigned_to = payload.get("assigned_to", user.id)
    record_audit(db, user, "emergency_alert.acknowledged", "emergency_alert", str(alert.id))
    db.commit()
    return {"id": alert.id, "status": alert.status, "assigned_to": alert.assigned_to}


@router.get("/navigation/locations")
def navigation_locations(query: str = "", language: str = "en", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    statement = select(HospitalLocation)
    if query:
        statement = statement.where(HospitalLocation.name.ilike(f"%{query}%"))
    locations = db.scalars(statement.order_by(HospitalLocation.name)).all()
    return [{"id": l.id, "name": l.name, "category": l.category, "directions": l.instructions_te if language == "te" and l.instructions_te else l.instructions_en, "accessibility_route": l.accessibility_route, "qr_code": l.qr_code} for l in locations]


@router.post("/navigation/locations")
def create_navigation_location(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin"})
    hospital_map = db.get(HospitalFloorMap, int(payload["map_id"]))
    if hospital_map is None:
        raise HTTPException(status_code=404, detail="Hospital floor map not found")
    location = HospitalLocation(
        map_id=hospital_map.id,
        name=str(payload["name"]).strip(),
        category=str(payload["category"]).strip(),
        instructions_en=str(payload["instructions_en"]).strip(),
        instructions_te=payload.get("instructions_te"),
        accessibility_route=payload.get("accessibility_route"),
        qr_code=payload.get("qr_code"),
    )
    db.add(location)
    record_audit(db, user, "navigation_location.created", "hospital_location", str(location.name))
    db.commit()
    db.refresh(location)
    return {"id": location.id, "name": location.name, "category": location.category}


@router.post("/navigation/maps")
def create_navigation_map(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin"})
    floor_map = HospitalFloorMap(
        name=str(payload["name"]).strip(),
        floor=int(payload["floor"]),
        image_path=payload.get("image_path"),
        description=payload.get("description"),
    )
    db.add(floor_map)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A hospital floor map with this name already exists")
    record_audit(db, user, "navigation_map.created", "hospital_floor_map", str(floor_map.id))
    db.commit()
    db.refresh(floor_map)
    return {"id": floor_map.id, "name": floor_map.name, "floor": floor_map.floor}


@router.post("/consents")
def set_consent(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != "patient":
        raise HTTPException(status_code=403, detail="Patient consent can only be managed by the patient")
    consent_type = str(payload["consent_type"]).strip()
    if consent_type not in {"external_ai_processing", "sms_notifications", "email_notifications"}:
        raise HTTPException(status_code=422, detail="Unsupported consent type")
    consent = ConsentRecord(
        patient_id=user.id,
        consent_type=consent_type,
        granted=bool(payload["granted"]),
        details=payload.get("details"),
    )
    db.add(consent)
    record_audit(db, user, "consent.updated", "consent_record", consent_type)
    db.commit()
    return {"consent_type": consent_type, "granted": consent.granted}


@router.post("/ai/chat")
def ai_chat(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    message = payload["message"].lower()
    language = payload.get("language", "en")
    retrieved = retrieve_approved_hospital_knowledge(str(payload["message"]), language)
    retrieval_context = "\n".join(
        f"{source['title']}: {source['text']}"
        for source in retrieved
        if source.get("approved") and source.get("text")
    )
    if any(word in message for word in ("emergency", "chest pain", "unconscious", "breathing")):
        answer = "This may be an emergency. Contact emergency services or go to the nearest emergency department immediately. This assistant cannot determine medical priority."
        if language == "te":
            answer = "ఇది అత్యవసర పరిస్థితి కావచ్చు. వెంటనే అత్యవసర సేవలను సంప్రదించండి లేదా సమీప ఎమర్జెన్సీ విభాగానికి వెళ్లండి. ఈ సహాయకుడు వైద్య ప్రాధాన్యత నిర్ణయించలేదు."
    elif "appointment" in message:
        answer = "You can view, book, reschedule, or cancel appointments in the Appointments workspace, subject to doctor availability."
    elif "laboratory" in message or "lab" in message:
        answer = "Laboratory requests, sample status, and released reports are available only through authorized hospital workflows."
    elif "bill" in message or "payment" in message:
        answer = "Itemized bills and payment history can be viewed in the patient portal. Billing staff can explain any charge."
    elif "discharge" in message:
        answer = "Discharge instructions are released only after authorized clinical approval. Ask your care team about your follow-up date."
    elif "pharmacy" in message:
        answer = "Medicine availability and stock status are available through the authorized pharmacy workspace."
    elif "navigation" in message or "department" in message:
        answer = "Hospital locations and manually configured route directions are available in the navigation locations service."
    else:
        answer = "I can help with hospital information, appointments, laboratory services, pharmacy services, billing, and navigation. I cannot diagnose, prescribe, or replace a qualified healthcare professional."

    has_external_ai_consent = db.scalar(
        select(ConsentRecord.id).where(
            ConsentRecord.patient_id == user.id,
            ConsentRecord.consent_type == "external_ai_processing",
            ConsentRecord.granted.is_(True),
        )
    ) is not None
    if settings.llm_api_url and settings.llm_api_key and has_external_ai_consent:
        try:
            response = httpx.post(
                settings.llm_api_url,
                headers={"Authorization": f"Bearer {settings.llm_api_key}", "Content-Type": "application/json"},
                json={
                    "model": settings.llm_model,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a safety-bounded hospital information assistant. "
                                "Never diagnose, prescribe, or determine emergency priority. "
                                "Use only the approved hospital context below. "
                                f"{retrieval_context or 'No approved context was retrieved.'}"
                            ),
                        },
                        {"role": "user", "content": str(payload["message"])},
                    ],
                    "temperature": 0,
                },
                timeout=settings.llm_timeout_seconds,
            )
            if response.is_success:
                response_data = response.json()
                external_answer = response_data.get("choices", [{}])[0].get("message", {}).get("content")
                if isinstance(external_answer, str) and external_answer.strip():
                    answer = external_answer.strip()
        except httpx.HTTPError:
            pass
    record_audit(db, user, "ai_chat.message", "ai_chat", str(user.id))
    db.commit()
    return {
        "answer": answer,
        "language": language,
        "retrieved_sources": [source["title"] for source in retrieved],
        "safety_notice": "General information only. Professional clinical decisions remain with qualified staff.",
    }


@router.get("/command-center")
def command_center(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin"})
    today = date.today()
    return {
        "active_emergency_alerts": db.scalar(select(func.count(EmergencyAlert.id)).where(EmergencyAlert.status.in_(["active", "acknowledged"]))) or 0,
        "available_beds": db.scalar(select(func.count(Bed.id)).where(Bed.status == "available")) or 0,
        "occupied_beds": db.scalar(select(func.count(Bed.id)).where(Bed.status == "occupied")) or 0,
        "current_admissions": db.scalar(select(func.count(Admission.id)).where(Admission.status == "active")) or 0,
        "pending_tasks": db.scalar(select(func.count(NursingTask.id)).where(NursingTask.status.in_(["pending", "acknowledged", "in_progress"]))) or 0,
        "pending_lab_reports": db.scalar(select(func.count(LaboratoryOrder.id)).where(LaboratoryOrder.status.in_(["processing", "awaiting_verification"]))) or 0,
        "unresolved_complaints": db.scalar(select(func.count(Complaint.id)).where(Complaint.status != "resolved")) or 0,
        "pending_discharges": db.scalar(select(func.count(DischargeRecord.id)).where(DischargeRecord.status.in_(["requested", "in_review"]))) or 0,
        "today": today.isoformat(),
    }


@router.post("/ml/predict")
def ml_predict(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician"})
    model_name = payload["model_name"]
    model = db.scalar(select(MLModelVersion).where(MLModelVersion.model_name == model_name, MLModelVersion.is_active.is_(True)))
    if model is None:
        result = predict(model_name, payload.get("features", {}))
        response = {
            "prediction": result.prediction,
            "synthetic_demo": result.synthetic_demo,
            "warning": result.warning,
            "model_available": result.model_available,
        }
        active_model = db.scalar(select(MLModelVersion).where(MLModelVersion.model_name == model_name).order_by(MLModelVersion.trained_at.desc()))
        if active_model is not None:
            active_model.is_active = False
            db.commit()
        return response
    result = predict(model_name, payload.get("features", {}))
    prediction = MLPrediction(
        model_version_id=model.id,
        subject_type=payload.get("subject_type", "operational"),
        subject_id=payload.get("subject_id"),
        input_features=str(payload.get("features", {})),
        prediction=str(result.prediction),
        actual_value=None,
        error=None,
    )
    db.add(prediction)
    record_audit(db, user, "ml.predicted", "ml_prediction", model_name)
    db.commit()
    db.refresh(prediction)
    return {
        "prediction": result.prediction,
        "model_version": model.version,
        "synthetic_demo": model.synthetic_demo,
        "model_available": result.model_available,
        "warning": result.warning,
    }


@router.get("/ml/monitoring")
def ml_monitoring(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin"})
    models = db.scalars(select(MLModelVersion).order_by(MLModelVersion.trained_at.desc())).all()
    return {
        "models": [
            {
                "id": model.id,
                "model_name": model.model_name,
                "version": model.version,
                "framework": model.framework,
                "metrics": json.loads(model.metrics or "{}"),
                "artifact_path": model.artifact_path,
                "is_active": model.is_active,
                "synthetic_demo": model.synthetic_demo,
                "trained_at": model.trained_at.isoformat(),
            }
            for model in models
        ],
        "prediction_count": db.scalar(select(func.count(MLPrediction.id))) or 0,
        "missing_data_handling": "Configured feature fallbacks are used; missing values are not silently invented for clinical decisions.",
    }


@router.get("/ml/predictions")
def ml_prediction_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin"})
    rows = db.scalars(select(MLPrediction).order_by(MLPrediction.created_at.desc()).limit(500)).all()
    return [
        {
            "id": row.id,
            "model_version_id": row.model_version_id,
            "subject_type": row.subject_type,
            "subject_id": row.subject_id,
            "prediction": row.prediction,
            "actual_value": row.actual_value,
            "error": row.error,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@router.patch("/ml/models/{model_id}/active")
def set_ml_model_active(model_id: int, payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin"})
    model = db.get(MLModelVersion, model_id)
    if model is None:
        raise HTTPException(status_code=404, detail="ML model version not found")
    model.is_active = bool(payload.get("is_active", False))
    record_audit(db, user, "ml_model.status.updated", "ml_model_version", str(model.id))
    db.commit()
    return {"id": model.id, "model_name": model.model_name, "is_active": model.is_active}


@router.post("/ml/forecasts")
def ml_forecasts(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require(user, {"hospital_admin", "super_admin", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician"})
    model_name = str(payload.get("model_name", "")).strip()
    horizon = int(payload.get("horizon_days", 7))
    if model_name not in {"bed_demand", "appointment_workload", "laboratory_workload", "pharmacy_demand", "hospital_workload"}:
        raise HTTPException(status_code=422, detail="Unsupported forecast model")
    if horizon not in {7, 15, 30}:
        raise HTTPException(status_code=422, detail="Forecast horizon must be 7, 15, or 30 days")

    now = datetime.now(timezone.utc)
    recent_start = now - timedelta(days=7)
    prior_start = now - timedelta(days=14)
    if model_name == "bed_demand":
        current = db.scalar(select(func.count(Bed.id)).where(Bed.status == "occupied")) or 0
        recent_admissions = db.scalar(select(func.count(Admission.id)).where(Admission.admitted_at >= recent_start)) or 0
        recent_discharges = db.scalar(select(func.count(Admission.id)).where(Admission.discharged_at >= recent_start)) or 0
        daily_change = (recent_admissions - recent_discharges) // 7
    elif model_name == "appointment_workload":
        current = db.scalar(select(func.count(Appointment.id)).where(Appointment.appointment_date == date.today())) or 0
        recent = db.scalar(select(func.count(Appointment.id)).where(Appointment.created_at >= recent_start)) or 0
        prior = db.scalar(select(func.count(Appointment.id)).where(Appointment.created_at >= prior_start, Appointment.created_at < recent_start)) or 0
        daily_change = (recent - prior) // 7
    elif model_name == "laboratory_workload":
        current = db.scalar(select(func.count(LaboratoryOrder.id)).where(LaboratoryOrder.status.not_in(["completed", "cancelled"]))) or 0
        recent = db.scalar(select(func.count(LaboratoryOrder.id)).where(LaboratoryOrder.created_at >= recent_start)) or 0
        prior = db.scalar(select(func.count(LaboratoryOrder.id)).where(LaboratoryOrder.created_at >= prior_start, LaboratoryOrder.created_at < recent_start)) or 0
        daily_change = (recent - prior) // 7
    elif model_name == "pharmacy_demand":
        recent = db.scalar(
            select(func.coalesce(func.sum(InventoryTransaction.quantity), 0)).where(
                InventoryTransaction.transaction_type == "dispensed",
                InventoryTransaction.created_at >= recent_start,
            )
        ) or 0
        prior = db.scalar(
            select(func.coalesce(func.sum(InventoryTransaction.quantity), 0)).where(
                InventoryTransaction.transaction_type == "dispensed",
                InventoryTransaction.created_at >= prior_start,
                InventoryTransaction.created_at < recent_start,
            )
        ) or 0
        current = int(recent)
        daily_change = (int(recent) - int(prior)) // 7
    else:
        current = (
            (db.scalar(select(func.count(Admission.id)).where(Admission.status == "active")) or 0)
            + (db.scalar(select(func.count(Appointment.id)).where(Appointment.appointment_date == date.today())) or 0)
            + (db.scalar(select(func.count(LaboratoryOrder.id)).where(LaboratoryOrder.status.not_in(["completed", "cancelled"]))) or 0)
        )
        daily_change = 0

    from app.ml import forecast_counts
    forecast = forecast_counts(current, daily_change, horizon)
    return {
        "model_name": model_name,
        "horizon_days": horizon,
        "forecast": forecast,
        "synthetic_demo": False,
        "data_basis": "database_records",
        "warning": "Database-derived trend projection. Accuracy depends on available history and requires human review.",
    }
