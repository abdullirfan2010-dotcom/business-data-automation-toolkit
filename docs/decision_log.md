# Architecture Decision Log (ADRs)

This log records the key technical and design decisions made during the development of `datakit`, including alternatives considered and trade-offs.

---

## ADR-001: Read All Raw Inputs as Strings (`dtype=str`, `keep_default_na=False`)
- **Context:** By default, `pandas.read_csv()` infers numeric/date types and silently turns strings like `"NA"`, `"null"`, or `"00123"` into `NaN` or integers before validation sees them.
- **Decision:** Ingest CSV/JSON values strictly as strings (`dtype=str`, `keep_default_na=False`, `na_filter=False`) and perform explicit parsing inside `validator.py` and `transformer.py`.
- **Consequences:** Exception reports always preserve the **exact original value** from the source file, leading zeros are never stripped silently, and missing-token handling is explicit and consistent across CSV and JSON.

## ADR-002: Separate `row_errors` Count from `failed_rows` Count
- **Context:** A single bad record can violate multiple rules (e.g., invalid email AND negative amount AND unknown status).
- **Decision:** Emit one `ExceptionRecord` per rule violation in `exceptions.csv`/`exceptions.json` for full remediation traceability, while tracking failed row numbers in a Python `set` so `failed_rows` counts each defective row **exactly once**.
- **Consequences:** Guarantees the business accounting invariant `total_rows == passed_rows + failed_rows` while giving operations teams every error to fix in a single pass.

## ADR-003: Human-Friendly 1-Based Row Numbering
- **Context:** Operations teams open CSV files in Excel or Google Sheets where line 1 is the header and the first data row is row 2; JSON arrays are commonly referenced 1-based by record index.
- **Decision:** Store `row_number_offset=2` for CSV files and `row_number_offset=1` for JSON files inside `LoadedDataset`.
- **Consequences:** Analysts can jump directly to the exact spreadsheet row listed in `exceptions.csv` without mentally adding 2.

## ADR-004: Deterministic Cross-Field Billing Check (`AMOUNT_MISMATCH`)
- **Context:** Individual fields can look valid (`quantity=2`, `unit_price=15.00`, `amount=99.00`) while still producing billing discrepancies.
- **Decision:** When `quantity`, `unit_price`, and `amount` all parse validly, enforce `abs(quantity * unit_price - amount) <= 0.02` (tolerance for floating-point rounding).
- **Consequences:** Catches realistic invoice/order calculation errors that single-column validators miss.

## ADR-005: Deterministic CLI Exit Codes for Automation / CI
- **Context:** Scripts and CI pipelines need to distinguish "bad CLI input" from "corrupt file" from "missing schema columns" from "strict-mode policy failure".
- **Decision:** Define domain exceptions in `exceptions.py` carrying explicit exit codes: `0` success, `1` unexpected error, `2` missing file / unsupported format, `3` empty or malformed file, `4` missing required columns / unknown schema, `5` strict-mode validation failure.
- **Consequences:** Downstream schedulers (cron, Airflow, GitHub Actions) can alert accurately based on exit code without scraping stderr text.

## ADR-006: Redact Emails in Logs by Default (`DATAKIT_MASK_PII=true`)
- **Context:** Application logs are often shared in tickets or retained long-term; leaking raw customer emails creates unnecessary privacy exposure.
- **Decision:** Attach a `_RunContextFilter` to the `datakit` logger that attaches a sortable `run_id` and masks email addresses (`a***@domain.tld`) unless explicitly disabled via `--no-mask-pii` or `.env`.
- **Consequences:** Improves privacy hygiene out of the box with zero external dependencies.

## ADR-007: Self-Contained HTML Dashboard (Zero CDN Dependencies)
- **Context:** Operations managers prefer a visual summary instead of reading raw JSON, but corporate laptops or offline review environments may block external CDNs.
- **Decision:** Render `--html-report` as a single standalone HTML file with inline CSS, HTML-escaped values (`html.escape()` to prevent XSS from malicious CSV cell payloads), and pure CSS bar charts.
- **Consequences:** Opens instantly offline in any browser and safely handles untrusted cell contents such as `<script>` strings.

## ADR-008: Declarative Schema-as-Config (`schemas/*.json`)
- **Context:** Hardcoding `orders` and `customers` rules in Python forces code edits and redeployment whenever a team adds a new dataset (e.g., `invoices` or `shipments`).
- **Decision:** Externalize field definitions, cross-field checks (`product_equals`, `sum_equals`), and derived analytics columns into versioned JSON files under `schemas/` (`DATAKIT_SCHEMA_DIR`). Prove extensibility by adding `schemas/invoices.json` with zero core Python modifications.
- **Consequences:** Non-breaking rule changes and new datasets require only config review, and every run records the exact `schema_version`.

## ADR-009: Idempotent Runs via SHA-256 Run Manifest (`run_manifest.json`)
- **Context:** Re-running batch automation on unchanged files wastes compute and muddies audit trails.
- **Decision:** Stream-hash every input file (`input_sha256`), fingerprint validation/transform settings (`config_sha256`), and persist a machine-readable `run_manifest.json`. With `--skip-if-unchanged`, matching hashes + existing artifacts skip reprocessing cleanly while returning exit code `0`.
- **Consequences:** Enables reproducible audits and safe scheduled retries.

## ADR-010: Honest ROI Labeling & SLA Calibration
- **Context:** Claiming "333 minutes saved" without qualification can look overstated in a mentor review or viva.
- **Decision:** Add a configurable SLA pass-rate target (`DATAKIT_SLA_MIN_PASS_RATE` → `PASS`/`BREACH`) and explicitly label productivity savings as **`EST. ROI`** with `is_estimate: true` and the assumed baseline (`20s/row`) inside JSON, Markdown, and HTML outputs.
- **Consequences:** Keeps executive reporting credible and defensible during technical interviews.

## ADR-011: Bounded-Memory Chunked CSV Processing with Cross-Chunk PK Tracking
- **Context:** Loading very large CSV files fully into RAM can fail at 10×–100× scale, yet naive chunking breaks row numbers and misses duplicate IDs across chunk boundaries.
- **Decision:** Implement `iter_csv_chunks()` with `--chunk-size` and thread a shared `seen_ids` dictionary + cumulative `row_number_offset` and `row_index_offset` across chunks.
- **Consequences:** Chunked runs match in-memory results row-for-row (verified by automated parity test) while keeping per-chunk DataFrame memory bounded.
