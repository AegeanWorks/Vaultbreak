"""Tests for VaultBreak v4 GameModule contract, input bindings, blend/cache, HUD, and bot."""

from __future__ import annotations

import math

import pytest
from keystone.character import CharacterBody
from keystone.gpu.context import key_names
from keystone.input import ActionState, InputMap
from keystone.math3d import Vec3
from keystone.plugin import GameModule, describe_game
from keystone.replay import FIXED_STEP
from keystone.testing import assert_deterministic, assert_full_state_deterministic
from keystone.ui import Canvas, HudState

from vaultbreak.bot import HeistBot
from vaultbreak.audio import VaultAudio
from vaultbreak.game import VaultBreakGame
from vaultbreak.sim import PLAYER_HALF, VaultSim
from vaultbreak.ui import _draw_minimap, _objective_text


def test_scan_summary_counts_entities_not_meshes() -> None:
    """One relic/sentinel is one entity, not three or four mesh nodes."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    center = game.sim.level.world_center(
        game.sim.level.relic_cells[0],
        PLAYER_HALF.y + game.sim.controller.skin,
    )
    game.sim.player = CharacterBody(
        position=Vec3(center.x, center.y, center.z + 2.0),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    game.sim.scan_cooldown = 0.0
    game.update(1 / 60, ActionState(pressed=frozenset({"scan"})))
    label = game._scan_summary_label()
    assert label is not None
    assert label.startswith("SCANNER: 1 RELIC")


def test_toggle_music_controls_soundtrack_voices() -> None:
    """The music toggle must actually gate soundtrack scheduling."""
    from vaultbreak.audio import VaultAudio

    from vaultbreak.music import build_soundtrack_clip

    audio = VaultAudio()
    audio.set_music_factories(build_soundtrack_clip, build_soundtrack_clip)
    sim = VaultSim(seed=1)
    audio.update_music(sim, 5.0)
    assert audio.mixer.voice_count() == 1
    audio.music_enabled = False
    audio.mixer.clear()
    audio.update_music(sim, 5.0)
    assert audio.mixer.voice_count() == 0


def test_sentinel_cone_scaled_to_difficulty_sight_range() -> None:
    """The drawn telegraph must cover the detection range of the chosen tier."""
    game = VaultBreakGame(seed=1, skip_intro=True, difficulty="phantom")
    game.build_scene()
    cone = game.scene.find_by_id("sentinel_0_cone")
    assert cone is not None
    assert cone.transform.scale.x >= 12.0 / 8.0


def test_sentinel_alert_is_not_reported_as_spotted() -> None:
    """A guard that noticed us but gave no chase is ALERT, not SPOTTED."""
    from vaultbreak.ui import _stealth_label

    sim = VaultSim(seed=42)
    sentinel = sim.sentinels[0]
    sentinel.suspicion = 1.0
    sentinel.alertness = 1.0
    sentinel.state = "alert"
    assert sim.times_spotted == 0
    assert _stealth_label(sim)[0] == "ALERT"


def test_objective_drops_terminal_hint_after_hack() -> None:
    """Don't ask for a hack the player already performed."""
    sim = VaultSim(seed=1)
    assert "Hack terminal" in _objective_text(sim)
    sim.hack_terminal()
    assert not sim.gate_open
    assert "Hack terminal" not in _objective_text(sim)


def test_debrief_counts_camera_only_sighting() -> None:
    """A camera-only sighting must be visible on the end screen."""
    from dataclasses import replace as dc_replace
    from vaultbreak.ui import draw_vault_hud

    sim = VaultSim(seed=42)
    sim.relics = [True, True, True]
    sim.player = dc_replace(
        sim.player,
        position=sim.level.world_center(sim.level.extraction_cell, 0.95),
    )
    sim.cameras[0].suspicion = 1.0
    sim.camera_tracked = True
    sim.camera_sightings = 1  # a real full acquisition earlier in the run
    sim.step(FIXED_STEP, None)
    canvas = Canvas(960, 540)
    hud = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.016,
        width=960,
        height=540,
    )
    draw_vault_hud(canvas, hud, sim)
    assert sim.ghost_bonus < 400
    assert any("SPOTTED 1X" in label for label in canvas.labels)


