# Deployment Plan: Mutual Fund FAQ Assistant

This plan puts the assistant on Render as one Docker web service. Design details are in [architecture.md](./architecture.md). Remaining Phase 6 checks are in [implementation-plan.md](./implementation-plan.md). Rollback steps are in [rollback.md](./rollback.md).

Facts-only. No investment advice.

## Current status

| Item | State |
| --- | --- |
| FastAPI app, UI, health check | Ready locally |
| Active snapshot | `20261231-2009` |
| `Dockerfile`, `.dockerignore`, `render.yaml` | Written |
| Offline evaluation and live Groq sample | Passed |
| Local peak memory | 291.8 MB during rebuild and concurrent queries |
| 512 MB container memory check | Not run; Docker was not available |
| GitHub `main` | Still the Phase 0 foundation; the working app is uncommitted |
| Render service | Not created |

The public URL cannot go live until the project is committed, pushed, and connected to Render.

## Target

| Setting | Value |
| --- | --- |
| Host | Render web service |
| Runtime | Docker, `./Dockerfile` |
| Blueprint | `render.yaml` |
| Service name | `hdfc-mutual-fund-faq` |
| Plan | Free, 512 MB RAM, unless the memory check requires a larger instance |
| Instances | 1, because quota counters and rate limits are in memory |
| Health check | `GET /api/v1/health` |
| Auto-deploy | On every commit to `main` |
| Process | Uvicorn, one worker, bind `0.0.0.0:$PORT` |
| Secret | `LLM_API_KEY` set in the Render dashboard |

The running service never contacts Groww. It serves the committed snapshot and rebuilds the index at startup if the prebuilt index is missing.

## What the image contains

The Docker build:

1. Installs `requirements.txt`.
2. Copies `app/`, `config/`, and `web/`.
3. Downloads `BAAI/bge-small-en-v1.5` into `/app/.cache/fastembed`.
4. Copies `data/snapshots/` and `data/processed/`.
5. Runs `python -m app.index`.

`.dockerignore` keeps `.env`, tests, docs, the local index, and the model cache out of the build context. The model is cached before the snapshot copy so a daily data commit does not download it again.

## Prerequisites

- GitHub repository: `https://github.com/ankitgupta15011993-ship-it/hdfc-rag-m2`
- Render account with permission to create a Docker web service
- Groq API key for `LLM_API_KEY`
- Default branch `main` able to accept pushes from the ingest workflow
- Optional: Docker, to measure memory in a 512 MB container before choosing the Render plan

Do not commit `.env`, `data/index/`, or `.cache/`.

## Step 1: Finish local release checks

Run these before the first push:

```bash
pytest
python -m tests.eval
```

Confirm:

- Tests pass.
- Evaluation retrieval and routing stay at or above the Phase 6 targets.
- `data/snapshots/CURRENT` names the snapshot that should go live.
- `README.md` still has setup, the 13 schemes, limitations, and the disclaimer.

If Docker is available, also:

```bash
docker build -t hdfc-rag-m2 .
docker run --rm -p 8000:8000 -e PORT=8000 -e LLM_API_KEY= hdfc-rag-m2
```

Then check `http://127.0.0.1:8000/api/v1/health`. For the memory gate, run the same image with a 512 MB limit, rebuild the index at startup, send concurrent `/api/v1/ask` requests, and record peak memory. Stay below about 400 MB. If it does not fit, set the Render plan above Free.

## Step 2: Commit and push

Commit the working application, snapshot, workflow, and deployment files. Do not commit secrets or generated index files.

Push to `origin/main`. Render and the ingest workflow both use this branch.

After the push:

- Confirm `.github/workflows/ingest.yml` is on `main`.
- Confirm branch protection, if later enabled, still allows the workflow token to push snapshot commits.
- Dispatch **Ingest mutual fund snapshots** once, then dispatch it again and confirm an unchanged run creates no commit.

## Step 3: Create the Render service

