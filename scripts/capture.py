#!/usr/bin/env python3
"""Capture deterministic headless VaultBreak v4 screenshots, replay log, and WAV loops."""

from __future__ import annotations

import argparse
import math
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
from keystone.replay import FIXED_STEP, CommandLog  # noqa: E402

from vaultbreak.bot import HeistBot  # noqa: E402
from vaultbreak.game import VaultBreakGame  # noqa: E402
from vaultbreak.music import render_alert_soundtrack, render_soundtrack  # noqa: E402
from vaultbreak.sim import PLAYER_HALF, SmokeCloudState  # noqa: E402


def export_bot_replay(out_path: Path, *, seed: int = 42, floor: int = 1) -> Path:
    """Record a deterministic full-escape HeistBot CommandLog compatible with ``play.py --replay``."""
    game = VaultBreakGame(seed=seed, floor=floor, skip_intro=False, persist=False)
    game.build_scene()
    log = CommandLog(seed=seed, step=FIXED_STEP)

    skip = ActionState(pressed=frozenset({"skip_intro"}))
    log.record(skip)
    game.update(FIXED_STEP, skip)

    bot = HeistBot()
    for _ in range(2400):
        if game.sim.outcome != "active":
            break
        action = bot.next_action(game.sim)
        log.record(action)
        game.update(FIXED_STEP, action)

    if game.sim.outcome != "escaped" or game.sim.relics_collected != 3:
        raise RuntimeError(
            f"HeistBot failed to escape during replay export: "
            f"outcome={game.sim.outcome!r}, relics={game.sim.relics_collected}"
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    log.save(out_path)
    return out_path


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
    floor = 5 if mode == "floor5" else (4 if mode == "floor4" else 1)
    game = VaultBreakGame(seed=seed, floor=floor, skip_intro=skip_intro, persist=False)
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
            # Position at south approach to the Security Switch and trigger Pulse Scanner
            # so crosshair prompt, radar banner, and minimap scan frame all show cleanly.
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
            game.sim.scan_cooldown = 0.0
            game.update(FIXED_STEP, ActionState(pressed=frozenset({"scan"})))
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
                position=Vec3(gate_pos.x, gate_pos.y, gate_pos.z + 2.4),
                half_extents=PLAYER_HALF,
                on_ground=True,
            )
            game.sim.player_yaw = 0.0
            game.sim.player_pitch = -0.06
            relic2_pos = game.sim.level.world_center(game.sim.level.relic_cells[2], 1.1)
            game.particles.burst("sparkle", 20, origin=relic2_pos)
            game.update(FIXED_STEP, ActionState())
        elif mode == "victory":
            bot = HeistBot()
            limit = 2400 if frames is None else max(0, frames)
            for _ in range(limit):
                if game.sim.outcome != "active":
                    break
                game.update(FIXED_STEP, bot.next_action(game.sim))
            if game.sim.outcome != "escaped":
                raise RuntimeError(f"HeistBot did not escape in victory capture: {game.sim.outcome!r}")
            game.update(FIXED_STEP, ActionState())
        elif mode == "floor4":
            for _ in range(30 if frames is None else max(0, frames)):
                game.update(FIXED_STEP, ActionState())
            tp = game.sim.level.world_center(
                game.sim.level.terminal_cell, PLAYER_HALF.y + game.sim.controller.skin
            )
            game.sim.player = CharacterBody(
                position=Vec3(tp.x + 2.2, tp.y, tp.z),
                half_extents=PLAYER_HALF,
                on_ground=True,
            )
            game.sim.player_yaw = -math.pi * 0.5
            game.sim.player_pitch = -0.15
            game.sim.crouching = True
            game.sim.smoke_cloud = SmokeCloudState(
                center=Vec3(tp.x - 1.6, 1.0, tp.z - 0.8), radius=3.2, timer=3.8
            )
            game.particles.burst("decoy", 16, origin=game.sim.smoke_cloud.center)
            game.update(FIXED_STEP, ActionState())
        elif mode == "floor5":
            for _ in range(30 if frames is None else max(0, frames)):
                game.update(FIXED_STEP, ActionState())
            tp = game.sim.level.world_center(
                game.sim.level.terminal_cell, PLAYER_HALF.y + game.sim.controller.skin
            )
            game.sim.player = CharacterBody(
                position=Vec3(tp.x, tp.y, tp.z + 2.2),
                half_extents=PLAYER_HALF,
                on_ground=True,
            )
            game.sim.player_yaw = 0.0
            game.sim.player_pitch = -0.12
            game.sim.crouching = True
            game.sim.smoke_cloud = SmokeCloudState(
                center=Vec3(tp.x - 1.6, 1.0, tp.z - 0.9), radius=3.2, timer=3.8
            )
            game.particles.burst("decoy", 16, origin=game.sim.smoke_cloud.center)
            game.update(FIXED_STEP, ActionState())
        elif mode == "tactical":
            bot = HeistBot()
            for _ in range(90 if frames is None else max(0, frames)):
                if game.sim.outcome != "active":
                    break
                game.update(FIXED_STEP, bot.next_action(game.sim))
            game.update(FIXED_STEP, ActionState(pressed=frozenset({"tactical_cam"})))
            # The tactical view needs enough frames to finish the camera blend
            # (~21 frames) regardless of a short --frames override.
            for _ in range(28):
                game.update(FIXED_STEP, ActionState())
        else:
            raise ValueError(f"unknown capture mode: {mode!r}")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        if report_path is not None:
            report_path.parent.mkdir(parents=True, exist_ok=True)
        engine.capture(out_path, report_path)
    finally:
        engine.close()


def capture_all_evidence(
    evidence_dir: Path | None = None,
    *,
    width: int = 960,
    height: int = 540,
    seed: int = 42,
    frames: int | None = None,
) -> list[Path]:
    """Generate the standard VaultBreak v4 evidence suite under ``evidence/``."""
    target_dir = evidence_dir if evidence_dir is not None else PROJECT_DIR / "evidence"
    specs = (
        ("intro", "vaultbreak-intro"),
        ("gameplay", "vaultbreak-gameplay"),
        ("sanctum", "vaultbreak-sanctum-open"),
        ("victory", "vaultbreak-victory"),
        ("floor4", "vaultbreak-floor4-core"),
        ("floor5", "vaultbreak-floor5-apex"),
        ("tactical", "vaultbreak-tactical-cam"),
    )
    written: list[Path] = []
    for mode, stem in specs:
        png = target_dir / f"{stem}.png"
        rep = target_dir / f"{stem}.json"
        capture_shot(
            mode, png, rep,
            width=width, height=height, seed=seed, frames=frames,
        )
        written.append(png)
        written.append(rep)
    written.append(export_bot_replay(target_dir / "bot_escape_replay.json", seed=seed))
    written.append(render_soundtrack(target_dir / "vaultbreak-theme.wav", seed=seed))
    written.append(render_alert_soundtrack(target_dir / "vaultbreak-alert.wav", seed=seed))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("all", "intro", "gameplay", "sanctum", "victory", "floor4", "floor5", "tactical"),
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

    if args.mode == "all" and args.report is not None:
        parser.error("--report is only meaningful for a single --mode")

    if args.mode == "all":
        written = capture_all_evidence(
            evidence_dir=args.out,
            width=args.width,
            height=args.height,
            seed=args.seed,
            frames=args.frames,
        )
        for path in written or ():
            try:
                print(path.relative_to(PROJECT_DIR).as_posix())
            except ValueError:
                print(path.as_posix())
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
