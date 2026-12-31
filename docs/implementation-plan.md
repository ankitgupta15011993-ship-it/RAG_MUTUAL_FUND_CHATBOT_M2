# Implementation Plan: Mutual Fund FAQ Assistant

This plan breaks the build into the seven phases from [architecture.md](./architecture.md). Requirements come from [problemStatement.md](./problemStatement.md). The architecture document holds the detailed rules; this plan covers the order of work, the outputs of each phase, and how to tell a phase is done.

## Overview

| Phase | Focus | Outcome | Depends on |
| --- | --- | --- | --- |
| 0 | Setup | Runnable project skeleton and source config | None |
| 1 | Ingestion, processed data, chunks, and BGE embeddings | First snapshot in Git and a searchable local index | 0 |
| 2 | Guardrails | Questions are screened, classified, and matched to a scheme | 0 |
| 3 | Retrieval, Groq LLM, and answer validation | A Python function that turns a question into a full response | 1, 2 |
| 4 | FastAPI and Stitch frontend | Working assistant in the browser | 3 |
| 5 | GitHub Actions automation | Daily refresh that commits only real changes | 1 |
| 6 | Evaluation suite and Render deployment | Measured quality and a public deployment | 4, 5 |

```mermaid
flowchart LR
    P0[0. Setup] --> P1[1. Ingestion]
    P0 --> P2[2. Guardrails]
    P1 --> P3[3. Retrieval and LLM]
    P2 --> P3
    P3 --> P4[4. API and frontend]
    P1 --> P5[5. GitHub Actions]
    P4 --> P6[6. Evaluation and deployment]
    P5 --> P6
```

Run the phases in order by default. Phase 2 and Phase 5 can start earlier if useful.

**Working rules for every phase**

- Write tests alongside the code and keep `pytest` passing before moving on.
- Keep automated tests offline. Use fixtures and `FakeLLMClient`, and mark live Groq tests so they run only on request.
- Never commit `.env`, ChromaDB files, the model cache, or raw Groww HTML.

---

## Phase 0: Setup

**Goal:** Create the project foundation and record the approved sources.

### Tasks

- [x] Initialize the Git repository and create the layout from architecture Section 9.
- [x] Create a Python 3.11+ virtual environment.
- [x] Add pinned dependencies:
  - `requirements-ingest.txt`: `httpx`, `beautifulsoup4`, `pydantic`, `pydantic-settings`, `PyYAML`
  - `requirements.txt`: `fastapi`, `uvicorn`, `fastembed`, `chromadb`, `groq`, `rapidfuzz`, `pydantic`, `pydantic-settings`, `PyYAML`
  - `requirements-dev.txt`: both files above plus `pytest`
- [x] Add `.gitignore` covering `.env`, `.venv/`, `data/index/`, `.cache/`, and Python caches.
- [x] Add `.env.example` with every variable from architecture Section 10.
- [x] Implement settings in `app/config.py`, with defaults so ingestion runs without an API key.
- [x] Fill `config/schemes.yaml` with all 13 schemes: ID, display name, Groww URL, aliases, and factsheet type.
- [x] Fill `config/sources.yaml` with the allowlist, factsheet links, educational links, and a verified date for each link.
- [x] Implement the source allowlist check.
- [x] Add a shared sentence counter that ignores decimals and abbreviations such as `Rs.` Phases 1 to 3 all use it.
- [x] Create a Groq API key and store it in the local `.env`.

### Early risk check

- [ ] Run a throwaway GitHub Actions job that fetches one Groww page. If Groww blocks GitHub runners, decide on another way to run ingestion before Phase 5.

### Exit criteria

- `pip install -r requirements-dev.txt` succeeds in a clean environment.
- Tests confirm 13 unique scheme IDs and that every configured URL passes the allowlist.
- Lookalike domains such as `hdfcfund.com.example.org` and unlisted Groww URLs are rejected.

---

## Phase 1: Ingestion, Processed Data, Chunks, and BGE Embeddings

**Goal:** Turn the approved sources into a committed snapshot and a local vector index.

### 1.1 Extract and normalize

