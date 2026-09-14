# M2 Task 13 Fixtures And Ablation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish M2 with deterministic production-shaped artifacts, prompt ablation coverage, and exact user documentation for collecting and bundling Playwright evidence.

**Architecture:** Keep application behavior unchanged. Add a small native Playwright-shaped report, trace ZIP, and HAR fixture; exercise the existing `analyze_input()` pipeline with controlled artifact availability; document the same report/bundle flow exposed by the CLI and API.

**Tech Stack:** JSON, JSONL, HAR 1.2, ZIP, pytest, `FakeGateway`, Markdown, existing TestExplain CLI/API.

---

### Task 1: Add sanitized M2 fixtures

**Files:**
- Create: `tests/fixtures/m2/checkout-report.json`
- Create: `tests/fixtures/m2/checkout.har`
- Create: `tests/fixtures/m2/missing-trace-report.json`
- Create: `tests/fixtures/m2/checkout.trace.zip`

- [ ] **Step 1: Add the native report fixture**

Create one failed Chromium result with a report timeout, stdout/stderr, and two relative attachment records named `checkout.trace.zip` and `checkout.har`. Use fictional `shop.test` data and timestamps around `2026-08-17T10:00:00Z`.

- [ ] **Step 2: Add the HAR fixture**

Create a HAR 1.2 document with one `POST https://shop.test/api/checkout` entry, status `503`, status text `Service Unavailable`, a short fictional JSON response body, and `startedDateTime` immediately before the report timeout.

- [ ] **Step 3: Add the trace stream source**

Create schema-v8 JSONL containing `context-options`, a successful navigation action, a checkout action, and a paired `.network` resource snapshot for the same 503 request. Use the trace clock anchor expected by `_wall_timestamp()` so the resulting evidence has a deterministic timestamp.

- [ ] **Step 4: Package the trace stream as a ZIP**

Build `checkout.trace.zip` with stable member names such as `0-trace.trace` and `0-trace.network`, then remove only the temporary source files used to create the archive. Confirm the archive contains no absolute paths or secrets.

- [ ] **Step 5: Add the missing-artifact report**

Create a valid native report with one failed attempt whose only attachment points to `missing.trace.zip`, which is intentionally absent.

- [ ] **Step 6: Inspect fixture shape**

Run:

```bash
uv run python -c "import json; from pathlib import Path; from testexplain.ingestion.playwright import parse_attempts; p=Path('tests/fixtures/m2/checkout-report.json'); print(len(parse_attempts(p))); print(json.loads(p.read_text())['suites'][0]['specs'][0]['tests'][0]['results'][0]['attachments'])"
unzip -l tests/fixtures/m2/checkout.trace.zip
```

Expected: one parsed failed attempt, two attachment records, and exactly the intended trace members.

### Task 2: Write failing ablation tests

**Files:**
- Create: `tests/test_ablation.py`

- [ ] **Step 1: Add a shared valid fake response and fixture-copy helper**

Use `FakeGateway(response=...)`, `tmp_path`, `shutil.copy`, and JSON path rewriting. Each scenario must use a fresh temporary directory so an artifact from one scenario cannot leak into another.

- [ ] **Step 2: Add the report-only assertion**

Copy only the report, rewrite its attachment paths to names that do not exist, call `analyze_input(report, gateway)`, and assert one result, the timeout in `gateway.calls[0]`, no `[trace]`/`[har]` evidence lines, and a missing-artifact warning.

- [ ] **Step 3: Add the report-plus-trace assertion**

Copy the report and trace only, call the pipeline, and assert the prompt retains the timeout, contains a trace action marker, contains `[trace]`, and contains `503 Service Unavailable`.

- [ ] **Step 4: Add the report-plus-trace-plus-HAR assertion**

Copy all three primary fixtures, call the pipeline, and assert the prompt contains both `[trace]` and `[har]`, the checkout request, the 503 status, and timestamp/duration markers from the network evidence.

- [ ] **Step 5: Add the missing-artifact behavior assertion**

Run `missing-trace-report.json` with `FakeGateway` and assert analysis succeeds while the captured prompt includes the unresolved attachment warning.

