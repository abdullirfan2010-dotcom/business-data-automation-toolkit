"""Reproducible generator for simulated business datasets and ground-truth defect manifest.

Uses ONLY synthetic/simulated data (seed=42) in compliance with Arrowstack internship rules.
"""

from __future__ import annotations

import csv
import json
import random
import unicodedata
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT / "input"

FIRST_NAMES = [
    "Ayesha",
    "Bilal",
    "Fatima",
    "Hamza",
    "Zainab",
    "Omar",
    "Sana",
    "Usman",
    "José",
    "Lukas",
    "Priya",
    "Elena",
    "Liam",
    "Noah",
    "Maya",
    "Hira",
]
LAST_NAMES = [
    "Khan",
    "Ahmed",
    "Malik",
    "Siddiqui",
    "García",
    "Müller",
    "O'Brien",
    "Al-Mansoor",
    "Patel",
    "Raza",
    "Sheikh",
    "Hassan",
    "Bennett",
    "Qureshi",
]
DOMAINS = ["example.com", "shopmail.org", "acme.co", "northstar.io", "corp.net"]
ORDER_STATUSES = ["pending", "paid", "shipped", "delivered", "cancelled", "refunded"]
CURRENCIES = ["USD", "EUR", "GBP", "PKR", "AED", "CAD"]
CUSTOMER_STATUSES = ["active", "inactive", "suspended", "vip"]
INVOICE_STATUSES = ["draft", "sent", "paid", "overdue", "void"]
COUNTRIES = ["PK", "US", "GB", "AE", "DE", "CA"]

# Fixed reference date for deterministic date generation (must be <= current date).
BASE_DATE = date(2026, 6, 15)


def _format_messy_date(rng: random.Random, d: date) -> str:
    choice = rng.choice(["iso", "iso", "iso", "slash_dmy", "dash_dmy", "mon", "slash_ymd"])
    if choice == "iso":
        return d.strftime("%Y-%m-%d")
    if choice == "slash_dmy":
        return d.strftime("%d/%m/%Y")
    if choice == "dash_dmy":
        return d.strftime("%d-%m-%Y")
    if choice == "mon":
        return d.strftime("%d-%b-%Y")
    return d.strftime("%Y/%m/%d")


