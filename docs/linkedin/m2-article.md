# M2 LinkedIn Article

**Title: Context Engineering Starts Before the Prompt: Building a Multi-Source Test-Failure Pipeline**

**Attach `m2-pipeline-demo.mp4` from this folder near the results section.**

---

## The failure that changed the design

A few milestones ago, TestExplain accepted a Playwright report and asked an LLM to explain a failure. That proved the basic path.

Then a realistic question appeared: what if the useful clue is not in the report's error message?

It might be in a retry, an action trace, browser console output, runner stderr, a failed network response, or a HAR captured separately. And those sources may contain credentials. M2 became the work of building deterministic boundaries around the model.

Here is the journey, with a small code-and-output snapshot after every task.

## Task 1 — Give evidence and attempts a contract

A model cannot reliably reason over a collection of anonymous strings. The first step was to give each observation a typed shape and each failure attempt a stable identity.

```python
Evidence(source="network", provenance="har",
         summary="GET /orders | status=503", severity=4)
```

**Output**

```text
Evidence(source='network', provenance='har',
         summary='GET /orders | status=503', severity=4,
         timestamp_ms=None)
```

The important idea is provenance: a network fact from a trace is not quite the same as the same fact from a HAR fallback.

## Task 2 — Keep retries and nested tests separate

A retry is not noise. It can show whether a failure is persistent or flaky. The parser now walks nested suites recursively and returns attempt-aware records.

```python
attempts = parse_attempts("report.json")
[(a.status, a.retry, a.eventually_passed) for a in attempts]
```

**Output**

```text
[('failed', 0, False), ('passed', 1, True)]
```

That small tuple carries a useful triage fact: the first attempt failed, but the test eventually passed.

## Task 3 — Treat input artifacts as untrusted

Reports can be plain JSON or bundles. The input layer validates the shape, controls archive extraction, and keeps temporary material tied to the loaded input.

```python
loaded = load_input("report.json")
(type(loaded).__name__, loaded.warnings)
```

**Output**

```text
('LoadedInput', [])
```

This is a security boundary before it is an LLM feature. An artifact should not be allowed to choose arbitrary extraction paths or consume unlimited resources.

## Task 4 — Reconstruct actions from trace events

A trace action is often split across `before`, `log`, and `after` records. The adapter joins those records into one normalized evidence item.

```python
result = read_trace_actions(Path("0-trace.zip"))
result.evidence[0].summary
```

**Output**

```text
"unknown action | params={\"selector\":\"#submit\"} | "
"logs=waiting for locator('#submit') | error=..."
```

The adapter absorbs the artifact format. Later stages only need to understand `Evidence`.

## Task 5 — Add the browser's surrounding signals

The action alone is rarely enough. Console errors, page errors, stdout, and stderr are now normalized too, with source, severity, and provenance retained.

```python
[e.source for e in result.evidence]
```

**Output**

```text
['action', 'console', 'stderr', 'network']
```

For example, the real normalized summaries included:

```text
error: Authorization: Bearer eyJ...
api call failed with token sk-live-...
```

That output is useful for testing redaction—and unsafe to send onward unchanged.

## Task 6 — Pair trace network streams

Playwright stores network snapshots in a sibling stream. Task 6 pairs it with the trace stream by ordinal and normalizes status, MIME type, duration, and URL fields.

```python
network = result.evidence[-1].summary
```

**Output**

```text
GET https://api.test/v1/orders?token=<redacted> |
status=401 Unauthorized | mime=application/json | time=42.5ms
```

Notice the query value is already sanitized by the URL normalizer, while the rest of the summary remains structured for later ranking.

## Task 7 — Use HAR as a bounded fallback

Some runs have a HAR but no usable trace network stream. The HAR reader supports plain and zipped inputs, preserves warnings, and exposes only bounded failed-response body previews.

```python
result = read_har(Path("network.har"))
result.evidence[0].summary
```

**Output before assembly redaction**

```text
POST https://api.test/login | status=401 Unauthorized |
mime=application/json | time=88.0ms |
body={"error":"bad token","api_key":"sk-FAKE-1"}
```

Bounding limits size; it does not remove secrets. That is why redaction must be a separate deterministic stage.

## Task 8 — Redact before composition

A prompt is the complete text sent to a third-party model. If a secret enters the prompt, redacting the model's answer is too late—especially because the requested output may quote evidence.

```python
safe = redact_text('Authorization: Bearer eyJ...')
```

**Output**

```text
'Authorization: Bearer <redacted>'
```

The public Evidence API is pure: it returns a copy and preserves metadata.

```python
safe = redact_evidence(evidence)
(safe is evidence, safe.severity, safe.summary)
```

**Output**

```text
(False, 3, '... body={"api_key":"<redacted>"}')
```

The rule is deliberately understandable: **keep the diagnostic name, remove the value**. Generic path segments remain out of scope because `/users/my-secret-token/profile` may be an identifier; vendor-shaped tokens in paths are still caught.

## The pipeline now has a shape

```text
report/bundle
    → safe input
    → attempt-aware parser
    → trace + HAR adapters
    → normalized Evidence
    → redact → rank → budget
    → prompt → gateway → FailureAnalysis
```

The model is near the end. Ordinary Python code performs the deterministic work first: reading, validating, normalizing, preserving provenance, and protecting sensitive values.

## Outcome

M2 Tasks 1–8 are complete with **266 passing tests**. The suite is offline and deterministic; no real credentials or model calls are needed.

M0 built a working path. M1 made the model boundary trustworthy. M2 is making the input context trustworthy.

The next task is evidence assembly: ranking the strongest signals and fitting them into a bounded context window. Context engineering is not “send everything.” It is deciding which facts deserve the limited space available.

---

Repository: https://github.com/jaiswalkpraveen/testlens

**About the author:** I'm an SDET building TestExplain in public, framework-free and fundamentals-first, one milestone at a time.
