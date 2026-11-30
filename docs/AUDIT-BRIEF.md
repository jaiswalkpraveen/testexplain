# TestExplain — Milestone Audit Brief

> **Historical snapshot, not current status.** The counts and pending-task lists
> below predate completion of M2 and implementation of M3. For current progress
> use [README](../README.md) and [M3 validation notes](milestones/M3.md).

**Purpose:** Give an LLM judge enough context to audit progress, quality, and scope discipline.

**Repo:** TestExplain (formerly TestLens), branch `main`.

**Current verification:** `uv run pytest -q` → **171 tests passed**.

---

## 1. Project

TestExplain is an AI-native test-failure triage tool. It ingests Playwright artifacts, correlates them, and asks an LLM to explain why a test failed as validated structured JSON.

The project is also a learning path for an SDET moving into Python and AI engineering. The roadmap is M0–M12, with one milestone in flight at a time.

### Deliberate constraints

- Framework-free AI implementation until M11; no LangChain/LangGraph yet.
- All model calls go through `src/testexplain/gateway.py`.
- Ingestion is deterministic and separate from LLM reasoning.
- Tests run offline through `FakeGateway`; no API key is required.
- TDD: failing test first, minimal implementation, verification.

---

## 2. Milestone status

| Milestone | Capability | Status |
|---|---|---|
| M0 | Walking skeleton: report → LLM explanation → CLI/API | ✅ Complete |
| M1 | Structured `FailureAnalysis` JSON + validation retry | ✅ Complete |
| M2 | Multi-source context: trace, console, network, HAR | 🚧 In progress — Tasks 1–7 of 13 complete |
| M3 | Categorization, severity, confidence, guardrails | ⬜ Pending |
| M4 | Evaluation harness and LLM-as-judge | ⬜ Pending |
| M5–M12 | Memory, RAG, flaky detection, agents, Slack, MCP, routing, hardening | ⬜ Pending |

### M0 complete

- Playwright report ingestion
- LLM gateway seam with `Gateway`, `FakeGateway`, and real provider client
- CLI: `testexplain analyze report.json --fake`
- FastAPI `/analyze` endpoint
- Basic web UI, README, deployment configuration

### M1 complete

- Pydantic `FailureAnalysis` schema
- Structured JSON prompting
- JSON parsing and validation
- Retry/self-correction loop that sends validation errors back to the model
- BYOK web UI and deployment configuration

---

## 3. M2 audit target

**Design/spec:** `docs/superpowers/specs/2026-07-12-m2-multi-source-context-design.md`
**Implementation plan:** `docs/superpowers/plans/2026-07-12-m2-multi-source-context.md`
**Learning notes:** `docs/milestones/M2.md`

### M2 design contract

- The Playwright JSON report is the only correlation authority.
- Artifacts belong to an attempt only when listed in that result's `attachments`.
- Filenames and timestamps must never guess artifact associations.
- Every unexpected `failed` or `timedOut` result is analyzed separately.
- Expected failures are excluded.
- A failure that later passes is marked flaky/eventually passed.
- Evidence is normalized into typed records containing source, provenance, summary, severity, and optional timestamp.
- Evidence budget is approximately 4,000 input tokens per failed attempt, estimated as `ceil(character_count / 4)`.
- Trace network evidence is preferred; HAR is fallback/enrichment.

### Completed M2 tasks

1. Evidence, attachment, and failed-attempt models; stable attempt identity; flaky outcome.
2. Recursive, attempt-aware Playwright report ingestion.
3. Safe report/bundle input reader with ZIP traversal and size protections.
4. Playwright trace action adapter with version handling and wall-time conversion.
5. Trace console, page-error, stdout, and stderr parsing.
6. Trace network parsing, including resource snapshots, transport failures, status severity, and URL sanitation.
7. HAR adapter for plain HAR and HAR ZIP, with bounded failed-body previews.

### Pending M2 tasks

8. Redaction of authorization, cookies, API keys, query secrets, and sensitive JSON fields.
9. Evidence assembly and budgeting: deduplication, ranking, truncation metadata, and partial-failure handling.
10. Prompt/orchestration: `analyze_input`, one analysis per failed attempt, and report-only compatibility.
11. CLI bundle packaging: `testexplain bundle REPORT --output BUNDLE`.
12. Multipart API endpoint and optional ZIP upload in the UI. This requires explicit approval before adding `python-multipart`.
13. Sanitized real fixtures, source-ablation evaluation, artifact-collection guide, README update, and complete M2 learning notes.

### M2 definition of done

The LLM must cite specific correlated evidence, for example:

> “The 503 on `/api/x` at 12:04 preceded the timeout.”

M2 is **not complete yet** because Tasks 8–13 remain.

---

## 4. Architecture to audit

```text
report.json or bundle.zip
        ↓
safe input reader
        ↓
recursive attempt-aware report parser
        ↓
trace/HAR adapters
        ↓
normalized evidence
        ↓
redaction → deduplication → ranking → token budget
        ↓
prompt builder
        ↓
LLM gateway
        ↓
structured FailureAnalysis
```

Relevant layout:

```text
src/testexplain/
├── gateway.py
├── models.py
├── core.py
├── api.py
├── cli.py
├── ingestion/
│   ├── playwright.py
│   └── input_reader.py
└── sources/
    ├── trace.py
    ├── har.py
    ├── network.py
    └── common.py
```

The future M2 `assembly/` package has not been implemented yet.

---

## 5. Known deviations and open concerns

- The plan originally named `ingestion/bundle.py`; the implementation uses `ingestion/input_reader.py`. Behavior is equivalent, but naming drift should be assessed.
- `sources/network.py` and `sources/common.py` were extracted during HAR work to share network normalization.
- No linter or type checker is configured yet; pytest is the current verification tool.
- No `foundations/` theory artifacts have been committed yet.
- No CI workflow exists yet; eval-gating is planned for M4.
- No ADR directory exists yet, although the roadmap expects ADRs for major decisions.
- Redaction is planned for M2 as a minimal safety layer and again in M12 for production hardening; this is intentional.

---

## 6. Questions for the judge

1. Is the stage split — input reader → parsers → adapters → assembly → prompt — clean enough to keep adapters independent of prompts and archive formats out of prompt code?
2. Is `ceil(chars / 4)` a reasonable deterministic estimator for M2, or does it weaken the context-engineering goal?
3. Is deduplication using method, normalized URL, rounded start time, status, and body hash sound, or too lossy?
4. Are pending Tasks 8–13 correctly scoped to M2, or is anything actually M3/M4 scope creep?
5. Should M2 finish first, or should the M4 evaluation harness be pulled forward to support the M2 ablation test?
6. What is the biggest architectural risk being carried into M3–M5?
