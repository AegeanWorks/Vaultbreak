"""Unit tests for VaultBreak deterministic level layout and simulation."""

from __future__ import annotations

from keystone.character import CharacterBody
from keystone.input import ActionState
from keystone.math3d import Vec3
from keystone.pathfinding import find_path
from keystone.replay import FIXED_STEP
from keystone.testing import STATE_SECTIONS, full_state_hash

from vaultbreak.level import build_vault_level
from vaultbreak.sim import PLAYER_HALF, VaultSim


def test_level_reachability_and_gate_isolation() -> None:
    level = build_vault_level()
    assert not level.nav_grid_locked.is_open(level.gate_cell)
    assert level.nav_grid_open.is_open(level.gate_cell)

    assert find_path(level.nav_grid_locked, level.player_spawn, level.switch_cell).found
    assert find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[0]).found
    assert find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[1]).found
    assert not find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[2]).found
    assert find_path(level.nav_grid_open, level.player_spawn, level.relic_cells[2]).found

    for route in level.patrol_routes:
        for cell in route:
            assert level.nav_grid_locked.is_open(cell)


def test_player_grounding_wall_collision_step_up_and_jump() -> None:
    sim = VaultSim(seed=7)
    sim.step(FIXED_STEP, ActionState())
    assert sim.player.on_ground
    assert abs(sim.player.position.y - PLAYER_HALF.y) < 1e-3

    # Walking south against perimeter wall must keep player inside corridor.
    for _ in range(45):
        sim.step(FIXED_STEP, ActionState(forward=-1.0))
    assert sim.player.position.z <= 22.0 - PLAYER_HALF.z + 0.05

    # Stepping onto the raised dais exercises CharacterController.step_height.
    dais_entry = sim.level.world_center((6, 8), PLAYER_HALF.y + sim.controller.skin)
    sim.player = CharacterBody(position=dais_entry, half_extents=PLAYER_HALF, on_ground=True)
    sim.player_yaw = 1.5707963267948966  # +X east toward dais at (7, 8)
    for _ in range(30):
        sim.step(FIXED_STEP, ActionState(forward=1.0))
    assert sim.player.on_ground
    assert sim.player.position.y > PLAYER_HALF.y + 0.2

    # Jumping lifts the player off the ground.
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"jump"})))
    assert not sim.player.on_ground
    assert sim.player.velocity.y > 0.0


def test_triggers_relics_alarm_and_extraction_win() -> None:
    sim = VaultSim(seed=11)

    # Stepping onto extraction before collecting all 3 relics does not win.
    ext_pos = sim.level.world_center(
        sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
    )
    sim.player = CharacterBody(position=ext_pos, half_extents=PLAYER_HALF, on_ground=True)
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "active"
    assert "extraction_zone" in sim.triggers.active

    # Triggering alarm pad alerts nearest sentinel.
    alarm_pos = sim.level.world_center(
        sim.level.alarm_cell, PLAYER_HALF.y + sim.controller.skin
    )
    sim.player = CharacterBody(position=alarm_pos, half_extents=PLAYER_HALF, on_ground=True)
    sim.step(FIXED_STEP, ActionState())
    assert "alarm_triggered" in sim.events
    assert any(s.state in ("alert", "chase") for s in sim.sentinels)

    # Collecting all 3 relics via trigger volumes enables extraction victory.
    for idx, cell in enumerate(sim.level.relic_cells):
        pos = sim.level.world_center(cell, PLAYER_HALF.y + sim.controller.skin)
        sim.player = CharacterBody(position=pos, half_extents=PLAYER_HALF, on_ground=True)
        sim.step(FIXED_STEP, ActionState())
        assert sim.relics[idx]

    assert sim.relics_collected == 3
    sim.player = CharacterBody(position=ext_pos, half_extents=PLAYER_HALF, on_ground=True)
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "escaped"
    assert "escaped" in sim.events


def test_sentinel_patrol_decoy_and_los_occlusion() -> None:
    sim = VaultSim(seed=9)
    start_pos = sim.sentinels[0].position
    for _ in range(30):
        sim.step(FIXED_STEP, ActionState())
    assert (sim.sentinels[0].position - start_pos).length() > 0.5

    # Player at spawn is occluded from sentinel 1 across the east pillars/walls.
    assert not sim._has_line_of_sight(
        Vec3(27.0, 1.35, 11.0),
        Vec3(5.0, 1.55, 21.0),
        max_range=12.0,
    )

    # Deploying a decoy ping alerts the nearest sentinel.
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"distract"})))
    assert "decoy_deployed" in sim.events
    assert sim.decoy_position is not None
    assert any(s.state == "alert" for s in sim.sentinels)


def test_full_state_sections_and_replay_determinism() -> None:
    actions = [
        ActionState(forward=1.0),
        ActionState(forward=1.0, right=0.5),
        ActionState(forward=1.0, held=frozenset({"sprint"})),
        ActionState(pressed=frozenset({"distract"})),
        ActionState(look_yaw=0.2, forward=1.0),
    ]
    sim_a = VaultSim(seed=42)
    sim_b = VaultSim(seed=42)
    for idx in range(90):
        act = actions[idx % len(actions)]
        sim_a.step(FIXED_STEP, act)
        sim_b.step(FIXED_STEP, act)

    full_a = sim_a.full_state()
    assert tuple(full_a.keys()) == STATE_SECTIONS
    assert sim_a.snapshot() == sim_b.snapshot()
    assert full_a == sim_b.full_state()
    assert full_state_hash(sim_a) == full_state_hash(sim_b)
