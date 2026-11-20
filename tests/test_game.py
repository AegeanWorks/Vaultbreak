"""Tests for VaultBreak v3 GameModule contract, input bindings, picking, HUD, gadgets, and bot."""

from __future__ import annotations

from keystone.character import CharacterBody
from keystone.gpu.context import key_names
from keystone.input import ActionState, InputMap
from keystone.math3d import Vec3
from keystone.plugin import GameModule, describe_game
from keystone.replay import FIXED_STEP
from keystone.testing import assert_deterministic, assert_full_state_deterministic
from keystone.ui import Canvas, HudState

from vaultbreak.bot import HeistBot
from vaultbreak.game import VaultBreakGame
from vaultbreak.sim import PLAYER_HALF, VaultSim


def test_gamemodule_contract_and_describe() -> None:
    game = VaultBreakGame()
    assert isinstance(game, GameModule)
    info = describe_game(game)
    assert info["game"] == "vaultbreak"
    assert info["capabilities"]["input_bind_hook"] is True
    assert info["capabilities"]["camera_rig"] is True
    assert info["capabilities"]["nav_agent"] is True


def test_bind_input_has_no_unbound_or_unknown_keys() -> None:
    game = VaultBreakGame()
    mapping = InputMap()
    game.bind_input(mapping)
    declared = game.actions()["buttons"]
    assert {"crouch", "scan", "cloak", "next_floor", "emp", "tactical_cam"} <= set(declared)
    assert mapping.unbound_buttons(declared) == []
    assert mapping.unknown_keys(key_names()) == []
    assert set(mapping.list_contexts()) >= {"gameplay", "tactical"}
    assert mapping.get_context() == "gameplay"


def test_determinism_and_full_state() -> None:
    script = [
        ActionState(forward=1.0),
        ActionState(forward=1.0, right=0.5, held=frozenset({"sprint"})),
        ActionState(look_yaw=0.25, pressed=frozenset({"distract"})),
        ActionState(pressed=frozenset({"crouch"})),
        ActionState(pressed=frozenset({"scan"})),
        ActionState(pressed=frozenset({"cloak"})),
        ActionState(pressed=frozenset({"emp"})),
        ActionState(pressed=frozenset({"jump"})),
        ActionState(forward=1.0, look_pitch=-0.1),
    ] * 2

    def factory() -> VaultBreakGame:
        return VaultBreakGame(seed=42, skip_intro=True, persist=False)

    assert_deterministic(factory, script, frames=len(script))
    assert_full_state_deterministic(factory, script, frames=len(script))


def test_raycast_crosshair_flips_switch() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    sim = game.sim

    # Place player 2.6m south in open cell (13, 9) (beyond 2.4m proximity fallback, within 3.8m ray).
    switch_pos = sim.level.world_center(sim.level.switch_cell, PLAYER_HALF.y + sim.controller.skin)
    aim_pos = Vec3(switch_pos.x, switch_pos.y, switch_pos.z + 2.6)
    sim.player = CharacterBody(position=aim_pos, half_extents=PLAYER_HALF, on_ground=True)
    sim.player_yaw = 0.0  # Look -Z north directly at switch_cell (13, 8)
    sim.player_pitch = -0.25

    game.update(FIXED_STEP, ActionState())
    assert game.last_crosshair_hit is not None
    assert game.last_crosshair_hit.node_name in ("security_switch", "switch_indicator")
    assert game._crosshair_label() == "(F) FLIP SECURITY SWITCH"
    assert not sim.gate_open

    game.update(FIXED_STEP, ActionState(pressed=frozenset({"interact"})))
    assert sim.gate_open


def test_pulse_scanner_cloak_and_in_place_floor_cycling() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    scene_before = game.build_scene()

    game.update(FIXED_STEP, ActionState(pressed=frozenset({"scan"})))
    assert game.sim.scan_timer > 0.0
    assert len(game.last_scan_overlaps) > 0
    label = game._scan_summary_label()
    assert label is not None and label.startswith("SCANNER:")

    game.update(FIXED_STEP, ActionState(pressed=frozenset({"cloak"})))
    assert game.sim.cloak_timer > 0.0
    assert game._scanner_tip_node is not None
    assert game._scanner_tip_node.material == game._mat_tip_cloaked

    for expected_floor in (2, 3, 4, 1):
        game.update(FIXED_STEP, ActionState(pressed=frozenset({"next_floor"})))
        assert game.sim.floor == expected_floor
        # Mutates Scene in-place so live Engine never renders a stale scene reference.
        assert game.scene is scene_before

    game.reset()
    assert game.scene is scene_before


