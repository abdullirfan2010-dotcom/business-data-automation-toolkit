"""Structured run-ID logging with optional PII redaction."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+\-])([A-Za-z0-9._%+\-]*)(@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b")


def generate_run_id() -> str:
    """Create a short, sortable unique identifier for each pipeline run."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = uuid.uuid4().hex[:6]
    return f"{stamp}-{suffix}"


def redact_emails(text: str) -> str:
    """Mask email addresses in log strings while keeping domain visible for debugging."""
    return _EMAIL_RE.sub(r"\1***\3", text)


class _RunContextFilter(logging.Filter):
    """Attach `run_id` and optionally redact email addresses from log records."""

    def __init__(self, run_id: str, mask_pii: bool = True) -> None:
        super().__init__()
        self.run_id = run_id
        self.mask_pii = mask_pii

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = self.run_id
        if self.mask_pii:
            rendered = record.getMessage()
            redacted = redact_emails(rendered)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        return True


def configure_logging(
    log_dir: Path,
    log_file: str = "application.log",
    log_level: str = "INFO",
    run_id: str | None = None,
    mask_pii: bool = True,
) -> tuple[logging.Logger, Path, str]:
    """Configure console + rotating-safe file logging for a datakit run.

    Existing handlers on the `datakit` logger are replaced so repeated
    programmatic calls (e.g., in pytest) do not duplicate log output.
    """
    resolved_run_id = run_id or generate_run_id()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / log_file

    logger = logging.getLogger("datakit")
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    logger.propagate = False

    # Close and remove any existing handlers before attaching fresh ones.
    for existing in list(logger.handlers):
        logger.removeHandler(existing)
        existing.close()

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | run=%(run_id)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    context_filter = _RunContextFilter(resolved_run_id, mask_pii=mask_pii)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.addFilter(context_filter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.addFilter(context_filter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger, log_path, resolved_run_id
