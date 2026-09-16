"""
Orchestrates the full pipeline:
    raw text -> extraction -> business logic -> action -> monitoring log

Run directly to process the sample dataset:
    python -m src.pipeline
"""

import json
import os
import time
from pathlib import Path

from src.action import execute_action
from src.business_logic import route_ticket
from src.extraction import call_llm_extraction, mock_extraction
from src.schema import TicketResult

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "sample_tickets.json"
LOG_PATH = BASE_DIR / "logs" / "pipeline_log.jsonl"

USE_LIVE_LLM = bool(os.environ.get("ANTHROPIC_API_KEY"))


def process_ticket(ticket_id: str, raw_text: str) -> TicketResult:
    start = time.perf_counter()

    extraction = call_llm_extraction(raw_text) if USE_LIVE_LLM else mock_extraction(raw_text)
    routing = route_ticket(extraction)
    execute_action(ticket_id, extraction, routing)

    latency_ms = (time.perf_counter() - start) * 1000
    result = TicketResult(
        ticket_id=ticket_id,
        raw_text=raw_text,
        extraction=extraction,
        routing=routing,
        latency_ms=latency_ms,
    )

    LOG_PATH.parent.mkdir(exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(result.to_json() + "\n")

    return result


def run_batch():
    with open(DATA_PATH) as f:
        tickets = json.load(f)

    backend = "LIVE (Claude API)" if USE_LIVE_LLM else "MOCK (offline, no API cost)"
    print(f"Running {len(tickets)} tickets through pipeline — extraction backend: {backend}\n")

    for t in tickets:
        process_ticket(t["ticket_id"], t["text"])

    print(f"\nDone. Full log written to {LOG_PATH}")


if __name__ == "__main__":
    run_batch()
