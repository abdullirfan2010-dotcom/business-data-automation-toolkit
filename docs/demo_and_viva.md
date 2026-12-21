# 5–7 Minute Demo Script, Viva Q&A & Portfolio Assets

## Part 0: Ultra-Crisp 2-Minute Live Demo Flow (Mentor Quick Check)
1. **0:00–0:30 — Run 3-schema pipeline (`orders`, `customers`, `invoices`):**
   Show how one command handles CSV & JSON with zero code changes for `invoices`.
2. **0:30–1:00 — Open `output/report.html` & `output/run_manifest.json`:**
   Point out `SLA` badge, `Row Invariant: VERIFIED`, **`EST. ROI`** transparency badge, and SHA-256 manifest hashes.
3. **1:00–1:30 — Show Exception Traceability & Chunked Idempotency:**
   Open `exceptions/invoices_errors.json` (`row_index` + `raw_payload`), then run `--chunk-size 250 --skip-if-unchanged` twice to show instant idempotent skip.
4. **1:30–2:00 — Run `pytest -v`:**
   Highlight 23/23 passing tests, 100% defect recall across all 3 seeded datasets, and clean exit codes on empty/corrupt files.

---

## Problem → Action → Evidence → Result (PAER Interview Story)
- **Problem:** Operations, Finance, and Analytics teams manually inspected messy CSV/JSON exports containing missing fields, bad emails, impossible dates, duplicate keys, and billing mismatches — slow, error-prone, and unauditable.
- **Action:** Designed `datakit` (`v1.1.0`), a modular config-driven Python toolkit with declarative JSON Schema-as-Config (`orders`, `customers`, `invoices`), 12 validation codes, cross-field math checks, `raw_payload` exception capture, PII-redacted run-ID logging, SHA-256 idempotent run manifests, SLA calibration, chunked CSV streaming, and offline HTML dashboards.
- **Evidence:** Verified 23 automated `pytest` tests (>91% coverage), exact 100% defect recall against seeded ground truth (`input/expected_defects.json` across 1,450 total rows), deterministic CLI exit codes (0/2/3/4/5), GitHub Actions CI, and in-memory vs chunked benchmarks (1k–50k rows).
- **Result:** Clean datasets reach 100% rule compliance in milliseconds with auditable manifests and honest ROI estimates ready for production handoff.

---

## Part 1: Live Demo Walkthrough (5–7 Minutes)

### Minute 0:00–1:00 — Problem & Business Value
- Open with the stakeholder story: *"Operations, Finance, and Data teams receive messy CSV/JSON extracts every day—blank fields, bad emails, impossible dates, negative prices, duplicate IDs, and billing mismatches. Manual spreadsheet checking takes hours and leaves zero audit trail."*
- Show the architecture diagram in `README.md`: **CLI → Reader → Validator → Transformer → Reporter**, with `.env` Config and Run-ID Logging across all layers.

### Minute 1:00–2:30 — Live Run on `input/orders.csv` (1,000 rows)
```powershell
python -m datakit input/orders.csv --out output --format both --md-summary --html-report
```
- Highlight the console summary: total = 1,000, passed = 920, failed = 80, invariant check `PASS`, sub-second runtime, estimated manual minutes saved.
- Open `output/summary.json` (machine-readable for CI/BI) and `output/report.html` (visual dashboard for Operations Managers — offline, zero CDN!).
- Open `output/exceptions.csv` and point out a **multi-error row** (e.g., row 922) showing 3 separate error records while counting as **1 failed row**.

### Minute 2:30–3:30 — Multi-Schema JSON Support (`input/customers.json`)
```powershell
python -m datakit input/customers.json --out output --exceptions-dir exceptions --prefix customers --format both --md-summary --html-report
```
- Show automatic schema detection switching from `orders` to `customers`, clean Unicode name handling (`José García`, `Lukas Müller`), and separate `exceptions/` folder layout.

### Minute 3:30–4:30 — Graceful Failure Handling (No Crashes!)
Run the 3 failure demos quickly:
```powershell
python -m datakit input/empty_sample.csv --out output
python -m datakit input/corrupt_sample.json --out output
python -m datakit input/missing_columns.csv --out output
```
- Show clean error messages with actionable hints and deterministic exit codes (`3`, `3`, `4`).

### Minute 4:30–5:30 — Automated Testing & Ground-Truth Recall Proof
```powershell
python -m pytest --cov=datakit --cov-report=term-missing
```
- Explain that `tests/test_integration_cli.py` checks our outputs against `input/expected_defects.json` to prove **100% recall** on every single injected defect.

### Minute 5:30–6:30 — Engineering Depth, Limitations & Next Steps
- Briefly mention `docs/decision_log.md` (ADRs), PII email redaction in logs, benchmark throughput results (`scripts/benchmark.py`), and the production roadmap (chunked streaming/Polars, database sink, alerting).

---

## Part 2: Handbook Viva / Interview Questions & Prepared Answers

