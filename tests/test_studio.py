"""Comprehensive tests for Data Studio: profiling, 7-field validation, safe cleaning, diffs, 7 exports, custom rules, and multi-file isolation."""

from __future__ import annotations

import json
from pathlib import Path

from datakit import api as api_module
from datakit.studio import (
    CleaningOptions,
    compute_cleaning_plan,
    profile_table,
    serialize_export_bytes,
    validate_table,
)
from datakit.workspace import WorkspaceManager


def _messy_rows() -> tuple[list[str], list[dict[str, str]]]:
    cols = ["customer_id", "name", "email", "signup_date", "age", "status"]
    rows = [
        {"customer_id": "c-1", "name": "  ali   khan ", "email": "ALI@EXAMPLE.COM", "signup_date": "15/03/2026", "age": "28", "status": "ACTIVE"},
        {"customer_id": "c-2", "name": "sara malik", "email": "wrong-email", "signup_date": "2026-02-30", "age": "-5", "status": "pending"},
        {"customer_id": "c-3", "name": "omar", "email": "", "signup_date": "2026-04-01", "age": "35", "status": "active"},
        {"customer_id": "C-1", "name": "Ali Khan", "email": "ali@example.com", "signup_date": "2026-03-15", "age": "28", "status": "active"},
        {"customer_id": "c-4", "name": "hira", "email": "hira@corp.io", "signup_date": "2026-05-01", "age": "not-a-num", "status": "active"},
    ]
    return cols, rows


def test_profile_identifies_all_data_quality_issues() -> None:
    cols, rows = _messy_rows()
    prof = profile_table("customers.csv", cols, rows)
    assert prof["total_rows"] == 5
    assert prof["total_columns"] == 6
    assert prof["empty_cells"] == 1
    assert prof["missing_values"] == 1
    assert prof["duplicate_records"] == 1
    assert prof["incorrect_formats"] >= 3  # bad email, bad date, bad age
    assert prof["suspicious_values"] >= 1  # negative age
    assert prof["inconsistent_text_formatting"] >= 1
    assert prof["overall_health"] == "Needs Cleaning"


def test_validation_emits_all_7_error_fields_and_distinct_statuses() -> None:
    cols, rows = _messy_rows()
    res = validate_table("customers.csv", cols, rows)
    summary = res["summary"]
    assert summary["total_records"] == 5
    assert summary["invariants_ok"] is True
    assert summary["invalid_records"] >= 3
    assert summary["needs_review_records"] == 1  # blank email row (c-3)
    assert summary["total_errors"] >= summary["invalid_records"]

    required_keys = {
        "file",
        "row",
        "column",
        "actual_value",
        "error_type",
        "explanation",
        "suggested_fix",
    }
    for err in res["errors"]:
        assert required_keys.issubset(err.keys())


def test_cleaning_strategies_never_invent_missing_data() -> None:
    cols, rows = _messy_rows()

    # Keep First removes row 4 (index 3)
    plan_first = compute_cleaning_plan(
        "customers.csv",
        cols,
        rows,
        CleaningOptions(duplicate_strategy="keep_first"),
    )
    assert plan_first["rows_before"] == 5
    assert plan_first["rows_after"] == 4
    assert plan_first["removed_duplicates_count"] == 1
    assert plan_first["cleaned_rows"][0]["name"] == "Ali Khan"
    assert plan_first["cleaned_rows"][0]["email"] == "ali@example.com"
    assert plan_first["cleaned_rows"][0]["signup_date"] == "2026-03-15"
    # Blank email must NOT be invented when no default is given!
    omar_row = next(r for r in plan_first["cleaned_rows"] if r["customer_id"] == "C-3")
    assert omar_row["email"] == ""

    # User-defined default IS applied when explicitly supplied
    plan_dflt = compute_cleaning_plan(
        "customers.csv",
        cols,
        rows,
        CleaningOptions(duplicate_strategy="keep_last", default_values={"email": "pending@review.local"}),
    )
    assert plan_dflt["removed_duplicates_count"] == 1
    omar_dflt = next(r for r in plan_dflt["cleaned_rows"] if r["customer_id"] == "C-3")
    assert omar_dflt["email"] == "pending@review.local"

    # Manual Review keeps ALL rows
    plan_manual = compute_cleaning_plan(
        "customers.csv",
        cols,
        rows,
        CleaningOptions(duplicate_strategy="manual_review"),
    )
    assert plan_manual["rows_after"] == 5
    assert plan_manual["removed_duplicates_count"] == 0


