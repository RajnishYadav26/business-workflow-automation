# Support Triage AI

An AI-powered system that classifies incoming support tickets, applies business
rules, and routes them to the correct team automatically.

## Architecture

```
Raw Ticket (text)
    -> [Extraction]      LLM call -> structured {intent, urgency, entities, confidence}
    -> [Business Logic]  deterministic rules -> {team, priority, sla_hours}
    -> [Action]          route ticket (webhook / CRM / mock)
    -> [Monitoring]      log every stage to logs/pipeline_log.jsonl
```

## Design decisions (for your portfolio writeup)

- **Single LLM call with forced JSON output**, not a fine-tuned classifier.
  Faster to iterate and label-cheap, at the cost of per-ticket API spend.
  Documented trade-off — swap `extraction.py`'s backend for a fine-tuned
  model later without touching the rest of the pipeline.
- **Business logic is separate from the LLM call.** The LLM only extracts;
  it never decides routing. This keeps routing decisions deterministic,
  auditable, and testable without hitting the API.
- **Low-confidence tickets always go to human review.** The system is
  designed to fail safe, not silently misroute.

## Project structure

```
support-triage-ai/
  src/
    schema.py          Pydantic models: the data contract between stages
    extraction.py       LLM extraction step (with offline mock fallback)
    business_logic.py   Deterministic routing rules
    action.py            Executes the routing decision (mock or real webhook)
    pipeline.py          Orchestrates the 4 stages + logging
  data/
    sample_tickets.json  20 labeled synthetic tickets for testing/eval
  eval/
    evaluate.py           Precision/recall/confusion matrix on labeled data
  logs/
    pipeline_log.jsonl    Every ticket processed, for the monitoring dashboard
```

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=your_key_here   # optional — falls back to mock extraction if unset
```

## Run the pipeline on sample data

```bash
python -m src.pipeline
```

## Run evaluation

```bash
python -m eval.evaluate
```

## Next steps (Phase 8 from the roadmap)

Build a small dashboard (React/Tailwind or Streamlit) reading from
`logs/pipeline_log.jsonl` to show: live ticket feed, accuracy trend,
cost per ticket, and the business-impact line
("Auto-routes X tickets/day -> saves Y minutes -> $Z/month").
