# `datakit` — Business Data Automation Toolkit

[![CI](https://github.com/YOUR_USERNAME/datakit/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/datakit/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Tests](https://img.shields.io/badge/tests-pytest-brightgreen)

A modular, production-minded Python CLI and library that ingests messy **CSV/JSON** business files (`orders`, `customers`), validates every record against declarative schema rules, standardizes valid rows into analytics-ready datasets, and generates auditable exception reports and executive dashboards.

> **Arrowstack Python Development Internship — Project 1**
> Uses exclusively synthetic/simulated sample data (`seed=42`).

---

## Key Features

- **Modular `src/` Package Architecture:** Clean separation across CLI, ingestion, schema registry, validation, transformation, reporting, logging, and configuration.
- **CSV & JSON Support with Resilience:** Handles UTF-8-BOM, UTF-8, and Latin-1 encodings; top-level JSON arrays or wrapped container objects (`records`, `data`, `items`, `rows`, `orders`, `customers`); graceful errors on zero-byte files, corrupt JSON, duplicate headers, and missing columns.
- **12 Structured Validation Error Codes:** Required fields, control chars, email syntax, flexible/impossible/future dates, numeric types, ranges, negative amounts, enums, phone format, case-insensitive duplicate primary keys (with first-seen row reference), and cross-field billing verification (`AMOUNT_MISMATCH`).
- **Strict Row Accounting Invariant:** Always guarantees `total_rows == passed_rows + failed_rows` — multi-error rows produce multiple traceable entries in `exceptions.csv` while counting as **one** rejected row in `summary.json`.
- **Standardization & Derived Analytics Fields:** Trims whitespace, applies Unicode-safe smart title casing (preserving `José García`, `Lukas Müller`, `O'Brien`, `Al-Mansoor`), lowercases emails, normalizes dates to ISO-8601 (`YYYY-MM-DD`), rounds numerics, and adds derived columns (`computed_total`, `order_month`, `is_high_value`, `signup_year`, `has_phone`).
- **Rich Audit Outputs:** `clean.csv`/`.json`, `exceptions.csv`/`.json`, `summary.json`, optional Markdown run summary (`--md-summary`), and an offline, XSS-safe executive HTML report (`--html-report`).
- **PII-Safe Structured Logging:** Every log line carries a unique sortable `run_id`, with automatic email address redaction enabled by default (`DATAKIT_MASK_PII=true`).
- **Deterministic CLI Exit Codes:** Built for cron, Airflow, and CI/CD pipelines (`0` ok, `2` missing file/bad format, `3` empty/corrupt file, `4` schema mismatch, `5` strict-mode failures).

---

## Architecture

```mermaid
flowchart TD
    A["CLI (argparse) — __main__.py"] --> B["Pipeline Orchestrator — pipeline.py"]
    C[".env Config — config.py"] -.-> B
    D["Run-ID & PII Logging — logging_setup.py"] -.-> B
    B --> E["Reader — reader.py<br/>(CSV / JSON -> string DataFrame)"]
    E --> F["Schema Registry — schemas.py<br/>(auto / orders / customers)"]
    F --> G["Validator — validator.py<br/>(12 rules + invariant check)"]
    G --> H["Transformer — transformer.py<br/>(normalize + derived fields)"]
    H --> I["Reporter — reporter.py<br/>(clean, exceptions, JSON, MD, HTML)"]
```

### Folder Structure

```text
.
├── .github/workflows/ci.yml      # GitHub Actions CI (pytest + coverage + smoke test)
├── docs/
│   ├── requirements.md           # Stakeholders, scope, data contracts, KPIs, rules matrix
│   ├── decision_log.md           # Architecture Decision Records (ADRs 001–007)
│   ├── work_log.md               # Dated 7-day internship work log
│   ├── test_evidence.md          # Captured pytest, coverage, demo & benchmark evidence
│   ├── demo_and_viva.md          # 5–7 min demo script, Viva Q&A, resume & LinkedIn draft
│   └── presentation_deck.md      # 8-slide mentor presentation outline
├── input/                        # Seeded synthetic datasets & edge-case fixtures
├── output/                       # Clean datasets, summaries & HTML reports
├── exceptions/                   # Separate exception outputs (when --exceptions-dir used)
├── logs/                         # application.log (gitignored)
├── scripts/
│   ├── generate_sample_data.py   # Reproducible dataset + ground-truth manifest generator
│   └── benchmark.py              # 1k–50k row throughput benchmark
├── src/datakit/
│   ├── __init__.py
│   ├── __main__.py               # CLI entry point
│   ├── config.py                 # .env + CLI Settings loader
│   ├── exceptions.py             # Domain exceptions & exit codes
│   ├── logging_setup.py          # Run-ID logger + PII email redaction filter
│   ├── pipeline.py               # End-to-end orchestrator
│   ├── reader.py                 # Safe CSV/JSON loader
│   ├── reporter.py               # CSV/JSON/MD/HTML report writer
│   ├── schemas.py                # Declarative orders & customers schemas
│   ├── transformer.py            # Cleaning & derived columns
│   └── validator.py              # Row & schema validation engine
├── tests/                        # Comprehensive unit & integration pytest suite
├── .env.example
├── pyproject.toml
├── requirements.txt
└── README.md
```

---

## Quickstart

### 1. Setup

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

*(Optionally copy `.env.example` to `.env` to customize default paths, log level, strict mode, or PII redaction.)*

### 2. Generate Sample Datasets (Optional — already included)

```bash
python scripts/generate_sample_data.py
```

### 3. Run the CLI

```bash
# Default orders CSV run (writes clean.csv, exceptions.csv, summary.json)
python -m datakit input/orders.csv --out output

# Full executive bundle (CSV + JSON + Markdown + standalone HTML dashboard)
python -m datakit input/orders.csv --out output --format both --md-summary --html-report

# Customers JSON with separate exceptions folder and filename prefix
python -m datakit input/customers.json --out output --exceptions-dir exceptions --prefix customers --format both --md-summary --html-report

# Strict CI mode (exits with code 5 if any row fails validation; reports are still written)
python -m datakit input/orders.csv --out output --strict
```

### 4. CLI Flags Reference

| Flag | Default | Description |
| :--- | :--- | :--- |
| `input_file` | *(required)* | Input `.csv` or `.json` file path |
| `--out` | `.env` / `output` | Output directory for clean files, summaries, and reports |
| `--exceptions-dir` | Same as `--out` | Separate directory for exception reports |
| `--schema` | `auto` | Schema profile: `auto`, `orders`, or `customers` |
| `--format` | `csv` | Output format: `csv`, `json`, or `both` |
| `--prefix` | *(none)* | Prefix outputs (`clean_<p>.csv`, `<p>_errors.csv`, `<p>_summary.json`) |
| `--strict` | `false` | Return exit code `5` if any invalid row is found |
| `--allow-future-dates` | `false` | Permit dates after UTC today |
| `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `--log-dir` | `.env` / `logs` | Directory for `application.log` |
| `--env-file` | `.env` | Custom `.env` file path |
| `--md-summary` | `false` | Write Markdown summary (`summary.md`) |
| `--html-report` | `false` | Write standalone executive HTML dashboard (`report.html`) |
| `--no-mask-pii` | `false` | Disable email masking in log lines |
| `--version` | — | Print version (`datakit 1.0.0`) |

### 5. Deterministic Exit Codes

| Code | Meaning |
| :---: | :--- |
| `0` | Success (all reports generated) |
| `1` | Unexpected internal error |
| `2` | Input file missing, directory passed, or unsupported extension |
| `3` | Empty file, header-only CSV, or malformed CSV/JSON syntax |
| `4` | Missing required columns or unknown schema |
| `5` | Validation failures detected with `--strict` enabled |

---

## Testing & Benchmark

```bash
# Run full automated test suite with branch coverage
python -m pytest --cov=datakit --cov-report=term-missing

# Benchmark throughput on 1k, 10k, and 50k rows
python scripts/benchmark.py
```

See [docs/test_evidence.md](docs/test_evidence.md) for captured outputs, coverage breakdown, and benchmark timings.

---

## Limitations & Known Trade-Offs

- **In-memory processing:** Files load fully into memory; suitable for tens of thousands of rows per batch, not multi-GB datasets.
- **Ambiguous numeric dates:** When parsing non-ISO dates like `01/05/2026`, `DD/MM/YYYY` is prioritized before `MM/DD/YYYY`.
- **Syntactic email validation:** Checks email format and common typos rather than live MX/SMTP deliverability.
- **Single-batch deduplication:** Duplicate primary keys are checked within each input file, not against historical batches.

## Production-Readiness Roadmap

1. **Scalability:** Introduce chunked streaming / **Polars** or **DuckDB** validation backend for multi-GB files and Parquet output.
2. **Security & Governance:** Expand PII redaction (names/phones), add SHA-256 input file checksums to `summary.json`, and enforce schema versioning.
3. **Integrations:** Add optional PostgreSQL/S3 sinks and Slack/Teams webhook notifications for strict-mode failures.
4. **Maintainability:** Move schema contracts to external YAML/JSON files so business analysts can tune rules without editing Python code.
