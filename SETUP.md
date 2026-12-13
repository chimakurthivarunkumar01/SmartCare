# SmartCare AI setup

Use the [README](./README.md) for the full Windows quick start and PostgreSQL setup.

## Local development

- Backend: Python 3.11+, virtual environment, `backend/requirements.txt`, private `backend/.env`.
- Frontend: Node.js 20+, `frontend/package.json`.
- Local API: `http://127.0.0.1:8000`; OpenAPI: `/docs`.
- Frontend: `http://127.0.0.1:5173`.
- SQLite auto-creates local development tables. Do not enable this option in production.

## First administrator

Public registration only creates patient accounts. Create the first super admin through `python -m app.seed_admin` after setting `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD` (at least 12 characters), and `SEED_ADMIN_NAME`. The command does not print or store the password in source.

Hospital administrators can then create authorized staff through `POST /api/v1/auth/staff`. Super-admin accounts cannot be provisioned by a hospital administrator.

## PostgreSQL deployments

Configure PostgreSQL, a private strong JWT secret, HTTPS cookies, and exact CORS origins. Set `AUTO_CREATE_DB=false` and run `alembic upgrade head` before starting the API. Apply future schema changes through new Alembic revisions.
