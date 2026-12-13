# SmartCare architecture analysis

## Implementation Guide

This index is not the full contract. Do not implement from this file alone; follow the artifact paths below.

### Global artifacts

- `unit_graph.yaml` — all implementers: existing entry points, dependencies, and shared references.
- `migration_boundary.yaml` — all implementers: selected Part 1 scope; `must_rewrite` defines implementation scope, not `source_anchors`.
- `wire_contracts.yaml` — API implementers: target REST contracts; filter by `unit`.
- `shared_modules.yaml` — implementers touching shared source: inspect rows whose `used_by_units` includes the assigned unit.
- `cross_unit_state.yaml` — auth/UI implementers: inspect flows where the unit is writer or reader; preserve authenticated access, not unsafe localStorage mechanics.
- `project-structure.md`, `tech-stack.md`, and `data-model.md` — all implementers: current system structure, dependencies, and persistence schema.

### Units

Each unit must read `unit_graph.yaml`, `migration_boundary.yaml`, and its three `units/<name>/` files. Then filter `wire_contracts.yaml` by `unit`, `shared_modules.yaml` by `used_by_units`, and `cross_unit_state.yaml` by reader/writer.

| Unit | Trigger | Required per-unit artifacts |
|---|---|---|
| `home-page` | `GET /` | `units/home-page/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `login-page` | `GET /login` | `units/login-page/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `patient-dashboard` | `GET /patient/dashboard` | `units/patient-dashboard/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `doctor-dashboard` | `GET /doctor/dashboard` | `units/doctor-dashboard/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `admin-dashboard` | `GET /admin/dashboard` | `units/admin-dashboard/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `appointment-booking-page` | `GET /book-appointment` | `units/appointment-booking-page/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `api-server` | Node startup / `GET /` | `units/api-server/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `auth-api` | POST register/login | `units/auth-api/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `appointments-api` | Appointment REST routes | `units/appointments-api/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `doctors-api` | Doctor REST routes | `units/doctors-api/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |
| `admin-api` | Admin statistics route | `units/admin-api/behavior.yaml`, `bindings.yaml`, `unit_decomposition.yaml` |

### Completion evidence

Before calling a unit done, report its artifact paths read, preserved Part 1 behavior, intentionally changed security/contract behavior, deferred advanced contracts, and relevant build/test/runtime evidence. `unit_decomposition.yaml` files contain candidates only (`commit: false`).
