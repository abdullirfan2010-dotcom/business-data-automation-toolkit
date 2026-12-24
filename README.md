# `datakit` — Business Data Automation Toolkit & BadDrop Studio (`v1.2.0`)

[![CI](https://github.com/YOUR_USERNAME/datakit/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/datakit/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Tests](https://img.shields.io/badge/tests-pytest-brightgreen)

A modular, config-driven Python CLI and library that ingests messy **CSV/JSON** business files (`orders`, `customers`, `invoices`, or any custom JSON schema), validates every record against declarative rules, standardizes valid rows into analytics-ready datasets, and produces auditable exception reports, run manifests, and offline executive dashboards.

> **Arrowstack Python Development Internship — Project 1**
> Uses exclusively synthetic/simulated sample data (`seed=42`).

---

## Key Features (`v1.1.0`)

- **Schema-as-Config (`schemas/*.json`):** Validation rules, cross-field checks (`product_equals`, `sum_equals`), and derived analytics columns are declared in versioned JSON files — add a new dataset (like `invoices.json`) with **zero core code changes**.
- **Multi-Dataset & Multi-Format Support:** Handles `orders.csv`, `customers.json`, and `invoices.csv` through the exact same pipeline; resilient to UTF-8-BOM, UTF-8, and Latin-1 encodings plus wrapped JSON arrays (`records`, `data`, `items`, `rows`, `orders`, `customers`).
- **Complete Exception Records (`row_number`, `row_index`, `raw_payload`):** Every rejected row records both 1-based spreadsheet row number and 0-based index, error code, exact reason, original cell value, **and the complete `raw_payload`** (JSON dict in `exceptions.json`, serialized JSON string in `exceptions.csv`).
- **12 Structured Validation Error Codes & Strict Row Invariant:** Guarantees `total_rows == passed_rows + failed_rows` — multi-error rows log every violation while counting as **one** rejected row.
- **Idempotent Runs & Run Manifest (`run_manifest.json`):** Every run saves `run_id`, `input_sha256`, `config_sha256`, `schema_version`, `sla_status`, and output paths. Pass `--skip-if-unchanged` to skip redundant reprocessing automatically.
- **SLA Calibration & Honest ROI Labeling:** Configurable pass-rate SLA (`DATAKIT_SLA_MIN_PASS_RATE` / `--sla-min-pass-rate`) reports `PASS` or `BREACH`. Manual time saved is transparently tagged **`EST. ROI`** with its configurable baseline (`20s/row`) and methodology note.
- **Scale-Ready Chunked CSV Processing (`--chunk-size`):** Stream large CSVs in bounded memory chunks while preserving **exact row offsets, `row_index`, and cross-chunk duplicate ID detection** (benchmarked across 1k–50k rows).
- **PII-Safe Structured Logging & Deterministic Exit Codes:** Every log line carries a sortable `run_id` and masks email addresses by default (`DATAKIT_MASK_PII=true`); CLI exit codes `0/2/3/4/5` support CI/cron automation.

---

## Architecture

```mermaid
flowchart TD
    A["CLI (argparse) — __main__.py"] --> B["Pipeline Orchestrator — pipeline.py<br/>(SHA-256 idempotency + chunked mode)"]
    C[".env Config — config.py"] -.-> B
    D["Run-ID & PII Logging — logging_setup.py"] -.-> B
    S["Schema-as-Config — schemas/*.json"] -.-> F["Schema Registry — schemas.py"]
    B --> E["Reader — reader.py<br/>(CSV / JSON / iter_csv_chunks)"]
    E --> F
    F --> G["Validator — validator.py<br/>(12 rules + cross-field + raw_payload)"]
    G --> H["Transformer — transformer.py<br/>(normalize + declarative derived fields)"]
    H --> I["Reporter — reporter.py<br/>(clean, exceptions, summary, manifest, MD, HTML)"]
```

### Folder Structure

```text
.
├── .github/workflows/ci.yml      # GitHub Actions CI (pytest + coverage + 3-schema smoke tests)
├── schemas/                      # Declarative JSON Schema-as-Config definitions
│   ├── orders.json               # v1.0.0 — product_equals check + order analytics
│   ├── customers.json            # v1.0.0 — phone, credit limit & CRM fields
│   └── invoices.json             # v1.0.0 — sum_equals check (zero core code changes!)
├── docs/
│   ├── requirements.md           # Stakeholders, scope, data contracts, KPIs, rules matrix
│   ├── decision_log.md           # Architecture Decision Records (ADRs 001–010)
│   ├── work_log.md               # Dated 7-day internship work log + v1.1.0 upgrades
│   ├── test_evidence.md          # Captured pytest, coverage, recall & benchmark evidence
│   ├── demo_and_viva.md          # 2-min & 5–7 min demo scripts, Viva Q&A, PAER notes, LinkedIn post
│   └── presentation_deck.md      # 8-slide mentor presentation outline
├── input/                        # Seeded synthetic datasets & edge-case fixtures
├── output/                       # Clean datasets, summaries, manifests & HTML dashboards
├── exceptions/                   # Separate exception outputs (when --exceptions-dir used)
├── logs/                         # application.log (gitignored)
├── scripts/
│   ├── generate_sample_data.py   # Reproducible dataset + ground-truth manifest generator
│   └── benchmark.py              # In-memory vs chunked throughput benchmark (1k–50k rows)
├── src/datakit/                  # Core modular Python package
├── tests/                        # Unit & integration pytest suite (23 tests)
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

*(Optionally copy `.env.example` to `.env` to customize paths, `DATAKIT_SCHEMA_DIR`, `DATAKIT_CHUNK_SIZE`, `DATAKIT_SLA_MIN_PASS_RATE`, `DATAKIT_MANUAL_SECONDS_PER_ROW`, or `DATAKIT_MASK_PII`.)*

### 2. Run on All 3 Datasets

```bash
# Orders CSV (full executive bundle + run manifest)
python -m datakit input/orders.csv --out output --format both --md-summary --html-report

# Customers JSON (separate exceptions/ folder + prefix)
python -m datakit input/customers.json --out output --exceptions-dir exceptions --prefix customers --format both --md-summary --html-report

# Invoices CSV (Schema-as-Config proof with zero code changes!)
python -m datakit input/invoices.csv --out output --exceptions-dir exceptions --prefix invoices --format both --md-summary --html-report --sla-min-pass-rate 90

# Chunked CSV streaming mode (bounded memory + cross-chunk duplicate detection)
python -m datakit input/orders.csv --out output --chunk-size 250 --skip-if-unchanged

# Strict CI mode (exits with code 5 if any row fails validation; reports still written)
python -m datakit input/orders.csv --out output --strict
```

### 3. CLI Flags Reference

| Flag | Default | Description |
| :--- | :--- | :--- |
| `input_file` | *(required)* | Input `.csv` or `.json` file path |
| `--out` | `.env` / `output` | Output directory for clean files, summaries, manifest, and reports |
| `--exceptions-dir` | Same as `--out` | Separate directory for exception reports |
| `--schema` | `auto` | Schema name from `schemas/*.json` (or `auto`) |
| `--schema-dir` | `schemas` | Custom directory containing declarative JSON schema files |
| `--format` | `csv` | Output format: `csv`, `json`, or `both` |
| `--prefix` | *(none)* | Prefix outputs (`clean_<p>.csv`, `<p>_errors.csv`, `<p>_summary.json`, `<p>_manifest.json`) |
| `--chunk-size` | `0` | Enable bounded-memory chunked CSV processing (`N` rows/chunk; `0` = in-memory) |
| `--sla-min-pass-rate` | `90.0` | Minimum pass-rate % for `SLA: PASS` (else `BREACH`) |
| `--skip-if-unchanged` | `false` | Idempotent skip when input SHA-256 & config match previous `run_manifest.json` |
| `--strict` | `false` | Return exit code `5` if any invalid row is found |
| `--allow-future-dates` | `false` | Permit dates after UTC today |
| `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `--log-dir` | `.env` / `logs` | Directory for `application.log` |
| `--env-file` | `.env` | Custom `.env` file path |
| `--md-summary` | `false` | Write Markdown summary (`summary.md`) |
| `--html-report` | `false` | Write standalone offline executive HTML dashboard (`report.html`) |
| `--no-mask-pii` | `false` | Disable email masking in log lines |
| `--version` | — | Print version (`datakit 1.1.0`) |

### 4. Deterministic Exit Codes

| Code | Meaning |
| :---: | :--- |
| `0` | Success (or idempotent skip when `--skip-if-unchanged`) |
| `1` | Unexpected internal error |
| `2` | Input file missing, directory passed, or unsupported extension |
| `3` | Empty file, header-only CSV, or malformed CSV/JSON syntax |
| `4` | Missing required columns or invalid/unknown schema config |
| `5` | Validation failures detected with `--strict` enabled |

---

## BadDrop Interactive Dashboard & Data Studio (Obsidian & Electric Violet UI)

A real-data React + TypeScript + Tailwind + Recharts companion app powered by a **Python FastAPI backend** (`src/datakit/api.py`), living in `meridian/`:

- **Overview, Exceptions, Clean Data, Schemas & Rules, Runs & Audit:** Live view of core datasets (`orders`, `customers`, `invoices`) **plus** every user-imported workspace project (`GET /api/dashboard-data`), with `row_number`, `row_index`, `raw_payload` drawer, SHA-256 manifests, honest `EST. ROI` note, and PII email masking toggle.
- **Projects & Multi-File Data Studio (`src/datakit/studio.py` + `workspace.py`):**
  - **Combined Project Overview & File-wise Results:** Add multiple CSV/JSON/XLSX/XML files into one project; inspect combined stats or click any file for isolated metrics.
  - **Data Profiling:** Missing values, empty cells, duplicates, inferred column types, unique counts, incorrect formats, suspicious values, and inconsistent text formatting.
  - **7-Field Validation & Reusable Custom Rules:** Every issue shows `file`, `row`, `column`, `actual_value`, `error_type`, `explanation`, and `suggested_fix`. Create reusable rule sets (`required`, `email`, `phone`, `numeric`, `gt_zero`, `min_value`, `max_value`, `enum`, `regex`) and apply them to any file.
  - **Original File Protection & Safe Cleaning Preview:** Untouched original copies are always preserved; cleaning runs only on a separate working copy after a dry-run **Preview** (`Keep First`, `Keep Last`, `Manual Review`; user-defined defaults only — never invents missing data) with one-click **Reset to Original**.
  - **Before vs. After Comparison & Problem Data Buckets:** Side-by-side diff, changed cell counts, removed duplicates, and separate **Invalid / Missing / Duplicates / Unresolved** views.
  - **7 Export Artifacts (CSV & JSON) + Change Log:** Cleaned Dataset, Invalid Records, Error Report, Duplicate Records, Missing Data Report, Processing Summary, and Change Log (with full run & export history).
  - **Refinement Grid (OpenRefine-style):** Inline cell editing, Undo/Redo stack, stars/flags, quick facets, column transforms, Permalink URLs, and `.tar.gz` project archive export/import.

```bash
# 1. Start Python FastAPI backend (port 8000)
python -m uvicorn datakit.api:app --app-dir src --host 127.0.0.1 --port 8000

# 2. Run BadDrop UI (port 5173)
cd meridian
npm install
npm run dev
```

*(Note: By default `orders.csv` writes `output/clean.csv` & `output/exceptions.csv`; pass `--prefix orders` if you prefer `clean_orders.csv` & `orders_errors.csv`.)*

---

## Testing & Benchmark

```bash
python -m pytest -v --cov=datakit --cov-report=term-missing
python scripts/benchmark.py
```

See [docs/test_evidence.md](docs/test_evidence.md) for captured outputs, coverage metrics, defect-recall verification across all 3 schemas, and in-memory vs chunked benchmark results.

---

## Limitations & Known Trade-Offs

- **JSON chunking:** Chunked streaming applies to `.csv` files; `.json` files load into memory (suitable for typical batch sizes; NDJSON streaming is on the roadmap).
- **Ambiguous numeric dates:** When parsing non-ISO dates like `01/05/2026`, `DD/MM/YYYY` is prioritized before `MM/DD/YYYY`.
- **Syntactic email validation:** Checks format/typos rather than live MX/SMTP deliverability.
- **Estimated ROI baseline:** `Manual Time Saved` is an **estimate** derived from `DATAKIT_MANUAL_SECONDS_PER_ROW` (`20s/row` default), not measured stopwatch timing of human reviewers.

## Production-Readiness Roadmap

1. **Scalability:** Add NDJSON streaming and optional **Polars/DuckDB** backend for multi-GB Parquet pipelines.
2. **Security & Governance:** Expand PII redaction (names/phones) and sign run manifests for tamper-evident audits.
3. **Integrations:** Add PostgreSQL/S3 sinks and Slack/Teams alerts on `SLA: BREACH` or strict-mode failures.
4. **Cross-Batch Deduplication:** Persist primary-key hashes in SQLite/Redis for deduplication across historical batches.
