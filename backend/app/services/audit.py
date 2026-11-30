from __future__ import annotations

import logging

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, Notification, User
from app.services.email_service import EmailDeliveryError, EmailNotConfigured, send_email

log = logging.getLogger("agrimind.audit")


def audit(
    db: Session,
    action: str,
    actor_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    request: Request | None = None,
    details: dict | None = None,
) -> None:
    """Add an audit entry to the current transaction (committed by the caller)."""
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            ip_address=request.client.host if request and request.client else None,
            details=details or {},
        )
    )


def notify(
    db: Session,
    user: User,
    category: str,
    title: str,
    body: str,
    link: str | None = None,
    dedupe_key: str | None = None,
    email_pref: str | None = None,
) -> Notification | None:
    """Create an in-app notification for a real event; optionally email it.

    ``email_pref`` names the notification preference key that must be enabled
    for an email to be sent (e.g. "email_marketplace").
    """
    if dedupe_key and db.query(Notification).filter_by(user_id=user.id, dedupe_key=dedupe_key).first():
        return None
    n = Notification(user_id=user.id, category=category, title=title, body=body, link=link, dedupe_key=dedupe_key)
    db.add(n)
    prefs = user.notification_preferences or {}
    if email_pref and prefs.get(email_pref) and user.email_verified and user.status == "active":
        try:
            send_email(user.email, f"AgriMind AI: {title}", f"{body}\n\n{link or ''}")
        except (EmailNotConfigured, EmailDeliveryError) as exc:
            log.info("Notification email not sent: %s", exc)
    return n
