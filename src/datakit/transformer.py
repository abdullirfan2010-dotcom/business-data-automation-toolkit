"""Schema-driven normalization and derived-field transformation for valid records."""

from __future__ import annotations

import logging
import re

import pandas as pd

from datakit.schemas import DatasetSchema
from datakit.validator import parse_flexible_date

logger = logging.getLogger("datakit.transformer")

_WHITESPACE_RE = re.compile(r"\s+")
_HYPHEN_OR_APOS_PART_RE = re.compile(r"(['\-])")


def _clean_whitespace(value: str) -> str:
    return _WHITESPACE_RE.sub(" ", value.strip())


def normalize_person_name(raw: str) -> str:
    """Trim, collapse spaces, and apply Unicode-safe title casing for names."""
    cleaned = _clean_whitespace(raw)
    if not cleaned:
        return ""

    words: list[str] = []
    for word in cleaned.split(" "):
        segments = _HYPHEN_OR_APOS_PART_RE.split(word)
        rebuilt = []
        for seg in segments:
            if seg in {"'", "-"} or not seg:
                rebuilt.append(seg)
            else:
                rebuilt.append(seg[0].upper() + seg[1:].lower())
        words.append("".join(rebuilt))
    return " ".join(words)


def _clean_number_str(raw: str) -> float:
    cleaned = raw.strip().replace(",", "")
    if cleaned.startswith("$"):
        cleaned = cleaned[1:].strip()
    return float(cleaned)


def transform_dataset(
    valid_df: pd.DataFrame,
    schema: DatasetSchema,
    *,
    date_format: str = "%Y-%m-%d",
    high_value_threshold: float = 1000.0,
) -> pd.DataFrame:
    """Standardize validated rows and enrich them with schema-declared derived fields."""
    if valid_df.empty:
        return valid_df.copy()

    df = valid_df.copy()
    logger.debug("Transforming %d valid rows for schema '%s'", len(df), schema.name)

    for rule in schema.fields:
        col = rule.name
        if col not in df.columns:
            if rule.default_if_missing is not None:
                df[col] = rule.default_if_missing
            continue

        if rule.field_type == "name":
            df[col] = df[col].astype(str).map(normalize_person_name)
        elif rule.field_type == "email":
            df[col] = df[col].astype(str).map(lambda v: v.strip().lower())
        elif rule.field_type == "date":
            df[col] = df[col].astype(str).map(
                lambda v: (
                    parsed.strftime(date_format)
                    if (parsed := parse_flexible_date(v)) is not None
                    else v.strip()
                )
            )
        elif rule.field_type == "int":
            df[col] = df[col].astype(str).map(lambda v: int(_clean_number_str(v)))
        elif rule.field_type == "float":
            df[col] = df[col].astype(str).map(lambda v: round(_clean_number_str(v), 2))
        elif rule.field_type == "enum":
            series = df[col].astype(str).map(_clean_whitespace)
            if rule.default_if_missing is not None:
                series = series.replace("", rule.default_if_missing)
            if rule.uppercase_on_transform:
                series = series.str.upper()
            elif rule.lowercase_on_transform:
                series = series.str.lower()
            df[col] = series
        elif rule.field_type == "phone":
            df[col] = df[col].astype(str).map(_clean_whitespace)
        else:
            series = df[col].astype(str).map(_clean_whitespace)
            if rule.default_if_missing is not None:
                series = series.replace("", rule.default_if_missing)
            if rule.uppercase_on_transform:
                series = series.str.upper()
            elif rule.lowercase_on_transform:
                series = series.str.lower()
            df[col] = series

    # Canonical column order: schema columns first, then any extra passthrough columns.
    ordered_cols = [f.name for f in schema.fields if f.name in df.columns]
    extra_cols = [c for c in df.columns if c not in ordered_cols]
    df = df[ordered_cols + extra_cols]

    # Declarative derived analytics fields declared in schema JSON config.
    for derived in schema.derived_fields:
        if derived.kind == "product" and derived.left in df.columns and derived.right in df.columns:
            df[derived.name] = (df[derived.left] * df[derived.right]).round(2)
        elif derived.kind == "sum" and derived.left in df.columns and derived.right in df.columns:
            df[derived.name] = (df[derived.left] + df[derived.right]).round(2)
        elif derived.kind == "date_slice" and derived.source in df.columns:
            df[derived.name] = df[derived.source].astype(str).str.slice(0, derived.length)
        elif derived.kind == "gte_threshold" and derived.source in df.columns:
            df[derived.name] = df[derived.source] >= high_value_threshold
        elif derived.kind == "non_empty_flag":
            if derived.source and derived.source in df.columns:
                df[derived.name] = df[derived.source].astype(str).str.strip().ne("")
            else:
                df[derived.name] = False

    return df