def test_sentinel_cone_covers_sprint_detection_range() -> None:
    """Sprinting is spotted farther than the drawn cone currently shows."""
    from vaultbreak.assets import VISION_CONE_BASE_RADIUS

    game = VaultBreakGame(seed=1, skip_intro=True, difficulty="standard")
    scene = game.build_scene()
    cone = scene.find_by_id("sentinel_0_cone")
    assert cone is not None
    drawn_radius = VISION_CONE_BASE_RADIUS * cone.transform.scale.x
    assert drawn_radius >= game.sim.difficulty_spec.sprint_sight_range


def test_laser_capture_does_not_blame_sentinels() -> None:
    """Two laser hits can capture an unspotted player; don't blame guards."""
    from vaultbreak.level import is_laser_active
    from vaultbreak.ui import _objective_text

    sim = VaultSim(seed=11, difficulty="phantom")
    laser = sim.level.lasers[0]
    while not is_laser_active(laser, sim.time):
        sim.step(FIXED_STEP, ActionState())
    pos = sim.level.world_center(
        laser.cell, PLAYER_HALF.y + sim.controller.skin
    )
    for _ in range(300):
        sim.player = CharacterBody(
            position=pos, half_extents=PLAYER_HALF, on_ground=True
        )
        sim.step(FIXED_STEP, ActionState())
        if sim.outcome != "active":
            break
    assert sim.outcome == "captured"
    assert "laser_hit" in sim.events
    assert "sentinels" not in _objective_text(sim)


