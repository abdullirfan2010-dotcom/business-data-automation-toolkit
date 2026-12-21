"""Output report generation: clean datasets, exception logs, JSON, Markdown, and HTML."""

from __future__ import annotations

import html
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from datakit.validator import ValidationResult

logger = logging.getLogger("datakit.reporter")

EXCEPTION_COLUMNS = (
    "row_number",
    "record_id",
    "column",
    "error_code",
    "reason",
    "original_value",
)


@dataclass(frozen=True)
class ReportArtifacts:
    """File paths written by the reporter for a completed run."""

    clean_files: tuple[Path, ...]
    exception_files: tuple[Path, ...]
    summary_json: Path
    summary_md: Path | None
    html_report: Path | None
    summary_data: dict[str, Any]


def _build_summary_dict(
    *,
    run_id: str,
    input_path: Path,
    file_format: str,
    encoding: str,
    validation: ValidationResult,
    duration_ms: float,
    manual_seconds_per_row: float,
    clean_files: list[Path],
    exception_files: list[Path],
    log_path: Path | None,
) -> dict[str, Any]:
    total = validation.total_rows
    passed = validation.passed_rows
    failed = validation.failed_rows
    pass_rate = round((passed / total) * 100.0, 2) if total > 0 else 0.0
    quality_after = 100.0 if passed > 0 else 0.0

    manual_seconds = round(total * manual_seconds_per_row, 2)
    actual_seconds = duration_ms / 1000.0
    speedup = round(manual_seconds / actual_seconds, 1) if actual_seconds > 0 else 0.0
    time_saved_pct = (
        round(max(0.0, (1.0 - (actual_seconds / manual_seconds)) * 100.0), 4)
        if manual_seconds > 0
        else 0.0
    )

    return {
        "run_id": run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input_file": str(input_path),
        "file_format": file_format,
        "encoding": encoding,
        "schema": validation.schema.name,
        "duration_ms": round(duration_ms, 2),
        "total_rows": total,
        "passed_rows": passed,
        "failed_rows": failed,
        "total_errors": len(validation.exceptions),
        "pass_rate_pct": pass_rate,
        "quality_score_before_pct": pass_rate,
        "quality_score_after_pct": quality_after,
        "error_breakdown_by_code": validation.error_counts_by_code,
        "error_breakdown_by_column": validation.error_counts_by_column,
        "productivity_estimate": {
            "assumed_manual_seconds_per_row": manual_seconds_per_row,
            "estimated_manual_minutes": round(manual_seconds / 60.0, 2),
            "automated_seconds": round(actual_seconds, 4),
            "estimated_time_saved_pct": time_saved_pct,
            "estimated_speedup_factor": speedup,
        },
        "invariants_verified": {
            "total_eq_passed_plus_failed": validation.invariants_ok,
        },
        "output_files": {
            "clean": [str(p) for p in clean_files],
            "exceptions": [str(p) for p in exception_files],
            "log": str(log_path) if log_path else None,
        },
    }