- [x] Add `SchemeFacts`, `Chunk`, and `SnapshotMeta` to `app/models.py`.
- [x] Save trimmed fixtures in `tests/fixtures/`, including the ELSS fund, the gold fund (SIP unavailable), and the defence fund (lump sum unavailable).
- [x] Implement `app/ingest/groww.py`: sequential fetching, timeout, retries, `__NEXT_DATA__` parsing, and identity checks.
- [x] Implement `app/ingest/normalize.py` using the field mapping in architecture Section 5.2, including the availability rules.
- [x] Implement the validation rules in Section 5.3.

### 1.2 Build chunks

- [x] Write `data/curated/official.yaml` with entries for account statements, capital gains statements, and consolidated statements. Check each entry against the live page and record `verified_on`.
- [x] Implement `app/ingest/chunks.py` to produce one chunk per fact, with retrieval text and a `fallback_answer`.
- [x] Make sure every `fallback_answer` is at most three sentences and contains no URL.

### 1.3 Publish snapshots

- [x] Implement `app/ingest/snapshot.py` to write `data/processed/schemes.json`, `chunks.json`, `metadata.json`, and `CURRENT`.
- [x] Add the `content_hash` function in `app/ingest/diff.py`, since `SnapshotMeta` requires it. Phase 5 adds the skip logic.
- [x] Wire up `python -m app.ingest` so that any failure exits non-zero before anything is published.
- [ ] Run ingestion and commit the first snapshot.

### 1.4 Embeddings and index

- [x] Implement `app/index/embeddings.py` with one shared FastEmbed instance and the query-only BGE prefix.
- [x] Implement `app/index/store.py`: cosine collection, precomputed vectors, and a `load_or_build()` function that rebuilds a missing or incomplete index.
- [x] Wire up `python -m app.index`.
- [x] Measure memory while building the index and running a few queries, to catch a 512 MB problem early.

On Windows, ChromaDB can keep files locked, which blocks moving a temporary index directory. Close the client first, or build in place and write a completion marker last.

### Exit criteria

- `schemes.json` has 13 records, and a spot check of three schemes matches the live Groww pages.
- No excluded field, such as returns or ratings, appears in the output.
- A simulated fetch or parse failure leaves the previous snapshot active.
- The query prefix is applied exactly once to queries and never to chunks.
- Deleting `data/index/` and calling `load_or_build()` restores the index.
- `python -m app.ingest` runs with only `requirements-ingest.txt` installed.

---

## Phase 2: Guardrails

**Goal:** Decide what kind of question was asked before any retrieval or LLM call.

### Tasks

- [x] Implement `app/pipeline/pii.py` for PAN, Aadhaar, phone, email, account and folio numbers, and OTPs.
- [x] Store the PII test cases in a shared fixture so the browser check in Phase 4 can be tested against the same cases.
- [x] Write `config/intents.yaml` with advisory, performance, and topic patterns, plus the exceptions for phrases like "capital gains statement" and "Total Return Index".
- [x] Implement `app/pipeline/classifier.py` with the priority order advisory, performance, factual, out of scope.
- [x] Implement `app/pipeline/resolver.py`: other AMCs, unsupported HDFC schemes, alias matching, fuzzy matching, and plan checks.
- [x] Write `config/responses.yaml` with templates for every non-answer response type and the UI text.
- [x] Implement `app/pipeline/formatter.py` to attach one citation and the footer, following the response policy in Section 6.8.

### Exit criteria

- Every PII format is caught, and allowed inputs such as "Nifty 50", "₹5000", and "using PAN" pass.
- "Should I invest in this fund?" and "Which fund is better?" are refused, including when mixed with a factual question.
- "How do I download my capital gains statement?" is classified as factual.
- Each alias resolves to the right scheme, and "nifty 50 equal weight" is out of scope.
- Every fixed response has at most three sentences, one allowlisted link, and a footer.

---

## Phase 3: Retrieval, Groq LLM, and Answer Validation

**Goal:** Answer factual questions end to end from Python.

### Corpus and embeddings retrieval must use

Retrieval runs against the active snapshot. Chunks live in `data/snapshots/<snapshot_id>/chunks.json`. The current snapshot is `20261231-0229`, listed in `data/snapshots/CURRENT`.