def test_scanner_tip_reflects_camera_tracking() -> None:
    """The scanner tip colour must react to a fully tracking camera."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    assert game._scanner_tip_node is not None
    game.sim.cameras[0].suspicion = 1.0
    game._sync_scene_nodes(1 / 60)
    assert game._scanner_tip_node.material is game._mat_tip_spotted


def test_camera_tracking_is_not_reported_as_hidden() -> None:
    """A camera watching the player is not 'HIDDEN' on the HUD."""
    from vaultbreak.ui import _stealth_label

    sim = VaultSim(seed=42)
    sim.cameras[0].suspicion = 1.0
    label, _color = _stealth_label(sim)
    assert label != "HIDDEN"


def test_camera_tracking_triggers_alert_music() -> None:
    """Adaptive music must react to camera-only tracking."""
    from vaultbreak.audio import VaultAudio
    from vaultbreak.music import build_alert_soundtrack_clip, build_soundtrack_clip

    audio = VaultAudio()
    audio.set_music_factories(build_soundtrack_clip, build_alert_soundtrack_clip)
    sim = VaultSim(seed=42)
    sim.cameras[0].suspicion = 1.0
    audio.update_music(sim, 5.0)
    assert audio.music_alert is True


def test_hud_status_card_uses_actual_relic_count() -> None:
    """The always-visible status card must not print a fixed /3."""
    from vaultbreak.ui import draw_vault_hud

    sim = VaultSim(seed=1)
    sim.relics = [False] * 4
    canvas = Canvas(960, 540)
    hud = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.016,
        width=960,
        height=540,
    )
    draw_vault_hud(canvas, hud, sim)
    assert any("RELICS 0/4" in label for label in canvas.labels)


def test_status_uses_actual_relic_count() -> None:
    """Status text must not hard-code the three-relic layout."""
    game = VaultBreakGame(seed=1, skip_intro=True, persist=False)
    game.sim.relics = [False, False, False, False]
    assert "/4" in game.status()


def test_headless_proof_commands_do_not_persist_profile() -> None:
    """Replay/simulate proofs must not write to the real player profile."""
    import play

    proof_argv = play.build_argv(["--replay", "evidence/bot_escape_replay.json"])
    assert "vaultbreak.game:VaultBreakGame" in proof_argv
    assert "VaultBreakGameLive" not in proof_argv
    # Interactive play still uses the persistence-enabled class.
    assert play.build_argv([])[1] == play.GAME_SPEC


def test_skip_intro_persists_across_restart_and_floor_change() -> None:
    """Once skipped, the flyover stays off for later runs and floors."""
    game = VaultBreakGame(seed=1, skip_intro=False, persist=False)
    game.build_scene()
    game.update(FIXED_STEP, ActionState(pressed=frozenset({"skip_intro"})))
    assert not game.intro_active
    game.update(FIXED_STEP, ActionState(pressed=frozenset({"restart"})))
    assert not game.intro_active
    game.update(FIXED_STEP, ActionState(pressed=frozenset({"next_floor"})))
    assert not game.intro_active


def test_project_manifest_game_persists_profile() -> None:
    """The --project manifest game must also be persistence-enabled."""
    from pathlib import Path

    from keystone.plugin import load_game
    from keystone.project import load_project

    context = load_project(Path(__file__).resolve().parents[1])
    game = load_game(context.manifest.game)
    assert game.persist is True


def test_launcher_game_persists_profile() -> None:
    """The shipped launcher must use the persistence-enabled game class."""
    import play
    from keystone.plugin import load_game

    assert load_game(play.GAME_SPEC).persist is True


def test_launcher_passes_standalone_commands_through() -> None:
    """The one-click launcher must not inject --game into standalone commands."""
    from play import build_argv

    assert build_argv(["--new", "MyGame"]) == ["--new", "MyGame"]
    assert build_argv(["--version"]) == ["--version"]
    assert build_argv(["schema"]) == ["schema"]
    assert build_argv(["--simulate", "--frames", "3"]) == [
        "--game",
        "vaultbreak.game:VaultBreakGame",
        "--simulate",
        "--frames",
        "3",
    ]


def test_mixer_voices_are_per_frame_and_cleared_on_reset() -> None:
    """SFX cues belong to the frame; restarts must not inherit old voices."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.audio.music_enabled = False  # isolate one-shot SFX from the music loop

    def sfx_count() -> int:
        return sum(1 for voice in game.mixer._voices if voice[1] != "master")

    game.update(FIXED_STEP, ActionState(pressed=frozenset({"jump"})))
    assert sfx_count() == 1
    game.update(FIXED_STEP, ActionState(pressed=frozenset({"distract"})))
    assert sfx_count() == 1
    game.reset()
    assert sfx_count() == 0


def test_minimap_sentinel_tick_covers_sprint_detection_range() -> None:
    """The sentinel tick must reflect sprint detection, like the 3-D cone."""
    from dataclasses import replace as dc_replace

    from vaultbreak.ui import _draw_minimap

    def quads(sprint: float):
        sim = VaultSim(seed=42)
        sim.difficulty_spec = dc_replace(
            sim.difficulty_spec, sprint_sight_range=sprint
        )
        canvas = Canvas(960, 540)
        state = HudState(
            game="vaultbreak",
            status="",
            fps=60.0,
            frame=1,
            elapsed=0.0,
            width=960,
            height=540,
        )
        _draw_minimap(canvas, state, sim)
        return tuple(canvas.quads)

    assert quads(13.0) != quads(40.0)


def test_minimap_direction_lines_scale_with_detection_range() -> None:
    """Harder tiers draw longer threat indicators on the tactical minimap."""
    from vaultbreak.ui import _draw_minimap

    def line_quads(difficulty: str) -> int:
        canvas = Canvas(960, 540)
        state = HudState(
            game="vaultbreak",
            status="",
            fps=60.0,
            frame=1,
            elapsed=0.0,
            width=960,
            height=540,
        )
        _draw_minimap(canvas, state, VaultSim(seed=1, difficulty=difficulty))
        return len(canvas.quads)

    assert line_quads("phantom") > line_quads("novice")


