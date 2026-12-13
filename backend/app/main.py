from contextlib import asynccontextmanager
from logging.config import dictConfig
import threading
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import settings
from app.database import Base, engine
from app.routers import appointments, auth, dashboard, doctors, fhir, operations, patients
from app.database import get_db
from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi import Depends


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._lock = threading.Lock()
        self._requests: dict[str, list[float]] = {}

    async def dispatch(self, request: Request, call_next):
        if settings.app_env != "test" and request.url.path.startswith("/api/"):
            key = request.client.host if request.client else "unknown"
            forwarded_for = request.headers.get("x-forwarded-for")
            if forwarded_for and key in settings.trusted_proxy_ips:
                key = forwarded_for.split(",", 1)[0].strip()
            now = time.monotonic()
            with self._lock:
                timestamps = [value for value in self._requests.get(key, []) if now - value < 60]
                if len(timestamps) >= 120:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Too many requests. Please wait before retrying."},
                    )
                timestamps.append(now)
                self._requests[key] = timestamps

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if settings.app_env == "production":
            response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
        if settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

dictConfig(
    {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"default": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
        "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "default"}},
        "root": {"handlers": ["console"], "level": "INFO"},
    }
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_create_db:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="SmartCare AI",
    description="Hospital operations foundation. Clinical decisions remain with qualified staff.",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if settings.app_env == "production" else "/docs",
    redoc_url=None if settings.app_env == "production" else "/redoc",
    openapi_url=None if settings.app_env == "production" else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(SecurityMiddleware)

api = "/api/v1"
app.include_router(auth.router, prefix=api)
app.include_router(patients.router, prefix=api)
app.include_router(doctors.router, prefix=api)
app.include_router(appointments.router, prefix=api)
app.include_router(dashboard.router, prefix=api)
app.include_router(operations.router, prefix=api)
app.include_router(fhir.router, prefix=api)


@app.get("/api/v1/health", tags=["System"])
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        database_status = "ok"
    except Exception:
        database_status = "unavailable"
    return {
        "status": "ok" if database_status == "ok" else "degraded",
        "service": "smartcare-api",
        "database": database_status,
    }
