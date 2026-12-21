"""Schema-level and row-level data validation engine."""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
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
    record_id: str
    column: str
    error_code: str
    reason: str
    original_value: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_number": self.row_number,
            "record_id": self.record_id,
            "column": self.column,
            "error_code": self.error_code,
            "reason": self.reason,
            "original_value": self.original_value,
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

    if parsed < 0 and rule.name in {"amount", "unit_price", "credit_limit"}:
        return (
            None,
            ERR_NEGATIVE_AMOUNT,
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
    allow_future_dates: bool = False,
    reference_date: date | None = None,
) -> ValidationResult:
    """Validate all records in `df` against `schema` without stopping on partial failures."""
    validate_required_columns(df, schema)

    today = reference_date or datetime.now(timezone.utc).date()
    exceptions: list[ExceptionRecord] = []
    valid_indices: list[int] = []
    failed_row_numbers: set[int] = set()
    seen_ids: dict[str, int] = {}

    pk_col = schema.primary_key
    active_rules = [rule for rule in schema.fields if rule.name in df.columns]

    logger.info(
        "Validating %d rows against schema '%s' (allow_future_dates=%s)",
        len(df),
        schema.name,
        allow_future_dates,
    )

    records = df.to_dict(orient="records")
    for idx, row in enumerate(records):
        row_num = idx + row_number_offset
        row_errors: list[ExceptionRecord] = []
        raw_pk = str(row.get(pk_col, "")).strip()
        record_id = raw_pk if raw_pk and not _is_missing(raw_pk) else f"<row:{row_num}>"

        parsed_numbers: dict[str, float | int] = {}

        for rule in active_rules:
            raw_val = "" if row.get(rule.name) is None else str(row.get(rule.name))

            if _is_missing(raw_val):
                if rule.required:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_MISSING_REQUIRED,
                            reason=f"Required field '{rule.name}' is missing or blank",
                            original_value=raw_val,
                        )
                    )
                continue

            if _CONTROL_CHAR_RE.search(raw_val):
                row_errors.append(
                    ExceptionRecord(
                        row_number=row_num,
                        record_id=record_id,
                        column=rule.name,
                        error_code=ERR_CONTROL_CHARS,
                        reason=f"Field '{rule.name}' contains non-printable control characters",
                        original_value=repr(raw_val),
                    )
                )
                continue

            if rule.field_type == "email":
                reason = _validate_email(raw_val)
                if reason:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_INVALID_EMAIL,
                            reason=reason,
                            original_value=raw_val,
                        )
                    )

            elif rule.field_type == "date":
                parsed_date = parse_flexible_date(raw_val)
                if parsed_date is None:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_INVALID_DATE,
                            reason=f"Unrecognized or impossible calendar date in '{rule.name}'",
                            original_value=raw_val,
                        )
                    )
                elif not allow_future_dates and parsed_date > today:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_FUTURE_DATE,
                            reason=(
                                f"Date {parsed_date.isoformat()} is in the future "
                                f"(reference date: {today.isoformat()})"
                            ),
                            original_value=raw_val,
                        )
                    )

            elif rule.field_type in {"int", "float"}:
                parsed_num, err_code, err_reason = _validate_numeric(raw_val, rule)
                if err_code and err_reason:
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            record_id=record_id,
                            column=rule.name,
                            error_code=err_code,
                            reason=err_reason,
                            original_value=raw_val,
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
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_INVALID_ENUM,
                            reason=f"Invalid value for '{rule.name}' (allowed: {allowed})",
                            original_value=raw_val,
                        )
                    )

            elif rule.field_type == "phone":
                digits_only = re.sub(r"\D", "", raw_val)
                if not _PHONE_RE.match(raw_val.strip()) or not (7 <= len(digits_only) <= 15):
                    row_errors.append(
                        ExceptionRecord(
                            row_number=row_num,
                            record_id=record_id,
                            column=rule.name,
                            error_code=ERR_INVALID_PHONE,
                            reason="Phone number format is invalid (expected 7-15 digits)",
                            original_value=raw_val,
                        )
                    )

        # Duplicate primary key check (case-insensitive, trimmed).
        if raw_pk and not _is_missing(raw_pk):
            canonical_pk = raw_pk.upper()
            if canonical_pk in seen_ids:
                first_row = seen_ids[canonical_pk]
                row_errors.append(
                    ExceptionRecord(
                        row_number=row_num,
                        record_id=record_id,
                        column=pk_col,
                        error_code=ERR_DUPLICATE_ID,
                        reason=f"Duplicate {pk_col} (first seen at row {first_row})",
                        original_value=raw_pk,
                    )
                )
            else:
                seen_ids[canonical_pk] = row_num

        # Cross-field billing check for orders: amount ~= quantity * unit_price.
        if (
            schema.check_order_total
            and {"quantity", "unit_price", "amount"}.issubset(parsed_numbers)
        ):
            expected_total = float(parsed_numbers["quantity"]) * float(
                parsed_numbers["unit_price"]
            )
            actual_amount = float(parsed_numbers["amount"])
            if abs(expected_total - actual_amount) > 0.02:
                row_errors.append(
                    ExceptionRecord(
                        row_number=row_num,
                        record_id=record_id,
                        column="amount",
                        error_code=ERR_AMOUNT_MISMATCH,
                        reason=(
                            f"amount ({actual_amount:.2f}) does not match "
                            f"quantity * unit_price ({expected_total:.2f})"
                        ),
                        original_value=str(row.get("amount", "")),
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

    logger.info(
        "Validation finished: total=%d, passed=%d, failed=%d, total_errors=%d, invariant_ok=%s",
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
