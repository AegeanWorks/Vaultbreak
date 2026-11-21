"""Procedural OBJ/PNG/glTF assets, skinned meshes, MaterialGraph, Prefabs, and Keystone libraries."""

from __future__ import annotations

import base64
import json
import math
import struct
from pathlib import Path

from keystone.animation_library import AnimationLibrary
from keystone.assets import AssetRegistry
from keystone.camera_path import CameraKey, CameraPath
from keystone.camera_path_library import CameraPathLibrary
from keystone.geometry import Material, MeshData
from keystone.gltf import load_gltf
from keystone.material_graph import MaterialGraph, MaterialGraphNode
from keystone.material_library import MaterialLibrary
from keystone.math3d import Mat4, Vec3
from keystone.mesh_builder import MeshBuilder
from keystone.nav_authoring import write_navgrid
from keystone.obj_loader import load_obj
from keystone.png import write_png
from keystone.prefab import Prefab
from keystone.prefab_library import PrefabLibrary
from keystone.primitives import cube, cylinder
from keystone.project import PROJECT_FILE, ProjectManifest, save_project
from keystone.scene import DirectionalLight, Node, PointLight, Scene, Transform
from keystone.scene_library import SceneLibrary
from keystone.state_machine_library import StateMachineLibrary
from keystone.texture import TextureData

from vaultbreak.anim import (
    BeaconPulseComponent,
    RelicBobComponent,
    build_sentinel_clips,
    build_sentinel_state_machine,
)
from vaultbreak.level import VaultLevel
from vaultbreak.sim import CAMERA_HALF_ANGLE_RAD, VISION_HALF_ANGLE_RAD

PROJECT_DIR = Path(__file__).resolve().parents[1]
# Base radius of the vision-cone wedge; games scale it per difficulty.
VISION_CONE_BASE_RADIUS = 8.0
PEDESTAL_OBJ_REL = "assets/relic_pedestal.obj"
VAULT_TILE_PNG_REL = "assets/vault_tile.png"
GUARDIAN_GLTF_REL = "assets/vault_guardian.gltf"


def _pedestal_obj_text() -> str:
    """Generate a clean octagonal stone pedestal OBJ with UVs and normals."""
    lines = ["# VaultBreak octagonal relic pedestal"]
    sides = 8
    bottom_r = 0.56
    top_r = 0.42
    height = 0.72
    ring_bottom: list[Vec3] = []
    ring_top: list[Vec3] = []
    for i in range(sides):
        angle = (math.tau * i) / sides
        c, s = math.cos(angle), math.sin(angle)
        ring_bottom.append(Vec3(c * bottom_r, 0.0, s * bottom_r))
        ring_top.append(Vec3(c * top_r, height, s * top_r))

    for pt in ring_bottom:
        lines.append(f"v {pt.x:.6f} {pt.y:.6f} {pt.z:.6f}")
    for pt in ring_top:
        lines.append(f"v {pt.x:.6f} {pt.y:.6f} {pt.z:.6f}")
    lines.append(f"v 0.000000 {height:.6f} 0.000000")
    lines.append("v 0.000000 0.000000 0.000000")

    lines.append("vt 0.0 0.0")
    lines.append("vt 1.0 0.0")
    lines.append("vt 1.0 1.0")
    lines.append("vt 0.0 1.0")
    lines.append("vt 0.5 0.5")

    lines.append("vn 0.0 1.0 0.0")
    lines.append("vn 0.0 -1.0 0.0")
    for i in range(sides):
        angle = (math.tau * (i + 0.5)) / sides
        lines.append(f"vn {math.cos(angle):.6f} 0.120000 {math.sin(angle):.6f}")

    top_center = sides * 2 + 1
    bot_center = sides * 2 + 2
    for i in range(sides):
        nxt = (i + 1) % sides
        b0 = i + 1
        b1 = nxt + 1
        t0 = sides + i + 1
        t1 = sides + nxt + 1
        side_vn = 3 + i
        lines.append(f"f {b0}/1/{side_vn} {b1}/2/{side_vn} {t1}/3/{side_vn}")
        lines.append(f"f {b0}/1/{side_vn} {t1}/3/{side_vn} {t0}/4/{side_vn}")
        lines.append(f"f {top_center}/5/1 {t0}/4/1 {t1}/3/1")
        lines.append(f"f {bot_center}/5/2 {b1}/2/2 {b0}/1/2")
    return "\n".join(lines) + "\n"


