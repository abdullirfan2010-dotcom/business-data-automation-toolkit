"""End-to-end orchestration pipeline with idempotency manifest and chunked CSV support."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from datakit.config import Settings, load_settings
from datakit.exceptions import InputFileError, StrictModeError
from datakit.logging_setup import configure_logging, generate_run_id
from datakit.reader import iter_csv_chunks, read_dataset
from datakit.reporter import ReportArtifacts, write_reports
from datakit.schemas import DatasetSchema, resolve_schema
from datakit.transformer import transform_dataset
from datakit.validator import ExceptionRecord, ValidationResult, validate_dataset


@dataclass(frozen=True)
class PipelineResult:
    """Complete result object returned by `run_pipeline()`."""

    run_id: str
    log_path: Path
    validation: ValidationResult
    artifacts: ReportArtifacts
    duration_ms: float
    skipped: bool = False


def compute_file_sha256(path: Path) -> str:
    """Stream-compute SHA-256 checksum of an input file without loading it all into RAM."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def _check_idempotent_skip(
    *,
    manifest_path: Path,
    input_sha256: str,
    config_sha256: str,
) -> dict | None:
    if not manifest_path.exists():
        return None
    try:
        prev = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if prev.get("input_sha256") != input_sha256:
        return None
    if prev.get("config_sha256") != config_sha256:
        return None

    artifacts = prev.get("artifacts", {})
    required_paths = [
        *artifacts.get("clean", []),
        *artifacts.get("exceptions", []),
        artifacts.get("summary_json"),
    ]
    if all(p and Path(p).exists() for p in required_paths):
        return prev
    return None


def _run_chunked_csv(
    *,
    source: Path,
    cfg: Settings,
    reference_date: date | None,
    logger: logging.Logger,
) -> tuple[ValidationResult, pd.DataFrame, DatasetSchema, str, int]:
    """Validate and transform a CSV file in bounded chunks with cross-chunk PK deduplication."""
    seen_ids: dict[str, int] = {}
    all_exceptions: list[ExceptionRecord] = []
    clean_chunks: list[pd.DataFrame] = []
    total_rows = 0
    passed_rows = 0
    failed_rows = 0
    chunks_processed = 0
    row_index_cursor = 0
    schema: DatasetSchema | None = None
    encoding = "utf-8"

    for chunk in iter_csv_chunks(source, cfg.chunk_size):
        encoding = chunk.encoding
        if schema is None:
            schema = resolve_schema(
                columns=list(chunk.dataframe.columns),
                requested=cfg.schema,
                filename=source.name,
                schema_dir=cfg.schema_dir,
            )
            logger.info(
                "Resolved schema profile: %s v%s (chunked, chunk_size=%d)",
                schema.name,
                schema.version,
                cfg.chunk_size,
            )

        res = validate_dataset(
            chunk.dataframe,
            schema,
            row_number_offset=chunk.row_number_offset,
            row_index_offset=row_index_cursor,
            allow_future_dates=cfg.allow_future_dates,
            reference_date=reference_date,
            seen_ids=seen_ids,
        )
        transformed = transform_dataset(
            res.valid_df,
            schema,
            date_format=cfg.date_format,
            high_value_threshold=cfg.high_value_threshold,
        )
        if not transformed.empty:
            clean_chunks.append(transformed)

        all_exceptions.extend(res.exceptions)
        total_rows += res.total_rows
        passed_rows += res.passed_rows
        failed_rows += res.failed_rows
        row_index_cursor += res.total_rows
        chunks_processed += 1

    assert schema is not None
    combined_clean = (
        pd.concat(clean_chunks, ignore_index=True) if clean_chunks else pd.DataFrame()
    )
    code_counts = dict(Counter(e.error_code for e in all_exceptions).most_common())
    col_counts = dict(Counter(e.column for e in all_exceptions).most_common())
    combined_validation = ValidationResult(
        schema=schema,
        valid_df=combined_clean,
        exceptions=tuple(all_exceptions),
        total_rows=total_rows,
        passed_rows=passed_rows,
        failed_rows=failed_rows,
        error_counts_by_code=code_counts,
        error_counts_by_column=col_counts,
        invariants_ok=(total_rows == passed_rows + failed_rows),
    )
    return combined_validation, combined_clean, schema, encoding, chunks_processed


