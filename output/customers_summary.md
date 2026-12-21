# DataKit Run Summary — `20261221-172746-2496f6`

- **Generated (UTC):** 2026-12-21T17:27:46+00:00
- **Input File:** `input\customers.json` (JSON, `utf-8-sig`)
- **Input SHA-256:** `cdf28ca3c744b7c9...`
- **Schema:** `customers` v`1.0.0`
- **Mode:** `in_memory` (1 chunk(s))
- **Processing Time:** 103.45 ms

## Core Metrics & SLA Status

| Metric | Value |
| :--- | ---: |
| Total Rows | 250 |
| Passed (Clean) Rows | 225 |
| Failed (Rejected) Rows | 25 |
| Total Rule Violations | 27 |
| Quality Score — Before | 90.00% |
| Quality Score — After (`clean` output) | 100.00% |
| SLA Target / Status | >= 90.0% → **PASS** |
| Row Accounting Invariant (`total == passed + failed`) | PASS |

## Estimated Productivity ROI *(Configurable Baseline — Estimate Only)*

> *Estimated ROI based on configurable manual review baseline (20 s/row). Not measured human timing.*

- Estimated manual effort: **83.33 minutes**
- Measured automated runtime: **0.1035 seconds** (~48,330.3× estimated speedup)

## Error Breakdown by Code

| Error Code | Count |
| :--- | ---: |
| `INVALID_EMAIL` | 6 |
| `NEGATIVE_AMOUNT` | 5 |
| `INVALID_DATE` | 4 |
| `INVALID_ENUM` | 4 |
| `FUTURE_DATE` | 3 |
| `DUPLICATE_ID` | 2 |
| `INVALID_PHONE` | 2 |
| `MISSING_REQUIRED` | 1 |

## Error Breakdown by Column

| Column | Count |
| :--- | ---: |
| `signup_date` | 7 |
| `email` | 6 |
| `credit_limit` | 5 |
| `status` | 4 |
| `customer_id` | 2 |
| `phone` | 2 |
| `full_name` | 1 |

## Sample Exceptions (first 10)

| Row | Index | Record ID | Column | Error Code | Reason | Original Value |
| ---: | ---: | :--- | :--- | :--- | :--- | :--- |
| 6 | 5 | `CUST-0006` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-0` |
| 10 | 9 | `CUST-0010` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-1` |
| 14 | 13 | `CUST-0014` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-2` |
| 18 | 17 | `CUST-0018` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-3` |
| 22 | 21 | `CUST-0022` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-4` |
| 36 | 35 | `CUST-0036` | `credit_limit` | `NEGATIVE_AMOUNT` | 'credit_limit' must be >= 0 (got -100.0) | `-100` |
| 41 | 40 | `CUST-0041` | `credit_limit` | `NEGATIVE_AMOUNT` | 'credit_limit' must be >= 0 (got -200.0) | `-200` |
| 46 | 45 | `CUST-0046` | `credit_limit` | `NEGATIVE_AMOUNT` | 'credit_limit' must be >= 0 (got -300.0) | `-300` |
| 51 | 50 | `CUST-0051` | `credit_limit` | `NEGATIVE_AMOUNT` | 'credit_limit' must be >= 0 (got -400.0) | `-400` |
| 71 | 70 | `CUST-0071` | `signup_date` | `INVALID_DATE` | Unrecognized or impossible calendar date in 'signup_date' | `2026-02-30` |
