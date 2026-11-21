"""Unified 43-source JSON-safe Keystone subsystem testbed report for VaultBreak."""

from __future__ import annotations

import inspect
import tempfile
from pathlib import Path
from typing import Any

from keystone._version import __version__ as KEYSTONE_VERSION
from keystone.agents import AuditTrail, observe
from keystone.audio import audio_report
from keystone.batch import merge_batches, plan_batches
from keystone.camera_path import camera_path_player_report
from keystone.camera_shaker import camera_shaker_report
from keystone.component_codec import (
    component_from_dict,
    component_to_dict,
    validate_component_types,
)
from keystone.content import material_digest, mesh_digest
from keystone.culling import cull_scene, culling_enabled
from keystone.gltf import load_gltf
from keystone.gpu.instancing import plan_instanced
from keystone.input import InputMap
from keystone.library_trash import move_to_trash, restore_from_trash, trash_entries
from keystone.nav_agent import nav_agent_report
from keystone.nav_authoring import scene_boxes
from keystone.particles import particles_report
from keystone.pathfinding import find_path, line_of_sight, path_report, smooth_path
from keystone.picking import hit_report, overlap_report
from keystone.root_motion_presenter import root_motion_presenter_report
from keystone.scene import OVERLAY_LAYER
from keystone.scene_diff import diff_scene_documents
from keystone.scene_snapshot import scene_from_dict, scene_to_dict
from keystone.schema_diff import current_versions
from keystone.skin import bone_matrices, skin_mesh
from keystone.steering import Agent, seek, steering_report
from keystone.tilemap import TileMap, tilemap_report
from keystone.ui import Canvas, HudState

from vaultbreak.anim import BeaconPulseComponent, RelicBobComponent
from vaultbreak.assets import GUARDIAN_GLTF_REL, PROJECT_DIR
from vaultbreak.profile import SCHEMA_VERSION as PROFILE_SCHEMA_VERSION


def _sprite_count(scene: Any) -> int:
    return sum(1 for node in scene.traverse() if node.sprite is not None)


def _skinning_report(scene: Any) -> dict[str, int]:
    banner_node = scene.find_by_id("sanctum_banner")
    if banner_node is None or banner_node.mesh is None:
        return {"bones": 0, "skinned_vertices": 0, "skinned_triangles": 0}
    bones = bone_matrices(scene, banner_node.mesh)
    deformed = skin_mesh(banner_node.mesh, bones)
    return {
        "bones": len(bones),
        "skinned_vertices": deformed.vertex_count(),
        "skinned_triangles": deformed.triangle_count(),
    }


def _gltf_report() -> dict[str, object]:
    gltf_res = load_gltf(PROJECT_DIR / GUARDIAN_GLTF_REL)
    return {
        "asset": GUARDIAN_GLTF_REL,
        "meshes": len(gltf_res.meshes),
        "nodes": gltf_res.node_count,
        "materials": len(gltf_res.materials),
    }


def _agents_report(game: Any, sim: Any) -> dict[str, object]:
    trail = AuditTrail()
    trail.record(
        "testbed_snapshot",
        {
            "floor": sim.floor,
            "difficulty": sim.difficulty,
            "outcome": sim.outcome,
        },
    )
    game_cls = type(game)
    init_kwargs: dict[str, Any] = {
        "seed": game.seed,
        "floor": game.floor,
        "difficulty": game.difficulty,
        "skip_intro": True,
    }
    if "persist" in inspect.signature(game_cls.__init__).parameters:
        init_kwargs["persist"] = False
    obs = observe(game_cls(**init_kwargs), frames=2)
    return {
        "audit_valid": trail.verify(),
        "audit_entries": len(trail.entries),
        "audit_hash": trail.entries[-1]["hash"],
        "observe_schema": obs["schema"],
        "observe_hash": obs["hash"],
    }


