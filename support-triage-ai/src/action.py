"""
Action stage: executes the routing decision.

Swap execute_action()'s body for a real Zendesk/Slack/CRM API call when
you're ready to wire this to a live system. Keeping it isolated here means
that swap doesn't touch extraction, business_logic, or pipeline.py.
"""

from src.schema import RoutingDecision, TicketExtraction


def execute_action(ticket_id: str, extraction: TicketExtraction, routing: RoutingDecision) -> None:
    if routing.needs_human_review:
        print(f"[{ticket_id}] -> HUMAN REVIEW QUEUE  (reason: {routing.route_reason})")
    else:
        print(
            f"[{ticket_id}] -> routed to {routing.team}  "
            f"(priority={routing.priority.value}, sla={routing.sla_hours}h)  "
            f"[{routing.route_reason}]"
        )

    # Real integration example (commented out):
    #
    # import requests
    # requests.post(
    #     "https://hooks.slack.com/services/YOUR/WEBHOOK/URL",
    #     json={"text": f"New ticket routed to {routing.team}: {extraction.summary}"},
    # )
