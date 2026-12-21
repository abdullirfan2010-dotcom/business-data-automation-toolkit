"""Declarative Schema-as-Config loader and schema auto-detection.

Schemas live as JSON files inside `schemas/` (or any directory supplied via
`DATAKIT_SCHEMA_DIR` / `--schema-dir`) so new datasets such as `invoices` can be
added without changing Python validation or transformation code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from datakit.exceptions import SchemaValidationError

FieldType = Literal["string", "name", "email", "date", "int", "float", "enum", "phone"]
VALID_FIELD_TYPES = {"string", "name", "email", "date", "int", "float", "enum", "phone"}
VALID_CROSS_CHECKS = {"product_equals", "sum_equals"}
VALID_DERIVED_KINDS = {"product", "sum", "date_slice", "gte_threshold", "non_empty_flag"}

DEFAULT_SCHEMA_DIR = Path(__file__).resolve().parent.parent.parent / "schemas"


@dataclass(frozen=True)
class FieldRule:
    """Validation and normalization metadata for a single column."""

    name: str
    field_type: FieldType
    required: bool = True
    min_value: float | None = None
    max_value: float | None = None
    allowed_values: frozenset[str] = field(default_factory=frozenset)
    uppercase_on_transform: bool = False
    lowercase_on_transform: bool = False
    default_if_missing: str | None = None
    reject_negative_as: str | None = None


@dataclass(frozen=True)
class CrossFieldCheck:
    """Declarative numeric relationship check across columns in a single row."""

    kind: Literal["product_equals", "sum_equals"]
    left: str
    right: str
    target: str
    tolerance: float = 0.02
    error_code: str = "AMOUNT_MISMATCH"


@dataclass(frozen=True)
class DerivedField:
    """Declarative analytics column added during transformation."""

    name: str
    kind: Literal["product", "sum", "date_slice", "gte_threshold", "non_empty_flag"]
    left: str | None = None
    right: str | None = None
    source: str | None = None
    length: int = 7


@dataclass(frozen=True)
class DatasetSchema:
    """Complete versioned contract describing a supported business dataset."""

    name: str
    primary_key: str
    fields: tuple[FieldRule, ...]
    version: str = "1.0.0"
    description: str = ""
    cross_field_checks: tuple[CrossFieldCheck, ...] = ()
    derived_fields: tuple[DerivedField, ...] = ()

    @property
    def required_columns(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields if f.required)

    @property
    def optional_columns(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields if not f.required)

    @property
    def field_map(self) -> dict[str, FieldRule]:
        return {f.name: f for f in self.fields}


def parse_schema_dict(raw: dict[str, Any], *, source: str = "<dict>") -> DatasetSchema:
    """Validate and deserialize a JSON schema dictionary into a `DatasetSchema`."""
    for required_key in ("name", "primary_key", "fields"):
        if required_key not in raw:
            raise SchemaValidationError(
                f"Schema file {source} is missing required key '{required_key}'."
            )

    fields_raw = raw["fields"]
    if not isinstance(fields_raw, list) or not fields_raw:
        raise SchemaValidationError(
            f"Schema file {source} must define a non-empty 'fields' list."
        )

    parsed_fields: list[FieldRule] = []
    for entry in fields_raw:
        if not isinstance(entry, dict) or "name" not in entry or "type" not in entry:
            raise SchemaValidationError(
                f"Invalid field definition in schema {source}: {entry!r}"
            )
        ftype = str(entry["type"]).lower()
        if ftype not in VALID_FIELD_TYPES:
            raise SchemaValidationError(
                f"Unsupported field type {ftype!r} in schema {source}.",
                hint=f"Allowed types: {', '.join(sorted(VALID_FIELD_TYPES))}.",
            )
        allowed_raw = entry.get("allowed_values") or []
        parsed_fields.append(
            FieldRule(
                name=str(entry["name"]).strip().lower(),
                field_type=ftype,  # type: ignore[arg-type]
                required=bool(entry.get("required", True)),
                min_value=float(entry["min_value"]) if entry.get("min_value") is not None else None,
                max_value=float(entry["max_value"]) if entry.get("max_value") is not None else None,
                allowed_values=frozenset(str(v).strip().lower() for v in allowed_raw),
                uppercase_on_transform=bool(entry.get("uppercase_on_transform", False)),
                lowercase_on_transform=bool(entry.get("lowercase_on_transform", False)),
                default_if_missing=(
                    str(entry["default_if_missing"])
                    if entry.get("default_if_missing") is not None
                    else None
                ),
                reject_negative_as=(
                    str(entry["reject_negative_as"])
                    if entry.get("reject_negative_as") is not None
                    else None
                ),
            )
        )

    cross_checks: list[CrossFieldCheck] = []
    for check in raw.get("cross_field_checks", []):
        kind = str(check.get("kind", "")).lower()
        if kind not in VALID_CROSS_CHECKS:
            raise SchemaValidationError(
                f"Unsupported cross-field check kind {kind!r} in schema {source}."
            )
        cross_checks.append(
            CrossFieldCheck(
                kind=kind,  # type: ignore[arg-type]
                left=str(check["left"]).strip().lower(),
                right=str(check["right"]).strip().lower(),
                target=str(check["target"]).strip().lower(),
                tolerance=float(check.get("tolerance", 0.02)),
                error_code=str(check.get("error_code", "AMOUNT_MISMATCH")),
            )
        )

    derived: list[DerivedField] = []
    for item in raw.get("derived_fields", []):
        kind = str(item.get("kind", "")).lower()
        if kind not in VALID_DERIVED_KINDS:
            raise SchemaValidationError(
                f"Unsupported derived field kind {kind!r} in schema {source}."
            )
        derived.append(
            DerivedField(
                name=str(item["name"]).strip().lower(),
                kind=kind,  # type: ignore[arg-type]
                left=str(item["left"]).strip().lower() if item.get("left") else None,
                right=str(item["right"]).strip().lower() if item.get("right") else None,
                source=str(item["source"]).strip().lower() if item.get("source") else None,
                length=int(item.get("length", 7)),
            )
        )

    return DatasetSchema(
        name=str(raw["name"]).strip().lower(),
        version=str(raw.get("version", "1.0.0")),
        description=str(raw.get("description", "")),
        primary_key=str(raw["primary_key"]).strip().lower(),
        fields=tuple(parsed_fields),
        cross_field_checks=tuple(cross_checks),
        derived_fields=tuple(derived),
    )


def load_schema_registry(schema_dir: Path | str | None = None) -> dict[str, DatasetSchema]:
    """Load all `*.json` schema definitions from `schema_dir` (falling back to bundled `schemas/`)."""
    candidates: list[Path] = []
    if schema_dir is not None:
        supplied = Path(schema_dir)
        if supplied.exists() and supplied.is_dir():
            candidates.append(supplied)
    if DEFAULT_SCHEMA_DIR.exists() and DEFAULT_SCHEMA_DIR not in candidates:
        candidates.append(DEFAULT_SCHEMA_DIR)

    if not candidates:
        raise SchemaValidationError(
            "No schema directory found.",
            hint="Create a `schemas/` folder with JSON schema definitions or pass --schema-dir.",
        )

    target_dir = candidates[0]
    schema_files = sorted(target_dir.glob("*.json"))
    if not schema_files:
        raise SchemaValidationError(
            f"No JSON schema files found in {target_dir}.",
            hint="Add at least one declarative schema JSON file (e.g., orders.json).",
        )

    registry: dict[str, DatasetSchema] = {}
    for sf in schema_files:
        try:
            payload = json.loads(sf.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SchemaValidationError(
                f"Failed to load schema config {sf}: {exc}"
            ) from exc
        if not isinstance(payload, dict):
            raise SchemaValidationError(
                f"Schema config {sf} must be a JSON object."
            )
        schema = parse_schema_dict(payload, source=str(sf))
        registry[schema.name] = schema
    return registry


def resolve_schema(
    columns: list[str],
    requested: str = "auto",
    filename: str = "",
    *,
    schema_dir: Path | str | None = None,
) -> DatasetSchema:
    """Resolve the active DatasetSchema either explicitly or by best column match."""
    registry = load_schema_registry(schema_dir)
    normalized_req = requested.strip().lower()
    if normalized_req != "auto":
        if normalized_req not in registry:
            raise SchemaValidationError(
                f"Unknown schema {requested!r}.",
                hint=f"Available schemas: {', '.join(sorted(registry))}.",
            )
        return registry[normalized_req]

    col_set = {c.strip().lower() for c in columns}
    lower_name = filename.lower()

    # Exact unique primary-key match wins immediately.
    pk_matches = [s for s in registry.values() if s.primary_key in col_set]
    if len(pk_matches) == 1:
        return pk_matches[0]

    # Otherwise score overlap with required columns + filename hint.
    best_schema: DatasetSchema | None = None
    best_score = -1
    for name, candidate in registry.items():
        overlap = len(col_set.intersection(candidate.required_columns))
        score = overlap * 10 + (3 if name in lower_name else 0)
        if score > best_score:
            best_score = score
            best_schema = candidate

    if best_schema is None or best_score <= 0:
        raise SchemaValidationError(
            f"Could not match input columns {columns} to a known schema.",
            hint=f"Pass --schema with one of: {', '.join(sorted(registry))}.",
        )
    return best_schema


# Bundled schema exports loaded directly from `schemas/*.json`.
SCHEMA_REGISTRY: dict[str, DatasetSchema] = load_schema_registry(DEFAULT_SCHEMA_DIR)
ORDERS_SCHEMA: DatasetSchema = SCHEMA_REGISTRY["orders"]
CUSTOMERS_SCHEMA: DatasetSchema = SCHEMA_REGISTRY["customers"]
INVOICES_SCHEMA: DatasetSchema = SCHEMA_REGISTRY["invoices"]
