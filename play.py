#!/usr/bin/env python3
"""One-click VaultBreak launcher.

Run ``python play.py`` from any working directory: this script resolves its own
location, puts ``projects/vaultbreak`` and ``projects/keystone`` on ``sys.path``
(no manual ``PYTHONPATH``), and starts the live windowed game::

    python -m keystone --game vaultbreak.game:VaultBreakGame

Extra CLI args pass straight through to Keystone, so headless proofs work too::

    python play.py --simulate --frames 180
    python play.py --describe
    python play.py --verify-determinism --frames 180
    python play.py --headless --frames 1 --size 960x540 --ui --out shot.png --report shot.json

Exit codes mirror ``keystone.__main__.main`` (0 ok, 1 failure, 2 usage).
"""

from __future__ import annotations

import sys
from pathlib import Path

GAME_DIR = Path(__file__).resolve().parent
KEYSTONE_DIR = GAME_DIR.parent / "keystone"
if (GAME_DIR / "vendor" / "keystone" / "__main__.py").is_file():
    KEYSTONE_DIR = GAME_DIR / "vendor"
GAME_SPEC = "vaultbreak.game:VaultBreakGameLive"
# Headless proofs run frames to completion; they must not write the real
# player profile, so use the non-persisting class for those commands.
PROOF_GAME_SPEC = "vaultbreak.game:VaultBreakGame"
PROOF_FLAGS = (
    "--replay",
    "--verify-determinism",
    "--simulate",
    "--playtest",
    "--headless",
)


def build_argv(extra: list[str]) -> list[str]:
    """Return Keystone argv, defaulting ``--game`` to VaultBreak."""
    if extra and extra[0] == "schema":
        return list(extra)
    if any(
        arg in ("--game", "--version", "--new")
        or arg.startswith("--game=")
        or arg.startswith("--new=")
        for arg in extra
    ):
        return list(extra)
    # A proof command always uses the non-persisting game, even alongside
    # --project (whose manifest game persists and would corrupt real stats).
    if any(
        arg == flag or arg.startswith(f"{flag}=")
        for arg in extra
        for flag in PROOF_FLAGS
    ):
        return ["--game", PROOF_GAME_SPEC, *extra]
    if any(arg == "--project" or arg.startswith("--project=") for arg in extra):
        return list(extra)
    return ["--game", GAME_SPEC, *extra]


def ensure_paths() -> None:
    """Add VaultBreak and sibling Keystone directories to ``sys.path``."""
    for candidate in (str(GAME_DIR), str(KEYSTONE_DIR)):
        if candidate not in sys.path:
            sys.path.insert(0, candidate)


def check_prerequisites() -> str | None:
    """Validate Python version, sibling Keystone checkout, and game package."""
    if sys.version_info < (3, 10):
        return (
            f"Why: Python {sys.version.split()[0]} is too old (VaultBreak needs 3.10+).\n"
            "Fix: install Python 3.10 or newer from https://www.python.org/downloads/ "
            "and re-run the launcher."
        )
    if not KEYSTONE_DIR.is_dir():
        return (
            f"Why: Keystone engine not found at {KEYSTONE_DIR}.\n"
            "Fix: keep the 'vaultbreak' and 'keystone' folders side by side under "
            "'projects/' and try again."
        )
    if not (GAME_DIR / "vaultbreak" / "game.py").is_file():
        return (
            f"Why: vaultbreak package not found under {GAME_DIR}.\n"
            "Fix: run this launcher from its own folder (don't move play.py away "
            "from the project checkout)."
        )
    return None


def main(argv: list[str] | None = None) -> int:
    """Run VaultBreak through Keystone after checking prerequisites."""
    problem = check_prerequisites()
    if problem is not None:
        print(f"VaultBreak could not start.\n{problem}", file=sys.stderr)
        return 1
    ensure_paths()
    try:
        from keystone.__main__ import main as keystone_main
    except ImportError as exc:
        print(
            "VaultBreak could not start.\n"
            f"Why: could not import the Keystone engine ({exc}).\n"
            "Fix: install the pinned stack with "
            f'`python -m pip install -r "{KEYSTONE_DIR / "requirements.txt"}"` '
            "then re-run the launcher.",
            file=sys.stderr,
        )
        return 1
    return keystone_main(build_argv(list(argv if argv is not None else sys.argv[1:])))


if __name__ == "__main__":
    raise SystemExit(main())
