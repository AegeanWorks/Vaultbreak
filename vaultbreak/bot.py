"""Deterministic headless heist solver bot proving VaultBreak is winnable."""

from __future__ import annotations

import math

from keystone.input import ActionState
from keystone.pathfinding import Cell, NavGrid, find_path
from keystone.replay import FIXED_STEP

from vaultbreak.game import VaultBreakGame
from vaultbreak.sim import VaultSim


def _wrap_angle(angle: float) -> float:
    return (angle + math.pi) % math.tau - math.pi


class HeistBot:
    """Navigates the vault via A* to flip the switch, grab 3 relics, and escape."""

    def __init__(self) -> None:
        self.stage = 0
        self.route: tuple[Cell, ...] = ()
        self.waypoint_idx = 0
        self._last_gate_open = False
        self._replan_ticks = 0

    def _current_target(self, sim: VaultSim) -> Cell:
        if not sim.relics[0]:
            return sim.level.relic_cells[0]
        if not sim.relics[1]:
            return sim.level.relic_cells[1]
        if not sim.gate_open:
            return sim.level.switch_cell
        if not sim.relics[2]:
            return sim.level.relic_cells[2]
        return sim.level.extraction_cell

    def _plan(self, sim: VaultSim) -> None:
        start = sim.level.nearest_open_cell(sim.player.position, gate_open=sim.gate_open)
        goal = self._current_target(sim)
        base_grid = sim.level.nav_grid_open if sim.gate_open else sim.level.nav_grid_locked
        extra_blocked: set[Cell] = set(base_grid.blocked)
        for sentinel in sim.sentinels:
            scell = sim.level.cell_from_world(sentinel.position)
            for dy in range(-1, 2):
                for dx in range(-1, 2):
                    cand = (scell[0] + dx, scell[1] + dy)
                    if (
                        base_grid.in_bounds(cand)
                        and cand != start
                        and cand != goal
                    ):
                        extra_blocked.add(cand)
        avoid_grid = NavGrid(base_grid.width, base_grid.height, frozenset(extra_blocked))
        result = find_path(avoid_grid, start, goal, diagonal=False)
        if not result.found:
            result = find_path(base_grid, start, goal, diagonal=False)
        self.route = result.path
        self.waypoint_idx = 1 if len(self.route) > 1 else 0

    def next_action(self, sim: VaultSim) -> ActionState:
        """Compute one fixed-step ActionState toward the next heist objective."""
        if sim.outcome != "active":
            return ActionState()

        if sim.gate_open != self._last_gate_open:
            self._last_gate_open = sim.gate_open
            self.route = ()

        target_cell = self._current_target(sim)
        nearest_sentinel_dist = min(
            (
                math.hypot(s.position.x - sim.player.position.x, s.position.z - sim.player.position.z)
                for s in sim.sentinels
            ),
            default=99.0,
        )
        if self._replan_ticks > 0:
            self._replan_ticks -= 1
        if not self.route or self.route[-1] != target_cell or (nearest_sentinel_dist < 4.5 and self._replan_ticks == 0):
            self._plan(sim)
            self._replan_ticks = 20

        if self.waypoint_idx < len(self.route):
            wp = sim.level.world_center(self.route[self.waypoint_idx], sim.player.position.y)
            dx = wp.x - sim.player.position.x
            dz = wp.z - sim.player.position.z
            if math.hypot(dx, dz) < 0.45 and self.waypoint_idx + 1 < len(self.route):
                self.waypoint_idx += 1
                wp = sim.level.world_center(self.route[self.waypoint_idx], sim.player.position.y)
                dx = wp.x - sim.player.position.x
                dz = wp.z - sim.player.position.z
        else:
            wp = sim.level.world_center(target_cell, sim.player.position.y)
            dx = wp.x - sim.player.position.x
            dz = wp.z - sim.player.position.z

        desired_yaw = math.atan2(dx, -dz)
        yaw_err = _wrap_angle(desired_yaw - sim.player_yaw)
        yaw_step = max(-0.25, min(0.25, yaw_err))

        pressed: set[str] = set()
        if not sim.gate_open:
            sw = sim.level.world_center(sim.level.switch_cell, sim.player.position.y)
            if math.hypot(sw.x - sim.player.position.x, sw.z - sim.player.position.z) <= 2.2:
                pressed.add("interact")

        if sim.alert_level >= 1.0 and sim.decoy_cooldown <= 0.0:
            pressed.add("distract")

        forward = 1.0 if abs(yaw_err) < 0.9 else 0.2
        held = frozenset({"sprint"}) if nearest_sentinel_dist > 5.0 else frozenset()
        return ActionState(
            forward=forward,
            look_yaw=yaw_step,
            pressed=frozenset(pressed),
            held=held,
        )


def run_heist_bot(seed: int = 42, max_frames: int = 2400) -> VaultBreakGame:
    """Run ``HeistBot`` through ``VaultBreakGame`` and return the finished game."""
    game = VaultBreakGame(seed=seed, skip_intro=True, persist=False)
    game.build_scene()
    bot = HeistBot()
    for _ in range(max_frames):
        if game.sim.outcome != "active":
            break
        action = bot.next_action(game.sim)
        game.update(FIXED_STEP, action)
    return game
