"""Data Studio Engine: profiling, 7-field validation, safe cleaning preview/apply, and diffs.

Powers the complete enhancement workflow while keeping original imported files untouched:
  1. Profiling          — missing values, empty cells, dupes, inferred types, unique counts,
                          suspicious values, incorrect formats, inconsistent text formatting.
  2. Validation         — built-in heuristics + reusable custom rules; every error includes
                          file, row, column, actual_value, error_type, explanation, suggested_fix.
  3. Validation Summary — clearly separates Passed, Failed, Warning, Needs Review, and total_errors.
  4. Cleaning Preview   — dry-run showing exact cell diffs, dupes removed, issues resolved vs remaining.
  5. Safe Apply         — whitespace, capitalization, numeric/date standardization, duplicate policy
                          (keep_first | keep_last | manual_review), and user-defined defaults only
                          (never invents missing information).
  6. Before vs. After   — row-level and cell-level diff summary + applied operations log.
  7. Exports            — 7 download artifacts (cleaned, invalid, errors, duplicates, missing,
                          summary, changelog) in both CSV and JSON.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from datakit.validator import parse_flexible_date

_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$"
)
_PHONE_RE = re.compile(r"^\+?[\d\s\-()]{7,20}$")
_MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-"}
_DATE_HINT_RE = re.compile(r"date|_at$|_on$|dob|birth|issued|due|signup|renewal", re.IGNORECASE)
_EMAIL_HINT_RE = re.compile(r"email|e-mail|mail", re.IGNORECASE)
_PHONE_HINT_RE = re.compile(r"phone|mobile|tel|contact_no|whatsapp", re.IGNORECASE)
_NUM_HINT_RE = re.compile(
    r"amount|price|cost|total|subtotal|tax|qty|quantity|age|limit|salary|score|count|fee|balance|rate",
    re.IGNORECASE,
)
_NAME_HINT_RE = re.compile(r"name|city|country|vendor|customer", re.IGNORECASE)
_STATUS_HINT_RE = re.compile(r"status|state|category|currency|gender", re.IGNORECASE)
_MULTI_SPACE_RE = re.compile(r"\s{2,}")
_ID_HINT_RE = re.compile(r"(^id$|_id$|^code$|_code$|^sku$|^key$)", re.IGNORECASE)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_missing_token(val: str) -> bool:
    return val.strip().lower() in _MISSING_TOKENS


def _clean_numeric(raw: str) -> float | None:
    cleaned = raw.strip().replace(",", "")
    if cleaned.startswith("$") or cleaned.startswith("€") or cleaned.startswith("£"):
        cleaned = cleaned[1:].strip()
    if not cleaned:
        return None
    try:
        num = float(cleaned)
    except ValueError:
        return None
    return num if math.isfinite(num) else None


def _is_valid_email(raw: str) -> bool:
    val = raw.strip()
    if not val or " " in val or ".." in val:
        return False
    if not _EMAIL_RE.match(val):
        return False
    local = val.split("@", 1)[0]
    return not (local.startswith(".") or local.endswith("."))


def _is_valid_phone(raw: str) -> bool:
    val = raw.strip()
    digits = re.sub(r"\D", "", val)
    return bool(_PHONE_RE.match(val)) and 7 <= len(digits) <= 15


def _smart_title(raw: str) -> str:
    cleaned = re.sub(r"\s+", " ", raw.strip())
    if not cleaned:
        return ""
    out: list[str] = []
    for word in cleaned.split(" "):
        parts = re.split(r"(['\-])", word)
        rebuilt = [
            p if p in {"'", "-"} or not p else p[0].upper() + p[1:].lower()
            for p in parts
        ]
        out.append("".join(rebuilt))
    return " ".join(out)


def _infer_column_type(col: str, values: list[str]) -> str:
    non_empty = [v.strip() for v in values if not _is_missing_token(v)]
    if not non_empty:
        return "empty"
    if _EMAIL_HINT_RE.search(col):
        return "email"
    if _PHONE_HINT_RE.search(col):
        return "phone"
    if _DATE_HINT_RE.search(col):
        return "date"

    sample = non_empty[:200]
    n = len(sample)
    email_hits = sum(1 for v in sample if _is_valid_email(v))
    if email_hits / n >= 0.7:
        return "email"
    date_hits = sum(1 for v in sample if parse_flexible_date(v) is not None)
    if date_hits / n >= 0.7:
        return "date"
    num_hits = sum(1 for v in sample if _clean_numeric(v) is not None)
    if num_hits / n >= 0.7:
        is_all_int = all(
            (num := _clean_numeric(v)) is not None and num.is_integer()
            for v in sample
            if _clean_numeric(v) is not None
        )
        return "integer" if is_all_int else "number"
    bool_hits = sum(1 for v in sample if v.lower() in {"true", "false", "yes", "no"})
    if bool_hits / n >= 0.85:
        return "boolean"
    return "text"


def _row_signature(row: dict[str, str], columns: list[str]) -> tuple[str, ...]:
    return tuple(re.sub(r"\s+", " ", str(row.get(c, "")).strip().lower()) for c in columns)


def _find_duplicate_groups(
    rows: list[dict[str, str]],
    columns: list[str],
    pk_col: str = "",
) -> tuple[set[int], dict[int, int]]:
    """Return (all_duplicate_row_indices_beyond_first, dup_idx -> first_seen_idx)."""
    seen_full: dict[tuple[str, ...], int] = {}
    seen_pk: dict[str, int] = {}
    dup_map: dict[int, int] = {}

    for idx, row in enumerate(rows):
        sig = _row_signature(row, columns)
        pk_val = str(row.get(pk_col, "")).strip().upper() if pk_col else ""

        if pk_val and not _is_missing_token(pk_val):
            if pk_val in seen_pk:
                dup_map[idx] = seen_pk[pk_val]
            else:
                seen_pk[pk_val] = idx
        elif any(sig):
            if sig in seen_full:
                dup_map[idx] = seen_full[sig]
            else:
                seen_full[sig] = idx

    return set(dup_map.keys()), dup_map


def profile_table(
    file_name: str,
    columns: list[str],
    rows: list[dict[str, str]],
) -> dict[str, Any]:
    """Produce a comprehensive pre-cleaning Data Profile for a single file."""
    total_rows = len(rows)
    total_cols = len(columns)
    total_empty_cells = 0
    total_missing_tokens = 0
    total_incorrect_formats = 0
    total_suspicious_values = 0
    total_inconsistent_text = 0

    pk_col = next((c for c in columns if _ID_HINT_RE.search(c)), "")
    dup_indices, _dup_map = _find_duplicate_groups(rows, columns, pk_col)

    column_profiles: list[dict[str, Any]] = []
    for col in columns:
        vals = [str(r.get(col, "")) for r in rows]
        inferred = _infer_column_type(col, vals)

        empty_cells = sum(1 for v in vals if v == "")
        missing_vals = sum(1 for v in vals if _is_missing_token(v))
        non_missing = [v for v in vals if not _is_missing_token(v)]
        unique_count = len({v.strip().lower() for v in non_missing})

        leading_trailing = sum(1 for v in non_missing if v != v.strip())
        extra_spaces = sum(1 for v in non_missing if _MULTI_SPACE_RE.search(v))
        case_variants: dict[str, set[str]] = {}
        for v in non_missing:
            norm = re.sub(r"\s+", " ", v.strip().lower())
            case_variants.setdefault(norm, set()).add(v.strip())
        inconsistent_casing = sum(1 for variants in case_variants.values() if len(variants) > 1)
        inconsistent_text = leading_trailing + extra_spaces + inconsistent_casing

        incorrect_fmt = 0
        suspicious = 0
        for v in non_missing:
            vs = v.strip()
            if inferred == "email" and not _is_valid_email(vs):
                incorrect_fmt += 1
            elif inferred == "phone" and not _is_valid_phone(vs):
                incorrect_fmt += 1
            elif inferred == "date":
                dt = parse_flexible_date(vs)
                if dt is None:
                    incorrect_fmt += 1
                elif dt > date.today():
                    suspicious += 1
            elif inferred in {"integer", "number"}:
                num = _clean_numeric(vs)
                if num is None:
                    incorrect_fmt += 1
                elif num < 0 and _NUM_HINT_RE.search(col):
                    suspicious += 1
                elif "age" in col.lower() and (num <= 0 or num > 120):
                    suspicious += 1

        total_empty_cells += empty_cells
        total_missing_tokens += missing_vals
        total_incorrect_formats += incorrect_fmt
        total_suspicious_values += suspicious
        total_inconsistent_text += inconsistent_text

        status = "Healthy"
        if incorrect_fmt > 0 or missing_vals > 0:
            status = "Needs Cleaning"
        elif suspicious > 0 or inconsistent_text > 0:
            status = "Warning"

        column_profiles.append(
            {
                "column": col,
                "inferred_type": inferred,
                "missing_values": missing_vals,
                "empty_cells": empty_cells,
                "unique_values": unique_count,
                "incorrect_formats": incorrect_fmt,
                "suspicious_values": suspicious,
                "inconsistent_text": inconsistent_text,
                "leading_trailing_spaces": leading_trailing,
                "extra_spaces": extra_spaces,
                "inconsistent_casing": inconsistent_casing,
                "status": status,
                "sample_values": list(dict.fromkeys([v.strip() for v in non_missing[:5]])),
            }
        )

    return {
        "file": file_name,
        "total_rows": total_rows,
        "total_columns": total_cols,
        "primary_key_guess": pk_col or None,
        "missing_values": total_missing_tokens,
        "empty_cells": total_empty_cells,
        "duplicate_records": len(dup_indices),
        "incorrect_formats": total_incorrect_formats,
        "suspicious_values": total_suspicious_values,
        "inconsistent_text_formatting": total_inconsistent_text,
        "columns": column_profiles,
        "overall_health": (
            "Needs Cleaning"
            if (total_missing_tokens + total_incorrect_formats + len(dup_indices)) > 0
            else ("Warning" if (total_suspicious_values + total_inconsistent_text) > 0 else "Healthy")
        ),
    }


def _make_error(
    *,
    file_name: str,
    row_index: int,
    row_number: int,
    column: str,
    actual_value: str,
    error_type: str,
    severity: str,  # "error" | "warning" | "needs_review"
    explanation: str,
    suggested_fix: str,
    raw_payload: dict[str, str],
) -> dict[str, Any]:
    return {
        "file": file_name,
        "row": row_number,
        "row_index": row_index,
        "column": column,
        "actual_value": actual_value,
        "error_type": error_type,
        "severity": severity,
        "explanation": explanation,
        "suggested_fix": suggested_fix,
        "raw_payload": raw_payload,
    }


def validate_table(
    file_name: str,
    columns: list[str],
    rows: list[dict[str, str]],
    *,
    custom_rules: list[dict[str, Any]] | None = None,
    row_number_offset: int = 2,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Validate rows using inferred heuristics + optional reusable custom rules.

    Every issue includes: file, row, column, actual_value, error_type, explanation, suggested_fix.
    Strictly distinguishes Passed, Failed, Warning, Needs Review, and total_errors.
    """
    today = reference_date or date.today()
    pk_col = next((c for c in columns if _ID_HINT_RE.search(c)), "")
    dup_indices, dup_map = _find_duplicate_groups(rows, columns, pk_col)

    inferred_types = {
        c: _infer_column_type(c, [str(r.get(c, "")) for r in rows]) for c in columns
    }
    rules_by_col: dict[str, list[dict[str, Any]]] = {}
    for rule in custom_rules or []:
        target = str(rule.get("column", "")).strip()
        if target in columns:
            rules_by_col.setdefault(target, []).append(rule)

    all_issues: list[dict[str, Any]] = []
    passed_rows = 0
    failed_rows = 0
    warning_rows = 0
    needs_review_rows = 0

    invalid_records: list[dict[str, Any]] = []
    missing_data_records: list[dict[str, Any]] = []
    duplicate_records: list[dict[str, Any]] = []

    row_statuses: dict[int, str] = {}

    for idx, row in enumerate(rows):
        row_num = idx + row_number_offset
        payload = {c: str(row.get(c, "")) for c in columns}
        row_issues: list[dict[str, Any]] = []

        # Duplicate check
        if idx in dup_indices:
            first_idx = dup_map[idx]
            err = _make_error(
                file_name=file_name,
                row_index=idx,
                row_number=row_num,
                column=pk_col or columns[0] if columns else "row",
                actual_value=payload.get(pk_col, "") if pk_col else f"Row {row_num}",
                error_type="DUPLICATE_RECORD",
                severity="error",
                explanation=f"Duplicate record matches row {first_idx + row_number_offset}",
                suggested_fix="Choose Keep First, Keep Last, or inspect in Manual Review",
                raw_payload=payload,
            )
            row_issues.append(err)
            duplicate_records.append(
                {
                    "file": file_name,
                    "row": row_num,
                    "row_index": idx,
                    "matches_row": first_idx + row_number_offset,
                    "reason": err["explanation"],
                    "raw_payload": payload,
                }
            )

        for col in columns:
            raw_val = payload[col]
            col_rules = rules_by_col.get(col, [])
            ctype = inferred_types[col]
            is_miss = _is_missing_token(raw_val)

            # Determine if required via custom rule or heuristic
            explicit_req = any(r.get("rule") == "required" for r in col_rules)
            heuristic_req = col == pk_col or ctype in {"email", "date"}
            if is_miss:
                if explicit_req or heuristic_req:
                    err = _make_error(
                        file_name=file_name,
                        row_index=idx,
                        row_number=row_num,
                        column=col,
                        actual_value=raw_val,
                        error_type="MISSING_REQUIRED",
                        severity="needs_review" if not explicit_req else "error",
                        explanation=f"Required field '{col}' is blank or missing",
                        suggested_fix="Provide a value or configure a user-defined default (system will not invent data)",
                        raw_payload=payload,
                    )
                    row_issues.append(err)
                    missing_data_records.append(
                        {
                            "file": file_name,
                            "row": row_num,
                            "row_index": idx,
                            "column": col,
                            "actual_value": raw_val,
                            "reason": err["explanation"],
                            "raw_payload": payload,
                        }
                    )
                continue

            # Whitespace / formatting warnings
            if raw_val != raw_val.strip() or _MULTI_SPACE_RE.search(raw_val):
                row_issues.append(
                    _make_error(
                        file_name=file_name,
                        row_index=idx,
                        row_number=row_num,
                        column=col,
                        actual_value=raw_val,
                        error_type="WHITESPACE_ISSUE",
                        severity="warning",
                        explanation=f"Field '{col}' has extra leading, trailing, or repeated spaces",
                        suggested_fix=f"Trim to '{re.sub(r'\\s+', ' ', raw_val.strip())}'",
                        raw_payload=payload,
                    )
                )

            vs = raw_val.strip()
            # Built-in semantic checks (when no conflicting custom rule covers it)
            if ctype == "email" and not _is_valid_email(vs):
                row_issues.append(
                    _make_error(
                        file_name=file_name,
                        row_index=idx,
                        row_number=row_num,
                        column=col,
                        actual_value=raw_val,
                        error_type="INVALID_EMAIL",
                        severity="error",
                        explanation=f"'{vs}' is not a valid email address format",
                        suggested_fix="Fix domain/syntax to match user@domain.tld or quarantine record",
                        raw_payload=payload,
                    )
                )
            elif ctype == "phone" and not _is_valid_phone(vs):
                row_issues.append(
                    _make_error(
                        file_name=file_name,
                        row_index=idx,
                        row_number=row_num,
                        column=col,
                        actual_value=raw_val,
                        error_type="INVALID_PHONE",
                        severity="error",
                        explanation=f"'{vs}' is not a valid phone number (expected 7–15 digits)",
                        suggested_fix="Standardize phone format with country code and digits only",
                        raw_payload=payload,
                    )
                )
            elif ctype == "date":
                dt = parse_flexible_date(vs)
                if dt is None:
                    row_issues.append(
                        _make_error(
                            file_name=file_name,
                            row_index=idx,
                            row_number=row_num,
                            column=col,
                            actual_value=raw_val,
                            error_type="INVALID_DATE",
                            severity="error",
                            explanation=f"'{vs}' is an unrecognized or impossible calendar date",
                            suggested_fix="Use valid ISO date format YYYY-MM-DD",
                            raw_payload=payload,
                        )
                    )
                else:
                    if dt > today:
                        row_issues.append(
                            _make_error(
                                file_name=file_name,
                                row_index=idx,
                                row_number=row_num,
                                column=col,
                                actual_value=raw_val,
                                error_type="FUTURE_DATE",
                                severity="warning",
                                explanation=f"Date {dt.isoformat()} is after today ({today.isoformat()})",
                                suggested_fix="Verify whether this future date is intentional",
                                raw_payload=payload,
                            )
                        )
                    if vs != dt.isoformat():
                        row_issues.append(
                            _make_error(
                                file_name=file_name,
                                row_index=idx,
                                row_number=row_num,
                                column=col,
                                actual_value=raw_val,
                                error_type="DATE_FORMAT",
                                severity="warning",
                                explanation=f"Non-ISO date format detected in '{col}'",
                                suggested_fix=f"Standardize to '{dt.isoformat()}'",
                                raw_payload=payload,
                            )
                        )
            elif ctype in {"integer", "number"}:
                num = _clean_numeric(vs)
                if num is None:
                    row_issues.append(
                        _make_error(
                            file_name=file_name,
                            row_index=idx,
                            row_number=row_num,
                            column=col,
                            actual_value=raw_val,
                            error_type="INVALID_DATA_TYPE",
                            severity="error",
                            explanation=f"Expected numeric value in '{col}', got '{vs}'",
                            suggested_fix="Replace text with a valid number or mark for review",
                            raw_payload=payload,
                        )
                    )
                elif num < 0 and _NUM_HINT_RE.search(col):
                    row_issues.append(
                        _make_error(
                            file_name=file_name,
                            row_index=idx,
                            row_number=row_num,
                            column=col,
                            actual_value=raw_val,
                            error_type="NEGATIVE_VALUE",
                            severity="error",
                            explanation=f"Negative value ({num}) in numeric column '{col}'",
                            suggested_fix="Verify sign or replace with non-negative value",
                            raw_payload=payload,
                        )
                    )

            # Evaluate user-defined reusable custom rules
            for rule in col_rules:
                rtype = str(rule.get("rule", "")).lower()
                rval = rule.get("value")
                if rtype == "email" and not _is_valid_email(vs):
                    row_issues.append(
                        _make_error(
                            file_name=file_name,
                            row_index=idx,
                            row_number=row_num,
                            column=col,
                            actual_value=raw_val,
                            error_type="CUSTOM_EMAIL",
                            severity="error",
                            explanation=f"Custom rule failed: '{col}' must be a valid email",
                            suggested_fix="Correct email syntax to user@domain.tld",
                            raw_payload=payload,
                        )
                    )
                elif rtype == "phone" and not _is_valid_phone(vs):
                    row_issues.append(
                        _make_error(
                            file_name=file_name,
                            row_index=idx,
                            row_number=row_num,
                            column=col,
                            actual_value=raw_val,
                            error_type="CUSTOM_PHONE",
                            severity="error",
                            explanation=f"Custom rule failed: '{col}' must be a valid phone number",
                            suggested_fix="Use 7–15 digit phone format",
                            raw_payload=payload,
                        )
                    )
                elif rtype == "numeric":
                    if _clean_numeric(vs) is None:
                        row_issues.append(
                            _make_error(
                                file_name=file_name,
                                row_index=idx,
                                row_number=row_num,
                                column=col,
                                actual_value=raw_val,
                                error_type="CUSTOM_NUMERIC",
                                severity="error",
                                explanation=f"Custom rule failed: '{col}' must be numeric",
                                suggested_fix="Provide a valid numeric value",
                                raw_payload=payload,
                            )
                        )
                elif rtype == "gt_zero":
                    num = _clean_numeric(vs)
                    if num is None or num <= 0:
                        row_issues.append(
                            _make_error(
                                file_name=file_name,
                                row_index=idx,
                                row_number=row_num,
                                column=col,
                                actual_value=raw_val,
                                error_type="CUSTOM_GT_ZERO",
                                severity="error",
                                explanation=f"Custom rule failed: '{col}' must be greater than 0",
                                suggested_fix="Update value to a number > 0",
                                raw_payload=payload,
                            )
                        )
                elif rtype == "min_value" and rval is not None:
                    num = _clean_numeric(vs)
                    if num is None or num < float(rval):
                        row_issues.append(
                            _make_error(
                                file_name=file_name,
                                row_index=idx,
                                row_number=row_num,
                                column=col,
                                actual_value=raw_val,
                                error_type="CUSTOM_MIN_VALUE",
                                severity="error",
                                explanation=f"Custom rule failed: '{col}' must be >= {rval}",
                                suggested_fix=f"Set value to at least {rval}",
                                raw_payload=payload,
                            )
                        )
                elif rtype == "max_value" and rval is not None:
                    num = _clean_numeric(vs)
                    if num is None or num > float(rval):
                        row_issues.append(
                            _make_error(
                                file_name=file_name,
                                row_index=idx,
                                row_number=row_num,
                                column=col,
                                actual_value=raw_val,
                                error_type="CUSTOM_MAX_VALUE",
                                severity="error",
                                explanation=f"Custom rule failed: '{col}' must be <= {rval}",
                                suggested_fix=f"Set value to at most {rval}",
                                raw_payload=payload,
                            )
                        )
                elif rtype == "regex" and rval:
                    try:
                        if not re.match(str(rval), vs):
                            row_issues.append(
                                _make_error(
                                    file_name=file_name,
                                    row_index=idx,
                                    row_number=row_num,
                                    column=col,
                                    actual_value=raw_val,
                                    error_type="CUSTOM_REGEX",
                                    severity="error",
                                    explanation=f"Custom rule failed: '{col}' does not match pattern {rval}",
                                    suggested_fix=f"Format value to match {rval}",
                                    raw_payload=payload,
                                )
                            )
                    except re.error:
                        pass
                elif rtype == "enum" and rval:
                    allowed = {x.strip().lower() for x in str(rval).split(",") if x.strip()}
                    if vs.lower() not in allowed:
                        row_issues.append(
                            _make_error(
                                file_name=file_name,
                                row_index=idx,
                                row_number=row_num,
                                column=col,
                                actual_value=raw_val,
                                error_type="CUSTOM_ENUM",
                                severity="error",
                                explanation=f"Custom rule failed: '{col}' must be one of {sorted(allowed)}",
                                suggested_fix=f"Use one of: {', '.join(sorted(allowed))}",
                                raw_payload=payload,
                            )
                        )

        all_issues.extend(row_issues)
        severities = {i["severity"] for i in row_issues}
        if "error" in severities:
            failed_rows += 1
            row_statuses[idx] = "Failed"
            invalid_records.append(
                {
                    "file": file_name,
                    "row": row_num,
                    "row_index": idx,
                    "status": "Failed",
                    "error_count": len([i for i in row_issues if i["severity"] == "error"]),
                    "reasons": "; ".join(dict.fromkeys(i["explanation"] for i in row_issues)),
                    "raw_payload": payload,
                }
            )
        elif "needs_review" in severities:
            needs_review_rows += 1
            row_statuses[idx] = "Needs Review"
            invalid_records.append(
                {
                    "file": file_name,
                    "row": row_num,
                    "row_index": idx,
                    "status": "Needs Review",
                    "error_count": len(row_issues),
                    "reasons": "; ".join(dict.fromkeys(i["explanation"] for i in row_issues)),
                    "raw_payload": payload,
                }
            )
        elif "warning" in severities:
            warning_rows += 1
            row_statuses[idx] = "Warning"
        else:
            passed_rows += 1
            row_statuses[idx] = "Passed"

    total = len(rows)
    success_pct = round(((passed_rows + warning_rows) / total) * 100.0, 2) if total > 0 else 0.0
    error_counts = dict(Counter(i["error_type"] for i in all_issues).most_common())
    col_counts = dict(Counter(i["column"] for i in all_issues).most_common())

    overall_status = "Passed"
    if failed_rows > 0:
        overall_status = "Failed"
    elif needs_review_rows > 0:
        overall_status = "Needs Review"
    elif warning_rows > 0:
        overall_status = "Warning"

    return {
        "file": file_name,
        "summary": {
            "total_records": total,
            "valid_records": passed_rows,
            "invalid_records": failed_rows,
            "warning_records": warning_rows,
            "needs_review_records": needs_review_rows,
            "total_errors": len([i for i in all_issues if i["severity"] in {"error", "needs_review"}]),
            "total_issues": len(all_issues),
            "validation_success_pct": success_pct,
            "overall_status": overall_status,
            "invariants_ok": total == (passed_rows + failed_rows + warning_rows + needs_review_rows),
        },
        "error_breakdown_by_type": error_counts,
        "error_breakdown_by_column": col_counts,
        "errors": all_issues,
        "unresolved_errors": [i for i in all_issues if i["severity"] in {"error", "needs_review"}],
        "invalid_rows": invalid_records,
        "missing_data": missing_data_records,
        "duplicate_rows": duplicate_records,
        "row_statuses": row_statuses,
    }


