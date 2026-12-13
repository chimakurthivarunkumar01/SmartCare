# Existing data model

## MySQL entities (`database/schema.sql`)

- `users`: integer auto-increment primary key; unique required email; required password hash, name, and enum role (`patient`, `doctor`, `admin`); optional phone; creation timestamp.
- `departments`: integer auto-increment primary key; required name; optional description.
- `doctors`: integer auto-increment primary key; `user_id` foreign key to `users` with cascade delete; `department_id` foreign key to `departments`; optional specialization, experience, and qualification.
- `appointments`: integer auto-increment primary key; patient and doctor IDs reference `users` with cascade delete; department ID references `departments`; required date/time; enum status (`pending`, `confirmed`, `completed`, `cancelled`) defaults to pending; creation timestamp.
- `schedules`: integer auto-increment primary key; doctor ID references `users` with cascade delete; weekday enum; required start/end times.

## MongoDB entity

- `MedicalRecord`: Mongoose document with numeric patient, doctor, and appointment IDs; required diagnosis; optional prescription and notes; string attachment array; `createdAt` defaults to now. No route currently reads or writes this model.

## Relationships and transaction behavior

- A doctor profile references a user and department. Appointments reference patient/doctor user rows and a department. Schedules reference doctor user rows.
- SQL route handlers issue direct parameterized queries. Appointment booking is a single insert without explicit transaction management or a unique slot constraint in the visible schema.
- No migration files, consent records, audit records, or explicit indexes beyond primary/unique keys are present.
