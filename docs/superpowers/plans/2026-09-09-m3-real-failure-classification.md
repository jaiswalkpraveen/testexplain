# M3 Real Failure Classification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn TestExplain's valid structured verdict into a guarded, priority-ranked decision and measure real, human-reviewed `qa-platform-frontend` Playwright failures with a deliberate real-LLM evaluation.

**Architecture:** `FailureAnalysis` remains the existing gateway output. M3 adds schema-level severity and abstention rules, a pure ranking module, and local evaluation contracts. The `m3 extract` command creates a local human-review queue from a native Playwright report; `m3 predict` sends only reviewed records through the existing gateway seam; `m3 score` compares saved predictions and labels without a network call.

**Tech Stack:** Python 3.11+, Pydantic v2, Typer, pytest, standard-library JSON/statistics, existing `Gateway`/`FakeGateway`, Playwright native JSON reporter.

---

## File Structure

| Path | Responsibility |
| --- | --- |
| `src/testexplain/models.py` | Existing LLM output model; M3 severity and guardrail validation. |
| `src/testexplain/classification.py` | Pure confidence-band and priority-ranking functions. |
| `src/testexplain/evaluation.py` | Local review/prediction contracts, native-report extraction, ID validation, and pure scorecard metrics. |
| `src/testexplain/cli.py` | Adds the `testexplain m3 extract`, `predict`, and `score` commands. |
| `tests/test_models.py` | Contract tests for severity and abstention rules. |
| `tests/test_classification.py` | Deterministic ranking and confidence-boundary tests. |
| `tests/test_evaluation.py` | Extraction, local-record validation, prediction, and scorecard tests. |
| `tests/test_cli.py` | M3 command integration tests using `FakeGateway` only. |
| `.gitignore` | Ignores the local `.local/` evaluation workspace. |
| `README.md` | Documents M3 status and real-repository workflow. |
| `docs/milestones/M3.md` | Explains M3 concepts and records the actual real-gateway result. |
| `/Users/praveen/Documents/QA/qa-platform-frontend/playwright.config.ts` | Emits native JSON alongside existing CTRF output. |

### Task 1: Enforce Priority Severity and Abstention

**Files:**
- Modify: `src/testexplain/models.py:99-115`
- Modify: `src/testexplain/core.py:72-81`
- Modify: `src/testexplain/gateway.py:26-32`
- Modify: `tests/test_models.py:24-80`
- Modify: `tests/test_core.py:21-28,60-67`

- [ ] **Step 1: Write the failing model-contract tests**

Add after `test_valid_analysis_is_accepted`:

```python
def test_analysis_accepts_priority_severity():
    analysis = FailureAnalysis(**make_valid_kwargs(), severity=1)

    assert analysis.severity == 1


@pytest.mark.parametrize("severity", [0, 6, -1, 1.5])
def test_analysis_rejects_invalid_priority_severity(severity):
    with pytest.raises(ValidationError):
        FailureAnalysis(**make_valid_kwargs(), severity=severity)


def test_unknown_analysis_requires_minor_priority():
    kwargs = make_valid_kwargs()
    kwargs.update(suspected_category="unknown", evidence=[], severity=1)

    with pytest.raises(ValidationError, match="unknown"):
        FailureAnalysis(**kwargs)


def test_supported_category_requires_evidence():
    kwargs = make_valid_kwargs()
    kwargs["evidence"] = []

    with pytest.raises(ValidationError, match="evidence"):
        FailureAnalysis(**kwargs)
```

- [ ] **Step 2: Run the model tests and verify RED**

Run: `uv run pytest tests/test_models.py -q`

Expected: FAIL because `FailureAnalysis` has no severity field and no cross-field guardrails.

- [ ] **Step 3: Add the field and Pydantic guardrails**

Replace the Pydantic import and the bottom of `FailureAnalysis` with:

```python
from pydantic import BaseModel, Field, computed_field, model_validator

    confidence: float = Field(ge=0.0, le=1.0)
    severity: int = Field(default=5, ge=1, le=5)
    project: str = ""
    retry: int = 0
    flaky: bool = False

    @model_validator(mode="after")
    def validate_classification_guardrails(self) -> "FailureAnalysis":
        if self.suspected_category == "unknown" and self.severity != 5:
            raise ValueError("unknown analyses must use severity 5")
        if self.suspected_category != "unknown" and not self.evidence:
            raise ValueError("non-unknown analyses require at least one evidence item")
        return self
```

The default preserves old API/CLI callers while the prompt forces new model responses to include severity.

- [ ] **Step 4: Add severity to gateway fixtures and prompt contract**