| Artifact | What it contains |
| --- | --- |
| `data/snapshots/20261231-0229/chunks.json` | 138 chunks. Each scheme has 10 fact chunks. Statement content adds 8 `general` chunks. |
| Scheme topics | `expense_ratio`, `exit_load`, `min_sip`, `min_lumpsum`, `lock_in`, `riskometer`, `benchmark`, `fund_manager`, `aum`, `objective` |
| Statement topics | `account_statement` (2 chunks), `account_statement_whatsapp`, `account_statement_info`, `capital_gains_statement` (2 chunks), `consolidated_statement`, `other_statements` |
| Scheme sources | One `source_id` per scheme, equal to the scheme ID, citing that scheme's Groww page |
| Statement sources | `hdfc-portal-faq` (4 chunks), `hdfc-request-statement` (3 chunks), `hdfc-account-statement` (1 chunk) |
| Embedded text | One complete fact sentence plus keyword synonyms in parentheses, 17 to 62 words |
| Availability facts | Gold FoF has SIP and lump sum chunks that say those purchases are not allowed. Defence has a lump sum chunk that says lump sum is not allowed. |
| `data/index/20261231-0229/` | ChromaDB cosine collection `chunks` with 138 precomputed vectors |
| Embedding model | `BAAI/bge-small-en-v1.5` through FastEmbed, 384 dimensions, L2-normalized |
| Vector metadata | `scheme_id`, `topic`, `source_id` on every indexed chunk |
| Query embedding | `embed_query()` adds `Represent this sentence for searching relevant passages: ` once. Chunks are embedded without that prefix. |

Measured BGE cosine scores on this snapshot:

| Comparison | Typical score |
| --- | --- |
| On-topic question vs the matching scheme chunk | 0.86 to 0.91 |
| Same-scheme neighboring fact | 0.74 to 0.84 |
| Same topic on another scheme, unfiltered | 0.82 to 0.85 |
| No-topic overview such as "Tell me about HDFC Defence Fund" | about 0.84, usually landing on `aum` or `objective` |
| Off-corpus fact that still names a scheme, such as NAV, holdings, tax, or weather | 0.70 to 0.81 |
| Unrelated question with no scheme | about 0.37 to 0.44 |

Scheme wording is nearly identical across the 13 pages, so an unfiltered nearest-neighbor search mixes schemes. Inside one scheme, short aliases such as "TER" or "charges" can rank `aum` above `expense_ratio`. Similarity search alone ranked the right topic first on 8 of 12 checked factual questions. Direct topic lookup is required for those answers. `MIN_SIMILARITY=0.6` is below the 0.70 to 0.81 scores produced when a named scheme is paired with an off-corpus fact.

### 3.1 Retrieval

Use this order. Keyword and metadata lookup select the fact. Embeddings rank and fill after that selection.

1. Detect topics with the keyword map in `config/intents.yaml`. Expand generic "statements" to every statement topic. Treat statement subtypes as their own topics: WhatsApp, PAN-based or folio-based wording, and statement charges map to `account_statement_whatsapp` or `account_statement_info`.
2. Filter the index to the resolved `scheme_id`. Statement questions use `general`.
3. Fetch every chunk for each detected topic by metadata. If a detected scheme topic has no chunk, return `not_found` immediately.
4. For a `general` question, drop scheme-only topics such as `expense_ratio`. "Is there a charge for the account statement?" retrieves `account_statement_info`.
5. Map ambiguous cost and investment wording to both related topics: "charges" or "fees" retrieves `expense_ratio` and `exit_load`; "minimum investment" with neither SIP nor lump sum retrieves `min_sip` and `min_lumpsum`.
6. Embed the question with `embed_query()` and search only the filtered scheme. Rank topic-matched chunks by cosine similarity, then fill up to `TOP_K` with same-scheme neighbors. Similarity is `1 - cosine distance`. Break ties by `chunk_id`.
7. Keep only chunks that share the `source_id` of the top chunk, so the one-citation rule holds. Capital gains and account statement questions therefore keep the portal chunks or the request-page chunks from that top source.
8. If no topic was detected, treat a high BGE score as a ranking signal. Overview wording such as "tell me about" may retrieve `objective`. Questions about NAV, holdings, tax, or other facts absent from the 10 scheme topics return `not_found`. Use `MIN_SIMILARITY` as a backstop for unrelated text, and retune it on this snapshot.

