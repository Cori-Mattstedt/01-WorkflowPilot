"""R2 regression (post-fix audit 2026-12-01): reset must not erase work that starts concurrently.

The original reset read the busy state, then deleted in a *separate* step. An extraction could
claim a request (new -> extracting) in between and be wiped by the reset. These tests pause the
reset exactly between its busy check and its first DELETE, start a real extraction from another
thread at that moment, and check that the extraction's work survives.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from pathlib import Path
from typing import Any, Iterator

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app
from tests.conftest import FakeLLM, valid_json

RID = "REQ-1001"


class _PausingConnection:
    """Delegates to a real sqlite3 connection; runs `on_first_delete` before the first DELETE."""

    def __init__(self, conn: Any, on_first_delete) -> None:  # noqa: ANN001
        self._conn = conn
        self._on_first_delete = on_first_delete
        self._fired = False

    def execute(self, sql: str, *args: Any):  # noqa: ANN201
        if not self._fired and sql.lstrip().upper().startswith("DELETE"):
            self._fired = True
            self._on_first_delete()
        return self._conn.execute(sql, *args)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)


def _make(tmp_path: Path) -> TestClient:
    llm = FakeLLM([valid_json()])
    return TestClient(create_app(Settings(db_path=tmp_path / "race.db"), llm=llm))


def _status(client: TestClient, rid: str = RID) -> str:
    return client.get(f"/api/requests/{rid}").json()["status"]


def _pause_reset_before_delete(workflow, on_pause) -> None:  # noqa: ANN001
    """Make only the *next* `db.connect()` (the reset's) pause before its first DELETE."""
    real_connect = workflow.db.connect
    used = {"done": False}

    @contextlib.contextmanager
    def connect() -> Iterator[Any]:
        if used["done"]:
            with real_connect() as conn:
                yield conn
            return
        used["done"] = True
        with real_connect() as conn:
            yield _PausingConnection(conn, on_pause)

    workflow.db.connect = connect  # instance attribute; other Database objects are untouched


def test_extraction_started_during_reset_is_not_erased(tmp_path):
    client = _make(tmp_path)
    wf = client.app.state.workflow
    assert _status(client) == "new"

    outcome: dict[str, Any] = {}

    def extract_in_other_request() -> None:
        # A second, overlapping API request in the same backend process.
        try:
            outcome["status"] = asyncio.run(wf.extract(RID)).status
        except Exception as exc:  # noqa: BLE001
            outcome["error"] = exc

    worker = threading.Thread(target=extract_in_other_request)

    def on_pause() -> None:
        # Reset has passed its busy check and is about to delete. Start new work now and give it
        # ample time to run. Before the fix it claimed and finished here, then reset wiped it;
        # with the fix its claim waits for the reset's write lock.
        worker.start()
        worker.join(timeout=1.0)

    _pause_reset_before_delete(wf, on_pause)
    assert wf.reset_demo() == 18
    worker.join(timeout=15)
    assert not worker.is_alive()
    assert "error" not in outcome, outcome.get("error")

    # The work that started during the reset is intact, not reset back to 'new'.
    assert outcome["status"] == "needs_review"
    detail = client.get(f"/api/requests/{RID}").json()
    assert detail["status"] == "needs_review"
    assert detail["extraction"] is not None and detail["extraction"]["valid"] is True
    events = [e["event_type"] for e in client.get("/api/audit", params={"request_id": RID}).json()]
    assert events == ["extraction.succeeded", "extraction.started"]
    # ...and the reset itself completed: its audit event comes before the extraction's.
    all_events = [e["event_type"] for e in client.get("/api/audit").json()]
    assert all_events.index("demo.reset") > all_events.index("extraction.started")


def test_reset_still_refuses_when_work_was_claimed_first(tmp_path):
    """Work claimed before the reset starts is still protected (409) and left untouched."""
    client = _make(tmp_path)
    with client.app.state.workflow.db.connect() as conn:
        conn.execute("UPDATE requests SET status = 'extracting' WHERE id = ?", (RID,))
    r = client.post("/api/demo/reset")
    assert r.status_code == 409 and RID in r.json()["detail"]
    assert _status(client) == "extracting"


def test_reset_holds_the_write_lock_from_busy_check_to_commit(tmp_path):
    """While reset is between its check and its deletes, no other writer can claim work."""
    import sqlite3

    client = _make(tmp_path)
    wf = client.app.state.workflow
    seen: dict[str, Any] = {}

    def on_pause() -> None:
        other = sqlite3.connect(Database(tmp_path / "race.db").path, timeout=0.2)
        try:
            other.execute("UPDATE requests SET status = 'extracting' WHERE id = ? AND status = 'new'", (RID,))
            other.commit()
            seen["claimed"] = True
        except sqlite3.OperationalError as exc:
            seen["locked"] = str(exc)
        finally:
            other.close()

    _pause_reset_before_delete(wf, on_pause)
    wf.reset_demo()
    assert "locked" in seen.get("locked", ""), seen
    assert _status(client) == "new"