@dataclass
class CleaningOptions:
    trim_whitespace: bool = True
    standardize_text: bool = True
    standardize_dates: bool = True
    convert_numeric: bool = True
    duplicate_strategy: str = "keep_first"  # keep_first | keep_last | manual_review
    default_values: dict[str, str] = field(default_factory=dict)  # explicit user-defined defaults only


def compute_cleaning_plan(
    file_name: str,
    columns: list[str],
    rows: list[dict[str, str]],
    options: CleaningOptions,
    *,
    custom_rules: list[dict[str, Any]] | None = None,
    row_number_offset: int = 2,
) -> dict[str, Any]:
    """Dry-run cleaning plan producing preview diffs, removed duplicates, and before/after validation."""
    before_val = validate_table(
        file_name, columns, rows, custom_rules=custom_rules, row_number_offset=row_number_offset
    )
    inferred_types = {
        c: _infer_column_type(c, [str(r.get(c, "")) for r in rows]) for c in columns
    }
    pk_col = next((c for c in columns if _ID_HINT_RE.search(c)), "")

    # Identify duplicates to remove based on selected strategy
    remove_indices: set[int] = set()
    if options.duplicate_strategy in {"keep_first", "keep_last"}:
        groups: dict[str, list[int]] = {}
        for idx, row in enumerate(rows):
            pk_val = str(row.get(pk_col, "")).strip().upper() if pk_col else ""
            key = f"pk:{pk_val}" if (pk_val and not _is_missing_token(pk_val)) else f"sig:{_row_signature(row, columns)}"
            groups.setdefault(key, []).append(idx)
        for members in groups.values():
            if len(members) > 1:
                if options.duplicate_strategy == "keep_first":
                    remove_indices.update(members[1:])
                else:
                    remove_indices.update(members[:-1])

    changed_cells: list[dict[str, Any]] = []
    removed_duplicates: list[dict[str, Any]] = []
    cleaned_rows: list[dict[str, str]] = []
    operations_applied: list[str] = []

    if options.trim_whitespace:
        operations_applied.append("Trim leading/trailing & collapse extra whitespace")
    if options.standardize_text:
        operations_applied.append("Standardize casing (emails lower, IDs/status canonical, names title case)")
    if options.standardize_dates:
        operations_applied.append("Standardize parseable dates to ISO YYYY-MM-DD")
    if options.convert_numeric:
        operations_applied.append("Normalize clean numeric strings (strip currency symbols & commas)")
    if options.duplicate_strategy == "keep_first":
        operations_applied.append("Deduplicate records (Keep First)")
    elif options.duplicate_strategy == "keep_last":
        operations_applied.append("Deduplicate records (Keep Last)")
    else:
        operations_applied.append("Keep duplicates flagged for Manual Review")
    for col, dflt in options.default_values.items():
        if col in columns and str(dflt).strip() != "":
            operations_applied.append(f"Fill missing '{col}' with user-defined default '{dflt}'")

    for idx, row in enumerate(rows):
        row_num = idx + row_number_offset
        if idx in remove_indices:
            removed_duplicates.append(
                {"row": row_num, "row_index": idx, "data": {c: str(row.get(c, "")) for c in columns}}
            )
            continue

        new_row: dict[str, str] = {}
        for col in columns:
            orig = str(row.get(col, ""))
            val = orig

            # 1. Explicit user-defined defaults only (never invent missing data!)
            if _is_missing_token(val):
                user_default = options.default_values.get(col, "")
                if user_default != "":
                    val = str(user_default)
            else:
                if options.trim_whitespace:
                    val = re.sub(r"\s+", " ", val.strip())

                ctype = inferred_types[col]
                if options.standardize_text:
                    if ctype == "email":
                        val = val.lower()
                    elif _ID_HINT_RE.search(col) or col.lower() == "currency":
                        val = val.upper()
                    elif _STATUS_HINT_RE.search(col):
                        val = val.lower()
                    elif _NAME_HINT_RE.search(col):
                        val = _smart_title(val)

                if options.standardize_dates and ctype == "date":
                    parsed = parse_flexible_date(val)
                    if parsed is not None:
                        val = parsed.isoformat()

                if options.convert_numeric and ctype in {"integer", "number"}:
                    num = _clean_numeric(val)
                    if num is not None:
                        val = str(int(num)) if (ctype == "integer" and num.is_integer()) else f"{num:.2f}"

            if val != orig:
                changed_cells.append(
                    {
                        "row": row_num,
                        "row_index": idx,
                        "column": col,
                        "before": orig,
                        "after": val,
                    }
                )
            new_row[col] = val
        cleaned_rows.append(new_row)

    after_val = validate_table(
        file_name, columns, cleaned_rows, custom_rules=custom_rules, row_number_offset=row_number_offset
    )

    affected_rows = len({c["row_index"] for c in changed_cells} | remove_indices)
    issues_resolved = max(0, before_val["summary"]["total_issues"] - after_val["summary"]["total_issues"])

    return {
        "file": file_name,
        "timestamp_utc": _utc_now(),
        "operations_applied": operations_applied,
        "rows_before": len(rows),
        "rows_after": len(cleaned_rows),
        "affected_rows": affected_rows,
        "changed_values_count": len(changed_cells),
        "removed_duplicates_count": len(removed_duplicates),
        "issues_before": before_val["summary"]["total_issues"],
        "issues_after": after_val["summary"]["total_issues"],
        "issues_resolved": issues_resolved,
        "remaining_errors_count": after_val["summary"]["total_errors"],
        "changed_cells_preview": changed_cells[:150],
        "removed_duplicates_preview": removed_duplicates[:100],
        "before_summary": before_val["summary"],
        "after_summary": after_val["summary"],
        "cleaned_rows": cleaned_rows,
        "remaining_errors": after_val["unresolved_errors"][:150],
        "before_rows_sample": rows[:20],
        "after_rows_sample": cleaned_rows[:20],
    }


