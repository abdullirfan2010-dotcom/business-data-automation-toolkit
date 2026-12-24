"""Unit tests for OpenRefine-style WorkspaceManager, multi-format importer, and read-only SQL."""

from __future__ import annotations

import io
import sqlite3
import tarfile
import zipfile
from pathlib import Path

import openpyxl
import pytest

from datakit.exceptions import DataKitError, MalformedFileError, UnsupportedFormatError
from datakit.importer import (
    ParseOptions,
    extract_uploaded_files,
    fetch_url_bytes,
    merge_tables,
    parse_clipboard_text,
    parse_single_file,
    run_sqlite_query,
    validate_readonly_sql,
)
from datakit.workspace import WorkspaceManager


def test_multi_file_merge_prepends_source_and_appends_new_columns() -> None:
    t1 = parse_single_file("fruits.csv", b"Fruit,Quantity\nOrange,4\nApple,6\n")
    t2 = parse_single_file(
        "berries.csv",
        b"Quantity,Berry,Berry source\n9,Mulberry,Greece\n2,Blueberry,Canada\n",
    )
    cols, rows = merge_tables([t1, t2])
    assert cols == ["source_file", "Fruit", "Quantity", "Berry", "Berry source"]
    assert len(rows) == 4
    assert rows[0]["source_file"] == "fruits.csv"
    assert rows[0]["Fruit"] == "Orange"
    assert rows[2]["source_file"] == "berries.csv"
    assert rows[2]["Berry"] == "Mulberry"
    assert rows[2]["Fruit"] == ""


def test_archive_extraction_zip_targz_and_rejects_rar() -> None:
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("orders.csv", "id,val\n1,10\n")
    expanded_zip = extract_uploaded_files([("bundle.zip", zip_buf.getvalue())])
    assert expanded_zip[0][0] == "orders.csv"
    assert expanded_zip[0][2] == "bundle.zip"

    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w:gz") as tf:
        data = b"id,val\n2,20\n"
        info = tarfile.TarInfo("more.csv")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    expanded_tar = extract_uploaded_files([("bundle.tar.gz", tar_buf.getvalue())])
    assert expanded_tar[0][0] == "more.csv"

    with pytest.raises(UnsupportedFormatError, match="rar"):
        extract_uploaded_files([("bad.rar", b"not-supported")])


def test_xlsx_xml_and_clipboard_parsing() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sales"
    ws.append(["id", "amount"])
    ws.append(["S-1", 100])
    ws2 = wb.create_sheet("Notes")
    ws2.append(["note"])
    ws2.append(["hello"])
    buf = io.BytesIO()
    wb.save(buf)

    parsed_xlsx = parse_single_file("demo.xlsx", buf.getvalue(), ParseOptions(sheet_name="Sales"))
    assert parsed_xlsx.detected_format == "xlsx"
    assert len(parsed_xlsx.worksheets) == 2
    assert parsed_xlsx.rows == [{"id": "S-1", "amount": "100"}]

    xml_bytes = b"<orders><order><id>1</id><name>Ali</name></order></orders>"
    parsed_xml = parse_single_file("demo.xml", xml_bytes)
    assert parsed_xml.columns == ["id", "name"]
    assert parsed_xml.rows == [{"id": "1", "name": "Ali"}]

    clip_lines = parse_clipboard_text("alpha\nbeta\ngamma\n")
    assert clip_lines.columns == ["value"]
    assert len(clip_lines.rows) == 3

    clip_tsv = parse_clipboard_text("a\tb\n1\t2\n")
    assert clip_tsv.columns == ["a", "b"]
    assert clip_tsv.rows == [{"a": "1", "b": "2"}]

    with pytest.raises(MalformedFileError, match="empty"):
        parse_clipboard_text("   \n")


def test_url_guard_rejects_gsheet_in_web_mode() -> None:
    with pytest.raises(DataKitError, match="Google Sheets"):
        fetch_url_bytes("https://docs.google.com/spreadsheets/d/abc123/edit", allow_gsheets=False)


def test_readonly_sqlite_blocks_mutations(tmp_path: Path) -> None:
    db_file = tmp_path / "sample.db"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE items (id INTEGER, name TEXT)")
    conn.execute("INSERT INTO items VALUES (1, 'Pen'), (2, 'Book')")
    conn.commit()
    conn.close()

    cols, rows, tables = run_sqlite_query(str(db_file), "SELECT id, name FROM items")
    assert tables == ["items"]
    assert cols == ["id", "name"]
    assert len(rows) == 2

    with pytest.raises(DataKitError, match="blocked"):
        validate_readonly_sql("DELETE FROM items")
    with pytest.raises(DataKitError, match="blocked"):
        validate_readonly_sql("DROP TABLE items")
    with pytest.raises(DataKitError, match="single"):
        validate_readonly_sql("SELECT 1; SELECT 2")


def test_workspace_undo_redo_flags_transform_and_archive_roundtrip(tmp_path: Path) -> None:
    mgr = WorkspaceManager(base_dir=tmp_path / "projects")
    ws = mgr.create_project(
        name="Seeded Test",
        columns=["id", "name"],
        rows=[{"id": "1", "name": "  ali khan "}, {"id": "2", "name": "sara"}],
        source_files=["seed.csv"],
        raw_blobs=[("seed.csv", b"id,name\n1,  ali khan \n2,sara\n")],
        tags=["test", "qa"],
    )
    # Untouched raw copy exists
    assert (ws.root_dir / "raw" / "seed.csv").exists()

    # Cell edit + undo + redo
    ws.edit_cell(0, "name", "Ali Khan")
    assert ws.rows[0]["name"] == "Ali Khan"
    assert len(ws.undo_stack) == 1
    ws.undo()
    assert ws.rows[0]["name"] == "  ali khan "
    ws.redo()
    assert ws.rows[0]["name"] == "Ali Khan"

    # Star / Flag toggle
    ws.toggle_flag(1, "starred", True)
    ws.toggle_flag(1, "flagged", True)
    assert ws.row_flags["1"]["starred"] is True
    assert ws.row_flags["1"]["flagged"] is True

    # Column transform
    res = ws.transform_column("name", "upper")
    assert res["affected_rows"] == 2
    assert ws.rows[1]["name"] == "SARA"

    # Archive round-trip preserves data AND history
    archive_bytes = mgr.export_archive_bytes(ws.project_id)
    imported_meta = mgr.import_archive_bytes(archive_bytes)
    assert imported_meta["project_id"] != ws.project_id
    loaded = mgr.load_project(imported_meta["project_id"])
    assert loaded.rows[1]["name"] == "SARA"
    assert len(loaded.undo_stack) == len(ws.undo_stack)

    # Rename & delete
    mgr.rename_project(ws.project_id, "Renamed Project")
    assert mgr.list_projects(sort_by="name", descending=False)[0]["name"] == "Renamed Project"
    mgr.delete_project(ws.project_id)
    assert not ws.root_dir.exists()
