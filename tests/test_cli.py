import json
import zipfile
from pathlib import Path

from typer.testing import CliRunner

from testexplain.cli import app

FIXTURE = Path(__file__).parent / "fixtures" / "sample_report.json"

runner = CliRunner()


def test_m3_extract_does_not_overwrite_existing_review(tmp_path):
    report = write_report(tmp_path / "report.json", "missing.zip")
    output = tmp_path / "review.json"
    output.write_text("human reviewed work")
    result = runner.invoke(app, ["m3", "extract", str(report), "-o", str(output)])
    assert result.exit_code == 1
    assert "already exists" in result.output
    assert output.read_text() == "human reviewed work"


def test_m3_command_group_lists_extract_predict_and_score():
    result = runner.invoke(app, ["m3", "--help"])
    assert result.exit_code == 0
    for command in ("extract", "predict", "score"):
        assert command in result.stdout


def test_m3_predict_rejects_existing_output_before_gateway(tmp_path, monkeypatch):
    def forbidden_gateway():
        raise AssertionError("Must not construct a gateway for an existing output")

    monkeypatch.setattr("testexplain.cli.OpenAICompatibleGateway", forbidden_gateway)
    review = tmp_path / "review.json"
    review.write_text("[]")
    output = tmp_path / "predictions.json"
    output.write_text("saved predictions")
    result = runner.invoke(app, ["m3", "predict", str(review), "-o", str(output)])
    assert result.exit_code == 1
    assert "already exists" in result.output
    assert output.read_text() == "saved predictions"


def test_m3_score_prints_offline_json_scorecard(tmp_path, monkeypatch):
    def forbidden_gateway(*args, **kwargs):
        raise AssertionError("Offline scoring must not create a gateway")

    monkeypatch.setattr("testexplain.cli.OpenAICompatibleGateway", forbidden_gateway)
    review = tmp_path / "review.json"
    predictions = tmp_path / "predictions.json"
    review.write_text(
        json.dumps(
            [
                {
                    "id": "case-1",
                    "test_title": "checkout submits",
                    "file": "test.ts",
                    "error_message": "Expected confirmation",
                    "expected_category": "automation bug",
                    "expected_severity": 4,
                    "expected_unknown": False,
                    "label_rationale": "Wrong assertion.",
                }
            ]
        )
    )
    predictions.write_text(
        json.dumps(
            [
                {
                    "id": "case-1",
                    "suspected_category": "automation bug",
                    "severity": 4,
                    "confidence": 0.9,
                    "evidence": ["Expected confirmation"],
                }
            ]
        )
    )
    result = runner.invoke(app, ["m3", "score", str(review), str(predictions)])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["accuracy"] == 1.0


def test_m3_predict_writes_predictions_with_fake_gateway(tmp_path):
    review = tmp_path / "review.json"
    review.write_text(
        json.dumps(
            [
                {
                    "id": "case-1",
                    "test_title": "checkout submits",
                    "file": "tests/checkout.spec.ts",
                    "error_message": "Expected confirmation",
                    "expected_category": "automation bug",
                    "expected_severity": 4,
                    "expected_unknown": False,
                    "label_rationale": "The assertion is wrong.",
                }
            ]
        )
    )
    output = tmp_path / "nested" / "predictions.json"
    result = runner.invoke(
        app, ["m3", "predict", str(review), "--output", str(output), "--fake"]
    )
    assert result.exit_code == 0, result.output
    assert json.loads(output.read_text())[0]["id"] == "case-1"


def test_m3_predict_rejects_non_list_review_file(tmp_path):
    review = tmp_path / "review.json"
    review.write_text("{}")
    output = tmp_path / "predictions.json"
    result = runner.invoke(
        app, ["m3", "predict", str(review), "--output", str(output), "--fake"]
    )
    assert result.exit_code == 1
    assert "JSON list" in result.output
    assert not output.exists()


def test_m3_extract_writes_unlabelled_review_queue(tmp_path):
    report = write_report(tmp_path / "report.json", "missing.trace.zip")
    output = tmp_path / "nested" / "review.json"
    result = runner.invoke(app, ["m3", "extract", str(report), "--output", str(output)])
    assert result.exit_code == 0, result.output
    records = json.loads(output.read_text())
    assert len(records) == 1
    assert records[0]["expected_category"] is None


