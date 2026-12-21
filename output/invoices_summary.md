# DataKit Run Summary — `20261221-172750-a3630c`

- **Generated (UTC):** 2026-12-21T17:27:50+00:00
- **Input File:** `input\invoices.csv` (CSV, `utf-8-sig`)
- **Input SHA-256:** `e4dc75dd5662d01b...`
- **Schema:** `invoices` v`1.0.0`
- **Mode:** `in_memory` (1 chunk(s))
- **Processing Time:** 478.96 ms

## Core Metrics & SLA Status

| Metric | Value |
| :--- | ---: |
| Total Rows | 200 |
| Passed (Clean) Rows | 180 |
| Failed (Rejected) Rows | 20 |
| Total Rule Violations | 20 |
| Quality Score — Before | 90.00% |
| Quality Score — After (`clean` output) | 100.00% |
| SLA Target / Status | >= 90.0% → **PASS** |
| Row Accounting Invariant (`total == passed + failed`) | PASS |

## Estimated Productivity ROI *(Configurable Baseline — Estimate Only)*

> *Estimated ROI based on configurable manual review baseline (20 s/row). Not measured human timing.*

- Estimated manual effort: **66.67 minutes**
- Measured automated runtime: **0.4790 seconds** (~8,351.4× estimated speedup)

## Error Breakdown by Code

| Error Code | Count |
| :--- | ---: |
| `AMOUNT_MISMATCH` | 5 |
| `INVALID_EMAIL` | 4 |
| `INVALID_DATE` | 4 |
| `NEGATIVE_AMOUNT` | 3 |
| `INVALID_ENUM` | 2 |
| `DUPLICATE_ID` | 1 |
| `MISSING_REQUIRED` | 1 |

## Error Breakdown by Column

| Column | Count |
| :--- | ---: |
| `total_amount` | 5 |
| `billing_email` | 4 |
| `issue_date` | 4 |
| `tax_amount` | 3 |
| `status` | 2 |
| `invoice_id` | 1 |
| `vendor_name` | 1 |

## Sample Exceptions (first 10)

| Row | Index | Record ID | Column | Error Code | Reason | Original Value |
| ---: | ---: | :--- | :--- | :--- | :--- | :--- |
| 12 | 10 | `INV-0011` | `total_amount` | `AMOUNT_MISMATCH` | total_amount (3747.40) does not match subtotal + tax_amount (3722.40) | `3747.40` |
| 18 | 16 | `INV-0017` | `total_amount` | `AMOUNT_MISMATCH` | total_amount (858.87) does not match subtotal + tax_amount (833.87) | `858.87` |
| 24 | 22 | `INV-0023` | `total_amount` | `AMOUNT_MISMATCH` | total_amount (1750.77) does not match subtotal + tax_amount (1725.77) | `1750.77` |
| 30 | 28 | `INV-0029` | `total_amount` | `AMOUNT_MISMATCH` | total_amount (1100.68) does not match subtotal + tax_amount (1075.68) | `1100.68` |
| 36 | 34 | `INV-0035` | `total_amount` | `AMOUNT_MISMATCH` | total_amount (5285.36) does not match subtotal + tax_amount (5260.36) | `5285.36` |
| 52 | 50 | `INV-0051` | `billing_email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `bad-invoice-email` |
| 57 | 55 | `INV-0056` | `billing_email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `bad-invoice-email` |
| 62 | 60 | `INV-0061` | `billing_email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `bad-invoice-email` |
| 67 | 65 | `INV-0066` | `billing_email` | `INVALID_EMAIL` | Email format is invalid (expected user@domain.tld) | `bad-invoice-email` |
| 87 | 85 | `INV-0086` | `issue_date` | `INVALID_DATE` | Unrecognized or impossible calendar date in 'issue_date' | `2026-02-30` |
