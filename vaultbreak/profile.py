"""Versioned atomic profile persistence (v4) using Keystone VersionedStore."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from keystone.persistence import LoadResult, VersionedStore

SCHEMA_VERSION = 4
DEFAULT_SAVE_PATH = Path(__file__).resolve().parents[1] / "saves" / "profile.json"
_RANK_ORDER = {"-": 0, "C": 1, "B": 2, "A": 3, "S": 4}


def _default_profile() -> dict[str, object]:
    return {
        "runs": 0,
        "escapes": 0,
        "best_score": 0,
        "best_time": None,
        "total_relics": 0,
        "total_gold": 0,
        "ghost_escapes": 0,
        "best_rank": "-",
        "floors_cleared": [],
        "terminals_hacked": 0,
        "emp_uses": 0,
        "recent_runs": [],
    }


def _migrate_v1_to_v2(data: dict) -> Mapping[str, object]:
    migrated = dict(data)
    migrated.setdefault("total_relics", 0)
    migrated.setdefault("best_time", None)
    migrated.setdefault("recent_runs", [])
    return migrated


def _migrate_v2_to_v3(data: dict) -> Mapping[str, object]:
    migrated = dict(data)
    migrated.setdefault("total_gold", 0)
    migrated.setdefault("ghost_escapes", 0)
    migrated.setdefault("best_rank", "-")
    migrated.setdefault("floors_cleared", [])
    return migrated


def _migrate_v3_to_v4(data: dict) -> Mapping[str, object]:
    migrated = dict(data)
    migrated.setdefault("terminals_hacked", 0)
    migrated.setdefault("emp_uses", 0)
    return migrated


def _validate_profile(data: dict) -> Mapping[str, object]:
    if not isinstance(data, Mapping):
        raise TypeError("profile payload must be a mapping")
    runs = int(data.get("runs", 0))
    escapes = int(data.get("escapes", 0))
    best_score = int(data.get("best_score", 0))
    total_relics = int(data.get("total_relics", 0))
    total_gold = int(data.get("total_gold", 0))
    ghost_escapes = int(data.get("ghost_escapes", 0))
    terminals_hacked = int(data.get("terminals_hacked", 0))
    emp_uses = int(data.get("emp_uses", 0))
    if (
        min(
            runs,
            escapes,
            best_score,
            total_relics,
            total_gold,
            ghost_escapes,
            terminals_hacked,
            emp_uses,
        )
        < 0
    ):
        raise ValueError("profile counts must be non-negative")
    best_time_raw = data.get("best_time")
    best_time = None if best_time_raw is None else float(best_time_raw)
    if best_time is not None and best_time < 0.0:
        raise ValueError("profile best_time must be non-negative")
    best_rank = str(data.get("best_rank", "-"))
    if best_rank not in _RANK_ORDER:
        best_rank = "-"
    floors_raw = data.get("floors_cleared", [])
    if not isinstance(floors_raw, list):
        raise TypeError("profile floors_cleared must be a list")
    floors_cleared = sorted({int(f) for f in floors_raw if 1 <= int(f) <= 4})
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
        "total_gold": total_gold,
        "ghost_escapes": ghost_escapes,
        "best_rank": best_rank,
        "floors_cleared": floors_cleared,
        "terminals_hacked": terminals_hacked,
        "emp_uses": emp_uses,
        "recent_runs": recent,
    }


def make_store(path: str | Path | None = None) -> VersionedStore:
    """Return a configured VersionedStore for VaultBreak player records."""
    target = Path(path) if path is not None else DEFAULT_SAVE_PATH
    return VersionedStore(
        target,
        schema=SCHEMA_VERSION,
        default=_default_profile,
        migrations={
            1: _migrate_v1_to_v2,
            2: _migrate_v2_to_v3,
            3: _migrate_v3_to_v4,
        },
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
    gold = max(0, int(summary.get("gold_collected", 0)))
    elapsed = max(0.0, float(summary.get("time", 0.0)))
    floor = max(1, min(4, int(summary.get("floor", 1))))
    rank = str(summary.get("rank", "-"))
    spotted = max(0, int(summary.get("times_spotted", 0)))
    hacked = bool(summary.get("terminal_hacked", False))
    emp_uses = max(0, int(summary.get("emp_uses", 0)))
    escaped = str(summary.get("outcome", "")) == "escaped"

    state["runs"] = int(state["runs"]) + 1
    state["total_relics"] = int(state["total_relics"]) + relics
    state["total_gold"] = int(state["total_gold"]) + gold
    state["terminals_hacked"] = int(state.get("terminals_hacked", 0)) + (1 if hacked else 0)
    state["emp_uses"] = int(state.get("emp_uses", 0)) + emp_uses
    if score > int(state["best_score"]):
        state["best_score"] = score
    if _RANK_ORDER.get(rank, 0) > _RANK_ORDER.get(str(state["best_rank"]), 0):
        state["best_rank"] = rank
    if escaped:
        state["escapes"] = int(state["escapes"]) + 1
        if spotted == 0:
            state["ghost_escapes"] = int(state["ghost_escapes"]) + 1
        cleared = set(state.get("floors_cleared", []))
        cleared.add(floor)
        state["floors_cleared"] = sorted(cleared)
        current_best_time = state["best_time"]
        if current_best_time is None or elapsed < float(current_best_time):
            state["best_time"] = round(elapsed, 3)

    recent = list(state.get("recent_runs", []))
    recent.append(
        {
            "floor": floor,
            "difficulty": str(summary.get("difficulty", "standard")),
            "outcome": str(summary.get("outcome", "unknown")),
            "rank": rank,
            "score": score,
            "relics": relics,
            "gold": gold,
            "time": round(elapsed, 2),
        }
    )
    state["recent_runs"] = recent[-8:]
    store.save(state)
    return state
