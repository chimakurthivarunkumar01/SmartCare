from datetime import date, time, timedelta

from sqlalchemy import select

from app.models import (
    Appointment,
    AppointmentStatus,
    Department,
    DoctorProfile,
    DoctorSchedule,
    InsuranceClaim,
    HospitalFloorMap,
    HospitalLocation,
    PatientProfile,
    Prescription,
    PrescriptionItem,
    PasswordResetToken,
    Role,
    User,
)
from app.security import create_access_token, hash_password


def _next_weekday(weekday: int) -> date:
    days_ahead = (weekday - date.today().weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    return date.today() + timedelta(days=days_ahead)


def _create_doctor(db, department):
    user = User(
        email="doctor@smartcare.com",
        full_name="Dr. Example",
        password_hash=hash_password("doctor-test-password"),
        role=Role.DOCTOR.value,
    )
    db.add(user)
    db.flush()
    db.add(DoctorProfile(user_id=user.id, department_id=department.id, specialization="Cardiology"))
    db.commit()
    return user


def test_patient_signup_cannot_assign_staff_role(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "patient@example.com",
            "full_name": "A Patient",
            "password": "a-strong-test-password",
            "role": "super_admin",
        },
    )
    assert response.status_code == 422

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "patient@example.com",
            "full_name": "A Patient",
            "password": "a-strong-test-password",
        },
    )
    assert response.status_code == 201
    assert response.json()["role"] == "patient"
    assert client.get("/api/v1/auth/me").json()["role"] == "patient"
    assert client.get("/api/v1/patients").status_code == 403


def test_booking_enforces_schedule_and_prevents_double_booking(client, db_session):
    first = client.post(
        "/api/v1/auth/register",
        json={"email": "one@example.com", "full_name": "One Patient", "password": "a-strong-test-password"},
    )
    assert first.status_code == 201
    first_patient_id = first.json()["id"]
    first_token = client.cookies.get("smartcare_session")

    department = Department(name="Cardiology")
    db_session.add(department)
    db_session.flush()
    doctor = _create_doctor(db_session, department)
    visit_date = _next_weekday(0)
    db_session.add(
        DoctorSchedule(
            doctor_id=doctor.id,
            weekday=visit_date.weekday(),
            start_time=time(9, 0),
            end_time=time(11, 0),
        )
    )
    second_patient = User(
        email="two@example.com",
        full_name="Two Patient",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.PATIENT.value,
    )
    from app.models import PatientProfile

    db_session.add(second_patient)
    db_session.flush()
    db_session.add(PatientProfile(user_id=second_patient.id, patient_number=f"SC-{second_patient.id:08d}"))
    db_session.commit()

    booking = {
        "doctor_id": doctor.id,
        "appointment_date": visit_date.isoformat(),
        "appointment_time": "09:00",
    }
    response = client.post("/api/v1/appointments", json=booking)
    assert response.status_code == 201
    assert response.json()["patient_id"] == first_patient_id
    assert response.json()["queue"]["token"] == "Q001"
    patient_notifications = client.get("/api/v1/notifications/me")
    assert patient_notifications.status_code == 200
    assert patient_notifications.json()[0]["title"] == "Appointment booked"

    second_token = create_access_token(second_patient.id)
    client.cookies.set("smartcare_session", second_token)
    duplicate = client.post("/api/v1/appointments", json=booking)
    assert duplicate.status_code == 409

    client.cookies.set("smartcare_session", first_token)
    assert client.get("/api/v1/appointments").status_code == 200
    assert db_session.scalar(select(DoctorSchedule.id)) is not None


def test_patient_cannot_read_another_patient_profile(client, db_session):
    first = client.post(
        "/api/v1/auth/register",
        json={"email": "owner@example.com", "full_name": "Profile Owner", "password": "a-strong-test-password"},
    )
    assert first.status_code == 201
    owner_id = first.json()["id"]

    other = User(
        email="other@example.com",
        full_name="Other Patient",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.PATIENT.value,
    )
    from app.models import PatientProfile

    db_session.add(other)
    db_session.flush()
    db_session.add(PatientProfile(user_id=other.id, patient_number=f"SC-{other.id:08d}"))
    db_session.commit()
    other_id = other.id

    response = client.get(f"/api/v1/patients/{other_id}")
    assert owner_id != other_id
    assert response.status_code == 403