- [ ] **Step 6: Run the focused tests to establish RED**

Run:

```bash
uv run pytest tests/test_ablation.py -v
```

Expected: tests fail only because the fixture files do not yet exist or the fixture references do not yet match the test setup. Fix fixture/test data, not production code.

### Task 3: Verify the ablation tests against existing production code

**Files:**
- Modify only `tests/test_ablation.py` if fixture details require adjustment.

- [ ] **Step 1: Run the focused suite after fixtures exist**

Run `uv run pytest tests/test_ablation.py -v` and expect all ablation cases to pass without changing `src/testexplain`.

- [ ] **Step 2: Inspect captured prompts manually through assertions**

Ensure report-only has no source labels, trace adds trace provenance, and combined evidence preserves both provenance labels after redaction, ranking, deduplication, and token budgeting.

- [ ] **Step 3: Commit the fixture and test task**

```bash
git add tests/fixtures/m2 tests/test_ablation.py
git commit -m "test: add M2 evidence ablation fixtures"
```

### Task 4: Document artifact collection and operations

**Files:**
- Create: `docs/guides/collecting-artifacts.md`

- [ ] **Step 1: Document Playwright configuration**

Show a concrete `playwright.config` JSON reporter configuration and a test/context setup for retaining failure traces and recording a HAR. Explain that the report must be native Playwright JSON and that artifact paths must be available relative to the report.

- [ ] **Step 2: Document generated locations and attachment relationships**

Show an example directory tree and explain that TestExplain follows attachment records on the specific failed result, not arbitrary files with matching names.

- [ ] **Step 3: Document validation, bundling, and analysis**

Include exact commands for offline analysis, `testexplain bundle`, bundle analysis, and `POST /analyze-bundle` with `fake=true`. Explain the 50 MiB upload limit and ZIP expansion safeguards.

- [ ] **Step 4: Add troubleshooting and privacy guidance**

Cover missing paths, malformed reports, invalid ZIPs, unsupported artifacts, oversized uploads, and redaction. Tell users to inspect artifacts for secrets and personal data before sharing despite deterministic redaction.

### Task 5: Complete README and M2 learning notes

**Files:**
- Modify: `README.md`
- Modify: `docs/milestones/M2.md`

- [ ] **Step 1: Update README M2 status**

Replace stale Tasks 1-8 and 266-test text with completed M2 status, describe evidence ranking/budgeting, orchestration, deterministic bundle packaging, multipart upload, and link to `docs/guides/collecting-artifacts.md`.

- [ ] **Step 2: Add report and bundle entry points**

Show the JSON CLI path, bundle command, and fake API bundle path without duplicating the full guide.

- [ ] **Step 3: Append Task 13 learning notes**

Explain the complete caller flow, synthetic fixture choice, ablation versus answer-quality evaluation, filesystem/ZIP/temp-directory/captured-call Python concepts, and the M2 AI terms from first principles. Include a concise Mermaid or ASCII pipeline diagram.

### Task 6: Full verification and final implementation commit

**Files:**
- Verify all Task 13 files; do not include pre-existing unrelated untracked files.

- [ ] **Step 1: Run focused verification**

```bash
uv run pytest tests/test_ablation.py -v
```

- [ ] **Step 2: Run the complete suite**

```bash
make test
```

Expected: all tests pass with only the known Starlette/httpx deprecation warning.

- [ ] **Step 3: Check configured quality tools**

Inspect `pyproject.toml` for lint/typecheck configuration. Run configured commands; if none are configured, record that fact in the final report rather than adding dependencies.

- [ ] **Step 4: Check repository hygiene**

```bash
git diff --check
git status --short
```

Confirm no fixture contains real secrets or user data and only intended Task 13 files are staged.

- [ ] **Step 5: Commit documentation and final verification**

```bash
git add README.md docs/guides/collecting-artifacts.md docs/milestones/M2.md
git commit -m "docs: complete M2 artifact workflow"
```

Run `make test` once more after the commit before claiming M2 complete. Push only if explicitly requested.
