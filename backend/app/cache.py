"""Disk cache for upstream API responses.

The point of this module is that a *free* tool should not repeat a request it
has already paid for in latency. Every successful upstream response is written
to disk keyed by a hash of the exact request. A repeat query is instant.

Cache lifetimes are deliberately conservative: source metadata and citation
counts move slowly, so a day (works) or a month (sources) is plenty.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"

# Sources mutate yearly at most. A month is generous.
SOURCES_TTL = 30 * 24 * 3600
# Work records and citation counts drift slowly. A day is conservative.
WORKS_TTL = 24 * 3600
# (SHORT_TTL was declared for negative-result caching and never referenced by
#  any caller. No source caches an empty result today, so it was dead.)

_LOCK = threading.Lock()
_MAX_ENTRIES = 4000

# Bound the cache directory so a long-running session cannot grow without limit.
_PRUNE_EVERY = 200
_writes_since_prune = 0


def _canonical(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def make_key(namespace: str, payload: Any) -> str:
    digest = hashlib.sha256(f"{namespace}:{_canonical(payload)}".encode("utf-8")).hexdigest()
    return digest[:32]


def _path(key: str) -> Path:
    return CACHE_DIR / f"{key}.json"


def get(key: str) -> tuple[Any, float] | None:
    """Return (payload, age_seconds) if present and fresh enough."""
    path = _path(key)
    try:
        stat = path.stat()
    except OSError:
        return None
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    ttl = float(envelope.get("ttl", WORKS_TTL))
    age = time.time() - float(envelope.get("cached_at", 0))
    if age > ttl:
        return None
    return envelope.get("payload"), age


def get_stale(key: str) -> tuple[Any, float] | None:
    """Return a payload regardless of age. Used when the budget is dry and
    showing slightly old results beats showing an error."""
    path = _path(key)
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return envelope.get("payload"), time.time() - float(envelope.get("cached_at", 0))


def set(key: str, payload: Any, ttl: float = WORKS_TTL, namespace: str = "") -> None:
    global _writes_since_prune
    with _LOCK:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            envelope = {
                "cached_at": time.time(),
                "ttl": ttl,
                "namespace": namespace,
                "payload": payload,
            }
            fd, tmp = tempfile.mkstemp(dir=str(CACHE_DIR), suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(envelope, handle, separators=(",", ":"), default=str)
                os.replace(tmp, _path(key))
            except Exception:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except OSError:
            return  # A cache write failure must never fail the request.

        _writes_since_prune += 1
        if _writes_since_prune >= _PRUNE_EVERY:
            prune()
            _writes_since_prune = 0


def prune() -> int:
    """Evict expired entries, then the oldest ones if still over budget."""
    removed = 0
    with _LOCK:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            entries = []
            for path in CACHE_DIR.glob("*.json"):
                try:
                    entries.append((path.stat().st_mtime, path))
                except OSError:
                    continue

            for path in list(CACHE_DIR.glob("*.tmp")):
                path.unlink(missing_ok=True)

            now = time.time()
            survivors = []
            for mtime, path in entries:
                try:
                    envelope = json.loads(path.read_text(encoding="utf-8"))
                    ttl = float(envelope.get("ttl", WORKS_TTL))
                except (json.JSONDecodeError, OSError):
                    path.unlink(missing_ok=True)
                    removed += 1
                    continue
                if now - mtime > ttl:
                    path.unlink(missing_ok=True)
                    removed += 1
                else:
                    survivors.append((mtime, path))

            if len(survivors) > _MAX_ENTRIES:
                survivors.sort()
                for _, path in survivors[: len(survivors) - _MAX_ENTRIES]:
                    path.unlink(missing_ok=True)
                    removed += 1
        except OSError:
            pass
    return removed


def stats() -> dict[str, Any]:
    try:
        paths = list(CACHE_DIR.glob("*.json"))
    except OSError:
        return {"entries": 0, "bytes": 0, "dir": str(CACHE_DIR)}
    total = 0
    for path in paths:
        try:
            total += path.stat().st_size
        except OSError:
            continue
    return {
        "entries": len(paths),
        "bytes": total,
        "megabytes": round(total / 1_048_576, 2),
        "dir": str(CACHE_DIR),
    }


def clear() -> int:
    with _LOCK:
        removed = 0
        for path in list(CACHE_DIR.glob("*")):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


# ---------------------------------------------------------------------------
# Budget ledger -- REMOVED
# ---------------------------------------------------------------------------
# read_budget / write_budget / bump_counter existed to track an OpenAlex USD
# allowance. OpenAlex was removed from the product (its keyless pool ended and
# the API now requires a key), which made the ledger unreachable: nothing in
# app/ ever called these three functions. They were dead code that read as a
# live cost-control mechanism, and a stale budget.json with OpenAlex-era
# values sat on disk implying spend was still being tracked.
#
# Every remaining source is keyless and unmetered, so there is nothing to
# meter. If a metered provider is ever added back, it needs a real ledger
# wired into the request path, not three orphaned helpers.