def _guardian_gltf_text() -> str:
    """Generate a valid glTF 2.0 monument asset with embedded binary buffer."""
    positions = (
        (-0.32, 0.0, -0.32),
        (0.32, 0.0, -0.32),
        (0.32, 0.0, 0.32),
        (-0.32, 0.0, 0.32),
        (-0.18, 0.72, -0.18),
        (0.18, 0.72, -0.18),
        (0.18, 0.72, 0.18),
        (-0.18, 0.72, 0.18),
        (0.0, 1.08, 0.0),
    )
    indices = (
        0, 2, 1, 0, 3, 2,
        0, 1, 5, 0, 5, 4,
        1, 2, 6, 1, 6, 5,
        2, 3, 7, 2, 7, 6,
        3, 0, 4, 3, 4, 7,
        4, 5, 8, 5, 6, 8,
        6, 7, 8, 7, 4, 8,
    )
    pos_bytes = b"".join(struct.pack("<3f", *pt) for pt in positions)
    idx_bytes = b"".join(struct.pack("<H", idx) for idx in indices)
    pad_len = (4 - (len(idx_bytes) % 4)) % 4
    buffer_bytes = pos_bytes + idx_bytes + (b"\x00" * pad_len)
    uri = "data:application/octet-stream;base64," + base64.b64encode(buffer_bytes).decode("ascii")

    document = {
        "asset": {"version": "2.0", "generator": "VaultBreak procedural glTF"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [
            {"name": "vault_guardian_base", "mesh": 0, "children": [1]},
            {
                "name": "vault_guardian_crest",
                "mesh": 0,
                "translation": [0.0, 0.92, 0.0],
                "scale": [0.48, 0.48, 0.48],
            },
        ],
        "materials": [
            {
                "name": "guardian_bronze",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.88, 0.68, 0.24, 1.0],
                    "metallicFactor": 0.8,
                    "roughnessFactor": 0.28,
                },
                "emissiveFactor": [0.16, 0.11, 0.02],
            }
        ],
        "meshes": [
            {
                "name": "guardian_obelisk",
                "primitives": [
                    {
                        "attributes": {"POSITION": 0},
                        "indices": 1,
                        "material": 0,
                        "mode": 4,
                    }
                ],
            }
        ],
        "buffers": [{"uri": uri, "byteLength": len(buffer_bytes)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes), "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_bytes), "byteLength": len(idx_bytes), "target": 34963},
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(positions),
                "type": "VEC3",
                "min": [-0.32, 0.0, -0.32],
                "max": [0.32, 1.08, 0.32],
            },
            {
                "bufferView": 1,
                "componentType": 5123,
                "count": len(indices),
                "type": "SCALAR",
            },
        ],
    }
    return json.dumps(document, indent=2) + "\n"


def build_skinned_banner_mesh() -> MeshData:
    """Build a 2-bone skinned double-sided Sanctum banner MeshData."""
    positions = (
        (-0.42, 0.0, 0.0),
        (0.42, 0.0, 0.0),
        (-0.40, -0.75, 0.0),
        (0.40, -0.75, 0.0),
        (-0.30, -1.55, 0.0),
        (0.30, -1.55, 0.0),
        (0.0, -1.78, 0.0),
    )
    normals = ((0.0, 0.0, 1.0),) * len(positions)
    uvs = (
        (0.0, 0.0),
        (1.0, 0.0),
        (0.0, 0.5),
        (1.0, 0.5),
        (0.1, 0.88),
        (0.9, 0.88),
        (0.5, 1.0),
    )
    indices = (
        0, 2, 1, 1, 2, 3,
        2, 4, 3, 3, 4, 5,
        4, 6, 5,
        # Back-facing triangles so banner is visible from both sides of the Sanctum Gate
        0, 1, 2, 1, 3, 2,
        2, 3, 4, 3, 5, 4,
        4, 5, 6,
    )
    joints = ((0, 1),) * len(positions)
    weights = (
        (1.0, 0.0),
        (1.0, 0.0),
        (0.55, 0.45),
        (0.55, 0.45),
        (0.1, 0.9),
        (0.1, 0.9),
        (0.0, 1.0),
    )
    skin_joints = ("banner_root", "banner_tip")
    inv_root = Mat4.identity().m
    inv_tip = Mat4.translation(0.0, 0.75, 0.0).m
    return MeshData(
        positions=positions,
        normals=normals,
        uvs=uvs,
        indices=indices,
        joints=joints,
        weights=weights,
        skin_joints=skin_joints,
        skin_inverse_bind=(inv_root, inv_tip),
    )