def test_ml_prediction_uses_explicit_synthetic_fallback(client, db_session):
    admin = User(
        email="ml-admin@example.com",
        full_name="ML Admin",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.HOSPITAL_ADMIN.value,
    )
    db_session.add(admin)
    db_session.commit()

    client.cookies.set("smartcare_session", create_access_token(admin.id))
    response = client.post(
        "/api/v1/ml/predict",
        json={
            "model_name": "waiting_time_minutes",
            "features": {
                "people_ahead": 3,
                "average_consultation_minutes": 15,
            },
        },
    )

    assert response.status_code == 200
    assert isinstance(response.json()["prediction"], (int, float))
    assert response.json()["synthetic_demo"] is True
    assert response.json()["model_available"] is True


def test_dashboard_csv_export_rejects_patients(client, db_session):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "csv-patient@example.com",
            "full_name": "CSV Patient",
            "password": "a-strong-test-password",
        },
    )
    assert response.status_code == 201

    export = client.get("/api/v1/dashboard/export/csv")
    assert export.status_code == 403


def test_patient_records_routes_allow_self_and_block_other_patient(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "records-owner@example.com",
            "full_name": "Records Owner",
            "password": "a-strong-test-password",
        },
    )
    assert registration.status_code == 201
    own_id = registration.json()["id"]

    assert client.get(f"/api/v1/patients/{own_id}/timeline").status_code == 200
    assert client.get(f"/api/v1/patients/{own_id}/prescriptions").json() == []
    assert client.get(f"/api/v1/patients/{own_id}/bills").json() == []

    other_user = User(
        email="records-other@example.com",
        full_name="Other Records",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.PATIENT.value,
    )
    from app.models import PatientProfile

    db_session.add(other_user)
    db_session.flush()
    db_session.add(PatientProfile(user_id=other_user.id, patient_number=f"SC-{other_user.id:08d}"))
    db_session.commit()

    assert client.get(f"/api/v1/patients/{other_user.id}/timeline").status_code == 403
    assert client.get(f"/api/v1/patients/{other_user.id}/prescriptions").status_code == 403


def test_laboratory_result_is_hidden_until_authorized_release(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "lab-patient@example.com",
            "full_name": "Lab Patient",
            "password": "a-strong-test-password",
        },
    )
    patient_id = registration.json()["id"]
    patient_token = client.cookies.get("smartcare_session")

    lab_user = User(
        email="lab-tech@example.com",
        full_name="Lab Technician",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.LAB_TECHNICIAN.value,
    )
    receptionist = User(
        email="lab-reception@example.com",
        full_name="Receptionist",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.RECEPTIONIST.value,
    )
    db_session.add_all([lab_user, receptionist])
    db_session.commit()

    client.cookies.set("smartcare_session", create_access_token(lab_user.id))
    test_response = client.post(
        "/api/v1/laboratory/tests",
        json={"name": "Complete Blood Count", "category": "Hematology", "price": 450},
    )
    assert test_response.status_code == 200
    test_id = test_response.json()["id"]

    client.cookies.set("smartcare_session", create_access_token(receptionist.id))
    order_response = client.post(
        "/api/v1/laboratory/orders",
        json={"patient_id": patient_id, "test_id": test_id},
    )
    assert order_response.status_code == 200
    order_id = order_response.json()["id"]

    client.cookies.set("smartcare_session", create_access_token(lab_user.id))
    for status_value in ("sample_collected", "processing", "awaiting_verification"):
        update = client.patch(
            f"/api/v1/laboratory/orders/{order_id}/status",
            json={"status": status_value},
        )
        assert update.status_code == 200

    result_response = client.post(
        f"/api/v1/laboratory/orders/{order_id}/result",
        json={"values": "Hemoglobin: 13.2 g/dL"},
    )
    assert result_response.status_code == 200
    assert result_response.json()["released"] is False

    client.cookies.set("smartcare_session", patient_token)
    hidden = client.get("/api/v1/laboratory/orders").json()
    assert hidden[0]["result"] is None

    client.cookies.set("smartcare_session", create_access_token(lab_user.id))
    release = client.patch(f"/api/v1/laboratory/orders/{order_id}/result/release")
    assert release.status_code == 200
    assert release.json()["released"] is True

    client.cookies.set("smartcare_session", patient_token)
    released = client.get("/api/v1/laboratory/orders").json()
    assert released[0]["result"]["values"] == "Hemoglobin: 13.2 g/dL"


