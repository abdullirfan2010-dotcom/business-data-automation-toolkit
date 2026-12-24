"""Non-destructive project workspace engine with Undo/Redo history, autosave, and .tar.gz archives.

Every imported dataset is copied into an isolated directory under `projects/<project_id>/`:
  - `meta.json`    : project title, tags, metadata, timestamps, schema/columns, source files
  - `raw/`         : untouched original copies of imported source files
  - `data.json`    : active working table rows (list of dicts) + row-level stars/flags
  - `history.json` : full Undo/Redo operation stack (edits, stars, flags, column renames)
"""

from __future__ import annotations

import io
import json
import shutil
import tarfile
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from datakit.exceptions import DataKitError

DEFAULT_WORKSPACES_DIR = Path("projects")
DEFAULT_SQL_CONNECTIONS_FILE = DEFAULT_WORKSPACES_DIR / "_sql_connections.json"
DEFAULT_AUTOSAVE_SECONDS = 300  # 5 minutes per specification


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_project_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"prj-{stamp}-{uuid.uuid4().hex[:6]}"


@dataclass
class WorkspaceOperation:
    """Single reversible mutation persisted in the Undo/Redo stack."""

    op_id: str
    kind: str  # "cell_edit" | "flag_toggle" | "star_toggle" | "bulk_transform"
    description: str
    timestamp_utc: str
    row_index: int
    column: str | None = None
    old_value: Any = None
    new_value: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "op_id": self.op_id,
            "kind": self.kind,
            "description": self.description,
            "timestamp_utc": self.timestamp_utc,
            "row_index": self.row_index,
            "column": self.column,
            "old_value": self.old_value,
            "new_value": self.new_value,
        }


