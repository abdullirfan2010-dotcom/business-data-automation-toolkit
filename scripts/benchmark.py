"""Throughput benchmark to evaluate datakit performance across 1x–100x dataset sizes."""

from __future__ import annotations

import csv
import tempfile
import time
from datetime import date
from pathlib import Path

from datakit.config import Settings
from datakit.pipeline import run_pipeline


def _write_synthetic_orders(path: Path, n_rows: int) -> None:
    headers = [
        "order_id",
        "customer_name",
        "customer_email",
        "order_date",
        "quantity",
        "unit_price",
        "amount",
        "status",
        "currency",
    ]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for i in range(1, n_rows + 1):
            if i % 20 == 0:
                writer.writerow(
                    [f"ORD-{i:06d}", "Test User", "bad-email", "2026-03-01", "2", "10.00", "20.00", "paid", "USD"]
                )
            else:
                writer.writerow(
                    [f"ORD-{i:06d}", "Ayesha Khan", f"user{i}@example.com", "2026-03-01", "2", "15.50", "31.00", "paid", "USD"]
                )


def main() -> None:
    sizes = (1_000, 10_000, 50_000)
    print(f"{'Rows':>10} | {'Duration (ms)':>14} | {'Rows/sec':>12} | {'Passed':>8} | {'Failed':>8}")
    print("-" * 64)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for size in sizes:
            input_csv = tmp_dir / f"orders_{size}.csv"
            _write_synthetic_orders(input_csv, size)
            settings = Settings(
                output_dir=tmp_dir / f"out_{size}",
                log_dir=tmp_dir / f"logs_{size}",
                log_level="WARNING",
            )
            start = time.perf_counter()
            result = run_pipeline(
                input_csv,
                settings=settings,
                reference_date=date(2026, 6, 15),
                configure_logger=False,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            rps = size / (elapsed_ms / 1000.0)
            print(
                f"{size:>10,} | {elapsed_ms:>14.2f} | {rps:>12,.0f} | "
                f"{result.validation.passed_rows:>8,} | {result.validation.failed_rows:>8,}"
            )


if __name__ == "__main__":
    main()
