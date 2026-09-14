# M2 CLI Bundle Packaging Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `testexplain bundle REPORT --output BUNDLE` to create a deterministic, portable ZIP containing a native Playwright report and artifacts referenced by its failed attempts.

**Architecture:** `ingestion/package.py` will read and validate the original report, find raw attachment dictionaries on failed or timed-out results, resolve and copy safe local files, and write a rewritten `report.json` plus artifacts to a ZIP. The Typer CLI will delegate to this module, print partial-bundle warnings to stderr, and retain the existing `analyze` behavior because Task 10 already accepts ZIP inputs.

**Tech Stack:** Python 3.11+, standard-library `json` and `zipfile`, Pydantic, Typer, pytest, existing Playwright ingestion and attachment-resolution helpers.

---

## File Structure

- Create: `src/testexplain/ingestion/package.py` - deterministic bundle creation and bundle result model.
- Modify: `src/testexplain/cli.py` - add `bundle` command without changing `analyze`.
- Create: `tests/test_package.py` - unit tests for rewritten reports, selective copying, warnings, collision handling, deduplication, and deterministic bytes.
- Modify: `tests/test_cli.py` - command-level behavior and ZIP analysis round-trip tests.
- Modify: `docs/milestones/M2.md` - Task 11 Python and context-engineering learning notes after the feature is verified.

## Task 1: Create Bundle Writer With Selective Artifact Copying

**Files:**
- Create: `tests/test_package.py`
- Create: `src/testexplain/ingestion/package.py`

- [ ] **Step 1: Write the failing module tests**

Create `tests/test_package.py` with a minimal native-report factory. It must include both one failed result with a trace and one passed result with a separate attachment, because the bundle scope is based on individual result status.

```python
import json
import zipfile
from pathlib import Path

from testexplain.ingestion.package import create_bundle


def write_report(tmp_path: Path, attachments: list[dict], passed_attachments: list[dict] = []) -> Path:
    report = {
        "config": {},
        "errors": [],
        "stats": {},
        "suites": [{
            "title": "checkout",
            "specs": [{
                "title": "pays",
                "tests": [
                    {"expectedStatus": "passed", "status": "unexpected", "results": [
                        {"status": "failed", "attachments": attachments}
                    ]},
                    {"expectedStatus": "passed", "status": "expected", "results": [
                        {"status": "passed", "attachments": passed_attachments}
                    ]},
                ],
            }],
        }],
    }
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    return path


def test_create_bundle_rewrites_failed_attachment_and_excludes_passing_artifact(tmp_path):
    trace = tmp_path / "trace.zip"
    trace.write_bytes(b"failed trace")
    screenshot = tmp_path / "passed.png"
    screenshot.write_bytes(b"passed screenshot")
    report = write_report(
        tmp_path,
        [{"name": "trace", "path": "trace.zip"}],
        [{"name": "screenshot", "path": "passed.png"}],
    )

    result = create_bundle(report, tmp_path / "bundle.zip")

    assert result.artifact_count == 1
    assert result.warnings == []
    with zipfile.ZipFile(result.output_path) as archive:
        assert archive.namelist() == ["report.json", "artifacts/000-trace.zip"]
        rewritten = json.loads(archive.read("report.json"))
    failed = rewritten["suites"][0]["specs"][0]["tests"][0]["results"][0]
    passed = rewritten["suites"][0]["specs"][0]["tests"][1]["results"][0]
    assert failed["attachments"][0]["path"] == "artifacts/000-trace.zip"
    assert passed["attachments"][0]["path"] == "passed.png"
```

Add tests in the same file for missing files, duplicate basenames, reused source paths, empty failures, and repeatable bytes:

```python
def test_create_bundle_warns_and_preserves_missing_attachment_path(tmp_path):
    report = write_report(tmp_path, [{"name": "trace", "path": "missing.zip"}])

    result = create_bundle(report, tmp_path / "bundle.zip")

    assert result.artifact_count == 0
    assert "does not exist" in result.warnings[0]
    with zipfile.ZipFile(result.output_path) as archive:
        rewritten = json.loads(archive.read("report.json"))
    assert rewritten["suites"][0]["specs"][0]["tests"][0]["results"][0]["attachments"][0]["path"] == "missing.zip"


def test_create_bundle_uses_unique_names_and_deduplicates_same_source(tmp_path):
    first = tmp_path / "one" / "trace.zip"
    second = tmp_path / "two" / "trace.zip"
    first.parent.mkdir()
    second.parent.mkdir()
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    report = write_report(tmp_path, [
        {"name": "first trace", "path": "one/trace.zip"},
        {"name": "same trace", "path": "one/trace.zip"},
        {"name": "second trace", "path": "two/trace.zip"},
    ])

    result = create_bundle(report, tmp_path / "bundle.zip")

    assert result.artifact_count == 2
    with zipfile.ZipFile(result.output_path) as archive:
        assert archive.namelist() == [
            "report.json", "artifacts/000-trace.zip", "artifacts/001-trace.zip"
        ]


def test_create_bundle_is_byte_deterministic(tmp_path):
    trace = tmp_path / "trace.zip"
    trace.write_bytes(b"trace")
    report = write_report(tmp_path, [{"name": "trace", "path": "trace.zip"}])

    create_bundle(report, tmp_path / "first.zip")
    create_bundle(report, tmp_path / "second.zip")

    assert (tmp_path / "first.zip").read_bytes() == (tmp_path / "second.zip").read_bytes()
```

