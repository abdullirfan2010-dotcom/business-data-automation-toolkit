"""Domain-specific exceptions with deterministic CLI exit codes."""

from __future__ import annotations


class DataKitError(Exception):
    """Base exception for all expected datakit failures."""

    exit_code: int = 1

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def format_user_message(self) -> str:
        """Return a concise, human-readable error message for CLI output."""
        if self.hint:
            return f"Error: {self.message}\nHint: {self.hint}"
        return f"Error: {self.message}"


class InputFileError(DataKitError):
    """Raised when the input path does not exist, is a directory, or cannot be read."""

    exit_code = 2


class UnsupportedFormatError(DataKitError):
    """Raised when the input file extension is not supported (CSV/JSON only)."""

    exit_code = 2


class EmptyInputError(DataKitError):
    """Raised when the input file is zero bytes or contains zero records."""

    exit_code = 3


class MalformedFileError(DataKitError):
    """Raised when a CSV or JSON file cannot be parsed cleanly."""

    exit_code = 3


class SchemaValidationError(DataKitError):
    """Raised when required columns are missing or no compatible schema matches."""

    exit_code = 4


class StrictModeError(DataKitError):
    """Raised when strict mode is enabled and one or more records fail validation."""

    exit_code = 5
