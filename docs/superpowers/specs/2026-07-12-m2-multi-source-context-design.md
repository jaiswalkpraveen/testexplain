# M2 Multi-Source Context Design

## Goal

Correlate Playwright report, trace, console/output, and network evidence for each unexpected failed test attempt, then give the LLM a relevant, redacted, bounded context that supports evidence-based explanations.

## Inputs

Existing report-only CLI and API usage remains supported. M2 also accepts an optional bundle ZIP containing exactly one Playwright JSON report and the result-level artifacts referenced by that report. A `testexplain bundle` command packages the report and its correctly associated artifacts. The web UI uploads bundles through multipart form data.

The JSON report is the correlation authority. Artifacts belong to a test attempt only when that result lists them in `attachments`; filenames and timestamps are never used to guess associations. Every unexpected `failed` or `timedOut` result is analyzed separately. Expected failures are excluded. A failure that later passes remains analyzable and is marked flaky/eventually passed.

## Architecture

```text
report.json or bundle.zip
  -> safe input reader
  -> recursive, attempt-aware report parser
  -> trace and HAR adapters
  -> normalized evidence
  -> redact, deduplicate, rank, budget
  -> prompt builder
  -> gateway
  -> structured FailureAnalysis
```

The stages exchange typed data. Adapters do not know about prompts or LLMs. Prompt code does not know archive formats. Existing `parse_report` and `analyze_report` functions remain compatibility wrappers.

## Attempt identity

A report-local attempt identity preserves file, line, column, full suite/title path, project, test ordinal, result ordinal, retry, and start time. `spec.id` is retained when present but is not the sole key because Playwright may merge project variants under one spec.

## Evidence

All adapters emit a common evidence record containing source, provenance, summary, severity, and optional timestamp. Trace support covers actions, browser console, page errors, stdout/stderr, and network resource snapshots. It deliberately excludes DOM snapshots, screenshots, video, sources, WebSocket frames, and Trace Viewer parity. HAR support covers plain HAR and HAR ZIP, with bounded textual previews for failed requests.

Trace network is preferred. Attached HAR is fallback or enrichment. Overlapping requests are deduplicated using method, normalized URL, rounded start time, status, and body hash when available. Provenance remains visible.

## Context budget

The evidence budget is approximately 4,000 input tokens per failed attempt, estimated deterministically as `ceil(character_count / 4)` without calling an LLM or adding a tokenizer dependency. Initial section targets are actions 1,400, console/output 1,000, network 1,400, and provenance/truncation notes 200. Unused capacity may flow to another section. High-severity and temporally relevant evidence ranks first. Truncation is explicitly reported.

This is context control, not observability. Actual provider token/cost tracking is deferred to M12.

## Safety and failure handling

Redaction occurs before prompt construction and covers authorization values, cookies, common secret keys, and sensitive query/body fields. ZIP handling rejects absolute/traversal paths and enforces member count, per-member size, and total uncompressed-size limits. Unsupported trace versions, malformed events, missing artifacts, and unassociated files produce warnings. One bad artifact does not discard other evidence or attempts.

## Compatibility

Report-only CLI, GET API, JSON POST API, `FailureContext`, and string-based `FailureAnalysis.evidence` remain supported. New output identity fields are additive and UI-safe. Bundle analysis is added rather than replacing existing contracts.

## Testing and evaluation

All behavior is developed test-first and runs offline through `FakeGateway`. Tests cover nested suites, projects, retries, expected failures, attachment correlation, safe archives, trace/HAR parsing, redaction, deduplication, ranking, budgeting, truncation, partial failures, CLI packaging, multipart upload, and backward compatibility. Sanitized real Playwright artifacts complement handcrafted edge fixtures. Source-ablation tests compare report-only, report+trace, and report+trace+HAR prompts.

## Learning outcome

M2 teaches tokens, context windows, context engineering, normalization, provenance, evidence ranking, temporal correlation, redaction, truncation, and source-ablation evaluation from first principles in `docs/milestones/M2.md`. User guidance documents exact artifact generation, locations, packaging, validation, and troubleshooting.