def test_zero_dt_interact_does_not_mutate_sim() -> None:
    """A zero-length tick must not run unlogged picking side effects."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    scene = game.build_scene()
    switch = scene.find_by_id("security_switch")
    assert switch is not None
    switch_pos = game.sim.level.world_center(
        game.sim.level.switch_cell, PLAYER_HALF.y + game.sim.controller.skin
    )
    game.sim.player = CharacterBody(
        position=Vec3(switch_pos.x, switch_pos.y, switch_pos.z + 2.6),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    game.sim.player_yaw = 0.0
    game.sim.player_pitch = -0.25
    game.update(FIXED_STEP, ActionState())
    assert game.last_crosshair_hit is not None
    frames = len(game.sim.command_log.frames)
    game.update(0.0, ActionState(pressed=frozenset({"interact"})))
    assert not game.sim.gate_open
    assert len(game.sim.command_log.frames) == frames


def test_committed_sentinel_kstate_matches_runtime_transition_order() -> None:
    """The shipped .kstate must not have the stale transition ordering."""
    from pathlib import Path

    from keystone.state_machine_library import StateMachineLibrary
    from vaultbreak.anim import build_sentinel_state_machine

    project_dir = Path(__file__).resolve().parents[1]
    lib = StateMachineLibrary(project_dir / "state_machines")
    loaded = lib.load("sentinel")
    runtime = build_sentinel_state_machine()
    key = lambda m: [
        (t.source, t.target, t.operator, t.value) for t in m.transitions
    ]
    assert key(loaded) == key(runtime)


def test_debrief_does_not_count_partial_camera_tracking() -> None:
    """A camera that only noticed us is not a full SPOTTED in the debrief."""
    from dataclasses import replace as dc_replace
    from vaultbreak.ui import draw_vault_hud

    sim = VaultSim(seed=42)
    sim.relics = [True, True, True]
    sim.camera_tracked = True  # partial (suspicion reached 0.5, never 1.0)
    sim.camera_sightings = 0
    sim.ghost_bonus = 250
    sim.player = dc_replace(
        sim.player,
        position=sim.level.world_center(sim.level.extraction_cell, 0.95),
    )
    sim.step(FIXED_STEP, ActionState())
    canvas = Canvas(960, 540)
    hud = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.016,
        width=960,
        height=540,
    )
    draw_vault_hud(canvas, hud, sim)
    assert any("SPOTTED 0X" in label for label in canvas.labels)


def test_stealth_label_not_hidden_after_camera_tracking() -> None:
    """A latched camera sighting must keep the stealth HUD from saying HIDDEN."""
    from vaultbreak.ui import _stealth_label

    sim = VaultSim(seed=42)
    sim.camera_tracked = True
    sim.cameras[0].suspicion = 0.0
    assert _stealth_label(sim)[0] != "HIDDEN"


def test_proof_with_project_does_not_persist_profile() -> None:
    """--project must not suppress the proof game spec for replay commands."""
    import play

    argv = play.build_argv(
        ["--project", ".", "--replay", "evidence/bot_escape_replay.json"]
    )
    assert "vaultbreak.game:VaultBreakGame" in argv
    assert "VaultBreakGameLive" not in argv


def test_camera_cone_scaled_to_camera_sight_range() -> None:
    """The 3-D camera cone must scale with the camera's detection range."""
    from dataclasses import replace as dc_replace

    from vaultbreak.assets import VISION_CONE_BASE_RADIUS
    from vaultbreak.level import build_vault_level

    level = build_vault_level(1)
    cameras = list(level.cameras)
    cameras[0] = dc_replace(cameras[0], sight_range=12.0)
    game = VaultBreakGame(seed=1, skip_intro=True, persist=False)
    game.sim = VaultSim(seed=1, level=dc_replace(level, cameras=tuple(cameras)))
    game.build_scene()
    cone = game._camera_cones[0]
    assert math.isclose(cone.transform.scale.x, 12.0 / VISION_CONE_BASE_RADIUS)


