# Support Triage AI — Case Study

## Problem statement & user context

Support teams triage every inbound ticket manually: read it, decide what
it's about, decide how urgent it is, and route it to the right team.
At any real volume this is slow, inconsistent between agents, and the
first thing to fall behind during a spike.

**User**: a support team lead who wants tickets routed correctly and
consistently, without adding headcount.

**Target**: replace manual first-pass triage with an automated pipeline
that classifies, prioritizes, and routes tickets — while staying safe
enough that a wrong call never silently ships. A wrong triage call has
a real cost (an angry customer, a missed SLA), so "mostly right" isn't
good enough on its own; the system also has to know when to hand off
to a human instead of guessing.

## Architecture decisions

```
Raw Ticket (text)
    -> Extraction     LLM call -> structured {intent, urgency, entities, confidence}
    -> Business Logic deterministic rules -> {team, priority, sla_hours}
    -> Action          route ticket (webhook / CRM / mock)
    -> Monitoring      log every stage to pipeline_log.jsonl
```

**The core decision: the LLM only extracts, it never decides.** Intent
and urgency come from a single LLM call, but *what happens next* —
which team, what priority, what SLA — is plain deterministic Python in
`business_logic.py`. This means:

- Every routing decision can be explained by pointing at a specific
  `if` statement, not "the model decided."
- The routing layer is fully unit-testable without touching the API —
  see below.
- Swapping the extraction backend (a different LLM, a fine-tuned
  classifier) later doesn't touch routing logic at all.

## Trade-offs consciously considered

| Decision | Chosen | Alternative | Why |
|---|---|---|---|
| Extraction method | Single LLM call, forced JSON | Fine-tuned classifier | Faster to iterate, no training data pipeline needed; accepted higher per-ticket cost as the trade-off |
| Confidence handling | Hard threshold (0.6) routes to human review | Always auto-route, review after the fact | Fail-safe over fail-open — a wrong route that already fired is harder to undo than a short human-review delay |
| Development/eval backend | Offline keyword-based mock, live API optional | Always call the real API | Lets the whole pipeline and eval suite run for $0, unblocking development before spending API budget |
| Testing strategy | Unit tests only on `business_logic.py` and `schema.py`, not on LLM output | Mock the LLM and test the whole pipeline | The deterministic layer is where correctness actually needs to be guaranteed; LLM output is evaluated separately, with different tools (F1/confusion matrix, not assertions) |

## Evaluation method

Two separate evaluation strategies, because extraction and routing are
different kinds of correctness claims:

- **Extraction (probabilistic)** — `eval/evaluate.py` runs the labeled
  20-ticket set and reports per-category precision, recall, and F1,
  plus a full confusion matrix. **Macro F1: 0.85** on the offline mock
  backend. Reporting per-category numbers instead of overall accuracy
  is what surfaced the T012 failure below — accuracy alone would have
  hidden it inside a respectable-looking aggregate.
- **Routing (deterministic)** — `tests/` has 26 unit tests covering
  every branch of `business_logic.py`: standard routing per intent,
  the confidence fail-safe at and around the threshold, the
  critical-billing escalation override, and the account-access
  priority bump. All 26 pass, and they run in milliseconds with zero
  API calls — this is the concrete evidence behind the "testable
  without API calls" architecture claim, not just a description of it.

## Failure cases identified

**T012** — "The dashboard is completely down for our whole team,
nothing loads, this is critical." The mock extractor classified this
as `general_inquiry` instead of `technical_bug`. Root cause: the
keyword rule treats "down" as an *urgency* signal only, not an
*intent* signal, so a ticket that only says "down" without a more
explicit bug word ("crash," "error," "broken") falls through to the
default category. This is a genuinely representative failure mode —
short, urgent-sounding tickets under-specify what's actually wrong —
and it's the kind of gap a keyword-based fallback will always have
that an LLM-based extractor is less likely to.

Two other classes of failure are handled structurally rather than
discovered empirically:
- **Low-confidence extraction** → routed to `human_review_queue`
  rather than guessed at (tested directly in `TestConfidenceFailSafe`).
- **Malformed LLM JSON** → `call_llm_extraction` catches the parse
  error and returns a zero-confidence `general_inquiry` result, which
  the confidence fail-safe then routes to human review — a parsing bug
  degrades to "ask a human" instead of crashing or misrouting silently.

## Latency & cost constraints handled

- Mock backend: sub-millisecond per ticket (observed ~0.08–0.15ms),
  since there's no network call — this is what makes offline
  development and the 26-test suite fast enough to run on every save.
- Live backend: bounded by a single LLM call per ticket; cost and
  latency scale linearly with ticket volume, and the confidence
  threshold is a lever for trading accuracy against cost if you wanted
  to route low-confidence tickets to a cheaper/faster model on retry
  instead of straight to human review.
- The pipeline never blocks the whole batch on a single failure — a
  parse error resolves to a fail-safe result and processing continues.

## Measurable business/user impact

The Phase 8 dashboard turns auto-routed volume into a business number
directly: *auto-routed count × ~3 minutes of manual triage time saved
per ticket × an editable hourly rate*. On the 20-ticket sample run, 20
of 20 tickets were auto-routed (0 sent to human review), which at a
$35/hr assumption works out to about 1 hour of manual triage time
avoided for that batch — the dashboard recalculates this live as the
hourly-rate input changes, so the number is always tied to a stated
assumption rather than presented as a fixed fact.

## How this maps to the six things a portfolio project should prove

| Criterion | Evidence in this project |
|---|---|
| **Reliability** | Confidence fail-safe + malformed-JSON handling, both under test |
| **System Design** | LLM-extraction/deterministic-logic separation; documented trade-off table above |
| **Product Sense** | Fail-safe-over-fail-open design choice, reasoned from user cost of a wrong route |
| **Business Value** | Dashboard's live $-saved estimate, tied to an explicit, adjustable assumption |
| **Technical Depth** | 26 passing unit tests, per-category F1/confusion matrix, not just an accuracy number |
| **Ownership** | Full loop built and run end to end: pipeline → eval → tests → dashboard, in this repo |
