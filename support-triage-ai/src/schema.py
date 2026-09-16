"""
Data contracts between pipeline stages.

Keeping these as explicit schemas (not raw dicts) means a malformed LLM
response fails loudly at the extraction boundary instead of silently
corrupting a downstream routing decision.

Implemented with stdlib dataclasses (zero external dependencies) so the
project runs immediately. If you'd rather use pydantic for its richer
validation, swap this module — nothing downstream needs to change since
attribute access stays identical.
"""

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import List


class Intent(str, Enum):
    BILLING = "billing"
    TECHNICAL_BUG = "technical_bug"
    FEATURE_REQUEST = "feature_request"
    ACCOUNT_ACCESS = "account_access"
    GENERAL_INQUIRY = "general_inquiry"


class Urgency(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class TicketExtraction:
    """Output of the extraction stage. Must be produced as strict JSON."""

    intent: Intent
    urgency: Urgency
    summary: str
    confidence: float  # model's confidence in the intent classification, 0.0-1.0
    entities: List[str] = field(default_factory=list)

    def __post_init__(self):
        if isinstance(self.intent, str):
            self.intent = Intent(self.intent)
        if isinstance(self.urgency, str):
            self.urgency = Urgency(self.urgency)
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"confidence must be between 0 and 1, got {self.confidence}")

    @classmethod
    def from_dict(cls, data: dict) -> "TicketExtraction":
        return cls(
            intent=data["intent"],
            urgency=data["urgency"],
            summary=data.get("summary", ""),
            confidence=float(data.get("confidence", 0.0)),
            entities=data.get("entities", []),
        )


@dataclass
class RoutingDecision:
    """Output of the business logic stage."""

    team: str
    priority: Urgency
    sla_hours: int
    route_reason: str
    needs_human_review: bool = False


@dataclass
class TicketResult:
    """Full record of one ticket moving through the pipeline. Logged to disk."""

    ticket_id: str
    raw_text: str
    extraction: TicketExtraction
    routing: RoutingDecision
    latency_ms: float

    def to_json(self) -> str:
        def default(o):
            if isinstance(o, Enum):
                return o.value
            return asdict(o)

        return json.dumps(
            {
                "ticket_id": self.ticket_id,
                "raw_text": self.raw_text,
                "extraction": {**asdict(self.extraction), "intent": self.extraction.intent.value, "urgency": self.extraction.urgency.value},
                "routing": {**asdict(self.routing), "priority": self.routing.priority.value},
                "latency_ms": self.latency_ms,
            }
        )
