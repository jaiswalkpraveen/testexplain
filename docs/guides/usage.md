# Configuration, CLI, and API

[Back to README](../../README.md)

## Local setup

Install Python 3.11+ and [uv](https://docs.astral.sh/uv/), then run `uv sync`
from the repository root. Inspection and fake analysis require no model key.

```bash
make run-cli-fake
make run-api
```

The portal is at http://127.0.0.1:8000 and the interactive API reference is at
http://127.0.0.1:8000/docs. Stop the server with Ctrl-C.

## Configure a real model

Create an ignored `.env` in the repository root with your provider's endpoint,
key, and model identifier:

```dotenv
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=your-provider-key
LLM_MODEL=gpt-4.1-mini
```

Use a model available to your account. These settings also configure local
portal demo mode. Never commit `.env` or a real key. For a no-auth self-hosted
endpoint, the CLI permits an empty `LLM_API_KEY`; public demo mode deliberately
requires all three settings to be nonblank. Restart the server after changes.

```bash
uv run testexplain analyze /path/to/reviewed-report.json
uv run testexplain analyze /path/to/bundle.zip --fake
```

The core uses a `generate(prompt) -> str` gateway interface. OpenAI-compatible
endpoints are configurable for CLI/server use; direct Anthropic support is also
available. Responses are parsed and schema-validated, with up to three total
generation attempts for invalid structured replies. Supported diagnoses require
nonblank evidence; abstention uses `unknown` with priority 5. Validation enforces
structure, not correctness.

## Portal providers

| Mode | Configuration | Model call? |
| --- | --- | --- |
| Dry run | None | No; placeholder verdicts |
| Demo | Server `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Yes |
| OpenAI | Request key and model; fixed `https://api.openai.com/v1` | Yes |
| Anthropic | Request key and model; Anthropic Messages API | Yes |
| OpenRouter | Request key and model; fixed `https://openrouter.ai/api/v1` | Yes |

Manual portal analysis requires inspection of the current input first. AI also
requires privacy consent; dry run is exempt. Public synthetic sample buttons
use the server demo model, not the selected dry-run mode.

BYOK values are request-scoped and are not stored by the application. The public
API rejects custom `base_url` values to prevent caller-directed server requests.
Use the CLI's environment configuration for a custom or self-hosted endpoint.

## HTTP endpoints

| Method and path | Purpose |
| --- | --- |
| `POST /inspect` | Inspect JSON report text; no gateway or demo quota |
| `POST /inspect-bundle` | Inspect a multipart ZIP; no gateway or demo quota |
| `POST /analyze` | Analyze JSON report text with fake, demo, or BYOK configuration |
| `POST /analyze-bundle` | Analyze a multipart ZIP with the same mode options |
| `GET /samples/{sample_name}` | Download an allowlisted public sample |

`/inspect` takes `{"report":"<native JSON as a string>"}`. `/analyze` adds
mode fields such as `"fake":true`, `"demo":true`, or a named `provider`,
`api_key`, and `model`. Prefer `/docs` for executable schemas and examples.

```bash
curl -X POST http://127.0.0.1:8000/analyze-bundle \
  -F 'bundle=@bundle.zip' \
  -F 'fake=true'
```

JSON request bodies are limited to 10 MiB. ZIP files are limited to 50 MiB,
with separate expansion/path safety limits. Temporary inputs are cleaned up
after requests. See the [artifact guide](collecting-artifacts.md).

The legacy `GET /analyze?report_path=...&fake=true` reads a server-local path
and is disabled unless `TESTEXPLAIN_ENABLE_LOCAL_PATH_API=true`. Leave it
disabled on public deployments.

## Result contract

Analysis returns one object per unexpected failed or timed-out attempt, with
`test_title`, `summary`, `suspected_category`, `severity`, `confidence`,
`evidence`, `next_steps`, `project`, `retry`, and `flaky`.

Priority runs from **1 critical to 5 minor**. Confidence is a model-reported
value between 0 and 1, not a measured probability of correctness. Retries are
attempts, not necessarily independent incidents. No returned failures does
not prove all tests passed: inspect run-level errors and skipped tests too.