Add `"severity": 3` to `_FAKE_JSON_REPLY` and `VALID_JSON_REPLY`. Extend `build_prompt()` to demand `"severity": an integer from 1 (critical) through 5 (minor)` and say: `Choose unknown with severity 5 when supplied evidence is insufficient; do not infer absent facts; every non-unknown category needs at least one specific evidence item.` Add `severity` to the keys checked by `test_build_prompt_demands_json_only_response`.

- [ ] **Step 5: Run focused and full verification**

Run: `uv run pytest tests/test_models.py tests/test_core.py -q && make test`

Expected: PASS.

- [ ] **Step 6: Commit the contract change**

```bash
git add src/testexplain/models.py src/testexplain/core.py src/testexplain/gateway.py tests/test_models.py tests/test_core.py
git commit -m "feat: guard M3 failure priority classification"
```

### Task 2: Add Deterministic Ranking and Confidence Bands

**Files:**
- Create: `src/testexplain/classification.py`
- Create: `tests/test_classification.py`

- [ ] **Step 1: Write failing pure-function tests**

Create `tests/test_classification.py`:

```python
from testexplain.classification import confidence_band, rank_analyses
from testexplain.models import FailureAnalysis


def analysis(category="automation bug", severity=3, confidence=0.5):
    return FailureAnalysis(
        test_title="test",
        summary="summary",
        suspected_category=category,
        evidence=["specific supplied fact"] if category != "unknown" else [],
        next_steps=[],
        confidence=confidence,
        severity=severity,
    )


def test_confidence_bands_include_boundaries():
    assert [confidence_band(value) for value in (0.0, 0.39, 0.4, 0.74, 0.75, 1.0)] == [
        "low", "low", "medium", "medium", "high", "high"
    ]


def test_rank_analyses_orders_critical_then_confidence_then_input_order():
    later = analysis(severity=1, confidence=0.7)
    first_equal = analysis(severity=3, confidence=0.8)
    second_equal = analysis(severity=3, confidence=0.8)
    earlier = analysis(severity=1, confidence=0.9)

    assert rank_analyses([later, first_equal, second_equal, earlier]) == [
        earlier, later, first_equal, second_equal
    ]


def test_unknown_is_not_promoted_over_supported_analysis():
    unknown = analysis(category="unknown", severity=5, confidence=1.0)
    supported = analysis(severity=5, confidence=0.1)

    assert rank_analyses([unknown, supported]) == [supported, unknown]
```

- [ ] **Step 2: Run the new test file and verify RED**

Run: `uv run pytest tests/test_classification.py -q`

Expected: FAIL with `ModuleNotFoundError` because `classification.py` does not exist.

- [ ] **Step 3: Implement the pure helpers**

Create `src/testexplain/classification.py`:

```python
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
    return [
        analysis
        for _, analysis in sorted(
            enumerate(items),
            key=lambda pair: (
                pair[1].severity,
                pair[1].suspected_category == "unknown",
                -pair[1].confidence,
                pair[0],
            ),
        )
    ]
```

- [ ] **Step 4: Run focused and full verification**

Run: `uv run pytest tests/test_classification.py -q && make test`

Expected: PASS.

- [ ] **Step 5: Commit the ranking module**

```bash
git add src/testexplain/classification.py tests/test_classification.py
git commit -m "feat: add deterministic failure priority ranking"
```

### Task 3: Define Local Review and Prediction Contracts

**Files:**
- Create: `src/testexplain/evaluation.py`
- Create: `tests/test_evaluation.py`
- Modify: `.gitignore`

- [ ] **Step 1: Write failing local-contract tests**

Create `tests/test_evaluation.py` with these initial tests:

```python
import pytest
from pydantic import ValidationError

from testexplain.evaluation import PredictionRecord, ReviewRecord, validate_matching_ids


def review_record(record_id="case-1"):
    return ReviewRecord(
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


def test_review_record_rejects_partial_human_label():
    with pytest.raises(ValidationError):
        ReviewRecord(
            id="case-1", test_title="test", file="test.ts",
            error_message="error", error_stack="", expected_category="unknown",
        )


def test_prediction_record_contains_one_analysis_per_review_id():
    prediction = PredictionRecord(
        id="case-1",
        suspected_category="automation bug",
        severity=3,
        confidence=0.8,
        evidence=["Expected payment confirmation"],
    )

    assert prediction.id == "case-1"


def test_matching_ids_rejects_missing_extra_and_duplicate_predictions():
    expected = [review_record("case-1")]
    actual = [
        PredictionRecord(
            id="case-2", suspected_category="automation bug", severity=3,
            confidence=0.8, evidence=["fact"],
        )
    ]

    with pytest.raises(ValueError, match="IDs"):
        validate_matching_ids(expected, actual)
```

