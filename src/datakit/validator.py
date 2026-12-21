"""Schema-driven validation engine supporting full and chunked execution."""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

import pandas as pd

from datakit.exceptions import SchemaValidationError
from datakit.schemas import DatasetSchema, FieldRule

logger = logging.getLogger("datakit.validator")

_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$"
)
_PHONE_RE = re.compile(r"^\+?[\d\s\-()]{7,20}$")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-"}

# Accepted date formats in deterministic priority order (unambiguous ISO first).
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%SZ",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%b %d, %Y",
)

# Error code constants
ERR_MISSING_REQUIRED = "MISSING_REQUIRED"
ERR_CONTROL_CHARS = "CONTROL_CHARS"
ERR_INVALID_EMAIL = "INVALID_EMAIL"
ERR_INVALID_DATE = "INVALID_DATE"
ERR_FUTURE_DATE = "FUTURE_DATE"
ERR_INVALID_TYPE = "INVALID_TYPE"
ERR_NEGATIVE_AMOUNT = "NEGATIVE_AMOUNT"
ERR_INVALID_RANGE = "INVALID_RANGE"
ERR_INVALID_ENUM = "INVALID_ENUM"
ERR_INVALID_PHONE = "INVALID_PHONE"
ERR_DUPLICATE_ID = "DUPLICATE_ID"
ERR_AMOUNT_MISMATCH = "AMOUNT_MISMATCH"


@dataclass(frozen=True)
class ExceptionRecord:
    """Single rule violation captured for traceability and remediation."""

    row_number: int
    row_index: int
    record_id: str
    column: str
    error_code: str
    reason: str
    original_value: str
    raw_payload: dict[str, str] = field(default_factory=dict)

    def to_dict(self, *, serialize_payload: bool = False) -> dict[str, Any]:
        payload_val: Any = (
            json.dumps(self.raw_payload, ensure_ascii=False, separators=(",", ":"))
            if serialize_payload
            else self.raw_payload
        )
        return {
            "row_number": self.row_number,
            "row_index": self.row_index,
            "record_id": self.record_id,
            "column": self.column,
            "error_code": self.error_code,
            "reason": self.reason,
            "original_value": self.original_value,
            "raw_payload": payload_val,
        }


@dataclass(frozen=True)
class ValidationResult:
    """Partitioned validation output preserving strict row accounting."""

    schema: DatasetSchema
    valid_df: pd.DataFrame
    exceptions: tuple[ExceptionRecord, ...]
    total_rows: int
    passed_rows: int
    failed_rows: int
    error_counts_by_code: dict[str, int]
    error_counts_by_column: dict[str, int]
    invariants_ok: bool


def parse_flexible_date(raw: str) -> date | None:
    """Parse common business date formats into a `datetime.date`, rejecting impossible dates."""
    value = raw.strip()
    if not value:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _is_missing(raw: str) -> bool:
    return raw.strip().lower() in _MISSING_TOKENS


def _validate_email(raw: str) -> str | None:
    value = raw.strip()
    if " " in value or ".." in value:
        return "Email contains whitespace or consecutive dots"
    if not _EMAIL_RE.match(value):
        return "Email format is invalid (expected user@domain.tld)"
    local_part = value.split("@", 1)[0]
    if local_part.startswith(".") or local_part.endswith("."):
        return "Email local part cannot start or end with a dot"
    return None


def _validate_numeric(
    raw: str,
    rule: FieldRule,
) -> tuple[float | int | None, str | None, str | None]:
    cleaned = raw.strip().replace(",", "")
    if cleaned.startswith("$"):
        cleaned = cleaned[1:].strip()

    try:
        parsed_float = float(cleaned)
    except ValueError:
        return None, ERR_INVALID_TYPE, f"Expected a numeric value for '{rule.name}'"

    if not math.isfinite(parsed_float):
        return None, ERR_INVALID_TYPE, f"Numeric value for '{rule.name}' is not finite"

    if rule.field_type == "int":
        if not parsed_float.is_integer():
            return None, ERR_INVALID_TYPE, f"Expected a whole integer for '{rule.name}'"
        parsed: float | int = int(parsed_float)
    else:
        parsed = parsed_float

    if parsed < 0 and rule.reject_negative_as:
        return (
            None,
            rule.reject_negative_as,
            f"'{rule.name}' must be >= 0 (got {parsed})",
        )
    if rule.min_value is not None and parsed < rule.min_value:
        return (
            None,
            ERR_INVALID_RANGE,
            f"'{rule.name}' must be >= {rule.min_value:g} (got {parsed})",
        )
    if rule.max_value is not None and parsed > rule.max_value:
        return (
            None,
            ERR_INVALID_RANGE,
            f"'{rule.name}' must be <= {rule.max_value:g} (got {parsed})",
        )
    return parsed, None, None