def test_pharmacy_stock_transactions_prevent_overselling(client, db_session):
    pharmacist = User(
        email="pharmacist@example.com",
        full_name="Pharmacist",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.PHARMACIST.value,
    )
    db_session.add(pharmacist)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(pharmacist.id))

    medicine_response = client.post(
        "/api/v1/medicines",
        json={"name": "Demo Tablet", "category": "General", "reorder_level": 5},
    )
    assert medicine_response.status_code == 200

    expiry_date = (date.today() + timedelta(days=180)).isoformat()
    batch_response = client.post(
        "/api/v1/medicine-batches",
        json={
            "medicine_id": medicine_response.json()["id"],
            "batch_number": "BATCH-001",
            "purchase_price": 2.5,
            "selling_price": 3.0,
            "quantity": 10,
            "expiry_date": expiry_date,
        },
    )
    assert batch_response.status_code == 200
    batch_id = batch_response.json()["id"]

    dispense = client.post(
        f"/api/v1/medicine-batches/{batch_id}/transactions",
        json={"transaction_type": "dispensed", "quantity": 3},
    )
    assert dispense.status_code == 200
    assert dispense.json()["remaining"] == 7

    oversell = client.post(
        f"/api/v1/medicine-batches/{batch_id}/transactions",
        json={"transaction_type": "dispensed", "quantity": 8},
    )
    assert oversell.status_code == 409
    inventory = client.get("/api/v1/inventory").json()
    assert inventory[0]["quantity"] == 7


def test_pharmacist_can_review_pending_prescription(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "prescription-patient@example.com",
            "full_name": "Prescription Patient",
            "password": "a-strong-test-password",
        },
    )
    patient_id = registration.json()["id"]

    department = Department(name="General Medicine")
    db_session.add(department)
    db_session.flush()
    doctor = _create_doctor(db_session, department)
    prescription = Prescription(
        patient_id=patient_id,
        doctor_id=doctor.id,
        status="pending_review",
        notes="Follow the prescribing clinician's directions.",
    )
    db_session.add(prescription)
    db_session.flush()
    db_session.add(PrescriptionItem(
        prescription_id=prescription.id,
        medicine_name="Demo Tablet",
        dosage="1 tablet",
        schedule="twice daily",
        duration="5 days",
    ))
    db_session.commit()

    pharmacist = User(
        email="prescription-pharmacist@example.com",
        full_name="Prescription Pharmacist",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.PHARMACIST.value,
    )
    db_session.add(pharmacist)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(pharmacist.id))

    pending = client.get("/api/v1/pharmacy/prescriptions")
    assert pending.status_code == 200
    assert pending.json()[0]["id"] == prescription.id
    assert pending.json()[0]["items"][0]["medicine_name"] == "Demo Tablet"

    reviewed = client.patch(
        f"/api/v1/pharmacy/prescriptions/{prescription.id}/review",
        json={"status": "verified", "notes": "Reviewed against the issued prescription."},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "verified"


def test_fhir_and_integration_status(client, db_session):
    admin = User(
        email="integration-admin@example.com",
        full_name="Integration Admin",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.HOSPITAL_ADMIN.value,
    )
    db_session.add(admin)
    db_session.flush()
    patient = User(
        email="fhir-patient@example.com",
        full_name="FHIR Patient",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.PATIENT.value,
    )
    db_session.add(patient)
    db_session.flush()
    db_session.add(PatientProfile(
        user_id=patient.id,
        patient_number=f"SC-{patient.id:08d}",
        blood_group="O+",
    ))
    db_session.commit()

    client.cookies.set("smartcare_session", create_access_token(admin.id))
    status_response = client.get("/api/v1/integrations/status")
    assert status_response.status_code == 200
    assert "providers" in status_response.json()

    patient_response = client.get(f"/api/v1/fhir/Patient/{patient.id}")
    assert patient_response.status_code == 200
    assert patient_response.json()["resourceType"] == "Patient"
    assert patient_response.json()["identifier"][0]["value"].startswith("SC-")

    bundle = client.get("/api/v1/fhir/Appointment")
    assert bundle.status_code == 200
    assert bundle.json()["resourceType"] == "Bundle"


def test_navigation_and_nursing_handover_workflows(client, db_session):
    admin = User(
        email="handover-admin@example.com",
        full_name="Handover Admin",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.HOSPITAL_ADMIN.value,
    )
    db_session.add(admin)
    db_session.flush()
    floor_map = HospitalFloorMap(name="Main Block - Floor 1", floor=1)
    db_session.add(floor_map)
    db_session.flush()
    db_session.add(HospitalLocation(
        map_id=floor_map.id,
        name="Central Laboratory",
        category="laboratory",
        instructions_en="Take the main corridor, turn left at the elevator, then use the East wing.",
        instructions_te="ప్రధాన దారి తీసుకుని ఎలివేటర్ వద్ద ఎడమవైపు తిరిగి ఈస్ట్ వింగ్‌కు వెళ్లండి.",
        accessibility_route="Use the lift and level-access East corridor.",
    ))
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(admin.id))

    locations = client.get("/api/v1/navigation/locations", params={"query": "laboratory", "language": "te"})
    assert locations.status_code == 200
    assert locations.json()[0]["name"] == "Central Laboratory"
    assert "ఈస్ట్" in locations.json()[0]["directions"]

    handover = client.get("/api/v1/nursing/handover")
    assert handover.status_code == 200
    assert "draft_summary" in handover.json()
    assert handover.json()["review_notice"]