def build_archway_mesh() -> MeshData:
    """Build a stone doorway archway using MeshBuilder."""
    builder = MeshBuilder()
    trim = (0.44, 0.49, 0.58)
    cap = (0.62, 0.54, 0.32)
    builder.add_box(-0.92, 1.55, 0.0, 0.24, 3.1, 0.36, trim)
    builder.add_box(0.92, 1.55, 0.0, 0.24, 3.1, 0.36, trim)
    builder.add_box(0.0, 3.05, 0.0, 2.08, 0.36, 0.42, cap)
    return builder.build()


def build_gold_pile_mesh() -> MeshData:
    """Build a stacked bullion stash using MeshBuilder."""
    builder = MeshBuilder()
    gold = (0.98, 0.80, 0.22)
    bright = (1.0, 0.90, 0.42)
    builder.add_box(-0.14, 0.12, 0.06, 0.22, 0.14, 0.42, gold)
    builder.add_box(0.14, 0.12, -0.04, 0.22, 0.14, 0.42, gold)
    builder.add_box(0.0, 0.26, 0.0, 0.24, 0.14, 0.40, bright)
    return builder.build()


def build_relic_meshes() -> tuple[MeshData, MeshData, MeshData]:
    """Return distinct procedural meshes for Golden Idol, Azure Prism, Crimson Core."""
    idol_builder = MeshBuilder()
    idol_builder.add_box(0.0, -0.08, 0.0, 0.34, 0.20, 0.34, (0.98, 0.78, 0.24))
    idol_builder.add_box(0.0, 0.10, 0.0, 0.22, 0.22, 0.22, (1.0, 0.88, 0.42))
    idol_builder.add_box(0.0, 0.26, 0.0, 0.30, 0.08, 0.12, (1.0, 0.94, 0.62))

    prism_builder = MeshBuilder()
    prism_builder.add_box(0.0, 0.0, 0.0, 0.24, 0.48, 0.24, (0.28, 0.86, 1.0))
    prism_builder.add_box(0.0, 0.0, 0.0, 0.38, 0.12, 0.38, (0.58, 0.95, 1.0))

    core_builder = MeshBuilder()
    core_builder.add_box(0.0, 0.0, 0.0, 0.34, 0.34, 0.34, (0.98, 0.28, 0.30))
    core_builder.add_box(0.0, 0.0, 0.0, 0.44, 0.10, 0.44, (1.0, 0.66, 0.24))

    return idol_builder.build(), prism_builder.build(), core_builder.build()


def build_vision_cone_mesh(
    radius: float = VISION_CONE_BASE_RADIUS,
    half_angle_rad: float = VISION_HALF_ANGLE_RAD,
) -> MeshData:
    """Build a floor wedge matching the sentinel detection cone (base range)."""
    segments = 6
    positions: list[tuple[float, float, float]] = [(0.0, 0.04, 0.0)]
    for i in range(segments + 1):
        t = i / segments
        angle = -half_angle_rad + (2.0 * half_angle_rad * t)
        x = math.sin(angle) * radius
        z = -math.cos(angle) * radius
        positions.append((x, 0.04, z))
    normals = ((0.0, 1.0, 0.0),) * len(positions)
    uvs = ((0.5, 0.5),) * len(positions)
    indices: list[int] = []
    for i in range(1, segments + 1):
        indices.extend((0, i + 1, i))
    return MeshData(
        positions=tuple(positions),
        normals=normals,
        uvs=uvs,
        indices=tuple(indices),
    )


def build_camera_cone_mesh() -> MeshData:
    """Build the narrower floor wedge that matches camera detection cones."""
    return build_vision_cone_mesh(
        radius=VISION_CONE_BASE_RADIUS, half_angle_rad=CAMERA_HALF_ANGLE_RAD
    )


def build_camera_mesh() -> MeshData:
    """Build a compact security camera housing + lens barrel via MeshBuilder."""
    builder = MeshBuilder()
    builder.add_box(0.0, 0.0, 0.0, 0.34, 0.24, 0.42, (0.24, 0.28, 0.36))
    builder.add_box(0.0, -0.02, -0.26, 0.16, 0.14, 0.18, (0.92, 0.24, 0.48))
    return builder.build()


