"""Safe CSV and JSON ingestion with encoding fallback and clear error reporting."""

from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from datakit.exceptions import (
    EmptyInputError,
    InputFileError,
    MalformedFileError,
    UnsupportedFormatError,
)

SUPPORTED_EXTENSIONS = {".csv", ".json"}
_ENCODINGS = ("utf-8-sig", "utf-8", "latin-1")
_CONTAINER_KEYS = ("records", "data", "items", "rows", "orders", "customers")

logger = logging.getLogger("datakit.reader")


@dataclass(frozen=True)
class LoadedDataset:
    """Raw dataset loaded from disk before schema/row validation."""

    dataframe: pd.DataFrame
    source_path: Path
    file_format: str
    encoding: str
    row_number_offset: int  # 2 for CSV (header is row 1), 1 for JSON records


def _decode_text(path: Path) -> tuple[str, str]:
    raw_bytes = path.read_bytes()
    if len(raw_bytes) == 0:
        raise EmptyInputError(
            f"Input file is empty (0 bytes): {path}",
            hint="Provide a CSV or JSON file with at least one data record.",
        )

    for enc in _ENCODINGS:
        try:
            text = raw_bytes.decode(enc)
            if not text.strip():
                raise EmptyInputError(
                    f"Input file contains only whitespace: {path}",
                    hint="Provide a CSV or JSON file with valid data rows.",
                )
            return text, enc
        except UnicodeDecodeError:
            continue

    raise MalformedFileError(
        f"Unable to decode file {path} using supported encodings ({', '.join(_ENCODINGS)}).",
        hint="Re-save the file as UTF-8.",
    )


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    cleaned: list[str] = []
    seen: dict[str, int] = {}
    for idx, col in enumerate(df.columns):
        name = str(col).strip().lower()
        if not name or name.startswith("unnamed:"):
            raise MalformedFileError(
                f"Column #{idx + 1} has an empty or unnamed header.",
                hint="Ensure every column in the CSV/JSON file has a non-empty header name.",
            )
        if name in seen:
            seen[name] += 1
            raise MalformedFileError(
                f"Duplicate header column detected: {name!r}.",
                hint="Remove or rename duplicate column headers before running datakit.",
            )
        seen[name] = 1
        cleaned.append(name)
    result = df.copy()
    result.columns = cleaned
    return result


def _read_csv(path: Path) -> LoadedDataset:
    text, encoding = _decode_text(path)

    # Reject single-line files with no data or obviously broken quoting early.
    first_non_empty = next((ln for ln in text.splitlines() if ln.strip()), "")
    if not first_non_empty:
        raise EmptyInputError(f"CSV file contains no data: {path}")

    try:
        reader = csv.reader(text.splitlines())
        header = next(reader, None)
        if not header or all(not cell.strip() for cell in header):
            raise MalformedFileError(
                f"CSV file is missing a valid header row: {path}",
                hint="Add column names on the first line of the CSV file.",
            )
        seen_raw: set[str] = set()
        for idx, col_name in enumerate(header):
            cleaned_col = col_name.strip().lower()
            if not cleaned_col:
                raise MalformedFileError(
                    f"Column #{idx + 1} has an empty or unnamed header.",
                    hint="Ensure every column in the CSV/JSON file has a non-empty header name.",
                )
            if cleaned_col in seen_raw:
                raise MalformedFileError(
                    f"Duplicate header column detected: {cleaned_col!r}.",
                    hint="Remove or rename duplicate column headers before running datakit.",
                )
            seen_raw.add(cleaned_col)
        df = pd.read_csv(
            path,
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            encoding=encoding,
            skip_blank_lines=True,
        )
    except MalformedFileError:
        raise
    except pd.errors.EmptyDataError as exc:
        raise EmptyInputError(
            f"CSV file has no readable columns or rows: {path}"
        ) from exc
    except (pd.errors.ParserError, csv.Error) as exc:
        raise MalformedFileError(
            f"Malformed CSV syntax in {path}: {exc}",
            hint="Check for unclosed quotes or inconsistent column counts.",
        ) from exc
    except OSError as exc:
        raise InputFileError(f"Failed to read CSV file {path}: {exc}") from exc

    df = _normalize_columns(df)
    if df.empty:
        raise EmptyInputError(
            f"CSV file contains headers only and 0 data rows: {path}",
            hint="Include at least one data record to process.",
        )

    return LoadedDataset(
        dataframe=df,
        source_path=path,
        file_format="csv",
        encoding=encoding,
        row_number_offset=2,
    )