def _ascii_slug(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return decomposed.encode("ascii", "ignore").decode("ascii").lower().replace("'", "")


def _clean_order_row(rng: random.Random, idx: int) -> dict[str, str]:
    first = rng.choice(FIRST_NAMES)
    last = rng.choice(LAST_NAMES)
    raw_name = f"  {first.lower()}  {last.upper()} " if idx % 17 == 0 else f"{first} {last}"
    email_local = f"{_ascii_slug(first)}.{_ascii_slug(last)}.{idx}"
    raw_email = (
        f"  {email_local.upper()}@{rng.choice(DOMAINS)}  "
        if idx % 13 == 0
        else f"{email_local}@{rng.choice(DOMAINS)}"
    )
    order_dt = BASE_DATE - timedelta(days=rng.randint(0, 160))
    qty = rng.randint(1, 15)
    unit_price = round(rng.uniform(9.5, 450.0), 2)
    amount = round(qty * unit_price, 2)
    status = rng.choice(ORDER_STATUSES)
    if idx % 11 == 0:
        status = status.upper()
    currency = rng.choice(CURRENCIES)
    if idx % 19 == 0:
        currency = currency.lower()
    return {
        "order_id": f"ORD-{idx:05d}",
        "customer_name": raw_name,
        "customer_email": raw_email,
        "order_date": _format_messy_date(rng, order_dt),
        "quantity": str(qty),
        "unit_price": f"{unit_price:.2f}",
        "amount": f"{amount:.2f}",
        "status": status,
        "currency": currency,
    }


def generate_orders_csv(rng: random.Random, path: Path) -> dict:
    total_rows = 1000
    rows = [_clean_order_row(rng, i) for i in range(1, total_rows + 1)]
    expected_defects: list[dict] = []

    # Inject 80 carefully categorized defective rows (row numbers are 1-based Excel rows: idx + 2).
    def inject(idx_zero: int, mutation: dict[str, str], codes: list[str]) -> None:
        rows[idx_zero].update(mutation)
        expected_defects.append(
            {
                "row_number": idx_zero + 2,
                "order_id": rows[idx_zero]["order_id"] or f"<row:{idx_zero + 2}>",
                "expected_codes": sorted(codes),
            }
        )

    # 10 missing required fields
    for i in range(10):
        idx = 10 + i * 7
        if i % 3 == 0:
            inject(idx, {"customer_email": ""}, ["MISSING_REQUIRED"])
        elif i % 3 == 1:
            inject(idx, {"customer_name": "   "}, ["MISSING_REQUIRED"])
        else:
            inject(idx, {"order_id": ""}, ["MISSING_REQUIRED"])

    # 10 invalid emails
    bad_emails = [
        "not-an-email",
        "alice@missingtld",
        "bob..smith@example.com",
        "@example.com",
        "alice smith@example.com",
        "user@.example.com",
        "user@domain.",
        "plainaddress",
        "double@@example.com",
        "bad@host..com",
    ]
    for i, bad in enumerate(bad_emails):
        inject(120 + i * 5, {"customer_email": bad}, ["INVALID_EMAIL"])

    # 10 invalid / impossible calendar dates
    bad_dates = [
        "2026-02-30",
        "2026-13-01",
        "32/01/2026",
        "not-a-date",
        "2026/00/10",
        "99-99-9999",
        "2025-04-31",
        "yesterday",
        "2026-02-29",  # 2026 is not a leap year
        "13/13/2026",
    ]
    for i, bad in enumerate(bad_dates):
        inject(210 + i * 6, {"order_date": bad}, ["INVALID_DATE"])

    # 8 future dates
    for i in range(8):
        future = f"2029-{i + 1:02d}-15"
        inject(310 + i * 5, {"order_date": future}, ["FUTURE_DATE"])

    # 10 negative amounts / unit prices
    for i in range(10):
        idx = 400 + i * 6
        if i % 2 == 0:
            inject(idx, {"amount": f"-{10 + i}.50"}, ["NEGATIVE_AMOUNT"])
        else:
            inject(idx, {"unit_price": "-5.00"}, ["NEGATIVE_AMOUNT"])

    # 8 invalid numeric types / range
    for i in range(8):
        idx = 510 + i * 7
        if i % 4 == 0:
            inject(idx, {"quantity": "0"}, ["INVALID_RANGE"])
        elif i % 4 == 1:
            inject(idx, {"quantity": "two"}, ["INVALID_TYPE"])
        elif i % 4 == 2:
            inject(idx, {"quantity": "2.5"}, ["INVALID_TYPE"])
        else:
            inject(idx, {"amount": "ABC"}, ["INVALID_TYPE"])

    # 8 invalid status / currency enums
    for i in range(8):
        idx = 610 + i * 6
        if i % 2 == 0:
            inject(idx, {"status": "unknown_state"}, ["INVALID_ENUM"])
        else:
            inject(idx, {"currency": "XYZ"}, ["INVALID_ENUM"])

    # 6 duplicate order IDs (referencing earlier clean rows 1..6)
    for i in range(6):
        dup_id = rows[i]["order_id"]
        inject(710 + i * 5, {"order_id": dup_id}, ["DUPLICATE_ID"])

    # 6 amount mismatches (valid numbers individually, wrong total)
    for i in range(6):
        idx = 810 + i * 6
        wrong_total = round(float(rows[idx]["amount"]) + 15.00, 2)
        inject(idx, {"amount": f"{wrong_total:.2f}"}, ["AMOUNT_MISMATCH"])

    # 4 multi-error rows (must count as ONE failed row each!)
    inject(
        920,
        {"customer_email": "bad-email", "amount": "-25.00", "status": "bogus"},
        ["INVALID_EMAIL", "NEGATIVE_AMOUNT", "INVALID_ENUM"],
    )
    inject(
        940,
        {"order_date": "2026-02-30", "quantity": "0", "currency": "ZZZ"},
        ["INVALID_DATE", "INVALID_RANGE", "INVALID_ENUM"],
    )
    inject(
        960,
        {"customer_name": "", "customer_email": "x@y", "order_date": "2030-01-01"},
        ["MISSING_REQUIRED", "INVALID_EMAIL", "FUTURE_DATE"],
    )
    inject(
        980,
        {"order_id": rows[0]["order_id"], "customer_email": "no_at_sign", "status": "nope"},
        ["DUPLICATE_ID", "INVALID_EMAIL", "INVALID_ENUM"],
    )

    fieldnames = [
        "order_id",
        "customer_name",
        "customer_email",
        "order_date",
        "quantity",
        "unit_price",
        "amount",
        "status",
        "currency",
    ]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return {
        "file": str(path.name),
        "total_rows": total_rows,
        "expected_failed_rows": len(expected_defects),
        "expected_passed_rows": total_rows - len(expected_defects),
        "defects": expected_defects,
    }


def generate_customers_json(rng: random.Random, path: Path) -> dict:
    total = 250
    records: list[dict[str, str]] = []
    for i in range(1, total + 1):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        signup = BASE_DATE - timedelta(days=rng.randint(10, 900))
        email_local = f"{_ascii_slug(first)}.{_ascii_slug(last)}.{i}"
        records.append(
            {
                "customer_id": f"CUST-{i:04d}",
                "full_name": f"  {first} {last} " if i % 9 == 0 else f"{first} {last}",
                "email": f"{email_local.upper()}@{rng.choice(DOMAINS)}" if i % 7 == 0 else f"{email_local}@{rng.choice(DOMAINS)}",
                "signup_date": _format_messy_date(rng, signup),
                "credit_limit": f"{round(rng.uniform(500.0, 25000.0), 2):.2f}",
                "status": rng.choice(CUSTOMER_STATUSES).upper() if i % 8 == 0 else rng.choice(CUSTOMER_STATUSES),
                "country": rng.choice(COUNTRIES).lower() if i % 5 == 0 else rng.choice(COUNTRIES),
                "phone": f"+92-300-{rng.randint(1000000, 9999999)}" if i % 4 != 0 else "",
            }
        )

    expected_defects: list[dict] = []

    def inject(idx_zero: int, mutation: dict[str, str], codes: list[str]) -> None:
        records[idx_zero].update(mutation)
        expected_defects.append(
            {
                "row_number": idx_zero + 1,
                "customer_id": records[idx_zero]["customer_id"] or f"<row:{idx_zero + 1}>",
                "expected_codes": sorted(codes),
            }
        )

    # 25 realistic customer defects
    for i in range(5):
        inject(5 + i * 4, {"email": f"broken-email-{i}"}, ["INVALID_EMAIL"])
    for i in range(4):
        inject(35 + i * 5, {"credit_limit": f"-{100 * (i + 1)}"}, ["NEGATIVE_AMOUNT"])
    for i in range(4):
        inject(70 + i * 5, {"signup_date": "2026-02-30"}, ["INVALID_DATE"])
    for i in range(3):
        inject(105 + i * 5, {"signup_date": "2031-08-20"}, ["FUTURE_DATE"])
    for i in range(3):
        inject(140 + i * 5, {"status": "archived_unknown"}, ["INVALID_ENUM"])
    for i in range(2):
        inject(175 + i * 5, {"customer_id": records[i]["customer_id"]}, ["DUPLICATE_ID"])
    for i in range(2):
        inject(200 + i * 5, {"phone": "123"}, ["INVALID_PHONE"])
    inject(225, {"full_name": ""}, ["MISSING_REQUIRED"])
    inject(
        240,
        {"email": "bad@@x.com", "credit_limit": "-50", "status": "ghost"},
        ["INVALID_EMAIL", "NEGATIVE_AMOUNT", "INVALID_ENUM"],
    )

    path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "file": str(path.name),
        "total_rows": total,
        "expected_failed_rows": len(expected_defects),
        "expected_passed_rows": total - len(expected_defects),
        "defects": expected_defects,
    }


