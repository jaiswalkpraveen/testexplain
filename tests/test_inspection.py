"""Import inspection must be useful without a model or a provider key."""

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from testexplain.api import app


def report_with_retry():
    return {
        "config": {},
        "errors": [],
        "stats": {"expected": 1, "unexpected": 0, "flaky": 1, "skipped": 1},
        "suites": [
            {
                "title": "suite",
                "specs": [
                    {
                        "title": "checkout",
                        "file": "checkout.spec.ts",
                        "tests": [
                            {
                                "projectName": "chrome",
                                "status": "flaky",
                                "expectedStatus": "passed",
                                "results": [
                                    {
                                        "status": "failed",
                                        "retry": 0,
                                        "error": {"message": "HTTP 302"},
                                    },
                                    {"status": "passed", "retry": 1},
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_inspection_returns_attempts_without_a_gateway_or_quota(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Inspection must not spend quota or call a model")

    monkeypatch.setattr("testexplain.api._gateway_for_request", forbidden)
    monkeypatch.setattr("testexplain.api._consume_demo_quota", forbidden)
    response = TestClient(app).post(
        "/inspect", json={"report": json.dumps(report_with_retry())}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["failed_attempt_count"] == 1
    assert data["report_error_count"] == 0
    assert data["attempts"][0]["test_title"] == "checkout"
    assert data["attempts"][0]["error_message"] == "HTTP 302"
    assert data["attempts"][0]["project"] == "chrome"
    assert data["attempts"][0]["flaky"] is True
    assert data["attempts"][0]["retry"] == 0


@pytest.mark.parametrize(
    "report",
    [
        "not JSON",
        "[]",
        '{"rows": []}',
        '{"config": {}, "errors": [], "stats": {}, "suites": [null]}',
    ],
)
def test_inspection_rejects_non_native_or_malformed_reports_with_recovery(report):
    response = TestClient(app).post("/inspect", json={"report": report})
    assert response.status_code == 422
    assert "native Playwright JSON" in response.json()["detail"]
    assert "--reporter=json" in response.json()["detail"]


def test_inspection_exposes_run_errors_instead_of_claiming_all_passed():
    report = {
        "config": {},
        "suites": [],
        "errors": [{"message": "Setup failed"}],
        "stats": {},
    }
    response = TestClient(app).post("/inspect", json={"report": json.dumps(report)})
    assert response.status_code == 200
    assert response.json()["failed_attempt_count"] == 0
    assert response.json()["report_error_count"] == 1


def test_bundle_inspection_uses_safe_reader_without_model(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Inspection must not call a model")

    monkeypatch.setattr("testexplain.api._gateway_for_request", forbidden)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("report.json", json.dumps(report_with_retry()))
    response = TestClient(app).post(
        "/inspect-bundle",
        files={"bundle": ("bundle.zip", archive.getvalue(), "application/zip")},
    )
    assert response.status_code == 200
    assert response.json()["failed_attempt_count"] == 1


def test_inspection_enforces_report_body_limit():
    response = TestClient(app).post(
        "/inspect",
        json={"report": "{}"},
        headers={"Content-Length": str(11 * 1024 * 1024)},
    )
    assert response.status_code == 413


def test_bundle_inspection_rejects_unsafe_archive():
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("../report.json", json.dumps(report_with_retry()))
    response = TestClient(app).post(
        "/inspect-bundle",
        files={"bundle": ("bundle.zip", archive.getvalue(), "application/zip")},
    )
    assert response.status_code == 422


def test_bundle_inspection_rejects_non_list_run_errors():
    report = report_with_retry()
    report["errors"] = {"message": "bad shape"}
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("report.json", json.dumps(report))
    response = TestClient(app).post(
        "/inspect-bundle",
        files={"bundle": ("bundle.zip", archive.getvalue(), "application/zip")},
    )
    assert response.status_code == 422
    assert "errors" in response.json()["detail"]
