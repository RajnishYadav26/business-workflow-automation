# Lead Scoring AI — Case Study

## Problem statement & user context

Sales teams get more inbound leads than they can call in order of
actual likelihood to close. Reps default to first-in-first-out or gut
feel, which means high-intent leads sit in a queue behind low-intent
ones, and follow-up speed — the single biggest lever in whether a lead
converts — ends up driven by arrival order, not opportunity quality.

**User**: a sales rep or SDR who wants to know, at a glance, which
leads in their queue are worth calling first.

**Target**: replace manual triage with a system that scores every
inbound lead by conversion likelihood, using both the structured CRM
fields already on hand (company size, industry) and the freeform notes
a rep or form fill leaves behind — the second half of that data is
usually read once and never used again.

## Architecture decisions

```
Raw Lead (structured fields + freeform notes)
    -> Extraction      LLM call -> structured {engagement, budget_signal, decision_maker, urgency, confidence}
    -> Scoring Logic    deterministic weighted rules -> {score 0-100, tier, breakdown}
    -> Action            push HOT to sales queue / WARM to nurture / log COLD
    -> Monitoring         log every stage to pipeline_log.jsonl
```

Same core principle as Support Triage, applied to a different problem
shape: **the LLM only extracts, it never scores.** Engagement level,
budget signal, decision-maker presence, and urgency come from a single
LLM call parsing freeform notes; the score itself is deterministic
Python in `scoring_logic.py`. Every point in a lead's final score is
traceable in `score_breakdown` — "why did this lead score 72" always
has a specific, itemized answer, not a black-box number.

## Trade-offs consciously considered

| Decision | Chosen | Alternative | Why |
|---|---|---|---|
| Scoring method | Explicit weighted rules, points per signal | Trained classifier (logistic regression / gradient boosting) | Fully auditable and fast to build with no training pipeline; accepted that it won't adapt automatically as real conversion patterns shift — swap `scoring_logic.py` for a trained model later without touching extraction or the pipeline |
| Evaluation approach | Ranking metrics (precision@k, rank AUC) | Classification metrics (accuracy, F1) | This is a ranking problem — the question is "are the top-ranked leads the right ones," not "is each individual label correct." Using F1 here would have been the wrong tool answering the wrong question |
| Stale-contact handling | Flat 10-point penalty past 30 days | Time-decay function | Simpler to reason about and defend in an interview; a decay curve is a natural v2 improvement, noted as a known simplification rather than hidden |
| Confidence field | Extraction returns a confidence score, unused in the current scoring formula | Fold confidence into the score directly | Kept the scoring formula's inputs limited to signal that's meant to reflect the lead, not the extractor's certainty about that signal — a deliberate scope decision, worth being able to explain if asked why confidence doesn't appear in `score_breakdown` |

## Evaluation method

Ranking problems need ranking-appropriate metrics, not classification
ones — `eval/evaluate.py` reports:

- **Precision@k** — of the top-k scored leads, how many actually
  converted? **Precision@3 = 1.00, Precision@5 = 1.00, Precision@10 =
  0.90** on the 18-lead labeled set.
- **Rank AUC** — the probability a random converted lead outscores a
  random non-converted lead, computed via the Mann-Whitney U statistic
  (no ML library needed, just pairwise comparison). **0.96.**
- **Calibration check** — average score for converted vs non-converted
  leads: **80.6 vs 23.2**, a 57-point gap, showing real separation
  rather than a score that happens to rank correctly but is otherwise
  uninformative.

## Failure case identified

**L012** — MegaFinance Partners. Notes: *"The team went quiet during
procurement — last we heard they were building an internal business
case with their CFO."* This lead converted, but scored only **33
(cold)** — 13th out of 18 in the final ranking.

Root cause: the mock extractor's keyword rules for engagement and
budget signal only match direct language ("very interested," "budget
confirmed"). This lead's notes describe a real, strong buying signal —
active internal advocacy with a named stakeholder — but phrase it
indirectly. Combined with a 35-day gap since last contact (triggering
the stale-contact penalty), the lead was scored as if it had gone
cold, when it had actually moved forward internally.

This is the strongest evidence in the project for *why* the
architecture uses an LLM at the extraction step instead of pure
keyword matching: this exact kind of indirect signal is what an
LLM-based extractor is positioned to catch and a keyword list
structurally cannot.

## Latency & cost constraints handled

- Mock backend: sub-millisecond per lead (observed ~0.01–0.11ms),
  making the 18-test suite and full sample run effectively free to run
  on every change.
- Live backend: one LLM call per lead: cost and latency scale linearly
  with lead volume, same structural trade-off as Support Triage.
- Score is always clamped to [0, 100] regardless of how many bonuses
  stack (tested directly in `TestScoreClampingAndTiers`), so a lead
  with every positive signal present can't silently produce an
  out-of-range or nonsensical score.

## Measurable business/user impact

Precision@5 = 1.00 translates directly into a rep-facing claim: *"the
top 5 leads this system surfaces are the 5 you should call first, and
in this test set, all 5 converted."* That's a stronger, more concrete
business statement than an aggregate accuracy number, because it
answers the actual question a rep has — not "is the model right on
average" but "can I trust the top of this list."

The `score_breakdown` field also gives a rep-facing explanation for
free: a rep looking at a HOT lead can see it's hot because of
`engagement=+25, budget_signal=+20, decision_maker_bonus=+10` — turning
the score into something a human can sanity-check and act on, not just
trust blindly.

## How this maps to the six things a portfolio project should prove

| Criterion | Evidence in this project |
|---|---|
| **Reliability** | Score clamping tested at both extremes; extraction fail-safe returns zero-signal on parse errors |
| **System Design** | LLM-extraction/deterministic-scoring separation; documented trade-off table above |
| **Product Sense** | Chose ranking metrics because this is a ranking problem, not a labeling problem — matching the eval to the actual user question ("who do I call first") |
| **Business Value** | Precision@5 = 1.00 is a direct, defensible claim about call-list quality |
| **Technical Depth** | Rank AUC computed from first principles (Mann-Whitney U, no library), 18 passing unit tests, auditable score_breakdown |
| **Ownership** | Full loop built and run end to end: pipeline → eval → tests → dashboard, same rigor as Support Triage |

## Relationship to Support Triage

Deliberately built to demonstrate range, not repetition. Both projects
share the same architectural spine (LLM extracts, code decides), but:

- Support Triage is a **classification** problem, evaluated with
  F1/confusion matrix; Lead Scoring is a **ranking** problem, evaluated
  with precision@k/AUC.
- Support Triage's business logic makes a **routing decision**
  (which team); Lead Scoring's makes a **quantitative judgment** (how
  good is this lead), which is a meaningfully different kind of logic
  to design, test, and explain.
- Both surfaced a real failure case rooted in the same underlying
  limitation — keyword-based mock extraction missing indirect language
  (T012's "down" vs. L012's "building an internal business case") —
  which is itself a useful pattern to name in an interview: the same
  root cause showing up in two different systems is stronger evidence
  than either failure alone.
