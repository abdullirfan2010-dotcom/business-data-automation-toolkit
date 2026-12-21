# DataKit Run Summary — `20261221-163557-7e8e41`

- **Generated (UTC):** 2026-12-21T16:35:57+00:00
- **Input File:** `input\customers.json` (JSON, `utf-8-sig`)
- **Schema:** `customers`
- **Processing Time:** 76.65 ms

## Core Metrics

| Metric | Value |
| :--- | ---: |
| Total Rows | 250 |
| Passed (Clean) Rows | 225 |
| Failed (Rejected) Rows | 25 |
| Total Rule Violations | 27 |
| Quality Score — Before | 90.00% |
| Quality Score — After (`clean` output) | 100.00% |
| Row Accounting Invariant (`total == passed + failed`) | PASS |

## Productivity Impact (Before vs. After)

- Assumed manual review rate: 20 s/row
- Estimated manual effort: **83.33 minutes**
- Automated runtime: **0.0766 seconds** (~65,234.8x faster)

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

| Row | Record ID | Column | Error Code | Reason | Original Value |
| ---: | :--- | :--- | :--- | :--- | :--- |
| 6 | `CUST-0006` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-0` |
| 10 | `CUST-0010` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-1` |
| 14 | `CUST-0014` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-2` |
| 18 | `CUST-0018` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-3` |
| 22 | `CUST-0022` | `email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `broken-email-4` |
| 36 | `CUST-0036` | `credit_limit` | `NEGATIVE_AMOUNT` | 'credit_limit' must be >= 0 (got -100.0) | `-100` |
| 41 | `CUST-0041` | `credit_limit` | `NEGATIVE_AMOUNT` | 'credit_limit' must be >= 0 (got -200.0) | `-200` |
| 46 | `CUST-0046` | `credit_limit` | `NEGATIVE_AMOUNT` | 'credit_limit' must be >= 0 (got -300.0) | `-300` |
| 51 | `CUST-0051` | `credit_limit` | `NEGATIVE_AMOUNT` | 'credit_limit' must be >= 0 (got -400.0) | `-400` |
| 71 | `CUST-0071` | `signup_date` | `INVALID_DATE` | Unrecognized or impossible calendar date in 'signup_date' | `2026-02-30` |
