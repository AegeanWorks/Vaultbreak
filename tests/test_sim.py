"""Unit tests for VaultBreak 5-floor levels, stealth mechanics, gadgets, and determinism."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest
from keystone.character import CharacterBody
from keystone.errors import KeystoneError
from keystone.input import ActionState
from keystone.math3d import Vec3
from keystone.pathfinding import find_path
from keystone.replay import FIXED_STEP
from keystone.testing import STATE_SECTIONS, full_state_hash

from vaultbreak.bot import HeistBot
from vaultbreak.level import build_vault_level, is_laser_active, platform_pose_and_velocity
from vaultbreak.sim import CHASE_SPEED, PATROL_SPEED, PLAYER_HALF, SmokeCloudState, VaultSim


def test_all_five_floors_reachability_and_validation() -> None:
    palettes = set()
    for floor in (1, 2, 3, 4, 5):
        level = build_vault_level(floor)
        palettes.add((level.palette.background, level.palette.sky, level.palette.accent_color))
        assert level.par_time > 0.0
        assert not level.nav_grid_locked.is_open(level.gate_cell)
        assert level.nav_grid_open.is_open(level.gate_cell)
        assert find_path(level.nav_grid_locked, level.player_spawn, level.switch_cell).found
        assert find_path(level.nav_grid_locked, level.player_spawn, level.terminal_cell).found
        assert find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[0]).found
        assert find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[1]).found
        assert not find_path(level.nav_grid_locked, level.player_spawn, level.relic_cells[2]).found
        assert find_path(level.nav_grid_open, level.player_spawn, level.relic_cells[2]).found
        assert not level.nav_grid_locked.is_open(level.secret_wall_cell)
        breached = level.with_secret_opened()
        assert breached.secret_opened is True
        assert breached.palette == level.palette
        assert breached.par_time == level.par_time
        assert breached.nav_grid_locked.is_open(level.secret_wall_cell)
        assert find_path(breached.nav_grid_locked, level.player_spawn, level.relic_cells[2]).found
        for gold_cell in level.gold_cells:
            assert level.nav_grid_locked.is_open(gold_cell)
        for laser in level.lasers:
            assert level.nav_grid_locked.is_open(laser.cell)
        for route in level.patrol_routes:
            for cell in route:
                assert level.nav_grid_locked.is_open(cell)

    assert len(palettes) == 5

    with pytest.raises(KeystoneError):
        build_vault_level(99)
    with pytest.raises(KeystoneError):
        VaultSim(difficulty="impossible")


def test_build_vault_level_rejects_empty_patrol_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty patrol route must fail before the sim crashes on it."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import _FLOOR_SPECS

    spec = _FLOOR_SPECS[1]
    bad = dc_replace(spec, patrol_routes=((),) + spec.patrol_routes[1:])
    monkeypatch.setitem(_FLOOR_SPECS, 99, bad)
    with pytest.raises(KeystoneError):
        build_vault_level(99)


def test_full_state_hash_includes_camera_suspicion() -> None:
    """Camera suspicion drives alerts and ghost denial, so it must be hashed."""
    base = VaultSim(seed=5)
    watched = VaultSim(seed=5)
    watched.cameras[0].suspicion = 0.9
    assert full_state_hash(base) != full_state_hash(watched)


def test_build_vault_level_rejects_invalid_laser_axis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A laser axis other than x/z silently builds the wrong beam."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import _FLOOR_SPECS

    spec = _FLOOR_SPECS[1]
    cell = spec.laser_specs[0][0]
    bad = dc_replace(spec, laser_specs=((cell, "y", 2.2, 2.0, 0.0),))
    monkeypatch.setitem(_FLOOR_SPECS, 99, bad)
    with pytest.raises(KeystoneError):
        build_vault_level(99)


def test_build_vault_level_rejects_dead_camera(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A camera with no sight range can never detect anything."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import _FLOOR_SPECS

    spec = _FLOOR_SPECS[1]
    bad = dc_replace(spec, cameras=(dc_replace(spec.cameras[0], sight_range=0.0),))
    monkeypatch.setitem(_FLOOR_SPECS, 99, bad)
    with pytest.raises(KeystoneError):
        build_vault_level(99)


def test_build_vault_level_rejects_platform_endpoint_in_wall(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A platform embedded in a wall makes the shuttle crossing impassable."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import _FLOOR_SPECS

    spec = _FLOOR_SPECS[1]
    platform = dc_replace(spec.platform, start=Vec3(1.0, 0.12, 1.0))
    monkeypatch.setitem(_FLOOR_SPECS, 99, dc_replace(spec, platform=platform))
    with pytest.raises(KeystoneError):
        build_vault_level(99)


def test_build_vault_level_rejects_non_finite_camera_yaw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A NaN base_yaw makes a camera inert with NaN geometry."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import _FLOOR_SPECS

    spec = _FLOOR_SPECS[1]
    cams = list(spec.cameras)
    cams[0] = dc_replace(cams[0], base_yaw=float("nan"))
    monkeypatch.setitem(_FLOOR_SPECS, 99, dc_replace(spec, cameras=tuple(cams)))
    with pytest.raises(KeystoneError):
        build_vault_level(99)


def test_build_vault_level_rejects_non_finite_laser_timing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NaN/Inf laser durations make a hazard vanish or lock forever."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import _FLOOR_SPECS

    spec = _FLOOR_SPECS[1]
    cell = spec.laser_specs[0][0]
    for bad in (float("nan"), float("inf")):
        bad_spec = dc_replace(spec, laser_specs=((cell, "x", bad, 2.0, 0.0),))
        monkeypatch.setitem(_FLOOR_SPECS, 99, bad_spec)
        with pytest.raises(KeystoneError):
            build_vault_level(99)


def test_build_vault_level_rejects_invalid_numeric_specs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NaN par time and bad platform periods must fail at build time."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import _FLOOR_SPECS

    spec = _FLOOR_SPECS[1]
    bad_par = dc_replace(spec, par_time=float("nan"))
    monkeypatch.setitem(_FLOOR_SPECS, 99, bad_par)
    with pytest.raises(KeystoneError):
        build_vault_level(99)
    for period in (0.0, -1.0, float("nan")):
        platform = dc_replace(spec.platform, period=period)
        monkeypatch.setitem(_FLOOR_SPECS, 99, dc_replace(spec, platform=platform))
        with pytest.raises(KeystoneError):
            build_vault_level(99)


def test_build_vault_level_rejects_invalid_spec_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Out-of-range cameras/platforms and nonpositive timing must be rejected."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import (
        MovingPlatformSpec,
        SecurityCameraSpec,
        _FLOOR_SPECS,
    )

    spec = _FLOOR_SPECS[1]
    laser_cell = spec.laser_specs[0][0]
    cases = {
        "camera": dc_replace(
            spec, cameras=(SecurityCameraSpec("cam_bad", (99, 99), 0.0),)
        ),
        "platform": dc_replace(
            spec,
            platform=MovingPlatformSpec("bad", Vec3(999.0, 0.0, 0.0), Vec3(1000.0, 0.0, 0.0)),
        ),
        "par": dc_replace(spec, par_time=0.0),
        "laser": dc_replace(
            spec, laser_specs=((laser_cell, "x", -1.0, 2.0, 0.0),)
        ),
    }
    for label, bad in cases.items():
        monkeypatch.setitem(_FLOOR_SPECS, 99, bad)
        with pytest.raises(KeystoneError):
            build_vault_level(99)


def test_build_vault_level_rejects_malformed_layouts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Authoring typos must fail loudly instead of silently moving objectives."""
    from dataclasses import replace as dc_replace

    from vaultbreak.level import _FLOOR_SPECS

    spec = _FLOOR_SPECS[1]
    open_cell = next(
        (x, y)
        for y, row in enumerate(spec.layout)
        for x, ch in enumerate(row)
        if ch == "."
    )
    spawn = spec.layout[10].index("P")

    def rows_with(ch: str) -> tuple[str, ...]:
        rows = list(spec.layout)
        row = list(rows[open_cell[1]])
        row[open_cell[0]] = ch
        rows[open_cell[1]] = "".join(row)
        return tuple(rows)

    cases = {
        "unknown token": dc_replace(spec, layout=rows_with("X")),
        "duplicate spawn": dc_replace(spec, layout=rows_with("P")),
        "terminal in wall": dc_replace(spec, terminal_cell=(0, 0)),
    }
    assert spawn >= 0
    for label, bad_spec in cases.items():
        monkeypatch.setitem(_FLOOR_SPECS, 99, bad_spec)
        with pytest.raises(KeystoneError):
            build_vault_level(99)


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


