"""Procedural assets, MaterialGraph, Prefabs, CameraPath, and Keystone libraries."""

from __future__ import annotations

import math
from pathlib import Path

from keystone.animation_library import AnimationLibrary
from keystone.assets import AssetRegistry
from keystone.camera_path import CameraKey, CameraPath
from keystone.camera_path_library import CameraPathLibrary
from keystone.geometry import Material, MeshData
from keystone.material_graph import MaterialGraph, MaterialGraphNode
from keystone.material_library import MaterialLibrary
from keystone.math3d import Vec3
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
    RelicBobComponent,
    build_sentinel_clips,
    build_sentinel_state_machine,
)
from vaultbreak.level import VaultLevel

PROJECT_DIR = Path(__file__).resolve().parents[1]
PEDESTAL_OBJ_REL = "assets/relic_pedestal.obj"
VAULT_TILE_PNG_REL = "assets/vault_tile.png"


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


def ensure_source_assets(project_dir: Path = PROJECT_DIR) -> tuple[Path, Path]:
    """Ensure ``assets/relic_pedestal.obj`` and ``assets/vault_tile.png`` exist."""
    obj_path = project_dir / PEDESTAL_OBJ_REL
    png_path = project_dir / VAULT_TILE_PNG_REL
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
    return obj_path, png_path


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
    obj_path, png_path = ensure_source_assets(project_dir)
    registry.register_file("project:assets/relic_pedestal.obj", obj_path, replace=True)
    registry.register_file("project:assets/vault_tile.png", png_path, replace=True)

    pedestal_mesh = load_obj(obj_path)
    tile_tex = TextureData.from_png(png_path)
    floor_mesh = level.tilemap.mesh()
    crystal_mesh = cube(0.44)
    halo_mesh = cylinder(radius=0.58, height=1.0, segments=16)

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

    registry.register("mesh.vault_tilemap", floor_mesh, replace=True)
    registry.register("mesh.relic_pedestal", pedestal_mesh, replace=True)
    registry.register("mesh.relic_crystal", crystal_mesh, replace=True)
    registry.register("mesh.relic_halo", halo_mesh, replace=True)
    registry.register("texture.vault_tile", tile_tex, replace=True)
    registry.register("material.vault_floor", vault_floor_mat, replace=True)
    registry.register("material.pedestal", pedestal_mat, replace=True)
    registry.register("material.relic_gold", relic_gold_mat, replace=True)
    registry.register("material.relic_halo", halo_mat, replace=True)
    registry.register("material.sentinel_shell", sentinel_shell_mat, replace=True)

    return {
        "floor_mesh": floor_mesh,
        "pedestal_mesh": pedestal_mesh,
        "crystal_mesh": crystal_mesh,
        "halo_mesh": halo_mesh,
        "vault_floor_mat": vault_floor_mat,
        "pedestal_mat": pedestal_mat,
        "relic_gold_mat": relic_gold_mat,
        "halo_mat": halo_mat,
        "sentinel_shell_mat": sentinel_shell_mat,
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
    component_types = {"RelicBobComponent": RelicBobComponent}

    manifest = ProjectManifest(
        name="vaultbreak",
        game="vaultbreak.game:VaultBreakGame",
        description=(
            "3D relic heist game and live subsystem testbed for the Keystone 3D engine."
        ),
        assets=(PEDESTAL_OBJ_REL, VAULT_TILE_PNG_REL),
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

    return {
        "manifest": (project_dir / PROJECT_FILE).as_posix(),
        "scene": (project_dir / "scenes" / "vault_hall.kscene").as_posix(),
        "prefab": (project_dir / "prefabs" / "relic.kprefab").as_posix(),
    }


def load_project_libraries(
    project_dir: Path = PROJECT_DIR,
    registry: AssetRegistry | None = None,
    component_types: dict[str, type] | None = None,
) -> dict[str, object]:
    """Open and return all six Keystone file-backed libraries for VaultBreak."""
    reg = registry if registry is not None else AssetRegistry()
    comp = component_types if component_types is not None else {"RelicBobComponent": RelicBobComponent}
    return {
        "materials": MaterialLibrary(project_dir / "materials", registry=reg),
        "animations": AnimationLibrary(project_dir / "animations"),
        "state_machines": StateMachineLibrary(project_dir / "state_machines"),
        "camera_paths": CameraPathLibrary(project_dir / "paths"),
        "prefabs": PrefabLibrary(project_dir / "prefabs", registry=reg, component_types=comp),
        "scenes": SceneLibrary(project_dir / "scenes", registry=reg, component_types=comp),
    }
