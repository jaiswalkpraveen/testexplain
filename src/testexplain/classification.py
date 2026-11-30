"""Provider-free priority ranking and descriptive confidence bands."""

from typing import Literal

from testexplain.models import FailureAnalysis

ConfidenceBand = Literal["low", "medium", "high"]


def confidence_band(value: float) -> ConfidenceBand:
    if value < 0.4:
        return "low"
    if value < 0.75:
        return "medium"
    return "high"


def rank_analyses(items: list[FailureAnalysis]) -> list[FailureAnalysis]:
    """Return a new stable list; unsupported diagnoses never win ties."""
    return sorted(
        items,
        key=lambda item: (
            item.severity,
            item.suspected_category == "unknown",
            -item.confidence,
        ),
    )