def build_terminal_mesh() -> MeshData:
    """Build a security override terminal kiosk via MeshBuilder."""
    builder = MeshBuilder()
    builder.add_box(0.0, 0.48, 0.0, 0.72, 0.96, 0.56, (0.20, 0.24, 0.32))
    builder.add_box(0.0, 1.08, 0.06, 0.68, 0.34, 0.46, (0.28, 0.34, 0.44))
    return builder.build()


def build_platform_mesh() -> MeshData:
    """Build a steel hover shuttle platform mesh via MeshBuilder."""
    builder = MeshBuilder()
    builder.add_box(0.0, 0.0, 0.0, 1.70, 0.24, 1.70, (0.26, 0.38, 0.52))
    builder.add_box(0.0, 0.04, 0.0, 1.40, 0.20, 1.40, (0.34, 0.72, 0.88))
    return builder.build()


def build_hud_emblem_texture() -> TextureData:
    """Build a deterministic 24x24 RGBA8 VaultBreak crest for ``Canvas.image``."""
    size = 24
    pixels = bytearray(size * size * 4)
    center = (size - 1) * 0.5
    for y in range(size):
        for x in range(size):
            dx = abs(x - center)
            dy = abs(y - center)
            offset = (y * size + x) * 4
            # Beveled octagon silhouette with transparent corners.
            if dx + dy > 16.5 or max(dx, dy) > 10.5:
                pixels[offset : offset + 4] = b"\x00\x00\x00\x00"
            elif dx + dy > 14.5 or max(dx, dy) >= 9.4:
                # Outer gold crest rim.
                pixels[offset : offset + 4] = b"\xfa\xd1\x48\xff"
            elif dx + dy <= 5.2:
                # Inner cyan diamond vault core.
                pixels[offset : offset + 4] = b"\x4c\xe4\xf8\xff"
            elif 6.2 < dx + dy <= 7.6:
                # Crisp dark accent outline around core.
                pixels[offset : offset + 4] = b"\x0c\x14\x22\xff"
            else:
                # Deep midnight shield body.
                pixels[offset : offset + 4] = b"\x16\x26\x40\xff"
    return TextureData(width=size, height=size, rgba=bytes(pixels), name="vaultbreak_emblem")


def ensure_source_assets(project_dir: Path = PROJECT_DIR) -> tuple[Path, Path, Path]:
    """Ensure ``.obj``, ``.png``, and ``.gltf`` assets exist on disk."""
    obj_path = project_dir / PEDESTAL_OBJ_REL
    png_path = project_dir / VAULT_TILE_PNG_REL
    gltf_path = project_dir / GUARDIAN_GLTF_REL
    obj_path.parent.mkdir(parents=True, exist_ok=True)
    if not obj_path.is_file():
        obj_path.write_text(_pedestal_obj_text(), encoding="utf-8")
    if not png_path.is_file():
        tex = TextureData.pattern(
            "panel",
            size=64,
            dark=(0.14, 0.17, 0.23),
            light=(0.24, 0.29, 0.38),
            seed=42,
            name="vault_tile",
        )
        write_png(png_path, tex.width, tex.height, tex.rgba, flip_vertical=False)
    if not gltf_path.is_file():
        gltf_path.write_text(_guardian_gltf_text(), encoding="utf-8")
    return obj_path, png_path, gltf_path


def build_relic_material_graph() -> MaterialGraph:
    """Build a declarative PBR MaterialGraph for VaultBreak's relic crystals."""
    return MaterialGraph(
        nodes=(
            MaterialGraphNode("gold", "color", params=(("color", (0.98, 0.78, 0.24)),)),
            MaterialGraphNode("amber", "color", params=(("color", (1.0, 0.88, 0.42)),)),
            MaterialGraphNode("tint", "mix", params=(("factor", 0.35),), inputs=("gold", "amber")),
            MaterialGraphNode(
                "micro",
                "checker",
                params=(
                    ("size", 32),
                    ("cell", 8),
                    ("dark", (0.88, 0.72, 0.28)),
                    ("light", (1.0, 0.94, 0.62)),
                    ("name", "relic_foil"),
                ),
            ),
            MaterialGraphNode("spec", "float", params=(("value", 0.85),)),
            MaterialGraphNode("metal", "float", params=(("value", 0.78),)),
            MaterialGraphNode("rough", "float", params=(("value", 0.22),)),
            MaterialGraphNode(
                "relic_pbr",
                "pbr",
                params=(("emissive", (0.32, 0.22, 0.04)),),
                inputs=("tint", "micro", "spec", "metal", "rough"),
            ),
        ),
        output="relic_pbr",
    )


