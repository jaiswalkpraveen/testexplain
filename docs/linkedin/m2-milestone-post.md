# M2 Milestone Post

**Attach `m2-pipeline-demo.mp4` from this folder when publishing.**

A few milestones ago, TestExplain could take a Playwright report and ask an LLM why a test failed.

That first version was useful—but it had a blind spot. A failure is rarely one string. The useful clues may be in a retry, a trace action, a browser console line, runner stderr, a network response, or a separate HAR file. Sending all of that directly to a model would create a second problem: the context might contain credentials.

M2 became the work of building the boundaries around the model.

Task by task, the pipeline now:

• gives failures and retries stable typed identities
• reads reports and bundles without trusting archive paths
• converts trace actions, console output, page errors, stdout/stderr, and network events into one `Evidence` shape
• pairs trace network streams correctly
• falls back to bounded HAR body previews
• sanitizes URLs and redacts secrets before prompt composition

The turning point was Task 8. The rule is deliberately simple: keep the diagnostic name, remove the value.

`Authorization: Bearer <redacted>`

`body={"api_key":"<redacted>"}`

The model can still understand that authentication was involved—but it never needs the credential itself.

The current mental model is:

`report/bundle → safe input → attempts → trace/HAR → Evidence → redact → rank/budget → prompt → LLM`

M2 Tasks 1–8: **266 tests passing**, offline and deterministic. The video shows a small code-and-output snapshot after each stage.

Next: choose the strongest evidence and fit it into a bounded context window.

Building in public, one reliability boundary at a time.

#AIEngineering #Testing #Playwright #Python #LLM #TestAutomation

Repository: https://github.com/jaiswalkpraveen/testlens
