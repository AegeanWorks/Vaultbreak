"""Tests verifying every wired Keystone subsystem in the VaultBreak testbed."""

from __future__ import annotations

import json
from pathlib import Path

from keystone.audio import audio_report
from keystone.batch import plan_batches
from keystone.character import CharacterBody
from keystone.content import material_digest, mesh_digest
from keystone.math3d import Vec3
from keystone.physics import Ray
from keystone.picking import raycast_scene
from keystone.replay import FIXED_STEP
from keystone.scene import OVERLAY_LAYER

from vaultbreak.anim import build_sentinel_state_machine
from vaultbreak.assets import (
    PROJECT_DIR,
    build_relic_material_graph,
    ensure_project_libraries,
    load_project_libraries,
)
from vaultbreak.game import VaultBreakGame
from vaultbreak.profile import load_profile, record_run
from vaultbreak.sim import PLAYER_HALF


def test_testbed_report_reflective_coverage_and_determinism() -> None:
    expected_keys = {
        "engine_version",
        "schema_versions",
        "tilemap",
        "broadphase",
        "triggers",
        "picking",
        "navigation",
        "steering",
        "camera_path",
        "camera_shaker",
        "camera_rig",
        "particles",
        "audio",
        "audio_spatial",
        "animation_state",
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
    assert libs["state_machines"].load("sentinel").current == "patrol"
    assert libs["camera_paths"].load("intro_flyover").duration == 2.0
    assert libs["prefabs"].load("relic").name == "relic"
    loaded_scene = libs["scenes"].load("vault_hall")
    assert loaded_scene.find_by_id("vault_level") is not None

    graph_mat = build_relic_material_graph().evaluate(registry=game.assets)
    assert graph_mat.metallic > 0.5
    assert graph_mat.emissive.x > 0.0


def test_asset_registry_files_and_content_digests() -> None:
    game = VaultBreakGame()
    game.build_scene()
    assert game.assets.get("project:assets/relic_pedestal.obj") is not None
    assert game.assets.get("project:assets/vault_tile.png") is not None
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


def test_profile_versioned_store_migration_and_quarantine(tmp_path: Path) -> None:
    save_path = tmp_path / "profile.json"
    # Schema 1 legacy payload should migrate cleanly to schema 2.
    v1_doc = {"schema": 1, "data": {"runs": 3, "escapes": 1, "best_score": 900}}
    save_path.write_text(json.dumps(v1_doc), encoding="utf-8")
    loaded = load_profile(save_path)
    assert loaded.migrated is True
    assert loaded.state["runs"] == 3
    assert loaded.state["total_relics"] == 0

    updated = record_run(
        {"outcome": "escaped", "score": 1650, "relics_collected": 3, "time": 21.5},
        save_path,
    )
    assert updated["runs"] == 4
    assert updated["escapes"] == 2
    assert updated["best_score"] == 1650
    assert updated["total_relics"] == 3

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
    machine.set_parameter("alertness", 0.0)
    machine.advance(0.25)
    assert machine.current == "alert"
    machine.advance(0.35)
    assert machine.current == "patrol"


def test_camera_rig_overlay_excluded_from_picking_and_batches() -> None:
    game = VaultBreakGame(seed=42, skip_intro=True)
    scene = game.build_scene()
    cam = scene.camera
    # Probe right down the scanner viewmodel offset direction; overlay must be skipped.
    overlay_hit = raycast_scene(scene, Ray(cam.position, (cam.forward() + cam.right() * 0.4).normalized()))
    if overlay_hit is not None:
        node = scene.find_by_id(overlay_hit.node_id)
        assert node is not None
        assert node.layer != OVERLAY_LAYER

    batches = plan_batches(scene)
    assert batches["overlay_calls"] >= 2
    assert (PROJECT_DIR / "keystone.json").is_file()
