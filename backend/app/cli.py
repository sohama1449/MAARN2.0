"""Protected administration commands (run on the server, never exposed over HTTP).

    python -m app.cli create-admin --email admin@yourorg.in --name "Platform Admin" --mobile 9876543210
    python -m app.cli send-reminders
    python -m app.cli import-crops path/to/crops.json

``create-admin`` prompts for the password interactively (never via arguments or
defaults). For unattended provisioning set ADMIN_BOOTSTRAP_PASSWORD in the
environment for that single command, then remove it.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys

from app.core.database import SessionLocal, utcnow
from app.core.security import hash_password
from app.domain.enums import Role
from app.domain.validators import normalize_mobile, password_problems
from app.models import Crop, CropVariety, User
from app.schemas.farm import CropRefIn
from app.services.audit import audit


def create_admin(args: argparse.Namespace) -> int:
    email = args.email.strip().lower()
    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == email).first():
            print("An account with this email already exists.", file=sys.stderr)
            return 1
        password = os.environ.get("ADMIN_BOOTSTRAP_PASSWORD")
        if not password:
            password = getpass.getpass("Admin password: ")
            if password != getpass.getpass("Confirm password: "):
                print("Passwords do not match.", file=sys.stderr)
                return 1
        problems = password_problems(password, email=email, name=args.name)
        if problems:
            print("Password rejected: " + " ".join(problems), file=sys.stderr)
            return 1
        user = User(email=email, mobile=normalize_mobile(args.mobile), password_hash=hash_password(password),
                    role=Role.ADMIN, full_name=args.name, preferred_language="en",
                    email_verified_at=utcnow(), terms_accepted_at=utcnow())
        db.add(user)
        db.flush()
        audit(db, "admin.provisioned", None, "user", user.id, details={"via": "cli"})
        db.commit()
        print(f"Administrator {email} created (id={user.id}).")
        return 0
    finally:
        db.close()


def send_reminders(_: argparse.Namespace) -> int:
    from app.services.reminders import run_reminders

    db = SessionLocal()
    try:
        print(f"Reminders created: {run_reminders(db)}")
        return 0
    finally:
        db.close()


def import_crops(args: argparse.Namespace) -> int:
    """Import reference crops from a JSON list. Every entry must carry a source_title."""
    with open(args.path, encoding="utf-8") as fh:
        entries = json.load(fh)
    db = SessionLocal()
    created = 0
    try:
        for raw in entries:
            varieties = raw.pop("varieties", [])
            data = CropRefIn.model_validate(raw)
            if db.query(Crop).filter(Crop.name == data.name).first():
                print(f"Skipping existing crop {data.name}")
                continue
            crop = Crop(**data.model_dump())
            db.add(crop)
            db.flush()
            for v in varieties:
                if not v.get("source_title"):
                    raise ValueError(f"Variety {v.get('name')} of {data.name} has no source_title")
                db.add(CropVariety(crop_id=crop.id, **v))
            created += 1
        db.commit()
        print(f"Imported {created} crops.")
        return 0
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-admin")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--mobile", required=True)
    p.set_defaults(func=create_admin)
    sub.add_parser("send-reminders").set_defaults(func=send_reminders)
    p = sub.add_parser("import-crops")
    p.add_argument("path")
    p.set_defaults(func=import_crops)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
