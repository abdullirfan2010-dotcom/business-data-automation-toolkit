# DataKit Run Summary — `20261221-172739-08f48c`

- **Generated (UTC):** 2026-12-21T17:27:40+00:00
- **Input File:** `input\orders.csv` (CSV, `utf-8-sig`)
- **Input SHA-256:** `dafa6abae6f11814...`
- **Schema:** `orders` v`1.0.0`
- **Mode:** `in_memory` (1 chunk(s))
- **Processing Time:** 394.14 ms

## Core Metrics & SLA Status

| Metric | Value |
| :--- | ---: |
| Total Rows | 1,000 |
| Passed (Clean) Rows | 920 |
| Failed (Rejected) Rows | 80 |
| Total Rule Violations | 88 |
| Quality Score — Before | 92.00% |
| Quality Score — After (`clean` output) | 100.00% |
| SLA Target / Status | >= 90.0% → **PASS** |
| Row Accounting Invariant (`total == passed + failed`) | PASS |

## Estimated Productivity ROI *(Configurable Baseline — Estimate Only)*

> *Estimated ROI based on configurable manual review baseline (20 s/row). Not measured human timing.*

- Estimated manual effort: **333.33 minutes**
- Measured automated runtime: **0.3941 seconds** (~50,743.4× estimated speedup)

## Error Breakdown by Code

| Error Code | Count |
| :--- | ---: |
| `INVALID_EMAIL` | 13 |
| `MISSING_REQUIRED` | 11 |
| `INVALID_DATE` | 11 |
| `NEGATIVE_AMOUNT` | 11 |
| `INVALID_ENUM` | 11 |
| `FUTURE_DATE` | 9 |
| `DUPLICATE_ID` | 7 |
| `INVALID_TYPE` | 6 |
| `AMOUNT_MISMATCH` | 6 |
| `INVALID_RANGE` | 3 |

## Error Breakdown by Column

| Column | Count |
| :--- | ---: |
| `order_date` | 20 |
| `customer_email` | 17 |
| `amount` | 14 |
| `order_id` | 10 |
| `quantity` | 7 |
| `status` | 6 |
| `unit_price` | 5 |
| `currency` | 5 |
| `customer_name` | 4 |

## Sample Exceptions (first 10)

| Row | Index | Record ID | Column | Error Code | Reason | Original Value |
| ---: | ---: | :--- | :--- | :--- | :--- | :--- |
| 12 | 10 | `ORD-00011` | `customer_email` | `MISSING_REQUIRED` | Required field 'customer_email' is missing or blank | `` |
| 19 | 17 | `ORD-00018` | `customer_name` | `MISSING_REQUIRED` | Required field 'customer_name' is missing or blank | `   ` |
| 26 | 24 | `<row:26>` | `order_id` | `MISSING_REQUIRED` | Required field 'order_id' is missing or blank | `` |
| 33 | 31 | `ORD-00032` | `customer_email` | `MISSING_REQUIRED` | Required field 'customer_email' is missing or blank | `` |
| 40 | 38 | `ORD-00039` | `customer_name` | `MISSING_REQUIRED` | Required field 'customer_name' is missing or blank | `   ` |
| 47 | 45 | `<row:47>` | `order_id` | `MISSING_REQUIRED` | Required field 'order_id' is missing or blank | `` |
| 54 | 52 | `ORD-00053` | `customer_email` | `MISSING_REQUIRED` | Required field 'customer_email' is missing or blank | `` |
| 61 | 59 | `ORD-00060` | `customer_name` | `MISSING_REQUIRED` | Required field 'customer_name' is missing or blank | `   ` |
| 68 | 66 | `<row:68>` | `order_id` | `MISSING_REQUIRED` | Required field 'order_id' is missing or blank | `` |
| 75 | 73 | `ORD-00074` | `customer_email` | `MISSING_REQUIRED` | Required field 'customer_email' is missing or blank | `` |