def test_admission_discharge_requires_doctor_and_all_clearances(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "stay-patient@example.com",
            "full_name": "Stay Patient",
            "password": "a-strong-test-password",
        },
    )
    patient_id = registration.json()["id"]

    admin = User(
        email="ward-admin@example.com",
        full_name="Ward Admin",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.HOSPITAL_ADMIN.value,
    )
    doctor = User(
        email="discharge-doctor@example.com",
        full_name="Discharge Doctor",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.DOCTOR.value,
    )
    department = Department(name="Inpatient Medicine")
    db_session.add_all([admin, doctor, department])
    db_session.flush()
    db_session.add(DoctorProfile(user_id=doctor.id, department_id=department.id, specialization="Medicine"))
    db_session.add(Appointment(
        patient_id=patient_id,
        doctor_id=doctor.id,
        department_id=department.id,
        appointment_date=date.today(),
        appointment_time=time(9, 0),
        status=AppointmentStatus.SCHEDULED.value,
    ))
    db_session.commit()

    client.cookies.set("smartcare_session", create_access_token(admin.id))
    ward_response = client.post("/api/v1/wards", json={"name": "North Ward", "department": "Medicine"})
    assert ward_response.status_code == 200
    bed_response = client.post(
        "/api/v1/beds",
        json={"ward_id": ward_response.json()["id"], "bed_number": "N-01"},
    )
    assert bed_response.status_code == 200
    duplicate_bed = client.post(
        "/api/v1/beds",
        json={"ward_id": ward_response.json()["id"], "bed_number": "N-01"},
    )
    assert duplicate_bed.status_code == 409
    assert client.get("/api/v1/wards").status_code == 200
    assert client.get("/api/v1/beds").status_code == 200

    admission_response = client.post(
        "/api/v1/admissions",
        json={"patient_id": patient_id, "bed_id": bed_response.json()["id"], "reason": "Observation"},
    )
    assert admission_response.status_code == 200
    admission_id = admission_response.json()["id"]
    duplicate_admission = client.post(
        "/api/v1/admissions",
        json={"patient_id": patient_id, "bed_id": bed_response.json()["id"], "reason": "Duplicate"},
    )
    assert duplicate_admission.status_code == 409
    assert client.get("/api/v1/admissions").status_code == 200

    discharge_response = client.post("/api/v1/discharge", json={"admission_id": admission_id})
    assert discharge_response.status_code == 200
    discharge_id = discharge_response.json()["id"]
    assert client.get("/api/v1/discharge").status_code == 200

    nurse = User(
        email="unassigned-nurse@example.com",
        full_name="Unassigned Nurse",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.NURSE.value,
    )
    db_session.add(nurse)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(nurse.id))
    unauthorized_clearance = client.patch(
        f"/api/v1/discharge/{discharge_id}/clearance",
        json={"clearance": "nurse", "status": "complete"},
    )
    assert unauthorized_clearance.status_code == 403

    client.cookies.set("smartcare_session", create_access_token(admin.id))
    admin_approval = client.patch(
        f"/api/v1/discharge/{discharge_id}/approve",
        json={"approved_summary": "Approved discharge summary."},
    )
    assert admin_approval.status_code == 403

    client.cookies.set("smartcare_session", create_access_token(doctor.id))
    approval = client.patch(
        f"/api/v1/discharge/{discharge_id}/approve",
        json={
            "approved_summary": "Patient is stable for discharge.",
            "patient_instructions": "Follow up with the clinic.",
        },
    )
    assert approval.status_code == 200

    lab_user = User(
        email="discharge-lab@example.com",
        full_name="Discharge Lab",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.LAB_TECHNICIAN.value,
    )
    db_session.add(lab_user)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(lab_user.id))
    lab_view = client.get("/api/v1/discharge").json()[0]
    assert lab_view["draft_summary"] is None
    assert lab_view["approved_summary"] is None

    client.cookies.set("smartcare_session", create_access_token(admin.id))
    blocked = client.post(f"/api/v1/discharge/{discharge_id}/complete")
    assert blocked.status_code == 409
    for clearance in ("nurse", "lab", "pharmacy", "billing"):
        response = client.patch(
            f"/api/v1/discharge/{discharge_id}/clearance",
            json={"clearance": clearance, "status": "complete"},
        )
        assert response.status_code == 200

    completed = client.post(f"/api/v1/discharge/{discharge_id}/complete")
    assert completed.status_code == 200
    assert completed.json()["admission_status"] == "discharged"
    assert completed.json()["bed_status"] == "cleaning"
    clean_bed = client.patch(
        f"/api/v1/beds/{bed_response.json()['id']}/status",
        json={"status": "available"},
    )
    assert clean_bed.status_code == 200