- [ ] **Step 2: Run the contract tests and verify RED**

Run: `uv run pytest tests/test_evaluation.py -q`

Expected: FAIL with `ModuleNotFoundError` because `evaluation.py` does not exist.

- [ ] **Step 3: Implement local-only Pydantic records and ID checks**

Create `src/testexplain/evaluation.py` with these definitions:

```python
from pydantic import BaseModel, Field, model_validator

from testexplain.models import Category


class ReviewRecord(BaseModel):
    id: str = Field(min_length=1)
    test_title: str = Field(min_length=1)
    file: str = Field(min_length=1)
    error_message: str
    error_stack: str = ""
    expected_category: Category | None = None
    expected_severity: int | None = Field(default=None, ge=1, le=5)
    expected_unknown: bool | None = None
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
        label_values = (
            self.expected_category,
            self.expected_severity,
            self.expected_unknown,
        )
        if any(value is None for value in label_values):
            if any(value is not None for value in label_values) or self.label_rationale:
                raise ValueError("human labels must be complete or all absent")
            return self
        is_unknown = self.expected_category == "unknown"
        if self.expected_unknown != is_unknown:
            raise ValueError("expected_unknown must match expected_category")
        if is_unknown and self.expected_severity != 5:
            raise ValueError("unknown labels must use expected_severity 5")
        if not self.label_rationale.strip():
            raise ValueError("label_rationale is required for labelled records")
        return self


class PredictionRecord(BaseModel):
    id: str = Field(min_length=1)
    suspected_category: Category
    severity: int = Field(ge=1, le=5)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_prediction_guardrails(self) -> "PredictionRecord":
        if self.suspected_category == "unknown" and self.severity != 5:
            raise ValueError("unknown predictions must use severity 5")
        if self.suspected_category != "unknown" and not self.evidence:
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
```

- [ ] **Step 4: Ignore the real-data workspace**

Add this line to `.gitignore`:

```gitignore
.local/
```

- [ ] **Step 5: Run focused and full verification**

Run: `uv run pytest tests/test_evaluation.py -q && make test`

Expected: PASS.

- [ ] **Step 6: Commit the local contracts**

```bash
git add src/testexplain/evaluation.py tests/test_evaluation.py .gitignore
git commit -m "feat: add M3 local evaluation contracts"
```

### Task 4: Extract Native Playwright Failures for Review

**Files:**
- Modify: `src/testexplain/evaluation.py`
- Modify: `tests/test_evaluation.py`
- Modify: `src/testexplain/cli.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: Write failing extractor tests**

Append to `tests/test_evaluation.py`:

```python
import json

from testexplain.evaluation import extract_review_records


def test_extract_review_records_returns_every_unexpected_attempt(tmp_path):
    report = tmp_path / "report.json"
    report.write_text(json.dumps({
        "config": {}, "errors": [], "stats": {},
        "suites": [{"title": "root", "specs": [{
            "id": "checkout", "title": "checkout submits", "tests": [{
                "projectName": "chromium", "status": "unexpected", "results": [{
                    "retry": 0, "status": "failed", "duration": 100,
                    "error": {"message": "Expected confirmation", "stack": "Error"},
                }]
            }], "suites": []}], "suites": []}],
    }))

    records = extract_review_records(report)

    assert len(records) == 1
    assert records[0].id
    assert records[0].test_title == "checkout submits"
    assert records[0].expected_category is None
    assert records[0].label_rationale == ""


def test_extract_review_records_rejects_non_native_report(tmp_path):
    report = tmp_path / "not-playwright.json"
    report.write_text("{}")

    with pytest.raises(ValueError, match="native Playwright"):
        extract_review_records(report)
```

- [ ] **Step 2: Run extractor tests and verify RED**

Run: `uv run pytest tests/test_evaluation.py -q`

Expected: FAIL because `extract_review_records` does not exist.

- [ ] **Step 3: Implement extraction using the existing ingestion boundary**

Add this function to `src/testexplain/evaluation.py`:

```python
from pathlib import Path

from testexplain.ingestion.playwright import parse_attempts


def extract_review_records(path: str | Path) -> list[ReviewRecord]:
    attempts = parse_attempts(path)
    return [
        ReviewRecord(
            id=attempt.attempt_key,
            test_title=attempt.title_path[-1] if attempt.title_path else "",
            file=attempt.file or "(not reported)",
            error_message=attempt.error_message,
            error_stack=attempt.error_stack,
        )
        for attempt in attempts
    ]
