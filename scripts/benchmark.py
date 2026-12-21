"""Throughput benchmark comparing in-memory vs chunked CSV processing across 1k–50k rows."""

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
    configs = (
        (1_000, 0),
        (10_000, 0),
        (10_000, 2_500),
        (50_000, 0),
        (50_000, 5_000),
    )
    print(
        f"{'Rows':>10} | {'Mode':>10} | {'Chunk':>6} | {'Duration (ms)':>14} | {'Rows/sec':>11} | {'Passed':>7} | {'Failed':>6}"
    )
    print("-" * 80)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        cached_files: dict[int, Path] = {}
        for size, chunk_size in configs:
            if size not in cached_files:
                csv_path = tmp_dir / f"orders_{size}.csv"
                _write_synthetic_orders(csv_path, size)
                cached_files[size] = csv_path
            input_csv = cached_files[size]
            settings = Settings(
                output_dir=tmp_dir / f"out_{size}_{chunk_size}",
                log_dir=tmp_dir / f"logs_{size}_{chunk_size}",
                log_level="WARNING",
                chunk_size=chunk_size,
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
            mode = "chunked" if chunk_size > 0 else "in_memory"
            print(
                f"{size:>10,} | {mode:>10} | {chunk_size:>6,} | {elapsed_ms:>14.2f} | "
                f"{rps:>11,.0f} | {result.validation.passed_rows:>7,} | {result.validation.failed_rows:>6,}"
            )


if __name__ == "__main__":
    main()
