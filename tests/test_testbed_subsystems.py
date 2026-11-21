"""Tests verifying all 43 Keystone subsystems in the VaultBreak v4 testbed."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from keystone.agents import AuditTrail, observe
from keystone.audio import audio_report, read_wav
from keystone.batch import merge_batches, plan_batches
from keystone.character import CharacterBody
from keystone.component_codec import (
    component_from_dict,
    component_to_dict,
    validate_component_types,
)
from keystone.content import material_digest, mesh_digest
from keystone.culling import cull_scene, culling_enabled
from keystone.gltf import load_gltf
from keystone.gltf_import import import_gltf_prefab
from keystone.gpu.instancing import plan_instanced
from keystone.history import History
from keystone.input import ActionState, InputMap
from keystone.math3d import Quat, Vec3
from keystone.nav_authoring import read_navgrid, scene_boxes, write_navgrid
from keystone.physics import Ray
from keystone.picking import raycast_scene
from keystone.prefab_library import PrefabLibrary
from keystone.replay import FIXED_STEP
from keystone.scene import OVERLAY_LAYER, Scene, Transform
from keystone.scene_diff import diff_scene_documents
from keystone.scene_snapshot import restore_scene, scene_from_dict, scene_to_dict
from keystone.skin import bone_matrices, skin_mesh
from keystone.tilemap import TileMap

from vaultbreak.anim import (
    BeaconPulseComponent,
    RelicBobComponent,
    build_sentinel_state_machine,
)
from vaultbreak.assets import (
    GUARDIAN_GLTF_REL,
    PROJECT_DIR,
    build_relic_material_graph,
    build_vision_cone_mesh,
    ensure_project_libraries,
    load_project_libraries,
)
from vaultbreak.game import VaultBreakGame
from vaultbreak.music import render_alert_soundtrack, render_soundtrack
from vaultbreak.profile import load_profile, record_run
from vaultbreak.sim import PLAYER_HALF


def test_testbed_report_reflective_coverage_and_determinism() -> None:
    expected_keys = {
        "engine_version",
        "schema_versions",
        "tilemap",
        "tilemap_dynamic",
        "broadphase",
        "physics_extended",
        "triggers",
        "picking",
        "scene_overlap",
        "navigation",
        "nav_authoring",
        "steering",
        "camera_path",
        "camera_shaker",
        "camera_rig",
        "particles",
        "audio",
        "audio_spatial",
        "animation_state",
        "animation_events",
        "skinning",
        "gltf",
        "root_motion",
        "sprites",
        "culling",
        "instancing",
        "static_merge",
        "scene_snapshot",
        "scene_diff",
        "history",
        "input_contexts",
        "agents",
        "lifecycle",
        "assets",
        "content_digests",
        "batch_plan",
        "profile",
        "blend_space_2d",
        "camera_pose_blend",
        "path_smoothing",
        "ui_widgets_and_images",
        "component_codec",
        "library_trash",
    }

    game_a = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game_b = VaultBreakGame(seed=42, skip_intro=True, persist=False)
    game_a.build_scene()
    game_b.build_scene()
    for _ in range(10):
        game_a.update(FIXED_STEP, None)
        game_b.update(FIXED_STEP, None)

    rep_a = game_a.testbed_report()
    rep_b = game_b.testbed_report()
    assert expected_keys <= set(rep_a.keys())
    assert set(rep_a["sources"]) == set(rep_a.keys()) - {"sources"}
    assert len(rep_a["sources"]) == 43
    assert json.loads(json.dumps(rep_a, sort_keys=True)) == rep_a
    assert rep_a == rep_b


def test_library_roundtrips_and_material_graph(tmp_path: Path) -> None:
    ensure_project_libraries(tmp_path)
    game = VaultBreakGame()
    game.build_scene()

    libs = load_project_libraries(
        tmp_path, registry=game.assets, component_types=game.component_types
    )
    assert libs["materials"].load("relic_gold").metallic > 0.5
    assert libs["animations"].load("sentinel_patrol").name == "sentinel_patrol"
    assert libs["animations"].load("sentinel_idle").name == "sentinel_idle"
    assert libs["state_machines"].load("sentinel").current == "patrol"
    assert libs["camera_paths"].load("intro_flyover").duration == 2.0
    assert libs["prefabs"].load("relic").name == "relic"
    loaded_scene = libs["scenes"].load("vault_hall")
    assert loaded_scene.find_by_id("vault_level") is not None
    assert (tmp_path / "nav" / "vault_f1.navgrid.json").is_file()

    graph_mat = build_relic_material_graph().evaluate(registry=game.assets)
    assert graph_mat.metallic > 0.5
    assert graph_mat.emissive.x > 0.0


def test_asset_registry_files_and_content_digests() -> None:
    game = VaultBreakGame()
    game.build_scene()
    assert game.assets.get("project:assets/relic_pedestal.obj") is not None
    assert game.assets.get("project:assets/vault_tile.png") is not None
    assert game.assets.get("mesh.skinned_banner") is not None
    assert game.assets.get("mesh.archway") is not None
    assert game.assets.get("mesh.gold_pile") is not None
    assert game.assets.get("mesh.security_camera") is not None
    assert game.assets.get("mesh.security_terminal") is not None
    assert game.assets.get("mesh.moving_platform") is not None
    floor_mesh = game.assets.require("mesh.vault_tilemap").payload
    relic_mat = game.assets.require("material.relic_gold").payload
    assert isinstance(mesh_digest(floor_mesh), str) and len(mesh_digest(floor_mesh)) > 8
    assert isinstance(material_digest(relic_mat), str) and len(material_digest(relic_mat)) > 8


def test_spatial_audio_attenuation_and_mixer_render() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True)
    sim = game.sim
    # Place player near sentinel 0 and far from sentinel 1.
    s0 = sim.sentinels[0].position
    sim.player = CharacterBody(
        position=Vec3(s0.x + 2.0, PLAYER_HALF.y + sim.controller.skin, s0.z),
        half_extents=PLAYER_HALF,
        on_ground=True,
    )
    report = game.audio.spatial_snapshot(sim)
    entries = report["sources"]
    assert len(entries) == 2
    assert entries[0]["attenuation"] > entries[1]["attenuation"]
    assert entries[0]["audible"] is True

    spatial_clip = game.audio.render_spatial_preview(sim)
    assert len(spatial_clip.samples) > 0

    game.audio.play_event("gate_opened")
    mixed = game.mixer.render()
    summary = audio_report(mixed, voices=game.mixer.voice_count(), buses=dict(game.mixer.buses))
    assert summary["voices"] >= 1
    assert len(mixed.samples) > 0


def test_soundtrack_wav_roundtrip(tmp_path: Path) -> None:
    wav_path = render_soundtrack(tmp_path / "theme.wav", seed=42)
    alert_path = render_alert_soundtrack(tmp_path / "alert.wav", seed=42)
    assert wav_path.is_file() and alert_path.is_file()
    clip = read_wav(wav_path)
    alert_clip = read_wav(alert_path)
    assert clip.sample_rate == 22050
    assert len(clip.samples) > 40000
    assert len(alert_clip.samples) > 30000


def test_profile_versioned_store_migration_and_quarantine(tmp_path: Path) -> None:
    save_path = tmp_path / "profile.json"
    # Schema 1 legacy payload should migrate cleanly through v2 -> v3 -> v4.
    v1_doc = {"schema": 1, "data": {"runs": 3, "escapes": 1, "best_score": 900}}
    save_path.write_text(json.dumps(v1_doc), encoding="utf-8")
    loaded = load_profile(save_path)
    assert loaded.migrated is True
    assert loaded.state["runs"] == 3
    assert loaded.state["total_relics"] == 0
    assert loaded.state["total_gold"] == 0
    assert loaded.state["ghost_escapes"] == 0
    assert loaded.state["best_rank"] == "-"
    assert loaded.state["floors_cleared"] == []
    assert loaded.state["terminals_hacked"] == 0
    assert loaded.state["emp_uses"] == 0
    assert loaded.state["par_clears"] == 0

    updated = record_run(
        {
            "outcome": "escaped",
            "score": 2150,
            "relics_collected": 3,
            "gold_collected": 200,
            "time": 19.5,
            "floor": 5,
            "difficulty": "phantom",
            "rank": "S",
            "times_spotted": 0,
            "hits_taken": 0,
            "ghost_bonus": 650,
            "terminal_hacked": True,
            "emp_uses": 2,
            "par_bonus": 250,
        },
        save_path,
    )
    assert updated["runs"] == 4
    assert updated["escapes"] == 2
    assert updated["best_score"] == 2150
    assert updated["total_relics"] == 3
    assert updated["total_gold"] == 200
    assert updated["ghost_escapes"] == 1
    assert updated["best_rank"] == "S"
    assert updated["floors_cleared"] == [5]
    assert updated["terminals_hacked"] == 1
    assert updated["emp_uses"] == 2
    assert updated["par_clears"] == 1

    # Corrupt file must be quarantined and safely fall back.
    corrupt_path = tmp_path / "corrupt_profile.json"
    corrupt_path.write_text("{not valid json", encoding="utf-8")
    recovered = load_profile(corrupt_path)
    assert recovered.quarantined is True
    assert recovered.state["runs"] == 0


def test_readme_tree_counts_match_five_floors() -> None:
    """The tree documentation must not advertise a four-floor game."""
    text = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    assert "4 vault floors" not in text
    assert "4-floor A*" not in text
    assert "4-floor stealth" not in text


def test_ui_screenshot_hook_points_to_existing_files() -> None:
    """The UI-compat before/after hook must reference real, distinct PNGs."""
    comp = json.loads((PROJECT_DIR / ".aikit" / "compat.json").read_text(encoding="utf-8"))
    shots = comp["screenshots"]
    before = PROJECT_DIR / shots["before"]
    after = PROJECT_DIR / shots["after"]
    assert before.is_file() and after.is_file()
    assert before.read_bytes() != after.read_bytes()


def test_auxiliary_manifests_agree_on_ui_metadata() -> None:
    """compat/media manifests must match the authoritative project manifest."""
    aikit_dir = PROJECT_DIR / ".aikit"
    proj = json.loads((aikit_dir / "project.json").read_text(encoding="utf-8"))
    comp = json.loads((aikit_dir / "compat.json").read_text(encoding="utf-8"))
    media = json.loads((aikit_dir / "media.json").read_text(encoding="utf-8"))
    assert proj["has_ui"] is True and proj["ui_kind"] == "game"
    assert comp["has_ui"] == proj["has_ui"]
    assert media["has_ui"] == proj["has_ui"]
    assert media["ui_kind"] == proj["ui_kind"]


def test_social_preview_has_no_template_placeholders() -> None:
    """The shipped social preview must not carry boilerplate or truncated copy."""
    text = (PROJECT_DIR / "assets" / "social-preview.svg").read_text(encoding="utf-8")
    assert "A NavAgent" not in text
    assert "LIBRARY" not in text
    assert "…" not in text


def test_readme_tactical_context_claim_matches_runtime() -> None:
    """The README must not claim a context switch the runtime never performs."""
    text = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    assert 'switches `InputMap` to `"tactical"`' not in text


def test_asset_manifest_has_no_template_placeholder() -> None:
    """The asset manifest must contain a real inventory, not an authoring note."""
    text = (PROJECT_DIR / "ASSETS.md").read_text(encoding="utf-8")
    assert "Replace with the real inventory" not in text


def test_commercial_doc_names_shipped_license() -> None:
    """COMMERCIAL.md must name the licence actually shipped in LICENSE."""
    text = (PROJECT_DIR / "COMMERCIAL.md").read_text(encoding="utf-8")
    assert "AGL-1.1" in text
    assert "under the **Aegean License 1.1 (AL-1.1)** in [LICENSE]" not in text


def test_readme_does_not_claim_tactical_cam_context_switch() -> None:
    """The docs must not claim Tactical Cam switches an InputMap context."""
    text = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    assert "Tactical Overhead Cam (`InputMap` contexts)" not in text
    assert '`InputMap` contexts (`"tactical"`)' not in text


def test_readme_has_no_phantom_paused_input_context() -> None:
    """The docs must not advertise a nonexistent 'paused' InputMap context."""
    text = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    assert '`InputMap` contexts (`"tactical"`/`"paused"`)' not in text


def test_readme_lists_all_pause_menu_actions() -> None:
    """The documented P-menu must include every action the game exposes."""
    text = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    menu_line = next(line for line in text.splitlines() if "Pause / open menu" in line)
    assert "TACTICAL CAM" in menu_line


def test_readme_evidence_png_count_matches_tree() -> None:
    """The documented evidence PNG count must match the shipped files."""
    import re

    text = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    documented = int(
        re.search(r"evidence/\s*<-\s*(\d+) PNG screenshots", text).group(1)
    )
    actual = len(list((PROJECT_DIR / "evidence").glob("*.png")))
    assert documented == actual


def test_committed_guardian_prefab_is_loadable(tmp_path: Path) -> None:
    """The shipped guardian prefab must resolve its glTF asset references."""
    from keystone.assets import AssetRegistry

    from vaultbreak.assets import (
        PROJECT_DIR as VB_DIR,
        load_project_libraries,
        register_shared_assets,
    )
    from vaultbreak.level import build_vault_level

    registry = AssetRegistry()
    register_shared_assets(registry, build_vault_level(1), VB_DIR)
    libs = load_project_libraries(VB_DIR, registry)
    prefab = libs["prefabs"].load("vault_guardian")
    assert prefab is not None


def test_readme_records_current_profile_and_testbed_counts() -> None:
    """Docs must match the v5 profile schema and 43-source testbed."""
    text = (PROJECT_DIR / "README.md").read_text(encoding="utf-8")
    assert "37 Keystone subsystem sources" not in text
    assert "v1->v2->v3->v4`" not in text
    assert "VersionedStore v4" not in text
    assert "VersionedStore v5" in text
    assert "43-source" in text
    assert "4-floor `HeistBot`" not in text
    assert "5-floor `HeistBot`" in text


def test_route_evidence_help_advertises_five_floors(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The CLI help must not understate the supported floor range."""
    import scripts.route_evidence as route_evidence

    with pytest.raises(SystemExit):
        route_evidence.main(["--help"])
    out = capsys.readouterr().out
    assert "1..5" in out
    assert "1..3" not in out


