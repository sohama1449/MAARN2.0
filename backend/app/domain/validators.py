"""Input validators shared by schemas and services."""
from __future__ import annotations

import re

GSTIN_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
INDIAN_MOBILE = re.compile(r"^(?:\+91)?[6-9][0-9]{9}$")

COMMON_PASSWORDS = {
    "password", "password1", "password123", "12345678", "123456789", "1234567890", "qwerty123",
    "iloveyou", "admin123", "welcome1", "farmer123", "letmein1", "abc12345", "kisan123",
}


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        value = GSTIN_CHARSET.index(ch)
        product = value * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return GSTIN_CHARSET[(36 - total % 36) % 36]


def is_valid_gstin(gstin: str) -> bool:
    g = (gstin or "").strip().upper()
    if not GSTIN_PATTERN.match(g):
        return False
    state = int(g[:2])
    if not 1 <= state <= 38 and state != 97 and state != 99:
        return False
    return gstin_check_char(g[:14]) == g[14]


def normalize_mobile(mobile: str) -> str:
    m = re.sub(r"[\s\-()]", "", mobile or "")
    if not INDIAN_MOBILE.match(m):
        raise ValueError("Enter a valid 10-digit Indian mobile number")
    return m[-10:]


def password_problems(password: str, email: str | None = None, name: str | None = None) -> list[str]:
    problems: list[str] = []
    if len(password) < 10:
        problems.append("Use at least 10 characters.")
    if len(password) > 128:
        problems.append("Use at most 128 characters.")
    if not re.search(r"[a-z]", password):
        problems.append("Include a lowercase letter.")
    if not re.search(r"[A-Z]", password):
        problems.append("Include an uppercase letter.")
    if not re.search(r"[0-9]", password):
        problems.append("Include a number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("Include a symbol.")
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS:
        problems.append("This password is too common.")
    if email:
        local = email.split("@")[0].lower()
        if len(local) >= 4 and local in lowered:
            problems.append("Do not include your email name in the password.")
    if name:
        for part in name.lower().split():
            if len(part) >= 4 and part in lowered:
                problems.append("Do not include your name in the password.")
                break
    return problems


def valid_latitude(v: float | None) -> bool:
    return v is None or -90.0 <= v <= 90.0


def valid_longitude(v: float | None) -> bool:
    return v is None or -180.0 <= v <= 180.0