def build_testbed_report(game: Any) -> dict[str, object]:
    """Return one JSON-safe aggregate report covering every wired Keystone system."""
    scene = game.scene if game.scene is not None else game.build_scene()
    sim = game.sim
    level = sim.level

    nav_grid = level.nav_grid_open if sim.gate_open else level.nav_grid_locked
    sample_route = find_path(nav_grid, level.player_spawn, level.switch_cell, diagonal=True)

    sentinel_steering: list[dict] = []
    for sentinel in sim.sentinels:
        own = Agent(
            position=sentinel.position,
            radius=0.35,
            max_speed=sentinel.agent.speed,
        )
        target_cell = sentinel.agent.goal or sentinel.patrol_route[sentinel.patrol_index]
        target_pos = level.world_center(target_cell, sentinel.position.y)
        wish = seek(own.position, target_pos, own.max_speed)
        sentinel_steering.append(steering_report(own, wish))

    rig_nodes = scene.query(layer=OVERLAY_LAYER)
    batches = plan_batches(scene)
    instanced = plan_instanced(scene)
    merged = merge_batches(scene)
    visible_ids = cull_scene(scene, 960, 540)
    floor_asset = game.assets.get("mesh.vault_tilemap")
    relic_mat_asset = game.assets.get("material.relic_gold")

    scene_doc = scene_to_dict(scene, game.assets)
    restored_scene = scene_from_dict(scene_doc, game.assets, game.component_types)
    if game.initial_scene_snapshot is not None:
        diff = diff_scene_documents(game.initial_scene_snapshot, scene_doc)
        scene_diff_summary: dict[str, object] = {
            "schema": diff["schema"],
            "has_changes": bool(diff["has_changes"]),
            "added": len(diff["added"]),
            "removed": len(diff["removed"]),
            "changed": len(diff["changed"]),
        }
    else:
        scene_diff_summary = {
            "schema": 4,
            "has_changes": False,
            "added": 0,
            "removed": 0,
            "changed": 0,
        }

    rt_tilemap = TileMap.from_dict(level.tilemap.to_dict())
    mapping = InputMap()
    game.bind_input(mapping)
    restored_map = InputMap.from_dict(mapping.to_dict())
    nav_scene_boxes = scene_boxes(scene)

    alert_state = game.sentinel_machines[0].states["alert"] if game.sentinel_machines else None
    blend_2d = alert_state.blend_space2d if alert_state is not None else None
    blend_2d_report = blend_2d.report() if blend_2d is not None else {}
    if blend_2d is not None:
        blend_2d_report["alert_sample_nodes"] = sorted(blend_2d.sample(2.0, 1.0, 0.25).keys())

    smoothed_route = smooth_path(nav_grid, sample_route.path) if sample_route.found else ()
    los_verified = (
        all(line_of_sight(nav_grid, a, b) for a, b in zip(smoothed_route, smoothed_route[1:]))
        if len(smoothed_route) >= 2
        else bool(sample_route.found)
    )

    ui_canvas = Canvas(640, 360)
    ui_hud = HudState(
        game=game.name,
        status=game.status(),
        fps=60.0,
        frame=1,
        elapsed=round(sim.time, 3),
        width=640,
        height=360,
    )
    game.draw_ui(ui_canvas, ui_hud)

    validated_types = validate_component_types(game.component_types)
    bob_rt = component_from_dict(component_to_dict(RelicBobComponent()), validated_types)
    pulse_rt = component_from_dict(component_to_dict(BeaconPulseComponent()), validated_types)

    with tempfile.TemporaryDirectory() as tmp_trash_dir:
        trash_root = Path(tmp_trash_dir)
        sample_file = trash_root / "scratch_room.kscene"
        sample_file.write_text('{"schema": 5, "nodes": []}', encoding="utf-8")
        move_to_trash(sample_file, ".kscene")
        trashed = trash_entries(trash_root, ".kscene")
        restored_path = (
            restore_from_trash(trash_root, trashed[0]["trash"], ".kscene", lambda name: str(name))
            if trashed
            else sample_file
        )
        library_trash_summary = {
            "trashed_count": len(trashed),
            "restored_name": trashed[0]["name"] if trashed else None,
            "restored_ok": restored_path.is_file(),
        }

    report: dict[str, object] = {
        "engine_version": KEYSTONE_VERSION,
        "schema_versions": current_versions(),
        "tilemap": tilemap_report(level.tilemap),
        "tilemap_dynamic": {
            "secret_opened": level.secret_opened,
            "solid_cells": len(level.tilemap.solid),
            "roundtrip_match": rt_tilemap.solid == level.tilemap.solid,
        },
        "broadphase": {
            "proxies": len(sim.broadphase),
            "cell_size": sim.broadphase.cell_size,
        },
        "physics_extended": {
            "cameras": len(sim.cameras),
            "active_cameras": sum(1 for c in sim.cameras if c.disabled_timer <= 0.0),
            "emp_active": sim.emp_orb is not None,
            "smoke_active": sim.smoke_cloud is not None,
            "on_platform": sim.on_platform,
            "crouching": sim.crouching,
            "terminal_hacked": sim.terminal_hacked,
        },
        "triggers": {
            "active": sorted(sim.triggers.active),
        },
        "picking": hit_report(game.last_crosshair_hit),
        "scene_overlap": overlap_report(game.last_scan_overlaps),
        "navigation": {
            "sample_route": path_report(sample_route),
            "nav_agents": [nav_agent_report(s.agent) for s in sim.sentinels],
        },
        "nav_authoring": {
            "scene_boxes": len(nav_scene_boxes),
            "nav_width": level.nav_grid_open.width,
            "nav_height": level.nav_grid_open.height,
            "blocked_locked": len(level.nav_grid_locked.blocked),
            "blocked_open": len(level.nav_grid_open.blocked),
        },
        "steering": sentinel_steering,
        "camera_path": camera_path_player_report(game.intro_player),
        "camera_shaker": camera_shaker_report(game.camera_shaker),
        "camera_rig": {
            "overlay_nodes": len(rig_nodes),
            "layer": OVERLAY_LAYER,
        },
        "particles": particles_report(game.particles),
        "audio": audio_report(
            game.mixer.render(),
            voices=game.mixer.voice_count(),
            buses=dict(game.mixer.buses),
        ),
        "audio_spatial": game.audio.spatial_snapshot(sim),
        "animation_state": [machine.report() for machine in game.sentinel_machines],
        "animation_events": {
            "events_fired": game.animation_events_fired,
            "controllers": len(game.sentinel_machines) + 1,
        },
        "skinning": _skinning_report(scene),
        "gltf": _gltf_report(),
        "root_motion": (
            root_motion_presenter_report(game.sweeper_presenter)
            if game.sweeper_presenter is not None
            else {}
        ),
        "sprites": {
            "enabled": bool(scene.sprite.enabled),
            "count": _sprite_count(scene),
        },
        "culling": {
            "enabled": bool(culling_enabled(scene)),
            "visible_nodes": len(visible_ids),
        },
        "instancing": {
            "schema": instanced["schema"],
            "groups": instanced["groups"],
            "draw_calls": instanced["draw_calls"],
            "instanced_calls": instanced["instanced_calls"],
            "saved_calls": instanced["saved_calls"],
            "instances": instanced["instances"],
            "triangles": instanced["triangles"],
            "overlay_calls": instanced["overlay_calls"],
        },
        "static_merge": {
            "schema": merged["schema"],
            "groups": merged["groups"],
            "merged_calls": merged["merged_calls"],
            "saved_calls": merged["saved_calls"],
            "triangles": merged["triangles"],
            "skin_merged_calls": merged["skin_merged_calls"],
            "skin_saved_calls": merged["skin_saved_calls"],
            "overlay_calls": merged["overlay_calls"],
        },
        "scene_snapshot": {
            "schema": scene_doc["schema"],
            "nodes": len(list(restored_scene.traverse())),
            "roundtrip_ok": restored_scene.find_by_id("vault_level") is not None,
        },
        "scene_diff": scene_diff_summary,
        "history": {
            "capacity": game.scene_history.capacity,
            "count": len(game.scene_history.values()),
            "can_undo": bool(game.scene_history.can_undo),
            "can_redo": bool(game.scene_history.can_redo),
        },
        "input_contexts": {
            "contexts": restored_map.list_contexts(),
            "active": restored_map.get_context(),
            "actions": len(restored_map.list_actions()),
            "unbound": restored_map.unbound_buttons(game.actions()["buttons"]),
        },
        "agents": _agents_report(game, sim),
        "lifecycle": game.lifecycle.describe() if game.lifecycle is not None else {},
        "assets": {
            "count": len(game.assets),
            "ids": sorted(record.id for record in game.assets),
        },
        "content_digests": {
            "tilemap_mesh": mesh_digest(floor_asset.payload) if floor_asset else None,
            "relic_material": material_digest(relic_mat_asset.payload)
            if relic_mat_asset
            else None,
        },
        "batch_plan": {
            "draw_calls": batches["draw_calls"],
            "node_draws": batches["node_draws"],
            "groups": batches["groups"],
            "saved_calls": batches["saved_calls"],
            "overlay_calls": batches["overlay_calls"],
            "triangles": batches["triangles"],
        },
        "profile": {
            "schema": PROFILE_SCHEMA_VERSION,
            "persist_enabled": game.persist,
            "floor": sim.floor,
            "difficulty": sim.difficulty,
            "outcome": sim.outcome,
            "score": sim.score,
            "rank": sim.rank,
            "gold": sim.gold_collected,
        },
        "blend_space_2d": blend_2d_report,
        "camera_pose_blend": game.camera_blend_state(),
        "path_smoothing": {
            "found": sample_route.found,
            "raw_steps": max(0, len(sample_route.path) - 1),
            "smoothed_steps": max(0, len(smoothed_route) - 1),
            "los_verified": los_verified,
        },
        "ui_widgets_and_images": {
            "quads": len(ui_canvas.quads),
            "images": len(ui_canvas.images),
            "labels": len(ui_canvas.text_elements),
            "has_emblem": len(ui_canvas.images) > 0,
        },
        "component_codec": {
            "registered": sorted(validated_types or ()),
            "bob_roundtrip_ok": isinstance(bob_rt, RelicBobComponent),
            "pulse_roundtrip_ok": isinstance(pulse_rt, BeaconPulseComponent),
        },
        "library_trash": library_trash_summary,
    }
    report["sources"] = sorted(report.keys())
    return report
