#!/usr/bin/env python3
"""Capture deterministic headless VaultBreak screenshots and JSON frame reports."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
KEYSTONE_DIR = PROJECT_DIR.parent / "keystone"
for candidate in (str(PROJECT_DIR), str(KEYSTONE_DIR)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from keystone.app import Engine  # noqa: E402
from keystone.character import CharacterBody  # noqa: E402
from keystone.input import ActionState  # noqa: E402
from keystone.math3d import Vec3  # noqa: E402
from keystone.replay import FIXED_STEP  # noqa: E402

from vaultbreak.bot import HeistBot  # noqa: E402
from vaultbreak.game import VaultBreakGame  # noqa: E402
from vaultbreak.sim import PLAYER_HALF  # noqa: E402


def capture_shot(
    mode: str,
    out_path: Path,
    report_path: Path | None = None,
    *,
    width: int = 960,
    height: int = 540,
    seed: int = 42,
    frames: int | None = None,
) -> None:
    """Drive VaultBreak headlessly and capture one PNG + optional JSON report."""
    skip_intro = mode != "intro"
    game = VaultBreakGame(seed=seed, skip_intro=skip_intro, persist=False)
    engine = Engine(game, width=width, height=height, visible=False, ui=True)
    try:
        if mode == "intro":
            count = 24 if frames is None else max(0, frames)
            for _ in range(count):
                game.update(FIXED_STEP, ActionState())
        elif mode == "gameplay":
            bot = HeistBot()
            count = 160 if frames is None else max(0, frames)
            for _ in range(count):
                if game.sim.outcome != "active":
                    break
                game.update(FIXED_STEP, bot.next_action(game.sim))
            # Position at south approach to the Security Switch so crosshair prompt & console show cleanly.
            sw = game.sim.level.world_center(
                game.sim.level.switch_cell, PLAYER_HALF.y + game.sim.controller.skin
            )
            game.sim.player = CharacterBody(
                position=Vec3(sw.x, sw.y, sw.z + 2.5),
                half_extents=PLAYER_HALF,
                on_ground=True,
            )
            game.sim.player_yaw = 0.0
            game.sim.player_pitch = -0.25
            game.update(FIXED_STEP, ActionState())
        elif mode == "sanctum":
            bot = HeistBot()
            limit = 1800 if frames is None else max(0, frames)
            for _ in range(limit):
                if game.sim.gate_open and game.sim.relics_collected >= 2:
                    break
                if game.sim.outcome != "active":
                    break
                game.update(FIXED_STEP, bot.next_action(game.sim))
            # Frame the opened Sanctum doorway looking directly at the Crimson Core relic.
            gate_pos = game.sim.level.world_center(
                game.sim.level.gate_cell, PLAYER_HALF.y + game.sim.controller.skin
            )
            game.sim.player = CharacterBody(
                position=Vec3(gate_pos.x, gate_pos.y, gate_pos.z + 2.0),
                half_extents=PLAYER_HALF,
                on_ground=True,
            )
            game.sim.player_yaw = 0.0
            game.sim.player_pitch = -0.08
            relic2_pos = game.sim.level.world_center(game.sim.level.relic_cells[2], 1.1)
            game.particles.burst("sparkle", 20, origin=relic2_pos)
            game.update(FIXED_STEP, ActionState())
        else:
            raise ValueError(f"unknown capture mode: {mode!r}")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        if report_path is not None:
            report_path.parent.mkdir(parents=True, exist_ok=True)
        engine.capture(out_path, report_path)
    finally:
        engine.close()


def capture_all_evidence(evidence_dir: Path | None = None) -> list[Path]:
    """Generate the standard VaultBreak evidence suite under ``evidence/``."""
    target_dir = evidence_dir if evidence_dir is not None else PROJECT_DIR / "evidence"
    specs = (
        ("intro", "vaultbreak-intro"),
        ("gameplay", "vaultbreak-gameplay"),
        ("sanctum", "vaultbreak-sanctum-open"),
    )
    written: list[Path] = []
    for mode, stem in specs:
        png = target_dir / f"{stem}.png"
        rep = target_dir / f"{stem}.json"
        capture_shot(mode, png, rep)
        written.append(png)
        written.append(rep)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("all", "intro", "gameplay", "sanctum"),
        default="all",
        help="which evidence scenario to capture",
    )
    parser.add_argument("--out", type=Path, default=None, help="output PNG path (single mode)")
    parser.add_argument("--report", type=Path, default=None, help="output JSON report path")
    parser.add_argument("--frames", type=int, default=None, help="override step count")
    parser.add_argument("--seed", type=int, default=42, help="deterministic simulation seed")
    parser.add_argument("--width", type=int, default=960, help="capture width")
    parser.add_argument("--height", type=int, default=540, help="capture height")
    args = parser.parse_args(argv)

    if args.mode == "all":
        written = capture_all_evidence()
        for path in written:
            print(path.relative_to(PROJECT_DIR).as_posix())
        return 0

    out = args.out or (PROJECT_DIR / "evidence" / f"vaultbreak-{args.mode}.png")
    rep = args.report or out.with_suffix(".json")
    capture_shot(
        args.mode,
        out,
        rep,
        width=args.width,
        height=args.height,
        seed=args.seed,
        frames=args.frames,
    )
    print(out.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