### 1. What business or user problem does the project solve, and how did you define success?
Teams manually audit recurring CSV/JSON sales, order, and customer files, wasting hours and risking billing/reporting errors. `datakit` automates ingestion, validation, standardization, and exception reporting in milliseconds. Success was defined via measurable acceptance criteria in `docs/requirements.md`: **100% defect recall** on seeded ground-truth datasets, strict row accounting (`total == passed + failed`), zero crashes on malformed inputs, and `>= 85%` automated test coverage.

### 2. Which design decision had the biggest impact on the result?
Reading all raw inputs strictly as strings (`dtype=str`, `keep_default_na=False` — **ADR-001**) and separating rule violations (`total_errors`) from rejected rows (`failed_rows` — **ADR-002**). Without string ingestion, pandas would silently coerce `"NA"` or strip leading zeros before validation could inspect or report the original value. Without row-level deduplication of error counts, multi-error rows would break the `total == passed + failed` accounting invariant.

### 3. How did you validate the quality or correctness of your work?
I built a reproducible seeded generator (`scripts/generate_sample_data.py`, `seed=42`) that injects 80 known defects into 1,000 orders and 25 known defects into 250 customers, outputting an exact ground-truth manifest (`input/expected_defects.json`). Automated `pytest` integration tests assert exact row-level error-code equality against that manifest—achieving **100% recall and zero false positives**—plus comprehensive unit tests for every module and edge case.

### 4. What edge cases, limitations, or risks did you identify?
- **Edge cases handled:** zero-byte files, whitespace-only files, header-only CSVs, duplicate/blank headers, corrupt JSON syntax, wrapped JSON objects, UTF-8-BOM/Latin-1 encodings, impossible calendar dates (`2026-02-30`, `2026-02-29`), future dates, non-printable control chars, Unicode names (`José García`, `Lukas Müller`), case-insensitive duplicate IDs, billing total mismatches, multi-error rows, and HTML XSS payloads (`<script>`).
- **Known limitations:** Ambiguous numeric dates like `01/05/2026` assume `DD/MM/YYYY` priority before `MM/DD/YYYY`; the entire file loads into memory (fine for tens of thousands of rows, unsuitable for multi-GB files without chunking); email validation is syntactic rather than SMTP/MX verification.

### 5. What would you change if this solution had to support 10× or 100× the workload?
Our benchmark (`scripts/benchmark.py`) measures current single-threaded throughput on 1k–50k rows. At 10×–100× scale (millions of rows / multi-GB files), I would:
1. Replace row-wise Python dict loops with vectorized validation in **Polars** or **DuckDB** (or chunked CSV streaming with bounded memory).
2. Store seen primary keys in a persistent **SQLite/Redis** index or bloom filter for cross-batch deduplication.
3. Run ingestion asynchronously behind a queue (Celery/SQS) writing clean partitions to **Parquet** in object storage and exposing metrics to Prometheus/Grafana.

### 6. How would you explain the project to a non-technical stakeholder?
*"Think of `datakit` as an automated quality inspector for spreadsheets. You drop in a messy file of orders or customers; in less than a second, it gives you back three things: a clean spreadsheet ready for reports, a precise mistake list telling you which row and column needs fixing and why, and a one-page health dashboard showing how clean the data was before and after."*

### 7. Which part required the most independent problem-solving?
Designing the **cross-field billing validation + multi-error accounting** cleanly without cascading false errors—for example, making sure an invalid negative `amount` does not trigger a duplicate spurious `AMOUNT_MISMATCH` error—and ensuring the **exact ground-truth manifest** matched every single injected row and error code.

---

## Part 3: Resume Bullet & LinkedIn Post Draft (Portfolio Value)

### Resume Bullets
- Built **`datakit`**, a modular Python CSV/JSON data automation toolkit (`pandas`, `pathlib`, `argparse`, `python-dotenv`, `pytest`) that validates, standardizes, and audits business datasets with **100% defect recall** on 1,250+ seeded records.
- Implemented declarative multi-schema validation (`orders`, `customers`), 12 structured error codes, cross-field billing reconciliation, PII-redacted run-ID logging, and standalone HTML/Markdown/JSON audit reporting with deterministic CLI exit codes.
- Achieved high automated test coverage with `pytest` + GitHub Actions CI and benchmarked throughput across 1k–50k rows to formulate a production scaling roadmap.

### LinkedIn Post Draft
> Just wrapped up **Project 1: Business Data Automation Toolkit (`datakit`)** as part of my Arrowstack Python Development Internship! 🚀
>
> Companies lose hours manually checking messy CSV/JSON sales and customer exports. I built a modular Python CLI & package that automates ingestion, validation, standardization, and audit reporting in milliseconds.
>
> Key highlights:
> - Multi-schema auto-detection (`orders` CSV & `customers` JSON)
> - 12 structured validation error codes (including billing `AMOUNT_MISMATCH`, impossible dates & duplicate IDs)
> - Strict row accounting invariant (`total == passed + failed`) even on multi-error rows
> - Clean outputs, exception reports, JSON/Markdown summaries & offline HTML dashboard
> - PII-redacted run-ID logging + deterministic CI exit codes
> - Full `pytest` suite verifying 100% defect recall on seeded ground-truth data + GitHub Actions CI
>
> Looking forward to Project 2! #Python #DataEngineering #SoftwareEngineering #Automation #Arrowstack
