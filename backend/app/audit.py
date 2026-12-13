from sqlalchemy.orm import Session

from app.models import AuditLog, User


def record_audit(db: Session, actor: User | None, action: str, entity_type: str, entity_id: int | str) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
        )
    )
