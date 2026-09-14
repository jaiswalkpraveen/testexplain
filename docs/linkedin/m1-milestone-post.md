# M1 Milestone Post (Day 1)

**Post directly to LinkedIn feed. Attach `m1-real-pipeline-demo.gif` at the end.**

---

Asking an LLM for JSON is easy. Building a pipeline that refuses unreliable JSON is the actual engineering work.

Week 2 of building TestExplain (renamed from TestLens after AI "helpfully" suggested the same name to half of LinkedIn).

M0 proved the path: Playwright JSON report → parser → prompt → Claude → free-text explanation.

M1 is done. Every failure analysis is now:

— validated JSON against a two-way contract (the prompt lists the exact fields, Pydantic enforces them at construction)
— parsed through a defensive boundary: strip optional markdown fences → decode JSON → validate with Pydantic
— self-correcting: invalid output goes back to the model with the exact schema violation as feedback, up to 3 total attempts
— failing explicitly after exhaustion: a loud error beats a plausible-but-wrong analysis

Three things that surprised me most:

1. **LLM output is untrusted input.** Same instinct as validating a POST body. Don't trust it because you asked nicely—prove it at the boundary before letting it anywhere near the rest of your system.

2. **Validation errors are usable feedback.** You can't retry a 503 or a 401, but with an LLM you can show the exact validation error and let it fix its own mistake. The second try is often correct.

3. **The full retry loop is testable without an API key.** `FakeGateway` scripts every possible response: valid JSON, fenced JSON, malformed, schema violation, recovery, exhaustion. Deterministic, offline, free. Same discipline as mocking an HTTP client.

Attaching the end-to-end real pipeline demo.

A deeper standalone article on the full pipeline is coming in a few days—covering the prompt contract, defensive parsing, Pydantic validation, corrective retries, and deterministic testing in more detail.

M2 next: joining Playwright trace, console log, and HAR/network evidence under a single token-budgeted context. The payoff: correlated evidence like "this 503 preceded the timeout" instead of isolated failure text.

---

**Post comments (publish separately):**

[Link to repository: https://github.com/jaiswalkpraveen/testlens]

---

**Suggested discussion prompt in the post body (optional):**

What reliability boundary would you put around LLM output before trusting it in a production triage workflow?
