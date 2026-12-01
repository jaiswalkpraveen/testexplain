# Validate a real Playwright report

This is the repeatable path used to run a real QA repository's report through
testExplain. It separates three claims that are easy to blur:

1. **The report is real** — it came from an unmodified test suite.
2. **The plumbing works** — parsing, inspection, and rendering handle it.
3. **The model is useful** — only a human-labelled scorecard can show this.

## 1. Generate a native Playwright JSON report

In the Playwright repository:

```bash
npx playwright test --reporter=json > playwright-report.json
```

Use your normal environment variables and test filters. A failing test run
still writes the report. HTML, CTRF, and Monocart output are **not** native
JSON. If the run needs a global setup that logs into accounts or mutates data,
create a separate config without that setup instead of weakening test
assertions to manufacture a result.

## 2. Inspect before any model call

Start the portal locally and open http://127.0.0.1:8000:

```bash
make run-api
```

Upload the report and choose **Inspect report (no AI)**. Inspection parses the
report on the server but never constructs a model gateway or spends demo
quota. It shows failed attempts, retries, flaky status, and run-level errors.
Retries are separate attempts, not independent incidents. Zero failures does
not prove every test passed — check skipped tests and setup errors.

Equivalent API calls:

```bash
curl -X POST http://127.0.0.1:8000/inspect \
 -H 'Content-Type: application/json' \
 -d "{\"report\": $(jq -Rs . < playwright-report.json)}"
```

## 3. Analyze only after privacy review

Choose one mode:

| Mode | Model called? | Use it for |
| --- | --- | --- |
| Dry run | No | Verifying the full UI round-trip with placeholder verdicts |
| Demo (server key) | Yes | Public sample inputs only, when the server has `LLM_*` configured |
| BYOK provider | Yes | Your reviewed, sanitized report with your own key |

AI analysis sends report titles, paths, messages, and stacks to the selected
provider. Artifact redaction does not sanitize those raw report fields. Review
the input and tick the consent checkbox first; dry run is exempt because no
model is called. Results are labelled as unverified suggestions and can be
downloaded as JSON.

## 4. Browser regression test

`tests/browser/` contains a portable Chrome regression suite. It needs a
Playwright installation; this project does not vendor Node dependencies:

```bash
NODE_PATH=/path/to/node_modules \
node /path/to/node_modules/@playwright/test/cli.js test \
 --config=tests/browser/playwright.config.cjs --workers=1
```

It uses the public sample report by default. To check a private real report
without committing it:

```bash
TESTEXPLAIN_REPORT=/path/to/playwright-report.json \
TESTEXPLAIN_EXPECTED_ATTEMPTS=4 \
NODE_PATH=/path/to/node_modules \
node /path/to/node_modules/@playwright/test/cli.js test \
 --config=tests/browser/playwright.config.cjs --workers=1 \
 -g "human imports a report"
```

## Honest limits

- A green portal run with the fake gateway proves plumbing, not diagnosis
 quality.
- Several failed attempts in one run may share one root cause; count distinct
 incidents, not attempts, for evaluation.
- Do not commit real company reports, extracts, labels, predictions, or
 credentials. Keep them under an ignored path such as `.local/`.
