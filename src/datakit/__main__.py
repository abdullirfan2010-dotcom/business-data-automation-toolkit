"""Command-line interface for datakit (`python -m datakit <file> --out <dir>`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from datakit.config import load_settings
from datakit.exceptions import DataKitError
from datakit.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="datakit",
        description=(
            "Business Data Automation Toolkit — validate, clean, transform, "
            "and audit CSV/JSON business datasets."
        ),
    )
    parser.add_argument(
        "input_file",
        help="Path to the input CSV or JSON file to process.",
    )
    parser.add_argument(
        "--out",
        dest="output_dir",
        default=None,
        help="Directory for clean output and summary reports (default: from .env or 'output/').",
    )
    parser.add_argument(
        "--exceptions-dir",
        default=None,
        help="Optional separate directory for exception reports (default: same as --out unless set in .env).",
    )
    parser.add_argument(
        "--schema",
        choices=("auto", "orders", "customers"),
        default=None,
        help="Dataset schema profile to apply (default: auto-detect).",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("csv", "json", "both"),
        default="csv",
        help="Output format for clean dataset and exception report (default: csv).",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="Optional filename prefix (e.g., 'orders' produces clean_orders.csv, orders_errors.csv).",
    )
    parser.add_argument(
        "--strict",
        dest="strict_mode",
        action="store_true",
        default=None,
        help="Return exit code 5 if any row fails validation (reports are still written).",
    )
    parser.add_argument(
        "--allow-future-dates",
        action="store_true",
        default=None,
        help="Allow dates after today instead of flagging them as FUTURE_DATE.",
    )
    parser.add_argument(
        "--log-level",
        choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        default=None,
        help="Logging verbosity level (default: from .env or INFO).",
    )
    parser.add_argument(
        "--log-dir",
        default=None,
        help="Directory where application.log is written (default: from .env or 'logs/').",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=None,
        help="Optional path to a custom .env configuration file.",
    )
    parser.add_argument(
        "--html-report",
        dest="write_html_report",
        action="store_true",
        default=False,
        help="Also generate a self-contained executive HTML dashboard (report.html).",
    )
    parser.add_argument(
        "--md-summary",
        dest="write_md_summary",
        action="store_true",
        default=False,
        help="Also generate a Markdown run summary (summary.md).",
    )
    parser.add_argument(
        "--no-mask-pii",
        dest="mask_pii",
        action="store_false",
        default=None,
        help="Disable email redaction in log output.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="datakit 1.0.0",
    )
    return parser


def _print_summary(result_summary: dict, artifacts) -> None:
    prod = result_summary["productivity_estimate"]
    print("")
    print("=" * 64)
    print(f"DataKit Run Complete | run_id={result_summary['run_id']}")
    print("-" * 64)
    print(f"Schema         : {result_summary['schema']}")
    print(f"Total Rows     : {result_summary['total_rows']:,}")
    print(f"Passed (Clean) : {result_summary['passed_rows']:,} ({result_summary['pass_rate_pct']:.2f}%)")
    print(
        f"Failed Rows    : {result_summary['failed_rows']:,} "
        f"({result_summary['total_errors']:,} total rule violations)"
    )
    print(
        f"Invariant Check: {'PASS' if result_summary['invariants_verified']['total_eq_passed_plus_failed'] else 'FAIL'} "
        "(total == passed + failed)"
    )
    print(
        f"Runtime        : {result_summary['duration_ms']:.2f} ms "
        f"(est. {prod['estimated_manual_minutes']:.1f} min manual saved)"
    )
    if result_summary["error_breakdown_by_code"]:
        print("-" * 64)
        print("Top Error Codes:")
        for code, count in result_summary["error_breakdown_by_code"].items():
            print(f"  - {code:<20} {count:>5}")
    print("-" * 64)
    print(f"Clean output   : {', '.join(str(p) for p in artifacts.clean_files)}")
    print(f"Exceptions     : {', '.join(str(p) for p in artifacts.exception_files)}")
    print(f"Summary JSON   : {artifacts.summary_json}")
    if artifacts.summary_md:
        print(f"Summary MD     : {artifacts.summary_md}")
    if artifacts.html_report:
        print(f"HTML Report    : {artifacts.html_report}")
    print("=" * 64)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    overrides = {
        "output_dir": args.output_dir,
        "exceptions_dir": args.exceptions_dir,
        "schema": args.schema,
        "output_format": args.output_format,
        "strict_mode": args.strict_mode,
        "allow_future_dates": args.allow_future_dates,
        "log_level": args.log_level,
        "log_dir": args.log_dir,
        "write_html_report": args.write_html_report,
        "write_md_summary": args.write_md_summary,
        "mask_pii": args.mask_pii,
    }

    try:
        settings = load_settings(env_file=args.env_file, overrides=overrides)
        result = run_pipeline(args.input_file, settings=settings, prefix=args.prefix)
        _print_summary(result.artifacts.summary_data, result.artifacts)
        return 0
    except DataKitError as exc:
        print(exc.format_user_message(), file=sys.stderr)
        return exc.exit_code
    except Exception as exc:  # pragma: no cover - defensive top-level guard
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
