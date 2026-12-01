# testExplain

**Turn failed Playwright runs into evidence-backed triage and actionable next steps.**

[Open portal](https://testexplain.onrender.com) · [Run locally](#quick-start) · [Documentation](#documentation)

> **Demo status · 2026-12-01:** hosted report inspection and dry runs return
> HTTP 200. Server-funded AI analysis currently returns HTTP 500; the cause is under
> investigation. Use inspection or dry run to explore the workflow, not the
> sample-analysis buttons, which call the server's model.

## From failure to next action

```mermaid
flowchart LR
    A[Playwright report] --> B[Inspect · no AI]
    B --> C{Choose a mode}
    C --> D[Dry run · placeholders]
    C --> E[Review privacy + authorize AI]
    E --> F[Diagnosis + evidence + next steps]
    D --> G[Download JSON]
    F --> G
```

| Inspect | Analyze | Act |
| --- | --- | --- |
| Preview failures, retries, flaky status, and run-level errors without a model call | Combine report, trace, and HAR evidence into a validated suggestion | Review the category, priority, cited evidence, and next steps; export JSON |

AI results are suggestions, **not verified root causes**. Confidence is
model-reported, not measured accuracy. Dry-run verdicts are canned placeholders.

## Quick start

Requires **Python 3.11+** and [uv](https://docs.astral.sh/uv/).

### 1. Start the local portal

```bash
git clone https://github.com/jaiswalkpraveen/testexplain.git
cd testexplain
uv sync
make run-api
```

Open **http://127.0.0.1:8000**. No model key is needed for inspection or dry run.

### 2. Bring a Playwright report

Run this in your Playwright project using your usual environment and filters:

```bash
npx playwright test --reporter=json > playwright-report.json
```

Upload that file, then choose **Inspect report (no AI)**. To explore with public
synthetic data, upload this repository's
[`checkout-report.json`](src/testexplain/static/samples/checkout-report.json).

### 3. Choose dry run or AI

Select **Dry run (no key, no AI)** and click **Analyze** to check the full flow,
then **Download results JSON**. For real analysis, configure a model or use a
supported provider with your own key, review the input, and check the consent
box. See [configuration and API usage](docs/guides/usage.md).

Prefer the terminal? `make run-cli-fake` runs the bundled sample without a model.

## Supported inputs

| Input | Support |
| --- | --- |
| Native Playwright JSON | Failed and timed-out attempts, project/retry metadata, flaky status |
| Failure bundle ZIP | One native report with correlated trace/HAR attachments; up to 50 MiB uploaded |
| HTML, CTRF, Monocart, JUnit, or CI logs | Not supported as report inputs; export native Playwright JSON |

Package artifacts with `uv run testexplain bundle playwright-report.json --output bundle.zip`.
See the [artifact guide](docs/guides/collecting-artifacts.md) for collection and safety limits.

## Privacy and limits

- **Inspection uploads to the TestExplain server, not a model.** For private
  reports, review the data first or run locally. Dry run also avoids model calls.
- **AI analysis sends input to the selected provider.** Normalized artifact
  evidence has redaction, but raw titles, paths, messages, and stacks still need
  human sanitization. Redaction is not a privacy guarantee.
- Keep reports, credentials, human labels, and predictions out of Git. Portal
  provider keys are used for the request and are not stored by the application.
- The hosted service is a **demo, not a production-hardened deployment**.
  Its server-funded quota is in-memory: 10 requests per client per hour.

## Validation status

Report ingestion, structured outputs, artifact handling, and offline evaluation
tools are implemented. A real QA report with four failures has passed the local
inspection → dry run → download flow; those failures share one symptom, not four
independent evaluation cases.

**Model usefulness is not yet measured.** The next acceptance gate is a
human-sanitized, human-labelled scorecard targeting 30 distinct incidents;
smaller datasets are preliminary. Passing software tests does not prove diagnosis
accuracy. [Evaluation workflow and status →](docs/guides/evaluation.md)

## Documentation

- [Configuration, CLI, and API](docs/guides/usage.md)
- [Real-report walkthrough and browser checks](docs/guides/real-report-validation.md)
- [Collecting traces, HARs, and safe bundles](docs/guides/collecting-artifacts.md)
- [Evaluating diagnosis quality](docs/guides/evaluation.md)
- [Render deployment and troubleshooting](docs/guides/deployment.md)
- Implementation notes: [M0](docs/milestones/M0.md) · [M1](docs/milestones/M1.md) · [M2](docs/milestones/M2.md) · [M3](docs/milestones/M3.md)

## Development

```bash
make test
```

The Python suite uses offline fixtures and fake gateways; no model key is needed.
Built with **Python · FastAPI · Pydantic · Typer · pytest** and configurable
OpenAI-compatible or Anthropic gateways.