def test_terminal_hack_emp_smoke_and_tactical_cam() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    scene = game.build_scene()
    lvl_node = scene.find_by_id("vault_level")
    assert lvl_node is not None
    mesh_before = lvl_node.mesh

    tp = game.sim.level.world_center(
        game.sim.level.terminal_cell, PLAYER_HALF.y + game.sim.controller.skin
    )
    game.sim.player = CharacterBody(
        position=Vec3(tp.x, tp.y, tp.z + 2.5),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    game.sim.player_yaw = 0.0
    game.sim.player_pitch = -0.15

    game.update(FIXED_STEP, ActionState())
    assert game._crosshair_label() == "(F) HACK TERMINAL"
    game.update(FIXED_STEP, ActionState(pressed=frozenset({"interact"})))
    assert game.sim.terminal_hacked is True
    assert game.sim.level.secret_opened is True
    assert lvl_node.mesh is not mesh_before

    game.update(FIXED_STEP, ActionState(pressed=frozenset({"crouch", "emp"})))
    assert game.sim.crouching is True
    for _ in range(35):
        game.update(FIXED_STEP, ActionState())
    assert game.sim.smoke_cloud is not None
    assert all(node.visible for node in game._smoke_nodes)

    game.update(FIXED_STEP, ActionState(pressed=frozenset({"tactical_cam"})))
    assert game.tactical_cam is True
    assert game.camera_rig is not None and game.camera_rig.root.visible is False
    assert scene.camera.position.y > 15.0


def test_intro_camera_path_and_skip() -> None:
    game = VaultBreakGame(seed=42, skip_intro=False, persist=False)
    scene = game.build_scene()
    assert game.intro_active
    start_pos = scene.camera.position

    for _ in range(15):
        game.update(FIXED_STEP, ActionState())
    assert game.intro_active
    assert (scene.camera.position - start_pos).length() > 0.1

    game.update(FIXED_STEP, ActionState(pressed=frozenset({"skip_intro"})))
    assert not game.intro_active
    assert (scene.camera.position - game.sim.eye_position()).length() < 0.2


def test_ui_actions_and_hud_drawing() -> None:
    game = VaultBreakGame(seed=42, skip_intro=False, persist=False)
    game.build_scene()
    items = {item.action: item for item in game.ui_actions()}
    assert {
        "restart_heist",
        "next_floor",
        "cycle_difficulty",
        "toggle_tactical_cam",
        "skip_intro_flyover",
        "toggle_minimap",
        "toggle_music",
    } <= set(items)

    canvas = Canvas(960, 540)
    hud = HudState(
        game=game.name,
        status=game.status(),
        fps=60.0,
        frame=1,
        elapsed=0.016,
        width=960,
        height=540,
    )
    game.draw_ui(canvas, hud)
    assert len(canvas.vertices()) > 0

    assert game.show_minimap is True
    items["toggle_minimap"].handler()
    assert game.show_minimap is False

    assert game.audio.music_enabled is True
    items["toggle_music"].handler()
    assert game.audio.music_enabled is False

    items["toggle_tactical_cam"].handler()
    assert game.tactical_cam is True

    assert game.difficulty == "standard"
    items["cycle_difficulty"].handler()
    assert game.difficulty == "phantom"
    assert game.sim.difficulty == "phantom"

    assert game.sim.floor == 1
    items["next_floor"].handler()
    assert game.sim.floor == 2

    items["skip_intro_flyover"].handler()
    assert game.intro_active is False

    game.sim.outcome = "escaped"
    end_canvas = Canvas(960, 540)
    game.draw_ui(end_canvas, hud)
    assert len(end_canvas.vertices()) > 0

    items["restart_heist"].handler()
    assert game.sim.outcome == "active"
    assert game.sim.score == 0


def test_heist_bot_escapes_and_game_drives() -> None:
    sim = VaultSim(seed=42)
    bot = HeistBot()
    for _ in range(2400):
        if sim.outcome != "active":
            break
        sim.step(FIXED_STEP, bot.next_action(sim))
    assert sim.outcome == "escaped"
    assert sim.relics_collected == 3
    assert sim.gate_open

    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    game_bot = HeistBot()
    for _ in range(30):
        game.update(FIXED_STEP, game_bot.next_action(game.sim))
    assert game.sim.distance_moved > 2.0