def test_minimap_camera_colour_is_per_camera() -> None:
    """A global camera_tracked flag must not recolour a clean camera."""
    from vaultbreak.ui import ACCENT_MAGENTA, _draw_minimap

    sim = VaultSim(seed=42)
    sim.cameras[0].suspicion = 0.9
    sim.cameras[1].suspicion = 0.0
    sim.camera_tracked = True
    canvas = Canvas(960, 540)
    hud = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.0,
        width=960,
        height=540,
    )
    _draw_minimap(canvas, hud, sim)
    assert any(q[4] == ACCENT_MAGENTA for q in canvas.quads)


def test_minimap_patrol_guard_not_amber() -> None:
    """A calm patrol guard must not be drawn in the ALERT amber."""
    from vaultbreak.ui import ACCENT_GOLD, _draw_minimap

    sim = VaultSim(seed=42)
    for guard in sim.sentinels:
        guard.alertness = 0.0
        guard.suspicion = 0.0
        guard.state = "patrol"
        guard.stun_timer = 0.0
    canvas = Canvas(960, 540)
    hud = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.0,
        width=960,
        height=540,
    )
    _draw_minimap(canvas, hud, sim)
    assert any(q[4] == ACCENT_GOLD for q in canvas.quads)


def test_minimap_camera_indicates_tracking() -> None:
    """A tracking camera must not show the same colour as an idle one."""
    from vaultbreak.ui import _draw_minimap

    def camera_quads(suspicion: float):
        sim = VaultSim(seed=42)
        sim.cameras[0].suspicion = suspicion
        canvas = Canvas(960, 540)
        hud = HudState(
            game="vaultbreak",
            status="",
            fps=60.0,
            frame=1,
            elapsed=0.0,
            width=960,
            height=540,
        )
        _draw_minimap(canvas, hud, sim)
        return tuple(q[4] for q in canvas.quads)

    assert camera_quads(0.0) != camera_quads(1.0)


def test_light_mood_reacts_to_alert() -> None:
    """The lantern must change on ALERT, not only on a full spot."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    palette = game.sim.level.palette
    base = (0.75 * 0.6 + palette.accent_color.x * 0.4,
            0.88 * 0.6 + palette.accent_color.y * 0.4,
            1.0 * 0.6 + palette.accent_color.z * 0.4)
    game._sync_scene_nodes(0)
    calm = tuple(game.scene.point_lights[game._lantern_index].color)
    sent = game.sim.sentinels[0]
    sent.suspicion = 1.0
    sent.alertness = 1.0
    sent.lure_suspicion = False
    game._sync_scene_nodes(1 / 60)
    alert = tuple(game.scene.point_lights[game._lantern_index].color)
    assert alert != calm


def test_minimap_searching_guard_not_red() -> None:
    """The minimap must not draw a searching guard as a full chaser."""
    from vaultbreak.ui import ACCENT_RED, _draw_minimap

    sim = VaultSim(seed=42)
    sim.gate_open = True
    sim.time = 100.0
    for guard in sim.sentinels:
        guard.state = "chase"
        guard.alertness = 0.55
        guard.stun_timer = 0.0
    canvas = Canvas(960, 540)
    hud = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.0,
        width=960,
        height=540,
    )
    _draw_minimap(canvas, hud, sim)
    assert not any(q[4] == ACCENT_RED for q in canvas.quads)


def test_camera_cone_thresholds_match_presentation() -> None:
    """Camera cone colour must use the same spot/alert thresholds as the HUD."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    game.sim.cameras[0].suspicion = 0.8
    game._sync_scene_nodes(0)
    assert game._camera_cones[0].material is game._mat_cone_alert
    game.sim.cameras[0].suspicion = 0.3
    game._sync_scene_nodes(0)
    assert game._camera_cones[0].material is not game._mat_cone_alert


