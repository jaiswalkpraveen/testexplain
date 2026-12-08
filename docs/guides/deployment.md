# Render deployment and troubleshooting

[Back to README](../../README.md)

## Current hosted status

**2026-12-08 update:** after the service owner updated the key and redeployed,
eight public-synthetic AI requests succeeded in a deliberate verification run.
Report-only JSON/ZIP, trace, trace/HAR, missing-artifact handling, and a full JSON
browser download were exercised. The next request hit the documented HTTP 429
demo quota; the hosted ZIP browser download remains pending. The exact model
identifier was not independently verified. See the
[verification record](../milestones/status.md) for scope and limitations.

### Historical incident: 2026-12-01

On **2026-12-01**, the live portal, public sample download, report inspection,
and fake analysis were reachable. Inspection and fake analysis returned HTTP
200; real demo analysis returned HTTP 500 for both a report-only sample and a
trace/HAR bundle. The latest deployment was recorded as successful by Render,
but that does **not** establish a working model integration.

Authenticated runtime logs confirmed that the configured model was rejected
by the provider with `403 model_not_allowed`: the server token does not have
access to that model. A minimal request to the alternative model listed for
the token also returned an upstream gateway error. No working model route had
been verified for that token at the time. Changing an HTTP status did not
restore AI service; the later credential update and successful calls are
recorded separately above.

The API now translates provider SDK failures into safe JSON errors: `502` for
authentication, permission, quota, connection, and other upstream failures;
`504` for timeouts. Responses omit raw provider details and credentials. This
behavior was deployed in `c3b74da`. Do not treat inspection or
dry-run success as proof that real AI analysis is working.

## Deploy

1. Connect the repository to Render and create a web service using
   [`render.yaml`](../../render.yaml).
2. Set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` in the service environment.
   Use an endpoint and model available to the provider account. Never commit
   the key or include it in logs or screenshots.
   The Blueprint deliberately has no model default: verify a minimal completion
   with that exact endpoint/key/model combination before enabling demo analysis.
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
| `502` provider permission error | Ensure the token is authorized for the exact configured model; a model listing alone does not prove completion requests work |
| `502` provider unavailable/unreachable | Provider service health, endpoint connectivity, and upstream routing |
| `504` provider timed out | Provider latency and availability; try later |
| Inspection/fake succeeds but real analysis is `500` | Runtime traceback around the request; identify whether gateway construction, provider call, or response validation failed |

Other failures can include missing configuration or invalid model output.
Inspect the traceback before changing configuration. Remove tokens, request content, and private URLs before sharing
diagnostics. Never publish full environment dumps or provider exception bodies.
