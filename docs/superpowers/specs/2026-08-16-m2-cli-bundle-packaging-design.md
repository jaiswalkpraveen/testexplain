# M2 CLI Bundle Packaging Design

## Goal

Add a `testexplain bundle REPORT --output BUNDLE` command that creates a portable
ZIP containing one native Playwright JSON report and the trace/HAR artifacts
needed to analyze its failed attempts on another machine.

## Scope

The bundle includes only artifacts explicitly attached to unexpected failed or
timed-out attempts. Passing-test artifacts are excluded. A missing or unsafe
attachment does not prevent bundle creation: the command emits a warning and
the report retains that attachment so analysis can later report the evidence
gap.

This task adds no dependencies and does not change the existing `analyze`
command's interface. `load_input` already accepts and safely extracts ZIP
bundles, so `testexplain analyze failure-bundle.zip` will use the Task 10
pipeline unchanged.

## Data Flow

```text
native Playwright JSON report
  -> parse failed/timed-out attempts and their attachments
  -> resolve each report-listed attachment on the producing machine
  -> copy resolvable artifacts into deterministic ZIP members
  -> rewrite copied attachment paths in report.json
  -> failure-bundle.zip
  -> existing load_input ZIP extraction
  -> existing analyze_input evidence assembly
```

`create_bundle(report_path, output_path)` in
`src/testexplain/ingestion/package.py` is responsible only for bundle creation.
It returns a small result object containing the output path, copied-artifact
count, and warnings. The CLI prints those warnings to stderr and a short success
summary to stdout.

## Bundle Contents

The ZIP always contains its rewritten report at `report.json`. Copied artifacts
are stored at `artifacts/NNN-original-name`, where `NNN` starts at `000`. This
provides deterministic member names, avoids collisions such as two `trace.zip`
files, and preserves names that the existing trace/HAR reader dispatches on.

The implementation deduplicates by resolved source path: if multiple failed
attempts refer to the same local file, it is copied once and all matching
report attachments point to that same archive member. ZIP entries are written
in a fixed order with fixed timestamps, so identical inputs produce identical
bundle bytes.

## Attachment Handling

Attachment paths are resolved with the existing safe resolution rules, with
external absolute paths allowed for direct JSON input because the command runs
where the report was generated. For each attachment:

- A resolvable file is copied and its report path becomes the archive-relative
  `artifacts/...` path.
- A missing or path-unsafe file adds a warning and remains unchanged in the
  rewritten report. The later analysis will therefore surface an evidence-gap
  warning rather than silently hiding the attachment.
- An inline `body_b64` attachment is not copied. Its path/body is retained and
  the existing analysis warning for unsupported inline bodies remains visible.
- An unsupported artifact type can still be copied when it is a valid attached
  file; Task 10 will later warn that no reader supports it.

A native report with no failed attempts remains valid input: create a ZIP with
`report.json`, no artifacts, and one warning explaining that there are no
failed attempts to package.

## CLI Behavior

```text
testexplain bundle report.json --output failure-bundle.zip
```

The command overwrites an existing output file. It exits successfully when
warnings occur, because a partial evidence bundle is useful and explicitly
reported. It exits nonzero for hard errors such as a missing input report or an
invalid/non-native Playwright JSON report.

## Testing

Tests use sanitized temporary reports and files only. They prove that:

1. The command creates a ZIP with `report.json` and only failed-attempt
   artifacts.
2. Report attachment paths are rewritten and the ZIP can round-trip through
   `analyze --fake`.
3. Missing artifacts warn while still producing a usable ZIP.
4. Repeated attachment basenames do not collide, and repeated source paths are
   copied once.
5. Identical inputs produce byte-identical archives.

The full suite remains offline: `FakeGateway` handles every analysis call.

## Out of Scope

- Packing artifacts for passing tests.
- New upload/API behavior; that belongs to Task 12.
- New artifact readers or changes to evidence ranking; those already belong to
  Tasks 5 through 10.
- Write-side archive size limits or compression configuration. ZIP extraction
  already enforces security limits in `input_reader.py`.