def _extract_json_records(payload: Any, path: Path) -> list[dict[str, Any]]:
    records: Any = payload
    if isinstance(payload, dict):
        for key in _CONTAINER_KEYS:
            if key in payload and isinstance(payload[key], list):
                records = payload[key]
                break
        else:
            # Support single JSON object record? Reject ambiguous metadata objects.
            raise MalformedFileError(
                f"JSON root object in {path} does not contain a record list.",
                hint=f"Use a JSON array `[{{...}}]` or wrap records under one of: {', '.join(_CONTAINER_KEYS)}.",
            )

    if not isinstance(records, list):
        raise MalformedFileError(
            f"Expected a JSON array of objects in {path}, got {type(records).__name__}.",
            hint="Format the JSON file as a list of record objects.",
        )

    if len(records) == 0:
        raise EmptyInputError(
            f"JSON file contains 0 records: {path}",
            hint="Include at least one object in the JSON array.",
        )

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(records, start=1):
        if not isinstance(item, dict):
            raise MalformedFileError(
                f"JSON record #{idx} in {path} is a {type(item).__name__}, expected an object.",
                hint="Every entry in the JSON array must be a key-value object.",
            )
        row_dict: dict[str, Any] = {}
        for k, v in item.items():
            clean_key = str(k).strip().lower()
            if not clean_key:
                raise MalformedFileError(
                    f"JSON record #{idx} in {path} contains an empty key name."
                )
            if v is None:
                row_dict[clean_key] = ""
            elif isinstance(v, bool):
                row_dict[clean_key] = str(v).lower()
            else:
                row_dict[clean_key] = str(v)
        normalized.append(row_dict)
    return normalized


def _read_json(path: Path) -> LoadedDataset:
    text, encoding = _decode_text(path)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise MalformedFileError(
            f"Invalid JSON syntax in {path} at line {exc.lineno}, column {exc.colno}: {exc.msg}",
            hint="Validate the JSON file (check missing commas, quotes, or trailing commas).",
        ) from exc

    records = _extract_json_records(payload, path)
    df = pd.DataFrame(records).fillna("")
    df = _normalize_columns(df)

    return LoadedDataset(
        dataframe=df,
        source_path=path,
        file_format="json",
        encoding=encoding,
        row_number_offset=1,
    )


def read_dataset(path: Path | str) -> LoadedDataset:
    """Validate path/extension and load a CSV or JSON file as string-typed DataFrame."""
    file_path = Path(path)
    if not file_path.exists():
        raise InputFileError(
            f"Input file not found: {file_path}",
            hint="Verify the file path and try again.",
        )
    if file_path.is_dir():
        raise InputFileError(
            f"Input path is a directory, not a file: {file_path}",
            hint="Pass a specific .csv or .json file path.",
        )

    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFormatError(
            f"Unsupported file format {suffix or '(no extension)'!r} for {file_path.name}.",
            hint=f"Supported formats are: {', '.join(sorted(SUPPORTED_EXTENSIONS))}.",
        )

    logger.info("Reading %s file: %s", suffix.lstrip(".").upper(), file_path)
    dataset = _read_csv(file_path) if suffix == ".csv" else _read_json(file_path)
    logger.info(
        "Loaded %d rows and %d columns (encoding=%s)",
        len(dataset.dataframe),
        len(dataset.dataframe.columns),
        dataset.encoding,
    )
    return dataset
