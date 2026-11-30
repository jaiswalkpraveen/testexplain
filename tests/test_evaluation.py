import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from testexplain.evaluation import PredictionRecord, ReviewRecord, validate_matching_ids
from testexplain.evaluation import extract_review_records
from testexplain.gateway import FakeGateway


def test_score_predictions_reports_categories_priority_and_confidence_bands():
    from testexplain.evaluation import score_predictions

    reviews = [
        review_record(),
        review_record("case-2", expected_category="api outage", expected_severity=1),
    ]
    predictions = [
        prediction("case-2", suspected_category="network", severity=2, confidence=0.6),
        prediction(confidence=0.9),
    ]
    result = score_predictions(reviews, predictions)
    assert result["dataset_size"] == 2
    assert (
        result["accuracy"]
        == result["majority_baseline_accuracy"]
        == result["severity_mae"]
        == 0.5
    )
    assert result["macro_f1"] == 0.125
    assert result["unknown_rate"] == 0.0
    assert result["per_category"]["automation bug"] == {
        "precision": 1.0,
        "recall": 1.0,
        "f1": 1.0,
    }
    assert result["per_category"]["api outage"] == {
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
    }
    assert result["confidence_bands"]["high"] == {
        "case_count": 1,
        "average_confidence": 0.9,
        "actual_accuracy": 1.0,
    }
    assert result["confidence_bands"]["medium"]["actual_accuracy"] == 0.0
    assert result["confidence_bands"]["low"] == {
        "case_count": 0,
        "average_confidence": 0.0,
        "actual_accuracy": 0.0,
    }
    assert result["confusion_matrix"]["api outage"]["network"] == 1


def test_score_predictions_handles_unknown_and_low_confidence():
    from testexplain.evaluation import score_predictions

    result = score_predictions(
        [
            review_record(
                expected_category="unknown", expected_unknown=True, expected_severity=5
            )
        ],
        [
            prediction(
                suspected_category="unknown", severity=5, evidence=[], confidence=0.2
            )
        ],
    )
    assert result["unknown_rate"] == result["accuracy"] == 1.0
    assert result["confidence_bands"]["low"]["actual_accuracy"] == 1.0
    assert result["per_category"]["api outage"] == {
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
    }


@pytest.mark.parametrize("kind", ["empty", "unlabelled", "mismatch", "duplicate"])
def test_score_predictions_rejects_invalid_datasets(kind):
    from testexplain.evaluation import score_predictions

    reviews, predictions = {
        "empty": ([], []),
        "unlabelled": (
            [
                ReviewRecord(
                    id="case-1",
                    test_title="test",
                    file="test.ts",
                    error_message="error",
                )
            ],
            [prediction()],
        ),
        "mismatch": ([review_record()], [prediction("extra")]),
        "duplicate": ([review_record(), review_record()], [prediction(), prediction()]),
    }[kind]
    with pytest.raises(ValueError):
        score_predictions(reviews, predictions)


def test_predict_review_records_uses_existing_gateway_pipeline_without_labels():
    from testexplain.evaluation import predict_review_records

    gateway = FakeGateway(
        response=json.dumps(
            {
                "summary": "The assertion expected the wrong value.",
                "suspected_category": "automation bug",
                "severity": 4,
                "evidence": ["Expected payment confirmation"],
                "next_steps": ["Correct the assertion"],
                "confidence": 0.9,
            }
        )
    )
    records = predict_review_records(
        [review_record(label_rationale="SECRET_LABEL")], gateway
    )
    assert records == [prediction(severity=4, confidence=0.9)]
    assert len(gateway.calls) == 1
    assert "checkout submits" in gateway.calls[0]
    assert "SECRET_LABEL" not in gateway.calls[0]
    assert "expected_category" not in gateway.calls[0]


@pytest.mark.parametrize("kind", ["unlabelled", "duplicate", "empty"])
def test_predict_validates_entire_dataset_before_gateway_call(kind):
    from testexplain.evaluation import predict_review_records

    unlabelled = ReviewRecord(
        id="case-2", test_title="test", file="test.ts", error_message="error"
    )
    reviews = {
        "unlabelled": [review_record(), unlabelled],
        "duplicate": [review_record(), review_record()],
        "empty": [],
    }[kind]
    gateway = FakeGateway()
    with pytest.raises(ValueError):
        predict_review_records(reviews, gateway)
    assert gateway.calls == []


def test_extract_review_records_returns_every_unexpected_attempt(tmp_path):
    data = json.loads(
        (Path(__file__).parent / "fixtures" / "sample_report.json").read_text()
    )
    data.update(config={}, errors=[], stats={})
    report = tmp_path / "report.json"
    report.write_text(json.dumps(data))
    records = extract_review_records(report)
    assert len(records) == 1
    assert records[0].test_title == "user sees dashboard after login"
    assert len({r.id for r in records}) == 1
    assert all(not r.is_labelled and r.label_rationale == "" for r in records)


@pytest.mark.parametrize("content", ["{}", '{"results": {}}', "not json"])
def test_extract_review_records_rejects_non_native_report(tmp_path, content):
    report = tmp_path / "report.json"
    report.write_text(content)
    with pytest.raises(ValueError, match="native Playwright"):
        extract_review_records(report)


def review_record(record_id="case-1", **changes):
    data = dict(
        id=record_id,
        test_title="checkout submits",
        file="tests/checkout.spec.ts",
        error_message="Expected payment confirmation",
        error_stack="Error: expected confirmation",
        expected_category="automation bug",
        expected_severity=3,
        expected_unknown=False,
        label_rationale="The assertion expected the wrong visible value.",
    )
    return ReviewRecord(**(data | changes))


def prediction(record_id="case-1", **changes):
    return PredictionRecord(
        **(
            dict(
                id=record_id,
                suspected_category="automation bug",
                severity=3,
                confidence=0.8,
                evidence=["Expected payment confirmation"],
            )
            | changes
        )
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"expected_category": None},
        {"expected_severity": None},
        {"expected_unknown": None},
        {"label_rationale": " "},
        {"expected_unknown": True},
        {"expected_severity": True},
        {"expected_severity": "3"},
        {"expected_category": "unknown", "expected_unknown": True},
    ],
)
def test_review_rejects_partial_or_inconsistent_labels(changes):
    with pytest.raises(ValidationError):
        review_record(**changes)


def test_unlabelled_review_is_not_ready_for_prediction():
    record = ReviewRecord(
        id="case-1", test_title="test", file="test.ts", error_message="error"
    )
    assert not record.is_labelled
    assert review_record().is_labelled


@pytest.mark.parametrize(
    "changes",
    [
        {"severity": 0},
        {"severity": 6},
        {"severity": True},
        {"severity": "3"},
        {"evidence": []},
        {"evidence": [" "]},
        {"suspected_category": "unknown"},
        {"confidence": 1.1},
    ],
)
def test_prediction_rejects_invalid_classification(changes):
    with pytest.raises(ValidationError):
        prediction(**changes)


@pytest.mark.parametrize(
    "reviews,predictions",
    [
        ([review_record()], []),
        ([review_record()], [prediction("extra")]),
        ([review_record()], [prediction(), prediction()]),
        ([review_record(), review_record()], [prediction()]),
    ],
)
def test_matching_ids_rejects_missing_extra_and_duplicate_ids(reviews, predictions):
    with pytest.raises(ValueError, match="IDs"):
        validate_matching_ids(reviews, predictions)


def test_matching_ids_accepts_different_order():
    validate_matching_ids(
        [review_record(), review_record("case-2")], [prediction("case-2"), prediction()]
    )
