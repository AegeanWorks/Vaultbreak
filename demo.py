#!/usr/bin/env python3
"""Headless scripted drive: prints WORLD-DELTA lines, no input, exits 0."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
KEYSTONE_DIR = PROJECT_DIR.parent / "keystone"
for candidate in (str(PROJECT_DIR), str(KEYSTONE_DIR)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

FRAMES = 360
STEP = 1.0 / 60.0


def _parse_seed(argv: list[str]) -> int | None:
    if "--scripted" not in argv:
        return None
    seed = 0
    for index, arg in enumerate(argv):
        if arg == "--seed":
            token = argv[index + 1] if index + 1 < len(argv) else None
        elif arg.startswith("--seed="):
            token = arg.split("=", 1)[1]
        else:
            continue
        try:
            seed = int(token)
        except (TypeError, ValueError):
            print("Usage: python demo.py --scripted [--seed N]")
            sys.exit(2)
        break
    return seed


if __name__ == "__main__":
    seed = _parse_seed(sys.argv)
    if seed is None:
        print("Usage: python demo.py --scripted [--seed N]")
        sys.exit(2)

    from vaultbreak.bot import HeistBot
    from vaultbreak.sim import VaultSim

    sim = VaultSim(seed=seed)
    bot = HeistBot()
    for _ in range(FRAMES):
        if sim.outcome != "active":
            break
        sim.step(STEP, bot.next_action(sim))

    print(f"SEED: {seed}")
    print(f"WORLD-DELTA: distance=0.00->{sim.distance_moved:.2f}")
    print(f"WORLD-DELTA: floor=1->{sim.floor}")
    print(f"WORLD-DELTA: score=0->{sim.score}")
    print(f"WORLD-DELTA: gold=0->{sim.gold_collected}")
    print(f"WORLD-DELTA: relics=0->{sim.relics_collected}")
    print(f"WORLD-DELTA: gate_open=False->{sim.gate_open}")
    print(f"WORLD-DELTA: terminal_hacked=False->{sim.terminal_hacked}")
    print(f"WORLD-DELTA: crouching=False->{sim.crouching}")
    print(f"WORLD-DELTA: secret_opened=False->{sim.level.secret_opened}")
    print(f"WORLD-DELTA: outcome=active->{sim.outcome}")
    print(f"WORLD-DELTA: rank=-->{sim.rank}")
    print("OK: scripted drive complete")