Preferred path: create a Blueprint from `render.yaml`.

Manual path, if the Blueprint is not used:

1. New **Web Service**.
2. Connect `ankitgupta15011993-ship-it/hdfc-rag-m2`.
3. Runtime: Docker.
4. Dockerfile path: `./Dockerfile`.
5. Health check path: `/api/v1/health`.
6. Auto-deploy: on commit. Do not use “after CI checks pass”, because snapshot commits pushed with the workflow token do not trigger other workflows.
7. Instance count: 1.

Set these environment variables:

| Variable | Value |
| --- | --- |
| `LLM_API_KEY` | Groq key, secret, not synced from Git |
| `LLM_PROVIDER` | `groq` |
| `LLM_MODEL` | `openai/gpt-oss-120b` |
| `FASTEMBED_CACHE_PATH` | `/app/.cache/fastembed` |
| `EMBEDDING_THREADS` | `1` |
| `EMBEDDING_BATCH_SIZE` | `16` |

Render supplies `PORT`. Leave the other `.env.example` values at their defaults unless a later tuning pass changes them.

The first deploy builds the image, caches the model, builds the index, and waits for `/api/v1/health` to return 200. If the health check fails, Render keeps the previous version serving.

## Step 4: Verify the public URL

Record the Render URL and the snapshot ID from health.

| Check | Pass condition |
| --- | --- |
| `GET /api/v1/health` | 200, `status=ok`, `snapshot_id` matches `data/snapshots/CURRENT` |
| `GET /api/v1/config` | Welcome text, three examples, disclaimer, 13 schemes |
| Home page, desktop and about 375 px | Disclaimer, welcome message, and examples visible |
| Example questions | Answer, one working source link, and footer |
| Typed factual question | Correct fact and citation |
| Advisory question | Refusal |
| Performance question | Factsheet reply |
| Fake PII in the browser | Warning, input cleared, no `/ask` request |
| Missing scheme | Clarification |
| `/api/v1/health` during load | Not rate limited |

Also confirm per-IP limits see the real client IP from Render’s `X-Forwarded-For` header. Two clients should not share one 6-per-minute / 50-per-day budget.

Free instances sleep when idle. The first request after sleep can be slow, and in-memory rate-limit and quota counters reset.

## Step 5: Verify snapshot deploys

The daily ingest job runs at 10:30 AM IST (`0 5 * * *`).

1. Note the snapshot ID on `/api/v1/health`.
2. After a snapshot commit lands on `main`, wait for the Render redeploy.
3. Confirm health shows the new snapshot ID.
4. Ask one factual question and confirm the footer date still matches the snapshot.

If a snapshot is wrong, pause the ingest workflow, revert the snapshot commit, and confirm health returns to the previous ID. See [rollback.md](./rollback.md).

## Operations

| Event | Action |
| --- | --- |
| Deploy fails health check | Leave the previous Render version in place; inspect build logs |
| Index missing at startup | Startup rebuilds it; health stays 503 until the rebuild succeeds |
| Groq quota exhausted | App serves template answers from the snapshot |
| Memory above about 400 MB | Move off the Free plan |
| Bad snapshot | Pause ingest, revert the snapshot commit, then redeploy |
| Need a code fix | Push to `main`; Render rebuilds the image |

Do not scale above one instance unless quota and rate-limit state move out of process memory.

## Exit criteria

Deployment is complete when all of these are true:

- The public `/api/v1/health` returns the expected snapshot.
- The public UI passes the Phase 4 browser checks.
- Per-IP limits apply to the real client IP.
- A snapshot commit triggers a redeploy and changes the snapshot ID on health.
- Peak memory is below about 400 MB in a 512 MB container, or a larger Render instance is chosen.
- `LLM_API_KEY` is set in Render and is absent from Git and the image.

## Out of scope for this deploy

- Changing retrieval, prompts, or the evaluation set
- Adding a second Render instance
- Serving ingestion or the Groww fetch from the web process
