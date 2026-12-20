# Local detection summaries

This is an optional application integration. Run its contract checks separately with `python3 scripts/evaluate.py --track integration --output data/evaluation/integration-001`. The [core CCTV evaluation](evaluation-tracks.md) covers camera and recording behavior independently.

The Events page can summarize the category totals for its currently loaded, filtered records in English and Hindi. Exact category counts stay visible next to the generated text. Records can include repeated detections of the same person or vehicle. A truncated event list produces totals for loaded records only.

The feature works with count-based bilingual text by default. Set `EDGE_LOCAL_SUMMARY=true` in the web server's environment to enable optional llama-server inference. The endpoint is fixed at `http://127.0.0.1:18088/v1/chat/completions`. The web process and llama-server must share a network namespace for that loopback address to work. In a Docker deployment, a model server running only on the host's loopback address is unreachable from the default web container. Keep the default count-based behavior until the deployment has a verified private local connection.

The model receives a fixed instruction and a JSON object containing only seven category totals. It receives no frames, clips, camera names, event descriptions, timestamps, identities or user-supplied text. Unknown detector labels are counted as `other`. The UI makes a request only when the user presses the summary button. It renders exact totals in both languages and optionally highlights the two most common nonzero categories.

The model returns category keys in JSON at temperature zero with a 48-token cap and thinking disabled. The app checks the ranking, rejects repeats and unknown labels, and renders English and Hindi from the original counts. This avoids mistranslated numbers observed in a free-text trial. Total counts and labels are computed locally without inference. Leave the model disabled on low-spec sites where the basic summary is sufficient.

## API contract

Send an authenticated same-origin `POST /api/event-summary` with `Content-Type: application/json` and an `Origin` header equal to the console's origin.

```json
{"counts":{"person":3,"car":2,"motorcycle":1,"bicycle":0,"bus":0,"truck":0,"other":0}}
```

All seven keys are required. Extra keys or body fields are rejected. Every value must be a nonnegative integer no greater than 100000, and their sum must not exceed 100000. The request body is limited to 1024 bytes.

A successful response includes `counts`, `text`, `source` and `estimated`. `source` is either `local-model` or `deterministic`. Both paths return `estimated: false` because the text uses validated source counts. A fallback also reports a reason such as `disabled`, `empty`, `busy` or `unavailable`.

The route returns 401 without authentication, 403 for a missing or different Origin, 415 for a non-JSON content type, and 400 for an invalid body. Responses carry `Cache-Control: private, no-store`. Model errors return the useful count-based summary with HTTP 200.

The inference timeout is 12 seconds, redirects fail, and the upstream response is limited to 8192 bytes. Each web process permits one inference at a time, spaces new attempts by at least 10 seconds, and keeps up to 32 results for 60 seconds to suppress repeated calls. Both successful and failed inference results are cached. The page keeps up to 32 results in memory for its lifetime. Nothing is written to browser storage or disk by this feature.

## Verification

Four unit tests cover strict count validation, category aggregation and model request contents, deterministic bilingual totals, and incomplete or malformed model output. Run `npm test`, `npm run typecheck` and `npm run lint` under `apps/web`. On a production build, an authenticated synthetic request reached the local Qwen3.5 4B server. The app returned six detections, three person and three vehicle events. The highlights were person (3) and car (2) in both languages. The data came from a fixture. No real event or camera image was sent.
