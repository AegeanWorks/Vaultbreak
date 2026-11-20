"""Unit tests for VaultBreak multi-floor levels, stealth mechanics, and determinism."""

from __future__ import annotations

import math

import pytest
from keystone.character import CharacterBody
from keystone.errors import KeystoneError
from keystone.input import ActionState
from keystone.math3d import Vec3
from keystone.pathfinding import find_path
from keystone.replay import FIXED_STEP
from keystone.testing import STATE_SECTIONS, full_state_hash

from vaultbreak.bot import HeistBot
from vaultbreak.level import build_vault_level, is_laser_active
from vaultbreak.sim import PLAYER_HALF, VaultSim


def test_all_three_floors_reachability_and_validation() -> None:
    for floor in (1, 2, 3):
        level = build_vault_level(floor)
        assert not level.nav_grid_locked.is_open(level.gate_cell)
        assert level.nav_grid_open.is_open(level.gate_cell)
        assert find_path(level.nav_grid_locked, level.player_spawn, level.switch_cell).found
        assert find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[0]).found
        assert find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[1]).found
        assert not find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[2]).found
        assert find_path(level.nav_grid_open, level.player_spawn, level.relic_cells[2]).found
        for gold_cell in level.gold_cells:
            assert level.nav_grid_locked.is_open(gold_cell)
        for laser in level.lasers:
            assert level.nav_grid_locked.is_open(laser.cell)
        for route in level.patrol_routes:
            for cell in route:
                assert level.nav_grid_locked.is_open(cell)

    with pytest.raises(KeystoneError):
        build_vault_level(99)
    with pytest.raises(KeystoneError):
        VaultSim(difficulty="impossible")


def test_player_grounding_wall_collision_step_up_and_jump() -> None:
    sim = VaultSim(seed=7)
    sim.step(FIXED_STEP, ActionState())
    assert sim.player.on_ground
    assert abs(sim.player.position.y - PLAYER_HALF.y) < 1e-3

    for _ in range(45):
        sim.step(FIXED_STEP, ActionState(forward=-1.0))
    assert sim.player.position.z <= 22.0 - PLAYER_HALF.z + 0.05

    dais_entry = sim.level.world_center((6, 8), PLAYER_HALF.y + sim.controller.skin)
    sim.player = CharacterBody(position=dais_entry, half_extents=PLAYER_HALF, on_ground=True)
    sim.player_yaw = math.pi * 0.5
    for _ in range(30):
        sim.step(FIXED_STEP, ActionState(forward=1.0))
    assert sim.player.on_ground
    assert sim.player.position.y > PLAYER_HALF.y + 0.2

    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"jump"})))
    assert not sim.player.on_ground
    assert sim.player.velocity.y > 0.0


