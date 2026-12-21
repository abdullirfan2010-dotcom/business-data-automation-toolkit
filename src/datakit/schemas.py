"""Declarative dataset schemas and schema auto-detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from datakit.exceptions import SchemaValidationError

FieldType = Literal["string", "name", "email", "date", "int", "float", "enum", "phone"]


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


@dataclass(frozen=True)
class DatasetSchema:
    """Complete contract describing a supported business dataset."""

    name: str
    primary_key: str
    fields: tuple[FieldRule, ...]
    check_order_total: bool = False

    @property
    def required_columns(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields if f.required)

    @property
    def optional_columns(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.fields if not f.required)

    @property
    def field_map(self) -> dict[str, FieldRule]:
        return {f.name: f for f in self.fields}


ORDERS_SCHEMA = DatasetSchema(
    name="orders",
    primary_key="order_id",
    check_order_total=True,
    fields=(
        FieldRule(name="order_id", field_type="string", required=True, uppercase_on_transform=True),
        FieldRule(name="customer_name", field_type="name", required=True),
        FieldRule(name="customer_email", field_type="email", required=True, lowercase_on_transform=True),
        FieldRule(name="order_date", field_type="date", required=True),
        FieldRule(name="quantity", field_type="int", required=True, min_value=1, max_value=1_000_000),
        FieldRule(name="unit_price", field_type="float", required=True, min_value=0.0, max_value=10_000_000.0),
        FieldRule(name="amount", field_type="float", required=True, min_value=0.0, max_value=100_000_000.0),
        FieldRule(
            name="status",
            field_type="enum",
            required=True,
            allowed_values=frozenset(
                {"pending", "paid", "shipped", "delivered", "cancelled", "refunded"}
            ),
            lowercase_on_transform=True,
        ),
        FieldRule(
            name="currency",
            field_type="enum",
            required=False,
            allowed_values=frozenset({"usd", "eur", "gbp", "pkr", "inr", "aed", "cad"}),
            uppercase_on_transform=True,
            default_if_missing="USD",
        ),
    ),
)

CUSTOMERS_SCHEMA = DatasetSchema(
    name="customers",
    primary_key="customer_id",
    check_order_total=False,
    fields=(
        FieldRule(name="customer_id", field_type="string", required=True, uppercase_on_transform=True),
        FieldRule(name="full_name", field_type="name", required=True),
        FieldRule(name="email", field_type="email", required=True, lowercase_on_transform=True),
        FieldRule(name="signup_date", field_type="date", required=True),
        FieldRule(name="credit_limit", field_type="float", required=True, min_value=0.0, max_value=10_000_000.0),
        FieldRule(
            name="status",
            field_type="enum",
            required=True,
            allowed_values=frozenset({"active", "inactive", "suspended", "vip"}),
            lowercase_on_transform=True,
        ),
        FieldRule(
            name="country",
            field_type="string",
            required=False,
            uppercase_on_transform=True,
            default_if_missing="UNKNOWN",
        ),
        FieldRule(name="phone", field_type="phone", required=False),
    ),
)

SCHEMA_REGISTRY: dict[str, DatasetSchema] = {
    "orders": ORDERS_SCHEMA,
    "customers": CUSTOMERS_SCHEMA,
}


def resolve_schema(
    columns: list[str],
    requested: str = "auto",
    filename: str = "",
) -> DatasetSchema:
    """Resolve the active DatasetSchema either explicitly or by best column match."""
    normalized_req = requested.strip().lower()
    if normalized_req != "auto":
        if normalized_req not in SCHEMA_REGISTRY:
            raise SchemaValidationError(
                f"Unknown schema {requested!r}.",
                hint=f"Available schemas: {', '.join(sorted(SCHEMA_REGISTRY))}.",
            )
        return SCHEMA_REGISTRY[normalized_req]

    col_set = {c.strip().lower() for c in columns}
    lower_name = filename.lower()

    # Exact primary-key match wins immediately when unambiguous.
    orders_pk = ORDERS_SCHEMA.primary_key in col_set
    customers_pk = CUSTOMERS_SCHEMA.primary_key in col_set
    if orders_pk and not customers_pk:
        return ORDERS_SCHEMA
    if customers_pk and not orders_pk:
        return CUSTOMERS_SCHEMA

    # Otherwise score overlap with required columns + filename hint.
    best_schema: DatasetSchema | None = None
    best_score = -1
    for name, candidate in SCHEMA_REGISTRY.items():
        overlap = len(col_set.intersection(candidate.required_columns))
        score = overlap * 10 + (3 if name in lower_name else 0)
        if score > best_score:
            best_score = score
            best_schema = candidate

    if best_schema is None or best_score <= 0:
        raise SchemaValidationError(
            f"Could not match input columns {columns} to a known schema.",
            hint="Pass --schema orders or --schema customers, or verify header names.",
        )
    return best_schema
