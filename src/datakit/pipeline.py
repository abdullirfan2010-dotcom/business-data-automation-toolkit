"""End-to-end orchestration pipeline for datakit."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from datakit.config import Settings, load_settings
from datakit.exceptions import StrictModeError
from datakit.logging_setup import configure_logging
from datakit.reader import read_dataset
from datakit.reporter import ReportArtifacts, write_reports
from datakit.schemas import resolve_schema
from datakit.transformer import transform_dataset
from datakit.validator import ValidationResult, validate_dataset


@dataclass(frozen=True)
class PipelineResult:
    """Complete result object returned by `run_pipeline()`."""

    run_id: str
    log_path: Path
    validation: ValidationResult
    artifacts: ReportArtifacts
    duration_ms: float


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
        import logging
        from datakit.logging_setup import generate_run_id

        logger = logging.getLogger("datakit")
        run_id = generate_run_id()
        log_path = cfg.log_dir / cfg.log_file

    started = time.perf_counter()
    logger.info("Starting datakit run on %s", source)

    dataset = read_dataset(source)
    schema = resolve_schema(
        columns=list(dataset.dataframe.columns),
        requested=cfg.schema,
        filename=source.name,
    )
    logger.info("Resolved schema profile: %s", schema.name)

    validation = validate_dataset(
        dataset.dataframe,
        schema,
        row_number_offset=dataset.row_number_offset,
        allow_future_dates=cfg.allow_future_dates,
        reference_date=reference_date,
    )
    clean_df = transform_dataset(
        validation.valid_df,
        schema,
        date_format=cfg.date_format,
        high_value_threshold=cfg.high_value_threshold,
    )

    duration_ms = (time.perf_counter() - started) * 1000.0
    artifacts = write_reports(
        clean_df=clean_df,
        validation=validation,
        output_dir=cfg.output_dir,
        exceptions_dir=cfg.exceptions_dir,
        run_id=run_id,
        input_path=source,
        file_format=dataset.file_format,
        encoding=dataset.encoding,
        duration_ms=duration_ms,
        manual_seconds_per_row=cfg.manual_seconds_per_row,
        output_formats=cfg.output_formats,
        prefix=prefix,
        write_html_report=cfg.write_html_report,
        write_md_summary=cfg.write_md_summary,
        log_path=log_path,
    )

    logger.info(
        "Run complete in %.2f ms | total=%d passed=%d failed=%d errors=%d",
        duration_ms,
        validation.total_rows,
        validation.passed_rows,
        validation.failed_rows,
        len(validation.exceptions),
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