def test_profile_records_emp_uses_from_snapshot(tmp_path: Path) -> None:
    """The sim tracks EMP uses; the snapshot must carry them to the profile."""
    from vaultbreak.sim import VaultSim

    save_path = tmp_path / "emp_uses.json"
    sim = VaultSim(seed=3)
    sim.emp_uses = 2
    sim.outcome = "escaped"
    state = record_run(sim.snapshot(), save_path)
    assert state["emp_uses"] == 2


def test_profile_ghost_escape_denies_camera_only_sighting(tmp_path: Path) -> None:
    """Profile ghost parity must include camera sightings, like the sim."""
    from vaultbreak.sim import VaultSim

    sim = VaultSim(seed=11)
    for idx in range(3):
        sim.collect_relic(idx)
    sim.cameras[0].suspicion = 1.0
    ext = sim.level.world_center(
        sim.level.extraction_cell, PLAYER_HALF.y + sim.controller.skin
    )
    sim.player = CharacterBody(position=ext, half_extents=PLAYER_HALF, on_ground=True)
    sim.step(FIXED_STEP, ActionState())
    snapshot = sim.snapshot()
    assert snapshot["times_spotted"] == 0
    assert snapshot["ghost_bonus"] == 250
    state = record_run(snapshot, tmp_path / "ghost_cam.json")
    assert state["ghost_escapes"] == 0


