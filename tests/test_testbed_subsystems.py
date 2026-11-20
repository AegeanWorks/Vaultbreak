"""Tests verifying all 37 Keystone subsystems in the VaultBreak v3 testbed."""

from __future__ import annotations

import json
from pathlib import Path

from keystone.agents import AuditTrail, observe
from keystone.audio import audio_report, read_wav
from keystone.batch import merge_batches, plan_batches
from keystone.character import CharacterBody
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

from vaultbreak.anim import build_sentinel_state_machine
from vaultbreak.assets import (
    GUARDIAN_GLTF_REL,
    PROJECT_DIR,
    build_relic_material_graph,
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
    assert len(rep_a["sources"]) == 37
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

    updated = record_run(
        {
            "outcome": "escaped",
            "score": 2150,
            "relics_collected": 3,
            "gold_collected": 200,
            "time": 19.5,
            "floor": 4,
            "difficulty": "phantom",
            "rank": "S",
            "times_spotted": 0,
            "hits_taken": 0,
            "terminal_hacked": True,
            "emp_uses": 2,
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
    assert updated["floors_cleared"] == [4]
    assert updated["terminals_hacked"] == 1
    assert updated["emp_uses"] == 2

    # Corrupt file must be quarantined and safely fall back.
    corrupt_path = tmp_path / "corrupt_profile.json"
    corrupt_path.write_text("{not valid json", encoding="utf-8")
    recovered = load_profile(corrupt_path)
    assert recovered.quarantined is True
    assert recovered.state["runs"] == 0


def test_component_lifecycle_and_sentinel_state_machine() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True)
    scene = game.build_scene()
    crystal = scene.find_by_id("relic_inst_0:relic_crystal")
    assert crystal is not None
    y0 = crystal.transform.position.y
    for _ in range(15):
        game.lifecycle.update(FIXED_STEP)
    assert crystal.transform.position.y != y0

    machine = build_sentinel_state_machine()
    assert machine.current == "patrol"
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
    assert machine.current == "alert"
    machine.advance(0.35)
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
