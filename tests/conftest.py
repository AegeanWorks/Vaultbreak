"""Make VaultBreak and sibling Keystone importable and isolate runtime writes."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_DIR = Path(__file__).resolve().parents[1]
KEYSTONE_DIR = PROJECT_DIR.parent / "keystone"

for candidate in (PROJECT_DIR, KEYSTONE_DIR):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


@pytest.fixture(autouse=True)
def _isolated_runtime_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep test profile saves and replay exports inside a temporary directory."""
    try:
        from vaultbreak import profile
    except ImportError:
        profile = None
    if profile is not None and hasattr(profile, "DEFAULT_SAVE_PATH"):
        monkeypatch.setattr(profile, "DEFAULT_SAVE_PATH", tmp_path / "profile.json")
    try:
        from vaultbreak import game
    except ImportError:
        game = None
    if game is not None and hasattr(game, "REPLAY_DIR"):
        monkeypatch.setattr(game, "REPLAY_DIR", tmp_path / "replays")
