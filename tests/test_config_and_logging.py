"""Unit tests for configuration loading and PII-safe run logging."""

from __future__ import annotations

from pathlib import Path

import pytest

from datakit.config import load_settings
from datakit.exceptions import DataKitError
from datakit.logging_setup import configure_logging, redact_emails


def test_load_settings_from_env_file_and_cli_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in (
        "DATAKIT_LOG_LEVEL",
        "DATAKIT_SCHEMA",
        "DATAKIT_STRICT_MODE",
        "DATAKIT_ALLOW_FUTURE_DATES",
        "DATAKIT_OUTPUT_DIR",
        "DATAKIT_MASK_PII",
    ):
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "DATAKIT_LOG_LEVEL=DEBUG",
                "DATAKIT_SCHEMA=customers",
                "DATAKIT_STRICT_MODE=true",
                "DATAKIT_ALLOW_FUTURE_DATES=yes",
                "DATAKIT_MASK_PII=false",
                "DATAKIT_OUTPUT_DIR=custom_out",
            ]
        ),
        encoding="utf-8",
    )

    cfg = load_settings(env_file=env_file, overrides={"log_level": "WARNING"})
    assert cfg.log_level == "WARNING"  # CLI override wins over .env
    assert cfg.schema == "customers"
    assert cfg.strict_mode is True
    assert cfg.allow_future_dates is True
    assert cfg.mask_pii is False
    assert cfg.output_dir == Path("custom_out")


def test_load_settings_rejects_invalid_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATAKIT_LOG_LEVEL", "VERBOSE")
    with pytest.raises(DataKitError, match="Unsupported log level"):
        load_settings()

    monkeypatch.setenv("DATAKIT_LOG_LEVEL", "INFO")
    monkeypatch.setenv("DATAKIT_STRICT_MODE", "maybe")
    with pytest.raises(DataKitError, match="Invalid boolean"):
        load_settings()

    monkeypatch.setenv("DATAKIT_STRICT_MODE", "false")
    monkeypatch.setenv("DATAKIT_HIGH_VALUE_THRESHOLD", "-10")
    with pytest.raises(DataKitError, match="cannot be negative"):
        load_settings()

    monkeypatch.setenv("DATAKIT_HIGH_VALUE_THRESHOLD", "not-a-number")
    with pytest.raises(DataKitError, match="Invalid numeric"):
        load_settings()

    monkeypatch.setenv("DATAKIT_HIGH_VALUE_THRESHOLD", "1000")
    monkeypatch.setenv("DATAKIT_SLA_MIN_PASS_RATE", "150")
    with pytest.raises(DataKitError, match="cannot exceed 100"):
        load_settings()

    monkeypatch.setenv("DATAKIT_SLA_MIN_PASS_RATE", "90")
    monkeypatch.setenv("DATAKIT_CHUNK_SIZE", "-5")
    with pytest.raises(DataKitError, match="cannot be negative"):
        load_settings()

    monkeypatch.setenv("DATAKIT_CHUNK_SIZE", "abc")
    with pytest.raises(DataKitError, match="Invalid integer"):
        load_settings()


def test_redact_emails_and_log_file_output(tmp_path: Path) -> None:
    assert redact_emails("User alice.smith@example.com failed") == "User a***@example.com failed"

    logger, log_path, run_id = configure_logging(
        log_dir=tmp_path,
        log_file="test.log",
        log_level="INFO",
        mask_pii=True,
    )
    logger.info("Processing record for secret.user@company.org")
    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)

    content = log_path.read_text(encoding="utf-8")
    assert run_id in content
    assert "secret.user@company.org" not in content
    assert "s***@company.org" in content
