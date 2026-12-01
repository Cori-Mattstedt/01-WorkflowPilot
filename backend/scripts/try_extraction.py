"""Run REAL Ollama extraction over the sample requests and print a compact table.

Usage (from backend/):  .venv\\Scripts\\python scripts\\try_extraction.py [REQ-1001 REQ-1002 ...]
Uses OLLAMA_BASE_URL / OLLAMA_MODEL from the environment. Does not touch the app database.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402
from app.sample_data import SAMPLE_REQUESTS  # noqa: E402
from app.schemas import suggest_due_date  # noqa: E402
from app.services.extraction import run_extraction  # noqa: E402
from app.services.llm import OllamaClient  # noqa: E402


async def main(ids: list[str]) -> None:
    s = Settings.from_env()
    llm = OllamaClient(s.ollama_base_url, s.ollama_model, s.ollama_timeout_seconds)
    rows = [r for r in SAMPLE_REQUESTS if not ids or r["id"] in ids]
    valid = 0
    for r in rows:
        o = await run_extraction(llm, r)
        valid += o.valid
        if o.data:
            d = o.data
            dates = "; ".join(f"{k.label}={k.date}[{k.kind}]" for k in d.key_dates) or "-"
            print(f"{r['id']} OK  try={o.attempts} {o.duration_ms:>5}ms | {d.customer_name} / {d.customer_company} | "
                  f"{d.request_type}/{d.urgency} conf={d.confidence:.2f} | dates: {dates} | due: {suggest_due_date(d.key_dates)}")
        else:
            print(f"{r['id']} FAIL try={o.attempts} {o.errors}")
    print(f"\n{valid}/{len(rows)} valid with {llm.engine_name}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