@dataclass
class ProjectWorkspace:
    """In-memory handle for a loaded isolated project workspace."""

    project_id: str
    root_dir: Path
    meta: dict[str, Any]
    columns: list[str]
    rows: list[dict[str, str]]
    row_flags: dict[str, dict[str, bool]] = field(default_factory=dict)  # idx -> {starred, flagged}
    undo_stack: list[dict[str, Any]] = field(default_factory=list)
    redo_stack: list[dict[str, Any]] = field(default_factory=list)
    dirty: bool = False

    def save(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.meta["row_count"] = len(self.rows)
        self.meta["columns"] = self.columns
        self.meta["updated_at"] = _utc_now()
        self.meta["undo_count"] = len(self.undo_stack)
        self.meta["redo_count"] = len(self.redo_stack)

        (self.root_dir / "meta.json").write_text(
            json.dumps(self.meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (self.root_dir / "data.json").write_text(
            json.dumps(
                {
                    "columns": self.columns,
                    "rows": self.rows,
                    "row_flags": self.row_flags,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (self.root_dir / "history.json").write_text(
            json.dumps(
                {"undo_stack": self.undo_stack, "redo_stack": self.redo_stack},
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.dirty = False

    def _apply_mutation(self, op: dict[str, Any], *, reverse: bool) -> None:
        idx = int(op["row_index"])
        val = op["old_value"] if reverse else op["new_value"]
        kind = op["kind"]

        if kind == "cell_edit":
            col = str(op["column"])
            if 0 <= idx < len(self.rows):
                self.rows[idx][col] = "" if val is None else str(val)
        elif kind in {"star_toggle", "flag_toggle"}:
            key = "starred" if kind == "star_toggle" else "flagged"
            entry = self.row_flags.setdefault(str(idx), {"starred": False, "flagged": False})
            entry[key] = bool(val)
        elif kind == "row_transform":
            col = str(op["column"])
            changes = op["old_value"] if reverse else op["new_value"]
            if isinstance(changes, dict):
                for r_key, cell_val in changes.items():
                    r_idx = int(r_key)
                    if 0 <= r_idx < len(self.rows):
                        self.rows[r_idx][col] = "" if cell_val is None else str(cell_val)

    def edit_cell(self, row_index: int, column: str, new_value: str) -> dict[str, Any]:
        if not (0 <= row_index < len(self.rows)):
            raise DataKitError(f"Row index out of range: {row_index}")
        if column not in self.columns:
            raise DataKitError(f"Unknown column: {column}")

        old_value = str(self.rows[row_index].get(column, ""))
        if old_value == new_value:
            return {"changed": False, "row_index": row_index, "column": column, "value": new_value}

        op = WorkspaceOperation(
            op_id=uuid.uuid4().hex[:8],
            kind="cell_edit",
            description=f"Edited {column} at row {row_index + 1}",
            timestamp_utc=_utc_now(),
            row_index=row_index,
            column=column,
            old_value=old_value,
            new_value=new_value,
        ).to_dict()
        self._apply_mutation(op, reverse=False)
        self.undo_stack.append(op)
        self.redo_stack.clear()
        self.dirty = True
        self.save()
        return {"changed": True, "op": op, "undo_count": len(self.undo_stack), "redo_count": 0}

    def toggle_flag(self, row_index: int, field_name: str, value: bool) -> dict[str, Any]:
        if field_name not in {"starred", "flagged"}:
            raise DataKitError(f"Unsupported flag type: {field_name}")
        if not (0 <= row_index < len(self.rows)):
            raise DataKitError(f"Row index out of range: {row_index}")

        entry = self.row_flags.setdefault(str(row_index), {"starred": False, "flagged": False})
        old_val = bool(entry.get(field_name, False))
        if old_val == value:
            return {"changed": False, "row_index": row_index, field_name: value}

        kind = "star_toggle" if field_name == "starred" else "flag_toggle"
        op = WorkspaceOperation(
            op_id=uuid.uuid4().hex[:8],
            kind=kind,
            description=f"{'Starred' if value else 'Unstarred'} row {row_index + 1}"
            if field_name == "starred"
            else f"{'Flagged' if value else 'Unflagged'} row {row_index + 1}",
            timestamp_utc=_utc_now(),
            row_index=row_index,
            old_value=old_val,
            new_value=value,
        ).to_dict()
        self._apply_mutation(op, reverse=False)
        self.undo_stack.append(op)
        self.redo_stack.clear()
        self.dirty = True
        self.save()
        return {"changed": True, "op": op, "undo_count": len(self.undo_stack), "redo_count": 0}

    def transform_column(self, column: str, mode: str) -> dict[str, Any]:
        if column not in self.columns:
            raise DataKitError(f"Unknown column: {column}")

        def _apply_str(val: str) -> str:
            if mode == "trim":
                return " ".join(val.strip().split())
            if mode == "lower":
                return val.lower()
            if mode == "upper":
                return val.upper()
            if mode == "title":
                return " ".join(val.strip().split()).title()
            raise DataKitError(
                f"Unsupported column transform: {mode!r}.",
                hint="Choose one of: trim, lower, upper, title.",
            )

        old_map: dict[str, str] = {}
        new_map: dict[str, str] = {}
        for idx, row in enumerate(self.rows):
            old_v = str(row.get(column, ""))
            new_v = _apply_str(old_v)
            if old_v != new_v:
                old_map[str(idx)] = old_v
                new_map[str(idx)] = new_v

        if not new_map:
            return {"changed": False, "affected_rows": 0}

        op = WorkspaceOperation(
            op_id=uuid.uuid4().hex[:8],
            kind="row_transform",
            description=f"Transformed '{column}' ({mode}) on {len(new_map)} row(s)",
            timestamp_utc=_utc_now(),
            row_index=0,
            column=column,
            old_value=old_map,
            new_value=new_map,
        ).to_dict()
        self._apply_mutation(op, reverse=False)
        self.undo_stack.append(op)
        self.redo_stack.clear()
        self.dirty = True
        self.save()
        return {
            "changed": True,
            "affected_rows": len(new_map),
            "op": op,
            "undo_count": len(self.undo_stack),
            "redo_count": 0,
        }

    def undo(self) -> dict[str, Any]:
        if not self.undo_stack:
            return {"ok": False, "message": "Nothing to undo", "undo_count": 0, "redo_count": len(self.redo_stack)}
        op = self.undo_stack.pop()
        self._apply_mutation(op, reverse=True)
        self.redo_stack.append(op)
        self.dirty = True
        self.save()
        return {
            "ok": True,
            "reverted": op,
            "undo_count": len(self.undo_stack),
            "redo_count": len(self.redo_stack),
        }

    def redo(self) -> dict[str, Any]:
        if not self.redo_stack:
            return {"ok": False, "message": "Nothing to redo", "undo_count": len(self.undo_stack), "redo_count": 0}
        op = self.redo_stack.pop()
        self._apply_mutation(op, reverse=False)
        self.undo_stack.append(op)
        self.dirty = True
        self.save()
        return {
            "ok": True,
            "reapplied": op,
            "undo_count": len(self.undo_stack),
            "redo_count": len(self.redo_stack),
        }


class WorkspaceManager:
    """Manage isolated project workspaces, autosave loop, and .tar.gz archives."""

    def __init__(
        self,
        base_dir: Path | str = DEFAULT_WORKSPACES_DIR,
        autosave_interval_seconds: int = DEFAULT_AUTOSAVE_SECONDS,
    ) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.autosave_interval_seconds = autosave_interval_seconds
        self._cache: dict[str, ProjectWorkspace] = {}
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start_autosave(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            while not self._stop_event.wait(self.autosave_interval_seconds):
                with self._lock:
                    for ws in self._cache.values():
                        if ws.dirty:
                            ws.save()

        self._thread = threading.Thread(target=_loop, daemon=True, name="datakit-autosave")
        self._thread.start()

    def stop_autosave(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None

    def _safe_project_dir(self, project_id: str) -> Path:
        if not project_id or "/" in project_id or "\\" in project_id or ".." in project_id:
            raise DataKitError(f"Invalid project ID: {project_id!r}")
        return self.base_dir / project_id

    def create_project(
        self,
        *,
        name: str,
        columns: list[str],
        rows: list[dict[str, str]],
        source_files: list[str],
        raw_blobs: list[tuple[str, bytes]] | None = None,
        tags: list[str] | None = None,
        description: str = "",
        creator: str = "intern",
        subject: str = "",
        archive_source_note: str | None = None,
    ) -> ProjectWorkspace:
        if not columns or not rows:
            raise DataKitError(
                "A project cannot be created empty.",
                hint="Import at least one data record before creating a project.",
            )

        project_id = _new_project_id()
        root_dir = self._safe_project_dir(project_id)
        raw_dir = root_dir / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)

        # Store untouched raw copies for non-destructive editing guarantees.
        for filename, content in raw_blobs or []:
            safe_name = Path(filename).name
            (raw_dir / safe_name).write_bytes(content)

        now = _utc_now()
        meta: dict[str, Any] = {
            "project_id": project_id,
            "name": name.strip() or f"Untitled Import ({project_id[-6:]})",
            "tags": [t.strip() for t in (tags or []) if t.strip()],
            "description": description.strip(),
            "subject": subject.strip(),
            "creator": creator.strip() or "intern",
            "source_files": source_files,
            "archive_source_note": archive_source_note,
            "row_count": len(rows),
            "columns": columns,
            "undo_count": 0,
            "redo_count": 0,
            "autosave_interval_seconds": self.autosave_interval_seconds,
            "created_at": now,
            "updated_at": now,
        }
        ws = ProjectWorkspace(
            project_id=project_id,
            root_dir=root_dir,
            meta=meta,
            columns=list(columns),
            rows=[{col: str(r.get(col, "")) for col in columns} for r in rows],
        )
        ws.save()
        with self._lock:
            self._cache[project_id] = ws
        return ws

    def load_project(self, project_id: str) -> ProjectWorkspace:
        with self._lock:
            if project_id in self._cache:
                return self._cache[project_id]

        root_dir = self._safe_project_dir(project_id)
        if not root_dir.exists() or not (root_dir / "meta.json").exists():
            raise DataKitError(f"Project not found: {project_id}")

        meta = json.loads((root_dir / "meta.json").read_text(encoding="utf-8"))
        data = json.loads((root_dir / "data.json").read_text(encoding="utf-8"))
        history_path = root_dir / "history.json"
        if history_path.exists():
            hist = json.loads(history_path.read_text(encoding="utf-8"))
        else:
            hist = {"undo_stack": [], "redo_stack": []}

        ws = ProjectWorkspace(
            project_id=project_id,
            root_dir=root_dir,
            meta=meta,
            columns=list(data.get("columns", [])),
            rows=list(data.get("rows", [])),
            row_flags=dict(data.get("row_flags", {})),
            undo_stack=list(hist.get("undo_stack", [])),
            redo_stack=list(hist.get("redo_stack", [])),
        )
        with self._lock:
            self._cache[project_id] = ws
        return ws

    def list_projects(self, *, sort_by: str = "updated_at", descending: bool = True) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for entry in self.base_dir.iterdir():
            if not entry.is_dir() or entry.name.startswith("_"):
                continue
            meta_path = entry / "meta.json"
            if not meta_path.exists():
                continue
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                results.append(meta)
            except (OSError, json.JSONDecodeError):
                continue

        if sort_by == "name":
            results.sort(key=lambda m: str(m.get("name", "")).lower(), reverse=descending)
        elif sort_by == "row_count":
            results.sort(key=lambda m: int(m.get("row_count", 0)), reverse=descending)
        else:
            results.sort(key=lambda m: str(m.get("updated_at", "")), reverse=descending)
        return results

    def rename_project(self, project_id: str, new_name: str, tags: list[str] | None = None) -> dict[str, Any]:
        ws = self.load_project(project_id)
        if not new_name.strip():
            raise DataKitError("Project name cannot be blank.")
        ws.meta["name"] = new_name.strip()
        if tags is not None:
            ws.meta["tags"] = [t.strip() for t in tags if t.strip()]
        ws.save()
        return ws.meta

    def delete_project(self, project_id: str) -> None:
        root_dir = self._safe_project_dir(project_id)
        with self._lock:
            self._cache.pop(project_id, None)
        if not root_dir.exists():
            raise DataKitError(f"Project not found: {project_id}")
        shutil.rmtree(root_dir)

    def export_archive_bytes(self, project_id: str) -> bytes:
        ws = self.load_project(project_id)
        ws.save()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            tar.add(ws.root_dir, arcname=project_id)
        return buf.getvalue()

    def import_archive_bytes(self, archive_bytes: bytes) -> dict[str, Any]:
        """Safely import a `.tar.gz` project archive (with path-traversal protection)."""
        try:
            tar_buf = io.BytesIO(archive_bytes)
            with tarfile.open(fileobj=tar_buf, mode="r:gz") as tar:
                members = tar.getmembers()
                if not members:
                    raise DataKitError("Project archive is empty.")

                # Validate every member against path traversal / symlinks.
                for m in members:
                    member_path = Path(m.name)
                    if member_path.is_absolute() or ".." in member_path.parts or m.issym() or m.islnk():
                        raise DataKitError(
                            f"Rejected unsafe path inside archive: {m.name}"
                        )

                new_id = _new_project_id()
                dest = self._safe_project_dir(new_id)
                dest.mkdir(parents=True, exist_ok=True)

                # Detect common top-level directory inside archive.
                top_parts = {Path(m.name).parts[0] for m in members if Path(m.name).parts}
                strip_top = len(top_parts) == 1

                for m in members:
                    parts = Path(m.name).parts
                    rel_parts = parts[1:] if strip_top else parts
                    if not rel_parts:
                        continue
                    target = dest.joinpath(*rel_parts)
                    if m.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                    elif m.isfile():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        extracted = tar.extractfile(m)
                        if extracted is not None:
                            target.write_bytes(extracted.read())
        except tarfile.TarError as exc:
            raise DataKitError(
                f"Invalid .tar.gz project archive: {exc}",
                hint="Export a project archive from BadDrop/datakit first.",
            ) from exc

        meta_path = dest / "meta.json"
        if not meta_path.exists() or not (dest / "data.json").exists():
            shutil.rmtree(dest, ignore_errors=True)
            raise DataKitError(
                "Archive does not contain a valid project (missing meta.json or data.json)."
            )

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["project_id"] = new_id
        meta["updated_at"] = _utc_now()
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        return meta

    def list_saved_sql_connections(self) -> list[dict[str, Any]]:
        path = self.base_dir / "_sql_connections.json"
        if not path.exists():
            return []
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def save_sql_connection(self, conn: dict[str, Any]) -> list[dict[str, Any]]:
        existing = self.list_saved_sql_connections()
        name = str(conn.get("name", "")).strip()
        if not name:
            raise DataKitError("Connection name is required.")
        entry = {
            "id": conn.get("id") or f"conn-{uuid.uuid4().hex[:6]}",
            "name": name,
            "engine": str(conn.get("engine", "sqlite")).lower(),
            "database": str(conn.get("database", "")),
            "host": str(conn.get("host", "")),
            "port": str(conn.get("port", "")),
            "username": str(conn.get("username", "")),
            "saved_at": _utc_now(),
        }
        updated = [c for c in existing if c.get("id") != entry["id"] and c.get("name") != name]
        updated.insert(0, entry)
        (self.base_dir / "_sql_connections.json").write_text(
            json.dumps(updated, indent=2), encoding="utf-8"
        )
        return updated

    # ------------------------------------------------------------------
    # Multi-file Studio Storage (Original File Protection + Working Copy)
    # ------------------------------------------------------------------

    def _file_dir(self, project_id: str, file_id: str) -> Path:
        if not file_id or "/" in file_id or "\\" in file_id or ".." in file_id:
            raise DataKitError(f"Invalid file ID: {file_id!r}")
        return self._safe_project_dir(project_id) / "files" / file_id

    def add_project_file(
        self,
        project_id: str,
        *,
        file_name: str,
        file_format: str,
        encoding: str,
        columns: list[str],
        rows: list[dict[str, str]],
        raw_bytes: bytes | None = None,
    ) -> dict[str, Any]:
        """Store an untouched original file plus a separate working copy inside the project."""
        if not columns:
            raise DataKitError(f"Cannot import file '{file_name}' with no columns.")
        proj_dir = self._safe_project_dir(project_id)
        if not proj_dir.exists():
            raise DataKitError(f"Project not found: {project_id}")

        file_id = f"fil-{uuid.uuid4().hex[:8]}"
        fdir = self._file_dir(project_id, file_id)
        fdir.mkdir(parents=True, exist_ok=True)

        if raw_bytes is not None:
            safe_raw = Path(file_name).name or f"{file_id}.bin"
            (fdir / f"raw_{safe_raw}").write_bytes(raw_bytes)

        norm_rows = [{c: str(r.get(c, "")) for c in columns} for r in rows]
        now = _utc_now()
        meta: dict[str, Any] = {
            "file_id": file_id,
            "file_name": Path(file_name).name or file_id,
            "file_format": file_format,
            "encoding": encoding,
            "columns": list(columns),
            "original_row_count": len(norm_rows),
            "working_row_count": len(norm_rows),
            "fixed_rows": 0,
            "removed_duplicates": 0,
            "applied_rule_set_id": None,
            "last_cleaned_at": None,
            "last_diff": None,
            "created_at": now,
            "updated_at": now,
        }
        payload = {"columns": list(columns), "rows": norm_rows}
        (fdir / "original.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        (fdir / "working.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        (fdir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        (fdir / "changelog.json").write_text(
            json.dumps(
                [
                    {
                        "run_id": f"imp-{uuid.uuid4().hex[:6]}",
                        "timestamp_utc": now,
                        "file": meta["file_name"],
                        "action": "IMPORT",
                        "rows_before": len(norm_rows),
                        "rows_after": len(norm_rows),
                        "changed_values": 0,
                        "removed_duplicates": 0,
                        "remaining_errors": 0,
                        "operations": ["Imported original file (untouched) and created working copy"],
                    }
                ],
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return meta

    def ensure_legacy_file_seeded(self, project_id: str) -> list[dict[str, Any]]:
        """Auto-register legacy single-file workspaces as an editable Studio file record."""
        files_root = self._safe_project_dir(project_id) / "files"
        if files_root.exists() and any(p.is_dir() and (p / "meta.json").exists() for p in files_root.iterdir()):
            return self.list_project_files(project_id)

        ws = self.load_project(project_id)
        src_name = (ws.meta.get("source_files") or [f"{ws.meta.get('name', project_id)}.csv"])[0]
        ext = Path(src_name).suffix.lstrip(".").lower() or "csv"
        raw_path = ws.root_dir / "raw" / Path(src_name).name
        raw_bytes = raw_path.read_bytes() if raw_path.exists() else None
        meta = self.add_project_file(
            project_id,
            file_name=src_name,
            file_format=ext,
            encoding="utf-8",
            columns=ws.columns,
            rows=ws.rows,
            raw_bytes=raw_bytes,
        )
        return [meta]

    def list_project_files(self, project_id: str) -> list[dict[str, Any]]:
        files_root = self._safe_project_dir(project_id) / "files"
        if not files_root.exists():
            return []
        items: list[dict[str, Any]] = []
        for entry in sorted(files_root.iterdir()):
            mp = entry / "meta.json"
            if entry.is_dir() and mp.exists():
                try:
                    items.append(json.loads(mp.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError):
                    continue
        return items

    def load_project_file(self, project_id: str, file_id: str) -> dict[str, Any]:
        fdir = self._file_dir(project_id, file_id)
        if not fdir.exists() or not (fdir / "meta.json").exists():
            raise DataKitError(f"File '{file_id}' not found in project '{project_id}'.")
        meta = json.loads((fdir / "meta.json").read_text(encoding="utf-8"))
        original = json.loads((fdir / "original.json").read_text(encoding="utf-8"))
        working = json.loads((fdir / "working.json").read_text(encoding="utf-8"))
        changelog = (
            json.loads((fdir / "changelog.json").read_text(encoding="utf-8"))
            if (fdir / "changelog.json").exists()
            else []
        )
        return {
            "dir": fdir,
            "meta": meta,
            "original_columns": original["columns"],
            "original_rows": original["rows"],
            "working_columns": working["columns"],
            "working_rows": working["rows"],
            "changelog": changelog,
        }

    def save_working_copy(
        self,
        project_id: str,
        file_id: str,
        *,
        columns: list[str],
        rows: list[dict[str, str]],
        fixed_rows: int,
        removed_duplicates: int,
        diff_summary: dict[str, Any],
        changelog_entry: dict[str, Any],
    ) -> dict[str, Any]:
        bundle = self.load_project_file(project_id, file_id)
        fdir: Path = bundle["dir"]
        meta: dict[str, Any] = bundle["meta"]
        now = _utc_now()

        (fdir / "working.json").write_text(
            json.dumps({"columns": columns, "rows": rows}, ensure_ascii=False), encoding="utf-8"
        )
        meta["columns"] = list(columns)
        meta["working_row_count"] = len(rows)
        meta["fixed_rows"] = fixed_rows
        meta["removed_duplicates"] = removed_duplicates
        meta["last_cleaned_at"] = now
        meta["last_diff"] = diff_summary
        meta["updated_at"] = now
        (fdir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

        changelog: list[dict[str, Any]] = bundle["changelog"]
        changelog.insert(0, changelog_entry)
        (fdir / "changelog.json").write_text(
            json.dumps(changelog, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return meta

    def reset_working_copy(self, project_id: str, file_id: str) -> dict[str, Any]:
        """Restore working copy from untouched original file (Original File Protection guarantee)."""
        bundle = self.load_project_file(project_id, file_id)
        fdir: Path = bundle["dir"]
        meta: dict[str, Any] = bundle["meta"]
        now = _utc_now()

        (fdir / "working.json").write_text(
            json.dumps(
                {"columns": bundle["original_columns"], "rows": bundle["original_rows"]},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        meta["working_row_count"] = len(bundle["original_rows"])
        meta["fixed_rows"] = 0
        meta["removed_duplicates"] = 0
        meta["last_diff"] = None
        meta["updated_at"] = now
        (fdir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

        changelog: list[dict[str, Any]] = bundle["changelog"]
        changelog.insert(
            0,
            {
                "run_id": f"rst-{uuid.uuid4().hex[:6]}",
                "timestamp_utc": now,
                "file": meta["file_name"],
                "action": "RESET_TO_ORIGINAL",
                "rows_before": len(bundle["working_rows"]),
                "rows_after": len(bundle["original_rows"]),
                "changed_values": 0,
                "removed_duplicates": 0,
                "remaining_errors": 0,
                "operations": ["Restored working copy from untouched original file"],
            },
        )
        (fdir / "changelog.json").write_text(
            json.dumps(changelog, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return meta

    def append_export_log(
        self,
        project_id: str,
        file_id: str,
        artifact_type: str,
        fmt: str,
        download_name: str,
    ) -> None:
        bundle = self.load_project_file(project_id, file_id)
        fdir: Path = bundle["dir"]
        changelog: list[dict[str, Any]] = bundle["changelog"]
        changelog.insert(
            0,
            {
                "run_id": f"exp-{uuid.uuid4().hex[:6]}",
                "timestamp_utc": _utc_now(),
                "file": bundle["meta"]["file_name"],
                "action": f"EXPORT_{artifact_type.upper()}_{fmt.upper()}",
                "rows_before": len(bundle["working_rows"]),
                "rows_after": len(bundle["working_rows"]),
                "changed_values": 0,
                "removed_duplicates": 0,
                "remaining_errors": 0,
                "operations": [f"Downloaded {download_name}"],
            },
        )
        (fdir / "changelog.json").write_text(
            json.dumps(changelog, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def set_file_rule_set(self, project_id: str, file_id: str, rule_set_id: str | None) -> dict[str, Any]:
        bundle = self.load_project_file(project_id, file_id)
        meta = bundle["meta"]
        meta["applied_rule_set_id"] = rule_set_id
        meta["updated_at"] = _utc_now()
        (bundle["dir"] / "meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return meta

    # ------------------------------------------------------------------
    # Reusable Custom Validation Rule Sets
    # ------------------------------------------------------------------

    def list_rule_sets(self) -> list[dict[str, Any]]:
        path = self.base_dir / "_custom_rules.json"
        if not path.exists():
            return []
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def get_rule_set(self, rule_set_id: str | None) -> dict[str, Any] | None:
        if not rule_set_id:
            return None
        return next((r for r in self.list_rule_sets() if r.get("id") == rule_set_id), None)

    def save_rule_set(
        self,
        *,
        name: str,
        description: str,
        rules: list[dict[str, Any]],
        rule_set_id: str | None = None,
    ) -> dict[str, Any]:
        if not name.strip():
            raise DataKitError("Rule set name is required.")
        if not rules:
            raise DataKitError("Add at least one validation rule.")
        existing = self.list_rule_sets()
        rid = rule_set_id or f"rul-{uuid.uuid4().hex[:6]}"
        entry = {
            "id": rid,
            "name": name.strip(),
            "description": description.strip(),
            "rules": rules,
            "updated_at": _utc_now(),
        }
        updated = [r for r in existing if r.get("id") != rid]
        updated.insert(0, entry)
        (self.base_dir / "_custom_rules.json").write_text(
            json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return entry

    def delete_rule_set(self, rule_set_id: str) -> None:
        existing = self.list_rule_sets()
        filtered = [r for r in existing if r.get("id") != rule_set_id]
        (self.base_dir / "_custom_rules.json").write_text(
            json.dumps(filtered, indent=2, ensure_ascii=False), encoding="utf-8"
        )
