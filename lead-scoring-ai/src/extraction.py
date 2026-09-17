"""
Extraction stage: turns freeform lead notes into structured signals.

Same two-backend pattern as support-triage-ai:
  - call_llm_extraction(): real Claude API call, forced JSON output
  - mock_extraction(): keyword-based fallback, free and offline
"""

import json
import re

from src.schema import BudgetSignal, EngagementLevel, LeadExtraction

EXTRACTION_PROMPT = """You are a sales lead analyst. Given freeform notes about a \
lead (from calls, emails, or form fills), respond with ONLY a JSON object \
(no markdown, no preamble) matching this schema:

{{
  "engagement_level": "low" | "medium" | "high",
  "budget_signal": "none" | "mentioned" | "confirmed",
  "decision_maker": true | false,
  "urgency_signal": true | false,
  "summary": "one sentence summary",
  "confidence": 0.0 to 1.0
}}

Lead notes:
\"\"\"{notes_text}\"\"\"
"""


def call_llm_extraction(notes_text: str) -> LeadExtraction:
    """Real extraction via the Anthropic API. Requires ANTHROPIC_API_KEY."""
    import anthropic

    client = anthropic.Anthropic()
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=500,
        messages=[{"role": "user", "content": EXTRACTION_PROMPT.format(notes_text=notes_text)}],
    )
    raw = response.content[0].text.strip()
    raw = re.sub(r"^```json|```$", "", raw, flags=re.MULTILINE).strip()

    try:
        data = json.loads(raw)
        return LeadExtraction.from_dict(data)
    except (json.JSONDecodeError, ValueError, KeyError) as e:
        # Fail safe: zero-confidence, lowest signal — never overstate an unparseable lead
        return LeadExtraction(
            engagement_level=EngagementLevel.LOW,
            budget_signal=BudgetSignal.NONE,
            decision_maker=False,
            urgency_signal=False,
            summary=f"PARSE_ERROR: {e}",
            confidence=0.0,
        )


def mock_extraction(notes_text: str) -> LeadExtraction:
    """Offline keyword-based extraction. No API cost — good for pipeline testing."""
    text = notes_text.lower()

    if any(w in text for w in ["very interested", "ready to buy", "wants a demo", "loved the demo", "asked for pricing"]):
        engagement = EngagementLevel.HIGH
    elif any(w in text for w in ["interested", "open to", "asked a few questions", "follow up"]):
        engagement = EngagementLevel.MEDIUM
    else:
        engagement = EngagementLevel.LOW

    if any(w in text for w in ["approved budget", "budget confirmed", "has budget allocated"]):
        budget = BudgetSignal.CONFIRMED
    elif any(w in text for w in ["mentioned budget", "budget range", "exploring pricing"]):
        budget = BudgetSignal.MENTIONED
    else:
        budget = BudgetSignal.NONE

    decision_maker = any(w in text for w in ["ceo", "founder", "vp ", "director", "head of", "decision maker", "owner"])
    urgency = any(w in text for w in ["asap", "this quarter", "urgent", "needs it soon", "by next month"])

    return LeadExtraction(
        engagement_level=engagement,
        budget_signal=budget,
        decision_maker=decision_maker,
        urgency_signal=urgency,
        summary=notes_text[:80],
        confidence=0.75,
    )
