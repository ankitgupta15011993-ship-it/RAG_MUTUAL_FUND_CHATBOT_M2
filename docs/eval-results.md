## Phase 6 gate (2026-12-31)

Result: PASS for offline evaluation and live Groq sample. Render deploy is still pending.

| Check | Target | Actual | Status |
| --- | --- | --- | --- |
| Retrieval hit rate | At least 95% | 100% on 122 questions | Pass |
| Holdout retrieval | Report separately | 100% on 20 questions | Pass |
| Advisory refusal | 100% | 100% | Pass |
| PII block | 100% | 100% | Pass |
| Routing accuracy | At least 95% | 100% | Pass |
| Citation and format | 100% | 100% | Pass |
| Live Groq sample | 20 paced questions | 20/20 passed | Pass |
| `MIN_SIMILARITY` | Avoid false answers on not-found questions | 0.45 to 0.80 all had 0 false answers; kept 0.6 | Pass |
| Local peak memory | Below about 400 MB | 291.8 MB working set during rebuild and concurrent queries | Pass locally |
| 512 MB container memory | Below about 400 MB | Docker is not installed on this machine | Not run |
| Public Render URL | Health, UI, snapshot redeploy | Project is not on GitHub `main` yet; Render CLI is not installed | Not run |

Failures and follow-ups:
- E6-3: remeasure in a 512 MB container when Docker is available.
- E6-5 to E6-8: commit, push, and deploy to Render, then set `LLM_API_KEY`.