def test_health_reports_database_and_profile_phone_updates(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "health-profile@example.com",
            "full_name": "Health Profile",
            "password": "a-strong-test-password",
        },
    )
    assert registration.status_code == 201
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database"] == "ok"
    updated = client.patch("/api/v1/auth/me", json={"phone": "9876543210"})
    assert updated.status_code == 200
    assert updated.json()["phone"] == "9876543210"


def test_profile_update_password_reset_and_admin_analytics(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "remaining-patient@example.com",
            "full_name": "Remaining Patient",
            "password": "a-strong-test-password",
        },
    )
    assert registration.status_code == 201

    updated = client.patch(
        "/api/v1/auth/me",
        json={"full_name": "Updated Patient", "phone": "9999999999"},
    )
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Updated Patient"

    forgot = client.post("/api/v1/auth/forgot-password", json={"email": "remaining-patient@example.com"})
    assert forgot.status_code == 202
    token = forgot.json().get("development_token")
    if token:
        reset = client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "a-new-strong-password"},
        )
        assert reset.status_code == 200

    admin = User(
        email="remaining-admin@example.com",
        full_name="Remaining Admin",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.HOSPITAL_ADMIN.value,
    )
    db_session.add(admin)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(admin.id))

    analytics = client.get("/api/v1/dashboard/analytics")
    assert analytics.status_code == 200
    assert "filtered_appointments" in analytics.json()
    assert "current_admissions" in analytics.json()

    history = client.get("/api/v1/ml/predictions")
    assert history.status_code == 200
    assert isinstance(history.json(), list)


def test_real_payment_and_payer_adapters_fail_closed_without_credentials(client, db_session):
    patient_registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "paypal-patient@example.com",
            "full_name": "PayPal Patient",
            "password": "a-strong-test-password",
        },
    )
    assert patient_registration.status_code == 201
    patient_id = patient_registration.json()["id"]

    admin = User(
        email="payment-admin@example.com",
        full_name="Payment Admin",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.HOSPITAL_ADMIN.value,
    )
    db_session.add(admin)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(admin.id))

    provider_status = client.get("/api/v1/payments/providers")
    assert provider_status.status_code == 200
    assert provider_status.json()["paypal"]["configured"] is False
    assert provider_status.json()["mock"]["configured"] is True

    bill = client.post(
        "/api/v1/bills",
        json={
            "patient_id": patient_id,
            "discount": 0,
            "items": [{"category": "consultation", "description": "Provider consultation", "quantity": 1, "unit_price": 100}],
        },
    )
    assert bill.status_code == 200
    paypal = client.post(
        f"/api/v1/bills/{bill.json()['id']}/paypal/create",
        json={"amount": 100},
    )
    assert paypal.status_code == 503
    assert "not configured" in paypal.json()["detail"].lower()

    claim = client.post(
        "/api/v1/insurance/claims",
        json={"patient_id": patient_id, "bill_id": bill.json()["id"], "provider": "Demo Payer", "policy_number": "1234"},
    )
    assert claim.status_code == 200
    payer = client.post(f"/api/v1/insurance/claims/{claim.json()['id']}/submit")
    assert payer.status_code == 503
    assert "not configured" in payer.json()["detail"].lower()