```

`parse_attempts()` is the existing native-Playwright validation and unexpected-failure selection boundary. Do not add a second JSON parser.

- [ ] **Step 4: Write the failing CLI test**

Append to `tests/test_cli.py`:

```python
def test_m3_extract_writes_unlabelled_review_queue(tmp_path):
    report = write_report(tmp_path / "report.json", "missing.trace.zip")
    output = tmp_path / "review.json"

    result = runner.invoke(app, ["m3", "extract", str(report), "--output", str(output)])

    assert result.exit_code == 0
    records = json.loads(output.read_text())
    assert len(records) == 1
    assert records[0]["expected_category"] is None
```

- [ ] **Step 5: Run the CLI test and verify RED**

Run: `uv run pytest tests/test_cli.py::test_m3_extract_writes_unlabelled_review_queue -q`

Expected: FAIL because the `m3` command group does not exist.

- [ ] **Step 6: Add the `m3 extract` command**

In `src/testexplain/cli.py`, create and register a sub-app, then add:

```python
from testexplain.evaluation import extract_review_records

m3_app = typer.Typer()
app.add_typer(m3_app, name="m3")


@m3_app.command()
def extract(report_path: str, output: Path = typer.Option(..., "--output", "-o")):
    """Create a local review queue from a native Playwright JSON report."""
    try:
        records = extract_review_records(report_path)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(code=1)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps([record.model_dump() for record in records], indent=2) + "\n"
    )
    typer.echo(f"Extracted {len(records)} review record(s) into {output}")
```

- [ ] **Step 7: Run focused and full verification**

Run: `uv run pytest tests/test_evaluation.py tests/test_cli.py -q && make test`

Expected: PASS.

- [ ] **Step 8: Commit extraction**

```bash
git add src/testexplain/evaluation.py src/testexplain/cli.py tests/test_evaluation.py tests/test_cli.py
git commit -m "feat: extract M3 review records from Playwright reports"
```

### Task 5: Generate Explicit Gateway Predictions

**Files:**
- Modify: `src/testexplain/evaluation.py`
- Modify: `src/testexplain/cli.py`
- Modify: `tests/test_evaluation.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: Write failing prediction tests with FakeGateway**

Append to `tests/test_evaluation.py`:

```python
import json

from testexplain.evaluation import predict_review_records
from testexplain.gateway import FakeGateway


def test_predict_review_records_rejects_unlabelled_records_before_gateway_call():
    unlabelled = ReviewRecord(
        id="case-1", test_title="test", file="test.ts",
        error_message="error", error_stack="",
    )
    gateway = FakeGateway()

    with pytest.raises(ValueError, match="labelled"):
        predict_review_records([unlabelled], gateway)

    assert gateway.calls == []


def test_predict_review_records_uses_existing_gateway_pipeline():
    gateway = FakeGateway(response=json.dumps({
        "summary": "The assertion expected the wrong value.",
        "suspected_category": "automation bug",
        "severity": 4,
        "evidence": ["Expected payment confirmation"],
        "next_steps": ["Correct the assertion"],
        "confidence": 0.9,
    }))

    predictions = predict_review_records([review_record()], gateway)

    assert predictions == [PredictionRecord(
        id="case-1", suspected_category="automation bug", severity=4,
        confidence=0.9, evidence=["Expected payment confirmation"],
    )]
    assert len(gateway.calls) == 1
    assert "checkout submits" in gateway.calls[0]
```

- [ ] **Step 2: Run prediction tests and verify RED**

Run: `uv run pytest tests/test_evaluation.py -q`

Expected: FAIL because `predict_review_records` does not exist.

- [ ] **Step 3: Implement prediction through the existing gateway seam**

Add imports and this function to `src/testexplain/evaluation.py`:

```python
from testexplain.core import build_prompt, generate_analysis
from testexplain.gateway import Gateway
from testexplain.models import FailureContext


def predict_review_records(
    reviews: list[ReviewRecord], gateway: Gateway
) -> list[PredictionRecord]:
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
```

Do not import concrete providers into `evaluation.py`; that would bypass the gateway seam.

- [ ] **Step 4: Write the failing CLI integration test**

Append to `tests/test_cli.py`:

```python
def test_m3_predict_writes_predictions_with_fake_gateway(tmp_path, monkeypatch):
    review = tmp_path / "review.json"
    review.write_text(json.dumps([{
        "id": "case-1", "test_title": "checkout submits",
        "file": "tests/checkout.spec.ts", "error_message": "Expected confirmation",
        "error_stack": "Error", "expected_category": "automation bug",
        "expected_severity": 4, "expected_unknown": False,
        "label_rationale": "The assertion is wrong.",
    }]))
    output = tmp_path / "predictions.json"

    result = runner.invoke(app, ["m3", "predict", str(review), "--output", str(output), "--fake"])

    assert result.exit_code == 0
    assert json.loads(output.read_text())[0]["id"] == "case-1"
```