def write_report(path: Path, attachment_path: str) -> Path:
    path.write_text(
        json.dumps(
            {
                "config": {},
                "suites": [
                    {
                        "title": "root",
                        "specs": [
                            {
                                "title": "failed example",
                                "tests": [
                                    {
                                        "expectedStatus": "passed",
                                        "results": [
                                            {
                                                "status": "failed",
                                                "duration": 1000,
                                                "error": {
                                                    "message": "expected true to be false",
                                                    "stack": "Error: expected true to be false",
                                                },
                                                "attachments": [
                                                    {
                                                        "name": "trace",
                                                        "path": attachment_path,
                                                    }
                                                ],
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                        "suites": [],
                    }
                ],
                "errors": [],
                "stats": {},
            }
        )
    )
    return path


def test_analyze_command_prints_explanation_with_fake_gateway():
    result = runner.invoke(app, ["analyze", str(FIXTURE), "--fake"])

    # Command exited cleanly.
    assert result.exit_code == 0
    # The failing test's title shows up in the printed output.
    assert "user sees dashboard after login" in result.stdout
    # The fake gateway's canned explanation is printed too.
    assert "FAKE:" in result.stdout


def test_bundle_command_creates_bundle_and_reports_artifact_count(tmp_path):
    artifact = tmp_path / "trace.zip"
    artifact.write_bytes(b"not a real trace")
    report = write_report(tmp_path / "report.json", artifact.name)
    output = tmp_path / "bundle.zip"

    result = runner.invoke(app, ["bundle", str(report), "--output", str(output)])

    assert result.exit_code == 0
    assert output.is_file()
    with zipfile.ZipFile(output) as bundle:
        assert bundle.namelist() == ["report.json", "artifacts/000-trace.zip"]
    assert result.stdout == f"Bundled 1 artifacts into {output}\n"
    assert result.stderr == ""


def test_bundle_command_warns_for_missing_artifact_but_succeeds(tmp_path):
    report = write_report(tmp_path / "report.json", "missing.zip")
    output = tmp_path / "bundle.zip"

    result = runner.invoke(app, ["bundle", str(report), "--output", str(output)])

    assert result.exit_code == 0
    assert output.is_file()
    assert result.stdout == f"Bundled 0 artifacts into {output}\n"
    assert (
        result.stderr
        == "Warning: Attachment 'trace' path 'missing.zip' does not exist\n"
    )


def test_bundle_command_reports_missing_report_as_hard_error(tmp_path):
    output = tmp_path / "bundle.zip"

    result = runner.invoke(
        app, ["bundle", str(tmp_path / "missing.json"), "--output", str(output)]
    )

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.startswith("Error: Report file does not exist:")


def test_bundle_command_reports_non_native_json_as_hard_error(tmp_path):
    report = tmp_path / "invalid.json"
    report.write_text("not valid JSON")
    output = tmp_path / "bundle.zip"

    result = runner.invoke(app, ["bundle", str(report), "--output", str(output)])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: Input must be a native Playwright JSON report\n"


def test_bundle_command_reports_valid_but_non_native_json_as_hard_error(tmp_path):
    report = tmp_path / "invalid.json"
    report.write_text("{}")
    output = tmp_path / "bundle.zip"

    result = runner.invoke(app, ["bundle", str(report), "--output", str(output)])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: Input must be a native Playwright JSON report\n"


def test_analyze_command_accepts_bundle_with_fake_gateway(tmp_path):
    artifact = tmp_path / "trace.zip"
    artifact.write_bytes(b"not a real trace")
    report = write_report(tmp_path / "report.json", artifact.name)
    bundle = tmp_path / "bundle.zip"

    bundle_result = runner.invoke(app, ["bundle", str(report), "--output", str(bundle)])
    result = runner.invoke(app, ["analyze", str(bundle), "--fake"])

    assert bundle_result.exit_code == 0
    assert result.exit_code == 0
    assert "FAKE:" in result.stdout