def test_rag_retrieves_only_approved_hospital_content():
    from app.rag import retrieve_approved_hospital_knowledge

    sources = retrieve_approved_hospital_knowledge("How do I reschedule my appointment?", "en")
    assert sources
    assert sources[0]["approved"] is True
    assert sources[0]["title"] == "Appointments"


def test_drug_safety_requires_loaded_curated_reference():
    from app.drug_safety import check_prescription

    result = check_prescription(["Demo Tablet", "Demo Tablet"], ["Penicillin"])
    assert result["duplicate_medicines"] == ["demo tablet"]
    assert result["professional_review_required"] is True
    assert result["interaction_hits"] == []
    assert result["updated_at"] is None


def test_external_notification_is_blocked_without_consent(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "notification-patient@example.com",
            "full_name": "Notification Patient",
            "password": "a-strong-test-password",
        },
    )
    assert registration.status_code == 201
    patient_id = registration.json()["id"]

    admin = User(
        email="notification-admin@example.com",
        full_name="Notification Admin",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.HOSPITAL_ADMIN.value,
    )
    db_session.add(admin)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(admin.id))

    response = client.post(
        "/api/v1/notifications",
        json={
            "user_id": patient_id,
            "channel": "email",
            "notification_type": "appointment_reminder",
            "title": "Appointment reminder",
            "message": "Your appointment is scheduled soon.",
        },
    )
    assert response.status_code == 200
    assert response.json()["delivery_status"] == "blocked"


def test_report_extraction_structures_values_without_inventing_ranges():
    from app.report_extraction import extract_structured_values

    rows = extract_structured_values("Hemoglobin: 13.2 g/dL\nGlucose = 95 mg/dL")
    assert {row["name"] for row in rows} >= {"Hemoglobin", "Glucose"}
    assert all(row["reference_range"] is None for row in rows)
    assert all(row["uncertain"] is True for row in rows)


def test_forecast_consent_monitoring_and_navigation_routes(client, db_session):
    patient_registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "advanced-patient@example.com",
            "full_name": "Advanced Patient",
            "password": "a-strong-test-password",
        },
    )
    assert patient_registration.status_code == 201

    consent = client.post(
        "/api/v1/consents",
        json={"consent_type": "external_ai_processing", "granted": True},
    )
    assert consent.status_code == 200
    assert consent.json()["granted"] is True

    admin = User(
        email="advanced-admin@example.com",
        full_name="Advanced Admin",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.HOSPITAL_ADMIN.value,
    )
    db_session.add(admin)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(admin.id))

    forecast = client.post(
        "/api/v1/ml/forecasts",
        json={
            "model_name": "bed_demand",
            "horizon_days": 7,
            "current_value": 20,
            "daily_change": 2,
        },
    )
    assert forecast.status_code == 200
    assert forecast.json()["synthetic_demo"] is False
    assert forecast.json()["data_basis"] == "database_records"
    assert len(forecast.json()["forecast"]) == 7

    monitoring = client.get("/api/v1/ml/monitoring")
    assert monitoring.status_code == 200
    assert "prediction_count" in monitoring.json()

    floor_map = client.post(
        "/api/v1/navigation/maps",
        json={"name": "Ground Floor", "floor": 0, "description": "Main public areas"},
    )
    assert floor_map.status_code == 200
    location = client.post(
        "/api/v1/navigation/locations",
        json={
            "map_id": floor_map.json()["id"],
            "name": "Emergency Department",
            "category": "emergency",
            "instructions_en": "Turn right from reception.",
            "instructions_te": "రిసెప్షన్ నుండి కుడివైపు తిరగండి.",
        },
    )
    assert location.status_code == 200

    routes = client.get("/api/v1/navigation/locations?query=Emergency&language=te")
    assert routes.status_code == 200
    assert routes.json()[0]["directions"].startswith("రిసెప్షన్")