def validate_required_columns(df: pd.DataFrame, schema: DatasetSchema) -> None:
    """Verify every required column exists before row-level validation begins."""
    present = set(df.columns)
    missing = [col for col in schema.required_columns if col not in present]
    if missing:
        raise SchemaValidationError(
            f"Missing required column(s) for schema '{schema.name}': {', '.join(missing)}",
            hint=(
                f"Expected required columns: {', '.join(schema.required_columns)}. "
                f"Found: {', '.join(df.columns)}."
            ),
        )


def validate_dataset(
    df: pd.DataFrame,
    schema: DatasetSchema,
    *,
    row_number_offset: int = 2,
    row_index_offset: int = 0,
    allow_future_dates: bool = False,
    reference_date: date | None = None,
    seen_ids: dict[str, int] | None = None,
) -> ValidationResult:
    """Validate all records in `df` against `schema` without stopping on partial failures.

    Pass a shared `seen_ids` dictionary when validating CSV chunks sequentially so
    duplicate primary keys spanning chunk boundaries are still detected accurately.
    """
    validate_required_columns(df, schema)

    today = reference_date or datetime.now(timezone.utc).date()
    exceptions: list[ExceptionRecord] = []
    valid_indices: list[int] = []
    failed_row_numbers: set[int] = set()
    pk_tracker = seen_ids if seen_ids is not None else {}

    pk_col = schema.primary_key
    active_rules = [rule for rule in schema.fields if rule.name in df.columns]

    logger.debug(
        "Validating %d rows against schema '%s' v%s (offset=%d, allow_future_dates=%s)",
        len(df),
        schema.name,
        schema.version,
        row_number_offset,
        allow_future_dates,
    )

    records = df.to_dict(orient="records")
    for idx, row in enumerate(records):
        row_num = idx + row_number_offset
        row_index = idx + row_index_offset
        row_errors: list[ExceptionRecord] = []
        raw_payload = {str(k): "" if v is None else str(v) for k, v in row.items()}
        raw_pk = raw_payload.get(pk_col, "").strip()
        record_id = raw_pk if raw_pk and not _is_missing(raw_pk) else f"<row:{row_num}>"

        parsed_numbers: dict[str, float | int] = {}

        for rule in active_rules:
            raw_val = raw_payload.get(rule.name, "")

            if _is_missing(raw_val):
                if rule.required:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            row_index=row_index,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_MISSING_REQUIRED,
                            reason=f"Required field '{rule.name}' is missing or blank",
                            original_value=raw_val,
                            raw_payload=raw_payload,
                        )
                    )
                continue

            if _CONTROL_CHAR_RE.search(raw_val):
                row_errors.append(
                    ExceptionRecord(
                        row_number=row_num,
                        row_index=row_index,
                        record_id=record_id,
                        column=rule.name,
                        error_code=ERR_CONTROL_CHARS,
                        reason=f"Field '{rule.name}' contains non-printable control characters",
                        original_value=repr(raw_val),
                        raw_payload=raw_payload,
                    )
                )
                continue

            if rule.field_type == "email":
                reason = _validate_email(raw_val)
                if reason:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            row_index=row_index,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_INVALID_EMAIL,
                            reason=reason,
                            original_value=raw_val,
                            raw_payload=raw_payload,
                        )
                    )

            elif rule.field_type == "date":
                parsed_date = parse_flexible_date(raw_val)
                if parsed_date is None:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            row_index=row_index,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_INVALID_DATE,
                            reason=f"Unrecognized or impossible calendar date in '{rule.name}'",
                            original_value=raw_val,
                            raw_payload=raw_payload,
                        )
                    )
                elif not allow_future_dates and parsed_date > today:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            row_index=row_index,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_FUTURE_DATE,
                            reason=(
                                f"Date {parsed_date.isoformat()} is in the future "
                                f"(reference date: {today.isoformat()})"
                            ),
                            original_value=raw_val,
                            raw_payload=raw_payload,
                        )
                    )

            elif rule.field_type in {"int", "float"}:
                parsed_num, err_code, err_reason = _validate_numeric(raw_val, rule)
                if err_code and err_reason:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            row_index=row_index,
                            record_id=record_id,
                            column=rule.name,
                            error_code=err_code,
                            reason=err_reason,
                            original_value=raw_val,
                            raw_payload=raw_payload,
                        )
                    )
                elif parsed_num is not None:
                    parsed_numbers[rule.name] = parsed_num

            elif rule.field_type == "enum":
                normalized_enum = raw_val.strip().lower()
                if normalized_enum not in rule.allowed_values:
                    allowed = ", ".join(sorted(rule.allowed_values))
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            row_index=row_index,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_INVALID_ENUM,
                            reason=f"Invalid value for '{rule.name}' (allowed: {allowed})",
                            original_value=raw_val,
                            raw_payload=raw_payload,
                        )
                    )

            elif rule.field_type == "phone":
                digits_only = re.sub(r"\D", "", raw_val)
                if not _PHONE_RE.match(raw_val.strip()) or not (7 <= len(digits_only) <= 15):
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            row_index=row_index,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_INVALID_PHONE,
                            reason="Phone number format is invalid (expected 7-15 digits)",
                            original_value=raw_val,
                            raw_payload=raw_payload,
                        )
                    )

        # Duplicate primary key check (case-insensitive, trimmed; supports cross-chunk tracker).
        if raw_pk and not _is_missing(raw_pk):
            canonical_pk = raw_pk.upper()
            if canonical_pk in pk_tracker:
                first_row = pk_tracker[canonical_pk]
                row_errors.append(
                    ExceptionRecord(
                        row_number=row_num,
                        row_index=row_index,
                        record_id=record_id,
                        column=pk_col,
                        error_code=ERR_DUPLICATE_ID,
                        reason=f"Duplicate {pk_col} (first seen at row {first_row})",
                        original_value=raw_pk,
                        raw_payload=raw_payload,
                    )
                )
            else:
                pk_tracker[canonical_pk] = row_num

        # Declarative cross-field checks from schema JSON config.
        for check in schema.cross_field_checks:
            if {check.left, check.right, check.target}.issubset(parsed_numbers):
                left_val = float(parsed_numbers[check.left])
                right_val = float(parsed_numbers[check.right])
                actual_val = float(parsed_numbers[check.target])
                if check.kind == "product_equals":
                    expected = left_val * right_val
                    expr = f"{check.left} * {check.right}"
                else:
                    expected = left_val + right_val
                    expr = f"{check.left} + {check.right}"
                if abs(expected - actual_val) > check.tolerance:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            row_index=row_index,
                            record_id=record_id,
                            column=check.target,
                            error_code=check.error_code,
                            reason=(
                                f"{check.target} ({actual_val:.2f}) does not match "
                                f"{expr} ({expected:.2f})"
                            ),
                            original_value=raw_payload.get(check.target, ""),
                            raw_payload=raw_payload,
                        )
                    )

        if row_errors:
            exceptions.extend(row_errors)
            failed_row_numbers.add(row_num)
        else:
            valid_indices.append(idx)

    valid_df = df.iloc[valid_indices].reset_index(drop=True)
    total_rows = len(df)
    passed_rows = len(valid_df)
    failed_rows = len(failed_row_numbers)
    invariants_ok = total_rows == (passed_rows + failed_rows)

    code_counts = dict(Counter(e.error_code for e in exceptions).most_common())
    col_counts = dict(Counter(e.column for e in exceptions).most_common())

    logger.debug(
        "Batch validated: total=%d, passed=%d, failed=%d, total_errors=%d, invariant_ok=%s",
        total_rows,
        passed_rows,
        failed_rows,
        len(exceptions),
        invariants_ok,
    )

    return ValidationResult(
        schema=schema,
        valid_df=valid_df,
        exceptions=tuple(exceptions),
        total_rows=total_rows,
        passed_rows=passed_rows,
        failed_rows=failed_rows,
        error_counts_by_code=code_counts,
        error_counts_by_column=col_counts,
        invariants_ok=invariants_ok,
    )
