"""Unit tests for schema detection and all row-level validation rules."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from datakit.exceptions import SchemaValidationError
from datakit.schemas import CUSTOMERS_SCHEMA, ORDERS_SCHEMA, resolve_schema
from datakit.validator import (
    ERR_AMOUNT_MISMATCH,
    ERR_CONTROL_CHARS,
    ERR_DUPLICATE_ID,
    ERR_FUTURE_DATE,
    ERR_INVALID_DATE,
    ERR_INVALID_EMAIL,
    ERR_INVALID_ENUM,
    ERR_INVALID_PHONE,
    ERR_INVALID_RANGE,
    ERR_INVALID_TYPE,
    ERR_MISSING_REQUIRED,
    ERR_NEGATIVE_AMOUNT,
    parse_flexible_date,
    validate_dataset,
)

REF_DATE = date(2026, 6, 15)


def _orders_df(rows: list[dict[str, str]]) -> pd.DataFrame:
    base = {
        "order_id": "ORD-001",
        "customer_name": "Ayesha O'Brien",
        "customer_email": "ayesha@example.com",
        "order_date": "2026-05-01",
        "quantity": "2",
        "unit_price": "25.00",
        "amount": "50.00",
        "status": "paid",
        "currency": "USD",
    }
    return pd.DataFrame([{**base, **r} for r in rows])


def test_schema_resolution_and_missing_columns() -> None:
    assert resolve_schema(["order_id", "amount"], requested="auto") == ORDERS_SCHEMA
    assert resolve_schema(["customer_id", "email"], requested="auto") == CUSTOMERS_SCHEMA

    with pytest.raises(SchemaValidationError, match="Unknown schema"):
        resolve_schema(["order_id"], requested="inventory")

    with pytest.raises(SchemaValidationError, match="Could not match"):
        resolve_schema(["foo", "bar"], requested="auto")

    with pytest.raises(SchemaValidationError, match="Missing required column"):
        validate_dataset(pd.DataFrame([{"order_id": "1"}]), ORDERS_SCHEMA)


def test_custom_schema_json_loaded_dynamically(tmp_path: Path) -> None:
    import json

    custom_schema = {
        "name": "shipments",
        "version": "2.0.0",
        "primary_key": "shipment_id",
        "fields": [
            {"name": "shipment_id", "type": "string", "required": True},
            {"name": "weight_kg", "type": "float", "required": True, "min_value": 0.1},
        ],
    }
    (tmp_path / "shipments.json").write_text(json.dumps(custom_schema), encoding="utf-8")
    loaded = resolve_schema(["shipment_id", "weight_kg"], requested="auto", schema_dir=tmp_path)
    assert loaded.name == "shipments"
    assert loaded.version == "2.0.0"

    df = pd.DataFrame([{"shipment_id": "SHP-1", "weight_kg": "2.5"}, {"shipment_id": "SHP-2", "weight_kg": "0"}])
    res = validate_dataset(df, loaded, reference_date=REF_DATE)
    assert res.passed_rows == 1
    assert res.failed_rows == 1


def test_flexible_date_parsing() -> None:
    assert parse_flexible_date("2026-05-01") == date(2026, 5, 1)
    assert parse_flexible_date("01/05/2026") == date(2026, 5, 1)
    assert parse_flexible_date("01-May-2026") == date(2026, 5, 1)
    assert parse_flexible_date("2026/05/01") == date(2026, 5, 1)
    assert parse_flexible_date("2026-02-30") is None
    assert parse_flexible_date("2026-02-29") is None
    assert parse_flexible_date("not-a-date") is None


def test_all_order_validation_rules_and_multi_error_accounting() -> None:
    df = _orders_df(
        [
            {"order_id": "ORD-001"},  # valid
            {"order_id": "ORD-002", "customer_name": "José García"},  # valid Unicode
            {"order_id": "ord-001"},  # duplicate (case-insensitive)
            {"order_id": "ORD-004", "customer_email": "bad..email@example.com"},
            {"order_id": "ORD-005", "order_date": "2026-02-30"},
            {"order_id": "ORD-006", "order_date": "2027-01-01"},
            {"order_id": "ORD-007", "amount": "-10.00"},
            {"order_id": "ORD-008", "quantity": "0"},
            {"order_id": "ORD-009", "quantity": "1.5"},
            {"order_id": "ORD-010", "status": "lost_in_space"},
            {"order_id": "ORD-011", "amount": "99.99"},  # mismatch: 2 * 25 != 99.99
            {"order_id": "ORD-012", "customer_name": "Bad\x00Name"},
            {
                "order_id": "ORD-013",
                "customer_name": "",
                "customer_email": "nope",
                "order_date": "2028-01-01",
            },  # 3 errors in ONE row
        ]
    )

    res = validate_dataset(df, ORDERS_SCHEMA, reference_date=REF_DATE)
    assert res.total_rows == 13
    assert res.passed_rows == 2
    assert res.failed_rows == 11  # multi-error row counted ONCE
    assert res.invariants_ok is True

    codes = {e.error_code for e in res.exceptions}
    assert {
        ERR_DUPLICATE_ID,
        ERR_INVALID_EMAIL,
        ERR_INVALID_DATE,
        ERR_FUTURE_DATE,
        ERR_NEGATIVE_AMOUNT,
        ERR_INVALID_RANGE,
        ERR_INVALID_TYPE,
        ERR_INVALID_ENUM,
        ERR_AMOUNT_MISMATCH,
        ERR_CONTROL_CHARS,
        ERR_MISSING_REQUIRED,
    }.issubset(codes)

    row_14_errors = [e for e in res.exceptions if e.row_number == 14]
    assert len(row_14_errors) == 3

    dup_exc = next(e for e in res.exceptions if e.error_code == ERR_DUPLICATE_ID)
    assert "first seen at row 2" in dup_exc.reason


def test_allow_future_dates_and_customer_phone_validation() -> None:
    df = _orders_df([{"order_id": "ORD-100", "order_date": "2029-12-31"}])
    res_future_ok = validate_dataset(
        df, ORDERS_SCHEMA, allow_future_dates=True, reference_date=REF_DATE
    )
    assert res_future_ok.passed_rows == 1

    cust_df = pd.DataFrame(
        [
            {
                "customer_id": "C-1",
                "full_name": "Bilal Ahmed",
                "email": "bilal@example.com",
                "signup_date": "2026-01-10",
                "credit_limit": "5000",
                "status": "vip",
                "phone": "+92-300-1234567",
            },
            {
                "customer_id": "C-2",
                "full_name": "Sara Khan",
                "email": "sara@example.com",
                "signup_date": "2026-01-10",
                "credit_limit": "1000",
                "status": "active",
                "phone": "123",
            },
        ]
    )
    cust_res = validate_dataset(cust_df, CUSTOMERS_SCHEMA, row_number_offset=1, reference_date=REF_DATE)
    assert cust_res.passed_rows == 1
    assert cust_res.failed_rows == 1
    assert cust_res.exceptions[0].error_code == ERR_INVALID_PHONE