def test_bill_payment_tracks_partial_balance_and_itemization(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "billing-patient@example.com",
            "full_name": "Billing Patient",
            "password": "a-strong-test-password",
        },
    )
    patient_id = registration.json()["id"]
    patient_token = client.cookies.get("smartcare_session")

    cashier = User(
        email="cashier@example.com",
        full_name="Cashier",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.RECEPTIONIST.value,
    )
    db_session.add(cashier)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(cashier.id))
    bill_response = client.post(
        "/api/v1/bills",
        json={
            "patient_id": patient_id,
            "items": [
                {"category": "consultation", "description": "Consultation", "quantity": 1, "unit_price": 500}
            ],
        },
    )
    assert bill_response.status_code == 200
    bill_id = bill_response.json()["id"]

    client.cookies.set("smartcare_session", patient_token)
    bill_notification = client.get("/api/v1/notifications/me").json()[0]
    assert bill_notification["title"] == "New bill available"
    real_method_payment = client.post(
        f"/api/v1/bills/{bill_id}/payments",
        json={"amount": "200.00", "method": "cash"},
    )
    assert real_method_payment.status_code == 422
    partial_payment = client.post(
        f"/api/v1/bills/{bill_id}/payments",
        json={"amount": "200.00", "method": "mock"},
    )
    assert partial_payment.status_code == 200
    assert partial_payment.json()["balance"] == 300

    patient_bills = client.get(f"/api/v1/patients/{patient_id}/bills").json()
    assert patient_bills[0]["items"][0]["description"] == "Consultation"
    assert patient_bills[0]["paid"] == 200
    assert patient_bills[0]["status"] == "pending"
    pdf = client.get(f"/api/v1/bills/{bill_id}/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")


def test_insurance_claim_access_and_review_transitions(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "claim-patient@example.com",
            "full_name": "Claim Patient",
            "password": "a-strong-test-password",
        },
    )
    patient_id = registration.json()["id"]
    patient_token = client.cookies.get("smartcare_session")

    second_registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "other-claim-patient@example.com",
            "full_name": "Other Claim Patient",
            "password": "a-strong-test-password",
        },
    )
    other_patient_id = second_registration.json()["id"]

    cashier = User(
        email="claims-cashier@example.com",
        full_name="Claims Cashier",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.RECEPTIONIST.value,
    )
    db_session.add(cashier)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(cashier.id))
    invalid_discount = client.post(
        "/api/v1/bills",
        json={
            "patient_id": other_patient_id,
            "discount": "100.00",
            "items": [{"category": "care", "description": "Visit", "quantity": 1, "unit_price": "80.00"}],
        },
    )
    assert invalid_discount.status_code == 422
    other_bill = client.post(
        "/api/v1/bills",
        json={
            "patient_id": other_patient_id,
            "items": [{"category": "care", "description": "Visit", "quantity": 1, "unit_price": "80.00"}],
        },
    )
    assert other_bill.status_code == 200

    client.cookies.set("smartcare_session", patient_token)
    unauthorized_claim = client.post(
        "/api/v1/insurance/claims",
        json={
            "patient_id": other_patient_id,
            "provider": "Example Cover",
            "policy_number": "POLICY-123456",
        },
    )
    assert unauthorized_claim.status_code == 403
    cross_patient_bill = client.post(
        "/api/v1/insurance/claims",
        json={
            "patient_id": patient_id,
            "bill_id": other_bill.json()["id"],
            "provider": "Example Cover",
            "policy_number": "POLICY-123456",
        },
    )
    assert cross_patient_bill.status_code == 422

    claim_response = client.post(
        "/api/v1/insurance/claims",
        json={
            "patient_id": patient_id,
            "provider": "Example Cover",
            "policy_number": "POLICY-123456",
            "notes": "Submitted with supporting documents.",
        },
    )
    assert claim_response.status_code == 200
    claim_id = claim_response.json()["id"]
    stored_claim = db_session.get(InsuranceClaim, claim_id)
    assert stored_claim.policy_number == "3456"

    patient_claims = client.get("/api/v1/insurance/claims").json()
    assert patient_claims[0]["policy_number_masked"] == "****3456"
    assert "policy_number" not in patient_claims[0]
    assert patient_claims[0]["notes"] is None
    assert client.get(f"/api/v1/insurance/claims?patient_id={other_patient_id}").status_code == 403

    client.cookies.set("smartcare_session", create_access_token(cashier.id))
    invalid_transition = client.patch(
        f"/api/v1/insurance/claims/{claim_id}/status",
        json={"status": "approved"},
    )
    assert invalid_transition.status_code == 409
    under_review = client.patch(
        f"/api/v1/insurance/claims/{claim_id}/status",
        json={"status": "under_review"},
    )
    assert under_review.status_code == 200
    client.cookies.set("smartcare_session", patient_token)
    claim_notifications = client.get("/api/v1/notifications/me").json()
    assert claim_notifications[0]["title"] == "Insurance claim updated"
    client.cookies.set("smartcare_session", create_access_token(cashier.id))
    staff_claims = client.get("/api/v1/insurance/claims").json()
    assert staff_claims[0]["policy_number_masked"] == "****3456"
    approved = client.patch(
        f"/api/v1/insurance/claims/{claim_id}/status",
        json={"status": "approved"},
    )
    assert approved.status_code == 200
    terminal_transition = client.patch(
        f"/api/v1/insurance/claims/{claim_id}/status",
        json={"status": "rejected"},
    )
    assert terminal_transition.status_code == 409


