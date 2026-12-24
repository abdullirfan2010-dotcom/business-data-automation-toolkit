"""FastAPI backend powering BadDrop's OpenRefine-style Project Workspace & Import Studio.

Launch locally with:
    python -m uvicorn datakit.api:app --reload --port 8000
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from datakit.exceptions import DataKitError, SchemaValidationError
from datakit.schemas import resolve_schema
from datakit.studio import (
    CleaningOptions,
    compute_cleaning_plan,
    profile_table,
    serialize_export_bytes,
    validate_table,
)
from datakit.transformer import transform_dataset
from datakit.validator import validate_dataset
from datakit.importer import (
    ParseOptions,
    extract_uploaded_files,
    fetch_url_bytes,
    merge_tables,
    parse_clipboard_text,
    parse_single_file,
    run_sqlite_query,
)
from datakit.workspace import WorkspaceManager

workspace_manager = WorkspaceManager()


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    workspace_manager.start_autosave()
    yield
    workspace_manager.stop_autosave()


app = FastAPI(
    title="BadDrop DataKit API",
    version="1.2.0",
    description="Non-destructive data cleaning, multi-format import, and workspace backend.",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _handle_err(exc: DataKitError) -> HTTPException:
    detail = f"{exc.message} {exc.hint}".strip() if exc.hint else exc.message
    return HTTPException(status_code=400, detail=detail)


class CellEditBody(BaseModel):
    row_index: int
    column: str
    value: str


class FlagToggleBody(BaseModel):
    row_index: int
    field: str  # "starred" | "flagged"
    value: bool


class TransformBody(BaseModel):
    column: str
    mode: str  # "trim" | "lower" | "upper" | "title"


class RenameProjectBody(BaseModel):
    name: str
    tags: list[str] | None = None


class ClipboardImportBody(BaseModel):
    text: str
    name: str = "Clipboard Import"
    tags: list[str] = Field(default_factory=list)
    description: str = ""
    format_override: str = "auto"
    separator: str | None = None
    header_row: int = 1
    skip_rows: int = 0
    row_limit: int | None = None
    encoding: str = "auto"


class UrlImportBody(BaseModel):
    urls: list[str]
    selected_urls: list[str] | None = None
    allow_gsheets: bool = False
    name: str = "Remote Import"
    tags: list[str] = Field(default_factory=list)
    description: str = ""
    format_override: str = "auto"
    separator: str | None = None
    header_row: int = 1
    skip_rows: int = 0
    row_limit: int | None = None
    encoding: str = "auto"


class SqlRequestBody(BaseModel):
    name: str = "Local SQLite"
    engine: str = "sqlite"
    database: str
    host: str = ""
    port: str = ""
    username: str = ""
    query: str | None = None
    save_connection: bool = False
    project_name: str | None = None
    tags: list[str] = Field(default_factory=list)
    row_limit: int = 1000


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": "1.2.0",
        "autosave_interval_seconds": workspace_manager.autosave_interval_seconds,
        "supported_archives": [".zip", ".tar.gz", ".tgz", ".tar.bz2", ".gz", ".bz2"],
    }


def _profile_custom_workspace(
    columns: list[str],
    rows: list[dict[str, str]],
    name: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], dict[str, int], dict[str, int], int, int]:
    """Lightweight real quality profiler for arbitrary uploaded datasets without a preset schema."""
    email_re = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    exceptions: list[dict[str, Any]] = []
    clean_rows: list[dict[str, Any]] = []
    failed_indices: set[int] = set()
    code_counts: Counter[str] = Counter()
    col_counts: Counter[str] = Counter()

    # Infer candidate email columns
    email_cols = {c for c in columns if "email" in c.lower()}
    # Infer if first column is a likely ID column
    pk_col = columns[0] if columns and any(tok in columns[0].lower() for tok in ("id", "code", "key")) else ""
    seen_pk: dict[str, int] = {}

    for idx, row in enumerate(rows):
        row_num = idx + 2
        raw_payload = {c: str(row.get(c, "")) for c in columns}
        rec_id = raw_payload.get(pk_col, "").strip() if pk_col else f"ROW-{row_num}"
        if not rec_id:
            rec_id = f"<row:{row_num}>"
        row_errs: list[dict[str, Any]] = []

        for col in columns:
            val = raw_payload[col]
            if col in email_cols and val.strip() and not email_re.match(val.strip()):
                row_errs.append(
                    {
                        "row_number": row_num,
                        "row_index": idx,
                        "record_id": rec_id,
                        "column": col,
                        "error_code": "INVALID_EMAIL",
                        "reason": f"Value in '{col}' is not a valid email address",
                        "original_value": val,
                        "raw_payload": raw_payload,
                    }
                )
            elif col != "original_value" and val.strip() == "":
                row_errs.append(
                    {
                        "row_number": row_num,
                        "row_index": idx,
                        "record_id": rec_id,
                        "column": col,
                        "error_code": "MISSING_REQUIRED",
                        "reason": f"Field '{col}' is blank or missing",
                        "original_value": val,
                        "raw_payload": raw_payload,
                    }
                )

        if pk_col and raw_payload.get(pk_col, "").strip():
            key_norm = raw_payload[pk_col].strip().upper()
            if key_norm in seen_pk:
                row_errs.append(
                    {
                        "row_number": row_num,
                        "row_index": idx,
                        "record_id": rec_id,
                        "column": pk_col,
                        "error_code": "DUPLICATE_ID",
                        "reason": f"Duplicate '{pk_col}' (first seen at row {seen_pk[key_norm]})",
                        "original_value": raw_payload[pk_col],
                        "raw_payload": raw_payload,
                    }
                )
            else:
                seen_pk[key_norm] = row_num

        if row_errs:
            failed_indices.add(idx)
            for err in row_errs:
                code_counts[err["error_code"]] += 1
                col_counts[err["column"]] += 1
            exceptions.extend(row_errs)
        else:
            clean_rows.append(raw_payload)

    inferred_schema = {
        "name": re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_") or "custom",
        "version": "inferred",
        "description": f"Auto-profiled schema inferred from imported workspace '{name}'.",
        "primary_key": pk_col or (columns[0] if columns else "row_index"),
        "fields": [
            {
                "name": col,
                "type": "email" if col in email_cols else "string",
                "required": col != "original_value",
            }
            for col in columns
        ],
        "cross_field_checks": [],
        "derived_fields": [],
    }
    return (
        inferred_schema,
        clean_rows,
        exceptions,
        dict(code_counts.most_common()),
        dict(col_counts.most_common()),
        len(clean_rows),
        len(failed_indices),
    )


def _build_workspace_bundle(project_id: str) -> dict[str, Any]:
    started = time.perf_counter()
    ws = workspace_manager.load_project(project_id)
    meta = ws.meta
    columns = ws.columns
    rows = ws.rows
    df = pd.DataFrame(rows, columns=columns).fillna("")

    # Compute deterministic SHA-256 of active working rows
    raw_bytes = json.dumps(rows, sort_keys=True, ensure_ascii=False).encode("utf-8")
    input_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    config_sha256 = hashlib.sha256(f"{meta.get('name')}:{','.join(columns)}".encode("utf-8")).hexdigest()

    matched_schema = None
    try:
        candidate = resolve_schema([c.strip().lower() for c in columns], requested="auto", filename=meta.get("name", ""))
        lower_df = df.copy()
        lower_df.columns = [c.strip().lower() for c in lower_df.columns]
        # Only use preset schema if all required columns are present.
        if set(candidate.required_columns).issubset(set(lower_df.columns)):
            matched_schema = candidate
            val_res = validate_dataset(lower_df, candidate, row_number_offset=2, row_index_offset=0)
            clean_df = transform_dataset(val_res.valid_df, candidate)
            clean_rows = clean_df.to_dict(orient="records")
            exceptions = [e.to_dict(serialize_payload=False) for e in val_res.exceptions]
            err_by_code = val_res.error_counts_by_code
            err_by_col = val_res.error_counts_by_column
            passed = val_res.passed_rows
            failed = val_res.failed_rows
            schema_dict = {
                "name": candidate.name,
                "version": candidate.version,
                "description": candidate.description,
                "primary_key": candidate.primary_key,
                "fields": [
                    {
                        "name": f.name,
                        "type": f.field_type,
                        "required": f.required,
                        "min_value": f.min_value,
                        "max_value": f.max_value,
                        "allowed_values": sorted(f.allowed_values) if f.allowed_values else None,
                        "uppercase_on_transform": f.uppercase_on_transform,
                        "lowercase_on_transform": f.lowercase_on_transform,
                        "default_if_missing": f.default_if_missing,
                    }
                    for f in candidate.fields
                ],
                "cross_field_checks": [
                    {
                        "kind": c.kind,
                        "left": c.left,
                        "right": c.right,
                        "target": c.target,
                        "tolerance": c.tolerance,
                        "error_code": c.error_code,
                    }
                    for c in candidate.cross_field_checks
                ],
                "derived_fields": [
                    {
                        "name": d.name,
                        "kind": d.kind,
                        "left": d.left,
                        "right": d.right,
                        "source": d.source,
                        "length": d.length,
                    }
                    for d in candidate.derived_fields
                ],
            }
    except SchemaValidationError:
        matched_schema = None

    if matched_schema is None:
        (
            schema_dict,
            clean_rows,
            exceptions,
            err_by_code,
            err_by_col,
            passed,
            failed,
        ) = _profile_custom_workspace(columns, rows, meta.get("name", project_id))

    duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
    total = len(rows)
    pass_rate = round((passed / total) * 100.0, 2) if total > 0 else 0.0
    sla_status = "PASS" if pass_rate >= 90.0 else "BREACH"
    manual_secs = total * 20.0
    auto_secs = max(duration_ms / 1000.0, 0.0001)
    src_label = (meta.get("source_files") or [meta.get("name", project_id)])[0]
    ext = Path(src_label).suffix.lstrip(".").lower() or "csv"

    summary = {
        "run_id": project_id,
        "toolkit_version": "1.2.0",
        "timestamp_utc": meta.get("updated_at", meta.get("created_at", "")),
        "input_file": f"projects/{project_id}/raw/{src_label}",
        "input_sha256": input_sha256,
        "config_sha256": config_sha256,
        "file_format": ext,
        "encoding": "utf-8",
        "schema": schema_dict["name"],
        "schema_version": schema_dict["version"],
        "processing_mode": "workspace_live",
        "chunk_size": 0,
        "chunks_processed": 1,
        "duration_ms": duration_ms,
        "total_rows": total,
        "passed_rows": passed,
        "failed_rows": failed,
        "total_errors": len(exceptions),
        "pass_rate_pct": pass_rate,
        "quality_score_before_pct": pass_rate,
        "quality_score_after_pct": 100.0 if passed > 0 else 0.0,
        "sla_calibration": {
            "min_pass_rate_pct": 90.0,
            "actual_pass_rate_pct": pass_rate,
            "sla_status": sla_status,
        },
        "error_breakdown_by_code": err_by_code,
        "error_breakdown_by_column": err_by_col,
        "productivity_estimate": {
            "is_estimate": True,
            "methodology_note": "Estimated ROI based on configurable manual review baseline (20 s/row). Not measured human timing.",
            "assumed_manual_seconds_per_row": 20.0,
            "estimated_manual_minutes": round(manual_secs / 60.0, 2),
            "automated_seconds": round(auto_secs, 4),
            "estimated_time_saved_pct": round(max(0.0, (1.0 - auto_secs / max(manual_secs, 1.0)) * 100.0), 4),
            "estimated_speedup_factor": round(manual_secs / auto_secs, 1),
        },
        "invariants_verified": {
            "total_eq_passed_plus_failed": total == (passed + failed),
        },
        "output_files": {
            "clean": [f"/api/projects/{project_id}/export?fmt=csv"],
            "exceptions": [f"projects/{project_id}/history.json"],
            "log": "logs/application.log",
        },
    }

    manifest = {
        "manifest_version": "1.0.0",
        "run_id": project_id,
        "toolkit_version": "1.2.0",
        "timestamp_utc": summary["timestamp_utc"],
        "input_file": summary["input_file"],
        "input_sha256": input_sha256,
        "config_sha256": config_sha256,
        "schema_name": schema_dict["name"],
        "schema_version": schema_dict["version"],
        "processing_mode": "workspace_live",
        "chunk_size": 0,
        "chunks_processed": 1,
        "total_rows": total,
        "passed_rows": passed,
        "failed_rows": failed,
        "total_errors": len(exceptions),
        "sla_status": sla_status,
        "invariants_ok": total == (passed + failed),
        "artifacts": {
            "clean": [f"projects/{project_id}/data.json"],
            "exceptions": [f"projects/{project_id}/history.json"],
            "summary_json": f"projects/{project_id}/meta.json",
            "summary_md": None,
            "html_report": None,
            "log": "logs/application.log",
        },
    }

    return {
        "key": project_id,
        "label": meta.get("name", project_id),
        "summary": summary,
        "manifest": manifest,
        "schema": schema_dict,
        "clean_rows": clean_rows,
        "exceptions": exceptions,
    }


@app.get("/api/dashboard-data")
def get_live_dashboard_data() -> dict[str, Any]:
    """Return baseline datakit bundles PLUS all live user-imported project workspaces."""
    root = Path(__file__).resolve().parent.parent.parent
    static_path = root / "meridian" / "public" / "data" / "dashboard_data.json"

    datasets: list[dict[str, Any]] = []
    toolkit_version = "1.2.0"
    if static_path.exists():
        base_payload = json.loads(static_path.read_text(encoding="utf-8"))
        datasets.extend(base_payload.get("datasets", []))
        toolkit_version = base_payload.get("toolkit_version", toolkit_version)

    # Append live-validated / profiled workspace projects so importing a file updates EVERY module!
    for proj in workspace_manager.list_projects(sort_by="updated_at", descending=True):
        pid = proj.get("project_id")
        if not pid:
            continue
        try:
            datasets.append(_build_workspace_bundle(pid))
        except Exception:
            continue

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "toolkit_version": toolkit_version,
        "datasets": datasets,
    }


@app.get("/api/projects")
def list_projects(
    sort_by: str = Query(default="updated_at", pattern="^(updated_at|name|row_count)$"),
    descending: bool = True,
) -> dict[str, Any]:
    return {"projects": workspace_manager.list_projects(sort_by=sort_by, descending=descending)}


@app.post("/api/projects/preview-files")
async def preview_files(
    files: list[UploadFile] = File(...),
    format_override: str = Form("auto"),
    separator: str = Form(""),
    header_row: int = Form(1),
    skip_rows: int = Form(0),
    row_limit: int = Form(0),
    encoding: str = Form("auto"),
    sheet_name: str = Form(""),
    store_archive_file: bool = Form(False),
) -> dict[str, Any]:
    try:
        raw_files = [(f.filename or "upload.csv", await f.read()) for f in files]
        expanded = extract_uploaded_files(raw_files)
        opts = ParseOptions(
            format_override=format_override,
            separator=separator or None,
            header_row=header_row,
            skip_rows=skip_rows,
            row_limit=row_limit or None,
            encoding=encoding,
            sheet_name=sheet_name or None,
            store_archive_file=store_archive_file,
        )
        tables = [parse_single_file(name, data, opts, archive_origin=origin) for name, data, origin in expanded]
        cols, rows = merge_tables(tables, store_archive_file=store_archive_file)
        sheets = []
        for t in tables:
            for s in t.worksheets:
                sheets.append({"file": t.source_name, **s})
        return {
            "files": [
                {
                    "name": t.source_name,
                    "format": t.detected_format,
                    "encoding": t.encoding,
                    "row_count": len(t.rows),
                    "archive_origin": t.archive_origin,
                }
                for t in tables
            ],
            "worksheets": sheets,
            "columns": cols,
            "total_rows": len(rows),
            "preview_rows": rows[:100],
        }
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/import-files")
async def import_files(
    files: list[UploadFile] = File(...),
    name: str = Form("Imported Project"),
    tags: str = Form(""),
    description: str = Form(""),
    format_override: str = Form("auto"),
    separator: str = Form(""),
    header_row: int = Form(1),
    skip_rows: int = Form(0),
    row_limit: int = Form(0),
    encoding: str = Form("auto"),
    sheet_name: str = Form(""),
    store_archive_file: bool = Form(False),
) -> dict[str, Any]:
    try:
        raw_files = [(f.filename or "upload.csv", await f.read()) for f in files]
        expanded = extract_uploaded_files(raw_files)
        opts = ParseOptions(
            format_override=format_override,
            separator=separator or None,
            header_row=header_row,
            skip_rows=skip_rows,
            row_limit=row_limit or None,
            encoding=encoding,
            sheet_name=sheet_name or None,
            store_archive_file=store_archive_file,
        )
        tables = [parse_single_file(n, data, opts, archive_origin=origin) for n, data, origin in expanded]
        cols, rows = merge_tables(tables, store_archive_file=store_archive_file)
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]
        ws = workspace_manager.create_project(
            name=name,
            columns=cols,
            rows=rows,
            source_files=[t.source_name for t in tables],
            raw_blobs=raw_files,
            tags=tag_list,
            description=description,
        )
        # Store each uploaded file individually for File-wise Results & Original File Protection.
        raw_lookup = {Path(n).name: b for n, b in raw_files}
        for tbl in tables:
            workspace_manager.add_project_file(
                ws.project_id,
                file_name=tbl.source_name,
                file_format=tbl.detected_format,
                encoding=tbl.encoding,
                columns=tbl.columns,
                rows=tbl.rows,
                raw_bytes=raw_lookup.get(Path(tbl.source_name).name),
            )
        return {"project": ws.meta}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/preview-clipboard")
def preview_clipboard(body: ClipboardImportBody) -> dict[str, Any]:
    try:
        opts = ParseOptions(
            format_override=body.format_override,
            separator=body.separator,
            header_row=body.header_row,
            skip_rows=body.skip_rows,
            row_limit=body.row_limit,
            encoding=body.encoding,
        )
        tbl = parse_clipboard_text(body.text, opts)
        return {
            "detected_format": tbl.detected_format,
            "columns": tbl.columns,
            "total_rows": len(tbl.rows),
            "preview_rows": tbl.rows[:100],
        }
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/import-clipboard")
def import_clipboard(body: ClipboardImportBody) -> dict[str, Any]:
    try:
        opts = ParseOptions(
            format_override=body.format_override,
            separator=body.separator,
            header_row=body.header_row,
            skip_rows=body.skip_rows,
            row_limit=body.row_limit,
            encoding=body.encoding,
        )
        tbl = parse_clipboard_text(body.text, opts)
        ws = workspace_manager.create_project(
            name=body.name,
            columns=tbl.columns,
            rows=tbl.rows,
            source_files=["clipboard_paste"],
            raw_blobs=[("clipboard_paste.txt", body.text.encode("utf-8"))],
            tags=body.tags,
            description=body.description,
        )
        return {"project": ws.meta}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/preview-urls")
def preview_urls(body: UrlImportBody) -> dict[str, Any]:
    try:
        opts = ParseOptions(
            format_override=body.format_override,
            separator=body.separator,
            header_row=body.header_row,
            skip_rows=body.skip_rows,
            row_limit=body.row_limit,
            encoding=body.encoding,
        )
        urls = [u.strip() for u in body.urls if u.strip()]
        if not urls:
            raise DataKitError("Provide at least one URL.")
        tables = []
        for u in urls:
            name_hint, content = fetch_url_bytes(u, allow_gsheets=body.allow_gsheets)
            tables.append(parse_single_file(name_hint, content, opts))
        cols, rows = merge_tables(tables)
        return {
            "files": [
                {"url": u, "name": t.source_name, "format": t.detected_format, "encoding": t.encoding, "row_count": len(t.rows)}
                for u, t in zip(urls, tables)
            ],
            "columns": cols,
            "total_rows": len(rows),
            "preview_rows": rows[:100],
        }
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/import-urls")
def import_urls(body: UrlImportBody) -> dict[str, Any]:
    try:
        opts = ParseOptions(
            format_override=body.format_override,
            separator=body.separator,
            header_row=body.header_row,
            skip_rows=body.skip_rows,
            row_limit=body.row_limit,
            encoding=body.encoding,
        )
        chosen = [u.strip() for u in (body.selected_urls or body.urls) if u.strip()]
        if not chosen:
            raise DataKitError("Select at least one URL to import.")
        tables = []
        blobs: list[tuple[str, bytes]] = []
        for u in chosen:
            name_hint, content = fetch_url_bytes(u, allow_gsheets=body.allow_gsheets)
            tables.append(parse_single_file(name_hint, content, opts))
            blobs.append((name_hint, content))
        cols, rows = merge_tables(tables)
        ws = workspace_manager.create_project(
            name=body.name,
            columns=cols,
            rows=rows,
            source_files=chosen,
            raw_blobs=blobs,
            tags=body.tags,
            description=body.description,
        )
        return {"project": ws.meta}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.get("/api/sql/connections")
def get_sql_connections() -> dict[str, Any]:
    return {"connections": workspace_manager.list_saved_sql_connections()}


@app.post("/api/sql/test")
def test_sql_connection(body: SqlRequestBody) -> dict[str, Any]:
    if body.engine.lower() != "sqlite":
        raise HTTPException(
            status_code=400,
            detail=(
                f"Engine '{body.engine}' requires optional server driver/network access. "
                "Local read-only SQLite (.db/.sqlite) works immediately out of the box."
            ),
        )
    try:
        _, _, tables = run_sqlite_query(body.database)
        saved = None
        if body.save_connection:
            saved = workspace_manager.save_sql_connection(body.model_dump())
        return {"ok": True, "tables": tables, "saved_connections": saved}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/sql/query")
def query_sqlite(body: SqlRequestBody) -> dict[str, Any]:
    if body.engine.lower() != "sqlite":
        raise HTTPException(status_code=400, detail="Only local SQLite read-only queries are enabled in this build.")
    try:
        cols, rows, tables = run_sqlite_query(body.database, body.query, row_limit=body.row_limit)
        return {"columns": cols, "total_rows": len(rows), "preview_rows": rows[:100], "tables": tables}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/sql/import")
def import_sqlite(body: SqlRequestBody) -> dict[str, Any]:
    if body.engine.lower() != "sqlite":
        raise HTTPException(status_code=400, detail="Only local SQLite read-only imports are enabled in this build.")
    try:
        cols, rows, _ = run_sqlite_query(body.database, body.query, row_limit=body.row_limit)
        ws = workspace_manager.create_project(
            name=body.project_name or body.name or "SQLite Import",
            columns=cols,
            rows=rows,
            source_files=[body.database],
            tags=body.tags,
            description=f"Imported via read-only SQL query: {body.query}",
        )
        return {"project": ws.meta}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.get("/api/projects/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    try:
        ws = workspace_manager.load_project(project_id)
        return {
            "meta": ws.meta,
            "columns": ws.columns,
            "undo_count": len(ws.undo_stack),
            "redo_count": len(ws.redo_stack),
            "recent_history": ws.undo_stack[-15:][::-1],
        }
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.get("/api/projects/{project_id}/grid")
def get_project_grid(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=5, le=200),
    search: str = Query(default=""),
    sort_col: str = Query(default=""),
    sort_dir: str = Query(default="asc", pattern="^(asc|desc)$"),
    filter_col: str = Query(default=""),
    filter_val: str = Query(default=""),
    only_starred: bool = False,
    only_flagged: bool = False,
) -> dict[str, Any]:
    try:
        ws = workspace_manager.load_project(project_id)
        q = search.strip().lower()

        indexed = []
        for idx, row in enumerate(ws.rows):
            flags = ws.row_flags.get(str(idx), {"starred": False, "flagged": False})
            if only_starred and not flags.get("starred"):
                continue
            if only_flagged and not flags.get("flagged"):
                continue
            if filter_col and filter_col in ws.columns and filter_val != "":
                if str(row.get(filter_col, "")) != filter_val:
                    continue
            if q and not any(q in str(v).lower() for v in row.values()):
                continue
            indexed.append({"row_index": idx, "data": row, "starred": bool(flags.get("starred")), "flagged": bool(flags.get("flagged"))})

        if sort_col and sort_col in ws.columns:
            indexed.sort(key=lambda item: str(item["data"].get(sort_col, "")).lower(), reverse=(sort_dir == "desc"))

        # Compute quick facet counts for requested filter column
        facets: dict[str, list[dict[str, Any]]] = {}
        for col in ws.columns[:6]:
            counts: dict[str, int] = {}
            for row in ws.rows:
                val = str(row.get(col, "")) or "<blank>"
                counts[val] = counts.get(val, 0) + 1
            if 1 <= len(counts) <= 25:
                top = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:10]
                facets[col] = [{"value": k, "count": v} for k, v in top]

        total = len(indexed)
        start = (page - 1) * page_size
        slice_rows = indexed[start : start + page_size]

        return {
            "project_id": project_id,
            "columns": ws.columns,
            "total_rows": total,
            "unfiltered_rows": len(ws.rows),
            "page": page,
            "page_size": page_size,
            "rows": slice_rows,
            "facets": facets,
            "undo_count": len(ws.undo_stack),
            "redo_count": len(ws.redo_stack),
        }
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.patch("/api/projects/{project_id}")
def rename_project(project_id: str, body: RenameProjectBody) -> dict[str, Any]:
    try:
        return {"meta": workspace_manager.rename_project(project_id, body.name, body.tags)}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, Any]:
    try:
        workspace_manager.delete_project(project_id)
        return {"deleted": True, "project_id": project_id}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/{project_id}/cell")
def edit_cell(project_id: str, body: CellEditBody) -> dict[str, Any]:
    try:
        ws = workspace_manager.load_project(project_id)
        return ws.edit_cell(body.row_index, body.column, body.value)
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/{project_id}/flag")
def toggle_flag(project_id: str, body: FlagToggleBody) -> dict[str, Any]:
    try:
        ws = workspace_manager.load_project(project_id)
        return ws.toggle_flag(body.row_index, body.field, body.value)
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/{project_id}/transform")
def transform_col(project_id: str, body: TransformBody) -> dict[str, Any]:
    try:
        ws = workspace_manager.load_project(project_id)
        return ws.transform_column(body.column, body.mode)
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/{project_id}/undo")
def undo_op(project_id: str) -> dict[str, Any]:
    try:
        ws = workspace_manager.load_project(project_id)
        return ws.undo()
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/{project_id}/redo")
def redo_op(project_id: str) -> dict[str, Any]:
    try:
        ws = workspace_manager.load_project(project_id)
        return ws.redo()
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.get("/api/projects/{project_id}/export")
def export_dataset(
    project_id: str,
    fmt: str = Query(default="csv", pattern="^(csv|json)$"),
) -> Response:
    try:
        ws = workspace_manager.load_project(project_id)
        if fmt == "json":
            content = json.dumps(ws.rows, indent=2, ensure_ascii=False).encode("utf-8")
            return Response(
                content=content,
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{project_id}_clean.json"'},
            )
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=ws.columns)
        writer.writeheader()
        writer.writerows(ws.rows)
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_clean.csv"'},
        )
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.get("/api/projects/{project_id}/archive")
def export_archive(project_id: str) -> Response:
    try:
        data = workspace_manager.export_archive_bytes(project_id)
        return Response(
            content=data,
            media_type="application/gzip",
            headers={"Content-Disposition": f'attachment; filename="{project_id}.tar.gz"'},
        )
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/projects/import-archive")
async def import_archive(file: UploadFile = File(...)) -> dict[str, Any]:
    try:
        data = await file.read()
        meta = workspace_manager.import_archive_bytes(data)
        return {"project": meta}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


# ----------------------------------------------------------------------
# Data Studio API: Multi-file Overview, Profiling, Cleaning Preview,
# Original File Protection, Before/After Diff, 7 Exports, Custom Rules
# ----------------------------------------------------------------------


class CleanRequestBody(BaseModel):
    trim_whitespace: bool = True
    standardize_text: bool = True
    standardize_dates: bool = True
    convert_numeric: bool = True
    duplicate_strategy: str = "keep_first"  # keep_first | keep_last | manual_review
    default_values: dict[str, str] = Field(default_factory=dict)
    rule_set_id: str | None = None


class CustomRuleItem(BaseModel):
    column: str
    rule: str  # required | email | phone | numeric | gt_zero | min_value | max_value | regex | enum
    value: str | None = None


class RuleSetBody(BaseModel):
    id: str | None = None
    name: str
    description: str = ""
    rules: list[CustomRuleItem]


class ApplyRuleSetBody(BaseModel):
    rule_set_id: str | None = None


@app.get("/api/studio/projects/{project_id}/overview")
def studio_project_overview(project_id: str) -> dict[str, Any]:
    """Combined project statistics + separate per-file processing summaries."""
    try:
        ws = workspace_manager.load_project(project_id)
        file_metas = workspace_manager.ensure_legacy_file_seeded(project_id)

        total_rows = 0
        total_cols_set: set[str] = set()
        total_passed = 0
        total_failed = 0
        total_warnings = 0
        total_needs_review = 0
        total_fixed = 0
        total_unresolved = 0
        file_summaries: list[dict[str, Any]] = []

        for fm in file_metas:
            fb = workspace_manager.load_project_file(project_id, fm["file_id"])
            rs = workspace_manager.get_rule_set(fm.get("applied_rule_set_id"))
            rules = rs["rules"] if rs else None
            val = validate_table(
                fm["file_name"],
                fb["working_columns"],
                fb["working_rows"],
                custom_rules=rules,
            )
            vs = val["summary"]
            total_rows += vs["total_records"]
            total_cols_set.update(fb["working_columns"])
            total_passed += vs["valid_records"]
            total_failed += vs["invalid_records"]
            total_warnings += vs["warning_records"]
            total_needs_review += vs["needs_review_records"]
            total_fixed += int(fm.get("fixed_rows", 0))
            total_unresolved += vs["total_errors"]

            file_summaries.append(
                {
                    "file_id": fm["file_id"],
                    "file_name": fm["file_name"],
                    "file_format": fm["file_format"],
                    "encoding": fm["encoding"],
                    "total_rows": vs["total_records"],
                    "original_rows": int(fm.get("original_row_count", vs["total_records"])),
                    "total_columns": len(fb["working_columns"]),
                    "passed_rows": vs["valid_records"],
                    "failed_rows": vs["invalid_records"],
                    "warning_rows": vs["warning_records"],
                    "needs_review_rows": vs["needs_review_records"],
                    "fixed_rows": int(fm.get("fixed_rows", 0)),
                    "removed_duplicates": int(fm.get("removed_duplicates", 0)),
                    "unresolved_issues": vs["total_errors"],
                    "validation_success_pct": vs["validation_success_pct"],
                    "processing_status": vs["overall_status"],
                    "applied_rule_set_id": fm.get("applied_rule_set_id"),
                    "last_cleaned_at": fm.get("last_cleaned_at"),
                }
            )

        overall_status = "Passed"
        if total_failed > 0:
            overall_status = "Failed"
        elif total_needs_review > 0:
            overall_status = "Needs Review"
        elif total_warnings > 0:
            overall_status = "Warning"

        return {
            "project": ws.meta,
            "overview": {
                "total_files": len(file_summaries),
                "total_rows": total_rows,
                "total_columns": len(total_cols_set),
                "total_passed_rows": total_passed,
                "total_failed_rows": total_failed,
                "total_warning_rows": total_warnings,
                "total_needs_review_rows": total_needs_review,
                "total_fixed_rows": total_fixed,
                "total_unresolved_issues": total_unresolved,
                "overall_status": overall_status,
                "validation_success_pct": (
                    round(((total_passed + total_warnings) / total_rows) * 100.0, 2)
                    if total_rows > 0
                    else 0.0
                ),
            },
            "files": file_summaries,
        }
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/studio/projects/{project_id}/files")
async def studio_add_files(
    project_id: str,
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    """Add one or more CSV/JSON/etc. files into an existing project without touching earlier files."""
    try:
        raw_files = [(f.filename or "upload.csv", await f.read()) for f in files]
        expanded = extract_uploaded_files(raw_files)
        raw_lookup = {Path(n).name: b for n, b in raw_files}
        added: list[dict[str, Any]] = []
        for name, data, origin in expanded:
            tbl = parse_single_file(name, data, ParseOptions(), archive_origin=origin)
            meta = workspace_manager.add_project_file(
                project_id,
                file_name=tbl.source_name,
                file_format=tbl.detected_format,
                encoding=tbl.encoding,
                columns=tbl.columns,
                rows=tbl.rows,
                raw_bytes=raw_lookup.get(Path(tbl.source_name).name, data),
            )
            added.append(meta)
        return {"added": added}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.get("/api/studio/projects/{project_id}/files/{file_id}")
def studio_file_detail(project_id: str, file_id: str) -> dict[str, Any]:
    """Return isolated file-wise profile, validation, error buckets, before/after diff, and changelog."""
    try:
        fb = workspace_manager.load_project_file(project_id, file_id)
        fm = fb["meta"]
        rs = workspace_manager.get_rule_set(fm.get("applied_rule_set_id"))
        rules = rs["rules"] if rs else None

        profile = profile_table(fm["file_name"], fb["working_columns"], fb["working_rows"])
        validation = validate_table(
            fm["file_name"], fb["working_columns"], fb["working_rows"], custom_rules=rules
        )
        # Compact payload caps keep browser super responsive on large files.
        return {
            "meta": fm,
            "applied_rule_set": rs,
            "profile": profile,
            "validation": {
                **validation,
                "errors": validation["errors"][:300],
                "unresolved_errors": validation["unresolved_errors"][:300],
                "invalid_rows": validation["invalid_rows"][:200],
                "missing_data": validation["missing_data"][:200],
                "duplicate_rows": validation["duplicate_rows"][:200],
            },
            "comparison": {
                "original_rows_sample": fb["original_rows"][:25],
                "working_rows_sample": fb["working_rows"][:25],
                "original_columns": fb["original_columns"],
                "working_columns": fb["working_columns"],
                "total_rows_before": len(fb["original_rows"]),
                "total_rows_after": len(fb["working_rows"]),
                "last_diff": fm.get("last_diff"),
            },
            "changelog": fb["changelog"],
        }
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/studio/projects/{project_id}/files/{file_id}/preview-clean")
def studio_preview_clean(
    project_id: str, file_id: str, body: CleanRequestBody
) -> dict[str, Any]:
    try:
        fb = workspace_manager.load_project_file(project_id, file_id)
        rs = workspace_manager.get_rule_set(
            body.rule_set_id or fb["meta"].get("applied_rule_set_id")
        )
        plan = compute_cleaning_plan(
            fb["meta"]["file_name"],
            fb["working_columns"],
            fb["working_rows"],
            CleaningOptions(
                trim_whitespace=body.trim_whitespace,
                standardize_text=body.standardize_text,
                standardize_dates=body.standardize_dates,
                convert_numeric=body.convert_numeric,
                duplicate_strategy=body.duplicate_strategy,
                default_values=body.default_values,
            ),
            custom_rules=rs["rules"] if rs else None,
        )
        # Do not ship full cleaned_rows array during preview
        return {k: v for k, v in plan.items() if k != "cleaned_rows"}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/studio/projects/{project_id}/files/{file_id}/apply-clean")
def studio_apply_clean(
    project_id: str, file_id: str, body: CleanRequestBody
) -> dict[str, Any]:
    try:
        fb = workspace_manager.load_project_file(project_id, file_id)
        rs = workspace_manager.get_rule_set(
            body.rule_set_id or fb["meta"].get("applied_rule_set_id")
        )
        plan = compute_cleaning_plan(
            fb["meta"]["file_name"],
            fb["working_columns"],
            fb["working_rows"],
            CleaningOptions(
                trim_whitespace=body.trim_whitespace,
                standardize_text=body.standardize_text,
                standardize_dates=body.standardize_dates,
                convert_numeric=body.convert_numeric,
                duplicate_strategy=body.duplicate_strategy,
                default_values=body.default_values,
            ),
            custom_rules=rs["rules"] if rs else None,
        )
        diff_summary = {
            "rows_before": plan["rows_before"],
            "rows_after": plan["rows_after"],
            "affected_rows": plan["affected_rows"],
            "changed_values_count": plan["changed_values_count"],
            "removed_duplicates_count": plan["removed_duplicates_count"],
            "issues_before": plan["issues_before"],
            "issues_after": plan["issues_after"],
            "issues_resolved": plan["issues_resolved"],
            "remaining_errors_count": plan["remaining_errors_count"],
            "operations_applied": plan["operations_applied"],
            "changed_cells_preview": plan["changed_cells_preview"][:100],
            "removed_duplicates_preview": plan["removed_duplicates_preview"][:50],
            "timestamp_utc": plan["timestamp_utc"],
        }
        changelog_entry = {
            "run_id": f"cln-{uuid.uuid4().hex[:6]}",
            "timestamp_utc": plan["timestamp_utc"],
            "file": fb["meta"]["file_name"],
            "action": "CLEAN_AND_REVALIDATE",
            "rows_before": plan["rows_before"],
            "rows_after": plan["rows_after"],
            "changed_values": plan["changed_values_count"],
            "removed_duplicates": plan["removed_duplicates_count"],
            "remaining_errors": plan["remaining_errors_count"],
            "operations": plan["operations_applied"],
        }
        updated_meta = workspace_manager.save_working_copy(
            project_id,
            file_id,
            columns=fb["working_columns"],
            rows=plan["cleaned_rows"],
            fixed_rows=int(fb["meta"].get("fixed_rows", 0)) + plan["affected_rows"],
            removed_duplicates=int(fb["meta"].get("removed_duplicates", 0)) + plan["removed_duplicates_count"],
            diff_summary=diff_summary,
            changelog_entry=changelog_entry,
        )
        return {"meta": updated_meta, "diff": diff_summary}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/studio/projects/{project_id}/files/{file_id}/reset")
def studio_reset_file(project_id: str, file_id: str) -> dict[str, Any]:
    try:
        meta = workspace_manager.reset_working_copy(project_id, file_id)
        return {"meta": meta}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.post("/api/studio/projects/{project_id}/files/{file_id}/apply-ruleset")
def studio_apply_ruleset(
    project_id: str, file_id: str, body: ApplyRuleSetBody
) -> dict[str, Any]:
    try:
        meta = workspace_manager.set_file_rule_set(project_id, file_id, body.rule_set_id)
        return {"meta": meta}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.get("/api/studio/projects/{project_id}/files/{file_id}/export")
def studio_export_artifact(
    project_id: str,
    file_id: str,
    artifact: str = Query(
        default="cleaned",
        pattern="^(cleaned|invalid|errors|duplicates|missing|summary|changelog)$",
    ),
    fmt: str = Query(default="csv", pattern="^(csv|json)$"),
) -> Response:
    try:
        fb = workspace_manager.load_project_file(project_id, file_id)
        rs = workspace_manager.get_rule_set(fb["meta"].get("applied_rule_set_id"))
        validation = validate_table(
            fb["meta"]["file_name"],
            fb["working_columns"],
            fb["working_rows"],
            custom_rules=rs["rules"] if rs else None,
        )
        content, media, dl_name = serialize_export_bytes(
            artifact,
            fmt,
            file_name=fb["meta"]["file_name"],
            columns=fb["working_columns"],
            rows=fb["working_rows"],
            validation=validation,
            changelog=fb["changelog"],
        )
        workspace_manager.append_export_log(project_id, file_id, artifact, fmt, dl_name)
        return Response(
            content=content,
            media_type=media,
            headers={"Content-Disposition": f'attachment; filename="{dl_name}"'},
        )
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.get("/api/studio/rules")
def studio_list_rules() -> dict[str, Any]:
    return {"rule_sets": workspace_manager.list_rule_sets()}


@app.post("/api/studio/rules")
def studio_save_rule(body: RuleSetBody) -> dict[str, Any]:
    try:
        entry = workspace_manager.save_rule_set(
            rule_set_id=body.id,
            name=body.name,
            description=body.description,
            rules=[r.model_dump() for r in body.rules],
        )
        return {"rule_set": entry}
    except DataKitError as exc:
        raise _handle_err(exc) from exc


@app.delete("/api/studio/rules/{rule_set_id}")
def studio_delete_rule(rule_set_id: str) -> dict[str, Any]:
    workspace_manager.delete_rule_set(rule_set_id)
    return {"deleted": True, "id": rule_set_id}