- [ ] **Step 5: Run the CLI test and verify RED**

Run: `uv run pytest tests/test_cli.py::test_m3_predict_writes_predictions_with_fake_gateway -q`

Expected: FAIL because `m3 predict` does not exist.

- [ ] **Step 6: Add `m3 predict` with explicit gateway configuration**

In `src/testexplain/cli.py`, add a small JSON loader and command:

```python
from pydantic import ValidationError

from testexplain.evaluation import ReviewRecord, predict_review_records


def _load_review_records(path: Path) -> list[ReviewRecord]:
    data = json.loads(path.read_text())
    if not isinstance(data, list):
        raise ValueError("Review file must contain a JSON list")
    return [ReviewRecord.model_validate(item) for item in data]


@m3_app.command()
def predict(
    review_path: Path,
    output: Path = typer.Option(..., "--output", "-o"),
    fake: bool = False,
):
    """Generate saved predictions from reviewed M3 records."""
    try:
        reviews = _load_review_records(review_path)
        gateway = FakeGateway() if fake else OpenAICompatibleGateway()
        predictions = predict_review_records(reviews, gateway)
    except (FileNotFoundError, json.JSONDecodeError, ValidationError, ValueError, KeyError) as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(code=1)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps([record.model_dump() for record in predictions], indent=2) + "\n"
    )
    typer.echo(f"Generated {len(predictions)} prediction(s) into {output}")
```

The `--fake` option exists only for deterministic CLI tests and dry-run development. M3 acceptance uses the command without `--fake`, which requires `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`.

- [ ] **Step 7: Run focused and full verification**

Run: `uv run pytest tests/test_evaluation.py tests/test_cli.py -q && make test`

Expected: PASS.

- [ ] **Step 8: Commit prediction support**

```bash
git add src/testexplain/evaluation.py src/testexplain/cli.py tests/test_evaluation.py tests/test_cli.py
git commit -m "feat: generate M3 gateway predictions"
```

### Task 6: Calculate the Offline Classification Scorecard

**Files:**
- Modify: `src/testexplain/evaluation.py`
- Modify: `tests/test_evaluation.py`
- Modify: `src/testexplain/cli.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: Write failing metric tests**

Append to `tests/test_evaluation.py`:

```python
from testexplain.evaluation import score_predictions


def test_score_predictions_reports_categories_priority_and_confidence_bands():
    reviews = [
        review_record("case-1"),
        review_record("case-2").model_copy(update={
            "expected_category": "api outage", "expected_severity": 1,
        }),
    ]
    predictions = [
        PredictionRecord(
            id="case-1", suspected_category="automation bug", severity=3,
            confidence=0.9, evidence=["fact"],
        ),
        PredictionRecord(
            id="case-2", suspected_category="network", severity=2,
            confidence=0.6, evidence=["fact"],
        ),
    ]

    scorecard = score_predictions(reviews, predictions)

    assert scorecard["dataset_size"] == 2
    assert scorecard["accuracy"] == 0.5
    assert scorecard["majority_baseline_accuracy"] == 0.5
    assert scorecard["severity_mae"] == 0.5
    assert scorecard["per_category"]["automation bug"]["precision"] == 1.0
    assert scorecard["confidence_bands"]["high"]["case_count"] == 1
    assert scorecard["confidence_bands"]["medium"]["actual_accuracy"] == 0.0
    assert scorecard["confusion_matrix"]["api outage"]["network"] == 1


def test_score_predictions_returns_zero_for_absent_category_denominators():
    scorecard = score_predictions(
        [review_record()],
        [PredictionRecord(
            id="case-1", suspected_category="automation bug", severity=3,
            confidence=0.2, evidence=["fact"],
        )],
    )

    assert scorecard["per_category"]["api outage"] == {
        "precision": 0.0, "recall": 0.0, "f1": 0.0
    }
