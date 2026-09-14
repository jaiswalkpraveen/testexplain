# M2 Task 12 — Multipart Bundle Upload Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `POST /analyze-bundle` (multipart ZIP upload, 50 MiB raw cap) and a ZIP picker in the web UI, reusing the existing Task 10 analysis pipeline.

**Architecture:** A new FastAPI endpoint streams the upload to a temp `.zip`, enforces the raw size limit while streaming, selects the gateway exactly like `POST /analyze`, and delegates to `analyze_report`, which already handles ZIP bundles safely via `load_input`. The UI adds a second file picker posting `FormData`.

**Tech Stack:** FastAPI `UploadFile`/`Form` (needs `python-multipart`), pytest + `TestClient`, vanilla JS UI.

Spec: `docs/superpowers/specs/2026-08-16-m2-multipart-bundle-upload-design.md`

---

### Task 1: Multipart endpoint `POST /analyze-bundle`

**Files:**
- Modify: `src/testexplain/api.py`
- Test: `tests/test_api.py`
- Modify: `pyproject.toml` + `uv.lock` (via `uv add python-multipart` — user approved)

- [ ] **Step 1: Add the dependency (user-approved)**

Run: `uv add python-multipart`
Expected: `pyproject.toml` gains `python-multipart`, `uv.lock` updated.

- [ ] **Step 2: Write failing tests**

Add to `tests/test_api.py` (helpers build a real bundle with `create_bundle`):

```python
import io
import json
import zipfile

from testexplain.ingestion.package import create_bundle


def _native_report(attachments=None):
    return {
        "config": {},
        "errors": [],
        "stats": {},
        "suites": [
            {
                "title": "checkout.spec.ts",
                "file": "checkout.spec.ts",
                "suites": [],
                "specs": [
                    {
                        "title": "user checks out",
                        "file": "checkout.spec.ts",
                        "line": 4,
                        "column": 2,
                        "tests": [
                            {
                                "projectName": "chromium",
                                "expectedStatus": "passed",
                                "status": "unexpected",
                                "results": [
                                    {
                                        "status": "failed",
                                        "retry": 0,
                                        "error": {"message": "boom"},
                                        "attachments": attachments or [],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


def _build_bundle(tmp_path):
    artifact = tmp_path / "trace.zip"
    artifact.write_bytes(b"not a real trace")
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(_native_report(
        [{"name": "trace", "contentType": "application/zip", "path": "trace.zip"}]
    )))
    result = create_bundle(report_path, tmp_path / "bundle.zip")
    return result.output_path.read_bytes()


def test_analyze_bundle_with_fake_gateway(tmp_path):
    client = TestClient(app)
    response = client.post(
        "/analyze-bundle",
        files={"bundle": ("bundle.zip", _build_bundle(tmp_path), "application/zip")},
        data={"fake": "true"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data) == 1
    assert data[0]["test_title"] == "user checks out"
    assert "FAKE:" in data[0]["summary"]


def test_analyze_bundle_rejects_non_zip():
    client = TestClient(app)
    response = client.post(
        "/analyze-bundle",
        files={"bundle": ("bundle.zip", b"not a zip", "application/zip")},
        data={"fake": "true"},
    )
    assert response.status_code == 422


def test_analyze_bundle_rejects_oversized_upload():
    client = TestClient(app)
    oversized = b"0" * (50 * 1024 * 1024 + 1)
    response = client.post(
        "/analyze-bundle",
        files={"bundle": ("bundle.zip", oversized, "application/zip")},
        data={"fake": "true"},
    )
    assert response.status_code == 413


def test_analyze_bundle_rejects_missing_api_key(tmp_path):
    client = TestClient(app)
    response = client.post(
        "/analyze-bundle",
        files={"bundle": ("bundle.zip", _build_bundle(tmp_path), "application/zip")},
        data={"fake": "false"},
    )
    assert response.status_code == 422
    assert "api_key is required" in response.json()["detail"]
```

- [ ] **Step 3: Run tests, verify they fail**

Run: `uv run pytest tests/test_api.py -q`
Expected: new tests fail with 404 (`/analyze-bundle` not registered); existing tests pass.

- [ ] **Step 4: Implement the endpoint**

In `src/testexplain/api.py`:

```python
from fastapi import FastAPI, File, Form, HTTPException, UploadFile

MAX_BUNDLE_UPLOAD_BYTES = 50 * 1024 * 1024
_UPLOAD_CHUNK_BYTES = 1024 * 1024


@app.post("/analyze-bundle", response_model=list[FailureAnalysis])
async def analyze_bundle(
    bundle: UploadFile = File(...),
    api_key: str | None = Form(None),
    base_url: str | None = Form(None),
    model: str | None = Form(None),
    fake: bool = Form(False),
) -> list[FailureAnalysis]:
    if fake:
        gateway = FakeGateway()
    else:
        if not api_key:
            raise HTTPException(
                status_code=422,
                detail="api_key is required when fake is false.",
            )
        gateway = OpenAICompatibleGateway(
            api_key=api_key, base_url=base_url, model=model,
        )

    path = await _write_tmp_bundle(bundle)
    try:
        return analyze_report(path, gateway)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    finally:
        os.unlink(path)


async def _write_tmp_bundle(bundle: UploadFile) -> str:
    fd, path = tempfile.mkstemp(suffix=".zip", prefix="testlens-")
    total = 0
    try:
        with os.fdopen(fd, "wb") as f:
            while chunk := await bundle.read(_UPLOAD_CHUNK_BYTES):
                total += len(chunk)
                if total > MAX_BUNDLE_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="Bundle exceeds the 50 MiB upload limit.",
                    )
                f.write(chunk)
    except BaseException:
        os.unlink(path)
        raise
    return path
```

Note: gateway selection must stay identical to `analyze_post`; if extracting a
shared helper keeps both call sites smaller, do it, otherwise duplicate the
six lines.

- [ ] **Step 5: Run tests, verify they pass**

Run: `uv run pytest tests/test_api.py -q`
Expected: all pass.

### Task 2: ZIP picker in the web UI

**Files:**
- Modify: `src/testexplain/static/index.html`
- Test: `tests/test_api.py`

- [ ] **Step 1: Write failing test**

```python
def test_index_offers_zip_upload():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert 'accept=".zip"' in response.text
    assert "/analyze-bundle" in response.text
```

- [ ] **Step 2: Run test, verify it fails**

Run: `uv run pytest tests/test_api.py::test_index_offers_zip_upload -q`
Expected: FAIL on the `accept=".zip"` assertion.

- [ ] **Step 3: Implement the UI change**

In the "Playwright report" card, add a `.zip` picker next to the `.json` one and
track the selected ZIP in a JS variable. Selecting a ZIP clears `reportText` and
the JSON picker; typing/choosing JSON clears the ZIP selection. On submit, if a
ZIP is selected, build `FormData` with `bundle` plus any non-empty
`api_key`/`base_url`/`model` values and `fetch("/analyze-bundle", ...)`;
otherwise keep the existing JSON `POST /analyze` path. Reuse the existing
loading/error/result rendering unchanged.

- [ ] **Step 4: Run tests, verify they pass**

Run: `uv run pytest tests/test_api.py -q`
Expected: all pass.

### Task 3: Docs and full verification

**Files:**
- Modify: `docs/milestones/M2.md`

- [ ] **Step 1: Append Task 12 learning notes** — multipart form data, raw
transport limit vs extraction limits, streaming to temp file with cleanup,
FastAPI `UploadFile`/`Form`, and the unchanged gateway seam.

- [ ] **Step 2: Full verification**

Run: `make test` (expect all green), `git diff --check` (clean).
