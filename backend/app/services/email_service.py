"""Email delivery via SMTP, plus a clearly-labelled development file backend.

The file backend (EMAIL_BACKEND=file) writes each message as an .eml file in
DEV_MAIL_DIRECTORY so developers can open verification / reset links locally. It
is refused in production by configuration validation. It never creates accounts
or bypasses verification - it only changes where the email goes.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from app.core.config import get_settings

log = logging.getLogger("agrimind.email")


class EmailNotConfigured(RuntimeError):
    pass


class EmailDeliveryError(RuntimeError):
    pass


def email_status() -> dict:
    s = get_settings()
    if s.EMAIL_BACKEND == "file":
        return {"configured": True, "backend": "file", "note": f"Development mode: emails are written to {s.DEV_MAIL_DIRECTORY}"}
    return {"configured": s.smtp_configured, "backend": "smtp"}


def _build(to: str, subject: str, text: str, html: str | None) -> EmailMessage:
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.EMAIL_FROM or "AgriMind AI <no-reply@localhost>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


def send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
    s = get_settings()
    msg = _build(to, subject, text, html)
    if s.EMAIL_BACKEND == "file":
        if s.is_production:
            raise EmailNotConfigured("File email backend is not allowed in production")
        directory = Path(s.DEV_MAIL_DIRECTORY)
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        safe_to = "".join(c if c.isalnum() else "_" for c in to)
        (directory / f"{stamp}_{safe_to}.eml").write_bytes(bytes(msg))
        (directory / f"{stamp}_{safe_to}.txt").write_text(f"To: {to}\nSubject: {subject}\n\n{text}\n", encoding="utf-8")
        log.warning("DEV EMAIL (not sent) to %s: %s -> see %s", to, subject, directory.resolve())
        log.info("Development email written for %s: %s", to, subject)
        return
    if not s.smtp_configured:
        raise EmailNotConfigured("SMTP is not configured (SMTP_HOST and EMAIL_FROM are required)")
    try:
        if s.SMTP_USE_SSL:
            with smtplib.SMTP_SSL(s.SMTP_HOST, s.SMTP_PORT, context=ssl.create_default_context(), timeout=20) as smtp:
                if s.SMTP_USERNAME:
                    smtp.login(s.SMTP_USERNAME, s.SMTP_PASSWORD)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(s.SMTP_HOST, s.SMTP_PORT, timeout=20) as smtp:
                if s.SMTP_USE_TLS:
                    smtp.starttls(context=ssl.create_default_context())
                if s.SMTP_USERNAME:
                    smtp.login(s.SMTP_USERNAME, s.SMTP_PASSWORD)
                smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        log.warning("SMTP delivery failed: %s", exc.__class__.__name__)
        raise EmailDeliveryError("The email could not be delivered") from exc


def _wrap_html(title: str, body_html: str) -> str:
    return f"""<div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#1f2a1f">
<h2 style="color:#1f4d2b">{title}</h2>{body_html}
<p style="color:#6b6b6b;font-size:12px">AgriMind AI · If you did not request this, you can ignore this email.</p></div>"""


def send_verification_email(to: str, name: str, token: str) -> None:
    link = f"{get_settings().FRONTEND_URL.rstrip('/')}/verify-email?token={token}"
    hours = get_settings().EMAIL_VERIFICATION_TOKEN_HOURS
    text = f"Hello {name},\n\nVerify your AgriMind AI email address: {link}\n\nThis link expires in {hours} hours and can be used once."
    html = _wrap_html(
        "Verify your email",
        f"<p>Hello {name},</p><p><a href='{link}' style='background:#1f4d2b;color:#fff;padding:10px 16px;border-radius:6px;text-decoration:none'>Verify email</a></p><p>This link expires in {hours} hours and can be used once.</p>",
    )
    send_email(to, "Verify your AgriMind AI account", text, html)


def send_password_reset_email(to: str, name: str, token: str) -> None:
    link = f"{get_settings().FRONTEND_URL.rstrip('/')}/reset-password?token={token}"
    minutes = get_settings().PASSWORD_RESET_TOKEN_MINUTES
    text = f"Hello {name},\n\nReset your AgriMind AI password: {link}\n\nThis link expires in {minutes} minutes and can be used once."
    html = _wrap_html(
        "Reset your password",
        f"<p>Hello {name},</p><p><a href='{link}' style='background:#1f4d2b;color:#fff;padding:10px 16px;border-radius:6px;text-decoration:none'>Reset password</a></p><p>This link expires in {minutes} minutes and can be used once.</p>",
    )
    send_email(to, "Reset your AgriMind AI password", text, html)