def serialize_export_bytes(
    artifact_type: str,
    fmt: str,
    *,
    file_name: str,
    columns: list[str],
    rows: list[dict[str, str]],
    validation: dict[str, Any],
    changelog: list[dict[str, Any]],
) -> tuple[bytes, str, str]:
    """Build CSV or JSON bytes for any of the 7 required download options."""
    stem = re.sub(r"\.[^.]+$", "", file_name) or "dataset"
    ext = "json" if fmt == "json" else "csv"
    media = "application/json" if ext == "json" else "text/csv; charset=utf-8"

    if artifact_type == "cleaned":
        download_name = f"{stem}_cleaned.{ext}"
        data: Any = rows
        headers = columns
    elif artifact_type == "invalid":
        download_name = f"{stem}_invalid_records.{ext}"
        data = validation["invalid_rows"]
        headers = ["file", "row", "row_index", "status", "error_count", "reasons", "raw_payload"]
    elif artifact_type == "errors":
        download_name = f"{stem}_error_report.{ext}"
        data = validation["errors"]
        headers = ["file", "row", "row_index", "column", "actual_value", "error_type", "severity", "explanation", "suggested_fix", "raw_payload"]
    elif artifact_type == "duplicates":
        download_name = f"{stem}_duplicate_records.{ext}"
        data = validation["duplicate_rows"]
        headers = ["file", "row", "row_index", "matches_row", "reason", "raw_payload"]
    elif artifact_type == "missing":
        download_name = f"{stem}_missing_data.{ext}"
        data = validation["missing_data"]
        headers = ["file", "row", "row_index", "column", "actual_value", "reason", "raw_payload"]
    elif artifact_type == "summary":
        download_name = f"{stem}_processing_summary.{ext}"
        summary_flat = {
            "file": file_name,
            **validation["summary"],
            "error_breakdown_by_type": validation["error_breakdown_by_type"],
            "error_breakdown_by_column": validation["error_breakdown_by_column"],
        }
        data = summary_flat if ext == "json" else [summary_flat]
        headers = list(summary_flat.keys())
    elif artifact_type == "changelog":
        download_name = f"{stem}_changelog.{ext}"
        data = changelog
        headers = [
            "run_id",
            "timestamp_utc",
            "file",
            "action",
            "rows_before",
            "rows_after",
            "changed_values",
            "removed_duplicates",
            "remaining_errors",
            "operations",
        ]
    else:
        raise ValueError(f"Unsupported export artifact type: {artifact_type}")

    if ext == "json":
        return json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8"), media, download_name

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    for rec in data:
        flat_rec = {
            k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
            for k, v in rec.items()
        }
        writer.writerow(flat_rec)
    return buf.getvalue().encode("utf-8"), media, download_name
