# M1 LinkedIn Article (Day 3/4)

**Publish as a LinkedIn Article. Attach `m1-real-pipeline-demo.gif` after the problem/result setup.**

**Title: Asking for JSON Isn't Structured Output: Building a Reliable LLM Boundary with Pydantic**

---

## Why free-text explanations aren't enough

In M0 of TestExplain, I built a walking skeleton that turned a Playwright JSON report into a free-text LLM explanation per failure. It worked end to end, and the explanations were genuinely useful to read.

But "useful to read" is a low bar. A blob of text cannot answer:

— "Show me only product bugs this week."
— "How confident is the model about this one?"
— "What should I check first across all failures?"
— "We had 12 flaky failures, 3 environment issues, and 1 real bug."

These questions require structured, machine-readable output. Not paragraphs—fields.

## The contract

I defined what the LLM must return as a Pydantic model:

```python
class FailureAnalysis(BaseModel):
    test_title: str
    summary: str
    suspected_category: Category   # Literal["product bug", "api outage", ...]
    evidence: list[str]
    next_steps: list[str]
    confidence: float = Field(ge=0.0, le=1.0)
```

Every field has a purpose. `suspected_category` is a `Literal`—exactly one of eight allowed strings, nothing else. `confidence` is clamped between 0 and 1. `evidence` and `next_steps` are lists that render naturally in a UI. Pydantic enforces all of it at construction time.

## The insight that shaped the whole milestone

The allowed category values live in the model definition. The prompt that tells the LLM what to return is built from that same definition:

```python
_CATEGORY_LIST = ", ".join(f'"{c}"' for c in get_args(Category))
```

The prompt and the validator share one source of truth. Add a category, and it automatically appears in both the prompt and the validation. Remove one, same result. They can never drift apart.

This is the kind of invariant you don't notice until it saves you from a silent data corruption bug.

## The defensive boundary

The LLM is instructed to respond with nothing but valid JSON. Instructions reduce misbehavior—they do not eliminate it. The pipeline handles four real failure modes:

1. **Markdown fences.** The LLM may wrap the JSON in ```json...``` despite being told not to. `_strip_markdown_fences()` handles this: check for opening backticks, drop the fence line, drop the closing fence, keep the JSON.

2. **Not JSON at all.** Prose, apology, hallucinated explanation. `json.loads()` raises `JSONDecodeError`, which becomes a `ValueError` with a clear message.

3. **Valid JSON, invalid schema.** Wrong category, confidence out of range, missing required field. Pydantic raises `ValidationError`, which also becomes a `ValueError`.

4. **Almost-right output.** This is the most dangerous case—valid JSON, valid schema, wrong content. The model's job, not the validator's. The validator catches the easy cases; the eval harness (M4) will catch the hard ones.

Every failure mode produces the same exception type. The caller never needs to know which layer rejected the response.

## Corrective retry: why throwing away the attempt is wasteful

A network or API error means retrying the same request. That makes no sense for a semantic error—the LLM produced output, it was just wrong. A different approach: show the model its own mistake and let it fix it.

```python
for attempt in range(max_attempts):
    raw = gateway.generate(current_prompt)
    try:
        return parse_analysis(raw, test_title)
    except ValueError as exc:
        last_error = exc
        current_prompt = (
            f"Your previous reply was invalid: {exc}\n\n"
            f"Original task:\n{prompt}\n\n"
            "Respond again with ONLY the corrected JSON object."
        )

raise ValueError(
    f"LLM failed to produce valid JSON after {max_attempts} attempts."
)
```

The validation error message contains the exact field that failed and why. The model receives this as context alongside the original task. In practice, the second attempt usually succeeds—the model corrects the exact mistake described in the error.

The loop is bounded to three attempts. After exhaustion, the error propagates up to the CLI or API. A loud crash beats a garbage analysis stored silently.

## Deterministic testing of a probabilistic system

The architecture makes the entire pipeline testable without an API key, network access, or token spend.

`Gateway` is a Protocol—a shape, not a class:

```python
class Gateway(Protocol):
    def generate(self, prompt: str) -> str: ...
```

The production gateway calls the real LLM. The test gateway, `FakeGateway`, returns scripted strings:

| Scenario | Fake response |
|---|---|
| Valid output | Correct JSON → passes validation |
| Markdown fenced | ```json\n{...}\n``` → fences stripped, then valid |
| Malformed JSON | `{bad` → JSONDecodeError → ValueError |
| Schema violation | Valid JSON with wrong category → ValidationError → ValueError |
| Recovery | First call invalid, second valid → retry succeeds |
| Exhaustion | Three invalid calls → ValueError raised |

Every scenario runs in the same test suite, same command, under 50 milliseconds. If the retry loop logic changes, the tests catch what broke before the code reaches a real LLM.

## What this enables

Structured output unlocks what free text cannot:

— A FastAPI endpoint that returns `list[FailureAnalysis]` with automatic OpenAPI docs and response validation.
— A browser UI that renders categories, evidence lists, and next steps in a structured card layout instead of a text block.
— The ability to filter, sort, and aggregate failure data.
— A BYOK (bring your own key) upload page that accepts a Playwright report and returns machine-usable triage for every failure.

## What's next

M0 proved the path. M1 made the output reliable. M2 will bring multi-source context together: Playwright traces, console logs, and HAR/network evidence normalized into one `FailureContext`, with the LLM citing correlated evidence across sources.

The most important takeaway from M1: practical AI engineering is a single probabilistic call wrapped in ordinary software engineering. The Pydantic model, the string manipulation, the retry loop, the Protocol seam, the test doubles—none of this is AI. It's the same discipline that makes HTTP clients reliable, database transactions safe, and API contracts enforceable. The LLM is just the last mile.

---

**About the author:** I'm an SDET building TestExplain in public, one milestone per week. Framework-free, fundamentals-first. All code is at [GitHub repo link].
