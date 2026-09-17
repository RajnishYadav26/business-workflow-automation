"""
Data contracts between pipeline stages.

Same pattern as support-triage-ai: stdlib dataclasses, zero external
dependencies, LLM output validated at the boundary via from_dict().
"""

import json
from dataclasses import asdict, dataclass
from enum import Enum


class Industry(str, Enum):
    SAAS = "saas"
    ECOMMERCE = "ecommerce"
    FINANCE = "finance"
    HEALTHCARE = "healthcare"
    EDUCATION = "education"
    OTHER = "other"


class EngagementLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class BudgetSignal(str, Enum):
    NONE = "none"
    MENTIONED = "mentioned"
    CONFIRMED = "confirmed"


class Tier(str, Enum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"


@dataclass
class LeadInput:
    """Raw lead record — the structured fields a CRM already has."""

    lead_id: str
    company_name: str
    industry: Industry
    company_size: int  # employee count
    days_since_last_contact: int
    notes_text: str  # freeform notes from sales calls/emails — this is what extraction parses

    def __post_init__(self):
        if isinstance(self.industry, str):
            self.industry = Industry(self.industry)


@dataclass
class LeadExtraction:
    """Output of the extraction stage: structured signal pulled from freeform notes."""

    engagement_level: EngagementLevel
    budget_signal: BudgetSignal
    decision_maker: bool
    urgency_signal: bool
    summary: str
    confidence: float

    def __post_init__(self):
        if isinstance(self.engagement_level, str):
            self.engagement_level = EngagementLevel(self.engagement_level)
        if isinstance(self.budget_signal, str):
            self.budget_signal = BudgetSignal(self.budget_signal)
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"confidence must be between 0 and 1, got {self.confidence}")

    @classmethod
    def from_dict(cls, data: dict) -> "LeadExtraction":
        return cls(
            engagement_level=data["engagement_level"],
            budget_signal=data["budget_signal"],
            decision_maker=bool(data.get("decision_maker", False)),
            urgency_signal=bool(data.get("urgency_signal", False)),
            summary=data.get("summary", ""),
            confidence=float(data.get("confidence", 0.0)),
        )


@dataclass
class ScoringResult:
    """Output of the scoring logic stage."""

    score: int  # 0-100
    tier: Tier
    score_breakdown: dict  # component -> points, for auditability
    score_reason: str


@dataclass
class LeadResult:
    """Full record of one lead moving through the pipeline. Logged to disk."""

    lead_id: str
    input: LeadInput
    extraction: LeadExtraction
    scoring: ScoringResult
    latency_ms: float

    def to_json(self) -> str:
        return json.dumps(
            {
                "lead_id": self.lead_id,
                "input": {**asdict(self.input), "industry": self.input.industry.value},
                "extraction": {
                    **asdict(self.extraction),
                    "engagement_level": self.extraction.engagement_level.value,
                    "budget_signal": self.extraction.budget_signal.value,
                },
                "scoring": {**asdict(self.scoring), "tier": self.scoring.tier.value},
                "latency_ms": self.latency_ms,
            }
        )