def test_notification_inbox_is_private_and_external_delivery_is_not_faked(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "inbox-patient@example.com",
            "full_name": "Inbox Patient",
            "password": "a-strong-test-password",
        },
    )
    patient_id = registration.json()["id"]
    patient_token = client.cookies.get("smartcare_session")

    other_registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "other-inbox@example.com",
            "full_name": "Other Inbox",
            "password": "a-strong-test-password",
        },
    )
    other_token = client.cookies.get("smartcare_session")

    receptionist = User(
        email="inbox-receptionist@example.com",
        full_name="Inbox Receptionist",
        password_hash=hash_password("a-strong-test-password"),
        role=Role.RECEPTIONIST.value,
    )
    db_session.add(receptionist)
    db_session.commit()
    client.cookies.set("smartcare_session", create_access_token(receptionist.id))
    in_app = client.post(
        "/api/v1/notifications",
        json={
            "user_id": patient_id,
            "notification_type": "test.notice",
            "title": "Test notice",
            "message": "A test message.",
        },
    )
    assert in_app.status_code == 200
    notification_id = in_app.json()["id"]

    queued_email = client.post(
        "/api/v1/notifications",
        json={
            "user_id": patient_id,
            "channel": "email",
            "notification_type": "test.email",
            "title": "Email notice",
            "message": "This email is not sent by the development app.",
        },
    )
    assert queued_email.status_code == 200
    assert queued_email.json()["delivery_status"] == "blocked"
    assert "consent" in queued_email.json()["notice"].lower()

    client.cookies.set("smartcare_session", other_token)
    assert client.get("/api/v1/notifications/me").json() == []
    assert client.patch(f"/api/v1/notifications/{notification_id}/read").status_code == 404

    client.cookies.set("smartcare_session", patient_token)
    unread = client.get("/api/v1/notifications/me", params={"unread_only": "true"}).json()
    assert len(unread) == 2
    marked_read = client.patch(f"/api/v1/notifications/{notification_id}/read")
    assert marked_read.status_code == 200
    assert marked_read.json()["read_at"]
    mark_all = client.post("/api/v1/notifications/read-all")
    assert mark_all.status_code == 200
    assert mark_all.json()["updated"] == 1
    assert client.get("/api/v1/notifications/me", params={"unread_only": "true"}).json() == []


def test_login_lockout_is_persistent(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "locked-user@example.com",
            "full_name": "Locked User",
            "password": "a-strong-test-password",
        },
    )
    assert registration.status_code == 201
    user = db_session.scalar(select(User).where(User.email == "locked-user@example.com"))

    for _ in range(5):
        response = client.post(
            "/api/v1/auth/login",
            json={"email": "locked-user@example.com", "password": "incorrect-password"},
        )
        assert response.status_code in {401, 423}

    db_session.refresh(user)
    assert user.failed_login_count >= 5
    assert user.lockout_until is not None

    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "locked-user@example.com", "password": "a-strong-test-password"},
    )
    assert locked.status_code == 423


def test_password_reset_revokes_existing_sessions(client, db_session):
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "session-reset@example.com",
            "full_name": "Session Reset",
            "password": "a-strong-test-password",
        },
    )
    assert registration.status_code == 201
    old_session = client.cookies.get("smartcare_session")

    forgot = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "session-reset@example.com"},
    )
    assert forgot.status_code == 202
    token = forgot.json()["development_token"]

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "a-new-strong-password"},
    )
    assert reset.status_code == 200

    client.cookies.set("smartcare_session", old_session)
    revoked = client.get("/api/v1/auth/me")
    assert revoked.status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "session-reset@example.com", "password": "a-new-strong-password"},
    )
    assert login.status_code == 200
