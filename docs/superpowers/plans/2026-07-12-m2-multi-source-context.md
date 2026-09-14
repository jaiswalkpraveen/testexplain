# M2 Multi-Source Context Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Correlate trace, console, and network evidence per failed Playwright attempt into a token-budgeted prompt so verdicts cite specific temporal evidence.

**Architecture:** Use a staged pipeline: safe input reader, attempt-aware report parser, trace/HAR adapters, normalized evidence assembler, and prompt builder. Preserve report-only entry points as compatibility wrappers.

**Tech Stack:** Python 3.11+, Pydantic, standard-library `json`/`zipfile`, FastAPI, Typer, pytest, FakeGateway; `python-multipart` only after user approval.

---

### Task 1: Evidence and attempt models

**Files:** modify `src/testexplain/models.py`, `tests/test_models.py`; create/update `docs/milestones/M2.md`.

- [ ] Write failing tests for `Evidence`, `Attachment`, stable attempt identity, flaky outcome, and backward-compatible `FailureContext`.
- [ ] Run `uv run pytest tests/test_models.py -v` and verify failure because models are absent.
- [ ] Add the minimal typed Pydantic models and computed identity/outcome properties.
- [ ] Re-run model tests and the full suite.
- [ ] Explain normalization and provenance in M2 notes.

### Task 2: Recursive attempt-aware report ingestion

**Files:** modify `src/testexplain/ingestion/playwright.py`, `tests/test_ingestion.py`.

- [ ] Add failing tests for nested suites, project variants, retries, eventual pass, expected failures, result ordinals, report output, and result-level attachments.
- [ ] Verify RED with the ingestion test module.
- [ ] Implement `parse_attempts` and retain `parse_report` as a compatibility mapping.
- [ ] Verify focused and full tests.

### Task 3: Safe report/bundle input

**Files:** create `src/testexplain/ingestion/bundle.py`, `tests/test_bundle.py`.

- [ ] Add failing tests for report input, bundle report discovery, attachment resolution, base64 bodies, missing files, traversal, member-count, member-size, and total-size rejection.
- [ ] Verify RED.
- [ ] Implement `LoadedInput` with safe standard-library ZIP access and explicit warnings.
- [ ] Verify focused and full tests.

### Task 4: Trace actions

**Files:** create `src/testexplain/sources/__init__.py`, `src/testexplain/sources/trace.py`, `tests/test_trace.py`.

- [ ] Build tiny ZIP fixtures in tests and test `before`/`log`/`after`, combined actions, multiple prefixes, version rejection, malformed JSONL, and wall-time conversion.
- [ ] Verify RED.
- [ ] Implement the minimal version-aware trace action adapter.
- [ ] Verify focused and full tests.

### Task 5: Trace console and output

**Files:** modify `src/testexplain/sources/trace.py`, `tests/test_trace.py`.

- [ ] Add failing tests for console severity/location, page errors, stdout/stderr, and base64 output.
- [ ] Verify RED, implement minimal parsing, then verify GREEN and full suite.

### Task 6: Trace network

**Files:** modify `src/testexplain/sources/trace.py`, `tests/test_trace.py`.

- [ ] Add failing tests for `resource-snapshot`, transport failures, 5xx/4xx/2xx severity, URL sanitation, timing, and resource type.
- [ ] Verify RED, implement minimal parsing, then verify GREEN and full suite.

### Task 7: HAR adapter

**Files:** create `src/testexplain/sources/har.py`, `tests/test_har.py`.

- [ ] Add failing tests for plain HAR, HAR ZIP, missing timings, external body members, and 500-character failed-body previews.
- [ ] Verify RED.
- [ ] Implement the HAR 1.2 subset without a third-party parser.
- [ ] Verify focused and full tests.

### Task 8: Redaction

**Files:** create `src/testexplain/assembly/__init__.py`, `src/testexplain/assembly/redact.py`, `tests/test_redact.py`.

- [ ] Add failing tests for authorization, cookies, API keys, query secrets, JSON password/token/secret fields, and ordinary text.
- [ ] Verify RED.
- [ ] Implement compiled deterministic redaction patterns.
- [ ] Verify focused and full tests.

### Task 9: Evidence assembly and budgeting

**Files:** create `src/testexplain/assembly/budget.py`, `src/testexplain/assembly/assembler.py`, `tests/test_budget.py`, `tests/test_assembler.py`.

- [ ] Add failing tests for `ceil(chars/4)`, section targets, spare-capacity reuse, truncation metadata, request deduplication, severity/temporal ranking, redaction-before-output, and partial artifact failures.
- [ ] Verify RED.
- [ ] Implement `AssembledEvidence`, deterministic ranking/deduplication, and a 4,000-token evidence selector.
- [ ] Verify focused and full tests.

### Task 10: Prompt and orchestration

**Files:** modify `src/testexplain/core.py`, `src/testexplain/models.py`, `tests/test_core.py`.

- [ ] Add failing tests for project/retry/flaky identity, evidence sections, truncation/warnings, one analysis per failed attempt, and report-only compatibility.
- [ ] Verify RED.
- [ ] Implement `analyze_input`; keep `analyze_report` as its wrapper and preserve the M1 output contract.
- [ ] Verify focused and full tests.

### Task 11: CLI bundle packaging

**Files:** modify `src/testexplain/cli.py`, create `src/testexplain/ingestion/package.py`, modify `tests/test_cli.py`.

- [ ] Add failing tests for analyzing ZIP input and `testexplain bundle REPORT --output BUNDLE`, rewritten paths, and missing-artifact warnings.
- [ ] Verify RED.
- [ ] Implement deterministic package generation from report attachment links.
- [ ] Verify focused and full tests.

### Task 12: Multipart API and browser UI

**Files:** modify `pyproject.toml`, `requirements.txt`, `src/testexplain/api.py`, `src/testexplain/static/index.html`, `tests/test_api.py`.

- [ ] After explicit install approval, add `python-multipart` consistently.
- [ ] Add failing tests for multipart fake analysis, invalid ZIP, upload limit, and old endpoints.
- [ ] Verify RED.
- [ ] Implement `POST /analyze-bundle` and optional ZIP UI input.
- [ ] Verify focused and full tests.

### Task 13: Real fixtures, ablation evaluation, and user documentation

**Files:** add sanitized files under `tests/fixtures/m2/`; create `tests/test_ablation.py`, `docs/guides/collecting-artifacts.md`, `docs/milestones/M2.md`; modify `README.md`.

- [ ] Add sanitized real fixtures supplied by the user plus small edge fixtures.
- [ ] Test report-only vs trace vs trace+HAR prompt evidence using FakeGateway.
- [ ] Document exact Playwright JSON reporter, trace, HAR attachment, artifact locations, bundling, validation, and troubleshooting.
- [ ] Complete M2 Python/AI learning notes from first principles.
- [ ] Run `make test` and all configured lint/typecheck commands; report any unavailable command.

No commits or pushes occur unless the user explicitly requests them.
