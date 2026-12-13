# SmartCare Docker Deployment

This project provides a local Compose stack and a production-oriented Compose override.
The production override is not a substitute for infrastructure hardening, HTTPS, monitoring,
backups, identity controls, or clinical/legal validation.

## 1. Prerequisites

- Docker Engine or Docker Desktop with Docker Compose v2
- A Linux host or virtual machine for the production stack
- A DNS name for the deployment
- A reverse proxy or load balancer that provides TLS
- Verified database and application backups

Do not expose PostgreSQL publicly. The supplied frontend bind for production is loopback-only;
place the TLS reverse proxy on the same host or in a trusted private network.

## 2. Create production secrets

Create `secrets/` text files on the host. The directory is ignored by Git for `*.txt` files.
Generate values outside the shell history when possible:

```powershell
New-Item -ItemType Directory -Force secrets | Out-Null
[Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Minimum 0 -Maximum 256 })) |
  Set-Content secrets/postgres_password.txt -NoNewline
[Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Minimum 0 -Maximum 256 })) |
  Set-Content secrets/jwt_secret.txt -NoNewline
```

Create empty files for optional integrations that do not have a configured provider:

```powershell
@(
  "llm_api_key", "email_api_key", "sms_api_key", "paypal_client_id",
  "paypal_client_secret", "payer_client_id", "payer_client_secret", "ocr_api_key"
) | ForEach-Object { New-Item -ItemType File "secrets/$_.txt" -Force | Out-Null }
```

Required secret files:

- `postgres_password.txt`
- `jwt_secret.txt`

Optional secret files may be empty. Do not commit secret files or print them in logs.

Set the public frontend origin in the shell or production `.env`:

```dotenv
CORS_ORIGINS=https://smartcare.example.com
PASSWORD_RESET_URL=https://smartcare.example.com/login
POSTGRES_PASSWORD=not-used-by-production-secret-mode
JWT_SECRET=not-used-by-production-secret-mode
```

The base Compose file requires those two variables during interpolation. The production override
replaces them with Docker secrets at runtime.

## 3. Build and validate

```powershell
docker compose -f docker-compose.yml -f docker-compose.prod.yml config
docker compose -f docker-compose.yml -f docker-compose.prod.yml build --pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
```

The backend entrypoint reads secret files before starting Alembic and Uvicorn. It constructs the
PostgreSQL connection URL from `postgres_password.txt`.

Check application health:

```powershell
curl.exe -f http://127.0.0.1:5173/
curl.exe -f http://127.0.0.1:8000/api/v1/health
```

Do not use the backend or frontend HTTP ports outside the host without TLS.

## 4. TLS reverse proxy

Configure a reverse proxy for `https://smartcare.example.com`:

- Proxy `/api/` to `http://127.0.0.1:8000`
- Proxy all other paths to `http://127.0.0.1:5173`
- Redirect HTTP to HTTPS
- Configure TLS 1.2 or newer and HSTS after verification
- Set `X-Forwarded-Proto` correctly
- Configure upload limits appropriate to the medical document workflow

Set `COOKIE_SECURE=true` in the production override and use the exact HTTPS origin in
`CORS_ORIGINS`.

## 5. Database migrations and upgrades

Deploy a new image only after backing up PostgreSQL:

```powershell
docker compose -f docker-compose.yml -f docker-compose.prod.yml pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml build --pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d db
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm backend alembic upgrade head
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

The backend entrypoint normally runs migrations during startup. Production deployments should run
migrations separately and gate application rollout on migration success.

## 6. Backups and recovery

Run a PostgreSQL backup regularly and test restoration:

```powershell
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec db `
  pg_dump -U smartcare -d smartcare -Fc -f /tmp/smartcare.dump
```

Store verified backups encrypted, outside the application host, with restricted access and a tested
restoration runbook. Persisted uploads under `backend/private_documents/` require the same backup,
access, and retention controls.

## 7. Updates

Before updating a pinned image, review the new image digest and update both its Dockerfile or Compose
reference and the corresponding validation workflow. Rebuild application images after dependency
updates, run backend and frontend tests, scan images, and roll out through a staged environment.

## 8. Monitoring and shutdown

- Monitor container health and restart counts.
- Collect application, reverse-proxy, database, and backup logs in a protected central location.
- Alert on migration failures, unhealthy containers, disk growth, backup failures, and auth anomalies.
- Use `docker compose ... down` only for intentional shutdown; this preserves the named volume.