def test_profile_ghost_escape_requires_unseen_and_unhurt(tmp_path: Path) -> None:
    """+400 means unseen-but-hurt; only +650 is a flawless ghost run."""
    state = record_run(
        {
            "outcome": "escaped",
            "ghost_bonus": 400,
            "hits_taken": 1,
            "times_spotted": 0,
        },
        tmp_path / "hurt_ghost.json",
    )
    assert state["ghost_escapes"] == 0


def test_profile_ghost_escape_requires_zero_hits(tmp_path: Path) -> None:
    """Profile ghost parity with the sim's ghost bonus (unseen AND unhurt)."""
    save_path = tmp_path / "ghost.json"
    record_run(
        {"outcome": "escaped", "times_spotted": 0, "hits_taken": 1, "ghost_bonus": 250},
        save_path,
    )
    assert load_profile(save_path).state["ghost_escapes"] == 0
    record_run(
        {"outcome": "escaped", "times_spotted": 0, "hits_taken": 0, "ghost_bonus": 650},
        save_path,
    )
    assert load_profile(save_path).state["ghost_escapes"] == 1


def test_record_run_surfaces_save_failure(tmp_path: Path) -> None:
    """A held profile lock must not report a successful but unsaved run."""
    save_path = tmp_path / "profile.json"
    save_path.with_name(save_path.name + ".lock").write_text("99999", encoding="utf-8")
    with pytest.raises(OSError):
        record_run({"outcome": "escaped", "score": 100}, save_path)
    assert not save_path.is_file()


