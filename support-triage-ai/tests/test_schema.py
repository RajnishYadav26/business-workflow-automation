"""
Unit tests for src/schema.py — the data contracts between pipeline stages.
"""

import unittest

from src.schema import Intent, RoutingDecision, TicketExtraction, TicketResult, Urgency


class TestTicketExtractionValidation(unittest.TestCase):

    def test_valid_construction(self):
        t = TicketExtraction(intent=Intent.BILLING, urgency=Urgency.HIGH, summary="test", confidence=0.8)
        self.assertEqual(t.intent, Intent.BILLING)
        self.assertEqual(t.entities, [])  # default_factory produces an empty list

    def test_confidence_above_one_raises(self):
        with self.assertRaises(ValueError):
            TicketExtraction(intent=Intent.BILLING, urgency=Urgency.HIGH, summary="test", confidence=1.5)

    def test_confidence_below_zero_raises(self):
        with self.assertRaises(ValueError):
            TicketExtraction(intent=Intent.BILLING, urgency=Urgency.HIGH, summary="test", confidence=-0.1)

    def test_string_intent_coerced_to_enum(self):
        # extraction.py builds these from raw LLM JSON, so string coercion matters
        t = TicketExtraction(intent="billing", urgency="high", summary="test", confidence=0.5)
        self.assertEqual(t.intent, Intent.BILLING)
        self.assertIsInstance(t.intent, Intent)

    def test_invalid_intent_string_raises(self):
        with self.assertRaises(ValueError):
            TicketExtraction(intent="not_a_real_intent", urgency="high", summary="test", confidence=0.5)


class TestFromDict(unittest.TestCase):
    """This is the path real (or malformed) LLM JSON responses go through."""

    def test_from_dict_happy_path(self):
        data = {"intent": "technical_bug", "urgency": "critical", "summary": "s", "confidence": 0.9, "entities": ["x"]}
        t = TicketExtraction.from_dict(data)
        self.assertEqual(t.intent, Intent.TECHNICAL_BUG)
        self.assertEqual(t.entities, ["x"])

    def test_from_dict_missing_optional_fields_uses_defaults(self):
        data = {"intent": "billing", "urgency": "low"}
        t = TicketExtraction.from_dict(data)
        self.assertEqual(t.summary, "")
        self.assertEqual(t.confidence, 0.0)
        self.assertEqual(t.entities, [])

    def test_from_dict_missing_required_field_raises(self):
        with self.assertRaises(KeyError):
            TicketExtraction.from_dict({"urgency": "low"})  # no intent


class TestTicketResultSerialization(unittest.TestCase):

    def test_to_json_round_trips_enum_values_as_strings(self):
        extraction = TicketExtraction(intent=Intent.ACCOUNT_ACCESS, urgency=Urgency.HIGH, summary="s", confidence=0.7)
        routing = RoutingDecision(team="account_security", priority=Urgency.HIGH, sla_hours=4, route_reason="test")
        result = TicketResult(ticket_id="T999", raw_text="raw", extraction=extraction, routing=routing, latency_ms=1.23)

        import json
        parsed = json.loads(result.to_json())
        self.assertEqual(parsed["extraction"]["intent"], "account_access")
        self.assertEqual(parsed["routing"]["priority"], "high")
        self.assertEqual(parsed["ticket_id"], "T999")


if __name__ == "__main__":
    unittest.main()