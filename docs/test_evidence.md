# Test, Validation & Benchmark Evidence

All evidence below was captured from actual executions on **Python 3.14.6 (Windows)**.

---

## 1. Automated Test Suite & Coverage (`pytest --cov=datakit --cov-report=term-missing`)

**Result:** `19 passed in 3.33s` — **Total Branch + Line Coverage: 92.67%** (threshold: `85.0%`).

```text
Name                           Stmts   Miss Branch BrPart  Cover   Missing
--------------------------------------------------------------------------
src\datakit\__init__.py            4      0      0      0   100%
src\datakit\__main__.py           66      1     10      1    97%   184
src\datakit\config.py             93      5     32      6    91%   49, 82->89, 87, 110, 127, 178
src\datakit\exceptions.py         23      1      2      1    92%   20
src\datakit\logging_setup.py      48      0      6      1    98%   36->42
src\datakit\pipeline.py           43      5      4      1    87%   51-56
src\datakit\reader.py            130     15     52      8    87%   59, 71, 76-77, 94, 100, 128-138, 171, 193, 197
src\datakit\reporter.py          122      3     34      7    94%   133->146, 146->159, 159->176, 200, 206, 221, 455->468
src\datakit\schemas.py            59      4     14      2    92%   43, 47, 129, 157
src\datakit\transformer.py        83      3     50      5    92%   70->72, 96->98, 107-108, 121->128, 126
src\datakit\validator.py         174      5     70      6    95%   99, 120, 130, 138, 160, 303->218
--------------------------------------------------------------------------
TOTAL                            845     42    274     38    93%
Required test coverage of 85.0% reached. Total coverage: 92.67%
============================= 19 passed in 3.33s ==============================
```

### Real Bug Caught by Testing During Build
1. **Pandas duplicate header deduplication:** `pd.read_csv()` silently renames `order_id,order_id` to `order_id,order_id.1` before DataFrame column checks run. Caught by `test_malformed_csv_headers_and_corrupt_json` and fixed by validating raw CSV headers with `csv.reader` before invoking pandas.
2. **Global `.env` mutation:** `load_dotenv()` mutated process `os.environ` across sequential runs. Caught by integration tests and replaced with `dotenv_values()` so `.env` files are loaded into an isolated local dictionary.
3. **Non-ASCII accent in synthetic email generation:** The validator caught `INVALID_EMAIL` on generated rows containing `García` inside email addresses. Fixed in `scripts/generate_sample_data.py` via `unicodedata` ASCII slugging for email addresses while preserving Unicode accents inside `customer_name` / `full_name`.

---

## 2. Ground-Truth Defect Recall Verification

Validated by `tests/test_integration_cli.py` against `input/expected_defects.json` (`seed=42`).

### 2.1 `input/orders.csv` (1,000 rows)
- **Run ID:** `20261221-163555-80ddae`
- **Passed (Clean):** `920` (`92.00%`)
- **Failed (Rejected):** `80` (`88` total rule violations — 4 multi-error rows counted **once** each)
- **Row Accounting Invariant (`total == passed + failed`):** `PASS` (`1000 == 920 + 80`)
- **Quality Score Before -> After:** `92.00%` -> `100.00%`
- **Runtime:** `215.02 ms` (estimated `333.3 min` manual effort saved at `20 s/row`)
- **Ground-Truth Recall:** **100.0%** (exact row-by-row error-code match)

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

### 2.2 `input/customers.json` (250 records)
- **Run ID:** `20261221-163557-7e8e41`
- **Passed (Clean):** `225` (`90.00%`)
- **Failed (Rejected):** `25` (`27` total rule violations)
- **Row Accounting Invariant (`total == passed + failed`):** `PASS` (`250 == 225 + 25`)
- **Quality Score Before -> After:** `90.00%` -> `100.00%`
- **Runtime:** `76.65 ms` (estimated `83.3 min` manual effort saved at `20 s/row`)
- **Ground-Truth Recall:** **100.0%** (exact row-by-row error-code match)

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

---

## 3. Graceful CLI Error Handling Evidence

| Test Fixture | Exit Code | Output Message |
| :--- | :---: | :--- |
| `input/empty_sample.csv` | `3` | `Error: Input file is empty (0 bytes): input\empty_sample.csv` + Hint |
| `input/corrupt_sample.json` | `3` | `Error: Invalid JSON syntax in input\corrupt_sample.json at line 1, column 50: Expecting property name enclosed in double quotes` + Hint |
| `input/missing_columns.csv` | `4` | `Error: Missing required column(s) for schema 'orders': customer_email, quantity, unit_price, amount, status` + Hint |
| `input/orders.csv --strict` | `5` | Reports written cleanly + non-zero exit code for CI/CD enforcement |
| Missing file / unsupported extension | `2` | Clear error message + Hint (verified in `test_cli_exit_codes_for_strict_and_bad_inputs`) |

---

## 4. Throughput Benchmark (`scripts/benchmark.py`)

Measured end-to-end (`read -> validate -> transform -> report`) with synthetic `orders` CSV datasets:

| Rows | Duration (ms) | Throughput (rows/sec) | Passed | Failed |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 144.71 | 6,910 | 950 | 50 |
| 10,000 | 998.34 | 10,017 | 9,500 | 500 |
| 50,000 | 4,393.36 | 11,381 | 47,500 | 2,500 |

---

## 5. Archived Evidence Files

- Orders outputs: `output/clean.csv`, `output/clean.json`, `output/exceptions.csv`, `output/exceptions.json`, `output/summary.json`, `output/summary.md`, `output/report.html`
- Customers outputs: `output/clean_customers.csv`, `output/clean_customers.json`, `output/customers_summary.json`, `output/customers_summary.md`, `output/customers_report.html`, `exceptions/customers_errors.csv`, `exceptions/customers_errors.json`
- Runtime audit log: `logs/application.log` (local, gitignored)