Gold FoF SIP and lump sum questions, and defence lump sum questions, must return the availability chunk for that scheme.

- [x] Implement `app/pipeline/retriever.py`: topic detection, scheme filter, direct topic lookup, similarity search, threshold, and single-source restriction.
- [x] Collect about 20 sample questions now for quick checks. They become the start of the Phase 6 evaluation set.
- [x] Update topic detection and `retrieve()` so the rules above match the 138-chunk snapshot and the live BGE index.
- [x] Add statement mappings for WhatsApp, PAN-based or folio-based statements, and statement charges.
- [x] Stop treating scheme-only topics on `general` questions as missing facts.
- [x] Retrieve both cost chunks for "charges" and both minimums for "minimum investment".
- [x] Keep similarity-only checks on live BGE queries, because current retriever tests use a memory store with fixed scores.
- [x] Recheck `MIN_SIMILARITY` against named-scheme off-corpus questions such as NAV and holdings.

### 3.2 Groq client

- [x] Run a live smoke test first with the exact settings in architecture Section 6.5. Confirm valid JSON and check how many completion tokens are used.
- [x] Define `LLMClient`, `LLMUnavailableError`, and `get_llm_client()` in `app/llm/base.py`.
- [x] Write the prompt in `app/llm/prompts/answer_v1.txt` and keep the full prompt near 600 tokens.
- [x] Implement `FakeLLMClient` with scripted answers and failures.
- [x] Implement `app/llm/quota.py` for the 10 RPM, 100 RPD, 8K TPM, and 200K TPD limits, using an injectable clock for tests.
- [x] Implement `GroqClient` with SDK retries off, `retry-after` handling, and header syncing.

### 3.3 Validation and orchestration

- [x] Implement `app/pipeline/validator.py` with the checks in Section 6.6.
- [x] Implement `app/pipeline/orchestrator.py` to run the full flow, including one validation retry when quota allows and the deterministic fallback.
- [x] Add the in-memory answer cache for single-topic questions.
- [x] Leave the optional LLM classifier for later unless evaluation shows it is needed.

### Exit criteria

- Each of the seven topics in the problem statement returns the correct fact and citation.
- "TER", "charges", gold FoF SIP, and defence lump sum retrieve the matching snapshot chunk when BGE ranks another same-scheme fact first.
- WhatsApp, PAN-based, and statement-charge questions retrieve the matching `general` chunk and citation.
- Retrieval never mixes schemes or sources.
- A named scheme plus NAV, holdings, or another off-corpus fact returns `not_found`.
- PII, advisory, and performance questions make zero LLM calls.
- Exhausted quota, 429, timeout, 5xx, 401, and truncated output each produce a valid fallback response.
- Invented numbers, extra sentences, URLs, and advisory wording are rejected.
- The pipeline works with no API key.
- Live retrieval checks use the active snapshot index as well as the fake-similarity memory store.

---

## Phase 4: FastAPI and Stitch Frontend

**Goal:** Make the assistant usable in a browser.

### 4.1 API

- [x] Create `app/main.py` with startup loading through `load_or_build()` and static file serving.
- [x] Add `GET /api/v1/health`, `GET /api/v1/config`, and `POST /api/v1/ask`.
- [x] Add a custom 422 handler that never echoes input.
- [x] Add per-IP limits of 6 requests per minute and 50 per day on `/ask`, plus a request size cap.
- [x] Add structured logging without question text, and the security headers.

### 4.2 Frontend

- [x] Generate the design in Stitch for desktop and mobile, using architecture Section 8 as the brief.
- [x] Export it into `web/`, compile Tailwind CSS ahead of time, move scripts into `app.js`, and remove sample figures.
- [x] Load the welcome message, example questions, disclaimer, and scheme list from `/config`.
- [x] Implement question submission, loading state, answer rendering, and messages for 422, 429, and 503.
- [x] Add the browser PII check. Include the `pii_blocked` response in `/config` so the browser can show it without sending anything.

### Exit criteria

