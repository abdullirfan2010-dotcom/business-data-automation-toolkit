"""Bundle real datakit pipeline outputs into the React dashboard's public data JSON.

Run this script after any `python -m datakit ...` run so the Obsidian & Electric Violet
dashboard always reflects the latest real pipeline outputs, manifests, and schemas.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
EXCEPTIONS_DIR = ROOT / "exceptions"
SCHEMAS_DIR = ROOT / "schemas"
DEST_PATH = ROOT / "meridian" / "public" / "data" / "dashboard_data.json"

DATASET_SPECS = (
    {
        "key": "orders",
        "label": "Orders",
        "summary": OUTPUT_DIR / "summary.json",
        "manifest": OUTPUT_DIR / "run_manifest.json",
        "clean": OUTPUT_DIR / "clean.json",
        "exceptions": OUTPUT_DIR / "exceptions.json",
        "schema": SCHEMAS_DIR / "orders.json",
    },
    {
        "key": "customers",
        "label": "Customers",
        "summary": OUTPUT_DIR / "customers_summary.json",
        "manifest": OUTPUT_DIR / "customers_manifest.json",
        "clean": OUTPUT_DIR / "clean_customers.json",
        "exceptions": EXCEPTIONS_DIR / "customers_errors.json",
        "schema": SCHEMAS_DIR / "customers.json",
    },
    {
        "key": "invoices",
        "label": "Invoices",
        "summary": OUTPUT_DIR / "invoices_summary.json",
        "manifest": OUTPUT_DIR / "invoices_manifest.json",
        "clean": OUTPUT_DIR / "clean_invoices.json",
        "exceptions": EXCEPTIONS_DIR / "invoices_errors.json",
        "schema": SCHEMAS_DIR / "invoices.json",
    },
)


def _read_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing required datakit output file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    datasets: list[dict[str, Any]] = []
    for spec in DATASET_SPECS:
        summary = _read_json(spec["summary"])
        manifest = _read_json(spec["manifest"])
        clean_rows = _read_json(spec["clean"])
        exception_rows = _read_json(spec["exceptions"])
        schema = _read_json(spec["schema"])

        datasets.append(
            {
                "key": spec["key"],
                "label": spec["label"],
                "summary": summary,
                "manifest": manifest,
                "schema": schema,
                "clean_rows": clean_rows,
                "exceptions": exception_rows,
            }
        )

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "toolkit_version": datasets[0]["summary"].get("toolkit_version", "1.1.0"),
        "datasets": datasets,
    }

    DEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEST_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    total_rows = sum(d["summary"]["total_rows"] for d in datasets)
    total_passed = sum(d["summary"]["passed_rows"] for d in datasets)
    total_failed = sum(d["summary"]["failed_rows"] for d in datasets)
    total_errors = sum(d["summary"]["total_errors"] for d in datasets)
    size_kb = DEST_PATH.stat().st_size / 1024.0
    print(
        f"Synced {len(datasets)} real datasets -> {DEST_PATH} ({size_kb:.1f} KB) | "
        f"total={total_rows}, passed={total_passed}, failed={total_failed}, errors={total_errors}"
    )


if __name__ == "__main__":
    main()