```

- [ ] **Step 2: Run metric tests and verify RED**

Run: `uv run pytest tests/test_evaluation.py -q`

Expected: FAIL because `score_predictions` does not exist.

- [ ] **Step 3: Implement pure metrics**

Implement `score_predictions(reviews, predictions) -> dict` in `src/testexplain/evaluation.py`. It must call `validate_matching_ids()` first, map predictions by ID, and return JSON-serializable dictionaries with exactly these keys:

```python
{
    "dataset_size": 2,
    "accuracy": 0.5,
    "macro_f1": 0.125,
    "majority_baseline_accuracy": 0.5,
    "unknown_rate": 0.0,
    "severity_mae": 0.5,
    "per_category": {
        "automation bug": {"precision": 1.0, "recall": 1.0, "f1": 1.0},
    },
    "confusion_matrix": {"api outage": {"network": 1}},
    "confidence_bands": {
        "low": {"case_count": 0, "average_confidence": 0.0, "actual_accuracy": 0.0},
        "medium": {"case_count": 1, "average_confidence": 0.6, "actual_accuracy": 0.0},
        "high": {"case_count": 1, "average_confidence": 0.9, "actual_accuracy": 1.0},
    },
}
```

Use `get_args(Category)` for stable category ordering. Compute precision as `true_positive / predicted_as_category`, recall as `true_positive / expected_as_category`, F1 as `2 * precision * recall / (precision + recall)`, and return `0.0` when a denominator is zero. Macro-F1 is the arithmetic mean of F1 over all eight categories. Majority baseline is the largest expected-category count divided by dataset size. Severity MAE is the mean absolute `expected_severity - predicted.severity`.

- [ ] **Step 4: Write the failing score-command test**

Append to `tests/test_cli.py`:

```python
def test_m3_score_prints_offline_json_scorecard(tmp_path):
    review = tmp_path / "review.json"
    prediction = tmp_path / "predictions.json"
    review.write_text(json.dumps([{
        "id": "case-1", "test_title": "checkout submits", "file": "test.ts",
        "error_message": "Expected confirmation", "error_stack": "Error",
        "expected_category": "automation bug", "expected_severity": 4,
        "expected_unknown": False, "label_rationale": "Wrong assertion.",
    }]))
    prediction.write_text(json.dumps([{
        "id": "case-1", "suspected_category": "automation bug", "severity": 4,
        "confidence": 0.9, "evidence": ["Expected confirmation"],
    }]))

    result = runner.invoke(app, ["m3", "score", str(review), str(prediction)])

    assert result.exit_code == 0
    assert json.loads(result.stdout)["accuracy"] == 1.0
```

- [ ] **Step 5: Run the score-command test and verify RED**

Run: `uv run pytest tests/test_cli.py::test_m3_score_prints_offline_json_scorecard -q`

Expected: FAIL because `m3 score` does not exist.

- [ ] **Step 6: Add the offline `m3 score` command**

Add a `_load_prediction_records(path: Path) -> list[PredictionRecord]` helper matching `_load_review_records`, then add:

```python
from testexplain.evaluation import PredictionRecord, score_predictions


@m3_app.command()
def score(review_path: Path, prediction_path: Path):
    """Print an offline scorecard for saved M3 predictions."""
    try:
        scorecard = score_predictions(
            _load_review_records(review_path),
            _load_prediction_records(prediction_path),
        )
    except (FileNotFoundError, json.JSONDecodeError, ValidationError, ValueError) as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps(scorecard, indent=2, sort_keys=True))
```

- [ ] **Step 7: Run focused and full verification**

Run: `uv run pytest tests/test_evaluation.py tests/test_cli.py -q && make test`

Expected: PASS.

- [ ] **Step 8: Commit the offline scorecard**

```bash
git add src/testexplain/evaluation.py src/testexplain/cli.py tests/test_evaluation.py tests/test_cli.py
git commit -m "feat: score M3 classification predictions offline"
```

### Task 7: Produce Native Reports Alongside CTRF

**Files:**
- Modify: `/Users/praveen/Documents/QA/qa-platform-frontend/playwright.config.ts:26-45`

- [ ] **Step 1: Confirm the current CI reporter branch**

Run: `npx playwright test --list --reporter=json` from `/Users/praveen/Documents/QA/qa-platform-frontend`.

Expected: Playwright lists tests and accepts its built-in JSON reporter without changing the configured CTRF reporter.

- [ ] **Step 2: Add the built-in JSON reporter without replacing CTRF**

Change the CI reporter value in `playwright.config.ts` to this exact reporter list:

```ts
reporter: process.env.CI
 ? [
 ['playwright-ctrf-json-reporter', { outputDir: './test-results', screenshot: true, annotations: true }],
 ['json', { outputFile: './test-results/playwright-report.json' }],
 ]
 : [
 // retain the existing local reporters unchanged
 ],
