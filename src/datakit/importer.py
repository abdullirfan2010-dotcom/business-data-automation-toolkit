"""Multi-source, multi-format importer with archive extraction, multi-file merging, and preview.

Implements the OpenRefine-inspired import specification:
  1. Local files & archives (`.zip`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.gz`, `.bz2`; rejects `.rar`)
  2. Direct Web URLs (rejects Google Sheets URLs with clear hint)
  3. Clipboard paste (auto-detects comma, tab, or line-delimited items)
  4. Read-only SQLite (local `.db`/`.sqlite` files; blocks data-modifying SQL statements)
  5. Google Sheets by URL (public/link-shared sheets exported as CSV)

Multi-file merge rule:
  - Rows append sequentially in input order.
  - A `source_file` column is prepended tracking each row's originating filename or URL.
  - Matching column names merge; new columns are appended at the end.
"""

from __future__ import annotations

import bz2
import csv
import gzip
import io
import json
import re
import sqlite3
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import charset_normalizer
import openpyxl
import requests

from datakit.exceptions import DataKitError, MalformedFileError, UnsupportedFormatError

SUPPORTED_ARCHIVE_SUFFIXES = (".zip", ".tar.gz", ".tgz", ".tar.bz2", ".gz", ".bz2")
_READ_ONLY_PREFIXES = ("SELECT", "WITH", "PRAGMA", "EXPLAIN")
_FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|VACUUM|GRANT|REVOKE)\b",
    re.IGNORECASE,
)
_GSHEET_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9-_]+)")
_GSHEET_GID_RE = re.compile(r"[#&?]gid=(\d+)")


@dataclass(frozen=True)
class ParseOptions:
    """User-configurable parsing options applied before project creation."""

    format_override: str = "auto"  # auto | csv | tsv | txt | json | xml | xlsx
    separator: str | None = None
    header_row: int = 1  # 1-based row index; 0 means generate col_1, col_2...
    skip_rows: int = 0
    row_limit: int | None = None
    encoding: str = "auto"  # auto | utf-8 | utf-8-sig | utf-16 | latin-1 | ascii
    sheet_name: str | None = None
    store_archive_file: bool = False


@dataclass(frozen=True)
class ParsedTable:
    """Normalized table produced by a single file/source before merging."""

    source_name: str
    detected_format: str
    encoding: str
    columns: list[str]
    rows: list[dict[str, str]]
    worksheets: list[dict[str, Any]] = field(default_factory=list)
    archive_origin: str | None = None


def detect_encoding(raw_bytes: bytes, preferred: str = "auto") -> tuple[str, str]:
    if preferred and preferred.lower() != "auto":
        try:
            return raw_bytes.decode(preferred), preferred
        except (UnicodeDecodeError, LookupError) as exc:
            raise MalformedFileError(
                f"Failed to decode input with encoding {preferred!r}: {exc}",
                hint="Try 'auto', 'utf-8', 'utf-8-sig', or 'latin-1'.",
            ) from exc

    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return raw_bytes.decode("utf-8-sig"), "utf-8-sig"
    try:
        return raw_bytes.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass

    match = charset_normalizer.from_bytes(raw_bytes).best()
    if match is not None and match.encoding:
        return str(match), match.encoding
    return raw_bytes.decode("latin-1", errors="replace"), "latin-1"