- [ ] **Step 2: Run the new tests to verify RED**

Run: `uv run pytest tests/test_package.py -v`

Expected: collection fails with `ModuleNotFoundError: No module named 'testexplain.ingestion.package'`.

- [ ] **Step 3: Implement the smallest complete package module**

Create `src/testexplain/ingestion/package.py`. Use `parse_attempts` only to establish the no-failed-attempt warning; walk the original nested JSON result dictionaries to mutate the exact attachment dictionaries that will be written into the report. A raw result is packageable when its test has `expectedStatus != "failed"` and its result `status` is `"failed"` or `"timedOut"`.

```python
import json
import zipfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from testexplain.ingestion.input_reader import resolve_attachment_path
from testexplain.ingestion.playwright import FAILED_STATUSES, parse_attempts
from testexplain.models import Attachment

FIXED_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)


class BundleResult(BaseModel):
    output_path: Path
    artifact_count: int
    warnings: list[str] = Field(default_factory=list)


def _failed_attachment_dicts(report: dict[str, Any]) -> list[dict[str, Any]]:
    attachments: list[dict[str, Any]] = []

    def visit_suite(suite: object) -> None:
        if not isinstance(suite, dict):
            return
        for spec in suite.get("specs", []):
            if not isinstance(spec, dict):
                continue
            for test in spec.get("tests", []):
                if not isinstance(test, dict) or test.get("expectedStatus") == "failed":
                    continue
                for result in test.get("results", []):
                    if not isinstance(result, dict) or result.get("status") not in FAILED_STATUSES:
                        continue
                    attachments.extend(
                        item for item in result.get("attachments", []) if isinstance(item, dict)
                    )
        for child in suite.get("suites", []):
            visit_suite(child)

    for suite in report.get("suites", []):
        visit_suite(suite)
    return attachments


def _zip_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIMESTAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def create_bundle(report_path: str | Path, output_path: str | Path) -> BundleResult:
    report_file = Path(report_path)
    report = json.loads(report_file.read_text())
    if not isinstance(report, dict) or not {"config", "suites", "errors", "stats"} <= report.keys():
        raise ValueError("Bundle input must be a native Playwright JSON report")

    warnings: list[str] = []
    member_by_source: dict[Path, str] = {}
    files_by_member: dict[str, Path] = {}
    for raw_attachment in _failed_attachment_dicts(report):
        attachment = Attachment(
            name=str(raw_attachment.get("name", "")),
            content_type=str(raw_attachment.get("contentType", "")),
            path=raw_attachment.get("path") if isinstance(raw_attachment.get("path"), str) else None,
            body_b64=raw_attachment.get("body") if isinstance(raw_attachment.get("body"), str) else None,
        )
        resolved = resolve_attachment_path(
            report_file.parent, attachment, warnings, allow_external_absolute_paths=True
        )
        if resolved is None:
            continue
        member = member_by_source.get(resolved)
        if member is None:
            member = f"artifacts/{len(member_by_source):03d}-{resolved.name}"
            member_by_source[resolved] = member
            files_by_member[member] = resolved
        raw_attachment["path"] = member

    if not parse_attempts(report_file):
        warnings.append("Report contains no failed or timed-out attempts to package")

    output = Path(output_path)
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(_zip_info("report.json"), json.dumps(report, sort_keys=True, separators=(",", ":")))
        for member, source in files_by_member.items():
            archive.writestr(_zip_info(member), source.read_bytes())
    return BundleResult(output_path=output, artifact_count=len(files_by_member), warnings=warnings)
```

Do not add a dependency. Do not package attachments from passed results. Do not mutate the source report file.

- [ ] **Step 4: Run the package tests to verify GREEN**

Run: `uv run pytest tests/test_package.py -v`

Expected: all new package tests pass.

- [ ] **Step 5: Run related input tests**

Run: `uv run pytest tests/test_package.py tests/test_input_reader.py -v`

Expected: all tests pass; this confirms the produced archive follows the established ZIP reader contract.

## Task 2: Add the Bundle CLI and ZIP Analysis Round Trip

**Files:**
- Modify: `tests/test_cli.py`
- Modify: `src/testexplain/cli.py:15-64`

- [ ] **Step 1: Write failing CLI tests**

Extend `tests/test_cli.py` with a bundle command test that creates a temporary report and trace file using the Task 1 helper, and a ZIP analysis test. Import `write_report` from `tests.test_package` only if the test directory is importable; otherwise duplicate the small local report factory to keep test modules independent.

