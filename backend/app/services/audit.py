import json

from sqlalchemy.orm import Session

from app.models import AuditEvent, User


def record_audit(
    db: Session,
    user: User | None,
    action: str,
    resource_type: str,
    resource_id: str | int | None = None,
    details: dict | None = None,
) -> None:
    if user is None:
        return
    db.add(
        AuditEvent(
            workspace_id=user.workspace_id,
            user_id=user.id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            details_json=json.dumps(details or {}, separators=(",", ":"), sort_keys=True),
        )
    )