def test_scan_overlaps_exclude_collected_relic_same_frame() -> None:
    """The scanner must not report a relic collected on the scan frame."""
    from keystone.character import CharacterBody  # noqa: F811

    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    relic_pos = game.sim.level.world_center(
        game.sim.level.relic_cells[0], PLAYER_HALF.y + game.sim.controller.skin
    )
    game.sim.player = CharacterBody(
        position=Vec3(relic_pos.x + 1.0, relic_pos.y, relic_pos.z + 1.0),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    game.sim.collect_relic(0)
    game.sim.scan_timer = 2.8
    game.sim.events.append("scan_pulse")
    game._consume_events()
    assert all("relic_inst_0" not in o.node_id for o in game.last_scan_overlaps)


def test_searching_guard_cone_not_chase_colour() -> None:
    """A guard whose alertness decayed below chase must not read as chasing."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    sentinel = game.sim.sentinels[0]
    sentinel.state = "chase"
    sentinel.alertness = 0.958
    sentinel.alert_timer = 3.5
    game._sync_scene_nodes(0)
    assert game._sentinel_cones[0].material is not game._mat_cone_chase


def test_suspicion_bar_reflects_latched_tracking() -> None:
    """An ALERT label must have a lit bar even after live suspicion fades."""
    from vaultbreak.ui import ACCENT_AMBER, _stealth_label, draw_vault_hud

    sim = VaultSim(seed=1)
    for guard in sim.sentinels:
        guard.alertness = 0.0
        guard.suspicion = 0.0
    for cam in sim.cameras:
        cam.suspicion = 0.0
    sim.sentinel_tracked = True
    assert _stealth_label(sim)[0] == "ALERT"
    canvas = Canvas(960, 540)
    hud = HudState(
        game="vaultbreak",
        status="x",
        fps=60.0,
        frame=1,
        elapsed=1.0,
        width=960,
        height=540,
    )
    draw_vault_hud(canvas, hud, sim)
    # The suspicion bar fill sits near x=317, y=136..147; a lit amber fill
    # must be present there, not just the dark empty track.
    assert any(
        316 <= q[0] <= 318
        and 136 <= q[1] <= 147
        and q[2] > 0
        and q[4] == ACCENT_AMBER
        for q in canvas.quads
    )


def test_suspicion_meter_full_and_red_on_camera_spotted() -> None:
    """A full camera acquisition must show a full red suspicion bar."""
    from vaultbreak.ui import ACCENT_RED, draw_vault_hud

    sim = VaultSim(seed=42)
    sim.cameras[0].suspicion = 1.0
    canvas = Canvas(960, 540)
    hud = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.016,
        width=960,
        height=540,
    )
    draw_vault_hud(canvas, hud, sim)
    red_quads = [q for q in canvas.quads if q[4] == ACCENT_RED]
    assert any(q[2] > 100 for q in red_quads)


def test_music_voice_is_sustained_across_frames() -> None:
    """The theme must stay scheduled across frames, not vanish after one."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    game.audio.update_music(game.sim, 5.0)
    theme = game.audio.music_clips["theme"]
    game.mixer.clear()
    game.audio.music_timer = 0.0
    hits = 0
    for _ in range(240):
        game.update(FIXED_STEP, ActionState())
        hits += any(v[0] is theme for v in game.mixer._voices)
    assert hits >= 200


def test_profile_value_error_does_not_crash_frame(monkeypatch) -> None:
    """A ValueError from persistence must not terminate the engine loop."""
    import vaultbreak.game as game_mod

    def boom(_summary):
        raise ValueError("corrupt profile summary")

    monkeypatch.setattr(game_mod, "record_run", boom)
    game = VaultBreakGame(seed=1, skip_intro=True, persist=True)
    game.sim.outcome = "captured"
    game.update(FIXED_STEP, ActionState())  # must not raise


def test_profile_docstring_version_matches_schema() -> None:
    """The persistence docstring must advertise the current schema version."""
    import vaultbreak.profile as profile

    assert f"(v{profile.SCHEMA_VERSION})" in profile.__doc__


def test_game_music_matches_rendered_theme_amplitude() -> None:
    """The in-game theme must not be gain-staged a second time."""
    from vaultbreak.music import build_soundtrack_clip

    theme = build_soundtrack_clip()
    audio = VaultAudio()
    audio.set_music_factories(build_soundtrack_clip, build_soundtrack_clip)
    audio.update_music(VaultSim(), 5.0)
    played = audio.mixer.render()
    assert max(map(abs, played.samples)) == pytest.approx(
        max(map(abs, theme.samples)), rel=0.05
    )


def test_stunned_sentinel_is_not_an_active_audio_source() -> None:
    """An EMP-stunned guard must not be reported as a live threat."""
    audio = VaultAudio()
    sim = VaultSim(seed=5)
    sim.sentinels[0].stun_timer = 4.5
    sim.sentinels[0].state = "patrol"
    sources = audio.build_spatial_sources(sim)
    # Only the one non-stunned guard should contribute a sentinel source.
    sentinel_sources = [
        s for s in sources if s.clip.name in ("sentinel_hum", "sentinel_chase")
    ]
    assert len(sentinel_sources) == len(sim.sentinels) - 1


def test_scan_summary_refreshes_during_scan() -> None:
    """The scanner banner must track scene changes during its active window."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.build_scene()
    # Place the player next to a relic so the scan overlaps it.
    from keystone.math3d import Vec3

    relic = game.sim.level.world_center(
        game.sim.level.relic_cells[0], PLAYER_HALF.y + game.sim.controller.skin
    )
    game.sim.player = CharacterBody(
        position=Vec3(relic.x + 1.0, relic.y, relic.z + 1.0),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    game.sim.scan_cooldown = 0.0
    game.update(FIXED_STEP, ActionState(pressed=frozenset({"scan"})))
    assert any("relic_inst_2" in o.node_id for o in game.last_scan_overlaps)
    game.sim.collect_relic(2)
    # Refresh the scene and re-query overlaps as the fix will do.
    game._sync_scene_nodes(0.0)
    game._refresh_scan_overlaps()
    assert all("relic_inst_2" not in o.node_id for o in game.last_scan_overlaps)


def test_crosshair_switch_flip_no_laser_damage_same_frame() -> None:
    """Raycast F on the switch must also power lasers down before damage."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False, floor=5)
    game.build_scene()
    sim = game.sim
    laser = sim.level.lasers[1]
    from vaultbreak.level import is_laser_active

    while not is_laser_active(laser, sim.time):
        sim.step(FIXED_STEP, ActionState())
    # Place the player on an active laser, within crosshair reach of the switch.
    switch = sim.level.world_center(sim.level.switch_cell, 0.85)
    sim.player = CharacterBody(
        position=switch, half_extents=PLAYER_HALF, on_ground=True
    )
    # Force the crosshair hit and the interact action.
    game.last_crosshair_hit = type(
        "H", (), {"node_name": "security_switch", "node_id": "security_switch"}
    )()
    game.update(FIXED_STEP, ActionState(pressed=frozenset({"interact"})))
    assert sim.gate_open
    assert "laser_hit" not in sim.events


def test_gate_open_animation_preserves_authored_scale() -> None:
    """The opening clip must not collapse the gate's authored slab scale."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    scene = game.build_scene()
    gate = scene.find_by_id("security_gate")
    assert gate is not None
    authored = gate.transform.scale
    switch = game.sim.level.world_center(
        game.sim.level.switch_cell, PLAYER_HALF.y + game.sim.controller.skin
    )
    game.sim.player = CharacterBody(
        position=switch, half_extents=PLAYER_HALF, on_ground=True
    )
    game.update(FIXED_STEP, ActionState(pressed=frozenset({"interact"})))
    assert game.sim.gate_open
    assert gate.transform.scale == authored


def test_minimap_visible_at_480x270() -> None:
    """Small viewports still have room for the compact minimap."""
    canvas = Canvas(480, 270)
    state = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.0,
        width=480,
        height=270,
    )
    _draw_minimap(canvas, state, VaultSim(seed=42))
    assert len(canvas.quads) > 0


def test_stunned_sentinel_animation_speed_is_zero() -> None:
    """A frozen guard must not play its walking clip."""
    from dataclasses import replace as dc_replace

    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    sentinel = game.sim.sentinels[0]
    sentinel.stun_timer = 4.5
    sentinel.agent.body = dc_replace(
        sentinel.agent.body, velocity=Vec3(-2.5, 0.0, 0.0)
    )
    game.build_scene()
    game._sync_scene_nodes(1 / 60)
    assert game.sentinel_machines[0].parameters["speed"] == 0.0


def test_minimap_visible_at_640x360() -> None:
    """The stealth overlay must not silently vanish at a common low resolution."""
    canvas = Canvas(640, 360)
    state = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.016,
        width=640,
        height=360,
    )
    _draw_minimap(canvas, state, VaultSim(seed=42))
    assert len(canvas.quads) > 0


def test_objective_text_uses_singular_for_one_relic() -> None:
    """The live objective must say '1 relic', not '1 relics'."""
    from vaultbreak.ui import _objective_text

    sim = VaultSim(seed=42, floor=1)
    sim.relics[0] = True
    sim.relics[1] = True
    text = _objective_text(sim)
    assert "Grab 1 relic." in text
    assert "Grab 1 relics" not in text


def test_minimap_marks_alarm_pad() -> None:
    """The alarm-pad hazard must be drawn on the tactical minimap."""
    from vaultbreak.ui import _draw_minimap

    sim = VaultSim(seed=42, floor=1)
    canvas = Canvas(640, 480)
    hud = HudState(
        game="vaultbreak",
        status="",
        fps=60.0,
        frame=1,
        elapsed=0.0,
        width=640,
        height=480,
    )
    from dataclasses import replace as dc_replace

    _draw_minimap(canvas, hud, sim)
    marked = len(canvas.quads)
    # Render the same floor with the alarm marker erased; the pad adds a rect.
    blank_layout = tuple(
        "".join("." if ch == "A" else ch for ch in row) for row in sim.level.layout
    )
    sim.level = dc_replace(sim.level, layout=blank_layout)
    canvas2 = Canvas(640, 480)
    _draw_minimap(canvas2, hud, sim)
    assert marked > len(canvas2.quads)


def test_objective_text_tracks_remaining_relics() -> None:
    """The HUD objective must report how many relics are actually left."""
    sim = VaultSim(seed=1)
    assert "3 relics" in _objective_text(sim)
    sim.collect_relic(0)
    assert "2 relics" in _objective_text(sim)
    sim.flip_switch()
    assert "1/3" in _objective_text(sim)


def test_zero_dt_frame_does_not_replay_previous_events() -> None:
    """A zero-length tick must not re-fire sounds/particles from the last frame."""
    game = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game.sim.events.append("gate_opened")
    plays: list[str] = []
    original = game.audio.play_event
    game.audio.play_event = plays.append
    try:
        game.update(0.0, ActionState())
    finally:
        game.audio.play_event = original
    assert plays == []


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

    shared_kit = game._shared_kit_cache
    assert shared_kit is not None
    for expected_floor in (2, 3, 4, 5, 1):
        game.update(FIXED_STEP, ActionState(pressed=frozenset({"next_floor"})))
        assert game.sim.floor == expected_floor
        # Mutates Scene in-place so live Engine never renders a stale scene reference.
        assert game.scene is scene_before
        assert game._shared_kit_cache is shared_kit
        guardian = scene_before.find_by_id("vault_guardian")
        assert guardian is not None and len(guardian.children) >= 1

    game.reset()
    assert game.scene is scene_before
    guardian_after = scene_before.find_by_id("vault_guardian")
    assert guardian_after is not None and len(guardian_after.children) >= 1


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
    mid_blend = game.camera_blend_state()
    assert mid_blend["blending"] is True and 0.0 < float(mid_blend["factor"]) < 1.0
    for _ in range(28):
        game.update(FIXED_STEP, ActionState())
    assert game.camera_blend_state()["blending"] is False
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
    for _ in range(28):
        game.update(FIXED_STEP, ActionState())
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
    assert len(canvas.images) == 1
    bad_chars = set(";[]|{}*#@")
    assert not [lbl for lbl in canvas.labels if any(ch in bad_chars for ch in lbl)]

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
    assert len(end_canvas.images) == 1
    assert not [lbl for lbl in end_canvas.labels if any(ch in bad_chars for ch in lbl)]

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
