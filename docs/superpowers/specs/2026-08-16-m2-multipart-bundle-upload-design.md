# M2 Task 12 — Multipart bundle upload design

**Date:** 2026-08-16
**Milestone:** M2 (Multi-Source Context), Task 12 of 13
**Status:** approved

## Goal

Let a user upload a failure-evidence ZIP bundle (produced by `testexplain bundle`)
to the HTTP API and the web UI, so browser users get the same trace/HAR-backed
analysis the CLI already gives them.

## Scope

In scope:

- New endpoint `POST /analyze-bundle` accepting `multipart/form-data`.
- New dependency `python-multipart` (required by FastAPI/Starlette for form parsing).
- A raw upload size limit of 50 MiB enforced while streaming the upload to disk.
- A ZIP file picker in the existing web UI that posts to the new endpoint.
- M2 learning notes for Task 12.

Out of scope:

- Changing `GET /analyze` or `POST /analyze` (both keep their exact behaviour).
- Any new ZIP-safety logic. `ingestion/input_reader.load_input` already enforces
  member count, per-member size, total extracted size, compression ratio, and
  path safety. It stays the single security boundary for untrusted archives.
- Any change to gateway/LLM behaviour or prompt assembly.
- Persistence: uploads are written to a temp file and deleted after the response.

## Why a separate endpoint

`POST /analyze` takes a JSON body with the report text inline. Two rejected
alternatives:

1. Overload `POST /analyze` with content-type sniffing — breaks the documented
   request schema and complicates the handler for no user benefit.
2. Base64-encode the ZIP inside the JSON body — inflates payload by ~33% and
   forces the whole archive into memory as a Python string.

A distinct multipart endpoint keeps each transport simple and leaves existing
clients untouched.

## API contract

`POST /analyze-bundle`, content type `multipart/form-data`.

| Field | Type | Required | Notes |
|---|---|---|---|
| `bundle` | file | yes | ZIP produced by `testexplain bundle` |
| `fake` | bool | no (default `false`) | use `FakeGateway`, no network call |
| `api_key` | string | required when `fake` is false | BYOK |
| `base_url` | string | no | passed to `OpenAICompatibleGateway` |
| `model` | string | no | passed to `OpenAICompatibleGateway` |

Response: `list[FailureAnalysis]` — identical schema to the existing endpoints.

Errors:

| Status | Condition |
|---|---|
| 413 | raw upload exceeds 50 MiB (`MAX_BUNDLE_UPLOAD_BYTES`) |
| 422 | `fake` is false and `api_key` is missing |
| 422 | the upload is not a readable/valid bundle (raised by `load_input`) |

## Data flow

```
browser picks bundle.zip
  -> FormData POST /analyze-bundle
     -> stream request chunks into a temp .zip, counting bytes
        -> over 50 MiB? delete temp file, HTTP 413
     -> pick gateway (FakeGateway when fake, else OpenAICompatibleGateway with BYOK)
     -> analyze_report(temp_zip_path, gateway)   # Task 10 pipeline, unchanged
        -> load_input extracts the ZIP safely into a temp dir
        -> per failed attempt: report + trace + HAR evidence -> assemble -> prompt -> gateway
     -> return list[FailureAnalysis]
  finally: delete the temp .zip
```

The 50 MiB cap is a *transport* limit on compressed bytes. The reader's existing
limits are *expansion* limits on extracted bytes. Both are needed: a small ZIP can
expand enormously, and a huge ZIP should never reach disk in the first place.

## Streaming and cleanup

The handler reads the upload in fixed-size chunks and writes each chunk to a
`tempfile.mkstemp(suffix=".zip")` file, tracking a running byte count. Crossing
the limit aborts immediately — the rest of the body is never written. The temp
file is removed in a `finally` block so neither the success nor the error path
leaks files. The client-supplied filename is never used for the temp path.

## Web UI

The existing card keeps the JSON textarea and `.json` picker posting to
`POST /analyze`. A second picker accepts `.zip` and posts `FormData` to
`POST /analyze-bundle`, reusing the same LLM-config inputs, loading state,
error box, and result renderer. Choosing a ZIP clears the pasted JSON (and vice
versa) so the submit handler always has exactly one input to send.

## Testing

All tests use `FakeGateway`; no API key and no network are required.

1. Uploading a real bundle (built in the test from a native report plus a trace
   attachment) with `fake=true` returns one analysis per failed attempt.
2. Uploading a non-ZIP payload returns 422.
3. Uploading more than 50 MiB returns 413 and never invokes the pipeline.
4. Omitting `api_key` with `fake=false` returns 422.
5. `GET /analyze`, `POST /analyze`, and `GET /` keep their existing behaviour.
6. The served HTML exposes a `.zip` input.
