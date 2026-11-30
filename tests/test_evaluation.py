import pytest
from pydantic import ValidationError

from testexplain.evaluation import PredictionRecord, ReviewRecord, validate_matching_ids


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