```

Do not remove CTRF, change trace collection, or alter CI workflows in this task. The native report is a second artifact for TestExplain.

- [ ] **Step 3: Format and type-check the QA repository change**

Run these commands from `/Users/praveen/Documents/QA/qa-platform-frontend`:

```bash
npx prettier --write playwright.config.ts
npx prettier --check --ignore-unknown playwright.config.ts
npm run typecheck
git diff --check
```

Expected: all commands exit zero.

- [ ] **Step 4: Run a controlled report-generation check**

Run a known small QA-repository test with the real CI reporter selection, then check that both expected report files are created:

```bash
CI=true ENVIRONMENT=dev COUNTRY=ZM npx playwright test tests/platform/login.spec.ts --project=chromium
```

Expected: the existing CTRF output remains under `test-results/` and `test-results/playwright-report.json` exists and begins with a native Playwright `config` object.

If running this test would create external test data or incur costs, ask the repository owner before Step 4. Do not substitute a raw CI log for the native report.

- [ ] **Step 5: Commit in the QA repository only after its validation passes**

```bash
git add playwright.config.ts
git commit -m "ci: emit native Playwright JSON report"
```

Do not include this external-repository commit in the TestExplain M3 commit sequence.

### Task 8: Document the Workflow and Record Real Viability

**Files:**
- Create: `docs/milestones/M3.md`
- Modify: `README.md:7,122-195`
- Modify: `Makefile:1-23`

- [ ] **Step 1: Write a failing documentation-contract test**

Add this test to `tests/test_cli.py` so the documented command is pinned to a real CLI contract:

```python
def test_m3_command_group_lists_extract_predict_and_score():
    result = runner.invoke(app, ["m3", "--help"])

    assert result.exit_code == 0
    for command in ("extract", "predict", "score"):
        assert command in result.stdout
```

- [ ] **Step 2: Run the command-help test and verify its current result**

Run: `uv run pytest tests/test_cli.py::test_m3_command_group_lists_extract_predict_and_score -q`

Expected: PASS if Tasks 4–6 are complete; otherwise finish those tasks before this documentation task.

- [ ] **Step 3: Add an offline `make m3-score` shortcut**

Add this Makefile target without a default path or any provider call:

```make
.PHONY: m3-score

m3-score:
	uv run testexplain m3 score $(REVIEWS) $(PREDICTIONS)
```

Document that callers provide paths explicitly, for example:

```bash
make m3-score REVIEWS=.local/m3/qa-platform-frontend/review.json PREDICTIONS=.local/m3/qa-platform-frontend/predictions.json
```

- [ ] **Step 4: Write the M3 learning notes**

Create `docs/milestones/M3.md` containing:

```markdown
# M3 - Real Failure Classification: learning notes

## Pipeline

```text
native Playwright report -> extract -> human sanitize and label -> real LLM predict -> offline score
```

## Classification versus training

The LLM is not trained by this workflow. A human label is the expected answer,
and the scorecard measures the configured model and prompt against that answer.

## Guardrails and abstention

`Literal` constrains category names; Pydantic rejects invalid priority values;
`unknown` is an explicit safe answer when evidence cannot justify a cause.
`unknown` always has severity 5, the lowest priority.

## Severity and confidence

Severity is priority from 1 critical to 5 minor. Confidence is evidence strength
from 0.0 to 1.0. They are separate: a possible release blocker can be priority 1
with only medium confidence.

## Metrics

Accuracy is the fraction of exactly correct categories. Precision asks “when we
say this category, how often are we right?” Recall asks “of all real cases in
this category, how many did we find?” F1 balances them. A confusion matrix shows
which true categories were confused with which predictions. A majority baseline
is the accuracy of always guessing the most frequent expected category.

## Confidence bands

For low, medium, and high confidence predictions, compare the model's average
stated confidence with actual accuracy. With fewer than 30 distinct incidents,
this is preliminary diagnostic evidence, not a statistical guarantee.

## Real evaluation result

Record the date, `LLM_MODEL`, prompt version identifier, dataset size, whether
the scorecard is preliminary, command output, errors inspected, and the next
prompt/evidence change only after the deliberate real-gateway run.
```

- [ ] **Step 5: Update README real-repository instructions**

Update the status line to say M3 adds guarded priority classification and a local real-data scorecard. Add a `## M3 - Evaluate Real Playwright Failures` section after M2 containing the following exact process:

```markdown
1. In `qa-platform-frontend`, retain CTRF and configure Playwright's native JSON
 reporter to write `test-results/playwright-report.json` in CI.
2. Extract review records:
   `uv run testexplain m3 extract /path/to/playwright-report.json --output .local/m3/qa-platform-frontend/review.json`
3. Review every record. Remove sensitive values, skip unsafe or duplicate cases,
 and provide `expected_category`, `expected_severity`, `expected_unknown`, and
 `label_rationale` for every retained case.
4. Set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`, then deliberately call
 the real gateway:
   `uv run testexplain m3 predict .local/m3/qa-platform-frontend/review.json --output .local/m3/qa-platform-frontend/predictions.json`