def build_relic_prefab(
    pedestal_mesh: MeshData,
    crystal_mesh: MeshData,
    halo_mesh: MeshData,
    pedestal_mat: Material,
    crystal_mat: Material,
    halo_mat: Material,
) -> Prefab:
    """Build a reusable 3-node relic prefab with a RelicBobComponent."""
    pedestal = Node(
        "relic_pedestal",
        id="relic_pedestal",
        mesh=pedestal_mesh,
        material=pedestal_mat,
        tags={"relic", "pedestal"},
    )
    crystal = Node(
        "relic_crystal",
        id="relic_crystal",
        transform=Transform(position=Vec3(0.0, 1.05, 0.0)),
        mesh=crystal_mesh,
        material=crystal_mat,
        tags={"relic", "pickup"},
    )
    crystal.add_component(RelicBobComponent(base_y=1.05))
    halo = Node(
        "relic_halo",
        id="relic_halo",
        transform=Transform(position=Vec3(0.0, 0.04, 0.0), scale=Vec3(1.15, 0.08, 1.15)),
        mesh=halo_mesh,
        material=halo_mat,
        tags={"relic", "marker"},
    )
    return Prefab.from_nodes((pedestal, crystal, halo), name="relic")


def build_intro_camera_path(level: VaultLevel) -> CameraPath:
    """Build the 2.0-second vault flyover camera path into player spawn."""
    spawn_eye = level.world_center(level.player_spawn, 1.55)
    return CameraPath(
        (
            CameraKey.look_at(
                0.0,
                Vec3(16.0, 11.0, 21.5),
                Vec3(14.0, 0.8, 9.0),
                fov_y=64.0,
            ),
            CameraKey.look_at(
                1.0,
                Vec3(8.5, 4.2, 19.0),
                Vec3(6.0, 1.2, 13.0),
                fov_y=62.0,
            ),
            CameraKey.from_view(
                2.0,
                spawn_eye,
                0.0,
                0.0,
                fov_y=60.0,
            ),
        )
    )


