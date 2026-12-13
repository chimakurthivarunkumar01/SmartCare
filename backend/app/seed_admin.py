import os

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Department, Role, User
from app.security import hash_password


def main() -> None:
    email = os.environ.get("SEED_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("SEED_ADMIN_PASSWORD", "")
    full_name = os.environ.get("SEED_ADMIN_NAME", "").strip()
    if not email or len(password) < 12 or not full_name:
        raise SystemExit(
            "Set SEED_ADMIN_EMAIL, SEED_ADMIN_PASSWORD (12+ characters), and SEED_ADMIN_NAME before running."
        )

    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            raise SystemExit("That email already has an account; no changes were made.")
        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            role=Role.SUPER_ADMIN.value,
        )
        db.add(user)
        if db.scalar(select(Department.id).where(Department.name == "General Medicine")) is None:
            db.add(Department(name="General Medicine", description="General medical care"))
        db.commit()
    print("Initial super admin and General Medicine department created.")


if __name__ == "__main__":
    main()
