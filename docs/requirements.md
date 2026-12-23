# Requirements Document — Business Data Automation Toolkit (`datakit`)

## 1. Project Overview
- **Project:** Arrowstack Python Development 1-Month Internship — Project 1
- **Package Name:** `datakit` (version `1.1.0`)
- **Problem Statement:** Operations, Finance/Billing, and Data Analytics teams receive recurring CSV and JSON business extracts (orders, customers, invoices) containing missing fields, malformed emails, impossible or future dates, negative amounts, billing mismatches, and duplicate IDs. Manual inspection in spreadsheets is slow, error-prone, and leaves no auditable trail.
- **Objective:** Deliver a modular, configurable, tested Python CLI and library that ingests CSV/JSON files, validates every record against explicit declarative JSON schemas, transforms valid rows into standardized analytics-ready formats, and produces traceable exception reports (`raw_payload`), SHA-256 run manifests, and visual dashboards.

## 2. Stakeholder Matrix & Enabled Decisions

| Stakeholder | Role / Pain Point | Decision Enabled by `datakit` | Primary Artifact Used |
| :--- | :--- | :--- | :--- |
| **Data Analysts** | Waste hours fixing dirty dates, casing, and duplicate rows before BI reporting | Is this dataset clean and safe to load into dashboards/SQL? | `clean.csv` / `clean.json`, `summary.json` |
| **Operations Managers** | Need fast visibility into vendor/source data quality without reading raw logs | Which source batch should be accepted vs. sent back for remediation? | `report.html`, `summary.md` |
| **Finance / Billing Team** | Risk of negative prices or `quantity * unit_price != amount` billing errors | Are all financial amounts non-negative and internally consistent? | `clean.csv`, `exceptions.csv` (`NEGATIVE_AMOUNT`, `AMOUNT_MISMATCH`) |
| **Engineering Leads** | Need reproducible, CI-friendly, maintainable automation with auditability | Can this pipeline run unattended in automation with clean exit codes and PII-safe logs? | `logs/application.log`, CLI exit codes, `pytest` suite |

## 3. Scope Boundaries

### In Scope (v1.0)
- Ingest local `.csv` and `.json` files (top-level array or wrapped under `records`/`data`/`items`/`rows`/`orders`/`customers`).
- Encoding resilience (`utf-8-sig`, `utf-8`, `latin-1`).
- Configurable declarative schemas for `orders` and `customers`, with automatic schema detection.
- Schema-level checks (missing required columns, duplicate/blank headers) and row-level validation rules.
- Partial-failure isolation: bad rows are quarantined with exact error codes and reasons; valid rows proceed.
- Standardization of valid rows plus analytics-ready derived fields (`computed_total`, `order_month`, `is_high_value`, `signup_year`, `has_phone`).
- Output artifacts: `clean.csv`/`.json`, `exceptions.csv`/`.json`, `summary.json`, optional `summary.md`, optional self-contained `report.html`.
- `.env`-backed configuration via `python-dotenv`, run-ID-tagged logging with optional email PII redaction.
- Automated `pytest` suite (unit + integration + 100% defect-recall verification against seeded ground truth).
- GitHub Actions CI workflow and throughput benchmark script.

### Out of Scope (v1.0 — documented for roadmap)
- Direct database ingestion/export (PostgreSQL/Snowflake) or cloud storage connectors (S3/GCS).
- Streaming / distributed processing for multi-GB files beyond single-machine RAM (e.g., Polars/DuckDB/Spark).
- Web UI / REST API upload service (covered in later internship stages).
- Automated fuzzy deduplication across near-duplicate names/emails.
- Real production customer data (strictly synthetic/simulated data is used per internship rules).

## 4. Data Contracts

### 4.1 `orders` Schema (CSV or JSON)
| Column | Type | Required | Constraints / Rules |
| :--- | :--- | :---: | :--- |
| `order_id` | `string` | Yes | Non-empty, unique primary key (case-insensitive trimmed check) |
| `customer_name` | `name` | Yes | Non-empty, no control characters; Unicode preserved |
| `customer_email` | `email` | Yes | Pragmatic RFC email format, no spaces or consecutive dots |
| `order_date` | `date` | Yes | Valid calendar date (multiple business formats); no future dates by default |
| `quantity` | `int` | Yes | Whole integer, `1 <= quantity <= 1,000,000` |
| `unit_price` | `float` | Yes | Finite number, `0 <= unit_price <= 10,000,000` |
| `amount` | `float` | Yes | Finite number, `>= 0`; must equal `quantity * unit_price` (± `0.02`) |
| `status` | `enum` | Yes | One of: `pending`, `paid`, `shipped`, `delivered`, `cancelled`, `refunded` |
| `currency` | `enum` | No | Optional (defaults to `USD`); one of: `USD`, `EUR`, `GBP`, `PKR`, `INR`, `AED`, `CAD` |

