"""
Action stage: executes on the scoring decision.

Same isolation principle as action.py in support-triage-ai — swap the
body for a real CRM/Slack call later without touching anything upstream.
"""

from src.schema import LeadInput, ScoringResult, Tier


def execute_action(lead: LeadInput, scoring: ScoringResult) -> None:
    if scoring.tier == Tier.HOT:
        print(f"[{lead.lead_id}] {lead.company_name} -> HOT ({scoring.score}) — push to sales queue now")
    elif scoring.tier == Tier.WARM:
        print(f"[{lead.lead_id}] {lead.company_name} -> WARM ({scoring.score}) — add to nurture sequence")
    else:
        print(f"[{lead.lead_id}] {lead.company_name} -> COLD ({scoring.score}) — no action")

    # Real integration example (commented out):
    #
    # import requests
    # requests.patch(
    #     f"https://api.yourcrm.com/leads/{lead.lead_id}",
    #     json={"score": scoring.score, "tier": scoring.tier.value},
    # )