5. Score with no network call:
   `make m3-score REVIEWS=.local/m3/qa-platform-frontend/review.json PREDICTIONS=.local/m3/qa-platform-frontend/predictions.json`

`.local/` is Git-ignored. Never commit raw reports, review records, labels,
predictions, or credentials. This is evaluation, not fine-tuning. CI logs are
not accepted in M3; they require a future dedicated source adapter.
```

- [ ] **Step 6: Run documentation and complete-suite verification**

Run: `uv run pytest tests/test_cli.py::test_m3_command_group_lists_extract_predict_and_score -q && make test && git diff --check`

Expected: PASS with no whitespace errors.

- [ ] **Step 7: Commit TestExplain documentation**

```bash
git add README.md Makefile docs/milestones/M3.md tests/test_cli.py
git commit -m "docs: document M3 real failure evaluation"
```

- [ ] **Step 8: Create the local real-data workspace**

Run from the TestExplain repository:

```bash
mkdir -p .local/m3/qa-platform-frontend
```

Expected: the directory exists and `git status --short` does not list it because `.local/` is ignored.

- [ ] **Step 9: Extract a real native Playwright report**

Run with the report created in Task 7 or another safely available native report:

```bash
uv run testexplain m3 extract \
  "/Users/praveen/Documents/QA/qa-platform-frontend/test-results/playwright-report.json" \
  --output .local/m3/qa-platform-frontend/review.json
```

Expected: an unlabelled JSON review queue containing every unexpected failed attempt. Do not run prediction yet.

- [ ] **Step 10: Manually sanitize and label the review queue**

For each retained distinct incident in `.local/m3/qa-platform-frontend/review.json`:

1. Replace credentials, account identifiers, personal data, internal hostnames,
   private URLs, and proprietary implementation details in `error_message` and
   `error_stack`.
2. Remove duplicate retries of the same underlying incident from the file.
3. Set one stable existing `expected_category` value.
4. Set `expected_severity` from 1 critical through 5 minor.
5. Set `expected_unknown` to `true` only when category is `unknown`.
6. Write a concise `label_rationale` explaining the evidence behind the human label.

Keep collecting normal-run failures until there are 30 distinct labelled incidents. If there are fewer, keep the valid smaller file and mark the first scorecard preliminary.

- [ ] **Step 11: Deliberately run the real-LLM prediction command**

Check that your `.env` contains `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`, then run without `--fake`:

```bash
uv run testexplain m3 predict \
  .local/m3/qa-platform-frontend/review.json \
  --output .local/m3/qa-platform-frontend/predictions.json
```

Expected: one saved prediction per review ID. If validation fails, fix the local review records and retry; if the model output remains invalid after existing retries, record the error in `docs/milestones/M3.md` and inspect the prompt before another paid run.

- [ ] **Step 12: Generate and inspect the offline scorecard**

Run:

```bash
make m3-score REVIEWS=.local/m3/qa-platform-frontend/review.json PREDICTIONS=.local/m3/qa-platform-frontend/predictions.json
```

Expected: JSON containing dataset size, accuracy, macro-F1, per-category metrics, confusion matrix, majority baseline, unknown rate, severity MAE, and all three confidence bands. Inspect each incorrect category, priority mismatch, and high-confidence mistake against its `label_rationale`.

- [ ] **Step 13: Record the real result without committing company data**

Add a result section to `docs/milestones/M3.md` with only aggregate, non-sensitive information:

```markdown
### First `qa-platform-frontend` viability run

- Date: YYYY-MM-DD
- Model: value of `LLM_MODEL`
- Prompt version: `m3-v1`
- Distinct labelled incidents: N
- Status: preliminary when N < 30; otherwise initial scorecard
- Category accuracy: value from the offline scorecard
- Macro-F1: value from the offline scorecard
- Majority baseline accuracy: value from the offline scorecard
- Severity MAE: value from the offline scorecard
- Confidence-band observation: one aggregate statement
- Reviewed mistakes and next action: one non-sensitive aggregate statement
```

Do not paste review-record content, predictions, raw errors, URLs, identifiers, or credentials into this committed document.

- [ ] **Step 14: Run final M3 verification and commit aggregate results**

Run: `make test && git diff --check && git status --short`

Expected: tests pass, no whitespace errors, and `.local/` is absent from status. Then commit only the aggregate M3 note:

```bash
git add docs/milestones/M3.md
git commit -m "docs: record M3 viability scorecard"
```

Do not claim that M3 beats the majority baseline unless the printed scorecard provides that evidence. If the score is lower, record it honestly and create a follow-up design task for the observed failure pattern.
