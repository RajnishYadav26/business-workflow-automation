"""
Unit tests for src/business_logic.py

These tests hit zero external APIs — that's the whole point of separating
business logic from LLM extraction. Run with either:
    python -m unittest discover -s tests
    pytest tests/
"""

import unittest

from src.business_logic import CONFIDENCE_THRESHOLD, route_ticket
from src.schema import Intent, TicketExtraction, Urgency


def make_extraction(intent=Intent.GENERAL_INQUIRY, urgency=Urgency.MEDIUM, confidence=0.9, summary="test"):
    return TicketExtraction(intent=intent, urgency=urgency, summary=summary, confidence=confidence)


class TestStandardRouting(unittest.TestCase):
    """Each intent should route to its mapped team when confidence is high
    and no override applies."""

    def test_billing_routes_to_billing_team(self):
        result = route_ticket(make_extraction(intent=Intent.BILLING, urgency=Urgency.MEDIUM))
        self.assertEqual(result.team, "billing_team")
        self.assertFalse(result.needs_human_review)

    def test_technical_bug_routes_to_engineering(self):
        result = route_ticket(make_extraction(intent=Intent.TECHNICAL_BUG, urgency=Urgency.MEDIUM))
        self.assertEqual(result.team, "engineering_support")

    def test_feature_request_routes_to_product(self):
        result = route_ticket(make_extraction(intent=Intent.FEATURE_REQUEST, urgency=Urgency.LOW))
        self.assertEqual(result.team, "product_team")

    def test_general_inquiry_routes_to_general_support(self):
        result = route_ticket(make_extraction(intent=Intent.GENERAL_INQUIRY, urgency=Urgency.MEDIUM))
        self.assertEqual(result.team, "general_support")

    def test_sla_hours_match_priority(self):
        result = route_ticket(make_extraction(intent=Intent.BILLING, urgency=Urgency.LOW))
        self.assertEqual(result.sla_hours, 72)
        result = route_ticket(make_extraction(intent=Intent.BILLING, urgency=Urgency.HIGH))
        self.assertEqual(result.sla_hours, 4)


class TestConfidenceFailSafe(unittest.TestCase):
    """Low-confidence extractions must never be auto-routed."""

    def test_below_threshold_goes_to_human_review(self):
        result = route_ticket(make_extraction(intent=Intent.BILLING, confidence=CONFIDENCE_THRESHOLD - 0.01))
        self.assertEqual(result.team, "human_review_queue")
        self.assertTrue(result.needs_human_review)

    def test_at_threshold_is_not_flagged(self):
        # threshold check is strictly-less-than, so exactly-at-threshold should route normally
        result = route_ticket(make_extraction(intent=Intent.BILLING, urgency=Urgency.MEDIUM, confidence=CONFIDENCE_THRESHOLD))
        self.assertFalse(result.needs_human_review)

    def test_just_above_threshold_routes_normally(self):
        result = route_ticket(make_extraction(intent=Intent.TECHNICAL_BUG, confidence=CONFIDENCE_THRESHOLD + 0.01))
        self.assertFalse(result.needs_human_review)
        self.assertEqual(result.team, "engineering_support")

    def test_zero_confidence_always_flagged(self):
        result = route_ticket(make_extraction(intent=Intent.GENERAL_INQUIRY, confidence=0.0))
        self.assertTrue(result.needs_human_review)


class TestBillingEscalationOverride(unittest.TestCase):
    """Critical + billing should skip the normal queue entirely."""

    def test_critical_billing_escalates(self):
        result = route_ticket(make_extraction(intent=Intent.BILLING, urgency=Urgency.CRITICAL))
        self.assertEqual(result.team, "billing_escalation")
        self.assertEqual(result.priority, Urgency.CRITICAL)
        self.assertEqual(result.sla_hours, 1)
        self.assertIn("escalation", result.route_reason)

    def test_high_billing_does_not_escalate(self):
        # only CRITICAL urgency triggers the override, not HIGH
        result = route_ticket(make_extraction(intent=Intent.BILLING, urgency=Urgency.HIGH))
        self.assertEqual(result.team, "billing_team")

    def test_critical_non_billing_does_not_use_billing_escalation(self):
        result = route_ticket(make_extraction(intent=Intent.TECHNICAL_BUG, urgency=Urgency.CRITICAL))
        self.assertEqual(result.team, "engineering_support")
        self.assertNotEqual(result.team, "billing_escalation")


class TestAccountAccessPriorityBump(unittest.TestCase):
    """Account access issues are treated as business-risk regardless of
    the model's urgency call."""

    def test_low_urgency_account_access_bumped_to_high(self):
        result = route_ticket(make_extraction(intent=Intent.ACCOUNT_ACCESS, urgency=Urgency.LOW))
        self.assertEqual(result.priority, Urgency.HIGH)

    def test_medium_urgency_account_access_bumped_to_high(self):
        result = route_ticket(make_extraction(intent=Intent.ACCOUNT_ACCESS, urgency=Urgency.MEDIUM))
        self.assertEqual(result.priority, Urgency.HIGH)

    def test_high_urgency_account_access_stays_high(self):
        result = route_ticket(make_extraction(intent=Intent.ACCOUNT_ACCESS, urgency=Urgency.HIGH))
        self.assertEqual(result.priority, Urgency.HIGH)

    def test_critical_urgency_account_access_not_downgraded(self):
        result = route_ticket(make_extraction(intent=Intent.ACCOUNT_ACCESS, urgency=Urgency.CRITICAL))
        self.assertEqual(result.priority, Urgency.CRITICAL)

    def test_bumped_priority_changes_sla(self):
        # bumping low -> high should also tighten the SLA from 72h to 4h
        result = route_ticket(make_extraction(intent=Intent.ACCOUNT_ACCESS, urgency=Urgency.LOW))
        self.assertEqual(result.sla_hours, 4)


if __name__ == "__main__":
    unittest.main()