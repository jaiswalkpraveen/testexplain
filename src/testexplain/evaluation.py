"""Local review contracts and provider-independent classification evaluation."""

from pathlib import Path
from typing import get_args

from pydantic import BaseModel, Field, model_validator

from testexplain.models import Category
from testexplain.models import FailureContext
from testexplain.core import build_prompt, generate_analysis
from testexplain.gateway import Gateway
from testexplain.classification import confidence_band
from testexplain.ingestion.playwright import parse_attempts
from testexplain.ingestion.package import _read_native_report


def extract_review_records(path: str | Path) -> list["ReviewRecord"]:
    _read_native_report(Path(path))
    return [
        ReviewRecord(
            id=attempt.attempt_key,
            test_title=attempt.title_path[-1]
            if attempt.title_path
            else "(not reported)",
            file=attempt.file or "(not reported)",
            error_message=attempt.error_message,
            error_stack=attempt.error_stack,
        )
        for attempt in parse_attempts(path)
    ]


class ReviewRecord(BaseModel):
    id: str = Field(min_length=1)
    test_title: str = Field(min_length=1)
    file: str = Field(min_length=1)
    error_message: str
    error_stack: str = ""
    expected_category: Category | None = None
    expected_severity: int | None = Field(default=None, ge=1, le=5, strict=True)
    expected_unknown: bool | None = Field(default=None, strict=True)
    label_rationale: str = ""

    @property
    def is_labelled(self) -> bool:
        return all(
            value is not None
            for value in (
                self.expected_category,
                self.expected_severity,
                self.expected_unknown,
            )
        ) and bool(self.label_rationale.strip())

    @model_validator(mode="after")
    def validate_expected_unknown(self) -> "ReviewRecord":
        values = (self.expected_category, self.expected_severity, self.expected_unknown)
        if any(value is None for value in values):
            if any(value is not None for value in values) or self.label_rationale:
                raise ValueError("human labels must be complete or all absent")
            return self
        unknown = self.expected_category == "unknown"
        if self.expected_unknown != unknown:
            raise ValueError("expected_unknown must match expected_category")
        if unknown and self.expected_severity != 5:
            raise ValueError("unknown labels must use expected_severity 5")
        if not self.label_rationale.strip():
            raise ValueError("label_rationale is required for labelled records")
        return self


class PredictionRecord(BaseModel):
    id: str = Field(min_length=1)
    suspected_category: Category
    severity: int = Field(ge=1, le=5, strict=True)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_prediction_guardrails(self) -> "PredictionRecord":
        if self.suspected_category == "unknown" and self.severity != 5:
            raise ValueError("unknown predictions must use severity 5")
        if self.suspected_category != "unknown" and not any(
            s.strip() for s in self.evidence
        ):
            raise ValueError("non-unknown predictions require evidence")
        return self


def validate_matching_ids(
    reviews: list[ReviewRecord], predictions: list[PredictionRecord]
) -> None:
    review_ids = [record.id for record in reviews]
    prediction_ids = [record.id for record in predictions]
    if len(set(review_ids)) != len(review_ids):
        raise ValueError("Review IDs must be unique")
    if len(set(prediction_ids)) != len(prediction_ids):
        raise ValueError("Prediction IDs must be unique")
    if set(review_ids) != set(prediction_ids):
        raise ValueError("Review and prediction IDs must match exactly")


def predict_review_records(
    reviews: list[ReviewRecord], gateway: Gateway
) -> list[PredictionRecord]:
    if not reviews:
        raise ValueError("Review dataset must not be empty")
    if len({record.id for record in reviews}) != len(reviews):
        raise ValueError("Review IDs must be unique")
    if any(not record.is_labelled for record in reviews):
        raise ValueError("All review records must be labelled before prediction")
    predictions = []
    for record in reviews:
        context = FailureContext(
            test_title=record.test_title,
            file=record.file,
            status="failed",
            error_message=record.error_message,
            error_stack=record.error_stack,
        )
        analysis = generate_analysis(
            gateway, build_prompt(context), test_title=record.test_title
        )
        predictions.append(
            PredictionRecord(
                id=record.id,
                suspected_category=analysis.suspected_category,
                severity=analysis.severity,
                confidence=analysis.confidence,
                evidence=analysis.evidence,
            )
        )
    return predictions


def score_predictions(
    reviews: list[ReviewRecord], predictions: list[PredictionRecord]
) -> dict:
    """Score saved outputs by ID, without creating a provider or doing I/O."""
    validate_matching_ids(reviews, predictions)
    if not reviews:
        raise ValueError("Review dataset must not be empty")
    if any(not record.is_labelled for record in reviews):
        raise ValueError("All review records must be labelled before scoring")
    by_id = {record.id: record for record in predictions}
    pairs = [(review, by_id[review.id]) for review in reviews]
    categories = get_args(Category)
    matrix = {
        expected: {predicted: 0 for predicted in categories} for expected in categories
    }
    for review, predicted in pairs:
        matrix[review.expected_category][predicted.suspected_category] += 1

    def ratio(numerator, denominator):
        return numerator / denominator if denominator else 0.0

    per_category = {}
    expected_counts = {
        category: sum(matrix[category].values()) for category in categories
    }
    for category in categories:
        tp = matrix[category][category]
        precision = ratio(tp, sum(matrix[row][category] for row in categories))
        recall = ratio(tp, expected_counts[category])
        per_category[category] = {
            "precision": precision,
            "recall": recall,
            "f1": ratio(2 * precision * recall, precision + recall),
        }
    bands = {}
    for band in ("low", "medium", "high"):
        selected = [(r, p) for r, p in pairs if confidence_band(p.confidence) == band]
        bands[band] = {
            "case_count": len(selected),
            "average_confidence": ratio(
                sum(p.confidence for _, p in selected), len(selected)
            ),
            "actual_accuracy": ratio(
                sum(r.expected_category == p.suspected_category for r, p in selected),
                len(selected),
            ),
        }
    size = len(reviews)
    return {
        "dataset_size": size,
        "accuracy": sum(matrix[c][c] for c in categories) / size,
        "macro_f1": sum(stats["f1"] for stats in per_category.values())
        / len(categories),
        "majority_baseline_accuracy": max(expected_counts.values()) / size,
        "unknown_rate": sum(p.suspected_category == "unknown" for p in predictions)
        / size,
        "severity_mae": sum(abs(r.expected_severity - p.severity) for r, p in pairs)
        / size,
        "per_category": per_category,
        "confusion_matrix": matrix,
        "confidence_bands": bands,
    }
