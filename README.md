# Mutual Fund FAQ Assistant

Facts-only. No investment advice.

This assistant answers factual questions about 13 HDFC Mutual Fund Direct Growth schemes and about downloading account and capital gains statements. It does not give investment advice, compare funds, or quote returns.

## Setup

Use Python 3.11 or later.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

Copy `.env.example` to `.env`. Set `LLM_API_KEY` to a Groq API key if you want generated answers. Without a key, the app still runs and uses template answers from the snapshot.

A snapshot is already stored in Git. Rebuild it only when you want a fresh ingest:

```bash
python -m app.ingest
python -m app.index
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`. Startup rebuilds the local index if `data/index/` is missing.

Run the offline tests with `pytest`. Run the evaluation suite with `python -m tests.eval`. Live Groq checks stay off unless you request them.

## Supported AMC and schemes

AMC: **HDFC Mutual Fund**. Only Direct Growth plans are covered.

| Scheme | Groww page |
| --- | --- |
| HDFC Mid Cap Fund | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| HDFC Small Cap Fund | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| HDFC Large Cap Fund | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Silver ETF FoF | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| HDFC Multi Cap Fund | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |
| HDFC Pharma and Healthcare Fund | https://groww.in/mutual-funds/hdfc-pharma-and-healthcare-fund-direct-growth |
| HDFC Flexi Cap Fund | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| HDFC Defence Fund | https://groww.in/mutual-funds/hdfc-defence-fund-direct-growth |
| HDFC Innovation Fund | https://groww.in/mutual-funds/hdfc-innovation-fund-direct-growth |
| HDFC NIFTY 50 Index Fund | https://groww.in/mutual-funds/hdfc-nifty-50-index-fund-direct-growth |
| HDFC Gold ETF Fund of Fund | https://groww.in/mutual-funds/hdfc-gold-etf-fund-of-fund-direct-plan-growth |
| HDFC BSE Sensex Index Fund | https://groww.in/mutual-funds/hdfc-bse-sensex-index-fund-direct-growth |
| HDFC ELSS Tax Saver Fund | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |

Statement instructions come from official HDFC Mutual Fund pages listed in `config/sources.yaml` and `data/curated/official.yaml`.

## Architecture overview

Offline ingestion fetches the approved Groww pages, keeps only allowlisted facts, writes a snapshot, and commits it when the content hash changes. The daily GitHub Actions job runs at 10:30 AM IST. Details are in [docs/architecture.md](docs/architecture.md) and [docs/rollback.md](docs/rollback.md).

Online questions go through a PII check, intent classification, and scheme resolution before retrieval. Answers use the active snapshot, stay within three sentences, and carry one allowlisted citation plus a `Last updated from sources` footer. The FastAPI app serves the static UI and is intended to run as one Docker service on Render.

## Known limitations

- Answers reflect the last committed snapshot and can lag the live source pages.
- The footer date does not change on days when ingestion finds no content changes.
- Groww page data is undocumented and can change without notice.
- After the daily Groq quota is used, answers fall back to snapshot templates.
- Statement instructions are curated by hand and need periodic review.
- Rule-based screening can miss unusual phrasing.
- Each question is independent: one scheme, English only, and no follow-up context.

## Disclaimer

Facts-only. No investment advice.
