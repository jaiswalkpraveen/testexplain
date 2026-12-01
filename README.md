# testExplain

> **Goal: turn a failed Playwright run into an evidence-backed diagnosis and a clear next action—then measure whether that diagnosis is right.**

An AI-assisted triage tool for QA engineers, built milestone-by-milestone with plain Python, validated outputs, and swappable LLM providers.

[Try the demo](https://testexplain.onrender.com) · [Quick start](#quick-start) · [Evaluate failures](#m3---evaluate-real-playwright-failures) · [Artifact guide](docs/guides/collecting-artifacts.md) · [Real-report validation](docs/guides/real-report-validation.md)

## Where we are → where we are going

![Milestone progress: M0–M2 implemented; M3 code ready, real evaluation pending; M4 upcoming](docs/milestones/progress.svg)

| Stage | Outcome | Status |
| --- | --- | --- |
| [M0](docs/milestones/M0.md) | Report → explanation through CLI/API | ✅ Implemented |
| [M1](docs/milestones/M1.md) | Structured JSON, validation, corrective retries | ✅ Implemented |
| [M2](docs/milestones/M2.md) | Attempt-aware trace/HAR evidence, redaction, safe bundles | ✅ Implemented |
| [M3](docs/milestones/M3.md) | Guarded classification + offline scorecard | 🟡 Code ready; real viability pending |
| M4 | Broader evaluation harness and LLM-as-judge | ⏳ Next milestone |

### Current goal: prove useful triage on real failures

| Next action | Evidence required to close M3 |
| --- | --- |
| Collect normal-run native Playwright reports | Distinct real incidents, not synthetic failures or duplicate retries |
| Human sanitization and labelling | Reviewed category, priority, unknown flag, and rationale per retained case |
| Real-model prediction → offline scoring | Recorded model, prompt version, incident count, metrics, and inspected mistakes |
| Compare with always guessing the majority category | Publish the actual result—even if it does not beat the baseline |

**Target: 30 distinct incidents; smaller datasets are preliminary.** No
human-labelled real dataset or real-model scorecard is available yet. Passing
software tests does **not** establish model accuracy. The demo can lag the
repository; reachability is not proof that the latest code is deployed.

## How it works

```mermaid
flowchart TD
    A["Native Playwright JSON / bundle ZIP"] --> B["Safe reader + failed-attempt parser"]
    B --> C["Correlated report, trace and HAR evidence"]
    C --> D["Normalize → redact → deduplicate → budget"]
    D --> E["Prompt + swappable LLM gateway"]
    E --> F{"Schema and guardrails valid?"}
    F -->|Yes| G["Diagnosis + evidence + next steps"]
    F -->|No| H["Corrective retry: up to 3 total calls"]
    H --> E
    H -->|Exhausted| I["Explicit error; no partial verdict"]
    G --> J["CLI / HTTP API / demo portal"]
```

### What a verdict tells you

| Question | Validated field |
| --- | --- |
| Which test, and what likely happened? | `test_title`, `summary` |
| What kind of failure? | `suspected_category` from eight fixed categories |
| How urgent, if the diagnosis is correct? | `severity`: **1 critical → 5 minor** |
| How strong is the supporting evidence? | `confidence`: **0.0 → 1.0** |
| Why believe it, and what next? | `evidence`, `next_steps` |

**Guardrail:** unsupported diagnoses must use `unknown` with severity 5.
Supported categories require nonblank evidence. Schema validity does not
guarantee the diagnosis is true.

> **Privacy boundary:** normalized artifact evidence is redacted, but raw report
> metadata, error messages, and stacks still require human review before model
> transmission. Generic URL path segments and locator arguments remain known
> redaction limitations.

### Try your own report

```text
npx playwright test --reporter=json > playwright-report.json
 │
 ▼
Portal: Inspect report (no AI) → review privacy → Dry run or AI analysis → download JSON
```

The portal's **Inspect** step parses failures without a model, key, or demo
quota. Dry run exercises the whole flow offline with clearly labelled
placeholder verdicts; real AI analysis requires your consent and either the
server demo key or your own provider key. This path was verified against a
real QA repository report containing four genuine HTTP 302 failures — real
input, real rendering, but **not** a real-model accuracy result. Follow the
[real-report validation guide](docs/guides/real-report-validation.md).

<details>
<summary><strong>Milestone history and implementation detail (M0–M2)</strong></summary>

### M0 — Walking skeleton

M0 proved the complete path from a Playwright report to an LLM-generated explanation exposed through both a CLI and an HTTP API:

```text
report.json ──▶ ingestion ──▶ FailureContext ──▶ core ──▶ Gateway (LLM) ──▶ FailureAnalysis
                   (parse)       (normalized)      (prompt)    (swappable)        (result)
                                                                                     │
                                                     ┌───────────────────────────────┴──────────────┐
                                                     ▼                                              ▼
                                           CLI (testexplain analyze)                      HTTP API (/analyze)
```

The M0 output was one free-text explanation. It was useful for a person to read, but software could not reliably filter, sort, or aggregate it.

### M1 — Structured outputs and self-correction

M1 turns the LLM reply into a machine-usable contract:

```text
LLM raw text
    │
    ▼
strip optional Markdown fences
    │
    ▼
parse JSON
    │
    ▼
validate with Pydantic
    │
    ├── valid ──▶ FailureAnalysis
    │
    └── invalid ──▶ send the validation error back to the LLM and retry
                    (up to 3 total attempts, then fail loudly)
```

Each `FailureAnalysis` now contains:

- `test_title`
- `summary`
- `suspected_category` from a controlled category list
- `evidence` as a list
- `next_steps` as a list
- `confidence` between `0.0` and `1.0`
- `severity` from `1` (critical) to `5` (minor), added in M3

Example CLI output:

```text
### user sees dashboard after login
[flaky] (confidence: 50%)
The test likely timed out while waiting for the dashboard.
Evidence:
 - Timeout 30000ms exceeded
Next steps:
 - Check whether the dashboard API was slow
 - Re-run the test to determine whether the failure is intermittent
```

The prompt asks for JSON, but testExplain does not trust the model to comply. Every reply is parsed and validated at the system boundary. Invalid JSON, invented categories, missing fields, or out-of-range confidence values trigger a corrective retry.

### M2 — Multi-source context and safe evidence

M2 moves the pipeline from one failure summary to attempt-aware evidence assembled from the artifacts that explain a failure:

```text
report.json or bundle.zip
          │
          ▼
 safe input reader ──▶ attempt-aware report parser
          │                         │
          └──────────────┬──────────┘
                         ▼
              trace and HAR adapters
                         │
                         ▼
                 normalized Evidence
                         │
                         ▼
        deterministic redaction before prompt composition
```

M2 Tasks 1–13 now provide:

- typed `Evidence` and `FailedAttempt` contracts with provenance and severity
- recursive, retry-aware Playwright report ingestion
- safe report and bundle input handling with bounded artifact access
- trace evidence for actions, console messages, page errors, stdout, stderr, and network events
- HAR fallback evidence with bounded response-body previews
- deterministic, idempotent redaction of authorization values, cookies, API keys, query secrets, JSON secret fields, and vendor-prefixed tokens in normalized evidence
- pure redaction helpers that preserve evidence metadata while returning new objects
- deterministic severity/temporal ranking, network deduplication, and a 4,000-token evidence budget
- attempt-aware prompt orchestration with project, retry, flaky, provenance, and evidence-gap context
- deterministic CLI bundle packaging with safe rewritten artifact paths
- multipart ZIP uploads through `POST /analyze-bundle`, with streaming size limits and temporary-file cleanup
- synthetic production-shaped fixtures and prompt ablation tests proving report-only, trace, and trace-plus-HAR context

The security boundary is deliberate: common secrets are redacted from normalized artifact evidence before that evidence is composed into a prompt. This matters because prompt content is sent to a third-party model, and the model may quote evidence in its response. Report metadata, error messages, and stack traces remain caller-supplied prompt fields and must be reviewed separately. Generic URL path segments and locator-shaped action arguments remain documented limitations because they cannot be distinguished reliably from ordinary diagnostic values without more context.

The M2 workflow is documented in [Collecting Playwright Artifacts](docs/guides/collecting-artifacts.md). The guide covers native JSON reports, trace/HAR attachment paths, offline validation, ZIP bundling, API upload, and troubleshooting.

</details>

## M3 - Evaluate Real Playwright Failures

```mermaid
flowchart LR
    A["Native report"] --> B["Extract offline"]
    B --> C["Human sanitizes + labels"]
    C --> D["Predict with real LLM"]
    D --> E["Score offline"]
    E --> F["Compare baseline + inspect mistakes"]
```

This initial evaluation uses report messages/stacks, not M2 trace/HAR context.

M3 separates category, priority, and confidence. Unsupported diagnoses must
abstain as `unknown` with severity 5; supported categories require nonblank
evidence. A pure ranker orders supported analyses by priority, then confidence,
with stable ties and `unknown` last among priority-5 results. Ranking is a
library helper, not a change to the CLI/API's existing attempt order.

1. In `qa-platform-frontend`, retain CTRF and configure Playwright's native JSON
   reporter to write `test-results/playwright-report.json` in CI.
2. Extract review records (offline):
   ```bash
   uv run testexplain m3 extract /path/to/playwright-report.json --output .local/m3/qa-platform-frontend/review.json
   ```
3. Review **every field**, including IDs, titles, and file paths. Remove sensitive
   values, skip unsafe or duplicate cases, and provide `expected_category`,
   `expected_severity`, `expected_unknown`, and `label_rationale` for every
   retained case. Expected answers must come from a human, not an LLM. Retries
   of the same incident do not increase the distinct-incident count.
4. Set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`, then deliberately call
   the real gateway:
   ```bash
   uv run testexplain m3 predict .local/m3/qa-platform-frontend/review.json --output .local/m3/qa-platform-frontend/predictions.json
   ```
   `--fake` is available only for offline workflow checks, not accuracy claims.
5. Score with no network call:
   ```bash
   make m3-score REVIEWS=.local/m3/qa-platform-frontend/review.json PREDICTIONS=.local/m3/qa-platform-frontend/predictions.json
   ```

The JSON scorecard reports category accuracy, macro-F1 across all eight
categories, per-category precision/recall/F1, a confusion matrix, majority-class
baseline, unknown rate, severity MAE, and low/medium/high confidence diagnostics.
Target 30 distinct incidents; smaller sets are explicitly preliminary.

`.local/` is Git-ignored. Never commit raw reports, review records, labels,
predictions, or credentials. Extraction does **not** sanitize raw report fields;
review them before third-party transmission. This is evaluation, not fine-tuning.
CI logs are not accepted in M3; they require a future dedicated source adapter.
See [M3 learning notes and validation status](docs/milestones/M3.md).

<details>
<summary><strong>Gateway design — provider-independent reasoning</strong></summary>

All model calls go through the `Gateway` Protocol. The analysis pipeline depends only on a `generate(prompt) -> str` shape, not on a particular model provider.

- `FakeGateway` provides deterministic offline tests and dry runs.
- `OpenAICompatibleGateway` supports hosted routers and self-hosted inference servers through the standard `/v1/chat/completions` API.
- `AnthropicGateway` remains available for a direct Anthropic integration.

The CLI and API currently use `OpenAICompatibleGateway` for real analysis. Changing the model, router, or endpoint requires configuration rather than changes to the core pipeline.

</details>

## Quick start

### 1. Install dependencies

```bash
uv sync
```

### 2. Try the offline fake gateway

No API key or network connection is required:

```bash
make run-cli-fake
```

Or run the command directly:

```bash
uv run testexplain analyze tests/fixtures/sample_report.json --fake
```

### 3. Configure a real OpenAI-compatible endpoint

Copy the environment template:

```bash
cp .env.example .env
```

Edit `.env` and provide the endpoint, key, and model. For Gateframe:

```env
LLM_BASE_URL=https://router.gateframe.ai/v1
LLM_API_KEY=your-gateframe-key
LLM_MODEL=gateframe/opus-4.7
```

`.env` is ignored by Git. Never commit a real API key. The tracked `.env.example` file documents the required variable names without storing secrets.

For a no-auth self-hosted endpoint, keep `LLM_API_KEY=` present but empty. testExplain supplies an internal placeholder because the OpenAI client requires a non-empty value even when the server ignores authentication.

Run a real analysis:

```bash
uv run testexplain analyze tests/fixtures/sample_report.json
```

### 4. Run the HTTP API

```bash
make run-api
```

Then open `http://127.0.0.1:8000/docs`. The development-only local-path endpoint is:

```text
GET /analyze?report_path=tests/fixtures/sample_report.json&fake=true
```

Set `TESTEXPLAIN_ENABLE_LOCAL_PATH_API=true` before using that endpoint. It is
disabled by default so a public deployment cannot read caller-supplied server
paths. Use `fake=true` for an offline dry run.

To analyze a bundled report through the API:

```bash
curl -X POST http://127.0.0.1:8000/analyze-bundle \
  -F "bundle=@artifacts/failure-bundle.zip" \
  -F "fake=true"
```

See the [artifact collection guide](docs/guides/collecting-artifacts.md) for
the complete report, trace, HAR, bundling, and troubleshooting workflow.

## Shareable Demo Portal

`render.yaml` deploys the FastAPI portal as a Render free web service. It
supports the full 50 MiB ZIP-file limit, unlike serverless hosts with small
request-body caps. A free Render instance sleeps when idle, so the first request
can take roughly 30 seconds to wake.

### Deploy On Render

<details>
<summary><strong>Deployment configuration and quota guardrails</strong></summary>

1. Push the desired branch and connect `jaiswalkpraveen/testexplain` in Render.
2. Create a web service from this repository's `render.yaml` Blueprint.
3. In Render's Environment settings, set these secrets:

```text
LLM_BASE_URL=https://router.gateframe.ai/v1
LLM_API_KEY=your-demo-provider-key
LLM_MODEL=your-low-cost-demo-model
```

4. Set `TRUSTED_PROXY_IPS` to the immediate Render ingress address or addresses
   observed for the service, separated by commas. Only these peers may supply a
   forwarded client address for the demo quota. Without it, the portal uses the
   direct peer address: safe against spoofing, but colleagues can share a quota
   bucket.
5. Set a provider-side spending limit before enabling `LLM_API_KEY`. Removing
   that variable disables server-funded demo mode immediately.
6. Deploy and open the generated `https://...onrender.com` URL.

Demo mode is limited to 10 requests per client per hour in the single Render
process. It is a feedback-demo guardrail, not authentication or durable billing
protection. The counter resets after a restart; use authentication and a shared
store before treating it as a production quota system.

</details>

### Portal Providers

The browser never sends a provider URL. A colleague selects a named provider,
supplies a transient key and model, and the server maps the name to a fixed
trusted endpoint:

| Provider | Key is sent to | Example model |
| --- | --- | --- |
| Demo | server-configured `LLM_BASE_URL` | your configured low-cost model |
| OpenAI | `https://api.openai.com/v1` | `gpt-4.1-mini` |
| Anthropic | Anthropic Messages API | `claude-sonnet-4-5` |
| OpenRouter | `https://openrouter.ai/api/v1` | a model exposed by OpenRouter |

BYOK values are used only for the request and are not stored. Custom endpoints,
LAN model servers, and arbitrary `base_url` values are rejected by the public
portal to prevent server-side request forgery. Use the CLI or local API for
self-hosted endpoints.

### Colleague Feedback Flow

1. Run **Report only**.
2. Run **Report + trace**.
3. Run **Report + trace + HAR**.
4. Run **Missing trace** and confirm the evidence-gap warning is visible.
5. Optionally upload a real failure bundle larger than 4.5 MB and smaller than
   50 MiB to prove the portal is not constrained by a small serverless limit.
6. Optionally select OpenAI, Anthropic, or OpenRouter and enter a personal key
   and model.
7. Record whether the explanation, cited evidence, confidence, and next steps
   were clear and useful.

The four samples are synthetic M2 fixtures. They demonstrate **evidence
ablation**: hold the same failure constant, then observe how report-only,
trace, and HAR context change the available explanation. They do not yet prove
model answer quality; M3 and M4 add classification measurement and evaluation.

## Testing

```bash
make test
```

The automated suite uses `FakeGateway`, so it requires no API key, makes no network calls, and does not spend LLM tokens.

## Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| Data contracts and validation | Pydantic |
| LLM integration | OpenAI-compatible gateway, plus optional direct Anthropic gateway |
| Environment loading | python-dotenv |
| CLI | Typer |
| HTTP API | FastAPI + Uvicorn |
| Tests | pytest |
| Tooling | uv |

## Project layout

```text
src/testexplain/
├── models.py # FailureContext, Evidence, and FailureAnalysis contracts
├── ingestion/
│ ├── input_reader.py # safe report/bundle input
│ └── playwright.py # Playwright JSON → attempts and failure contexts
├── sources/
│ ├── trace.py # Playwright trace → normalized evidence
│ ├── har.py # HAR → fallback network evidence
│ └── common.py # shared source-adapter primitives
├── assembly/
│ └── redact.py # deterministic secret redaction before prompts
├── gateway.py # Gateway Protocol and fake/real implementations
├── core.py                   # prompt, parse, validate, retry, and orchestration pipeline
├── cli.py                    # testexplain analyze
└── api.py                    # FastAPI /analyze endpoint
tests/                        # one test module per source module
docs/milestones/              # per-milestone learning notes
```

## Roadmap

```mermaid
flowchart LR
    A["Now: close M3 real viability"] --> B["M4: broader evaluation"]
    B --> C["Memory + RAG"]
    C --> D["Flaky detection + debugging agents"]
    D --> E["Slack + MCP + multi-agent"]
    E --> F["Production hardening"]
```

The eval harness (M4) is the centerpiece: rigorous, testable evaluation of a non-deterministic system — the SDET-to-AI-engineer bridge.

### README convention going forward

Keep this page visual-first: **goal → progress → pipeline → next measurable
gate → runnable commands**. Update the milestone graphic and status table
together, distinguish implemented code from measured model quality, and put
detailed learning notes in `docs/milestones/` rather than growing a wall of text.
