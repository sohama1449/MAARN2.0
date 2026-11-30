"""Activity reminders generated only from farmer-created activities."""
from __future__ import annotations

import logging
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import FarmActivity, User
from app.services.audit import notify

log = logging.getLogger("agrimind.reminders")


def run_reminders(db: Session, today: date | None = None) -> int:
    today = today or date.today()
    horizon = today + timedelta(days=30)
    due = (
        db.query(FarmActivity)
        .filter(FarmActivity.status == "planned", FarmActivity.reminder_sent_at.is_(None),
                FarmActivity.scheduled_date <= horizon)
        .all()
    )
    created = 0
    for a in due:
        if (a.scheduled_date - today).days > a.remind_days_before:
            continue
        user = db.get(User, a.owner_id)
        if user is None or user.status != "active":
            continue
        when = "today" if a.scheduled_date == today else ("overdue" if a.scheduled_date < today else f"on {a.scheduled_date}")
        n = notify(
            db, user, "reminder", f"Reminder: {a.title}",
            f"{a.activity_type.replace('_', ' ').title()} scheduled {when}.",
            "/farmer/calendar", dedupe_key=f"activity:{a.id}:{a.scheduled_date}",
            email_pref="email_reminders" if a.email_reminder else None,
        )
        a.reminder_sent_at = utcnow()
        created += 1 if n else 0
    db.commit()
    if created:
        log.info("Created %s activity reminders", created)
    return created