def _render_markdown_summary(summary: dict[str, Any], validation: ValidationResult) -> str:
    lines = [
        f"# DataKit Run Summary — `{summary['run_id']}`",
        "",
        f"- **Generated (UTC):** {summary['timestamp_utc']}",
        f"- **Input File:** `{summary['input_file']}` ({summary['file_format'].upper()}, `{summary['encoding']}`)",
        f"- **Schema:** `{summary['schema']}`",
        f"- **Processing Time:** {summary['duration_ms']:.2f} ms",
        "",
        "## Core Metrics",
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        f"| Total Rows | {summary['total_rows']:,} |",
        f"| Passed (Clean) Rows | {summary['passed_rows']:,} |",
        f"| Failed (Rejected) Rows | {summary['failed_rows']:,} |",
        f"| Total Rule Violations | {summary['total_errors']:,} |",
        f"| Quality Score — Before | {summary['quality_score_before_pct']:.2f}% |",
        f"| Quality Score — After (`clean` output) | {summary['quality_score_after_pct']:.2f}% |",
        f"| Row Accounting Invariant (`total == passed + failed`) | {'PASS' if validation.invariants_ok else 'FAIL'} |",
        "",
        "## Productivity Impact (Before vs. After)",
        "",
        f"- Assumed manual review rate: {summary['productivity_estimate']['assumed_manual_seconds_per_row']:g} s/row",
        f"- Estimated manual effort: **{summary['productivity_estimate']['estimated_manual_minutes']:.2f} minutes**",
        f"- Automated runtime: **{summary['productivity_estimate']['automated_seconds']:.4f} seconds** (~{summary['productivity_estimate']['estimated_speedup_factor']:,.1f}x faster)",
        "",
    ]

    if summary["error_breakdown_by_code"]:
        lines.extend(
            [
                "## Error Breakdown by Code",
                "",
                "| Error Code | Count |",
                "| :--- | ---: |",
            ]
        )
        for code, count in summary["error_breakdown_by_code"].items():
            lines.append(f"| `{code}` | {count:,} |")
        lines.append("")

    if summary["error_breakdown_by_column"]:
        lines.extend(
            [
                "## Error Breakdown by Column",
                "",
                "| Column | Count |",
                "| :--- | ---: |",
            ]
        )
        for col, count in summary["error_breakdown_by_column"].items():
            lines.append(f"| `{col}` | {count:,} |")
        lines.append("")

    if validation.exceptions:
        lines.extend(
            [
                "## Sample Exceptions (first 10)",
                "",
                "| Row | Record ID | Column | Error Code | Reason | Original Value |",
                "| ---: | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for exc in validation.exceptions[:10]:
            safe_val = exc.original_value.replace("|", "\\|").replace("\n", " ")
            safe_reason = exc.reason.replace("|", "\\|")
            lines.append(
                f"| {exc.row_number} | `{exc.record_id}` | `{exc.column}` | `{exc.error_code}` | {safe_reason} | `{safe_val}` |"
            )
        lines.append("")

    return "\n".join(lines)


def _render_html_report(summary: dict[str, Any], validation: ValidationResult) -> str:
    esc = html.escape
    total = summary["total_rows"]
    passed = summary["passed_rows"]
    failed = summary["failed_rows"]
    pass_pct = summary["pass_rate_pct"]
    fail_pct = round(100.0 - pass_pct, 2) if total > 0 else 0.0

    max_code_count = max(summary["error_breakdown_by_code"].values(), default=1)
    code_bars_html = ""
    if summary["error_breakdown_by_code"]:
        for code, count in summary["error_breakdown_by_code"].items():
            width = max(4.0, (count / max_code_count) * 100.0)
            code_bars_html += (
                f'<div class="bar-row">'
                f'<div class="bar-label">{esc(code)}</div>'
                f'<div class="bar-track"><div class="bar-fill" style="width:{width:.1f}%"></div></div>'
                f'<div class="bar-count">{count}</div>'
                f"</div>"
            )
    else:
        code_bars_html = '<p class="muted">Zero errors detected — dataset passed all rules.</p>'

    col_rows_html = ""
    for col, count in summary["error_breakdown_by_column"].items():
        col_rows_html += f"<tr><td><code>{esc(col)}</code></td><td class='num'>{count}</td></tr>"
    if not col_rows_html:
        col_rows_html = "<tr><td colspan='2' class='muted'>No failing columns.</td></tr>"

    exc_rows_html = ""
    for exc in validation.exceptions[:50]:
        exc_rows_html += (
            "<tr>"
            f"<td class='num'>{exc.row_number}</td>"
            f"<td><code>{esc(exc.record_id)}</code></td>"
            f"<td><code>{esc(exc.column)}</code></td>"
            f"<td><span class='badge'>{esc(exc.error_code)}</span></td>"
            f"<td>{esc(exc.reason)}</td>"
            f"<td><code>{esc(exc.original_value)}</code></td>"
            "</tr>"
        )
    if not exc_rows_html:
        exc_rows_html = "<tr><td colspan='6' class='muted'>No exceptions recorded.</td></tr>"

    truncated_note = ""
    if len(validation.exceptions) > 50:
        truncated_note = (
            f"<p class='muted'>Showing first 50 of {len(validation.exceptions):,} total exceptions. "
            "See the full CSV/JSON exception report for every record.</p>"
        )

    invariant_label = "VERIFIED" if validation.invariants_ok else "FAILED"
    invariant_cls = "ok" if validation.invariants_ok else "err"
    prod = summary["productivity_estimate"]

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DataKit Report — {esc(summary['run_id'])}</title>
<style>
  :root {{
    --bg: #f4f6f9;
    --card: #ffffff;
    --text: #111827;
    --muted: #6b7280;
    --border: #e5e7eb;
    --accent: #0f766e;
    --accent-soft: #ccfbf1;
    --danger: #dc2626;
    --danger-soft: #fee2e2;
    --ok: #15803d;
    --ok-soft: #dcfce7;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 32px 20px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }}
  .container {{ max-width: 1120px; margin: 0 auto; }}
  header {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 12px;
    margin-bottom: 24px;
  }}
  h1 {{ margin: 0; font-size: 1.65rem; letter-spacing: -0.02em; }}
  .subtitle {{ color: var(--muted); font-size: 0.9rem; margin-top: 4px; }}
  .pill {{
    display: inline-block;
    padding: 4px 12px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
  }}
  .pill.ok {{ background: var(--ok-soft); color: var(--ok); }}
  .pill.err {{ background: var(--danger-soft); color: var(--danger); }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 16px;
    margin-bottom: 20px;
  }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 18px 20px;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
  }}
  .kpi-label {{ font-size: 0.8rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi-value {{ font-size: 1.9rem; font-weight: 700; margin-top: 4px; }}
  .kpi-sub {{ font-size: 0.82rem; color: var(--muted); margin-top: 2px; }}
  .progress {{
    height: 14px;
    border-radius: 999px;
    background: var(--danger-soft);
    overflow: hidden;
    margin: 10px 0 6px;
    display: flex;
  }}
  .progress-pass {{ background: var(--accent); height: 100%; }}
  .two-col {{
    display: grid;
    grid-template-columns: 1.4fr 1fr;
    gap: 16px;
    margin-bottom: 20px;
  }}
  @media (max-width: 820px) {{ .two-col {{ grid-template-columns: 1fr; }} }}
  h2 {{ margin: 0 0 14px; font-size: 1.05rem; }}
  .bar-row {{
    display: grid;
    grid-template-columns: 165px 1fr 48px;
    gap: 10px;
    align-items: center;
    margin-bottom: 10px;
    font-size: 0.85rem;
  }}
  .bar-label {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.78rem; }}
  .bar-track {{ background: #f1f5f9; height: 12px; border-radius: 6px; overflow: hidden; }}
  .bar-fill {{ background: var(--danger); height: 100%; border-radius: 6px; }}
  .bar-count {{ text-align: right; font-weight: 600; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
  th, td {{ padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
  th {{ font-size: 0.76rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); background: #f9fafb; }}
  td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.8rem; background: #f3f4f6; padding: 1px 5px; border-radius: 4px; }}
  .badge {{ background: var(--danger-soft); color: var(--danger); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.74rem; padding: 2px 6px; border-radius: 4px; font-weight: 600; white-space: nowrap; }}
  .muted {{ color: var(--muted); font-size: 0.85rem; }}
  .table-wrap {{ overflow-x: auto; }}
  footer {{ margin-top: 24px; color: var(--muted); font-size: 0.8rem; text-align: center; }}
</style>
</head>
<body>
<div class="container">
  <header>
    <div>
      <h1>Business Data Automation Toolkit — Audit Report</h1>
      <div class="subtitle">
        Run ID: <code>{esc(summary['run_id'])}</code> &middot;
        Input: <code>{esc(summary['input_file'])}</code> &middot;
        Schema: <code>{esc(summary['schema'])}</code> &middot;
        {esc(summary['timestamp_utc'])}
      </div>
    </div>
    <span class="pill {invariant_cls}">Row Invariant: {invariant_label}</span>
  </header>

  <div class="grid">
    <div class="card">
      <div class="kpi-label">Total Rows</div>
      <div class="kpi-value">{total:,}</div>
      <div class="kpi-sub">Processed in {summary['duration_ms']:.1f} ms</div>
    </div>
    <div class="card">
      <div class="kpi-label">Passed (Clean)</div>
      <div class="kpi-value" style="color:var(--accent)">{passed:,}</div>
      <div class="kpi-sub">{pass_pct:.2f}% pass rate</div>
    </div>
    <div class="card">
      <div class="kpi-label">Failed (Rejected)</div>
      <div class="kpi-value" style="color:var(--danger)">{failed:,}</div>
      <div class="kpi-sub">{summary['total_errors']:,} total rule violations</div>
    </div>
    <div class="card">
      <div class="kpi-label">Est. Manual Time Saved</div>
      <div class="kpi-value">{prod['estimated_manual_minutes']:.1f} min</div>
      <div class="kpi-sub">~{prod['estimated_speedup_factor']:,.0f}x faster ({prod['assumed_manual_seconds_per_row']:g}s/row baseline)</div>
    </div>
  </div>

  <div class="card" style="margin-bottom:20px;">
    <h2>Quality Score: Before vs. After</h2>
    <div class="progress">
      <div class="progress-pass" style="width:{pass_pct:.2f}%"></div>
    </div>
    <div style="display:flex; justify-content:space-between; font-size:0.84rem; color:var(--muted);">
      <span>Raw Input Quality: <strong>{summary['quality_score_before_pct']:.2f}%</strong> ({passed:,} clean)</span>
      <span>Rejected for Remediation: <strong>{fail_pct:.2f}%</strong> ({failed:,} rows)</span>
      <span>Clean Output Quality: <strong>{summary['quality_score_after_pct']:.2f}%</strong></span>
    </div>
  </div>

  <div class="two-col">
    <div class="card">
      <h2>Error Breakdown by Code</h2>
      {code_bars_html}
    </div>
    <div class="card">
      <h2>Error Breakdown by Column</h2>
      <table>
        <thead><tr><th>Column</th><th style="text-align:right">Errors</th></tr></thead>
        <tbody>{col_rows_html}</tbody>
      </table>
    </div>
  </div>

  <div class="card">
    <h2>Exception Report Preview</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>Row</th><th>Record ID</th><th>Column</th><th>Code</th><th>Reason</th><th>Original Value</th></tr>
        </thead>
        <tbody>{exc_rows_html}</tbody>
      </table>
    </div>
    {truncated_note}
  </div>

  <footer>
    Generated by <strong>datakit v1.0.0</strong> &middot; Arrowstack Python Internship Project 1
  </footer>
</div>
</body>
</html>
"""


def write_reports(
    *,
    clean_df: pd.DataFrame,
    validation: ValidationResult,
    output_dir: Path,
    exceptions_dir: Path | None,
    run_id: str,
    input_path: Path,
    file_format: str,
    encoding: str,
    duration_ms: float,
    manual_seconds_per_row: float = 20.0,
    output_formats: tuple[str, ...] = ("csv",),
    prefix: str | None = None,
    write_html_report: bool = False,
    write_md_summary: bool = False,
    log_path: Path | None = None,
) -> ReportArtifacts:
    """Persist clean outputs, exception reports, JSON summary, and optional MD/HTML artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    exc_target_dir = exceptions_dir if exceptions_dir is not None else output_dir
    exc_target_dir.mkdir(parents=True, exist_ok=True)

    clean_stem = f"clean_{prefix}" if prefix else "clean"
    exc_stem = f"{prefix}_errors" if prefix else "exceptions"
    summary_stem = f"{prefix}_summary" if prefix else "summary"

    clean_files: list[Path] = []
    exception_files: list[Path] = []

    if "csv" in output_formats:
        clean_csv = output_dir / f"{clean_stem}.csv"
        clean_df.to_csv(clean_csv, index=False, encoding="utf-8")
        clean_files.append(clean_csv)

        exc_csv = exc_target_dir / f"{exc_stem}.csv"
        exc_df = pd.DataFrame(
            [e.to_dict() for e in validation.exceptions],
            columns=list(EXCEPTION_COLUMNS),
        )
        exc_df.to_csv(exc_csv, index=False, encoding="utf-8")
        exception_files.append(exc_csv)

    if "json" in output_formats:
        clean_json = output_dir / f"{clean_stem}.json"
        records = clean_df.to_dict(orient="records")
        clean_json.write_text(
            json.dumps(records, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        clean_files.append(clean_json)

        exc_json = exc_target_dir / f"{exc_stem}.json"
        exc_payload = [e.to_dict() for e in validation.exceptions]
        exc_json.write_text(
            json.dumps(exc_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        exception_files.append(exc_json)

    summary_data = _build_summary_dict(
        run_id=run_id,
        input_path=input_path,
        file_format=file_format,
        encoding=encoding,
        validation=validation,
        duration_ms=duration_ms,
        manual_seconds_per_row=manual_seconds_per_row,
        clean_files=clean_files,
        exception_files=exception_files,
        log_path=log_path,
    )

    summary_json_path = output_dir / f"{summary_stem}.json"
    summary_json_path.write_text(
        json.dumps(summary_data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    summary_md_path: Path | None = None
    if write_md_summary:
        summary_md_path = output_dir / f"{summary_stem}.md"
        summary_md_path.write_text(
            _render_markdown_summary(summary_data, validation),
            encoding="utf-8",
        )

    html_report_path: Path | None = None
    if write_html_report:
        html_stem = f"{prefix}_report" if prefix else "report"
        html_report_path = output_dir / f"{html_stem}.html"
        html_report_path.write_text(
            _render_html_report(summary_data, validation),
            encoding="utf-8",
        )

    logger.info(
        "Reports saved: clean=%s, exceptions=%s, summary=%s",
        [str(p) for p in clean_files],
        [str(p) for p in exception_files],
        summary_json_path,
    )

    return ReportArtifacts(
        clean_files=tuple(clean_files),
        exception_files=tuple(exception_files),
        summary_json=summary_json_path,
        summary_md=summary_md_path,
        html_report=html_report_path,
        summary_data=summary_data,
    )
