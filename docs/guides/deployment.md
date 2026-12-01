# Render deployment and troubleshooting

[Back to README](../../README.md)

## Current hosted status

On **2026-12-01**, the live portal, public sample download, report inspection,
and fake analysis were reachable. Inspection and fake analysis returned HTTP
200; real demo analysis returned HTTP 500 for both a report-only sample and a
trace/HAR bundle. The latest deployment was recorded as successful by Render,
but that does **not** establish a working model integration.

The exact cause remains unconfirmed. The public response is only `Internal
Server Error`; authenticated Render runtime logs are needed to find the
traceback. Do not treat dry-run success as a fix for real AI analysis.

## Deploy

1. Connect the repository to Render and create a web service using
   [`render.yaml`](../../render.yaml).
2. Set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` in the service environment.
   Use an endpoint and model available to the provider account. Never commit
   the key or include it in logs or screenshots.
3. Apply a provider-side spending cap before enabling server-funded demo mode.
4. Set `TRUSTED_PROXY_IPS` to the immediate ingress addresses observed for this
   service, comma-separated. Only those peers may supply the forwarded client
   address used by the demo quota. Without this setting, clients can share the
   direct proxy's quota bucket; arbitrary forwarding headers are not trusted.
5. Deploy, then test inspection, fake analysis, and a deliberate real model
   request separately using public synthetic data.

The Blueprint installs the hash-locked Python requirements and runs Uvicorn.
It uses a free web service, which can sleep when idle and take time to wake.
The hosted portal is a feedback demo, not a production-hardened service.

## Quota and privacy boundaries

Server-funded demo mode is limited to **10 requests per client per hour** in
one process. State resets on restart and is not shared across workers. This
is not authentication, durable rate limiting, or billing protection. Add
authentication and shared quota storage before production use.

Inspection does not construct a model gateway or consume demo quota, but it
still uploads data to the server. Synthetic sample-analysis buttons call the
server's model; they do not inherit the manual form's selected dry-run mode.
Never use private reports to debug hosting without a separate privacy review.

## Diagnose failures

| Symptom | Next check |
| --- | --- |
| Slow first load or unavailable service | Render instance state, startup/build logs, and cold-start behavior |
| `422` demo not configured | All three `LLM_*` variables are nonblank in the running service |
| `429` demo limit | Wait for the quota window; use a supported BYOK provider if appropriate |
| `413` upload rejected | 10 MiB JSON body / 50 MiB ZIP file transport limits |
| Inspection/fake succeeds but real analysis is `500` | Runtime traceback around the request; identify whether gateway construction, provider call, or response validation failed |

Missing credentials, an unavailable endpoint, rejected authentication, a model
identifier, or invalid model output are possible failure classes—not confirmed
explanations of the current incident. Inspect the traceback before changing
configuration. Remove tokens, request content, and private URLs before sharing
diagnostics. Never publish full environment dumps or provider exception bodies.
