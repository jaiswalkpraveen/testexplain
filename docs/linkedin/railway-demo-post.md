# Railway Demo Follow-up (Day 5–7)

**Post only after passing the pre-publication checklist. Attach a screenshot or screen recording of the upload UI.**

---

TestExplain is now live.

Upload a Playwright JSON report, provide your own LLM credentials (BYOK), and get a structured failure analysis for every failed test.

The pipeline running on the server is exactly the one from the previous posts: prompt contract → defensive parsing → Pydantic validation → corrective retries → structured output.

A few details worth knowing:

— Your API key is used only for that request. It is not stored, logged, or persisted.
— The report JSON is written to a temporary file, processed, and deleted. Nothing remains on the server after the response.
— You can choose the model and endpoint, not just the key. Works with any OpenAI-compatible provider.
— No API key at all? Pass `?fake=true` on the legacy endpoint to see the pipeline with deterministic fake responses.

I'd love specific feedback on:
— Are the categories matching what you'd assign?
— Is the evidence section pointing at the right parts of the error?
— Does the confidence value feel reasonable?
— Are the next steps actionable?

[Railway URL]
[GitHub repository]
