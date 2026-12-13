# SmartCare API checks

Start the API and use the interactive OpenAPI console at `http://127.0.0.1:8000/docs`. All routes are under `/api/v1`.

## Patient signup and session

```http
POST /api/v1/auth/register
Content-Type: application/json

{
  "email": "patient@example.test",
  "full_name": "Example Patient",
  "password": "replace-with-a-long-password"
}
```

Successful registration sets an HttpOnly session cookie and returns the patient account. Supplying a `role` field is rejected; it cannot create staff/admin access.

## Create staff accounts and schedules

Use an authorized super admin or hospital admin with `POST /auth/staff`. Doctor requests require `department_id` and `specialization`. Create a department via `POST /departments`, then create a doctor and weekly hours through `/doctors/me/schedules` (include `doctor_id` when an authorized administrator creates the schedule).

## Book an appointment

1. `GET /doctors` lists active doctors.
2. `GET /doctors/{doctor_id}/availability?date=YYYY-MM-DD` lists available slots.
3. `POST /appointments` accepts `doctor_id`, `appointment_date`, `appointment_time`, and optional `reason`.
4. A successful response includes a queue token. The active-slot database constraint prevents two patients claiming the same doctor/time.

Patients can only book or update their own records. Staff accounts can only be created by administrators. For automated checks, run `python -m pytest` from `backend`; tests use an isolated in-memory SQLite database.
