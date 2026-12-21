"""Unit tests for safe CSV/JSON reading and error handling."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from datakit.exceptions import (
    EmptyInputError,
    InputFileError,
    MalformedFileError,
    UnsupportedFormatError,
)
from datakit.reader import read_dataset


def test_missing_file_and_directory_errors(tmp_path: Path) -> None:
    with pytest.raises(InputFileError, match="not found"):
        read_dataset(tmp_path / "does_not_exist.csv")

    with pytest.raises(InputFileError, match="is a directory"):
        read_dataset(tmp_path)


def test_unsupported_extension_error(tmp_path: Path) -> None:
    xlsx = tmp_path / "report.xlsx"
    xlsx.write_text("dummy", encoding="utf-8")
    with pytest.raises(UnsupportedFormatError, match="Unsupported file format"):
        read_dataset(xlsx)


def test_empty_and_header_only_csv_errors(tmp_path: Path) -> None:
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("", encoding="utf-8")
    with pytest.raises(EmptyInputError, match="empty"):
        read_dataset(empty_csv)

    whitespace_csv = tmp_path / "spaces.csv"
    whitespace_csv.write_text("   \n\t\n", encoding="utf-8")
    with pytest.raises(EmptyInputError, match="whitespace"):
        read_dataset(whitespace_csv)

    header_only = tmp_path / "header_only.csv"
    header_only.write_text("order_id,customer_name\n", encoding="utf-8")
    with pytest.raises(EmptyInputError, match="0 data rows"):
        read_dataset(header_only)


def test_malformed_csv_headers_and_corrupt_json(tmp_path: Path) -> None:
    dup_headers = tmp_path / "dup.csv"
    dup_headers.write_text("order_id,order_id\n1,2\n", encoding="utf-8")
    with pytest.raises(MalformedFileError, match="Duplicate header"):
        read_dataset(dup_headers)

    blank_header = tmp_path / "blank_header.csv"
    blank_header.write_text("order_id,,status\n1,x,paid\n", encoding="utf-8")
    with pytest.raises(MalformedFileError, match="empty or unnamed header"):
        read_dataset(blank_header)

    broken_json = tmp_path / "broken.json"
    broken_json.write_text('[{"order_id": "1",]', encoding="utf-8")
    with pytest.raises(MalformedFileError, match="Invalid JSON syntax"):
        read_dataset(broken_json)

    empty_json = tmp_path / "empty.json"
    empty_json.write_text("[]", encoding="utf-8")
    with pytest.raises(EmptyInputError, match="0 records"):
        read_dataset(empty_json)

    bad_root_json = tmp_path / "bad_root.json"
    bad_root_json.write_text('{"foo": "bar"}', encoding="utf-8")
    with pytest.raises(MalformedFileError, match="record list"):
        read_dataset(bad_root_json)

    bad_item_json = tmp_path / "bad_item.json"
    bad_item_json.write_text('["not-an-object"]', encoding="utf-8")
    with pytest.raises(MalformedFileError, match="expected an object"):
        read_dataset(bad_item_json)


def test_wrapped_json_and_utf8_bom_and_latin1(tmp_path: Path) -> None:
    wrapped = tmp_path / "wrapped.json"
    wrapped.write_text(
        json.dumps({"records": [{"customer_id": "C-1", "full_name": "José García", "active": True}]}),
        encoding="utf-8",
    )
    loaded_json = read_dataset(wrapped)
    assert len(loaded_json.dataframe) == 1
    assert loaded_json.dataframe.loc[0, "full_name"] == "José García"
    assert loaded_json.row_number_offset == 1

    bom_csv = tmp_path / "bom.csv"
    bom_csv.write_bytes("\ufefforder_id,customer_name\nORD-1,Müller\n".encode("utf-8"))
    loaded_bom = read_dataset(bom_csv)
    assert loaded_bom.encoding == "utf-8-sig"
    assert loaded_bom.dataframe.columns.tolist() == ["order_id", "customer_name"]

    latin_csv = tmp_path / "latin.csv"
    latin_csv.write_bytes("order_id,customer_name\nORD-1,René\n".encode("latin-1"))
    loaded_latin = read_dataset(latin_csv)
    assert loaded_latin.encoding == "latin-1"
    assert loaded_latin.dataframe.loc[0, "customer_name"] == "René"