def test_crouch_stealth_and_moving_platform_carry() -> None:
    sim = VaultSim(seed=19)
    stand_eye = sim.eye_position().y
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"crouch"})))
    assert sim.crouching is True
    assert sim.eye_position().y < stand_eye - 0.4

    # Place player standing on the moving shuttle platform and verify horizontal carry.
    plat_pos, _ = platform_pose_and_velocity(sim.level.platform, sim.time)
    plat_top = plat_pos.y + sim.level.platform.half_extents.y
    sim.player = CharacterBody(
        position=Vec3(plat_pos.x, plat_top + PLAYER_HALF.y + sim.controller.skin, plat_pos.z),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    start_x = sim.player.position.x
    for _ in range(25):
        sim.step(FIXED_STEP, ActionState())
    assert sim.on_platform is True
    assert sim.player.position.x > start_x + 0.15


def test_emp_sphere_bounce_smoke_occlusion_and_terminal_hack() -> None:
    sim = VaultSim(seed=42)
    sentinel = sim.sentinels[0]
    sentinel.yaw = -math.pi * 0.5
    s_pos = sentinel.position

    # Place player in front of sentinel along open corridor and launch EMP.
    sim.player = CharacterBody(
        position=Vec3(s_pos.x - 3.6, PLAYER_HALF.y + sim.controller.skin, s_pos.z),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    sim.player_yaw = math.pi * 0.5  # Look +X toward sentinel
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"emp"})))
    assert "emp_launched" in sim.events
    assert sim.emp_orb is not None

    detonated = False
    for _ in range(45):
        sim.step(FIXED_STEP, ActionState())
        if "emp_detonated" in sim.events:
            detonated = True
            break
    assert detonated is True
    assert sim.smoke_cloud is not None
    assert sentinel.stun_timer > 0.0

    # Smoke ray_sphere blocks sentinel line-of-sight when positioned between sentinel & target.
    sim.smoke_cloud.center = Vec3(s_pos.x - 1.8, 1.1, s_pos.z)
    sim.smoke_cloud.radius = 1.6
    assert (
        sim._has_line_of_sight(
            Vec3(s_pos.x, 1.35, s_pos.z),
            Vec3(s_pos.x - 4.0, 1.35, s_pos.z),
            max_range=8.0,
        )
        is False
    )

    # Hack Security Terminal -> breaches secret wall & disables all cameras.
    term_pos = sim.level.world_center(sim.level.terminal_cell, PLAYER_HALF.y + sim.controller.skin)
    sim.player = CharacterBody(position=term_pos, half_extents=PLAYER_HALF, on_ground=True)
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"interact"})))
    assert "terminal_hacked" in sim.events
    assert sim.terminal_hacked is True
    assert sim.level.secret_opened is True
    assert all(cam.disabled_timer > 0.0 for cam in sim.cameras)


