# M4.5 Change-Aware Triage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add selected Git diff hunks as redacted, budgeted evidence and prove whether they improve failure classification enough to justify their token cost.

**Architecture:** The stable core interface accepts a caller-provided `.diff` or `.patch` file. It parses unified diff hunks into normalized evidence, filters and ranks them against the failed attempt, redacts them, and sends only a hard-bounded selection through the existing M2 assembler and prompt pipeline. An optional CLI Git helper may generate a diff, but it is only an adapter that feeds the same file-based path; the analysis core never shells out to Git.

**Tech Stack:** Python 3.11+, Pydantic v2, pytest, standard-library `re`, `pathlib`, and `subprocess` only for the optional CLI adapter; existing M2 evidence/assembly and M4 evaluation harness; no GitPython or LLM framework.

---

## Product rule

**Minimum useful context is the product rule.** A diff is not automatically valuable context. Every implementation must:

- parse before prompting;
- exclude binary, generated, vendored, lockfile, minified, and formatting-only changes where possible;
- rank paths and hunks related to the failure first;
- redact before prompt construction;
- enforce a dedicated initial diff budget of 1,000–1,500 estimated tokens;
- record truncation and provenance;
- compare quality against token usage with M4 ablation evaluation.

The system must analyze normally when no relevant diff survives filtering.

---

## Stable interfaces

Primary CLI contract:

```text
testexplain analyze REPORT --diff CHANGES.diff
```

Optional convenience contract, added only after the file path works:

```text
testexplain diff --base BASE --head HEAD --output CHANGES.diff
```

The analyzer must not default to `HEAD~1`. The caller must choose explicit revisions. For pull requests, the caller/CI should provide the merge-base comparison appropriate to its event; TestExplain does not infer CI provider semantics.

Normalized hunk fields:

```text
DiffHunk(path, old_start, old_count, new_start, new_count,
         added_lines, removed_lines, context_lines, header)
```

