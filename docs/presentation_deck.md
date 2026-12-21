# Presentation Deck Outline (8 Slides — 5–7 Minutes)

## Slide 1 — Title
- **Title:** Business Data Automation Toolkit (`datakit`)
- **Subtitle:** Arrowstack Python Development Internship — Project 1
- **Tagline:** Turning hours of manual CSV/JSON checking into repeatable, auditable automation.

## Slide 2 — The Business Problem
- Recurring business files contain blank fields, invalid emails, impossible dates, negative prices, duplicate IDs, and billing mismatches.
- Manual spreadsheet fixes are slow, error-prone, and leave no audit trail.
- **Primary Stakeholders:** Data Analysts, Operations Managers, Finance/Billing Team, Engineering Leads.

## Slide 3 — Solution & Architecture
- Modular `src/datakit/` package:
  - `CLI (__main__.py)` → `Reader` → `Validator` → `Transformer` → `Reporter`
  - Cross-cutting: `.env` Config (`config.py`), Run-ID + PII-Redacted Logging (`logging_setup.py`), Domain Exceptions (`exceptions.py`).
- Supports both `.csv` and `.json` across `orders` and `customers` schemas.

## Slide 4 — Core Validation & Transformation Rules
- Schema-level header check (exits cleanly on missing columns).
- 12 row-level error codes (`MISSING_REQUIRED`, `INVALID_EMAIL`, `INVALID_DATE`, `FUTURE_DATE`, `NEGATIVE_AMOUNT`, `INVALID_TYPE`, `INVALID_RANGE`, `INVALID_ENUM`, `INVALID_PHONE`, `DUPLICATE_ID`, `AMOUNT_MISMATCH`, `CONTROL_CHARS`).
- Strict invariant: `total_rows == passed_rows + failed_rows`.
- Standardization + derived analytics columns (`computed_total`, `order_month`, `is_high_value`).

## Slide 5 — Live Output Showcase
- Screenshot / live open of `output/report.html` (KPI cards, before vs. after quality score, error breakdown chart, exception preview).
- `output/clean.csv` (100% compliant) + `output/exceptions.csv` (exact row, column, code, reason, original value) + `output/summary.json`.

## Slide 6 — Quality Evidence & Edge Cases
- Seeded ground-truth test (`seed=42`): 100% recall on 80 injected order defects and 25 customer defects.
- Tested graceful failures: zero-byte CSV, corrupt JSON syntax, missing columns, strict mode exit code 5.
- Automated `pytest` + coverage + GitHub Actions CI.

## Slide 7 — Performance & Production Roadmap
- Throughput benchmark (`scripts/benchmark.py`): 1k → 10k → 50k rows measured latency & rows/sec.
- Production roadmap: Polars/DuckDB chunked streaming for multi-GB files, persistent DB deduplication, cloud storage sinks (S3/Postgres), schema registry & alerting.

## Slide 8 — Key Learnings & Next Steps
- ADRs saved hours of guesswork (raw string ingestion, multi-error row accounting, XSS-safe HTML).
- Ready for mentor review and interview walkthrough.
- **Thank you — Q&A!**
