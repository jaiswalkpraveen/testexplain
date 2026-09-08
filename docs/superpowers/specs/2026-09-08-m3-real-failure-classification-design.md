# M3 Real Failure Classification Design

## Purpose

M1 proved that TestExplain can request and validate a structured LLM verdict.
M2 improved the evidence available to that verdict with attempt-aware report,
trace, and HAR context. Neither milestone proves that a valid-looking verdict
is useful.

M3 turns the existing category and confidence fields into a safe triage
decision and measures the result on real failed attempts from
`qa-platform-frontend`.

The first viability question is:

> Given a real, reviewed Playwright failure, does TestExplain assign a useful
> category and priority, state uncertainty safely, and beat a trivial baseline?

This is evaluation, not model training or fine-tuning. Human-reviewed labels
are the expected answers against which a prompted external LLM is measured.

## Scope

M3 will:

- preserve the eight existing category names: `product bug`, `api outage`,
  `environment`, `infrastructure`, `network`, `automation bug`, `flaky`, and
  `unknown`;
- add priority-oriented severity to `FailureAnalysis`;
- enforce abstention and evidence guardrails at the Pydantic model boundary;
- rank analyses deterministically;
- extract review records from real native Playwright JSON reports;
- store real-data review records and generated predictions only in a local,
  Git-ignored workspace;
- use an explicit real-gateway command to generate predictions; and
- calculate an offline scorecard from saved labels and predictions.

M3 will not:

- change the category taxonomy unless the real scorecard gives clear evidence
  that it is inadequate;
- ingest CI logs, Git diffs, raw backend logs, or arbitrary text files;
- commit company reports, sanitized company extracts, labels, predictions, or
  provider credentials;
- call an LLM from `make test`; or
- add a new dashboard or portal experience.

CI logs are valuable evidence for environment and infrastructure failures, but
they require a separate adapter design. That work must define a stable input
format, attempt-to-log matching policy, redaction boundary, token budget, and
evidence-ablation evaluation before logs enter an LLM prompt.

## Classification Contract

`FailureAnalysis` remains the sole result contract produced by the existing
gateway-backed analysis pipeline. M3 extends it additively with:

```text
suspected_category  What most likely caused this failed attempt?
severity            If that diagnosis is true, how urgently should it be handled?
confidence          How strongly does collected evidence support the diagnosis?
evidence            Which supplied facts support the diagnosis?
```

Severity is priority-oriented and deliberately separate from confidence:

| Severity | Meaning | Ranking |
| --- | --- | --- |
| 1 | Critical: core journey or release blocker | First |
| 2 | High: major workflow or serious release risk | Earlier |
| 3 | Significant: meaningful disruption | Middle |
| 4 | Low: limited impact | Later |
| 5 | Minor: isolated or low-impact issue | Last |

For example, a probable checkout outage can be severity 1 with confidence
0.60, while a well-evidenced assertion mismatch can be severity 4 with
confidence 0.95. The first should be inspected earlier, but the second has
stronger evidence.

The model contract and validation rules are:

- `severity` is an integer from 1 through 5;
- a non-`unknown` category requires at least one evidence item;
- `unknown` is the required abstention when supplied evidence cannot support a
  category;
- `unknown` must use severity 5, so a speculative diagnosis cannot outrank a
  supported incident; and
- prompt instructions require the model to avoid inferring absent facts.

The Pydantic validation rules are the enforcement boundary. Prompt wording
helps the model comply, but it is not trusted as enforcement.

## Ranking

A pure, provider-free ranker returns a new list in this order:

1. Lower severity number first: 1 before 5.
2. Higher confidence first when severity is equal.
3. Original input order when both values are equal.

`unknown` cannot be promoted over a supported category solely because the
model returned a higher confidence value. Its enforced severity of 5 provides
the conservative default; the ranker must also be explicit and tested so this
policy cannot drift.

Confidence bands are for understandable diagnostics, not a promise of
statistical precision:

| Band | Confidence interval |
| --- | --- |
| Low | 0.00 inclusive to 0.40 exclusive |
| Medium | 0.40 inclusive to 0.75 exclusive |
| High | 0.75 inclusive to 1.00 inclusive |

## Real-Data Workflow

The first source repository is
`/Users/praveen/Documents/QA/qa-platform-frontend`. Its current CI reporter is
CTRF JSON, whereas TestExplain consumes native Playwright JSON. The QA
repository must retain CTRF and emit Playwright's built-in JSON reporter in
parallel. Replacing CTRF is out of scope because it may have existing CI
consumers.

The M3 data flow is:

```text
qa-platform-frontend failed run
-> native Playwright JSON report
-> TestExplain extract command
-> .local/m3/qa-platform-frontend/review.json
-> human reviews, sanitizes, and labels each attempt
-> explicit real-gateway prediction command
-> .local/m3/qa-platform-frontend/predictions.json
-> offline score command
-> terminal JSON scorecard
```

