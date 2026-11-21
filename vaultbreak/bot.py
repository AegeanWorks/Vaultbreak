"""Deterministic headless heist solver bot across all 5 VaultBreak floors."""

from __future__ import annotations

import math

from keystone.input import ActionState
from keystone.pathfinding import Cell, NavGrid, find_path
from keystone.replay import FIXED_STEP

from vaultbreak.level import is_laser_active
from vaultbreak.sim import SentinelState, VaultSim


def _wrap_angle(angle: float) -> float:
    return (angle + math.pi) % math.tau - math.pi


class HeistBot:
    """Navigates any VaultBreak floor via A*, decoys, cloak, EMP, and laser avoidance."""

    def __init__(self) -> None:
        self.route: tuple[Cell, ...] = ()
        self.waypoint_idx = 0
        self._last_gate_open = False
        self._replan_ticks = 0
        self._evading = False
        self._evade_last: tuple[float, float] | None = None
        self._evade_stuck = 0
        self._evade_suppress = 0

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
            if sentinel.stun_timer > 0.0:
                continue
            scell = sim.level.cell_from_world(sentinel.position)
            for dy in range(-1, 2):
                for dx in range(-1, 2):
                    cand = (scell[0] + dx, scell[1] + dy)
                    if base_grid.in_bounds(cand) and cand != start and cand != goal:
                        extra_blocked.add(cand)

        if not sim.gate_open and sim.cloak_timer <= 0.0:
            for laser in sim.level.lasers:
                if is_laser_active(laser, sim.time) and laser.cell not in (start, goal):
                    extra_blocked.add(laser.cell)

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
                if s.stun_timer <= 0.0
            ),
            default=99.0,
        )

        # Evasion is a deliberate state, not a single-frame tweak: while a
        # chasing sentinel is inside contact range and neither cloak nor EMP
        # is ready, turn away and sprint until clear, then resume the route.
        threat: SentinelState | None = None
        threat_dist = math.inf
        for sentinel in sim.sentinels:
            if sentinel.stun_timer > 0.0 or sentinel.state not in ("chase", "alert"):
                continue
            dist = math.hypot(
                sentinel.position.x - sim.player.position.x,
                sentinel.position.z - sim.player.position.z,
            )
            if dist < threat_dist:
                threat_dist = dist
                threat = sentinel
        if self._evade_suppress > 0:
            self._evade_suppress -= 1
            self._evading = False
        elif threat is not None and threat_dist < 2.2:
            self._evading = True
        elif threat is None or threat_dist > 3.5:
            self._evading = False
        if self._evading and threat is not None:
            # If "away" points into a wall, sprinting just pins us there while
            # the guard hovers. After sustained zero progress, follow the
            # route briefly so we can slide around the obstacle.
            here = (sim.player.position.x, sim.player.position.z)
            if self._evade_last is not None and math.hypot(
                here[0] - self._evade_last[0], here[1] - self._evade_last[1]
            ) < 0.02:
                self._evade_stuck += 1
            else:
                self._evade_stuck = 0
            self._evade_last = here
            if self._evade_stuck >= 30:
                self._evade_stuck = 0
                self._evade_suppress = 60
                self._evading = False
        if self._evading and threat is not None:
            away_x = sim.player.position.x - threat.position.x
            away_z = sim.player.position.z - threat.position.z
            if math.hypot(away_x, away_z) > 1e-6:
                away_yaw = math.atan2(away_x, -away_z)
                away_err = _wrap_angle(away_yaw - sim.player_yaw)
                pressed_evade: set[str] = set()
                if sim.cloak_cooldown <= 0.0:
                    pressed_evade.add("cloak")
                if sim.emp_cooldown <= 0.0 and sim.emp_orb is None:
                    pressed_evade.add("emp")
                if sim.decoy_cooldown <= 0.0:
                    pressed_evade.add("distract")
                return ActionState(
                    forward=1.0,
                    look_yaw=max(-0.25, min(0.25, away_err)),
                    pressed=frozenset(pressed_evade),
                    held=frozenset({"sprint"}),
                )

        if self._replan_ticks > 0:
            self._replan_ticks -= 1
        if (
            not self.route
            or self.route[-1] != target_cell
            or (nearest_sentinel_dist < 4.5 and self._replan_ticks == 0)
        ):
            self._plan(sim)
            self._replan_ticks = 18

        if self.waypoint_idx < len(self.route):
            wp_cell = self.route[self.waypoint_idx]
            wp = sim.level.world_center(wp_cell, sim.player.position.y)
            dx = wp.x - sim.player.position.x
            dz = wp.z - sim.player.position.z
            if math.hypot(dx, dz) < 0.45 and self.waypoint_idx + 1 < len(self.route):
                self.waypoint_idx += 1
                wp_cell = self.route[self.waypoint_idx]
                wp = sim.level.world_center(wp_cell, sim.player.position.y)
                dx = wp.x - sim.player.position.x
                dz = wp.z - sim.player.position.z
        else:
            wp_cell = target_cell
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

        # A decoy redirects a guard that is not already chasing; mid-chase the
        # cloak and EMP are the tools that actually save the player.
        being_chased = any(
            s.state == "chase" and s.stun_timer <= 0.0 for s in sim.sentinels
        )
        if (
            sim.alert_level >= 1.0
            and not being_chased
            and sim.decoy_cooldown <= 0.0
        ):
            pressed.add("distract")
        if sim.scan_cooldown <= 0.0 and sim.time < 0.1:
            pressed.add("scan")
        if (
            sim.alert_level >= 1.5
            and nearest_sentinel_dist < 4.2
            and sim.emp_cooldown <= 0.0
            and sim.emp_orb is None
        ):
            pressed.add("emp")

        # Lasers are cycling hazards: watch both the next waypoint and the
        # cell we are standing on, otherwise a beam that switches on under us
        # deals damage while the bot calmly waits for the waypoint ahead.
        player_cell = sim.level.cell_from_world(sim.player.position)
        active_laser_ahead = (
            not sim.gate_open
            and any(
                laser.cell == wp_cell and is_laser_active(laser, sim.time)
                for laser in sim.level.lasers
            )
        )
        standing_in_laser = (
            not sim.gate_open
            and any(
                laser.cell == player_cell and is_laser_active(laser, sim.time)
                for laser in sim.level.lasers
            )
        )
        if (
            active_laser_ahead
            or standing_in_laser
            or sim.alert_level >= 1.5
            or sim.camera_suspicion >= 1.0
        ) and sim.cloak_cooldown <= 0.0:
            pressed.add("cloak")

        forward = 1.0 if abs(yaw_err) < 0.9 else 0.2
        if active_laser_ahead and sim.cloak_timer <= 0.0:
            forward = 0.0
        if standing_in_laser and sim.cloak_timer <= 0.0:
            # Waiting on an active beam is worse than leaving its cell.
            forward = 1.0
        held = frozenset({"sprint"}) if nearest_sentinel_dist > 5.0 else frozenset()
        return ActionState(
            forward=forward,
            look_yaw=yaw_step,
            pressed=frozenset(pressed),
            held=held,
        )


def run_heist_bot_sim(
    seed: int = 42,
    *,
    floor: int = 1,
    difficulty: str = "standard",
    max_frames: int = 3600,
) -> VaultSim:
    """Run ``HeistBot`` on ``VaultSim`` and return the finished simulation."""
    sim = VaultSim(seed=seed, floor=floor, difficulty=difficulty)
    bot = HeistBot()
    for _ in range(max_frames):
        if sim.outcome != "active":
            break
        sim.step(FIXED_STEP, bot.next_action(sim))
    return sim
