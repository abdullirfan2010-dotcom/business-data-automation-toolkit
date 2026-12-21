"""Unit tests for standardization and derived-field transformations."""

from __future__ import annotations

import pandas as pd

from datakit.schemas import CUSTOMERS_SCHEMA, ORDERS_SCHEMA
from datakit.transformer import normalize_person_name, transform_dataset


def test_normalize_person_name_handles_unicode_and_punctuation() -> None:
    assert normalize_person_name("  ayesha   o'brien ") == "Ayesha O'Brien"
    assert normalize_person_name("zainab al-mansoor") == "Zainab Al-Mansoor"
    assert normalize_person_name("JOSÉ   GARCÍA") == "José García"
    assert normalize_person_name("lukas müller") == "Lukas Müller"
    assert normalize_person_name("   ") == ""


def test_transform_orders_standardizes_and_adds_derived_fields() -> None:
    df = pd.DataFrame(
        [
            {
                "order_id": " ord-001 ",
                "customer_name": "  bilal  AHMED ",
                "customer_email": "  BILAL@Example.COM ",
                "order_date": "15/03/2026",
                "quantity": "4",
                "unit_price": "$300.50",
                "amount": "1,202.00",
                "status": " PAID ",
                "currency": "pkr",
            }
        ]
    )
    out = transform_dataset(df, ORDERS_SCHEMA, high_value_threshold=1000.0)
    row = out.iloc[0]
    assert row["order_id"] == "ORD-001"
    assert row["customer_name"] == "Bilal Ahmed"
    assert row["customer_email"] == "bilal@example.com"
    assert row["order_date"] == "2026-03-15"
    assert row["quantity"] == 4
    assert row["unit_price"] == 300.5
    assert row["amount"] == 1202.0
    assert row["computed_total"] == 1202.0
    assert row["status"] == "paid"
    assert row["currency"] == "PKR"
    assert row["order_month"] == "2026-03"
    assert bool(row["is_high_value"]) is True


def test_transform_customers_and_empty_df() -> None:
    empty_out = transform_dataset(pd.DataFrame(), CUSTOMERS_SCHEMA)
    assert empty_out.empty

    df = pd.DataFrame(
        [
            {
                "customer_id": "c-10",
                "full_name": "  elena   patel ",
                "email": "ELENA@CORP.NET",
                "signup_date": "04-May-2025",
                "credit_limit": "2500.556",
                "status": "VIP",
                "country": "us",
                "phone": "",
            }
        ]
    )
    out = transform_dataset(df, CUSTOMERS_SCHEMA)
    row = out.iloc[0]
    assert row["customer_id"] == "C-10"
    assert row["full_name"] == "Elena Patel"
    assert row["email"] == "elena@corp.net"
    assert row["signup_date"] == "2025-05-04"
    assert row["credit_limit"] == 2500.56
    assert row["status"] == "vip"
    assert row["country"] == "US"
    assert row["signup_year"] == "2025"
    assert bool(row["has_phone"]) is False