The local workspace is Git-ignored. Raw reports, review records, human labels,
and predictions must stay local. Before any real gateway call, the human
reviewer removes or replaces sensitive values such as credentials, account
identifiers, personal data, internal hostnames, private URLs, and proprietary
implementation details. Existing M2 redaction protects normalized artifact
evidence, but it does not make raw report messages and stack traces safe for
unreviewed third-party transmission.

The extractor reads every unexpected failed attempt in one native report. It
creates a review queue rather than choosing an attempt automatically. The
reviewer may skip duplicated incidents, cases without enough safe context, or
any case that cannot be safely sanitized.

Each reviewed incident needs a unique ID, stable test identity, sanitized error
message and stack, expected category, expected severity, an expected-unknown
flag, and a concise human-label rationale. The expected label is the human
ground truth, never an LLM-generated answer.

The initial target is 30 distinct underlying incidents. Retries may be retained
for investigation context but do not increase that target when they describe
the same incident. If normal runs do not yield 30 distinct cases quickly, the
workflow still ships and reports its actual count as preliminary.

## Commands

The M3 CLI is a grouped command with these shapes:

```bash
# Extract every unexpected failed attempt for human review. No LLM call.
uv run testexplain m3 extract \
  "/path/to/playwright-report.json" \
  --output .local/m3/qa-platform-frontend/review.json

# Generate predictions only after every selected record has been reviewed,
# sanitized, and labelled. This is the only M3 command that calls a real LLM.
uv run testexplain m3 predict \
  .local/m3/qa-platform-frontend/review.json \
  --output .local/m3/qa-platform-frontend/predictions.json

# Compare saved predictions against human labels. No API key or network needed.
uv run testexplain m3 score \
  .local/m3/qa-platform-frontend/review.json \
  .local/m3/qa-platform-frontend/predictions.json
```

`predict` uses the existing gateway seam and requires the normal
`LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` configuration. It must fail
before making any gateway call if records are incomplete, unlabelled, invalid,
or duplicated. `extract` and `score` never make a model call. Automated tests
use `FakeGateway`; the first real-gateway scorecard is a required M3 acceptance
deliverable, run deliberately outside the test suite.

## Scorecard

The offline scorecard consumes the human review records and saved predictions.
It does not call a provider. It reports:

- dataset size;
- category accuracy;
- per-category precision, recall, and F1;
- macro-F1;
- a confusion matrix;
- majority-class baseline accuracy;
- `unknown` prediction rate;
- severity mean absolute error; and
- low, medium, and high confidence-band diagnostics: case count, average stated
  confidence, and actual category accuracy.

Every division-by-zero metric returns `0.0` rather than failing. Confidence
bands are explicitly documented as a small-sample diagnostic. They reveal
obvious overconfidence or underconfidence but are not statistically conclusive
with approximately 30 cases.

The scorecard is useful only when a human can compare it with the naive
baseline. M3 succeeds when it produces the real viability result honestly. It
should beat the majority-class baseline; if it does not, the documented outcome
is to inspect categories, evidence, prompt instructions, and guardrails rather
than conceal the result.

## Error Handling

- Extraction rejects a file that is not a native Playwright JSON report with a
  clear format error.
- Extraction preserves only the fields needed for review and never performs an
  LLM call.
- Prediction rejects invalid review-record schemas, duplicate IDs, incomplete
  labels, and missing gateway configuration before model calls.
- Existing structured-output retries still handle malformed model JSON; an
  analysis that remains invalid fails clearly rather than producing a partial
  prediction.
- Scoring rejects missing, extra, or duplicated prediction IDs so mismatched
  inputs cannot silently corrupt metrics.
- Existing analysis commands remain compatible; adding severity must not rename
  or remove M1 fields from CLI or API output.

## Testing and Acceptance

Every implementation task follows test-driven development: write a focused
failing test, make the smallest correct implementation, run the focused test,
then run `make test`. Tests use deterministic local fixtures and `FakeGateway`
only. No test requires a key, network access, or paid provider call.

M3 is complete when:

- severity direction and abstention guardrails are validated and tested;
- ranking and confidence-band boundaries are deterministic and tested;
- a native Playwright report can produce a local review queue;
- incomplete or unsafe-to-evaluate records are rejected before provider calls;
- a deliberate real-gateway prediction run against reviewed
  `qa-platform-frontend` failures has been completed;
- the offline scorecard reports all specified metrics and compares against the
  majority baseline;
- results record the date, configured model identifier, prompt version, actual
  dataset size, and preliminary status if below 30 distinct incidents;
- M3 learning notes explain classification, guardrails, abstention, confidence,
  baseline, precision, recall, F1, confusion matrices, and calibration; and
- `make test` passes without an API key.