def _make_unique_headers(raw_headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for idx, cell in enumerate(raw_headers, start=1):
        name = str(cell).strip() or f"column_{idx}"
        if name in seen:
            seen[name] += 1
            out.append(f"{name}_{seen[name]}")
        else:
            seen[name] = 1
            out.append(name)
    return out


def _apply_row_matrix(
    matrix: list[list[str]],
    opts: ParseOptions,
) -> tuple[list[str], list[dict[str, str]]]:
    sliced = matrix[opts.skip_rows :] if opts.skip_rows > 0 else matrix
    if not sliced:
        return [], []

    if opts.header_row and opts.header_row >= 1:
        header_idx = min(opts.header_row - 1, len(sliced) - 1)
        headers = _make_unique_headers(sliced[header_idx])
        data_rows = sliced[header_idx + 1 :]
    else:
        max_len = max(len(r) for r in sliced)
        headers = [f"column_{i}" for i in range(1, max_len + 1)]
        data_rows = sliced

    if opts.row_limit is not None and opts.row_limit > 0:
        data_rows = data_rows[: opts.row_limit]

    records: list[dict[str, str]] = []
    for row in data_rows:
        if not any(str(c).strip() for c in row):
            continue
        rec = {
            col: ("" if i >= len(row) or row[i] is None else str(row[i]))
            for i, col in enumerate(headers)
        }
        records.append(rec)
    return headers, records


def _detect_delimiter(text: str, fmt_hint: str, custom_sep: str | None) -> str:
    if custom_sep:
        return "\t" if custom_sep == "\\t" else custom_sep
    if fmt_hint == "tsv":
        return "\t"
    sample = "\n".join(text.splitlines()[:10])
    if "\t" in sample and sample.count("\t") >= sample.count(","):
        return "\t"
    if ";" in sample and sample.count(";") > sample.count(","):
        return ";"
    return ","


def _parse_delimited_text(text: str, fmt_hint: str, opts: ParseOptions) -> tuple[list[str], list[dict[str, str]]]:
    sep = _detect_delimiter(text, fmt_hint, opts.separator)
    # Line-delimited plain text list (no delimiter present at all)
    if fmt_hint == "txt" and not opts.separator and sep not in text and "\t" not in text:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        sliced = lines[opts.skip_rows :] if opts.skip_rows > 0 else lines
        if opts.row_limit and opts.row_limit > 0:
            sliced = sliced[: opts.row_limit]
        return ["value"], [{"value": ln} for ln in sliced]

    reader = csv.reader(io.StringIO(text), delimiter=sep)
    matrix = [list(row) for row in reader]
    return _apply_row_matrix(matrix, opts)


def _parse_json_bytes(raw_bytes: bytes, opts: ParseOptions) -> tuple[list[str], list[dict[str, str]], str]:
    text, enc = detect_encoding(raw_bytes, opts.encoding)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise MalformedFileError(f"Invalid JSON syntax: {exc.msg} (line {exc.lineno})") from exc

    records: Any = payload
    if isinstance(payload, dict):
        for key in ("records", "data", "items", "rows", "orders", "customers", "invoices"):
            if key in payload and isinstance(payload[key], list):
                records = payload[key]
                break
        else:
            records = [payload]

    if not isinstance(records, list):
        raise MalformedFileError("JSON root must be an array of objects or a wrapped records list.")

    cols: list[str] = []
    seen_cols: set[str] = set()
    rows: list[dict[str, str]] = []
    for item in records[opts.skip_rows :]:
        if opts.row_limit and len(rows) >= opts.row_limit:
            break
        if not isinstance(item, dict):
            item = {"value": item}
        row_out: dict[str, str] = {}
        for k, v in item.items():
            ck = str(k).strip()
            if ck not in seen_cols:
                seen_cols.add(ck)
                cols.append(ck)
            row_out[ck] = "" if v is None else (json.dumps(v) if isinstance(v, (dict, list)) else str(v))
        rows.append(row_out)

    # Normalize missing keys across ragged JSON objects
    normalized = [{c: r.get(c, "") for c in cols} for r in rows]
    return cols, normalized, enc


def _parse_xml_bytes(raw_bytes: bytes, opts: ParseOptions) -> tuple[list[str], list[dict[str, str]], str]:
    text, enc = detect_encoding(raw_bytes, opts.encoding)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise MalformedFileError(f"Invalid XML syntax: {exc}") from exc

    children = list(root)
    if not children:
        return ["tag", "text"], [{"tag": root.tag, "text": (root.text or "").strip()}], enc

    cols: list[str] = []
    seen: set[str] = set()
    rows: list[dict[str, str]] = []
    for elem in children[opts.skip_rows :]:
        if opts.row_limit and len(rows) >= opts.row_limit:
            break
        row_dict: dict[str, str] = {}
        for attr_k, attr_v in elem.attrib.items():
            key = f"@{attr_k}"
            if key not in seen:
                seen.add(key)
                cols.append(key)
            row_dict[key] = str(attr_v)
        sub_elems = list(elem)
        if sub_elems:
            for sub in sub_elems:
                key = sub.tag.split("}")[-1]
                if key not in seen:
                    seen.add(key)
                    cols.append(key)
                row_dict[key] = (sub.text or "").strip()
        else:
            key = elem.tag.split("}")[-1]
            if key not in seen:
                seen.add(key)
                cols.append(key)
            row_dict[key] = (elem.text or "").strip()
        rows.append(row_dict)

    normalized = [{c: r.get(c, "") for c in cols} for r in rows]
    return cols, normalized, enc


def _parse_xlsx_bytes(raw_bytes: bytes, opts: ParseOptions) -> tuple[list[str], list[dict[str, str]], list[dict[str, Any]]]:
    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
    except Exception as exc:
        raise MalformedFileError(
            f"Unable to read Excel workbook: {exc}",
            hint="Strict Open XML .xlsx is not supported — re-save as standard Excel Workbook (.xlsx).",
        ) from exc

    worksheets: list[dict[str, Any]] = []
    for name in wb.sheetnames:
        ws = wb[name]
        worksheets.append({"name": name, "row_count": max(0, (ws.max_row or 0))})

    target_name = opts.sheet_name if opts.sheet_name in wb.sheetnames else wb.sheetnames[0]
    ws = wb[target_name]
    matrix: list[list[str]] = []
    for row in ws.iter_rows(values_only=True):
        matrix.append(["" if v is None else str(v) for v in row])
    wb.close()

    cols, rows = _apply_row_matrix(matrix, opts)
    return cols, rows, worksheets


def _infer_format(filename: str, fmt_override: str) -> str:
    if fmt_override and fmt_override.lower() != "auto":
        return fmt_override.lower()
    lower = filename.lower()
    if lower.endswith(".tsv"):
        return "tsv"
    if lower.endswith(".json") or lower.endswith(".jsonld"):
        return "json"
    if lower.endswith(".xml"):
        return "xml"
    if lower.endswith(".xlsx") or lower.endswith(".xlsm"):
        return "xlsx"
    if lower.endswith(".txt"):
        return "txt"
    return "csv"


def parse_single_file(
    filename: str,
    raw_bytes: bytes,
    opts: ParseOptions | None = None,
    *,
    archive_origin: str | None = None,
) -> ParsedTable:
    """Parse one raw file byte payload according to extension or override options."""
    options = opts or ParseOptions()
    if not raw_bytes:
        raise MalformedFileError(f"File is empty (0 bytes): {filename}")

    fmt = _infer_format(filename, options.format_override)
    if fmt == "json":
        cols, rows, enc = _parse_json_bytes(raw_bytes, options)
        return ParsedTable(filename, "json", enc, cols, rows, archive_origin=archive_origin)
    if fmt == "xml":
        cols, rows, enc = _parse_xml_bytes(raw_bytes, options)
        return ParsedTable(filename, "xml", enc, cols, rows, archive_origin=archive_origin)
    if fmt == "xlsx":
        cols, rows, sheets = _parse_xlsx_bytes(raw_bytes, options)
        return ParsedTable(filename, "xlsx", "binary/xlsx", cols, rows, worksheets=sheets, archive_origin=archive_origin)

    text, enc = detect_encoding(raw_bytes, options.encoding)
    cols, rows = _parse_delimited_text(text, fmt, options)
    return ParsedTable(filename, fmt, enc, cols, rows, archive_origin=archive_origin)


def extract_uploaded_files(files: list[tuple[str, bytes]]) -> list[tuple[str, bytes, str | None]]:
    """Expand supported archives (`.zip`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.gz`, `.bz2`); reject `.rar`."""
    expanded: list[tuple[str, bytes, str | None]] = []

    for filename, content in files:
        lower = filename.lower()
        if lower.endswith(".rar"):
            raise UnsupportedFormatError(
                f"Archive format '.rar' is not supported ({filename}).",
                hint="Re-pack as .zip, .tar.gz, .tgz, .tar.bz2, .gz, or .bz2.",
            )

        if lower.endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as zf:
                    for info in zf.infolist():
                        if info.is_dir() or Path(info.filename).name.startswith("."):
                            continue
                        expanded.append((Path(info.filename).name, zf.read(info.filename), filename))
            except zipfile.BadZipFile as exc:
                raise MalformedFileError(f"Corrupt .zip archive '{filename}': {exc}") from exc
            continue

        if lower.endswith((".tar.gz", ".tgz", ".tar.bz2")):
            try:
                with tarfile.open(fileobj=io.BytesIO(content), mode="r:*") as tf:
                    for member in tf.getmembers():
                        if not member.isfile() or Path(member.name).name.startswith("."):
                            continue
                        extracted = tf.extractfile(member)
                        if extracted is not None:
                            expanded.append((Path(member.name).name, extracted.read(), filename))
            except tarfile.TarError as exc:
                raise MalformedFileError(f"Corrupt tar archive '{filename}': {exc}") from exc
            continue

        if lower.endswith(".gz"):
            inner_name = filename[:-3] or "extracted.csv"
            expanded.append((inner_name, gzip.decompress(content), filename))
            continue

        if lower.endswith(".bz2"):
            inner_name = filename[:-4] or "extracted.csv"
            expanded.append((inner_name, bz2.decompress(content), filename))
            continue

        expanded.append((filename, content, None))

    if not expanded:
        raise MalformedFileError("No readable data files found in the uploaded input.")
    return expanded


def merge_tables(
    tables: list[ParsedTable],
    *,
    store_archive_file: bool = False,
) -> tuple[list[str], list[dict[str, str]]]:
    """Merge one or more parsed tables sequentially following OpenRefine multi-file rules.

    - Single file without `store_archive_file`: keeps original columns as-is.
    - Multiple files (or `store_archive_file=True`): prepends `source_file` (and optional `archive_file`),
      merges matching columns, and appends new columns in order of appearance.
    """
    if not tables:
        return [], []

    prepend_source = len(tables) > 1
    include_archive = store_archive_file and any(t.archive_origin for t in tables)

    merged_cols: list[str] = []
    if prepend_source:
        merged_cols.append("source_file")
    if include_archive:
        merged_cols.append("archive_file")

    for tbl in tables:
        for col in tbl.columns:
            if col not in merged_cols:
                merged_cols.append(col)

    merged_rows: list[dict[str, str]] = []
    for tbl in tables:
        for row in tbl.rows:
            out: dict[str, str] = {c: "" for c in merged_cols}
            if prepend_source:
                out["source_file"] = tbl.source_name
            if include_archive:
                out["archive_file"] = tbl.archive_origin or ""
            for col in tbl.columns:
                out[col] = row.get(col, "")
            merged_rows.append(out)

    return merged_cols, merged_rows


def fetch_url_bytes(url: str, *, allow_gsheets: bool = False, timeout: int = 20) -> tuple[str, bytes]:
    """Safely fetch a remote HTTP(S) file or Google Sheet CSV export."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise DataKitError("Only http:// and https:// URLs are supported.")

    is_gsheet = "docs.google.com/spreadsheets" in cleaned.lower()
    if is_gsheet and not allow_gsheets:
        raise DataKitError(
            "Google Sheets URLs cannot be imported from the Web URL tab.",
            hint="Switch to the 'Google Sheet URL' tab to import link-shared spreadsheets.",
        )

    target_url = cleaned
    name_hint = Path(parsed.path).name or "remote_data.csv"

    if is_gsheet:
        match = _GSHEET_ID_RE.search(cleaned)
        if not match:
            raise DataKitError("Could not extract Google Sheet ID from URL.")
        sheet_id = match.group(1)
        gid_match = _GSHEET_GID_RE.search(cleaned)
        gid = gid_match.group(1) if gid_match else "0"
        target_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
        name_hint = f"gsheet_{sheet_id[:8]}.csv"

    try:
        resp = requests.get(target_url, timeout=timeout, headers={"User-Agent": "BadDrop-DataKit/1.2"})
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise DataKitError(
            f"Failed to download remote data from {cleaned}: {exc}",
            hint="Verify the URL is publicly accessible (link-shared for Google Sheets).",
        ) from exc

    return name_hint, resp.content


def parse_clipboard_text(raw_text: str, opts: ParseOptions | None = None) -> ParsedTable:
    """Parse pasted clipboard text (auto-detecting comma, tab, or newline-delimited lists)."""
    options = opts or ParseOptions()
    if not raw_text.strip():
        raise MalformedFileError("Clipboard content is empty.")
    fmt = options.format_override if options.format_override != "auto" else "txt"
    if fmt == "txt" and ("," in raw_text or "\t" in raw_text or options.separator):
        fmt = "tsv" if "\t" in raw_text and raw_text.count("\t") >= raw_text.count(",") else "csv"
    cols, rows = _parse_delimited_text(raw_text, fmt, options)
    return ParsedTable("clipboard_paste", fmt, "utf-8", cols, rows)


def validate_readonly_sql(query: str) -> str:
    """Ensure SQL query is strictly read-only; block INSERT/UPDATE/DELETE/DROP/ALTER/etc."""
    stripped = query.strip().rstrip(";").strip()
    if not stripped:
        raise DataKitError("SQL query cannot be empty.")
    if ";" in stripped:
        raise DataKitError("Only a single read-only SQL statement is permitted per execution.")
    first_word = stripped.split(None, 1)[0].upper()
    if first_word not in _READ_ONLY_PREFIXES or _FORBIDDEN_SQL_RE.search(stripped):
        raise DataKitError(
            "Data-modifying SQL statements are blocked for safety.",
            hint="Only read-only queries (SELECT, WITH, PRAGMA, EXPLAIN) are allowed.",
        )
    return stripped


def run_sqlite_query(
    db_path: str,
    query: str | None = None,
    *,
    row_limit: int = 1000,
) -> tuple[list[str], list[dict[str, str]], list[str]]:
    """Open a local SQLite database strictly in read-only URI mode and run an optional query."""
    path = Path(db_path.strip())
    if not path.exists() or not path.is_file():
        raise DataKitError(
            f"SQLite database file not found: {path}",
            hint="Provide a valid local path to a .db or .sqlite file.",
        )

    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        raise DataKitError(f"Unable to open SQLite database in read-only mode: {exc}") from exc

    try:
        cur = conn.cursor()
        tables = [
            r[0]
            for r in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        if not query:
            return [], [], tables

        safe_sql = validate_readonly_sql(query)
        cur.execute(safe_sql)
        cols = [d[0] for d in (cur.description or [])]
        fetched = cur.fetchmany(row_limit) if row_limit > 0 else cur.fetchall()
        rows = [{c: "" if v is None else str(v) for c, v in zip(cols, rec)} for rec in fetched]
        return cols, rows, tables
    except sqlite3.Error as exc:
        raise DataKitError(f"SQL query error: {exc}") from exc
    finally:
        conn.close()
