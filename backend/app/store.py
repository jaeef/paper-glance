"""Saved-set persistence.

SQLite was deferred by the review: a 200-line JSON index serves one local user
perfectly, and sets are small (50 papers with abstracts is roughly 200 KB). The
storage path is isolated behind this module so swapping in SQLite later touches
one file.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import Paper, SavedSet, SavedSetSummary

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SETS_FILE = DATA_DIR / "sets.json"

_LOCK = threading.Lock()
_MAX_SETS = 200


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path, root: str) -> dict[str, Any]:
    """Load a {root: {...}} JSON index. Shared by sets and the reading library."""
    if not path.exists():
        return {root: {}}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        # A corrupt index must not brick the tool. Preserve it for inspection
        # and continue with an empty store.
        try:
            path.replace(path.with_suffix(".corrupt.json"))
        except OSError:
            pass
        return {root: {}}
    if not isinstance(raw, dict) or not isinstance(raw.get(root), dict):
        return {root: {}}
    return raw


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic write: a crash mid-write must not destroy the user's data.
    fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _load() -> dict[str, Any]:
    return read_json(SETS_FILE, "sets")


def _save(data: dict[str, Any]) -> None:
    write_json(SETS_FILE, data)


def summarise(record: dict[str, Any]) -> SavedSetSummary:
    papers = record.get("papers") or []
    years = [p.get("year") for p in papers if isinstance(p.get("year"), int)]
    clusters = {p.get("subfield") for p in papers if isinstance(p, dict) and p.get("subfield")}
    return SavedSetSummary(
        id=record["id"],
        name=record.get("name") or "Untitled set",
        query=record.get("query"),
        created_at=record.get("created_at") or _now(),
        paper_count=len(papers),
        clusters=len(clusters),
        year_min=min(years) if years else None,
        year_max=max(years) if years else None,
    )


def list_sets() -> list[SavedSetSummary]:
    with _LOCK:
        data = _load()
        summaries = [summarise(rec) for rec in data["sets"].values() if isinstance(rec, dict)]
    summaries.sort(key=lambda s: s.created_at, reverse=True)
    return summaries


def get_set(set_id: str) -> SavedSet | None:
    with _LOCK:
        data = _load()
        record = data["sets"].get(set_id)
    if not isinstance(record, dict):
        return None
    try:
        return SavedSet.model_validate(record)
    except Exception:
        return None


def save_set(name: str, query: str | None, papers: list[dict[str, Any]]) -> SavedSet:
    clean = [p for p in papers if isinstance(p, dict) and isinstance(p.get("id"), str) and p.get("id")]
    # Dedupe on record id, preserving order.
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for paper in clean:
        if paper["id"] not in seen:
            seen.add(paper["id"])
            unique.append(paper)

    record = {
        "id": uuid.uuid4().hex[:12],
        "name": name.strip() or "Untitled set",
        "query": (query or "").strip() or None,
        "created_at": _now(),
        "papers": unique,
    }
    with _LOCK:
        data = _load()
        if len(data["sets"]) >= _MAX_SETS:
            oldest = sorted(
                (r for r in data["sets"].values() if isinstance(r, dict)),
                key=lambda r: r.get("created_at") or "",
            )
            for stale in oldest[: len(data["sets"]) - _MAX_SETS + 1]:
                data["sets"].pop(stale.get("id"), None)
        data["sets"][record["id"]] = record
        _save(data)
    return SavedSet.model_validate(record)


def update_set(set_id: str, name: str | None = None) -> SavedSet | None:
    with _LOCK:
        data = _load()
        record = data["sets"].get(set_id)
        if not isinstance(record, dict):
            return None
        if name is not None and name.strip():
            record["name"] = name.strip()
        data["sets"][set_id] = record
        _save(data)
    return SavedSet.model_validate(record)


def delete_set(set_id: str) -> bool:
    with _LOCK:
        data = _load()
        existed = data["sets"].pop(set_id, None) is not None
        if existed:
            _save(data)
    return existed


def stats() -> dict[str, Any]:
    with _LOCK:
        data = _load()
    records = [r for r in data["sets"].values() if isinstance(r, dict)]
    return {
        "sets": len(records),
        "papers": sum(len(r.get("papers") or []) for r in records),
        "file": str(SETS_FILE),
    }
