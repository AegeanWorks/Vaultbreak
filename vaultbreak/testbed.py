"""Unified JSON-safe Keystone subsystem testbed report for VaultBreak."""

from __future__ import annotations

from typing import Any

from keystone._version import __version__ as KEYSTONE_VERSION
from keystone.audio import audio_report
from keystone.batch import plan_batches
from keystone.camera_path import camera_path_player_report
from keystone.camera_shaker import camera_shaker_report
from keystone.content import material_digest, mesh_digest
from keystone.math3d import Vec3
from keystone.nav_agent import nav_agent_report
from keystone.particles import particles_report
from keystone.pathfinding import find_path, path_report
from keystone.picking import hit_report
from keystone.scene import OVERLAY_LAYER
from keystone.schema_diff import current_versions
from keystone.steering import Agent, seek, steering_report
from keystone.tilemap import tilemap_report

from vaultbreak.profile import SCHEMA_VERSION as PROFILE_SCHEMA_VERSION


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
    floor_asset = game.assets.get("mesh.vault_tilemap")
    relic_mat_asset = game.assets.get("material.relic_gold")

    report: dict[str, object] = {
        "engine_version": KEYSTONE_VERSION,
        "schema_versions": current_versions(),
        "tilemap": tilemap_report(level.tilemap),
        "broadphase": {
            "proxies": len(sim.broadphase),
            "cell_size": sim.broadphase.cell_size,
        },
        "triggers": {
            "active": sorted(sim.triggers.active),
        },
        "picking": hit_report(game.last_crosshair_hit),
        "navigation": {
            "sample_route": path_report(sample_route),
            "nav_agents": [nav_agent_report(s.agent) for s in sim.sentinels],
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
            "outcome": sim.outcome,
            "score": sim.score,
        },
    }
    report["sources"] = sorted(report.keys())
    return report