```python
def test_bundle_command_creates_archive_and_prints_summary(tmp_path):
    trace = tmp_path / "trace.zip"
    trace.write_bytes(b"trace")
    report = write_report(tmp_path, [{"name": "trace", "path": "trace.zip"}])
    bundle = tmp_path / "failure-bundle.zip"

    result = runner.invoke(app, ["bundle", str(report), "--output", str(bundle)])

    assert result.exit_code == 0
    assert bundle.is_file()
    assert "Bundled 1 artifacts" in result.stdout


def test_bundle_command_warns_but_succeeds_for_missing_artifact(tmp_path):
    report = write_report(tmp_path, [{"name": "trace", "path": "missing.zip"}])
    bundle = tmp_path / "failure-bundle.zip"

    result = runner.invoke(app, ["bundle", str(report), "--output", str(bundle)])

    assert result.exit_code == 0
    assert bundle.is_file()
    assert "does not exist" in result.stderr


def test_analyze_command_accepts_bundle_zip(tmp_path):
    trace = tmp_path / "trace.zip"
    trace.write_bytes(b"trace")
    report = write_report(tmp_path, [{"name": "trace", "path": "trace.zip"}])
    bundle = tmp_path / "failure-bundle.zip"
    assert runner.invoke(app, ["bundle", str(report), "--output", str(bundle)]).exit_code == 0

    result = runner.invoke(app, ["analyze", str(bundle), "--fake"])

    assert result.exit_code == 0
    assert "FAKE:" in result.stdout
```

- [ ] **Step 2: Run the CLI tests to verify RED**

Run: `uv run pytest tests/test_cli.py -v`

Expected: the new tests fail because Typer has no `bundle` command.

- [ ] **Step 3: Implement the CLI command**

Add this import and command to `src/testexplain/cli.py`. Leave the `analyze` command and its gateway selection untouched.

```python
from pathlib import Path

from testexplain.ingestion.package import create_bundle


@app.command()
def bundle(
    report_path: str,
    output: Path = typer.Option(..., "--output", "-o", help="Output ZIP bundle path."),
) -> None:
    """Package failed-test artifacts with a Playwright JSON report."""
    try:
        result = create_bundle(report_path, output)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    for warning in result.warnings:
        typer.echo(f"Warning: {warning}", err=True)
    typer.echo(f"Bundled {result.artifact_count} artifacts into {result.output_path}")
```

Also add `import json` near the existing imports. This command intentionally overwrites an existing output ZIP because `zipfile.ZipFile(..., "w")` has that behavior.

- [ ] **Step 4: Run the CLI tests to verify GREEN**

Run: `uv run pytest tests/test_cli.py -v`

Expected: all CLI tests pass, including the offline `--fake` ZIP analysis path.

- [ ] **Step 5: Run focused Task 11 verification**

Run: `uv run pytest tests/test_package.py tests/test_cli.py tests/test_input_reader.py -v`

Expected: all focused Task 11 tests pass.

## Task 3: Capture Learning Notes and Complete Verification

**Files:**
- Modify: `docs/milestones/M2.md`

- [ ] **Step 1: Add Task 11 notes**

Append a concise Task 11 section explaining this pipeline in first principles:

```text
report.json refers to artifact files by path
 -> bundle copies only failed-attempt artifacts into ZIP
 -> report paths change to ZIP-relative artifact paths
 -> load_input extracts ZIP safely to a temporary directory
 -> analyze_input reads the same referenced artifacts
```

Explain: a ZIP is an archive mapping member names to bytes; path rewriting changes the report's pointer, not the artifact's content; deterministic output means equal inputs create equal archive bytes; deduplication avoids copying the same bytes twice; and a warning is a retained fact about missing evidence rather than a hidden failure. Connect this to context engineering: portability preserves the exact evidence selected at test time while the failed-attempt filter minimizes both artifact exposure and future prompt noise.

- [ ] **Step 2: Run formatting/diff validation**

Run: `git diff --check`

Expected: no output and exit status 0.

- [ ] **Step 3: Run the complete test suite**

Run: `make test`

Expected: all tests pass. Record the exact test count and any pre-existing warnings.

- [ ] **Step 4: Inspect the final change set**

Run: `git status --short` and `git diff -- src/testexplain/ingestion/package.py src/testexplain/cli.py tests/test_package.py tests/test_cli.py docs/milestones/M2.md`

Expected: only Task 11 files changed, apart from already-existing unrelated untracked files.

- [ ] **Step 5: Commit after explicit user request**

Do not commit automatically. If the user asks to commit, stage only Task 11 files and use:

```bash
git add src/testexplain/ingestion/package.py src/testexplain/cli.py tests/test_package.py tests/test_cli.py docs/milestones/M2.md
```

Before committing, inspect `git status --short`, `git diff --cached`, and `git log --oneline -10`. Confirm the commit identity is `Praveen Jaiswal <praveen9319@gmail.com>` and never stage existing unrelated untracked files.

## Plan Self-Review

Spec coverage is complete: selective failed-attempt artifact handling is Task 1; path rewriting, collision avoidance, source-path deduplication, warnings, deterministic archives, and empty-failure handling are Task 1; CLI behavior and ZIP analysis are Task 2; learning notes and full verification are Task 3. The plan introduces no dependencies, no API work, and no artifact-reader changes. Function and model names are consistent across all tasks: `create_bundle` returns `BundleResult` and the CLI invokes it directly.
