"""Provider failures must not crash the public analysis endpoints or leak secrets."""

import io
import zipfile
from pathlib import Path

import anthropic
import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from testexplain.api import app


@pytest.mark.parametrize("endpoint", ["/analyze", "/analyze-bundle"])
@pytest.mark.parametrize("provider", ["openai", "anthropic"])
@pytest.mark.parametrize(
    "failure, expected_status, hint",
    [
        (401, 502, "credentials"),
        (403, 502, "permission"),
        (429, 502, "rate limit"),
        (502, 502, "unavailable"),
        ("connection", 502, "unreachable"),
        ("timeout", 504, "timed out"),
    ],
)
def test_provider_failure_returns_safe_actionable_error(
    monkeypatch, endpoint, provider, failure, expected_status, hint
):
    sdk = openai if provider == "openai" else anthropic
    client_name = "OpenAI" if provider == "openai" else "Anthropic"
    real_client = getattr(sdk, client_name)

    def respond(request):
        if failure == "connection":
            raise httpx.ConnectError("private upstream hostname", request=request)
        if failure == "timeout":
            raise httpx.ReadTimeout("private upstream hostname", request=request)
        return httpx.Response(
            failure,
            json={
                "error": {
                    "message": "private provider detail secret-token",
                    "code": "model_not_allowed",
                }
            },
        )

    def client(**kwargs):
        return real_client(
            **kwargs,
            max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(respond)),
        )

    monkeypatch.setattr(sdk, client_name, client)
    report = Path("src/testexplain/static/samples/checkout-report.json").read_text()
    config = {
        "provider": provider,
        "api_key": "test-private-key",
        "model": "test-model",
    }
    with TestClient(app, raise_server_exceptions=False) as browser:
        if endpoint == "/analyze":
            response = browser.post(endpoint, json={"report": report, **config})
        else:
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("report.json", report)
            response = browser.post(
                endpoint,
                data=config,
                files={"bundle": ("report.zip", archive.getvalue(), "application/zip")},
            )
    assert response.status_code == expected_status
    assert hint in response.json()["detail"].lower()
    assert "private" not in response.text
    assert "secret-token" not in response.text
    assert "test-model" not in response.text