def test_record_run_does_not_overwrite_future_schema(tmp_path: Path) -> None:
    """A newer-schema profile must not be destroyed by an older build."""
    import json

    from vaultbreak.profile import SCHEMA_VERSION, record_run

    save_path = tmp_path / "future.json"
    payload = {"schema": SCHEMA_VERSION + 1, "data": {"runs": 999}}
    raw = json.dumps(payload, indent=2)
    save_path.write_text(raw, encoding="utf-8")
    with pytest.raises(OSError):
        record_run({"outcome": "escaped"}, save_path)
    assert save_path.read_text(encoding="utf-8") == raw


def test_profile_survives_non_finite_recent_run_fields(tmp_path: Path) -> None:
    """A corrupt numeric field must not crash the game on the next run end."""
    from vaultbreak.profile import SCHEMA_VERSION, make_store

    save_path = tmp_path / "bad_fields.json"
    save_path.write_text(
        json.dumps(
            {
                "schema": SCHEMA_VERSION,
                "data": {
                    "recent_runs": [
                        {
                            "floor": float("nan"),
                            "relics": float("nan"),
                            "gold": float("inf"),
                            "difficulty": "novice",
                            "score": 1,
                            "time": 1.0,
                        }
                    ]
                },
            },
            allow_nan=True,
        ),
        encoding="utf-8",
    )
    state = load_profile(save_path).state
    # Whatever recovery does, a subsequent save must not raise.
    make_store(save_path).save(state)


