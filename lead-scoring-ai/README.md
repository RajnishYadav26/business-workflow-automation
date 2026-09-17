# Lead Scoring AI

Ranks inbound sales leads by conversion likelihood, combining structured
CRM fields with LLM-extracted signal from freeform sales notes.

Second project in the Business Workflow Automation series, alongside
`support-triage-ai`. Deliberately a different kind of problem: **ranking**,
not classification — so the scoring logic and evaluation tools are
different from Support Triage on purpose.

## Architecture

```
Raw Lead (structured fields + freeform notes)
    -> Extraction      LLM call -> structured {engagement, budget_signal, decision_maker, urgency, confidence}
    -> Scoring Logic    deterministic weighted rules -> {score 0-100, tier, breakdown}
    -> Action            push HOT leads to sales queue / WARM to nurture / log COLD
    -> Monitoring        log every stage to logs/pipeline_log.jsonl
```

## Design decisions

- **Weighted, auditable scoring rules instead of a trained classifier.**
  Every point in a lead's score is traceable to a specific signal
  (`score_breakdown` on every result) — faster to build and fully
  explainable, at the cost of not adapting automatically as real
  conversion patterns shift. Swap `scoring_logic.py` for a trained
  model later without touching extraction or the pipeline.
- **Same extraction/logic separation as Support Triage.** The LLM only
  extracts signal from freeform notes; the score itself is deterministic
  Python, fully unit-testable with zero API calls.
- **Different evaluation tools on purpose.** This is a ranking problem,
  so accuracy/F1 don't apply. `eval/evaluate.py` reports precision@k
  (are the top-ranked leads actually the ones that convert?) and a
  rank-based AUC, plus a calibration check comparing average scores for
  converted vs non-converted leads.

## Project structure

```
lead-scoring-ai/
  src/
    schema.py          Data contracts (dataclasses)
    extraction.py        LLM extraction of freeform notes (+ offline mock)
    scoring_logic.py      Deterministic weighted scoring engine
    action.py               Executes on the score (mock CRM push)
    pipeline.py               Orchestrates all 4 stages + logging
  data/
    sample_leads.json    18 labeled synthetic leads (with true conversion outcome)
  eval/
    evaluate.py            Precision@k, rank AUC, score calibration
  tests/
    test_scoring_logic.py   18 unit tests on the scoring engine, zero API calls
  logs/
    pipeline_log.jsonl    Output from an actual run
```

## Setup

```bash
pip install -r requirements.txt   # only needed for the live LLM path
export ANTHROPIC_API_KEY=your_key_here   # optional — falls back to mock extraction if unset
```

## Run

```bash
python -m src.pipeline      # score the sample leads
python -m eval.evaluate      # precision@k, AUC, calibration
python -m unittest discover -s tests -v   # 18 unit tests
```

## Results from the last verified run (mock backend)

- **Precision@5: 1.00** — the top 5 scored leads all converted
- **Precision@10: 0.90**
- **Rank AUC: 0.96**
- Average score, converted leads: **80.6** vs non-converted: **23.2**

## Documented failure case: L012

MegaFinance Partners scored **33 (cold)** despite actually converting.
Root cause: the mock extractor's keyword rules for budget signal and
engagement don't catch indirect language — the notes say the team was
*"building an internal business case with their CFO,"* which is a real
buying signal a human would recognize, but doesn't match any of the
literal phrases the keyword extractor looks for (e.g. "budget confirmed,"
"very interested"). Combined with a 35-day gap since last contact
(triggering the stale-contact penalty), the lead was scored as cold.

This is a representative gap for keyword-based extraction specifically —
it's exactly the kind of nuance an LLM-based extractor is better
positioned to catch than a rule list, which is the whole argument for
using an LLM at the extraction step in the first place.
