# SmartCare AI

SmartCare AI is a modular, working hospital-management application foundation. It provides a React/TypeScript portal and FastAPI API for secure role-based access, patient profiles, doctor availability, appointments, queues, clinical operations, and an operations command center.

## Technology

- **Web:** React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, Recharts, Lucide.
- **API:** Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2, JWT sessions, Argon2 password hashing.
- **Database:** PostgreSQL in deployed environments; SQLite is the local quick-start default.
- **Schema changes:** Alembic migrations.

## Implemented features

- Eight account roles: super admin, hospital admin, doctor, nurse, receptionist, pharmacist, laboratory technician, and patient.
- Public sign-up creates patient accounts only. Staff accounts require administrator authorization; super-admin creation is a separate operator command.
- Role-aware dashboards and server-side authorization checks.
- Patient IDs, profile details, allergies, existing conditions, emergency contacts, and staff-scoped patient search.
- Patient self-service health records page with medical timeline, prescriptions, bills, private document upload, and authorized downloads.
- Doctor schedules, available-slot lookup, booking, cancellation, rescheduling, status transitions, and appointment history.
- Atomic per-doctor/day queue token generation and live queue position lookup.
- Waiting time can use a serialized synthetic Random Forest artifact when present. All waiting estimates remain explicitly marked as experimental and are not guarantees.
- English/Telugu language selection for the shared navigation and core interface labels.
- Important account, profile, schedule, and appointment changes are audit logged.

Operational API coverage also includes medical records and document uploads, laboratory orders and results, prescriptions, medicine inventory, bills, bed and admission management, nursing tasks, discharge records, complaints, notifications, emergency alerts, navigation locations, a safety-focused assistant, and an operations command center. Patient timeline and prescription access is restricted to the patient, a care-team doctor, assigned nurse, or hospital administrator and access is audit logged.

The Laboratory workspace supports test catalog setup, authorized test ordering, sample collection and processing transitions, result entry, and separate verified release. Patient accounts can see only their own released results. The Pharmacy workspace supports medicine setup, expiry-tracked batch receipts, recorded dispensing transactions, low-stock visibility, and pharmacist prescription review. Expired stock cannot be received or dispensed, and over-dispensing is rejected.

The Wards workspace supports ward and bed setup, admissions, occupancy tracking, cleaning-state transitions, and role-specific discharge clearances. Discharge completion requires doctor approval, nursing/laboratory/pharmacy/billing checks, and moves the bed into cleaning. Development payment records support cash/mock/bank-transfer bookkeeping only; no external payment provider is contacted.

The Billing workspace supports itemized invoices, partial balance tracking, staff payment recording, and manual insurance-claim status transitions. Patients can submit claims and record development-only mock payments. Only the last four policy-number characters are retained; insurer adjudication and online payments are not integrated.

The Notifications inbox records appointment, billing, and insurance-claim updates and supports individual or bulk read acknowledgement. In-app notices are available in the portal; email/SMS notices remain queued because no delivery provider is connected.

The portal also includes a PDF/image report extraction workspace with original text separation, structured value extraction, English/Telugu summaries, and uncertainty warnings. Medication administration records, nursing shift-handover drafts, manually configured indoor navigation directions, complaint review, and ML monitoring views are connected to the API and database.

External integrations are implemented behind credential-gated adapters:

- PayPal sandbox checkout/capture and payer claim submission use configured OAuth/API credentials.
- OCR uses the configured OCR API for image documents; PDFs use the bundled text parser.
- Email/SMS use configurable provider APIs with retry and consent checks.
- The configurable LLM adapter sends only approved RAG context and requires patient consent.
- Read-only FHIR-style Patient and Appointment resources are available for authorized interoperability consumers.

External provider activation requires real deployment credentials supplied through environment/secret management. The application intentionally fails closed and never substitutes demo credentials in production.

External RAG sources, human-curated drug-interaction reference integration, real payment providers, insurer integrations, OCR for scanned image reports, and production email/SMS delivery remain explicitly marked for deployment or integration work. A consent-bounded external LLM adapter is implemented for the safety-bounded assistant, but no AI workflow is presented as a diagnosis or clinical decision.

## Local quick start (Windows)

1. Install Python 3.11+ and Node.js 20+.
2. In `backend`, create and activate a virtual environment, then install requirements:

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

3. Edit `backend/.env`. Replace `JWT_SECRET` with a random value of at least 32 characters. Keep `.env` private.
4. Start the API from the `backend` directory:

   ```powershell
   python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

   Local SQLite tables are created automatically. For a first administrator, open a second terminal in `backend`, set `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD` (12+ characters), and `SEED_ADMIN_NAME`, then run `python -m app.seed_admin`.

5. In another terminal, install and start the frontend:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

6. Open `http://127.0.0.1:5173`. API documentation is at `http://127.0.0.1:8000/docs`.