def test_profile_rejects_non_finite_recent_run_values(tmp_path: Path) -> None:
    """A corrupt recent-run entry must not emit non-standard JSON on save."""
    save_path = tmp_path / "recent.json"
    save_path.write_text(
        json.dumps(
            {
                "schema": 5,
                "data": {
                    "recent_runs": [
                        {"score": float("nan"), "time": float("inf"), "floor": 1}
                    ]
                },
            },
            allow_nan=True,
        ),
        encoding="utf-8",
    )
    state = load_profile(save_path).state
    for entry in state["recent_runs"]:
        assert math.isfinite(float(entry.get("score", 0)))
        assert math.isfinite(float(entry.get("time", 0)))


def test_profile_rejects_non_finite_best_time(tmp_path: Path) -> None:
    """NaN/Inf best times must not silently freeze the player's record."""
    for token in ("nan", "inf", "-inf"):
        save_path = tmp_path / f"{token}.json"
        save_path.write_text(
            json.dumps({"schema": 5, "data": {"best_time": token}}), encoding="utf-8"
        )
        result = load_profile(save_path)
        value = result.state["best_time"]
        assert value is None or math.isfinite(value), token


def test_profile_floor_cap_follows_level_constant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A future floor must not be silently discarded by a hardcoded cap."""
    import vaultbreak.profile as profile

    monkeypatch.setattr(profile, "MAX_FLOOR", 8)
    state = record_run({"outcome": "escaped", "floor": 8}, tmp_path / "floor8.json")
    assert 8 in state["floors_cleared"]
    loaded = load_profile(tmp_path / "floor8.json")
    assert 8 in loaded.state["floors_cleared"]


def test_component_lifecycle_and_sentinel_state_machine() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True)
    scene = game.build_scene()
    crystal = scene.find_by_id("relic_inst_0:relic_crystal")
    ring = scene.find_by_id("extraction_ring")
    assert crystal is not None and ring is not None
    assert ring.has_component(BeaconPulseComponent)
    y0 = crystal.transform.position.y
    scale0 = ring.transform.scale.x
    for _ in range(15):
        game.lifecycle.update(FIXED_STEP)
    assert crystal.transform.position.y != y0
    assert ring.transform.scale.x != scale0

    validated = validate_component_types(game.component_types)
    bob_rt = component_from_dict(component_to_dict(RelicBobComponent()), validated)
    pulse_rt = component_from_dict(component_to_dict(BeaconPulseComponent()), validated)
    assert isinstance(bob_rt, RelicBobComponent)
    assert isinstance(pulse_rt, BeaconPulseComponent)

    machine = build_sentinel_state_machine()
    assert machine.current == "patrol"
    alert_space = machine.states["alert"].blend_space2d
    assert alert_space is not None
    pose_low = alert_space.sample(0.0, 0.5, 0.2)
    pose_high = alert_space.sample(3.4, 1.5, 0.2)
    assert pose_low["sentinel_ring"].position != pose_high["sentinel_ring"].position

    libs = load_project_libraries(registry=game.assets, component_types=game.component_types)
    loaded_machine = libs["state_machines"].load("sentinel")
    assert loaded_machine.states["alert"].blend_space2d is not None

    machine.set_parameter("alertness", 1.0)
    machine.advance(0.25)
    assert machine.current == "alert"
    machine.set_parameter("alertness", 2.0)
    machine.advance(0.25)
    assert machine.current == "chase"
    machine.advance(0.25)
    events = machine.take_events()
    assert "lock_ping" in events
    machine.set_parameter("alertness", 0.0)
    machine.advance(0.25)
    assert machine.current == "patrol"


def test_vision_cone_meshes_match_detection_cones() -> None:
    """The drawn cones must telegraph the actual sentinel/camera detection arcs."""
    from vaultbreak.sim import CAMERA_HALF_ANGLE_RAD, VISION_HALF_ANGLE_RAD

    def half_angle(mesh: object) -> float:
        outer = max(mesh.positions[1:], key=lambda p: math.hypot(p[0], p[2]))  # type: ignore[attr-defined]
        return math.atan2(abs(outer[0]), -outer[2])

    assert math.isclose(
        half_angle(build_vision_cone_mesh()), VISION_HALF_ANGLE_RAD, abs_tol=1e-6
    )
    from vaultbreak.assets import build_camera_cone_mesh

    assert math.isclose(
        half_angle(build_camera_cone_mesh()), CAMERA_HALF_ANGLE_RAD, abs_tol=1e-6
    )


def test_project_libraries_name_navgrid_after_level(tmp_path: Path) -> None:
    """A non-Floor-1 level must not overwrite/mislabel the Floor 1 navgrid."""
    from vaultbreak.level import build_vault_level

    out = ensure_project_libraries(tmp_path, level=build_vault_level(3))
    assert Path(out["navgrid"]).name == "vault_f3.navgrid.json"


def test_sentinel_machine_jumps_directly_between_patrol_and_chase() -> None:
    """Threshold jumps must not waste a frame in the intermediate alert state."""
    machine = build_sentinel_state_machine()
    machine.set_parameter("alertness", 2.0)
    machine.advance(1 / 60)
    assert machine.current == "chase"
    machine.set_parameter("alertness", 0.0)
    machine.advance(1 / 60)
    assert machine.current == "patrol"


def test_snapshot_restore_navgrid_input_contexts_and_tilemap(tmp_path: Path) -> None:
    game = VaultBreakGame(seed=42, skip_intro=True)
    scene = game.build_scene()

    doc = scene_to_dict(scene, game.assets)
    restored = scene_from_dict(doc, game.assets, game.component_types)
    assert restored.find_by_id("vault_level") is not None
    reloaded = Scene()
    restore_scene(reloaded, doc, game.assets, game.component_types)
    assert reloaded.find_by_id("moving_platform") is not None

    nav_path = tmp_path / "level.navgrid.json"
    write_navgrid(nav_path, game.sim.level.nav_grid_open)
    nav_rt = read_navgrid(nav_path)
    assert nav_rt.blocked == game.sim.level.nav_grid_open.blocked
    assert len(scene_boxes(scene)) >= 10

    mapping = InputMap()
    game.bind_input(mapping)
    rt_map = InputMap.from_dict(mapping.to_dict())
    assert set(rt_map.list_contexts()) >= {"gameplay", "tactical"}
    assert rt_map.get_context() == "gameplay"

    rt_tile = TileMap.from_dict(game.sim.level.tilemap.to_dict())
    assert rt_tile.solid == game.sim.level.tilemap.solid


def test_skinning_gltf_root_motion_and_blendspace(tmp_path: Path) -> None:
    game = VaultBreakGame(seed=42, skip_intro=True)
    scene = game.build_scene()

    banner = scene.find_by_id("sanctum_banner")
    tip = scene.find_by_id("banner_tip")
    assert banner is not None and banner.mesh is not None and tip is not None
    tip.transform = Transform(position=Vec3(0.0, -0.75, 0.0), rotation=Quat.identity())
    rest_deformed = skin_mesh(banner.mesh, bone_matrices(scene, banner.mesh))
    tip.transform = Transform(
        position=Vec3(0.0, -0.75, 0.0),
        rotation=Quat.from_axis_angle(Vec3(1.0, 0.0, 0.0), 0.45),
    )
    bent_deformed = skin_mesh(banner.mesh, bone_matrices(scene, banner.mesh))
    assert rest_deformed.positions[-1] != bent_deformed.positions[-1]

    gltf_path = PROJECT_DIR / GUARDIAN_GLTF_REL
    gltf_res = load_gltf(gltf_path)
    assert len(gltf_res.meshes) >= 1
    assert gltf_res.node_count >= 2
    prefab_lib = PrefabLibrary(tmp_path / "prefabs", registry=game.assets)
    prefab = import_gltf_prefab(gltf_path, game.assets, prefab_lib, name="guardian")
    assert prefab.name == "guardian"

    sweeper = scene.find_by_id("sweeper_container")
    assert sweeper is not None
    x0 = sweeper.transform.position.x
    for _ in range(15):
        game.update(FIXED_STEP, ActionState())
    assert sweeper.transform.position.x > x0

    m_idle = build_sentinel_state_machine()
    m_idle.set_parameter("speed", 0.0)
    pose_idle = m_idle.advance(0.2)

    m_chase = build_sentinel_state_machine()
    m_chase.set_parameter("speed", 3.8)
    pose_chase = m_chase.advance(0.2)
    assert pose_idle["sentinel_ring"].position != pose_chase["sentinel_ring"].position


def test_culling_instancing_merge_history_and_audit_trail() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True)
    scene = game.build_scene()

    visible = cull_scene(scene, 960, 540)
    assert culling_enabled(scene) is True
    assert len(visible) > 0

    inst = plan_instanced(scene)
    assert inst["saved_calls"] >= 1
    merged = merge_batches(scene)
    assert merged["merged_calls"] >= 1

    history = History(capacity=4)
    history.push({"step": 1})
    history.push({"step": 2})
    assert history.can_undo is True
    assert history.undo() == {"step": 1}
    assert history.can_redo is True
    assert history.redo() == {"step": 2}

    before = scene_to_dict(scene, game.assets)
    guardian = scene.find_by_id("vault_guardian")
    assert guardian is not None
    guardian.transform = Transform(position=Vec3(9.0, 0.0, 9.0))
    after = scene_to_dict(scene, game.assets)
    diff = diff_scene_documents(before, after)
    assert diff["has_changes"] is True

    trail = AuditTrail()
    trail.record("step_one", {"floor": 1})
    trail.record("step_two", {"floor": 2})
    assert trail.verify() is True
    trail.entries[0]["payload"]["floor"] = 99
    assert trail.verify() is False

    obs_a = observe(VaultBreakGame(seed=42, skip_intro=True, persist=False), frames=2)
    obs_b = observe(VaultBreakGame(seed=42, skip_intro=True, persist=False), frames=2)
    assert obs_a["hash"] == obs_b["hash"]


def test_camera_rig_overlay_excluded_from_picking_and_batches() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True)
    scene = game.build_scene()
    cam = scene.camera
    # Probe right down the scanner viewmodel offset direction; overlay must be skipped.
    overlay_hit = raycast_scene(
        scene, Ray(cam.position, (cam.forward() + cam.right() * 0.4).normalized())
    )
    if overlay_hit is not None:
        node = scene.find_by_id(overlay_hit.node_id)
        assert node is not None
        assert node.layer != OVERLAY_LAYER

    batches = plan_batches(scene)
    assert batches["overlay_calls"] >= 2
    assert (PROJECT_DIR / "keystone.json").is_file()
