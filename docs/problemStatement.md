# Problem Statement: Mutual Fund FAQ Assistant (Facts-Only Q&A)

> Source: [`ProblemStatement.txt`](ProblemStatement.txt), plus the clarification that data from Groww can be used.
>
> Sections 1 to 11 describe the requirements from the problem statement. Sections 12 and 13 add suggested implementation guidance and open questions to support later design work.

## 1. Overview

This project builds a facts-only FAQ assistant for mutual fund schemes, using Groww as the reference product context and as a data source. The assistant answers objective, verifiable questions about mutual funds by retrieving information from the approved Groww scheme pages and from official public sources, such as Asset Management Company (AMC) websites, the Association of Mutual Funds in India (AMFI), and the Securities and Exchange Board of India (SEBI).

The assistant must strictly avoid investment advice, opinions, and recommendations. Every response must carry a single, clear source link and follow defined constraints for clarity, accuracy, and compliance.

The guiding principle is **accuracy over intelligence**. Users should receive only verified, source-backed financial information, free of advisory bias and speculation.

## 2. Objective

Design and implement a lightweight Retrieval-Augmented Generation (RAG) assistant that:

- Answers factual queries about mutual fund schemes.
- Draws on a curated corpus built from the approved sources.
- Provides concise, source-backed responses.

RAG suits this problem because the assistant first retrieves relevant passages from a controlled set of documents and then generates an answer from those passages. This keeps answers tied to known sources and makes each answer traceable to a citation.

## 3. Target Users

| User group | Need |
| --- | --- |
| Retail investors comparing mutual fund schemes | Quick access to factual scheme details such as costs, minimum investment, and risk level. The investor makes the comparison; the assistant supplies facts. |
| Customer support and content teams | Consistent, citable answers to repetitive mutual fund questions. |

## 4. Corpus Definition

The brief asks for one AMC and lists thirteen Groww scheme pages to use for the data. All thirteen belong to **HDFC Mutual Fund** and refer to the **Direct plan, Growth option**.

| # | Scheme (as named in the URL) | Category | Groww URL |
| --- | --- | --- | --- |
| 1 | HDFC Mid Cap Fund | Equity: Mid Cap | <https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth> |
| 2 | HDFC Small Cap Fund | Equity: Small Cap | <https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth> |
| 3 | HDFC Large Cap Fund | Equity: Large Cap | <https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth> |
| 4 | HDFC Silver ETF FoF | Fund of Funds: Silver | <https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth> |
| 5 | HDFC Multi Cap Fund | Equity: Multi Cap | <https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth> |
| 6 | HDFC Pharma and Healthcare Fund | Equity: Sectoral | <https://groww.in/mutual-funds/hdfc-pharma-and-healthcare-fund-direct-growth> |
| 7 | HDFC Equity Fund (now HDFC Flexi Cap Fund) | Equity: Flexi Cap | <https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth> |
| 8 | HDFC Defence Fund | Equity: Thematic | <https://groww.in/mutual-funds/hdfc-defence-fund-direct-growth> |
| 9 | HDFC Innovation Fund | Equity: Thematic | <https://groww.in/mutual-funds/hdfc-innovation-fund-direct-growth> |
| 10 | HDFC Nifty 50 Index Fund | Index Fund | <https://groww.in/mutual-funds/hdfc-nifty-50-index-fund-direct-growth> |
| 11 | HDFC Gold ETF Fund of Fund | Fund of Funds: Gold | <https://groww.in/mutual-funds/hdfc-gold-etf-fund-of-fund-direct-plan-growth> |
| 12 | HDFC BSE Sensex Index Fund | Index Fund | <https://groww.in/mutual-funds/hdfc-bse-sensex-index-fund-direct-growth> |
| 13 | HDFC ELSS Tax Saver Fund | Equity: ELSS (Tax Saver) | <https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth> |

Scheme names and categories are inferred from the URLs for orientation. Confirm them against the source pages when building the corpus. The brief mentions large-cap, flexi-cap, and ELSS as example categories.

**Approved use of Groww:** Data from these Groww pages can be used in the corpus. This is an agreed exception to the original brief's restriction on aggregator websites.

## 5. Functional Requirements

### 5.1 Supported queries

The assistant must answer facts-only queries on topics such as the following. This list is illustrative.

| Topic | Meaning | Example question |
| --- | --- | --- |
| Expense ratio | Annual fee charged by the scheme, as a percentage of assets | "What is the expense ratio of HDFC Mid Cap Fund?" |
| Exit load | Charge applied when units are redeemed within a specified period | "What is the exit load on HDFC Small Cap Fund?" |
| Minimum SIP amount | Smallest amount accepted for a Systematic Investment Plan | "What is the minimum SIP for HDFC Large Cap Fund?" |
| ELSS lock-in period | Mandatory holding period for Equity Linked Savings Schemes | "What is the lock-in period for HDFC ELSS Tax Saver Fund?" |
| Riskometer | SEBI-mandated label showing a scheme's risk level | "What is the riskometer level of HDFC Defence Fund?" |
| Benchmark index | Market index used as the reference for a scheme | "Which index is the benchmark for HDFC Multi Cap Fund?" |
| Statements and capital gains reports | Steps to download account statements or capital gains reports | "How do I download my capital gains statement?" |

### 5.2 Response format

Every response must:

1. Contain at most **3 sentences**.
2. Include **exactly one** citation link.
3. End with the footer `Last updated from sources: <date>`.

