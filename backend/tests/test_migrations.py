"""Alembic migrations apply cleanly to an empty database and match the models."""
from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

pytest.importorskip("alembic")
pytest.importorskip("sqlalchemy")


def test_upgrade_head_and_no_drift(monkeypatch):
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from sqlalchemy import create_engine, inspect

    from app.core.config import get_settings
    from app.core.database import Base
    import app.models  # noqa: F401

    db_path = Path(tempfile.mkdtemp()) / "migr.db"
    url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setattr(get_settings(), "DATABASE_URL", url)
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    tables = set(inspect(engine).get_table_names())
    for t in ("users", "farms", "crop_cycles", "marketplace_orders", "agent_executions", "audit_logs"):
        assert t in tables
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
        assert diff == [], f"Models and migrations differ: {diff}"
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM users").scalar() == 0
    command.downgrade(cfg, "base")
