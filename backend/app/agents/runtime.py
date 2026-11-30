"""Per-run runtime context (database session factory + authenticated user id).

SQLAlchemy sessions are not serialisable and not thread-safe. LangGraph runs
parallel branches on worker threads, so the runtime never shares one session:
each node opens its own short-lived session with ``rt.session()``. Nodes receive
an opaque ``run_id`` through the LangGraph config and look the runtime up here.
Every node only reads data scoped to ``user_id``.
"""
from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy.orm import Session


@dataclass
class Runtime:
    user_id: int
    session_factory: Callable[[], Session]

    @contextmanager
    def session(self) -> Iterator[Session]:
        db = self.session_factory()
        try:
            yield db
        finally:
            db.close()


_REGISTRY: dict[str, Runtime] = {}
_LOCK = threading.Lock()


@contextmanager
def register(user_id: int, session_factory: Callable[[], Session]):
    run_id = uuid.uuid4().hex
    with _LOCK:
        _REGISTRY[run_id] = Runtime(user_id=user_id, session_factory=session_factory)
    try:
        yield run_id
    finally:
        with _LOCK:
            _REGISTRY.pop(run_id, None)


def get(config: dict | None, state: dict | None = None) -> Runtime:
    """Find the runtime for this graph run.

    The run id is carried in the graph state (``request.run_id``), which LangGraph
    always passes to nodes, with the node config as a fallback.
    """
    run_id = ((state or {}).get("request") or {}).get("run_id")
    if not run_id:
        run_id = ((config or {}).get("configurable") or {}).get("run_id")
    with _LOCK:
        rt = _REGISTRY.get(run_id) if run_id else None
    if rt is None:
        raise RuntimeError("Agent runtime context missing")
    return rt
