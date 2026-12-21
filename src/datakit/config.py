"""Environment-backed configuration loader for datakit."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

from datakit.exceptions import DataKitError

VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def _parse_bool(raw: str | bool | None, default: bool) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    raise DataKitError(
        f"Invalid boolean configuration value: {raw!r}.",
        hint="Use true/false, yes/no, or 1/0.",
    )


def _parse_float(raw: str | float | None, default: float, name: str) -> float:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise DataKitError(
            f"Invalid numeric configuration value for {name}: {raw!r}.",
            hint="Provide a valid non-negative number.",
        ) from exc
    if value < 0:
        raise DataKitError(
            f"Configuration value for {name} cannot be negative: {value}.",
            hint="Provide a value >= 0.",
        )
    return value


def _parse_int(raw: str | int | None, default: int, name: str) -> int:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise DataKitError(
            f"Invalid integer configuration value for {name}: {raw!r}.",
            hint="Provide a valid non-negative whole integer.",
        ) from exc
    if value < 0:
        raise DataKitError(
            f"Configuration value for {name} cannot be negative: {value}.",
            hint="Provide a value >= 0.",
        )
    return value


@dataclass(frozen=True)
class Settings:
    """Resolved runtime configuration for a single datakit execution."""

    input_dir: Path = Path("input")
    output_dir: Path = Path("output")
    exceptions_dir: Path | None = None
    log_dir: Path = Path("logs")
    schema_dir: Path = Path("schemas")
    log_file: str = "application.log"
    log_level: str = "INFO"
    schema: str = "auto"
    strict_mode: bool = False
    allow_future_dates: bool = False
    mask_pii: bool = True
    date_format: str = "%Y-%m-%d"
    high_value_threshold: float = 1000.0
    manual_seconds_per_row: float = 20.0
    sla_min_pass_rate: float = 90.0
    chunk_size: int = 0
    skip_if_unchanged: bool = False
    output_formats: tuple[str, ...] = field(default_factory=lambda: ("csv",))
    write_html_report: bool = False
    write_md_summary: bool = False

    def config_fingerprint(self) -> str:
        """Return a deterministic SHA-256 hash of validation & transform settings."""
        payload = {
            "allow_future_dates": self.allow_future_dates,
            "date_format": self.date_format,
            "high_value_threshold": self.high_value_threshold,
            "sla_min_pass_rate": self.sla_min_pass_rate,
            "output_formats": list(self.output_formats),
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_settings(
    env_file: Path | str | None = None,
    overrides: dict[str, Any] | None = None,
) -> Settings:
    """Load settings from `.env` (isolated, without mutating os.environ), env vars, and CLI overrides."""
    file_env: dict[str, str | None] = {}
    if env_file is not None:
        env_path = Path(env_file)
        if env_path.exists():
            file_env = dotenv_values(dotenv_path=env_path)
    else:
        default_env = Path(".env")
        if default_env.exists():
            file_env = dotenv_values(dotenv_path=default_env)

    def _env(key: str, default: str | None = None) -> str | None:
        if key in os.environ:
            return os.environ[key]
        val = file_env.get(key)
        return val if val is not None else default

    raw_overrides = {k: v for k, v in (overrides or {}).items() if v is not None}

    log_level = str(
        raw_overrides.get("log_level") or _env("DATAKIT_LOG_LEVEL", "INFO")
    ).upper()
    if log_level not in VALID_LOG_LEVELS:
        raise DataKitError(
            f"Unsupported log level: {log_level!r}.",
            hint=f"Choose one of: {', '.join(sorted(VALID_LOG_LEVELS))}.",
        )

    schema = str(
        raw_overrides.get("schema") or _env("DATAKIT_SCHEMA", "auto")
    ).lower()

    input_dir = Path(
        raw_overrides.get("input_dir") or _env("DATAKIT_INPUT_DIR", "input")
    )
    output_dir = Path(
        raw_overrides.get("output_dir") or _env("DATAKIT_OUTPUT_DIR", "output")
    )
    schema_dir = Path(
        raw_overrides.get("schema_dir") or _env("DATAKIT_SCHEMA_DIR", "schemas")
    )

    exceptions_dir_val = raw_overrides.get("exceptions_dir")
    env_exc_dir = _env("DATAKIT_EXCEPTIONS_DIR")
    if exceptions_dir_val is not None:
        exceptions_dir: Path | None = Path(exceptions_dir_val)
    elif env_exc_dir:
        exceptions_dir = Path(env_exc_dir)
    else:
        exceptions_dir = None

    log_dir = Path(raw_overrides.get("log_dir") or _env("DATAKIT_LOG_DIR", "logs"))
    log_file = str(
        raw_overrides.get("log_file")
        or _env("DATAKIT_LOG_FILE", "application.log")
    )

    strict_mode = _parse_bool(
        raw_overrides.get("strict_mode")
        if "strict_mode" in raw_overrides
        else _env("DATAKIT_STRICT_MODE"),
        default=False,
    )
    allow_future_dates = _parse_bool(
        raw_overrides.get("allow_future_dates")
        if "allow_future_dates" in raw_overrides
        else _env("DATAKIT_ALLOW_FUTURE_DATES"),
        default=False,
    )
    mask_pii = _parse_bool(
        raw_overrides.get("mask_pii")
        if "mask_pii" in raw_overrides
        else _env("DATAKIT_MASK_PII"),
        default=True,
    )

    date_format = str(
        raw_overrides.get("date_format") or _env("DATAKIT_DATE_FORMAT", "%Y-%m-%d")
    )
    high_value_threshold = _parse_float(
        raw_overrides.get("high_value_threshold")
        if "high_value_threshold" in raw_overrides
        else _env("DATAKIT_HIGH_VALUE_THRESHOLD"),
        default=1000.0,
        name="DATAKIT_HIGH_VALUE_THRESHOLD",
    )
    manual_seconds_per_row = _parse_float(
        raw_overrides.get("manual_seconds_per_row")
        if "manual_seconds_per_row" in raw_overrides
        else _env("DATAKIT_MANUAL_SECONDS_PER_ROW"),
        default=20.0,
        name="DATAKIT_MANUAL_SECONDS_PER_ROW",
    )
    sla_min_pass_rate = _parse_float(
        raw_overrides.get("sla_min_pass_rate")
        if "sla_min_pass_rate" in raw_overrides
        else _env("DATAKIT_SLA_MIN_PASS_RATE"),
        default=90.0,
        name="DATAKIT_SLA_MIN_PASS_RATE",
    )
    if sla_min_pass_rate > 100.0:
        raise DataKitError(
            f"Configuration value for DATAKIT_SLA_MIN_PASS_RATE cannot exceed 100: {sla_min_pass_rate}.",
            hint="Provide a percentage between 0 and 100.",
        )

    chunk_size = _parse_int(
        raw_overrides.get("chunk_size")
        if "chunk_size" in raw_overrides
        else _env("DATAKIT_CHUNK_SIZE"),
        default=0,
        name="DATAKIT_CHUNK_SIZE",
    )

    fmt_raw = raw_overrides.get("output_format", "csv")
    if fmt_raw == "both":
        output_formats = ("csv", "json")
    elif isinstance(fmt_raw, (list, tuple)):
        output_formats = tuple(fmt_raw)
    else:
        output_formats = (str(fmt_raw).lower(),)

    return Settings(
        input_dir=input_dir,
        output_dir=output_dir,
        exceptions_dir=exceptions_dir,
        log_dir=log_dir,
        schema_dir=schema_dir,
        log_file=log_file,
        log_level=log_level,
        schema=schema,
        strict_mode=strict_mode,
        allow_future_dates=allow_future_dates,
        mask_pii=mask_pii,
        date_format=date_format,
        high_value_threshold=high_value_threshold,
        manual_seconds_per_row=manual_seconds_per_row,
        sla_min_pass_rate=sla_min_pass_rate,
        chunk_size=chunk_size,
        skip_if_unchanged=bool(raw_overrides.get("skip_if_unchanged", False)),
        output_formats=output_formats,
        write_html_report=bool(raw_overrides.get("write_html_report", False)),
        write_md_summary=bool(raw_overrides.get("write_md_summary", False)),
    )