def test_directional_vision_cone_and_suspicion_ramp() -> None:
    sim = VaultSim(seed=42)
    sentinel = sim.sentinels[0]
    sentinel.yaw = -math.pi * 0.5  # Facing -X west along row 5 open corridor
    s_pos = sentinel.position

    # Behind sentinel (east +X, outside 2.8m hearing range) stays undetected.
    sim.player = CharacterBody(
        position=Vec3(s_pos.x + 3.6, PLAYER_HALF.y + sim.controller.skin, s_pos.z),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    detected_behind, _ = sim._sentinel_detects_player(sentinel, sprinting=False)
    assert detected_behind is False

    # Directly in front of sentinel (-X) within cone triggers suspicion -> chase.
    sim.player = CharacterBody(
        position=Vec3(s_pos.x - 3.6, PLAYER_HALF.y + sim.controller.skin, s_pos.z),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    detected_front, _ = sim._sentinel_detects_player(sentinel, sprinting=False)
    assert detected_front is True

    for _ in range(55):
        sim.step(FIXED_STEP, ActionState())
        if sentinel.state == "chase":
            break
    assert sentinel.state == "chase"
    assert sim.times_spotted >= 1


def test_lasers_gold_abilities_and_ghost_rank() -> None:
    sim = VaultSim(seed=11)
    laser = sim.level.lasers[0]
    # Advance slightly until laser 0 is active.
    while not is_laser_active(laser, sim.time):
        sim.step(FIXED_STEP, ActionState())
    laser_pos = sim.level.world_center(laser.cell, PLAYER_HALF.y + sim.controller.skin)

    # Cloaking protects player from active laser damage.
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"cloak"})))
    assert "cloak_activated" in sim.events
    assert sim.cloak_timer > 0.0
    sim.player = CharacterBody(position=laser_pos, half_extents=PLAYER_HALF, on_ground=True)
    sim.step(FIXED_STEP, ActionState())
    assert sim.integrity == sim.max_integrity

    # Expired cloak exposes player to active laser tripwire.
    sim.cloak_timer = 0.0
    sim.step(FIXED_STEP, ActionState())
    assert "laser_hit" in sim.events
    assert sim.integrity == sim.max_integrity - 1

    # Opening gate disables all lasers.
    sim.flip_switch()
    assert not any(sim.active_lasers())

    # Scan ability and bonus gold pickup.
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"scan"})))
    assert "scan_pulse" in sim.events
    assert sim.scan_timer > 0.0
    gold_pos = sim.level.world_center(sim.level.gold_cells[0], PLAYER_HALF.y + sim.controller.skin)
    sim.player = CharacterBody(position=gold_pos, half_extents=PLAYER_HALF, on_ground=True)
    score_before = sim.score
    sim.step(FIXED_STEP, ActionState())
    assert sim.gold_collected == 1
    assert sim.score >= score_before + 100

    # Clean ghost escape yields S rank and ghost bonus.
    ghost_sim = VaultSim(seed=11)
    for idx in range(3):
        ghost_sim.collect_relic(idx)
    ext_pos = ghost_sim.level.world_center(
        ghost_sim.level.extraction_cell, PLAYER_HALF.y + ghost_sim.controller.skin
    )
    ghost_sim.player = CharacterBody(position=ext_pos, half_extents=PLAYER_HALF, on_ground=True)
    ghost_sim.step(FIXED_STEP, ActionState())
    assert ghost_sim.outcome == "escaped"
    assert ghost_sim.ghost_bonus == 650
    assert ghost_sim.rank == "S"


@pytest.mark.parametrize("floor", [1, 2, 3])
def test_heist_bot_escapes_all_three_floors(floor: int) -> None:
    sim = VaultSim(seed=42, floor=floor, difficulty="standard")
    bot = HeistBot()
    for _ in range(3600):
        if sim.outcome != "active":
            break
        sim.step(FIXED_STEP, bot.next_action(sim))
    assert sim.outcome == "escaped", f"floor {floor} failed with {sim.outcome}"
    assert sim.relics_collected == 3
    assert sim.gate_open
    assert sim.rank in ("S", "A", "B", "C")


def test_full_state_sections_and_replay_determinism() -> None:
    actions = [
        ActionState(forward=1.0),
        ActionState(forward=1.0, right=0.5, held=frozenset({"sprint"})),
        ActionState(pressed=frozenset({"scan"})),
        ActionState(pressed=frozenset({"cloak"})),
        ActionState(pressed=frozenset({"distract"})),
        ActionState(look_yaw=0.2, forward=1.0),
    ]
    sim_a = VaultSim(seed=42, floor=2, difficulty="phantom")
    sim_b = VaultSim(seed=42, floor=2, difficulty="phantom")
    for idx in range(36):
        act = actions[idx % len(actions)]
        sim_a.step(FIXED_STEP, act)
        sim_b.step(FIXED_STEP, act)

    full_a = sim_a.full_state()
    assert tuple(full_a.keys()) == STATE_SECTIONS
    assert "scan" in full_a["cooldowns"]
    assert "cloak" in full_a["cooldowns"]
    assert sim_a.snapshot() == sim_b.snapshot()
    assert full_a == sim_b.full_state()
    assert full_state_hash(sim_a) == full_state_hash(sim_b)
