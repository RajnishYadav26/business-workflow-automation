"""
Scoring stage: deterministic, weighted, auditable — no LLM calls here.

Same architectural principle as business_logic.py in support-triage-ai:
the LLM only extracts signal; this module decides the score. Every point
awarded is traceable in score_breakdown, so "why did this lead score 72"
always has a concrete answer.

Chosen: explicit weighted rules over a trained classifier. Trade-off:
faster to build and fully auditable, at the cost of not adapting
automatically as conversion patterns shift — swap in a trained model
here later without touching extraction.py or pipeline.py.
"""

from src.schema import BudgetSignal, EngagementLevel, Industry, LeadExtraction, LeadInput, ScoringResult, Tier

# ---- Weights (documented and tunable in one place) ----

COMPANY_SIZE_POINTS = [
    (500, 25),   # 500+ employees
    (100, 18),   # 100-499
    (20, 10),    # 20-99
    (0, 5),      # <20
]

INDUSTRY_FIT_POINTS = {
    Industry.SAAS: 20,
    Industry.FINANCE: 20,
    Industry.ECOMMERCE: 12,
    Industry.HEALTHCARE: 12,
    Industry.EDUCATION: 5,
    Industry.OTHER: 5,
}

ENGAGEMENT_POINTS = {
    EngagementLevel.HIGH: 25,
    EngagementLevel.MEDIUM: 15,
    EngagementLevel.LOW: 5,
}

BUDGET_POINTS = {
    BudgetSignal.CONFIRMED: 20,
    BudgetSignal.MENTIONED: 10,
    BudgetSignal.NONE: 0,
}

DECISION_MAKER_BONUS = 10
URGENCY_BONUS = 5
STALE_CONTACT_PENALTY = 10
STALE_CONTACT_DAYS = 30

HOT_THRESHOLD = 70
WARM_THRESHOLD = 40


def _company_size_score(company_size: int) -> int:
    for threshold, points in COMPANY_SIZE_POINTS:
        if company_size >= threshold:
            return points
    return COMPANY_SIZE_POINTS[-1][1]


def score_lead(lead: LeadInput, extraction: LeadExtraction) -> ScoringResult:
    breakdown = {}

    breakdown["company_size"] = _company_size_score(lead.company_size)
    breakdown["industry_fit"] = INDUSTRY_FIT_POINTS[lead.industry]
    breakdown["engagement"] = ENGAGEMENT_POINTS[extraction.engagement_level]
    breakdown["budget_signal"] = BUDGET_POINTS[extraction.budget_signal]
    breakdown["decision_maker_bonus"] = DECISION_MAKER_BONUS if extraction.decision_maker else 0
    breakdown["urgency_bonus"] = URGENCY_BONUS if extraction.urgency_signal else 0

    stale = lead.days_since_last_contact > STALE_CONTACT_DAYS
    breakdown["stale_contact_penalty"] = -STALE_CONTACT_PENALTY if stale else 0

    raw_total = sum(breakdown.values())
    total = max(0, min(100, raw_total))  # clamp to [0, 100]

    if total >= HOT_THRESHOLD:
        tier = Tier.HOT
    elif total >= WARM_THRESHOLD:
        tier = Tier.WARM
    else:
        tier = Tier.COLD

    reason_parts = [f"{k}={v:+d}" for k, v in breakdown.items() if v != 0]
    reason = f"score={total} (" + ", ".join(reason_parts) + ")" if reason_parts else f"score={total} (no signals present)"

    return ScoringResult(score=total, tier=tier, score_breakdown=breakdown, score_reason=reason)