Diff evidence uses the existing normalized `Evidence` shape with `source="diff"` and `provenance="git"` (extend the source/provenance literals only where M2's model requires it).

---

### Task 1: Add diff hunk models and parser

**Files:** create `src/testexplain/sources/diff.py`; create `tests/test_diff.py`; modify `src/testexplain/models.py` only for normalized source/provenance literals.

- [ ] Add failing tests for one-file/multi-hunk unified diffs, new files, deleted files, renamed files, empty diffs, malformed hunk headers, and CRLF input.
- [ ] Run `uv run pytest tests/test_diff.py -q`; confirm RED.
- [ ] Implement a standard-library parser that recognizes `diff --git`, `---`, `+++`, and `@@ -old,count +new,count @@` lines; preserve path names and added/removed/context lines; return warnings instead of crashing on malformed sections.
- [ ] Reject binary bodies as textual hunks and mark them as skipped.
- [ ] Keep parser output independent of prompts, gateways, and Git subprocesses.
- [ ] Run focused tests and `make test`.
- [ ] Commit with `feat: parse unified diff hunks`.

### Task 2: Filter and rank relevant hunks

**Files:** create `src/testexplain/assembly/diff_select.py`; create `tests/test_diff_select.py`.

- [ ] Add failing tests for exact failed-file matches, stack-frame path matches, nearby line-number matches, unrelated files, generated/lock/vendor exclusions, and deterministic tie ordering.
- [ ] Run `uv run pytest tests/test_diff_select.py -q`; confirm RED.
- [ ] Implement pure selection functions accepting `DiffHunk` records plus failed file and stack paths. Rank in this order: exact failure path; stack-frame path; path-area match; production source; test-only; unrelated.
- [ ] Exclude common lockfiles, generated/minified files, vendored directories, binary changes, and whitespace-only hunks before ranking.
- [ ] Preserve stable input order for equal scores.
- [ ] Run focused tests and `make test`.
- [ ] Commit with `feat: rank relevant diff hunks`.

### Task 3: Redact and hard-budget diff evidence

**Files:** modify existing M2 redaction/assembly modules; create `tests/test_diff_budget.py`.

- [ ] Add failing tests for secrets in added lines, authorization headers, query parameters, JSON secret keys, truncation at the budget, warnings, and no-diff fallback.
- [ ] Run `uv run pytest tests/test_diff_budget.py -q`; confirm RED.
- [ ] Route selected hunk text through the existing redaction implementation before serialization.
- [ ] Add a dedicated diff budget with initial default 1,200 estimated tokens and a configurable hard maximum between 1,000 and 1,500 for the first implementation.
- [ ] Estimate deterministically using the existing M2 policy; never call a tokenizer or an LLM for budgeting.
- [ ] Return selected evidence, estimated tokens, skipped-file warnings, and truncation metadata.
- [ ] Run focused tests and `make test`.
- [ ] Commit with `feat: budget redacted diff evidence`.

### Task 4: Integrate diff evidence into analysis

**Files:** modify `src/testexplain/core.py`, `src/testexplain/models.py`, `tests/test_core.py`, `tests/test_api.py`, `tests/test_cli.py`.

- [ ] Add failing tests for report-only compatibility, report plus diff, prompt inclusion of only selected hunks, warnings for empty/invalid diffs, and one analysis per failed attempt.
- [ ] Run focused tests and confirm RED.
- [ ] Add an optional diff path/input to the new M2 analysis entry point rather than adding a separate `git_diff` blob to legacy `FailureContext`.
- [ ] Convert selected hunks to normalized evidence and pass them through the same redaction, deduplication, ranking, and prompt assembly path as trace/HAR evidence.
- [ ] Include source/path/hunk provenance in the prompt, but do not include discarded hunk text.
- [ ] Keep `analyze_report()` and old JSON/API requests unchanged when no diff is supplied.
- [ ] Run focused tests and `make test`.
- [ ] Commit with `feat: enrich triage with diff evidence`.

### Task 5: Add diff-file CLI support

**Files:** modify `src/testexplain/cli.py`; modify `tests/test_cli.py`; modify `README.md`.

- [ ] Add a failing CLI test for `testexplain analyze REPORT --diff CHANGES.diff`.
- [ ] Run `uv run pytest tests/test_cli.py -q`; confirm RED.
- [ ] Implement the option as a path to a caller-provided file; validate that it exists and is a regular file; return a concise user-facing error for missing or unreadable files.
- [ ] Document that CI generates the diff and TestExplain consumes it; show the diff file as an auditable artifact.
- [ ] Run CLI tests and `make test`.
- [ ] Commit with `feat: accept diff files in analyze command`.

### Task 6: Add optional Git generation wrapper

**Files:** create `src/testexplain/git_diff.py`; create `tests/test_git_diff.py`; modify `src/testexplain/cli.py`; modify `tests/test_cli.py`.

- [ ] Add failing tests using a temporary repository for explicit base/head revisions, missing revisions, timeout, non-zero Git exit, and output-file creation.
- [ ] Run `uv run pytest tests/test_git_diff.py -q`; confirm RED.
- [ ] Implement a narrow subprocess wrapper using an argument list (never `shell=True`), `git diff --no-color --unified=3 BASE HEAD`, a timeout, captured stderr, and a maximum output-size guard.
- [ ] Require explicit `--base` and `--head`; do not implement `HEAD~1` as a default.
- [ ] Make the wrapper write the resulting diff file or return a clear failure; do not analyze directly inside this helper.
- [ ] Run focused tests and `make test`.
- [ ] Commit with `feat: add optional git diff generator`.

### Task 7: Evaluate whether diff context earns its tokens

**Files:** create `tests/fixtures/m45/`; create `tests/test_m45_ablation.py`; create `scripts/evaluate_m45.py`; create `docs/milestones/M4.5.md`; modify `README.md`.

- [ ] Add sanitized cases where the failure is explainable from existing evidence, cases where a changed hunk disambiguates product vs test bug, and cases where the diff is irrelevant noise.
- [ ] Add FakeGateway ablations for: report/trace/network baseline; baseline plus all bounded diff; baseline plus selected diff hunks.
- [ ] Measure category accuracy, precision/recall, explanation evidence quality, estimated prompt tokens, truncation rate, latency, and cost proxy.
- [ ] Run `uv run pytest tests/test_m45_ablation.py -q`; expect offline PASS.
- [ ] Run `uv run python scripts/evaluate_m45.py`; print a compact JSON scorecard.
- [ ] Declare the feature successful only if selected diff improves useful evaluation outcomes without exceeding the configured token budget; otherwise document that diff context is not worth its cost for the evaluated set.
- [ ] Document the difference between “changed lines” and “the exact commit that introduced the bug”; do not claim commit attribution without commit-history evidence.
- [ ] Run `make test` and record results in `docs/milestones/M4.5.md`.
- [ ] Commit with `docs: evaluate change-aware triage`.

## M4.5 acceptance criteria

- The core accepts a reproducible diff file and never requires a Git repository.
- Optional Git generation is a thin, explicit, bounded, non-shell subprocess wrapper.
- No implicit `HEAD~1` behavior exists.
- Irrelevant or oversized diffs do not enter the prompt unbounded.
- Diff evidence is redacted, ranked, provenance-aware, and truncation-aware.
- Report-only behavior remains compatible.
- Offline ablation measures quality and token cost.
- `make test` passes without an API key.
- The final milestone claim is evidence-based: diff context must earn its token cost.
