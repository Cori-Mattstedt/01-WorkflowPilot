"""Private subprocess for the portfolio demonstration (frontend/scripts/demo.mjs).

Starts the REAL WorkflowPilot application on a reserved loopback port with a NEW SQLite
database, and serves the production build of the dashboard from the same origin.

Safety:
- The database must be a new file under <repo>/artifacts/demo/; existing databases are never
  opened, so the owner's backend/data/workflowpilot.db cannot be touched.
- It binds its own socket before announcing the URL, so it never attaches to a running app.
- AI extraction is the normal OllamaClient (real local inference); nothing is mocked here.
- The CRM is the normal in-process mock CRM (simulated, as everywhere in WorkflowPilot).
"""

from __future__ import annotations

import argparse
import socket
import sys
from dataclasses import replace
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--database", required=True)
args = parser.parse_args()

database = Path(args.database).resolve()
demo_root = (ROOT / "artifacts" / "demo").resolve()
if not database.is_relative_to(demo_root) or database.exists():
    parser.error("The demo requires a NEW database under artifacts/demo/; existing databases are never reused")
dist = ROOT / "frontend" / "dist"
if not (dist / "index.html").is_file():
    parser.error("frontend/dist is missing; run the frontend build first")

import uvicorn  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

with socket.socket() as listener:
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    settings = replace(Settings.from_env(), db_path=database, cors_origins=(url,))
    app = create_app(settings)
    # Same-origin dashboard: /api and /mock-crm are matched first, everything else is the build.
    app.mount("/", StaticFiles(directory=dist, html=True), name="dashboard")
    print(f"WORKFLOWPILOT_DEMO_URL={url}", flush=True)
    print(f"WORKFLOWPILOT_DEMO_MODEL={settings.ollama_model}", flush=True)
    print(f"WORKFLOWPILOT_DEMO_OLLAMA={settings.ollama_base_url}", flush=True)
    uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False)).run(sockets=[listener])
