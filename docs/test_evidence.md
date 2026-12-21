# Test, Validation & Benchmark Evidence (`v1.1.0`)

All evidence below was captured from actual executions on **Python 3.14.6 (Windows)**.

---

## 1. Automated Test Suite & Coverage (`pytest --cov=datakit --cov-report=term-missing`)

**Result:** `23 passed in 10.17s` — **Total Branch + Line Coverage: 91.54%** (threshold: `85.0%`).

```text
Name                           Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------
src\datakit\__init__.py            4      0      0      0   100%
src\datakit\__main__.py           76      1     10      1    98%   222
src\datakit\config.py            115      3     36      4    95%   117->124, 122, 160, 231
src\datakit\exceptions.py         23      1      2      1    92%   20
src\datakit\logging_setup.py      48      0      6      1    98%   36->42
src\datakit\pipeline.py          125      8     30      5    92%   57-58, 61, 73, 126->129, 176-178, 189
src\datakit\reader.py            163     27     66     14    82%   60, 72, 77-78, 93, 98, 131-143, 176, 198, 202, 270, 272, 274, 278, 298, 308-311, 314
src\datakit\reporter.py          137      3     34      7    94%   208->221, 221->234, 234->251, 277, 283, 299, 558->571
src\datakit\schemas.py           138     14     46     11    86%   83, 87, 94, 100, 107, 112, 144, 162, 192->194, 198, 206, 215-216, 220, 269
src\datakit\transformer.py        87      4     58      6    92%   66->68, 92->94, 103-104, 117, 122->113, 126
src\datakit\validator.py         187      5     74      6    96%   109, 130, 140, 148, 170, 335->238
--------------------------------------------------------------------------
TOTAL                           1103     66    362     56    92%
Required test coverage of 85.0% reached. Total coverage: 91.54%
============================= 23 passed in 10.17s =============================
```

### Real Bugs Caught by Automated Testing During Development
1. **Pandas duplicate header deduplication:** `pd.read_csv()` silently renames `order_id,order_id` to `order_id,order_id.1`. Fixed by validating raw CSV headers with `csv.reader` first.
2. **Global `.env` mutation:** `load_dotenv()` mutated `os.environ` across sequential runs. Replaced with isolated `dotenv_values()`.
3. **Synthetic email bugs caught by our own validator:**
   - Non-ASCII accent (`García`) in generated `orders.csv` / `customers.json` emails → fixed with `unicodedata` ASCII slugging.
   - Trailing dot after slicing (`slug[:12]`) in generated `invoices.csv` emails → fixed with `.strip(".")`.

---

## 2. Ground-Truth Defect Recall Verification (All 3 Schemas = 100.0%)

Validated by `tests/test_integration_cli.py` against `input/expected_defects.json` (`seed=42`).

### 2.1 `input/orders.csv` (`orders v1.0.0`, 1,000 rows)
- **Run ID:** `20261221-172739-08f48c`
- **Passed (Clean):** `920` (`92.00%`) | **Failed:** `80` (`88` rule violations)
- **SLA Check (`>= 90.0%`):** `PASS` | **Row Invariant:** `PASS` (`1000 == 920 + 80`)
- **Runtime:** `394.14 ms` *(EST. ROI: ~333.3 min @ 20s/row baseline — estimate only)*
- **Manifest:** `output/run_manifest.json` | **Ground-Truth Recall:** **100.0%**

### 2.2 `input/customers.json` (`customers v1.0.0`, 250 records)
- **Run ID:** `20261221-172746-2496f6`
- **Passed (Clean):** `225` (`90.00%`) | **Failed:** `25` (`27` rule violations)
- **SLA Check (`>= 90.0%`):** `PASS` | **Row Invariant:** `PASS` (`250 == 225 + 25`)
- **Runtime:** `103.45 ms` *(EST. ROI: ~83.3 min @ 20s/row baseline — estimate only)*
- **Manifest:** `output/customers_manifest.json` | **Exceptions:** `exceptions/customers_errors.csv` & `.json`
- **Ground-Truth Recall:** **100.0%**

### 2.3 `input/invoices.csv` (`invoices v1.0.0` — Schema-as-Config proof, 200 rows)
- **Run ID:** `20261221-172750-a3630c`
- **Passed (Clean):** `180` (`90.00%`) | **Failed:** `20` (`20` rule violations: 5 `AMOUNT_MISMATCH`, 4 `INVALID_EMAIL`, 4 `INVALID_DATE`, 3 `NEGATIVE_AMOUNT`, 2 `INVALID_ENUM`, 1 `DUPLICATE_ID`, 1 `MISSING_REQUIRED`)
- **SLA Check (`>= 90.0%`):** `PASS` | **Row Invariant:** `PASS` (`200 == 180 + 20`)
- **Runtime:** `478.96 ms` *(EST. ROI: ~66.7 min @ 20s/row baseline — estimate only)*
- **Manifest:** `output/invoices_manifest.json` | **Exceptions:** `exceptions/invoices_errors.csv` & `.json`
- **Ground-Truth Recall:** **100.0%** — zero core Python code changed to add this dataset.

---

## 3. Advanced Upgrade Verification
- **Complete Exception Payload:** Verified `row_number`, `row_index`, `record_id`, `column`, `error_code`, `reason`, `original_value`, and `raw_payload` in both CSV and JSON exports.
- **Chunked CSV Parity & Cross-Chunk Deduplication:** `test_chunked_csv_matches_in_memory_and_detects_cross_chunk_duplicates` runs `input/orders.csv` with `--chunk-size 150` (7 chunks) and asserts identical `total_rows`, `passed_rows`, `failed_rows`, `error_breakdown_by_code`, `row_number`, `row_index`, and `error_code` vs in-memory execution.
- **Idempotency (`--skip-if-unchanged`):** `test_run_manifest_and_idempotent_skip_if_unchanged` confirms identical `run_id` when unchanged and fresh `run_id` + updated `SLA: BREACH` when `--sla-min-pass-rate` changes.

---

## 4. Graceful CLI Error Handling

| Test Fixture | Exit Code | Behavior |
| :--- | :---: | :--- |
| `input/empty_sample.csv` | `3` | Clean error message + hint, zero traceback |
| `input/corrupt_sample.json` | `3` | Exact JSON line/column error + hint |
| `input/missing_columns.csv` | `4` | Lists missing & found columns + hint |
| `input/orders.csv --strict` | `5` | Reports & manifest written + CI-friendly exit code |
| Missing file / unsupported extension | `2` | Clear error message + hint |

---

## 5. In-Memory vs. Chunked Throughput Benchmark (`scripts/benchmark.py`)

Measured end-to-end (`read -> validate -> transform -> report`) with synthetic `orders` CSV datasets:

| Rows | Mode | Chunk Size | Duration (ms) | Throughput (rows/sec) | Passed | Failed |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 1,000 | `in_memory` | 0 | 275.10 | 3,635 | 950 | 50 |
| 10,000 | `in_memory` | 0 | 2,422.78 | 4,127 | 9,500 | 500 |
| 10,000 | `chunked` | 2,500 | 1,442.68 | 6,932 | 9,500 | 500 |
| 50,000 | `in_memory` | 0 | 11,565.31 | 4,323 | 47,500 | 2,500 |
| 50,000 | `chunked` | 5,000 | 14,505.86 | 3,447 | 47,500 | 2,500 |

*(Note: `v1.1.0` captures full `raw_payload` dicts per exception record for remediation traceability, which accounts for extra serialization overhead relative to raw validation.)*
