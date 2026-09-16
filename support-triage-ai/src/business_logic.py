"""
Business logic stage: deterministic rules, no LLM calls here.

This is the layer that turns "an LLM wrapper" into "a system." The LLM
only extracts signal (intent/urgency/confidence); this module decides
what actually happens, and every decision is auditable and unit-testable
without touching the API.
"""

from src.schema import Intent, RoutingDecision, TicketExtraction, Urgency

CONFIDENCE_THRESHOLD = 0.6

TEAM_MAP = {
    Intent.BILLING: "billing_team",
    Intent.TECHNICAL_BUG: "engineering_support",
    Intent.FEATURE_REQUEST: "product_team",
    Intent.ACCOUNT_ACCESS: "account_security",
    Intent.GENERAL_INQUIRY: "general_support",
}

SLA_HOURS = {
    Urgency.CRITICAL: 1,
    Urgency.HIGH: 4,
    Urgency.MEDIUM: 24,
    Urgency.LOW: 72,
}


def route_ticket(extraction: TicketExtraction) -> RoutingDecision:
    # Fail-safe rule: never auto-route a low-confidence classification.
    if extraction.confidence < CONFIDENCE_THRESHOLD:
        return RoutingDecision(
            team="human_review_queue",
            priority=extraction.urgency,
            sla_hours=SLA_HOURS[extraction.urgency],
            route_reason=f"confidence {extraction.confidence:.2f} below threshold {CONFIDENCE_THRESHOLD}",
            needs_human_review=True,
        )

    # Escalation override: critical billing issues (e.g. double charges,
    # failed refunds) skip the normal queue and go straight to escalation.
    if extraction.urgency == Urgency.CRITICAL and extraction.intent == Intent.BILLING:
        return RoutingDecision(
            team="billing_escalation",
            priority=Urgency.CRITICAL,
            sla_hours=1,
            route_reason="critical billing issue — escalation override",
            needs_human_review=False,
        )

    # Account access issues are always treated as at-least-high priority —
    # a locked-out user is a business risk even if the model rated it low.
    priority = extraction.urgency
    if extraction.intent == Intent.ACCOUNT_ACCESS and priority in (Urgency.LOW, Urgency.MEDIUM):
        priority = Urgency.HIGH

    return RoutingDecision(
        team=TEAM_MAP[extraction.intent],
        priority=priority,
        sla_hours=SLA_HOURS[priority],
        route_reason=f"standard routing for intent={extraction.intent.value}",
        needs_human_review=False,
    )