def test_sweeping_security_camera_detects_player() -> None:
    sim = VaultSim(seed=42, floor=1, difficulty="standard")
    cam = sim.cameras[0]
    cam.spec = cam.spec.__class__(
        name=cam.spec.name,
        cell=cam.spec.cell,
        base_yaw=math.pi,
        sweep_rad=0.0,
        sweep_speed=0.0,
        sight_range=8.0,
    )
    cam_pos = sim.camera_world_position(cam)
    sim.player = CharacterBody(
        position=Vec3(cam_pos.x, PLAYER_HALF.y + sim.controller.skin, cam_pos.z + 3.0),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    alerted = False
    for _ in range(90):
        sim.step(FIXED_STEP, ActionState())
        if any(evt.startswith("camera_alert:") for evt in sim.events):
            alerted = True
            break
    assert alerted is True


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

    # Clean ghost escape yields S rank, ghost bonus, par bonus, and unseen claims.
    ghost_sim = VaultSim(seed=11)
    for idx in range(3):
        ghost_sim.collect_relic(idx)
    assert ghost_sim.unseen_claims == 3
    ext_pos = ghost_sim.level.world_center(
        ghost_sim.level.extraction_cell, PLAYER_HALF.y + ghost_sim.controller.skin
    )
    ghost_sim.player = CharacterBody(position=ext_pos, half_extents=PLAYER_HALF, on_ground=True)
    ghost_sim.step(FIXED_STEP, ActionState())
    assert ghost_sim.outcome == "escaped"
    assert ghost_sim.ghost_bonus == 650
    assert ghost_sim.par_bonus == 250
    assert ghost_sim.rank == "S"


@pytest.mark.parametrize("floor", [1, 2, 3, 4, 5])
def test_heist_bot_escapes_all_five_floors(floor: int) -> None:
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


def test_continuous_camera_sighting_counted_once() -> None:
    """A camera that keeps watching is one sighting, not one per cooldown."""
    sim = VaultSim(seed=42, floor=1, difficulty="standard")
    cam = sim.cameras[0]
    cam.spec = cam.spec.__class__(
        name=cam.spec.name,
        cell=cam.spec.cell,
        base_yaw=math.pi,
        sweep_rad=0.0,
        sweep_speed=0.0,
        sight_range=8.0,
    )
    cam_pos = sim.camera_world_position(cam)
    sim.player = CharacterBody(
        position=Vec3(cam_pos.x, PLAYER_HALF.y + sim.controller.skin, cam_pos.z + 3.0),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    for sentinel in sim.sentinels:
        sentinel.stun_timer = 999.0
    alerts = 0
    for _ in range(720):
        sim.step(FIXED_STEP, ActionState())
        alerts += sum(1 for event in sim.events if event.startswith("camera_alert:"))
    assert alerts == 1
    assert sim.camera_sightings == 1


def test_stale_sighting_denies_unseen_claim_bonus() -> None:
    """A previously spotted player cannot claim silently."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=42)
    sim.camera_tracked = True
    assert sim.collect_relic(0)
    assert sim.unseen_claims == 0
    assert sim.score == 300

    sim2 = VaultSim(seed=42)
    sim2.times_spotted = 1
    assert sim2.collect_gold(0)
    assert sim2.unseen_claims == 0
    assert sim2.score == 100


def test_lure_must_not_cleanse_genuine_sighting_suspicion() -> None:
    """A decoy after a real spotting must not relabel it as noise-only."""
    sim = VaultSim(seed=42)
    guard = sim.sentinels[0]
    guard.suspicion = 0.6
    guard.alertness = 0.6
    guard.state = "alert"
    guard.alert_timer = 2.5
    guard.lure_suspicion = False
    assert not sim._claim_is_unseen()

    sim._lure_nearest_sentinel(sim.level.alarm_cell, duration=6.0)
    assert sim.witness_suspicion >= 0.5
    assert not sim._claim_is_unseen()
    before = sim.score
    sim.collect_relic(0)
    assert sim.unseen_claims == 0
    assert sim.score - before == 300


def test_distinct_camera_sightings_within_cooldown_are_counted() -> None:
    """Two full acquisitions with a fade between them are two sightings."""
    sim = VaultSim(seed=42)
    cam = sim.cameras[0]
    origin = sim.camera_world_position(cam)
    fwd_x, fwd_z = math.sin(cam.yaw), -math.cos(cam.yaw)
    near = Vec3(
        origin.x + fwd_x * 3.0,
        PLAYER_HALF.y + sim.controller.skin,
        origin.z + fwd_z * 3.0,
    )
    far = Vec3(
        origin.x + 60.0,
        PLAYER_HALF.y + sim.controller.skin,
        origin.z + 60.0,
    )

    def place(point: Vec3) -> None:
        sim.player = CharacterBody(
            position=point, half_extents=PLAYER_HALF, on_ground=True
        )

    place(near)
    for _ in range(150):
        sim.step(FIXED_STEP, ActionState())
        if cam.suspicion >= 1.0:
            break
    assert sim.camera_sightings == 1
    place(far)
    for _ in range(200):
        sim.step(FIXED_STEP, ActionState())
        if cam.suspicion <= 0.01:
            break
    place(near)
    for _ in range(150):
        sim.step(FIXED_STEP, ActionState())
        if cam.suspicion >= 1.0:
            break
    assert sim.camera_sightings == 2


def test_decoy_investigation_does_not_forfeit_ghost() -> None:
    """A decoy lures a guard by noise; no sensor saw the player."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=42)
    for idx in range(3):
        sim.collect_relic(idx)
    assert sim.unseen_claims == 3
    assert sim.deploy_decoy()
    assert sim.times_spotted == 0
    assert sim.camera_sightings == 0
    sim.player = dc_replace(
        sim.player,
        position=sim.level.world_center(
            sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
        ),
    )
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "escaped"
    assert sim.ghost_bonus == 650


def test_decoy_not_wasted_when_guard_cannot_reach_ping() -> None:
    """An unreachable ping must not consume the cooldown or emit cues."""
    from keystone.pathfinding import NavGrid

    sim = VaultSim(seed=42)
    for sentinel in sim.sentinels:
        cx, cy = sim.level.cell_from_world(sentinel.position)
        blocked = frozenset(
            (x, y)
            for y in range(sim.level.height)
            for x in range(sim.level.width)
            if abs(x - cx) <= 1 and abs(y - cy) <= 1 and (x, y) != (cx, cy)
        )
        sentinel.agent.grid = NavGrid(
            sim.level.width, sim.level.height, blocked
        )
    assert sim.deploy_decoy() is False
    assert sim.decoy_cooldown == 0.0
    assert "decoy_deployed" not in sim.events


def test_decoy_rejected_when_no_guard_can_be_lured() -> None:
    """A wasted decoy must not consume its cooldown or emit deployment cues."""
    sim = VaultSim(seed=42)
    for sentinel in sim.sentinels:
        sentinel.state = "chase"
    assert sim.deploy_decoy() is False
    assert sim.decoy_cooldown == 0.0
    assert "decoy_deployed" not in sim.events


def test_camera_suspicion_cancels_unseen_claim_bonus() -> None:
    """A camera tracking the player is an observation, even before guards react."""
    sim = VaultSim(seed=21, floor=5)
    assert sim.cameras
    sim.cameras[0].suspicion = 1.0
    # No sentinel has reacted yet, so alert_level alone cannot see the camera.
    assert sim.alert_level == 0.0
    assert sim.max_suspicion >= 1.0
    score_before = sim.score
    assert sim.collect_relic(0)
    assert sim.unseen_claims == 0
    assert sim.score == score_before + 300

    sim2 = VaultSim(seed=21, floor=5)
    sim2.cameras[0].suspicion = 1.0
    assert sim2.collect_gold(0)
    assert sim2.unseen_claims == 0
    assert sim2.score == 100


def test_sentinel_alert_is_not_a_camera_sighting() -> None:
    """A guard's alert must not be attributed as a camera sighting."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=42)
    sim.relics = [True, True, True]
    sim.player = dc_replace(
        sim.player,
        position=sim.level.world_center(
            sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
        ),
    )
    sim.sentinels[0].suspicion = 0.7
    sim.sentinels[0].alertness = 0.7
    sim.sentinels[0].state = "alert"
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "escaped"
    assert sim.times_spotted == 0
    assert sim.camera_sightings == 0


def test_camera_tracking_at_alert_level_denies_ghost_even_if_faded() -> None:
    """A camera tracking at 0.8 during a claim still denies the ghost award."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=42)
    sim.cameras[0].suspicion = 0.8
    sim.camera_tracked = True  # observed on an earlier simulation frame
    assert sim.collect_relic(0)
    assert sim.unseen_claims == 0
    sim.cameras[0].suspicion = 0.0
    for idx in (1, 2):
        sim.collect_relic(idx)
    sim.player = dc_replace(
        sim.player,
        position=sim.level.world_center(
            sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
        ),
    )
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "escaped"
    # Partial tracking denies ghost but is not a full sighting in the debrief.
    assert sim.camera_sightings == 0
    assert sim.ghost_bonus == 250


def test_decayed_camera_sighting_still_denies_ghost_bonus() -> None:
    """A real camera spot must deny ghost even after its suspicion fades."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=42)
    sim.camera_sightings = 1
    sim.cameras[0].suspicion = 0.0
    for idx in range(3):
        sim.relics[idx] = True
    sim.player = dc_replace(
        sim.player,
        position=sim.level.world_center(
            sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
        ),
    )
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "escaped"
    assert sim.max_suspicion < 0.5
    assert sim.ghost_bonus == 250


def test_camera_sighting_denies_ghost_bonus_and_s_rank() -> None:
    """A camera seeing the player is a sighting for the ghost award too."""
    sim = VaultSim(seed=11)
    for idx in range(3):
        sim.collect_relic(idx)
    sim.cameras[0].suspicion = 1.0
    ext_pos = sim.level.world_center(
        sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
    )
    sim.player = CharacterBody(position=ext_pos, half_extents=PLAYER_HALF, on_ground=True)
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "escaped"
    assert sim.times_spotted == 0
    assert sim.ghost_bonus == 250  # only the unhurt component survives
    assert sim.rank != "S"


@pytest.mark.parametrize(
    "floor,seed",
    [(4, 0), (4, 3), (4, 7), (4, 11), (5, 0), (5, 3), (5, 7), (5, 11)],
)
def test_heist_bot_escapes_phantom_hard_floors(floor: int, seed: int) -> None:
    """The scripted heist solver survives the hardest tier on late floors."""
    sim = VaultSim(seed=seed, floor=floor, difficulty="phantom")
    bot = HeistBot()
    for _ in range(3600):
        if sim.outcome != "active":
            break
        sim.step(FIXED_STEP, bot.next_action(sim))
    assert sim.outcome == "escaped", (
        f"floor {floor} seed {seed} -> {sim.outcome}, "
        f"relics={sim.relics_collected}, hits={sim.hits_taken}"
    )


def test_bot_evades_close_chasing_sentinel_without_cooldowns() -> None:
    """With no defensive tool ready, the bot must run away, not into contact."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=5, floor=5, difficulty="phantom")
    sentinel = sim.sentinels[0]
    sentinel.state = "chase"
    sim.cloak_cooldown = 5.0
    sim.emp_cooldown = 5.0
    sim.player = dc_replace(
        sim.player, position=sim.level.world_center(sim.level.player_spawn, 0.85)
    )
    sentinel.agent.body = dc_replace(
        sentinel.agent.body,
        position=sim.player.position + Vec3(-1.5, 0.0, 1.5),
    )
    action = HeistBot().next_action(sim)
    assert "sprint" in action.held
    # Threat is behind-left; the escape heading is front-right (+yaw).
    assert action.look_yaw > 0.0


@pytest.mark.xfail(
    reason="known solver gap: evasion suppression can walk into a guard on these phantom seeds",
    strict=True,
)
@pytest.mark.parametrize("seed,floor", [(42, 2)])
def test_heist_bot_escapes_phantom_residual_cases(seed: int, floor: int) -> None:
    """Evasion suppression must not walk the bot into a nearby guard."""
    from vaultbreak.bot import run_heist_bot_sim

    sim = run_heist_bot_sim(
        seed=seed, floor=floor, difficulty="phantom", max_frames=3600
    )
    assert sim.outcome == "escaped", (sim.outcome, sim.hits_taken)


def test_heist_bot_does_not_wedge_in_a_wall_corner() -> None:
    """Evasion must not freeze the bot against a wall while a guard hovers."""
    from vaultbreak.bot import run_heist_bot_sim

    sim = run_heist_bot_sim(seed=24, floor=4, max_frames=2400)
    assert sim.outcome == "escaped", (
        f"outcome={sim.outcome}, relics={sim.relics_collected}, "
        f"pos={sim.player.position}"
    )


def test_heist_bot_reacts_to_active_laser_underfoot() -> None:
    """A cycling beam that switches on under the bot must trigger a response."""
    sim = VaultSim(seed=11, floor=1)
    laser = sim.level.lasers[0]
    while not is_laser_active(laser, sim.time):
        sim.step(FIXED_STEP, ActionState())
    sim.player = CharacterBody(
        position=sim.level.world_center(
            laser.cell, PLAYER_HALF.y + sim.controller.skin
        ),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    action = HeistBot().next_action(sim)
    assert "cloak" in action.pressed
    assert action.forward > 0.0


def test_par_time_and_unseen_stealth_scoring() -> None:
    slow_sim = VaultSim(seed=15, floor=5)
    assert len(slow_sim.cameras) == 3
    slow_sim.time = slow_sim.level.par_time + 5.0
    for sentinel in slow_sim.sentinels:
        sentinel.alertness = 1.0  # spotted/alert cancels unseen bonus
    slow_sim.collect_relic(0)
    assert slow_sim.unseen_claims == 0
    for idx in (1, 2):
        slow_sim.collect_relic(idx)
    ext_pos = slow_sim.level.world_center(
        slow_sim.level.extraction_cell, PLAYER_HALF.y + slow_sim.controller.skin
    )
    slow_sim.player = CharacterBody(position=ext_pos, half_extents=PLAYER_HALF, on_ground=True)
    slow_sim.step(FIXED_STEP, ActionState())
    assert slow_sim.outcome == "escaped"
    assert slow_sim.par_bonus == 0
    snap = slow_sim.snapshot()
    assert snap["par_time"] == slow_sim.level.par_time
    assert snap["par_bonus"] == 0
    assert snap["unseen_claims"] == 0


def test_zero_dt_step_clears_stale_events() -> None:
    """Direct zero-dt steps must not leave events for the next consumer."""
    sim = VaultSim(seed=1)
    sim.events.append("gate_opened")
    sim.step(0.0, ActionState())
    assert sim.events == []


def test_cloak_pressed_on_laser_entry_prevents_damage() -> None:
    """Cloak activated this frame protects against a laser stepped into."""
    sim = VaultSim(seed=11)
    laser = sim.level.lasers[0]
    while not is_laser_active(laser, sim.time):
        sim.step(FIXED_STEP, ActionState())
    pos = sim.level.world_center(
        laser.cell, PLAYER_HALF.y + sim.controller.skin
    )
    sim.player = CharacterBody(
        position=pos, half_extents=PLAYER_HALF, on_ground=True
    )
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"cloak"})))
    assert sim.integrity == sim.max_integrity
    assert "laser_hit" not in sim.events


