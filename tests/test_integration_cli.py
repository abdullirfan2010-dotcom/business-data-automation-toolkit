"""End-to-end CLI and ground-truth defect recall integration tests."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from datakit.__main__ import main

ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT / "input"


def test_orders_dataset_achieves_100_percent_defect_recall(tmp_path: Path) -> None:
    orders_csv = INPUT_DIR / "orders.csv"
    manifest_path = INPUT_DIR / "expected_defects.json"
    if not orders_csv.exists() or not manifest_path.exists():
        raise AssertionError("Sample datasets missing — run scripts/generate_sample_data.py")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))["orders"]
    out_dir = tmp_path / "orders_out"

    exit_code = main(
        [
            str(orders_csv),
            "--out",
            str(out_dir),
            "--log-dir",
            str(tmp_path / "logs"),
            "--format",
            "both",
            "--html-report",
            "--md-summary",
        ]
    )
    assert exit_code == 0

    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["total_rows"] == manifest["total_rows"]
    assert summary["passed_rows"] == manifest["expected_passed_rows"]
    assert summary["failed_rows"] == manifest["expected_failed_rows"]
    assert summary["invariants_verified"]["total_eq_passed_plus_failed"] is True
    assert summary["total_rows"] == summary["passed_rows"] + summary["failed_rows"]
    assert summary["quality_score_after_pct"] == 100.0

    # Verify EVERY intentionally injected defect was caught with exact expected error codes.
    exc_df = pd.read_csv(out_dir / "exceptions.csv", dtype=str)
    actual_by_row: dict[int, set[str]] = {}
    for _, rec in exc_df.iterrows():
        rn = int(rec["row_number"])
        actual_by_row.setdefault(rn, set()).add(str(rec["error_code"]))

    expected_by_row = {
        int(d["row_number"]): set(d["expected_codes"]) for d in manifest["defects"]
    }
    assert actual_by_row == expected_by_row

    # Verify all requested artifacts exist.
    for filename in (
        "clean.csv",
        "clean.json",
        "exceptions.csv",
        "exceptions.json",
        "summary.json",
        "summary.md",
        "report.html",
    ):
        assert (out_dir / filename).exists(), f"Missing artifact: {filename}"


def test_customers_json_achieves_100_percent_defect_recall(tmp_path: Path) -> None:
    customers_json = INPUT_DIR / "customers.json"
    manifest = json.loads((INPUT_DIR / "expected_defects.json").read_text(encoding="utf-8"))[
        "customers"
    ]
    out_dir = tmp_path / "cust_out"
    exc_dir = tmp_path / "cust_exc"

    exit_code = main(
        [
            str(customers_json),
            "--out",
            str(out_dir),
            "--exceptions-dir",
            str(exc_dir),
            "--prefix",
            "customers",
            "--format",
            "both",
            "--log-dir",
            str(tmp_path / "logs"),
        ]
    )
    assert exit_code == 0

    summary = json.loads((out_dir / "customers_summary.json").read_text(encoding="utf-8"))
    assert summary["schema"] == "customers"
    assert summary["total_rows"] == manifest["total_rows"]
    assert summary["passed_rows"] == manifest["expected_passed_rows"]
    assert summary["failed_rows"] == manifest["expected_failed_rows"]
    assert (exc_dir / "customers_errors.json").exists()
    assert (out_dir / "clean_customers.json").exists()

    actual_exc = json.loads((exc_dir / "customers_errors.json").read_text(encoding="utf-8"))
    actual_by_row: dict[int, set[str]] = {}
    for rec in actual_exc:
        actual_by_row.setdefault(int(rec["row_number"]), set()).add(str(rec["error_code"]))
    expected_by_row = {
        int(d["row_number"]): set(d["expected_codes"]) for d in manifest["defects"]
    }
    assert actual_by_row == expected_by_row


def test_cli_exit_codes_for_strict_and_bad_inputs(tmp_path: Path) -> None:
    logs_dir = str(tmp_path / "logs")
    out_dir = str(tmp_path / "out")

    # Strict mode returns exit code 5 when invalid rows exist (reports still written).
    assert (
        main([str(INPUT_DIR / "orders.csv"), "--out", out_dir, "--log-dir", logs_dir, "--strict"])
        == 5
    )
    assert (Path(out_dir) / "summary.json").exists()

    # Missing file -> exit code 2
    assert main([str(tmp_path / "missing.csv"), "--out", out_dir, "--log-dir", logs_dir]) == 2

    # Empty CSV -> exit code 3
    assert (
        main([str(INPUT_DIR / "empty_sample.csv"), "--out", out_dir, "--log-dir", logs_dir]) == 3
    )

    # Corrupt JSON -> exit code 3
    assert (
        main([str(INPUT_DIR / "corrupt_sample.json"), "--out", out_dir, "--log-dir", logs_dir])
        == 3
    )

    # Missing required columns -> exit code 4
    assert (
        main([str(INPUT_DIR / "missing_columns.csv"), "--out", out_dir, "--log-dir", logs_dir])
        == 4
    )


def test_clean_file_and_html_xss_escaping(tmp_path: Path) -> None:
    clean_csv = tmp_path / "all_good.csv"
    clean_csv.write_text(
        "order_id,customer_name,customer_email,order_date,quantity,unit_price,amount,status\n"
        "ORD-1,Ali Khan,ali@example.com,2026-05-01,2,10.00,20.00,paid\n"
        "ORD-2,<script>alert(1)</script>,not-an-email,2026-05-01,1,5.00,5.00,paid\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "xss_out"
    code = main(
        [
            str(clean_csv),
            "--out",
            str(out_dir),
            "--log-dir",
            str(tmp_path / "logs"),
            "--html-report",
        ]
    )
    assert code == 0

    perfect_csv = tmp_path / "perfect.csv"
    perfect_csv.write_text(
        "order_id,customer_name,customer_email,order_date,quantity,unit_price,amount,status\n"
        "ORD-1,Ali Khan,ali@example.com,2026-05-01,2,10.00,20.00,paid\n",
        encoding="utf-8",
    )
    perfect_out = tmp_path / "perfect_out"
    assert (
        main([str(perfect_csv), "--out", str(perfect_out), "--log-dir", str(tmp_path / "logs")])
        == 0
    )
    exc_df = pd.read_csv(perfect_out / "exceptions.csv")
    assert exc_df.empty
    assert list(exc_df.columns) == [
        "row_number",
        "record_id",
        "column",
        "error_code",
        "reason",
        "original_value",
    ]

    html_content = (out_dir / "report.html").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html_content