def test_all_7_exports_in_csv_and_json() -> None:
    cols, rows = _messy_rows()
    val = validate_table("customers.csv", cols, rows)
    changelog = [
        {
            "run_id": "cln-1",
            "timestamp_utc": "2026-12-24T00:00:00+00:00",
            "file": "customers.csv",
            "action": "CLEAN",
            "rows_before": 5,
            "rows_after": 4,
            "changed_values": 5,
            "removed_duplicates": 1,
            "remaining_errors": 2,
            "operations": ["Trim whitespace"],
        }
    ]
    for artifact in ("cleaned", "invalid", "errors", "duplicates", "missing", "summary", "changelog"):
        for fmt in ("csv", "json"):
            data, media, name = serialize_export_bytes(
                artifact, fmt, file_name="customers.csv", columns=cols, rows=rows, validation=val, changelog=changelog
            )
            assert len(data) > 0
            assert name.endswith(f".{fmt}")
            if fmt == "json":
                json.loads(data.decode("utf-8"))
                assert media == "application/json"
            else:
                assert "text/csv" in media


def _run_sync(coro):
    """Drive a simple coroutine that completes without real I/O (avoids sandbox event-loop socketpair)."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise RuntimeError("Coroutine yielded unexpectedly")


class _FakeUpload:
    def __init__(self, filename: str, content: bytes) -> None:
        self.filename = filename
        self._content = content

    async def read(self) -> bytes:
        return self._content


def test_studio_api_multifile_isolation_protection_and_custom_rules(tmp_path: Path, monkeypatch) -> None:
    test_mgr = WorkspaceManager(base_dir=tmp_path / "projects")
    monkeypatch.setattr(api_module, "workspace_manager", test_mgr)

    # 1. Import 2 files into one project
    f1 = _FakeUpload(
        "orders.csv",
        b"order_id,name,email,amount\nO-1,  ali ,ALI@MAIL.COM,100\nO-1,ali,ali@mail.com,100\n",
    )
    f2 = _FakeUpload(
        "vendors.json",
        json.dumps([{"vendor_id": "V-1", "name": "Acme", "email": "bad-email"}]).encode("utf-8"),
    )
    resp = _run_sync(
        api_module.import_files(
            files=[f1, f2],
            name="Multi File Demo",
            tags="demo,studio",
            description="",
            format_override="auto",
            separator="",
            header_row=1,
            skip_rows=0,
            row_limit=0,
            encoding="auto",
            sheet_name="",
            store_archive_file=False,
        )
    )
    pid = resp["project"]["project_id"]

    # 2. Combined overview vs individual file-wise results
    ov = api_module.studio_project_overview(pid)
    assert ov["overview"]["total_files"] == 2
    assert ov["overview"]["total_rows"] == 3
    by_name = {f["file_name"]: f for f in ov["files"]}
    orders_fid = by_name["orders.csv"]["file_id"]
    vendors_fid = by_name["vendors.json"]["file_id"]
    assert by_name["orders.csv"]["total_rows"] == 2
    assert by_name["vendors.json"]["total_rows"] == 1

    # 3. Preview clean (does NOT modify working copy or original)
    prev = api_module.studio_preview_clean(
        pid, orders_fid, api_module.CleanRequestBody(duplicate_strategy="keep_first")
    )
    assert prev["removed_duplicates_count"] == 1
    assert prev["rows_after"] == 1
    still_orig = api_module.studio_file_detail(pid, orders_fid)
    assert still_orig["meta"]["working_row_count"] == 2

    # 4. Apply clean -> working copy changes, original stays untouched!
    applied = api_module.studio_apply_clean(
        pid, orders_fid, api_module.CleanRequestBody(duplicate_strategy="keep_first")
    )
    assert applied["meta"]["working_row_count"] == 1
    assert applied["meta"]["original_row_count"] == 2

    # 5. Reset restores working copy from untouched original
    reset = api_module.studio_reset_file(pid, orders_fid)
    assert reset["meta"]["working_row_count"] == 2

    # 6. Reusable custom validation rules CRUD + apply
    rule_resp = api_module.studio_save_rule(
        api_module.RuleSetBody(
            name="Strict Amount",
            description="Ensure amount >= 500",
            rules=[api_module.CustomRuleItem(column="amount", rule="min_value", value="500")],
        )
    )
    rid = rule_resp["rule_set"]["id"]
    api_module.studio_apply_ruleset(pid, orders_fid, api_module.ApplyRuleSetBody(rule_set_id=rid))
    det = api_module.studio_file_detail(pid, orders_fid)
    assert any(e["error_type"] == "CUSTOM_MIN_VALUE" for e in det["validation"]["errors"])

    # 7. Export endpoint logs into changelog
    exp = api_module.studio_export_artifact(pid, vendors_fid, artifact="errors", fmt="csv")
    assert exp.status_code == 200
    assert b"error_type" in exp.body
    vdet = api_module.studio_file_detail(pid, vendors_fid)
    assert any("EXPORT_ERRORS_CSV" in entry["action"] for entry in vdet["changelog"])

    # Delete rule set
    assert api_module.studio_delete_rule(rid)["deleted"] is True
