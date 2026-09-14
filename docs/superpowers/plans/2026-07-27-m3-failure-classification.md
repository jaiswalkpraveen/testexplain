# M3 Failure Classification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Strengthen the existing M1 categorical verdict into a guarded, severity-aware, calibrated classification pipeline with a compact labeled evaluation set.

**Architecture:** Preserve the M1 `Category` `Literal` and its eight values for compatibility. Add validated severity, explicit `unknown` abstention behavior, deterministic ranking, and offline metrics. Do not add Git diff ingestion here; that is M4.5.

**Tech Stack:** Python 3.11+, Pydantic v2, pytest, standard-library JSON/CSV/statistics, existing Gateway/FakeGateway. No new framework or provider dependency.

---

## Scope and contracts

The existing category values are: `product bug`, `api outage`, `environment`, `infrastructure`, `network`, `automation bug`, `flaky`, and `unknown`. M1 already validates category, confidence, evidence, and next steps. M3 strengthens this contract; it does not introduce categorization for the first time.

Preserve `analyze_report()`, report-only behavior, FakeGateway tests, and compact prompts. Do not send raw CI logs or Git diffs in M3.

---

### Task 1: Validated severity model

**Files:** `src/testexplain/models.py`, `tests/test_models.py`

- [ ] Add tests that accept severity 3, reject 0/6/-1/1.5, and confirm `unknown` remains valid.
- [ ] Run `uv run pytest tests/test_models.py -q`; confirm new severity tests fail before implementation.
- [ ] Add `severity: int = Field(default=1, ge=1, le=5)` to `FailureAnalysis`.
- [ ] Document scale: 1 minor, 2 low, 3 significant, 4 high-impact, 5 critical.
- [ ] Run `uv run pytest tests/test_models.py -q && make test`.
- [ ] Commit with `feat: add validated failure severity`.

### Task 2: Guarded classification prompt

**Files:** `src/testexplain/core.py`, `tests/test_core.py`

- [ ] Add failing prompt tests for the severity field, the 1–5 scale, the `unknown` option, and an evidence requirement for non-unknown categories.
- [ ] Run `uv run pytest tests/test_core.py -q`; confirm RED.
- [ ] Extend `build_prompt()` with severity instructions and this policy: choose `unknown` when evidence is insufficient; provide at least one specific evidence item for every non-unknown result; do not infer absent facts.
- [ ] Add `severity` to valid fake gateway JSON responses and parser assertions.
- [ ] Run `uv run pytest tests/test_core.py -q && make test`.
- [ ] Commit with `feat: guard failure classification prompt`.

### Task 3: Deterministic confidence and triage ranking

**Files:** create `src/testexplain/classification.py`; create `tests/test_classification.py`; modify `src/testexplain/core.py` only if needed to call the helper.

- [ ] Add failing tests for a pure `rank_analysis()` function: higher severity ranks first; equal severity uses higher confidence; equal values preserve input order; `unknown` is never promoted above a supported category solely because of confidence.
- [ ] Run `uv run pytest tests/test_classification.py -q`; confirm RED.
- [ ] Implement typed, pure helpers with no LLM/provider imports: `confidence_band(value)` returns `low` for [0,.4), `medium` for [.4,.75), and `high` for [.75,1]; `rank_analysis(items)` returns a new list sorted deterministically by severity, confidence, and original position.
- [ ] Add tests for confidence boundaries 0.0, 0.4, 0.75, and 1.0.
- [ ] Run focused tests and `make test`.
- [ ] Commit with `feat: add deterministic triage ranking`.

### Task 4: Compact labeled dataset

**Files:** create `tests/fixtures/m3/labeled_failures.json`; create `tests/fixtures/m3/README.md`; create `tests/test_m3_dataset.py`.

- [ ] Add at least 30 sanitized, short records. Each record must contain `id`, `error_message`, `error_stack`, `expected_category`, `expected_severity`, and `expected_unknown`.
- [ ] Use examples across every existing category, including at least three `unknown` cases and at least three flaky cases.
- [ ] Add tests that validate required keys, allowed categories, severity range 1–5, unique IDs, and bounded input length per record.
- [ ] Run `uv run pytest tests/test_m3_dataset.py -q`; expect PASS after fixture creation.
- [ ] Document that labels are human ground truth, not LLM output.
- [ ] Commit with `test: add labeled failure classification set`.

### Task 5: Offline classification scorecard

**Files:** create `src/testexplain/evaluation.py`; create `tests/test_evaluation.py`; create `scripts/evaluate_m3.py`.

- [ ] Add failing tests for accuracy, per-category precision/recall, macro-F1, majority-class baseline, unknown rate, and severity mean absolute error.
- [ ] Run `uv run pytest tests/test_evaluation.py -q`; confirm RED.
- [ ] Implement pure functions accepting expected and predicted `FailureAnalysis` values; do not call an LLM and do not require a network/API key.
- [ ] Ensure division-by-zero cases return 0.0 rather than crashing.
- [ ] Make `scripts/evaluate_m3.py` load the JSON fixture and a deterministic prediction fixture, then print a compact JSON scorecard with dataset size, accuracy, macro-F1, unknown rate, severity MAE, and majority baseline accuracy.
- [ ] Run `uv run pytest tests/test_evaluation.py -q && make test`.
- [ ] Commit with `feat: add offline classification scorecard`.

### Task 6: API/CLI compatibility and documentation

**Files:** modify `src/testexplain/api.py`, `src/testexplain/cli.py`, `tests/test_api.py`, `tests/test_cli.py`, `docs/milestones/M3.md`, `README.md`.

- [ ] Add failing contract tests showing serialized analyses contain `severity` while old report-only requests still work.
- [ ] Run focused API/CLI tests and confirm RED.
- [ ] Expose severity in existing JSON/CLI output without removing or renaming M1 fields.
- [ ] Keep category labels stable; do not migrate to the proposed five-value enum unless Task 5 proves the current taxonomy inadequate.
- [ ] Add M3 learning notes covering classification, guardrails, abstention, confidence, baseline, precision/recall, and confusion matrices.
- [ ] Update README milestone status and exact scorecard command.
- [ ] Run `make test` and `uv run python scripts/evaluate_m3.py`; record results in `docs/milestones/M3.md`.
- [ ] Commit with `docs: document M3 classification results`.

## M3 acceptance criteria

- Existing M1 category values and clients remain compatible.
- Invalid categories and severity values fail validation.
- Weak evidence can produce `unknown` rather than a forced category.
- Ranking is deterministic and tested at boundaries.
- At least 30 sanitized labeled cases are evaluated offline.
- The classifier scorecard beats a majority-class baseline or documents why the taxonomy/prompt must change.
- `make test` passes without an API key.
- No Git subprocess, diff parser, or diff content is introduced.