- API tests cover every response type and error status.
- Logs and error responses contain no question text.
- In a browser, example questions, typed questions, refusals, performance replies, and the PII block all work.
- A blocked PII question produces no network request.
- The disclaimer is visible on desktop and mobile, and the page works with a keyboard.

---

## Phase 5: GitHub Actions Automation

**Goal:** Keep the data fresh without manual work.

### Tasks

- [x] Extend `app/ingest/diff.py` to skip publishing when the hash is unchanged and to produce a change report.
- [x] Add pruning so only the active snapshot and one rollback snapshot remain.
- [x] Create `.github/workflows/ingest.yml` with cron `0 5 * * *`, manual dispatch, `contents: write`, and a concurrency group.
- [x] Commit and push only `data/processed/` and `data/snapshots/`, and write the change report to the job summary.
- [x] Confirm that branch protection allows the workflow to push.
- [x] Write down the rollback steps: pause the workflow, then revert the snapshot commit.

### Exit criteria

- A manual run on GitHub succeeds.
- A second run with unchanged data creates no commit.
- A forced failure fails the job and leaves the repository unchanged.
- After three changed runs in a test, exactly two snapshots remain.

---

## Phase 6: Evaluation Suite and Render Deployment

**Goal:** Confirm the assistant meets the success criteria and put it online.

### 6.1 Evaluation

- [x] Expand `tests/eval/questions.yaml` to about 100 questions covering every scheme, topic, and response type.
- [x] Add an evaluation runner that uses `FakeLLMClient` and reports retrieval accuracy and routing errors.
- [x] Tune `MIN_SIMILARITY` and fix gaps in patterns and aliases.
- [x] Run about 20 live questions against Groq, paced under the per-minute limits.

### 6.2 Deployment

- [x] Write the `Dockerfile` and `.dockerignore`. Cache the model in an earlier layer than the snapshot copy so daily data commits do not download it again.
- [x] Build the index during the Docker build and bind Uvicorn to `$PORT` with one worker.
- [ ] Measure peak memory in a 512 MB container during a startup rebuild and under concurrent requests.
- [x] Add `render.yaml` with the `/api/v1/health` check and auto-deploy on commit.
- [ ] Deploy, set `LLM_API_KEY` in Render, and confirm that per-IP limits see the real client IP.
- [ ] Confirm that a snapshot commit triggers a redeploy and changes the snapshot shown by `/api/v1/health`.

### 6.3 Handover

- [x] Write `README.md` with setup instructions, the AMC and 13 schemes, an architecture overview, known limitations, and the disclaimer "Facts-only. No investment advice."

### Exit criteria

| Criterion | Target |
| --- | --- |
| Retrieval accuracy | At least 95% |
| Facts-only responses | No advisory or return content |
| Citations | 100% have one allowlisted link and a date |
| Advisory refusal | 100% of advisory test questions |
| Interface | Welcome message, three examples, and disclaimer on desktop and mobile |
| Memory | Below about 400 MB peak, or a larger instance chosen |
| Deployment | Public URL passes the Phase 4 browser checks |

---

## Requirements Coverage

| Requirement | Built in | Verified in |
| --- | --- | --- |
| Corpus of 13 HDFC schemes | 0, 1 | 1 |
| Factual answers on the listed topics | 1, 3 | 3, 6 |
| Three sentences, one citation, footer | 2, 3 | 4, 6 |
| Refusal of advisory queries | 2 | 2, 6 |
| Factsheet link for performance queries | 2 | 2, 6 |
| No personal data collected | 2, 4 | 4 |
| Minimal UI with disclaimer | 4 | 4, 6 |
| README and disclaimer | 6 | 6 |

---

## Risks

| Risk | When checked | Response |
| --- | --- | --- |
| Groww blocks GitHub Actions | Phase 0 | Run ingestion from another environment and commit the result |
| Groww changes its page data | Every run | Ingestion fails safely; update the parser and fixtures |
| 700 tokens cut off answers | Phase 3 | Shorten the prompt or raise the limit |
| Daily Groq quota runs out | Phase 3 | Serve fallback answers and rely on the cache |
| Memory exceeds 512 MB | Phases 1 and 6 | Reduce batch size or move to a larger instance |
| Guardrail rules miss phrasing | Phases 2 and 6 | Extend patterns; consider the optional LLM classifier |