Template:

```text
<Factual answer in up to three sentences.>

Source: <single citation link>
Last updated from sources: <date>
```

## 6. Refusal Handling

The assistant must refuse non-factual or advisory queries, for example:

- "Should I invest in this fund?"
- "Which fund is better?"

A refusal response should:

- Be polite and clearly worded.
- Reinforce that the assistant provides facts only.
- Provide one relevant educational link, such as an AMFI or SEBI resource.

Example refusal:

```text
I can only share factual information about mutual fund schemes and can't offer investment advice. You can ask me about details such as a scheme's expense ratio, exit load, or minimum SIP. The link below explains mutual fund basics.

Source: <AMFI or SEBI educational link>
Last updated from sources: <date>
```

## 7. User Interface

The solution should include a simple, minimal interface with:

- A welcome message.
- Three example questions.
- A visible disclaimer: **"Facts-only. No investment advice."**

## 8. Constraints

### 8.1 Data and sources

- Use the approved Groww scheme pages listed in Section 4 for scheme data.
- Use official public sources (AMC, AMFI, and SEBI) for any other content.
- Do not use third-party blogs or other aggregator websites.

### 8.2 Privacy and security

The system must not collect, store, or process:

- PAN or Aadhaar numbers
- Account numbers
- One-time passwords (OTPs)
- Email addresses or phone numbers

### 8.3 Content restrictions

- No investment advice or recommendations.
- No performance comparisons or return calculations.
- For performance-related queries, provide a link to the official factsheet only.

### 8.4 Transparency

- Responses must be short, factual, and verifiable.
- Every answer must include a source link and a last updated date.

## 9. Query Handling Summary

| Query type | Example | Required behavior | Link to include |
| --- | --- | --- | --- |
| Factual | "What is the exit load on HDFC Small Cap Fund?" | Answer from the corpus | One source link |
| Advisory or opinion-based | "Which fund is better?" | Politely refuse and restate the facts-only limit | AMFI or SEBI educational resource |
| Performance-related | "What returns has HDFC Mid Cap Fund given?" | Give no returns, calculations, or comparisons | Official factsheet only |
| Contains personal data | A question that includes a PAN or phone number | Do not collect, store, or process the data | Not specified |

## 10. Expected Deliverables

1. **README document** covering:
   - Setup instructions
   - Selected AMC and schemes
   - Architecture overview (RAG approach)
   - Known limitations
2. **Disclaimer snippet:** "Facts-only. No investment advice."

A working assistant with the interface described in Section 7 is implied by the scope of work.

## 11. Success Criteria

| Criterion | How it can be checked |
| --- | --- |
| Accurate retrieval of factual mutual fund information | Answers to a test set of questions match the cited source. |
| Strict adherence to facts-only responses | Responses contain no advice, opinions, returns, or comparisons. |
| Consistent inclusion of valid source citations | Every response has exactly one working link and a last updated date. |
| Proper refusal of advisory queries | Advisory test questions get a polite refusal with an educational link. |
| Clean, minimal, and user-friendly interface | The welcome message, three example questions, and disclaimer are visible. |

## 12. Suggested Implementation Guidance

These are recommendations derived from the requirements. The brief does not prescribe a technology stack.

### 12.1 Ingestion

- Collect scheme facts from the thirteen Groww pages and cite the matching Groww page in scheme-specific answers.
- Fill gaps, such as the steps to download statements or capital gains reports, from official sources like AMC investor-service pages, the Scheme Information Document (SID), or the Key Information Memorandum (KIM).
- Store an official factsheet link from the AMC website for each scheme, since performance-related queries still require one.
- Record the scheme, source URL, and retrieval or document date for every chunk, so each answer can cite its source and date.
- Keep performance, returns, ratings, and similar-fund comparison data from the Groww pages out of the index.
- Use values for the Direct plan, since expense ratios differ between Direct and Regular plans.

### 12.2 Query pipeline

1. **Screen for personal data** before logging, retrieval, or any external model call.
2. **Classify the query** as factual, advisory, performance-related, or out of scope.
3. **Identify the scheme** and filter retrieval to it, because scheme pages use very similar wording.
4. **Retrieve** the most relevant passages and restrict the answer to a single source document.
5. **Generate** an answer grounded only in the retrieved passages.
6. **Validate** the sentence limit, the single citation, the footer, and the absence of advisory language before replying.

### 12.3 Edge cases to plan for

- The question names no scheme, or the name is ambiguous (for example, "HDFC index fund").
- The scheme is outside the thirteen in scope, including schemes from other AMCs.
- The corpus does not contain the answer.
- One question covers several schemes or facts that live in different documents, which conflicts with the single-citation rule.
- A question mixes a factual request with a request for advice.
- Users refer to a scheme by an old or informal name, such as "HDFC Equity Fund" for HDFC Flexi Cap Fund.
- Instructions for downloading statements run longer than three sentences.

## 13. Open Questions

1. **Format of non-factual responses.** Do the three-sentence limit, single citation, and footer also apply to refusals, performance replies, and fallback messages? The wording "each response" suggests they do.
2. **Meaning of the footer date.** Is `<date>` the date the data was fetched or the date of the source document?
3. **Data freshness.** How often should changing values such as expense ratio and riskometer be refreshed?
4. **Out-of-scope and unanswerable queries.** What should the assistant say, and which link should it cite?
5. **Technology and deployment.** The brief leaves the language, model provider, vector store, and hosting open.
