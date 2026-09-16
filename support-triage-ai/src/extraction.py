"""
Extraction stage: turns raw ticket text into structured data.

Two backends:
  - call_llm_extraction(): real Claude API call, forced JSON output
  - mock_extraction(): keyword-based fallback so you can test the full
    pipeline offline, for free, before spending API budget

The pipeline picks a backend automatically based on whether
ANTHROPIC_API_KEY is set (see pipeline.py).
"""

import json
import os
import re

from src.schema import Intent, TicketExtraction, Urgency

EXTRACTION_PROMPT = """You are a support ticket classifier. Given a ticket, \
respond with ONLY a JSON object (no markdown, no preamble) matching this schema:

{{
  "intent": "billing" | "technical_bug" | "feature_request" | "account_access" | "general_inquiry",
  "urgency": "low" | "medium" | "high" | "critical",
  "entities": ["list", "of", "key", "nouns"],
  "summary": "one sentence summary",
  "confidence": 0.0 to 1.0
}}

Ticket:
\"\"\"{ticket_text}\"\"\"
"""


def call_llm_extraction(ticket_text: str) -> TicketExtraction:
    """Real extraction via the Anthropic API. Requires ANTHROPIC_API_KEY."""
    import anthropic

    client = anthropic.Anthropic()
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=500,
        messages=[{"role": "user", "content": EXTRACTION_PROMPT.format(ticket_text=ticket_text)}],
    )
    raw = response.content[0].text.strip()
    raw = re.sub(r"^```json|```$", "", raw, flags=re.MULTILINE).strip()

    try:
        data = json.loads(raw)
        return TicketExtraction.from_dict(data)
    except (json.JSONDecodeError, ValueError, KeyError) as e:
        # Fail safe: low-confidence general inquiry forces human review downstream
        return TicketExtraction(
            intent=Intent.GENERAL_INQUIRY,
            urgency=Urgency.MEDIUM,
            entities=[],
            summary=f"PARSE_ERROR: {e}",
            confidence=0.0,
        )


def mock_extraction(ticket_text: str) -> TicketExtraction:
    """Offline keyword-based extraction. No API cost — good for pipeline testing."""
    text = ticket_text.lower()

    if any(w in text for w in ["charge", "invoice", "refund", "bill", "payment"]):
        intent = Intent.BILLING
    elif any(w in text for w in ["crash", "bug", "error", "broken", "not working"]):
        intent = Intent.TECHNICAL_BUG
    elif any(w in text for w in ["password", "login", "locked out", "access", "2fa"]):
        intent = Intent.ACCOUNT_ACCESS
    elif any(w in text for w in ["feature", "would be nice", "request", "add support for"]):
        intent = Intent.FEATURE_REQUEST
    else:
        intent = Intent.GENERAL_INQUIRY

    if any(w in text for w in ["urgent", "asap", "immediately", "critical", "down"]):
        urgency = Urgency.CRITICAL
    elif any(w in text for w in ["soon", "important"]):
        urgency = Urgency.HIGH
    elif any(w in text for w in ["whenever", "no rush"]):
        urgency = Urgency.LOW
    else:
        urgency = Urgency.MEDIUM

    return TicketExtraction(
        intent=intent,
        urgency=urgency,
        entities=[],
        summary=ticket_text[:80],
        confidence=0.75,  # mock always returns a moderate, non-perfect confidence
    )
