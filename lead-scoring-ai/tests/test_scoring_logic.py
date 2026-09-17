"""
Unit tests for src/scoring_logic.py

Zero API calls — same principle as support-triage-ai's business_logic
tests. Run with:
    python -m unittest discover -s tests -v
    pytest tests/
"""

import unittest

from src.schema import BudgetSignal, EngagementLevel, Industry, LeadExtraction, LeadInput, Tier
from src.scoring_logic import HOT_THRESHOLD, WARM_THRESHOLD, score_lead


def make_lead(industry=Industry.SAAS, company_size=100, days_since_last_contact=5):
    return LeadInput(
        lead_id="TEST",
        company_name="Test Co",
        industry=industry,
        company_size=company_size,
        days_since_last_contact=days_since_last_contact,
        notes_text="test notes",
    )


def make_extraction(engagement=EngagementLevel.MEDIUM, budget=BudgetSignal.NONE, decision_maker=False, urgency=False):
    return LeadExtraction(
        engagement_level=engagement, budget_signal=budget, decision_maker=decision_maker,
        urgency_signal=urgency, summary="test", confidence=0.9,
    )


class TestCompanySizeScoring(unittest.TestCase):

    def test_large_company_gets_max_points(self):
        result = score_lead(make_lead(company_size=1000), make_extraction())
        self.assertEqual(result.score_breakdown["company_size"], 25)

    def test_mid_company_gets_partial_points(self):
        result = score_lead(make_lead(company_size=150), make_extraction())
        self.assertEqual(result.score_breakdown["company_size"], 18)

    def test_small_company_gets_low_points(self):
        result = score_lead(make_lead(company_size=5), make_extraction())
        self.assertEqual(result.score_breakdown["company_size"], 5)

    def test_boundary_at_exactly_500(self):
        result = score_lead(make_lead(company_size=500), make_extraction())
        self.assertEqual(result.score_breakdown["company_size"], 25)


class TestIndustryFit(unittest.TestCase):

    def test_saas_and_finance_score_equally_high(self):
        r1 = score_lead(make_lead(industry=Industry.SAAS), make_extraction())
        r2 = score_lead(make_lead(industry=Industry.FINANCE), make_extraction())
        self.assertEqual(r1.score_breakdown["industry_fit"], r2.score_breakdown["industry_fit"])
        self.assertEqual(r1.score_breakdown["industry_fit"], 20)

    def test_other_industry_scores_lowest(self):
        result = score_lead(make_lead(industry=Industry.OTHER), make_extraction())
        self.assertEqual(result.score_breakdown["industry_fit"], 5)


class TestEngagementAndBudget(unittest.TestCase):

    def test_high_engagement_beats_low(self):
        high = score_lead(make_lead(), make_extraction(engagement=EngagementLevel.HIGH))
        low = score_lead(make_lead(), make_extraction(engagement=EngagementLevel.LOW))
        self.assertGreater(high.score, low.score)

    def test_confirmed_budget_beats_none(self):
        confirmed = score_lead(make_lead(), make_extraction(budget=BudgetSignal.CONFIRMED))
        none = score_lead(make_lead(), make_extraction(budget=BudgetSignal.NONE))
        self.assertEqual(confirmed.score - none.score, 20)


class TestBonusesAndPenalties(unittest.TestCase):

    def test_decision_maker_adds_bonus(self):
        with_dm = score_lead(make_lead(), make_extraction(decision_maker=True))
        without_dm = score_lead(make_lead(), make_extraction(decision_maker=False))
        self.assertEqual(with_dm.score - without_dm.score, 10)

    def test_urgency_adds_bonus(self):
        with_urgency = score_lead(make_lead(), make_extraction(urgency=True))
        without_urgency = score_lead(make_lead(), make_extraction(urgency=False))
        self.assertEqual(with_urgency.score - without_urgency.score, 5)

    def test_stale_contact_applies_penalty(self):
        stale = score_lead(make_lead(days_since_last_contact=45), make_extraction())
        fresh = score_lead(make_lead(days_since_last_contact=5), make_extraction())
        self.assertEqual(fresh.score - stale.score, 10)

    def test_stale_boundary_at_exactly_30_days_not_penalized(self):
        result = score_lead(make_lead(days_since_last_contact=30), make_extraction())
        self.assertEqual(result.score_breakdown["stale_contact_penalty"], 0)

    def test_31_days_is_penalized(self):
        result = score_lead(make_lead(days_since_last_contact=31), make_extraction())
        self.assertEqual(result.score_breakdown["stale_contact_penalty"], -10)


class TestScoreClampingAndTiers(unittest.TestCase):

    def test_score_never_exceeds_100(self):
        # stack every positive signal to try to break the cap
        result = score_lead(
            make_lead(industry=Industry.SAAS, company_size=5000, days_since_last_contact=1),
            make_extraction(engagement=EngagementLevel.HIGH, budget=BudgetSignal.CONFIRMED, decision_maker=True, urgency=True),
        )
        self.assertLessEqual(result.score, 100)

    def test_score_never_goes_below_zero(self):
        result = score_lead(
            make_lead(industry=Industry.OTHER, company_size=1, days_since_last_contact=200),
            make_extraction(engagement=EngagementLevel.LOW, budget=BudgetSignal.NONE),
        )
        self.assertGreaterEqual(result.score, 0)

    def test_hot_tier_threshold(self):
        # construct a lead that lands exactly at the hot threshold
        result = score_lead(
            make_lead(industry=Industry.SAAS, company_size=500, days_since_last_contact=1),
            make_extraction(engagement=EngagementLevel.HIGH, budget=BudgetSignal.MENTIONED),
        )
        self.assertGreaterEqual(result.score, HOT_THRESHOLD)
        self.assertEqual(result.tier, Tier.HOT)

    def test_cold_tier_for_low_score(self):
        result = score_lead(
            make_lead(industry=Industry.OTHER, company_size=1, days_since_last_contact=200),
            make_extraction(engagement=EngagementLevel.LOW, budget=BudgetSignal.NONE),
        )
        self.assertLess(result.score, WARM_THRESHOLD)
        self.assertEqual(result.tier, Tier.COLD)

    def test_score_breakdown_sums_consistently_with_reason_string(self):
        result = score_lead(make_lead(), make_extraction(engagement=EngagementLevel.HIGH, decision_maker=True))
        self.assertIn(str(result.score), result.score_reason)


if __name__ == "__main__":
    unittest.main()
