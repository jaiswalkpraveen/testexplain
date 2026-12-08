# Milestone status

Last verified: **2026-12-08**. This separates working software from measured
diagnosis quality. A passing test suite is not an accuracy score.

| Milestone | In simple terms | What is available | Status / remaining work |
| --- | --- | --- | --- |
| M0 — Working foundation | Give a report to the tool and get an explanation | Playwright ingestion, provider gateway, CLI, HTTP API, and portal | Implemented; offline tests and hosted report analysis verified |
| M1 — Structured answers | Return predictable fields instead of a text blob | Validated summary, category, confidence, evidence, next steps, and corrective retries | Implemented; covered by the passing Python suite |
| M2 — More useful evidence | Read the report together with its attached trace and network evidence | Attempt-aware ingestion, safe ZIP handling, trace/HAR adapters, redaction, deduplication, prompt budgets, packaging, and upload | Implemented; hosted trace and trace/HAR samples returned structured answers citing the supplied 503 |
| M3 — Classification and priority | Categorize failures, prioritize them, and admit when evidence is insufficient | Eight categories, severity, abstention guardrails, deterministic ranking, extraction, prediction, and offline scoring | Implementation tested; **real-incident acceptance pending** human sanitization/labels and a deliberate scorecard |
| M4 — Broader quality evaluation | Measure whether answers are useful, not merely valid JSON | M3 already provides category/priority metrics; broader evaluation and judge work remains | Not complete; do not confuse the existing scorer with full M4 acceptance |
| M4.5 — Change-aware triage | Use relevant code changes as additional evidence | A plan exists for selected, redacted, budgeted diff hunks | Planned, not implemented; depends on evaluation |
| M5–M12 — Later capabilities | Add history, retrieval, flaky detection, integrations, routing, and hardening | Roadmap direction only | Not accepted or verified; detailed scope must be confirmed before implementation |

## Verification record

| Check | Result | Boundary |
| --- | --- | --- |
| Python regression suite | **541 passed** | Includes parsing, evidence assembly, structured outputs, provider errors, classification, and evaluation; no live model used |
| Local Chrome portal suite | **6 passed** | Upload, inspect, dry-run download, consent, invalid input, run-level errors, and stale-result cleanup; external provider failure is simulated |
| Hosted report-only JSON | **3 successful API requests** | Public synthetic data; non-placeholder `unknown`, severity 5, with evidence |
| Hosted report-only ZIP | **2 successful API requests** | Public synthetic data; non-placeholder `unknown`, severity 5, with evidence |
| Hosted report + trace | **1 successful API request** | `api outage`, severity 2; cited checkout HTTP 503 |
| Hosted report + trace + HAR | **1 successful API request** | `api outage`, severity 2; cited checkout HTTP 503 and unavailable-service response body |
| Hosted missing-trace report | **1 successful API request** | `unknown`, severity 5; stated the evidence limitation |
| Hosted human-facing JSON workflow | **Passed in Chrome** | Upload → inspect → privacy consent → real AI → download; downloaded mode was `ai` |
| Hosted human-facing trace/HAR ZIP workflow | **Stopped at HTTP 429** | Inspection completed, but analysis reached the intentional 10-per-hour demo limit; a full hosted ZIP UI success is **not** claimed |
| Real-report offline extraction | **4 unique attempt records extracted** | Kept locally and unlabelled; one shared symptom, not four distinct incidents; nothing sent to a model |
| Prediction → saved file → offline CLI scoring | **Passed with synthetic input and fake gateway** | Verifies command wiring only; no model-quality claim |
| Real-incident quality scorecard | **Not run** | No human-reviewed distinct real-incident dataset available; accuracy/F1 remain unmeasured |

Eight AI requests succeeded in this verification run, including the JSON browser
workflow. The next AI request reached the documented quota. No quota bypass,
provider configuration change, or private-report transmission was performed.
The exact hosted model identifier was not independently verified. Earlier
transient 502 responses were not reproduced by these eight successful calls;
this small run does not establish a reliability guarantee.

Existing warnings: Starlette/httpx test-client deprecation and Node module API
deprecation. Neither caused a regression failure.

## What comes next

1. After the quota resets, complete the hosted trace/HAR ZIP browser analysis
   and download check. Direct ZIP API success is already verified.
2. Have a human sanitize and label distinct real incidents, targeting 30;
   smaller datasets must be explicitly preliminary. Retries and shared symptoms
   do not count as independent incidents. Never generate ground truth with AI.
3. Run real M3 predictions on those reviewed inputs, score offline, compare the
   majority baseline, and inspect category/priority errors and overconfidence.
4. Record model, prompt version, date, count, metrics, and limitations before
   accepting M3 and progressing to M4.

See the [evaluation workflow](../guides/evaluation.md) and
[M3 acceptance notes](M3.md). Private reports and review data stay in ignored
local storage, never in Git.
