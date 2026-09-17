"""
Orchestrates the full pipeline:
    raw lead -> extraction -> scoring -> action -> monitoring log

Run directly to process the sample dataset:
    python -m src.pipeline
"""

import json
import os
import time
from pathlib import Path

from src.action import execute_action
from src.extraction import call_llm_extraction, mock_extraction
from src.schema import LeadInput, LeadResult
from src.scoring_logic import score_lead

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "sample_leads.json"
LOG_PATH = BASE_DIR / "logs" / "pipeline_log.jsonl"

USE_LIVE_LLM = bool(os.environ.get("ANTHROPIC_API_KEY"))


def process_lead(lead: LeadInput) -> LeadResult:
    start = time.perf_counter()

    extraction = call_llm_extraction(lead.notes_text) if USE_LIVE_LLM else mock_extraction(lead.notes_text)
    scoring = score_lead(lead, extraction)
    execute_action(lead, scoring)

    latency_ms = (time.perf_counter() - start) * 1000
    result = LeadResult(lead_id=lead.lead_id, input=lead, extraction=extraction, scoring=scoring, latency_ms=latency_ms)

    LOG_PATH.parent.mkdir(exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(result.to_json() + "\n")

    return result


def run_batch():
    with open(DATA_PATH) as f:
        raw_leads = json.load(f)

    backend = "LIVE (Claude API)" if USE_LIVE_LLM else "MOCK (offline, no API cost)"
    print(f"Scoring {len(raw_leads)} leads — extraction backend: {backend}\n")

    for r in raw_leads:
        lead = LeadInput(
            lead_id=r["lead_id"],
            company_name=r["company_name"],
            industry=r["industry"],
            company_size=r["company_size"],
            days_since_last_contact=r["days_since_last_contact"],
            notes_text=r["notes_text"],
        )
        process_lead(lead)

    print(f"\nDone. Full log written to {LOG_PATH}")


if __name__ == "__main__":
    run_batch()