def register_shared_assets(
    registry: AssetRegistry,
    level: VaultLevel,
    project_dir: Path = PROJECT_DIR,
) -> dict[str, object]:
    """Register VaultBreak meshes, textures, and materials in ``registry``."""
    obj_path, png_path, gltf_path = ensure_source_assets(project_dir)
    registry.register_file("project:assets/relic_pedestal.obj", obj_path, replace=True)
    registry.register_file("project:assets/vault_tile.png", png_path, replace=True)
    gltf_import = load_gltf(gltf_path, registry=registry)
    # Also publish the guardian's meshes/materials under the named keys the
    # shipped vault_guardian.kprefab references, so that prefab is loadable
    # by the editor and any library consumer.
    for index, mesh in enumerate(gltf_import.meshes):
        registry.register(f"gltf.vault_guardian.mesh.{index}", mesh, replace=True)
    for index, material in enumerate(gltf_import.materials):
        registry.register(f"gltf.vault_guardian.material.{index}", material, replace=True)

    pedestal_mesh = load_obj(obj_path)
    tile_tex = TextureData.from_png(png_path)
    floor_mesh = level.tilemap.mesh()
    crystal_mesh = cube(0.44)
    relic_meshes = build_relic_meshes()
    halo_mesh = cylinder(radius=0.58, height=1.0, segments=16)
    arch_mesh = build_archway_mesh()
    gold_mesh = build_gold_pile_mesh()
    banner_mesh = build_skinned_banner_mesh()
    cone_mesh = build_vision_cone_mesh()
    camera_cone_mesh = build_camera_cone_mesh()
    camera_mesh = build_camera_mesh()
    terminal_mesh = build_terminal_mesh()
    platform_mesh = build_platform_mesh()
    hud_emblem_tex = build_hud_emblem_texture()

    vault_floor_mat = Material(
        color=Vec3(0.92, 0.94, 0.98),
        texture=tile_tex,
        specular=0.25,
        roughness=0.65,
    )
    pedestal_mat = Material(
        color=Vec3(0.42, 0.46, 0.54),
        specular=0.4,
        roughness=0.45,
        metallic=0.25,
    )
    relic_gold_mat = build_relic_material_graph().evaluate(registry=registry)
    if relic_gold_mat.texture is not None:
        registry.register("texture.relic_foil", relic_gold_mat.texture, replace=True)
    halo_mat = Material(
        color=Vec3(0.95, 0.78, 0.25),
        emissive=Vec3(0.55, 0.42, 0.1),
        roughness=0.35,
    )
    sentinel_shell_mat = Material(
        color=Vec3(0.18, 0.24, 0.34),
        metallic=0.75,
        roughness=0.25,
        specular=0.8,
    )
    banner_mat = Material(
        color=Vec3(0.72, 0.16, 0.24),
        emissive=Vec3(0.24, 0.04, 0.08),
        roughness=0.65,
    )
    gold_mat = Material(
        color=Vec3(1.0, 0.84, 0.24),
        emissive=Vec3(0.32, 0.22, 0.03),
        metallic=0.85,
        roughness=0.2,
    )

    registry.register("mesh.vault_tilemap", floor_mesh, replace=True)
    registry.register("mesh.relic_pedestal", pedestal_mesh, replace=True)
    registry.register("mesh.relic_crystal", crystal_mesh, replace=True)
    registry.register("mesh.relic_halo", halo_mesh, replace=True)
    registry.register("mesh.archway", arch_mesh, replace=True)
    registry.register("mesh.gold_pile", gold_mesh, replace=True)
    registry.register("mesh.skinned_banner", banner_mesh, replace=True)
    registry.register("mesh.security_camera", camera_mesh, replace=True)
    registry.register("mesh.security_terminal", terminal_mesh, replace=True)
    registry.register("mesh.moving_platform", platform_mesh, replace=True)
    registry.register("texture.vault_tile", tile_tex, replace=True)
    registry.register("texture.hud_emblem", hud_emblem_tex, replace=True)
    registry.register("material.vault_floor", vault_floor_mat, replace=True)
    registry.register("material.pedestal", pedestal_mat, replace=True)
    registry.register("material.relic_gold", relic_gold_mat, replace=True)
    registry.register("material.relic_halo", halo_mat, replace=True)
    registry.register("material.sentinel_shell", sentinel_shell_mat, replace=True)
    registry.register("material.banner", banner_mat, replace=True)
    registry.register("material.gold", gold_mat, replace=True)

    return {
        "floor_mesh": floor_mesh,
        "pedestal_mesh": pedestal_mesh,
        "crystal_mesh": crystal_mesh,
        "relic_meshes": relic_meshes,
        "halo_mesh": halo_mesh,
        "arch_mesh": arch_mesh,
        "gold_mesh": gold_mesh,
        "banner_mesh": banner_mesh,
        "cone_mesh": cone_mesh,
        "camera_cone_mesh": camera_cone_mesh,
        "camera_mesh": camera_mesh,
        "terminal_mesh": terminal_mesh,
        "platform_mesh": platform_mesh,
        "hud_emblem_tex": hud_emblem_tex,
        "vault_floor_mat": vault_floor_mat,
        "pedestal_mat": pedestal_mat,
        "relic_gold_mat": relic_gold_mat,
        "halo_mat": halo_mat,
        "sentinel_shell_mat": sentinel_shell_mat,
        "banner_mat": banner_mat,
        "gold_mat": gold_mat,
        "gltf_path": gltf_path,
        "gltf_import": gltf_import,
    }