Derived columns added to clean `orders` output: `computed_total`, `order_month` (`YYYY-MM`), `is_high_value` (`amount >= DATAKIT_HIGH_VALUE_THRESHOLD`).

### 4.2 `customers` Schema (CSV or JSON)
| Column | Type | Required | Constraints / Rules |
| :--- | :--- | :---: | :--- |
| `customer_id` | `string` | Yes | Non-empty, unique primary key |
| `full_name` | `name` | Yes | Non-empty, no control characters; Unicode preserved |
| `email` | `email` | Yes | Pragmatic RFC email format |
| `signup_date` | `date` | Yes | Valid calendar date; no future dates by default |
| `credit_limit` | `float` | Yes | Finite number, `0 <= credit_limit <= 10,000,000` |
| `status` | `enum` | Yes | One of: `active`, `inactive`, `suspended`, `vip` |
| `country` | `string` | No | Optional (defaults to `UNKNOWN`), uppercased |
| `phone` | `phone` | No | Optional; if present, 7–15 digits matching phone pattern |

Derived columns added to clean `customers` output: `signup_year`, `has_phone`.

## 5. Validation Error Codes Matrix

| Error Code | Severity | Trigger Condition |
| :--- | :--- | :--- |
| `MISSING_REQUIRED` | Row Rejected | Required column is blank, whitespace, or missing token (`NA`, `N/A`, `null`, `none`, `nan`, `-`) |
| `CONTROL_CHARS` | Row Rejected | Field contains non-printable ASCII control characters |
| `INVALID_EMAIL` | Row Rejected | Fails email regex, contains spaces/`..`, or leading/trailing dot in local part |
| `INVALID_DATE` | Row Rejected | Unparseable format or impossible calendar date (e.g., `2026-02-30`, `2026-02-29`) |
| `FUTURE_DATE` | Row Rejected | Valid calendar date strictly after UTC today (when `allow_future_dates=False`) |
| `INVALID_TYPE` | Row Rejected | Non-numeric string, `inf`/`nan`, or decimal value in an integer column |
| `NEGATIVE_AMOUNT` | Row Rejected | Negative value in `amount`, `unit_price`, or `credit_limit` |
| `INVALID_RANGE` | Row Rejected | Numeric value violates configured min/max bounds (e.g., `quantity = 0`) |
| `INVALID_ENUM` | Row Rejected | Value not in schema's allowed set (case-insensitive) |
| `INVALID_PHONE` | Row Rejected | Optional phone field fails format or 7–15 digit rule |
| `DUPLICATE_ID` | Row Rejected | Primary key already seen earlier in batch (reports first-seen row number) |
| `AMOUNT_MISMATCH` | Row Rejected | `abs(quantity * unit_price - amount) > 0.02` when all three numeric fields parse |

## 6. Success Metrics & Acceptance Criteria

| ID | Acceptance Criterion | Measurable Target | Verification Method |
| :--- | :--- | :--- | :--- |
| AC-1 | Defect recall on seeded datasets | 100% of intentionally injected defects detected with exact expected error codes | `tests/test_integration_cli.py` vs `input/expected_defects.json` |
| AC-2 | Strict row accounting invariant | `total_rows == passed_rows + failed_rows` (multi-error rows counted once) | `summary.json` + unit/integration tests |
| AC-3 | Graceful error handling | Zero unhandled tracebacks on missing, empty, corrupt, unsupported, or missing-column inputs | CLI exit codes 2/3/4 tests |
| AC-4 | Automated test coverage | `>= 85%` branch/line coverage across `src/datakit` | `pytest --cov=datakit` |
| AC-5 | Reproducibility | Clean setup from `README.md` reproduces identical metrics from seeded data | `scripts/generate_sample_data.py` + CI |
| AC-6 | Clean output quality | 100% of records in `clean.csv`/`clean.json` pass all schema rules & normalization | Before-vs-after metrics in `summary.json` |
