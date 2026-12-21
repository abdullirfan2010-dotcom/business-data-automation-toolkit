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
        "row_index",
        "record_id",
        "column",
        "error_code",
        "reason",
        "original_value",
        "raw_payload",
    ]

    html_content = (out_dir / "report.html").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html_content
    assert "EST. ROI" in html_content


def test_invoices_schema_as_config_100_percent_recall(tmp_path: Path) -> None:
    invoices_csv = INPUT_DIR / "invoices.csv"
    manifest = json.loads((INPUT_DIR / "expected_defects.json").read_text(encoding="utf-8"))[
        "invoices"
    ]
    out_dir = tmp_path / "inv_out"

    exit_code = main(
        [
            str(invoices_csv),
            "--out",
            str(out_dir),
            "--prefix",
            "invoices",
            "--format",
            "both",
            "--sla-min-pass-rate",
            "95.0",
            "--log-dir",
            str(tmp_path / "logs"),
            "--md-summary",
            "--html-report",
        ]
    )
    assert exit_code == 0

    summary = json.loads((out_dir / "invoices_summary.json").read_text(encoding="utf-8"))
    assert summary["schema"] == "invoices"
    assert summary["schema_version"] == "1.0.0"
    assert summary["total_rows"] == manifest["total_rows"]
    assert summary["passed_rows"] == manifest["expected_passed_rows"]
    assert summary["failed_rows"] == manifest["expected_failed_rows"]
    # 90% pass rate vs 95% SLA target -> BREACH
    assert summary["sla_calibration"]["sla_status"] == "BREACH"
    assert summary["productivity_estimate"]["is_estimate"] is True

    actual_exc = json.loads((out_dir / "invoices_errors.json").read_text(encoding="utf-8"))
    assert "row_index" in actual_exc[0]
    assert isinstance(actual_exc[0]["raw_payload"], dict)
    assert "invoice_id" in actual_exc[0]["raw_payload"]

    actual_by_row: dict[int, set[str]] = {}
    for rec in actual_exc:
        actual_by_row.setdefault(int(rec["row_number"]), set()).add(str(rec["error_code"]))
    expected_by_row = {
        int(d["row_number"]): set(d["expected_codes"]) for d in manifest["defects"]
    }
    assert actual_by_row == expected_by_row


def test_chunked_csv_matches_in_memory_and_detects_cross_chunk_duplicates(tmp_path: Path) -> None:
    orders_csv = INPUT_DIR / "orders.csv"
    mem_out = tmp_path / "mem_out"
    chunk_out = tmp_path / "chunk_out"
    logs_dir = str(tmp_path / "logs")

    assert main([str(orders_csv), "--out", str(mem_out), "--log-dir", logs_dir]) == 0
    assert (
        main([str(orders_csv), "--out", str(chunk_out), "--chunk-size", "150", "--log-dir", logs_dir])
        == 0
    )

    mem_sum = json.loads((mem_out / "summary.json").read_text(encoding="utf-8"))
    chunk_sum = json.loads((chunk_out / "summary.json").read_text(encoding="utf-8"))
    assert chunk_sum["processing_mode"] == "chunked"
    assert chunk_sum["chunks_processed"] == 7  # 1000 rows / 150
    assert chunk_sum["total_rows"] == mem_sum["total_rows"]
    assert chunk_sum["passed_rows"] == mem_sum["passed_rows"]
    assert chunk_sum["failed_rows"] == mem_sum["failed_rows"]
    assert chunk_sum["error_breakdown_by_code"] == mem_sum["error_breakdown_by_code"]

    # Confirm exact row_index and cross-chunk duplicate ID parity
    mem_exc = pd.read_csv(mem_out / "exceptions.csv", dtype=str)
    chunk_exc = pd.read_csv(chunk_out / "exceptions.csv", dtype=str)
    assert mem_exc[["row_number", "row_index", "error_code"]].equals(
        chunk_exc[["row_number", "row_index", "error_code"]]
    )


def test_run_manifest_and_idempotent_skip_if_unchanged(tmp_path: Path) -> None:
    orders_csv = INPUT_DIR / "orders.csv"
    out_dir = tmp_path / "idem_out"
    logs_dir = str(tmp_path / "logs")

    assert (
        main([str(orders_csv), "--out", str(out_dir), "--log-dir", logs_dir, "--skip-if-unchanged"])
        == 0
    )
    manifest_path = out_dir / "run_manifest.json"
    assert manifest_path.exists()
    first = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(first["input_sha256"]) == 64
    assert len(first["config_sha256"]) == 64
    assert first["invariants_ok"] is True

    # Re-run unchanged -> must keep the exact same run_id (skipped cleanly)
    assert (
        main([str(orders_csv), "--out", str(out_dir), "--log-dir", logs_dir, "--skip-if-unchanged"])
        == 0
    )
    second = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert second["run_id"] == first["run_id"]

    # Change config (SLA threshold) -> must trigger fresh run with new run_id
    assert (
        main(
            [
                str(orders_csv),
                "--out",
                str(out_dir),
                "--log-dir",
                logs_dir,
                "--sla-min-pass-rate",
                "95.0",
                "--skip-if-unchanged",
            ]
        )
        == 0
    )
    third = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert third["run_id"] != first["run_id"]
    assert third["sla_status"] == "BREACH"