def ensure_project_libraries(
    project_dir: Path = PROJECT_DIR,
    level: VaultLevel | None = None,
) -> dict[str, str]:
    """Materialize ``keystone.json`` and all Keystone library artifacts."""
    from vaultbreak.level import build_vault_level

    lvl = level if level is not None else build_vault_level()
    registry = AssetRegistry()
    kit = register_shared_assets(registry, lvl, project_dir)
    component_types = {
        "RelicBobComponent": RelicBobComponent,
        "BeaconPulseComponent": BeaconPulseComponent,
    }

    manifest = ProjectManifest(
        name="vaultbreak",
        game="vaultbreak.game:VaultBreakGameLive",
        description=(
            "3D stealth relic heist and live Keystone Engine testbed: 5 floors, "
            "FloorPalette moods, BlendSpace1D/2D, CameraPose.blend, widgets+image HUD, "
            "EMP/smoke orbs, glTF/skinning, RootMotion, and replays."
        ),
        assets=(PEDESTAL_OBJ_REL, VAULT_TILE_PNG_REL, GUARDIAN_GLTF_REL),
        startup_scene=None,
    )
    save_project(project_dir, manifest)

    mat_lib = MaterialLibrary(project_dir / "materials", registry=registry)
    mat_lib.save("relic_gold", kit["relic_gold_mat"])
    mat_lib.save("vault_floor", kit["vault_floor_mat"])
    mat_lib.save("sentinel_shell", kit["sentinel_shell_mat"])

    anim_lib = AnimationLibrary(project_dir / "animations")
    for name, clip in build_sentinel_clips().items():
        anim_lib.save(f"sentinel_{name}", clip)

    sm_lib = StateMachineLibrary(project_dir / "state_machines")
    sm_lib.save("sentinel", build_sentinel_state_machine())

    path_lib = CameraPathLibrary(project_dir / "paths")
    path_lib.save("intro_flyover", build_intro_camera_path(lvl))

    relic_prefab = build_relic_prefab(
        kit["pedestal_mesh"],
        kit["crystal_mesh"],
        kit["halo_mesh"],
        kit["pedestal_mat"],
        kit["relic_gold_mat"],
        kit["halo_mat"],
    )
    prefab_lib = PrefabLibrary(
        project_dir / "prefabs",
        registry=registry,
        component_types=component_types,
    )
    prefab_lib.save("relic", relic_prefab)

    hall = Scene()
    hall.camera.position = lvl.world_center(lvl.player_spawn, 1.55)
    hall.light = DirectionalLight(
        direction=Vec3(-0.35, -1.0, -0.45).normalized(),
        color=Vec3(0.95, 0.96, 1.0),
        intensity=1.05,
    )
    hall.point_lights = [
        PointLight(
            position=lvl.world_center(cell, 1.7),
            color=Vec3(1.0, 0.85, 0.35),
            intensity=2.2,
            radius=9.0,
        )
        for cell in lvl.relic_cells
    ]
    hall.add(
        Node(
            "vault_level",
            id="vault_level",
            mesh=kit["floor_mesh"],
            material=kit["vault_floor_mat"],
            tags={"world", "tilemap"},
        )
    )
    for idx, cell in enumerate(lvl.relic_cells):
        pos = lvl.world_center(cell, 0.0)
        holder = hall.add(
            Node(
                f"relic_slot_{idx}",
                id=f"relic_slot_{idx}",
                transform=Transform(position=pos),
            )
        )
        relic_prefab.instantiate(hall, parent=holder, instance=f"relic_{idx}")

    scene_lib = SceneLibrary(
        project_dir / "scenes",
        registry=registry,
        component_types=component_types,
    )
    scene_lib.save("vault_hall", hall)

    nav_path = project_dir / "nav" / f"vault_f{lvl.floor}.navgrid.json"
    write_navgrid(nav_path, lvl.nav_grid_open)
    nav_bak = nav_path.with_name(nav_path.name + ".bak")
    if nav_bak.is_file():
        nav_bak.unlink()

    return {
        "manifest": (project_dir / PROJECT_FILE).as_posix(),
        "scene": (project_dir / "scenes" / "vault_hall.kscene").as_posix(),
        "prefab": (project_dir / "prefabs" / "relic.kprefab").as_posix(),
        "gltf": (project_dir / GUARDIAN_GLTF_REL).as_posix(),
        "navgrid": nav_path.as_posix(),
    }


def load_project_libraries(
    project_dir: Path = PROJECT_DIR,
    registry: AssetRegistry | None = None,
    component_types: dict[str, type] | None = None,
) -> dict[str, object]:
    """Open and return all six Keystone file-backed libraries for VaultBreak."""
    reg = registry if registry is not None else AssetRegistry()
    comp = (
        component_types
        if component_types is not None
        else {
            "RelicBobComponent": RelicBobComponent,
            "BeaconPulseComponent": BeaconPulseComponent,
        }
    )
    return {
        "materials": MaterialLibrary(project_dir / "materials", registry=reg),
        "animations": AnimationLibrary(project_dir / "animations"),
        "state_machines": StateMachineLibrary(project_dir / "state_machines"),
        "camera_paths": CameraPathLibrary(project_dir / "paths"),
        "prefabs": PrefabLibrary(project_dir / "prefabs", registry=reg, component_types=comp),
        "scenes": SceneLibrary(project_dir / "scenes", registry=reg, component_types=comp),
    }