def generate_invoices_csv(rng: random.Random, path: Path) -> dict:
    total = 200
    rows: list[dict[str, str]] = []
    for i in range(1, total + 1):
        vendor = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} Supplies"
        slug = _ascii_slug(vendor).replace(" ", ".").replace("..", ".")
        domain_label = slug[:12].strip(".")
        issue_dt = BASE_DATE - timedelta(days=rng.randint(1, 200))
        subtotal = round(rng.uniform(100.0, 5000.0), 2)
        tax = round(subtotal * 0.15, 2)
        total_amt = round(subtotal + tax, 2)
        rows.append(
            {
                "invoice_id": f"INV-{i:04d}",
                "vendor_name": vendor,
                "billing_email": f"billing@{domain_label}.example.com",
                "issue_date": _format_messy_date(rng, issue_dt),
                "subtotal": f"{subtotal:.2f}",
                "tax_amount": f"{tax:.2f}",
                "total_amount": f"{total_amt:.2f}",
                "status": rng.choice(INVOICE_STATUSES),
                "currency": rng.choice(["USD", "EUR", "GBP", "PKR", "AED"]),
            }
        )

    expected_defects: list[dict] = []

    def inject(idx_zero: int, mutation: dict[str, str], codes: list[str]) -> None:
        rows[idx_zero].update(mutation)
        expected_defects.append(
            {
                "row_number": idx_zero + 2,
                "invoice_id": rows[idx_zero]["invoice_id"] or f"<row:{idx_zero + 2}>",
                "expected_codes": sorted(codes),
            }
        )

    # 20 realistic invoice defects across single + cross-field rules
    for i in range(5):
        idx = 10 + i * 6
        wrong = round(float(rows[idx]["total_amount"]) + 25.00, 2)
        inject(idx, {"total_amount": f"{wrong:.2f}"}, ["AMOUNT_MISMATCH"])
    for i in range(4):
        inject(50 + i * 5, {"billing_email": "bad-invoice-email"}, ["INVALID_EMAIL"])
    for i in range(4):
        inject(85 + i * 5, {"issue_date": "2026-02-30"}, ["INVALID_DATE"])
    for i in range(3):
        inject(120 + i * 5, {"tax_amount": "-15.00"}, ["NEGATIVE_AMOUNT"])
    for i in range(2):
        inject(150 + i * 5, {"status": "archived"}, ["INVALID_ENUM"])
    inject(175, {"invoice_id": rows[0]["invoice_id"]}, ["DUPLICATE_ID"])
    inject(190, {"vendor_name": ""}, ["MISSING_REQUIRED"])

    fieldnames = [
        "invoice_id",
        "vendor_name",
        "billing_email",
        "issue_date",
        "subtotal",
        "tax_amount",
        "total_amount",
        "status",
        "currency",
    ]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return {
        "file": str(path.name),
        "total_rows": total,
        "expected_failed_rows": len(expected_defects),
        "expected_passed_rows": total - len(expected_defects),
        "defects": expected_defects,
    }


