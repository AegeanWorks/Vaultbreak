#!/usr/bin/env python3
"""Capture deterministic headless Keystone camera-path evidence routes for VaultBreak."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
KEYSTONE_DIR = PROJECT_DIR.parent / "keystone"
for candidate in (str(PROJECT_DIR), str(KEYSTONE_DIR)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from keystone.app import Engine  # noqa: E402
from keystone.evidence import (  # noqa: E402
    Checkpoint,
    camera_path_route,
    capture_route,
    diff_evidence,
    write_evidence,
)

from vaultbreak.assets import build_intro_camera_path  # noqa: E402
from vaultbreak.game import VaultBreakGame  # noqa: E402


def run_route_evidence(
    out_dir: Path,
    *,
    width: int = 480,
    height: int = 270,
    frames: int = 60,
    seed: int = 42,
    floor: int = 1,
    compare: Path | None = None,
) -> dict[str, object]:
    """Run a 3-checkpoint CameraPath evidence capture and optional diff."""
    total_frames = max(3, int(frames))
    game = VaultBreakGame(seed=seed, floor=floor, skip_intro=False, persist=False)
    checkpoints = (
        Checkpoint(1, "overlook"),
        Checkpoint(max(2, total_frames // 2), "mid_hall"),
        Checkpoint(total_frames, "entry"),
    )
    route = camera_path_route(
        build_intro_camera_path(game.sim.level),
        frames=total_frames,
        name=f"vaultbreak-f{game.sim.floor}-intro",
        checkpoints=checkpoints,
    )
    target = Path(out_dir)
    engine = Engine(game, width=width, height=height, visible=False, ui=False)
    try:
        summary = capture_route(engine, route, target)
    finally:
        engine.close()

    summary_path = target / "summary.json"
    write_evidence(summary_path, summary)
    result: dict[str, object] = dict(summary)
    if compare is not None:
        baseline = json.loads(Path(compare).read_text(encoding="utf-8"))
        diff = diff_evidence(baseline, summary)
        diff_path = target / "diff.json"
        diff_path.write_text(json.dumps(diff, indent=2) + "\n", encoding="utf-8")
        result["diff"] = diff
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=PROJECT_DIR / "evidence" / "route-proof",
        help="output evidence route directory",
    )
    parser.add_argument(
        "--compare",
        type=Path,
        default=None,
        help="optional baseline summary.json path for diff_evidence",
    )
    parser.add_argument("--width", type=int, default=480, help="capture width")
    parser.add_argument("--height", type=int, default=270, help="capture height")
    parser.add_argument("--frames", type=int, default=60, help="route frame count")
    parser.add_argument("--seed", type=int, default=42, help="deterministic seed")
    parser.add_argument(
        "--floor",
        type=int,
        choices=range(1, 6),
        metavar="1..5",
        default=1,
        help="vault floor index (1..5)",
    )
    args = parser.parse_args(argv)

    result = run_route_evidence(
        args.out,
        width=args.width,
        height=args.height,
        frames=args.frames,
        seed=args.seed,
        floor=args.floor,
        compare=args.compare,
    )
    print(f"summary={(args.out / 'summary.json').as_posix()}")
    print(f"route_hash={result['route_hash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
