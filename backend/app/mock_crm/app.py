"""SIMULATED CRM / ticketing API.

This is a stand-in for an external system (think a helpdesk or CRM vendor). It is a separate
FastAPI application with its own OpenAPI docs at /mock-crm/docs and its own storage table.
WorkflowPilot talks to it only through its HTTP contract.

Contract (v1):
  POST /api/v1/tasks           create a task. Requires header `Idempotency-Key`.
                               201 = created, 200 = existing task returned for a repeated key.
                               503 = simulated outage.
  GET  /api/v1/tasks           list tasks (newest first)
  GET  /api/v1/tasks/{id}      fetch one task
  GET  /api/v1/_simulate       current simulation settings   (demo control, not a real CRM API)
  PUT  /api/v1/_simulate       {"outage": true|false}         (demo control, not a real CRM API)
"""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field

from ..db import Database, dumps, loads, utcnow


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    customer_name: str = Field(min_length=1, max_length=120)
    customer_company: str | None = Field(default=None, max_length=160)
    customer_email: str | None = Field(default=None, max_length=200)
    category: str = Field(min_length=1, max_length=60)
    priority: Literal["low", "medium", "high", "critical"]
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    checklist: list[str] = Field(default_factory=list, max_length=20)
    external_ref: str | None = Field(default=None, max_length=100)


class Task(TaskCreate):
    id: str
    status: str
    created_at: str


class SimulationSettings(BaseModel):
    outage: bool = False


def _row_to_task(r) -> Task:
    return Task(
        id=r["id"],
        title=r["title"],
        description=r["description"],
        customer_name=r["customer_name"],
        customer_company=r["customer_company"],
        customer_email=r["customer_email"],
        category=r["category"],
        priority=r["priority"],
        due_date=r["due_date"],
        checklist=loads(r["checklist_json"], []),
        external_ref=r["external_ref"],
        status=r["status"],
        created_at=r["created_at"],
    )


def create_mock_crm_app(db: Database) -> FastAPI:
    app = FastAPI(
        title="Mock CRM / Ticketing API (SIMULATED)",
        version="1.0",
        description="A simulated external ticketing system used by the WorkflowPilot demo. "
        "Not a real integration.",
    )
    app.state.simulation = SimulationSettings()

    @app.post("/api/v1/tasks", response_model=Task, status_code=201)
    def create_task(
        body: TaskCreate,
        response: Response,
        idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=200),
    ) -> Task:
        if app.state.simulation.outage:
            raise HTTPException(503, "Mock CRM is in simulated outage mode")
        with db.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM crm_tasks WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
            if existing:
                response.status_code = 200  # idempotent replay: same task, nothing new created
                return _row_to_task(existing)
            n = conn.execute("SELECT COUNT(*) FROM crm_tasks").fetchone()[0]
            task_id = f"TCK-{5001 + n}"
            conn.execute(
                "INSERT INTO crm_tasks (id, idempotency_key, title, description, customer_name,"
                " customer_company, customer_email, category, priority, due_date, checklist_json,"
                " external_ref, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    task_id,
                    idempotency_key,
                    body.title,
                    body.description,
                    body.customer_name,
                    body.customer_company,
                    body.customer_email,
                    body.category,
                    body.priority,
                    body.due_date,
                    dumps(body.checklist),
                    body.external_ref,
                    "open",
                    utcnow(),
                ),
            )
            row = conn.execute("SELECT * FROM crm_tasks WHERE id = ?", (task_id,)).fetchone()
        return _row_to_task(row)

    @app.get("/api/v1/tasks", response_model=list[Task])
    def list_tasks() -> list[Task]:
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM crm_tasks ORDER BY created_at DESC, id DESC").fetchall()
        return [_row_to_task(r) for r in rows]

    @app.get("/api/v1/tasks/{task_id}", response_model=Task)
    def get_task(task_id: str) -> Task:
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM crm_tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Task not found")
        return _row_to_task(row)

    @app.get("/api/v1/_simulate", response_model=SimulationSettings)
    def get_simulation() -> SimulationSettings:
        return app.state.simulation

    @app.put("/api/v1/_simulate", response_model=SimulationSettings)
    def set_simulation(body: SimulationSettings) -> SimulationSettings:
        app.state.simulation = body
        return body

    return app
