"""Versioned atomic profile persistence for VaultBreak using Keystone VersionedStore."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from keystone.persistence import LoadResult, VersionedStore

SCHEMA_VERSION = 2
DEFAULT_SAVE_PATH = Path(__file__).resolve().parents[1] / "saves" / "profile.json"


def _default_profile() -> dict[str, object]:
    return {
        "runs": 0,
        "escapes": 0,
        "best_score": 0,
        "best_time": None,
        "total_relics": 0,
        "recent_runs": [],
    }


def _migrate_v1_to_v2(data: dict) -> Mapping[str, object]:
    migrated = dict(data)
    migrated.setdefault("total_relics", 0)
    migrated.setdefault("best_time", None)
    migrated.setdefault("recent_runs", [])
    return migrated


def _validate_profile(data: dict) -> Mapping[str, object]:
    if not isinstance(data, Mapping):
        raise TypeError("profile payload must be a mapping")
    runs = int(data.get("runs", 0))
    escapes = int(data.get("escapes", 0))
    best_score = int(data.get("best_score", 0))
    total_relics = int(data.get("total_relics", 0))
    if min(runs, escapes, best_score, total_relics) < 0:
        raise ValueError("profile counts must be non-negative")
    best_time_raw = data.get("best_time")
    best_time = None if best_time_raw is None else float(best_time_raw)
    if best_time is not None and best_time < 0.0:
        raise ValueError("profile best_time must be non-negative")
    recent_raw = data.get("recent_runs", [])
    if not isinstance(recent_raw, list):
        raise TypeError("profile recent_runs must be a list")
    recent = [dict(item) for item in recent_raw[-8:] if isinstance(item, Mapping)]
    return {
        "runs": runs,
        "escapes": escapes,
        "best_score": best_score,
        "best_time": best_time,
        "total_relics": total_relics,
        "recent_runs": recent,
    }


def make_store(path: str | Path | None = None) -> VersionedStore:
    """Return a configured VersionedStore for VaultBreak player records."""
    target = Path(path) if path is not None else DEFAULT_SAVE_PATH
    return VersionedStore(
        target,
        schema=SCHEMA_VERSION,
        default=_default_profile,
        migrations={1: _migrate_v1_to_v2},
        validate=_validate_profile,
    )


def load_profile(path: str | Path | None = None) -> LoadResult:
    """Load the persisted profile, recovering via migration/backup/quarantine."""
    return make_store(path).load()


def record_run(summary: Mapping[str, object], path: str | Path | None = None) -> dict[str, object]:
    """Update the profile with one finished heist summary and save atomically."""
    store = make_store(path)
    state = dict(store.load().state)
    score = max(0, int(summary.get("score", 0)))
    relics = max(0, int(summary.get("relics_collected", 0)))
    elapsed = max(0.0, float(summary.get("time", 0.0)))
    escaped = str(summary.get("outcome", "")) == "escaped"

    state["runs"] = int(state["runs"]) + 1
    state["total_relics"] = int(state["total_relics"]) + relics
    if score > int(state["best_score"]):
        state["best_score"] = score
    if escaped:
        state["escapes"] = int(state["escapes"]) + 1
        current_best_time = state["best_time"]
        if current_best_time is None or elapsed < float(current_best_time):
            state["best_time"] = round(elapsed, 3)

    recent = list(state.get("recent_runs", []))
    recent.append(
        {
            "outcome": str(summary.get("outcome", "unknown")),
            "score": score,
            "relics": relics,
            "time": round(elapsed, 2),
        }
    )
    state["recent_runs"] = recent[-8:]
    store.save(state)
    return state