def run_pipeline(
    input_path: Path | str,
    settings: Settings | None = None,
    *,
    prefix: str | None = None,
    reference_date: date | None = None,
    configure_logger: bool = True,
) -> PipelineResult:
    """Execute ingest -> validate -> transform -> report for a single dataset file."""
    cfg = settings or load_settings()
    source = Path(input_path)

    if configure_logger:
        logger, log_path, run_id = configure_logging(
            log_dir=cfg.log_dir,
            log_file=cfg.log_file,
            log_level=cfg.log_level,
            mask_pii=cfg.mask_pii,
        )
    else:
        logger = logging.getLogger("datakit")
        run_id = generate_run_id()
        log_path = cfg.log_dir / cfg.log_file

    started = time.perf_counter()
    logger.info("Starting datakit run on %s", source)

    if not source.exists():
        raise InputFileError(
            f"Input file not found: {source}",
            hint="Verify the file path and try again.",
        )
    if source.is_dir():
        raise InputFileError(
            f"Input path is a directory, not a file: {source}",
            hint="Pass a specific .csv or .json file path.",
        )

    input_sha256 = compute_file_sha256(source)
    config_sha256 = cfg.config_fingerprint()
    manifest_stem = f"{prefix}_manifest" if prefix else "run_manifest"
    manifest_path = cfg.output_dir / f"{manifest_stem}.json"

    if cfg.skip_if_unchanged:
        previous = _check_idempotent_skip(
            manifest_path=manifest_path,
            input_sha256=input_sha256,
            config_sha256=config_sha256,
        )
        if previous is not None:
            logger.info(
                "Idempotent skip: input hash %s and config unchanged (previous run=%s)",
                input_sha256[:12],
                previous["run_id"],
            )
            summary_path = Path(previous["artifacts"]["summary_json"])
            summary_data = json.loads(summary_path.read_text(encoding="utf-8"))
            schema_placeholder = resolve_schema(
                columns=[], requested=previous["schema_name"], schema_dir=cfg.schema_dir
            )
            dummy_validation = ValidationResult(
                schema=schema_placeholder,
                valid_df=pd.DataFrame(),
                exceptions=(),
                total_rows=int(previous["total_rows"]),
                passed_rows=int(previous["passed_rows"]),
                failed_rows=int(previous["failed_rows"]),
                error_counts_by_code=summary_data.get("error_breakdown_by_code", {}),
                error_counts_by_column=summary_data.get("error_breakdown_by_column", {}),
                invariants_ok=bool(previous["invariants_ok"]),
            )
            artifacts = ReportArtifacts(
                clean_files=tuple(Path(p) for p in previous["artifacts"]["clean"]),
                exception_files=tuple(Path(p) for p in previous["artifacts"]["exceptions"]),
                summary_json=summary_path,
                manifest_json=manifest_path,
                summary_md=Path(previous["artifacts"]["summary_md"])
                if previous["artifacts"].get("summary_md")
                else None,
                html_report=Path(previous["artifacts"]["html_report"])
                if previous["artifacts"].get("html_report")
                else None,
                summary_data=summary_data,
                manifest_data=previous,
            )
            return PipelineResult(
                run_id=previous["run_id"],
                log_path=log_path,
                validation=dummy_validation,
                artifacts=artifacts,
                duration_ms=(time.perf_counter() - started) * 1000.0,
                skipped=True,
            )

    if cfg.chunk_size > 0 and source.suffix.lower() == ".csv":
        validation, clean_df, schema, encoding, chunks_processed = _run_chunked_csv(
            source=source,
            cfg=cfg,
            reference_date=reference_date,
            logger=logger,
        )
        file_format = "csv"
    else:
        dataset = read_dataset(source)
        schema = resolve_schema(
            columns=list(dataset.dataframe.columns),
            requested=cfg.schema,
            filename=source.name,
            schema_dir=cfg.schema_dir,
        )
        logger.info("Resolved schema profile: %s v%s", schema.name, schema.version)
        validation = validate_dataset(
            dataset.dataframe,
            schema,
            row_number_offset=dataset.row_number_offset,
            row_index_offset=0,
            allow_future_dates=cfg.allow_future_dates,
            reference_date=reference_date,
        )
        clean_df = transform_dataset(
            validation.valid_df,
            schema,
            date_format=cfg.date_format,
            high_value_threshold=cfg.high_value_threshold,
        )
        file_format = dataset.file_format
        encoding = dataset.encoding
        chunks_processed = 1

    duration_ms = (time.perf_counter() - started) * 1000.0
    artifacts = write_reports(
        clean_df=clean_df,
        validation=validation,
        output_dir=cfg.output_dir,
        exceptions_dir=cfg.exceptions_dir,
        run_id=run_id,
        input_path=source,
        input_sha256=input_sha256,
        config_sha256=config_sha256,
        file_format=file_format,
        encoding=encoding,
        chunk_size=cfg.chunk_size if file_format == "csv" else 0,
        chunks_processed=chunks_processed,
        duration_ms=duration_ms,
        manual_seconds_per_row=cfg.manual_seconds_per_row,
        sla_min_pass_rate=cfg.sla_min_pass_rate,
        output_formats=cfg.output_formats,
        prefix=prefix,
        write_html_report=cfg.write_html_report,
        write_md_summary=cfg.write_md_summary,
        log_path=log_path,
    )

    logger.info(
        "Run complete in %.2f ms | schema=%s v%s | total=%d passed=%d failed=%d errors=%d | sla=%s",
        duration_ms,
        schema.name,
        schema.version,
        validation.total_rows,
        validation.passed_rows,
        validation.failed_rows,
        len(validation.exceptions),
        artifacts.summary_data["sla_calibration"]["sla_status"],
    )

    if cfg.strict_mode and validation.failed_rows > 0:
        raise StrictModeError(
            f"Strict mode failed: {validation.failed_rows} invalid row(s) found.",
            hint=f"Inspect exception report in {artifacts.exception_files[0]}.",
        )

    return PipelineResult(
        run_id=run_id,
        log_path=log_path,
        validation=validation,
        artifacts=artifacts,
        duration_ms=duration_ms,
    )