def test_flip_switch_in_laser_no_damage_same_frame() -> None:
    """Opening the gate powers down lasers before they can hit this frame."""
    from keystone.input import ActionState

    sim = VaultSim(seed=42, floor=5)
    laser = sim.level.lasers[1]
    while not is_laser_active(laser, sim.time):
        sim.step(FIXED_STEP, ActionState())
    sim.player = CharacterBody(
        position=Vec3(27.75, PLAYER_HALF.y + sim.controller.skin, 9.4),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    sim.step(FIXED_STEP, ActionState(pressed=frozenset({"interact"})))
    assert sim.gate_open
    assert "laser_hit" not in sim.events
    assert sim.integrity == sim.max_integrity


def test_faded_sentinel_alert_denies_unseen_claims() -> None:
    """A sentinel that saw us at alert level still denies unseen credit."""
    sim = VaultSim(seed=42)
    sentinel = sim.sentinels[0]
    sentinel.suspicion = 1.2
    sentinel.alertness = 1.2
    sentinel.state = "alert"
    sentinel.alert_timer = 2.5
    sentinel.lure_suspicion = False
    for _ in range(200):
        sim.step(FIXED_STEP, ActionState())
    assert not sim._claim_is_unseen()
    before = sim.score
    sim.collect_relic(0)
    assert sim.unseen_claims == 0
    assert sim.score - before == 300


def test_full_state_hash_includes_player_yaw() -> None:
    """Yaw drives movement/decoy/EMP, so it belongs in the replay proof."""
    base = VaultSim(seed=5)
    turned = VaultSim(seed=5)
    turned.player_yaw = 1.0
    assert full_state_hash(base) != full_state_hash(turned)


def test_step_ignores_non_finite_dt() -> None:
    """A malformed clock must be a no-op, not a crash or NaN leak."""
    import json

    sim = VaultSim(seed=7)
    before = sim.snapshot()
    for bad in (float("nan"), float("inf"), float("-inf")):
        sim.step(bad, ActionState())
    after = sim.snapshot()
    assert after["time"] == before["time"]
    assert after["player_pos"] == before["player_pos"]
    json.dumps(after, allow_nan=False)


def test_full_state_hash_includes_gold_mask() -> None:
    """Which gold caches were collected must be part of the replay proof."""
    a = VaultSim(seed=5)
    b = VaultSim(seed=5)
    a.gold[0] = True
    b.gold[1] = True
    assert a.snapshot() == b.snapshot()
    assert full_state_hash(a) != full_state_hash(b)


def test_bot_reacts_to_camera_only_detection() -> None:
    """The solver must counter a camera sighting, not just sentinel alert."""
    sim = VaultSim(seed=42, floor=1)
    sim.cameras[0].suspicion = 1.0
    assert sim.alert_level == 0.0
    action = HeistBot().next_action(sim)
    assert "cloak" in action.pressed


def test_full_state_hash_includes_scoring_flags() -> None:
    """Flags that drive unseen/ghost scoring must be hashed."""
    base = VaultSim(seed=5)

    tracked = VaultSim(seed=5)
    tracked.camera_tracked = True
    assert full_state_hash(base) != full_state_hash(tracked)

    lured = VaultSim(seed=5)
    lured.sentinels[0].lure_suspicion = True
    assert full_state_hash(base) != full_state_hash(lured)


def test_camera_relure_cooldown_not_burned_with_no_respondent() -> None:
    """A camera acquisition with all guards stunned must not burn re-lure."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=42, floor=1)
    cam = sim.cameras[0]
    cam.spec = cam.spec.__class__(
        name=cam.spec.name,
        cell=cam.spec.cell,
        base_yaw=math.pi,
        sweep_rad=0.0,
        sweep_speed=0.0,
        sight_range=8.0,
    )
    for sentinel in sim.sentinels:
        sentinel.stun_timer = 999.0
    cam_pos = sim.camera_world_position(cam)
    sim.player = dc_replace(
        sim.player,
        position=Vec3(
            cam_pos.x, PLAYER_HALF.y + sim.controller.skin, cam_pos.z + 3.0
        ),
        on_ground=True,
    )
    for _ in range(150):
        sim.step(FIXED_STEP, ActionState())
        if sim.camera_sightings >= 1:
            break
    assert sim.camera_sightings == 1
    assert cam.alert_cooldown == 0.0


def test_unseen_escape_predicate_matches_claims() -> None:
    """An alerted-but-not-suspicious guard must still deny ghost/S."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=42)
    sim.relics = [True, True, True]
    guard = sim.sentinels[0]
    guard.alertness = 1.0
    guard.suspicion = 0.0
    guard.lure_suspicion = False
    sim.player = dc_replace(
        sim.player,
        position=sim.level.world_center(
            sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
        ),
    )
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "escaped"
    assert sim.ghost_bonus < 400
    assert sim.rank != "S"


def test_snapshot_exports_camera_sightings_for_debrief() -> None:
    """External consumers must see the camera sighting count the HUD shows."""
    sim = VaultSim(seed=42)
    sim.camera_sightings = 2
    assert sim.snapshot()["camera_sightings"] == 2


def test_alarm_pad_no_guard_does_not_fire() -> None:
    """A pad with no respondent must not burn cooldown or claim an alarm."""
    sim = VaultSim(seed=42, floor=1)
    for sentinel in sim.sentinels:
        sentinel.stun_timer = 5.0
    pos = sim.level.world_center(
        sim.level.alarm_cell, PLAYER_HALF.y + sim.controller.skin
    )
    sim.player = CharacterBody(
        position=pos, half_extents=PLAYER_HALF, on_ground=True
    )
    sim.step(FIXED_STEP, ActionState())
    assert "alarm_triggered" not in sim.events
    assert sim.alarm_cooldown == 0.0


def test_spotted_and_hurt_run_is_not_rank_s() -> None:
    """A compromised run must not earn the stealth-top S rank via score."""
    from dataclasses import replace as dc_replace

    sim = VaultSim(seed=42)
    sim.relics = [True, True, True]
    sim.times_spotted = 1
    sim.hits_taken = 2
    sim.score = 2600
    sim.player = dc_replace(
        sim.player,
        position=sim.level.world_center(
            sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
        ),
    )
    sim.step(FIXED_STEP, ActionState())
    assert sim.outcome == "escaped"
    assert sim.ghost_bonus == 0
    assert sim.rank != "S"


def test_smoke_does_not_muffle_sentinel_hearing() -> None:
    """Smoke occludes sight only; point-blank hearing must still work."""
    sim = VaultSim(seed=11)
    sentinel = sim.sentinels[0]
    fwd = Vec3(math.sin(sentinel.yaw), 0.0, -math.cos(sentinel.yaw))
    # Put the sentinel in front of the player, so the player is behind it
    # (outside the vision cone) yet well inside walking hearing range.
    sentinel.agent.body = replace(
        sentinel.agent.body, position=sim.player.position + fwd * 2.0
    )
    assert sim._sentinel_detects_player(sentinel, sprinting=False)[0] is True
    midpoint = (sentinel.position + sim.eye_position()) * 0.5
    sim.smoke_cloud = SmokeCloudState(center=midpoint, radius=0.4, timer=10.0)
    assert sim._sentinel_detects_player(sentinel, sprinting=False)[0] is True


def test_decoy_lures_next_sentinel_when_nearest_is_chasing() -> None:
    """A decoy must not be consumed for nothing when the nearest guard chases."""
    sim = VaultSim(seed=42)
    assert len(sim.sentinels) >= 2
    chasing, other = sim.sentinels[0], sim.sentinels[1]
    chasing.state = "chase"
    other.state = "patrol"
    cell = sim.level.cell_from_world(chasing.position)
    sim._lure_nearest_sentinel(cell, duration=5.0)
    assert chasing.state == "chase"
    assert other.state == "alert"


def test_emp_does_not_shorten_hack_camera_disable() -> None:
    """An EMP near an already-hacked camera must not wake it early."""
    sim = VaultSim(seed=42)
    sim.hack_terminal()
    sim._detonate_emp(sim.camera_world_position(sim.cameras[0]))
    assert sim.cameras[0].disabled_timer >= 14.0


def test_emp_stun_clears_stale_goal() -> None:
    """A stunned guard must resume patrol, not walk to the old player cell."""
    sim = VaultSim(seed=42)
    sentinel = sim.sentinels[0]
    assert sentinel.agent.set_goal(sim.level.switch_cell)
    sim._detonate_emp(
        Vec3(sentinel.position.x, sentinel.position.y, sentinel.position.z)
    )
    for _ in range(290):
        sim.step(FIXED_STEP, ActionState())
    assert sentinel.agent.goal == sentinel.patrol_route[sentinel.patrol_index]


def test_emp_stun_clears_chase_residue() -> None:
    """Stunning a chaser must reset its timer, speed and alert level."""
    sim = VaultSim(seed=7)
    sentinel = sim.sentinels[0]
    sentinel.state = "chase"
    sentinel.suspicion = 1.6
    sentinel.alertness = 1.6
    sentinel.alert_timer = 3.5
    sentinel.agent.speed = CHASE_SPEED
    sim._detonate_emp(Vec3(sentinel.position.x, sentinel.position.y, sentinel.position.z))
    assert sentinel.stun_timer > 0.0
    assert sentinel.state == "patrol"
    assert sentinel.alert_timer == 0.0
    assert sentinel.agent.speed == PATROL_SPEED * sim.difficulty_spec.sentinel_speed_scale
    assert sim.alert_level == 0.0


def test_full_state_hash_includes_camera_disabled_timer() -> None:
    """Public disabled flag hides very different remaining durations."""
    base = VaultSim(seed=5)
    hacked = VaultSim(seed=5)
    hacked.cameras[0].disabled_timer = 10.0
    assert full_state_hash(base) != full_state_hash(hacked)


def test_full_state_hash_includes_trigger_active_set() -> None:
    """An active trigger changes next-frame events, so it must be hashed."""
    a, b = VaultSim(seed=5), VaultSim(seed=5)
    b.triggers.active.add("alarm_pad")
    assert full_state_hash(a) != full_state_hash(b)


def test_full_state_hash_includes_remaining_hidden_state() -> None:
    """Alert cadence, replan cadence and aim pitch must all be hashed."""
    base = VaultSim(seed=5)

    cam = VaultSim(seed=5)
    cam.cameras[0].alert_cooldown = 5.0
    assert full_state_hash(base) != full_state_hash(cam)

    replan = VaultSim(seed=5)
    replan.sentinels[0].replan_timer = 0.2
    assert full_state_hash(base) != full_state_hash(replan)

    pitch = VaultSim(seed=5)
    pitch.player_pitch = 0.7
    assert full_state_hash(base) != full_state_hash(pitch)


def test_full_state_hash_includes_active_effects() -> None:
    """Replay proofs must cover effects that actually drive future frames."""
    from vaultbreak.sim import EmpOrbState

    base = VaultSim(seed=5)
    with_orb = VaultSim(seed=5)
    with_orb.emp_orb = EmpOrbState(
        position=Vec3(1.0, 1.0, 1.0), velocity=Vec3(), fuse=0.2
    )
    assert full_state_hash(base) != full_state_hash(with_orb)

    cloaked = VaultSim(seed=5)
    cloaked.cloak_timer = 2.0
    assert full_state_hash(base) != full_state_hash(cloaked)

    turned = VaultSim(seed=5)
    turned.sentinels[0].yaw = 1.0
    assert full_state_hash(base) != full_state_hash(turned)


def test_full_state_hash_includes_hidden_sentinel_state() -> None:
    """Replay hashes must change when hidden sensor state diverges."""
    sim_a = VaultSim(seed=5)
    sim_b = VaultSim(seed=5)
    sim_b.sentinels[0].suspicion = 1.0
    sim_b.sentinels[0].alert_timer = 2.0
    sim_b.sentinels[0].agent.speed = CHASE_SPEED
    assert full_state_hash(sim_a) != full_state_hash(sim_b)


def test_full_state_sections_and_replay_determinism() -> None:
    actions = [
        ActionState(forward=1.0),
        ActionState(forward=1.0, right=0.5, held=frozenset({"sprint"})),
        ActionState(pressed=frozenset({"crouch"})),
        ActionState(pressed=frozenset({"scan"})),
        ActionState(pressed=frozenset({"cloak"})),
        ActionState(pressed=frozenset({"emp"})),
        ActionState(pressed=frozenset({"distract"})),
        ActionState(look_yaw=0.2, forward=1.0),
    ]
    sim_a = VaultSim(seed=42, floor=4, difficulty="phantom")
    sim_b = VaultSim(seed=42, floor=4, difficulty="phantom")
    for idx in range(40):
        act = actions[idx % len(actions)]
        sim_a.step(FIXED_STEP, act)
        sim_b.step(FIXED_STEP, act)

    full_a = sim_a.full_state()
    assert tuple(full_a.keys()) == STATE_SECTIONS
    assert "scan" in full_a["cooldowns"]
    assert "cloak" in full_a["cooldowns"]
    assert "emp" in full_a["cooldowns"]
    assert sim_a.snapshot() == sim_b.snapshot()
    assert full_a == sim_b.full_state()
    assert full_state_hash(sim_a) == full_state_hash(sim_b)