The `install.bat`, `start-backend.bat`, and `start-frontend.bat` scripts provide Windows launch helpers. They do not create production credentials.

### Payment and payer configuration

PayPal uses the sandbox REST API by default. Set `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, and optionally `PAYPAL_BASE_URL` in `backend/.env`. The application returns HTTP 503 until sandbox credentials are configured.

Approved insurance payer submission uses OAuth 2.0 client credentials. Set `PAYER_API_BASE_URL`, `PAYER_OAUTH_TOKEN_URL`, `PAYER_CLIENT_ID`, and `PAYER_CLIENT_SECRET`. It remains disabled until all four values are present. Never commit credentials or policy numbers to source control.

### OCR, safety, notifications, RAG, and forecasting

- Image OCR requires `OCR_API_URL` and optionally `OCR_API_KEY`. PDF text extraction uses the bundled PDF reader.
- Medication safety loads `DRUG_REFERENCE_PATH` (default `backend/drug_reference.json`). Until that file contains an approved source, date, and reviewed entries, no interaction is invented.
- Email/SMS delivery uses `EMAIL_API_URL`/`SMS_API_URL` and optional API keys. External delivery is blocked unless the patient has recorded matching consent.
- The local assistant retrieves only approved entries from `backend/approved_hospital_knowledge.json`. External LLM use requires `LLM_API_URL`, `LLM_API_KEY`, and patient consent.
- Forecast endpoints derive trend projections from database appointment, admission, laboratory, bed, and inventory records. They are not clinical predictions and require sufficient operational history.

### Database backup

Run `PowerShell -ExecutionPolicy Bypass -File .\scripts\backup-postgres.ps1` from the project root while Docker Compose is running. It creates a timestamped PostgreSQL custom-format dump under `backups/`. Test restoration regularly in an isolated environment and encrypt stored backups.

Restoration is available via:

```powershell
PowerShell -ExecutionPolicy Bypass -File .\scripts\restore-postgres.ps1 -BackupFile ".\backups\smartcare-YYYYMMDD-HHmmss.dump"
```

## PostgreSQL

Set `DATABASE_URL` to a PostgreSQL SQLAlchemy URL, for example `postgresql+psycopg://user:password@localhost:5432/smartcare`. Set `AUTO_CREATE_DB=false`, configure a strong `JWT_SECRET`, set `COOKIE_SECURE=true` behind HTTPS, and set `CORS_ORIGINS` to the exact frontend origin(s). Apply schema changes from `backend`:

```powershell
alembic upgrade head
```

Never use SQLite auto-creation in production. Create the first super admin only after migrations are applied.

## Docker quick start

Docker Compose starts PostgreSQL, the FastAPI API, and the Vite production frontend:

```powershell
Copy-Item .env.example .env
# Edit .env and replace POSTGRES_PASSWORD and JWT_SECRET with strong random values.
docker compose up --build
```

The API is served at `http://localhost:8000`, Swagger is at `http://localhost:8000/docs`, and the frontend is at `http://localhost:5173`.

For production-oriented Docker secrets, pinned images, resource limits, TLS deployment, backups,
and upgrades, see [DEPLOYMENT.md](DEPLOYMENT.md).

## API outline

All API routes use `/api/v1`:

- `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/staff`
- `GET/PATCH /patients/me`, `GET /patients`, `GET /patients/{patient_id}`
- `GET /departments`, `POST /departments`, `GET /doctors`, `GET /doctors/{id}/availability`
- `GET/POST /doctors/me/schedules`, `GET /doctors/{id}/schedules`
- `GET/POST /appointments`, `POST /appointments/{id}/reschedule`, `PATCH /appointments/{id}/status`
- `GET /queue/me`, `GET /queue/doctor/{id}`, `GET /dashboard/summary`, `GET /health`

The browser uses an HttpOnly, SameSite=Strict cookie. Bearer tokens are accepted by the API for authorized clients and tests. Route access and ownership are checked on the server; hiding a page in the frontend is not the security boundary.

## Validation

Backend tests: from `backend`, run `python -m pytest`.

Frontend production build: from `frontend`, run `npm run build`.

## Safety and deployment

This is a development foundation, not a certified clinical system. Before real patient data or production use, complete a security/privacy review, HTTPS and secret management, backups and recovery, audit-log access controls, retention/consent policies, operational monitoring, and clinical/legal validation. Never use real patient data in local tests.