def main() -> None:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)

    orders_manifest = generate_orders_csv(rng, INPUT_DIR / "orders.csv")
    customers_manifest = generate_customers_json(rng, INPUT_DIR / "customers.json")
    invoices_manifest = generate_invoices_csv(rng, INPUT_DIR / "invoices.csv")

    # Edge-case demo fixtures
    (INPUT_DIR / "empty_sample.csv").write_text("", encoding="utf-8")
    (INPUT_DIR / "corrupt_sample.json").write_text(
        '[{"customer_id": "CUST-1", "full_name": "Broken",]',
        encoding="utf-8",
    )
    (INPUT_DIR / "missing_columns.csv").write_text(
        "order_id,customer_name,order_date\nORD-001,Ali Khan,2026-05-01\n",
        encoding="utf-8",
    )

    manifest = {
        "seed": 42,
        "orders": orders_manifest,
        "customers": customers_manifest,
        "invoices": invoices_manifest,
    }
    manifest_path = INPUT_DIR / "expected_defects.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"Generated {orders_manifest['file']}: {orders_manifest['total_rows']} rows "
          f"({orders_manifest['expected_passed_rows']} clean, {orders_manifest['expected_failed_rows']} defective)")
    print(f"Generated {customers_manifest['file']}: {customers_manifest['total_rows']} rows "
          f"({customers_manifest['expected_passed_rows']} clean, {customers_manifest['expected_failed_rows']} defective)")
    print(f"Generated {invoices_manifest['file']}: {invoices_manifest['total_rows']} rows "
          f"({invoices_manifest['expected_passed_rows']} clean, {invoices_manifest['expected_failed_rows']} defective)")
    print("Generated edge-case fixtures: empty_sample.csv, corrupt_sample.json, missing_columns.csv")
    print(f"Saved ground truth manifest: {manifest_path}")


if __name__ == "__main__":
    main()
