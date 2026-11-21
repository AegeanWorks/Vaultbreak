"""VaultBreak v3 GameModule adapter connecting VaultSim to Keystone Engine."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

from keystone.animation import apply_pose
from keystone.assets import AssetRegistry
from keystone.camera import PerspectiveCamera
from keystone.camera_path import CameraKey, CameraPathPlayer, CameraPose
from keystone.camera_rig import CameraRig
from keystone.camera_shake import CameraShake
from keystone.camera_shaker import CameraShaker
from keystone.geometry import Material
from keystone.history import History
from keystone.input import ActionState, InputMap
from keystone.lifecycle import ComponentRuntime
from keystone.math3d import Quat, Vec3
from keystone.particles import Emitter, ParticleSystem
from keystone.physics import Ray, Sphere
from keystone.picking import SceneHit, SceneOverlap, overlap_scene, raycast_scene
from keystone.primitives import cube, cylinder, sphere
from keystone.root_motion_presenter import RootMotionPresenter
from keystone.scene import (
    BloomSettings,
    DirectionalLight,
    Node,
    PointLight,
    PostSettings,
    Scene,
    ShadowSettings,
    Sprite,
    SpriteSettings,
    Transform,
)
from keystone.scene_snapshot import scene_to_dict
from keystone.texture import TextureData
from keystone.ui import Canvas, HudState, MenuItem

from vaultbreak.anim import (
    BeaconPulseComponent,
    RelicBobComponent,
    build_sentinel_state_machine,
    build_sweeper_root_motion,
    build_world_animator,
)
from vaultbreak.assets import (
    VISION_CONE_BASE_RADIUS,
    build_hud_emblem_texture,
    build_intro_camera_path,
    build_relic_prefab,
    register_shared_assets,
)
from vaultbreak.audio import VaultAudio
from vaultbreak.level import MAX_FLOOR, is_laser_active
from vaultbreak.music import build_alert_soundtrack_clip, build_soundtrack_clip
from vaultbreak.profile import record_run
from vaultbreak.sim import VaultSim
from vaultbreak.testbed import build_testbed_report
from vaultbreak.ui import draw_vault_hud

REPLAY_DIR = Path(__file__).resolve().parents[1] / "evidence" / "replays"
_DIFFICULTY_ORDER = ("novice", "standard", "phantom")
_SMOKE_OFFSETS = (
    Vec3(0.0, 0.9, 0.0),
    Vec3(1.15, 0.75, 0.25),
    Vec3(-1.05, 1.0, 0.75),
    Vec3(0.25, 0.85, -1.1),
)


def _clone_gltf_node(src: Node) -> Node:
    """Copy a glTF subtree so cached template nodes never get reparented out."""
    clone = Node(
        src.name,
        id=src.id,
        transform=src.transform,
        mesh=src.mesh,
        material=src.material,
        sprite=src.sprite,
        visible=src.visible,
        tags=set(src.tags),
        layer=src.layer,
    )
    for child in src.children:
        clone.add_child(_clone_gltf_node(child))
    return clone


class VaultBreakGame:
    """Keystone GameModule for VaultBreak, the 5-floor 3D stealth heist testbed."""

    name = "vaultbreak"

    def __init__(
        self,
        *,
        seed: int = 42,
        skip_intro: bool = False,
        persist: bool = False,
        floor: int = 1,
        difficulty: str = "standard",
    ) -> None:
        self.seed = int(seed)
        self.skip_intro = bool(skip_intro)
        self.persist = bool(persist)
        self.floor = int(floor)
        self.difficulty = difficulty

        self.sim = VaultSim(seed=self.seed, floor=self.floor, difficulty=self.difficulty)
        self.floor = self.sim.floor
        self.difficulty = self.sim.difficulty

        self.assets = AssetRegistry()
        self.component_types: dict[str, type] = {
            "RelicBobComponent": RelicBobComponent,
            "BeaconPulseComponent": BeaconPulseComponent,
        }
        self._shared_kit_cache: dict[str, object] | None = None
        self._hud_emblem_texture: TextureData = build_hud_emblem_texture()
        self.audio = VaultAudio()
        self.audio.set_music_factories(
            build_soundtrack_clip, build_alert_soundtrack_clip
        )
        self.mixer = self.audio.mixer
        self.animations = build_world_animator()
        self.particles = self._build_particles()
        self.sentinel_machines = [build_sentinel_state_machine() for _ in self.sim.sentinels]

        self.intro_path = build_intro_camera_path(self.sim.level)
        self.intro_player = CameraPathPlayer(self.intro_path)
        self.intro_active = not self.skip_intro
        if self.skip_intro:
            self.intro_player.seek(self.intro_path.duration)

        self.base_camera = PerspectiveCamera(
            position=self.sim.eye_position(),
            yaw=self.sim.player_yaw,
            pitch=self.sim.player_pitch,
            fov_y=60.0,
        )
        self.camera_shaker = CameraShaker(
            self.base_camera,
            CameraShake(seed=self.seed, amplitude=0.14, rotation_amplitude=0.02),
        )
        self.camera_rig: CameraRig | None = None
        self.lifecycle: ComponentRuntime | None = None
        self.sweeper_presenter: RootMotionPresenter | None = None
        self.scene: Scene | None = None
        self.scene_history = History(capacity=16)
        self.initial_scene_snapshot: dict[str, object] | None = None
        self.last_crosshair_hit: SceneHit | None = None
        self.last_scan_overlaps: tuple[SceneOverlap, ...] = ()
        self.show_minimap = True
        self.tactical_cam = False
        self._cam_blend_from: CameraPose | None = None
        self._cam_blend_t: float = 1.0
        self._cam_blend_duration: float = 0.35
        self.animation_events_fired = 0
        self._profile_recorded = False

        self._relic_holders: list[Node] = []
        self._gold_nodes: list[Node] = []
        self._laser_beam_nodes: list[Node] = []
        self._sentinel_roots: list[Node] = []
        self._sentinel_cones: list[Node] = []
        self._camera_heads: list[Node] = []
        self._camera_cones: list[Node] = []
        self._banner_tip_node: Node | None = None
        self._skinned_banner_node: Node | None = None
        self._gate_node: Node | None = None
        self._switch_lever_node: Node | None = None
        self._terminal_screen_node: Node | None = None
        self._platform_node: Node | None = None
        self._emp_orb_node: Node | None = None
        self._smoke_nodes: list[Node] = []
        self._decoy_node: Node | None = None
        self._scanner_tip_node: Node | None = None

        self._mat_tip_hidden = Material(
            color=Vec3(0.25, 0.88, 0.52),
            emissive=Vec3(0.2, 0.75, 0.42),
            roughness=0.2,
        )
        self._mat_tip_alert = Material(
            color=Vec3(0.98, 0.65, 0.18),
            emissive=Vec3(0.75, 0.45, 0.1),
            roughness=0.2,
        )
        self._mat_tip_spotted = Material(
            color=Vec3(0.98, 0.25, 0.22),
            emissive=Vec3(0.85, 0.16, 0.14),
            roughness=0.2,
        )
        self._mat_tip_cloaked = Material(
            color=Vec3(0.76, 0.44, 0.98),
            emissive=Vec3(0.65, 0.30, 0.88),
            roughness=0.2,
        )
        self._mat_switch_locked = Material(
            color=Vec3(0.20, 0.90, 0.95),
            emissive=Vec3(0.18, 0.72, 0.80),
            roughness=0.25,
        )
        self._mat_switch_open = Material(
            color=Vec3(0.25, 0.95, 0.45),
            emissive=Vec3(0.2, 0.78, 0.32),
            roughness=0.25,
        )
        self._mat_cone_patrol = Material(
            color=Vec3(0.82, 0.68, 0.22),
            emissive=Vec3(0.22, 0.18, 0.04),
            roughness=0.8,
        )
        self._mat_cone_alert = Material(
            color=Vec3(0.98, 0.58, 0.14),
            emissive=Vec3(0.45, 0.24, 0.04),
            roughness=0.6,
        )
        self._mat_cone_chase = Material(
            color=Vec3(0.98, 0.22, 0.20),
            emissive=Vec3(0.65, 0.12, 0.10),
            roughness=0.5,
        )
        self._mat_cam_cone = Material(
            color=Vec3(0.85, 0.30, 0.72),
            emissive=Vec3(0.32, 0.08, 0.24),
            roughness=0.75,
        )
        self._lantern_index: int = -1
        self._gate_anim_elapsed: float = 0.0

    @staticmethod
    def _build_particles() -> ParticleSystem:
        system = ParticleSystem(max_particles=512)
        system.add(
            Emitter(
                "sparkle",
                rate=0.0,
                lifetime=0.65,
                speed=2.8,
                spread=1.2,
                direction=Vec3(0.0, 1.0, 0.0),
                gravity=Vec3(0.0, -3.5, 0.0),
                size=0.12,
                seed=7,
            )
        )
        system.add(
            Emitter(
                "alarm",
                rate=0.0,
                lifetime=0.7,
                speed=3.4,
                spread=1.4,
                direction=Vec3(0.0, 1.0, 0.0),
                gravity=Vec3(0.0, -2.0, 0.0),
                size=0.16,
                seed=19,
            )
        )
        system.add(
            Emitter(
                "decoy",
                rate=0.0,
                lifetime=0.55,
                speed=2.2,
                spread=1.5,
                direction=Vec3(0.0, 0.8, 0.0),
                gravity=Vec3(0.0, -1.5, 0.0),
                size=0.14,
                seed=31,
            )
        )
        system.add(
            Emitter(
                "extract",
                rate=0.0,
                lifetime=0.8,
                speed=3.6,
                spread=1.0,
                direction=Vec3(0.0, 1.0, 0.0),
                gravity=Vec3(0.0, -1.0, 0.0),
                size=0.15,
                seed=43,
            )
        )
        return system

    def bind_input(self, mapping: InputMap) -> None:
        """Bind VaultBreak gameplay and tactical-context controls within Keystone GL keys."""
        mapping.bind("jump", "space")
        mapping.bind("interact", "f")
        mapping.bind("crouch", "q")
        mapping.bind("distract", "1")
        mapping.bind("scan", "2")
        mapping.bind("cloak", "3")
        mapping.bind("next_floor", "4")
        mapping.bind("emp", "5")
        mapping.bind("tactical_cam", "6")
        mapping.bind("restart", "r")
        mapping.bind("skip_intro", "j")

        # Register secondary tactical camera input context without leaving gameplay context.
        mapping.bind("tactical_cam", "6", context="tactical")
        mapping.bind("restart", "r", context="tactical")

    def actions(self) -> dict[str, object]:
        """Declare axes and buttons supported by VaultBreak."""
        return {
            "axes": ["forward", "right", "look_yaw", "look_pitch"],
            "buttons": [
                "sprint",
                "jump",
                "interact",
                "crouch",
                "distract",
                "scan",
                "cloak",
                "next_floor",
                "emp",
                "tactical_cam",
                "restart",
                "skip_intro",
            ],
        }

    def ui_actions(self) -> tuple[MenuItem, ...]:
        """Add VaultBreak actions to Keystone's built-in pause menu."""
        return (
            MenuItem("RESTART HEIST", "restart_heist", self.reset),
            MenuItem("NEXT FLOOR", "next_floor", self._next_floor),
            MenuItem("CYCLE DIFFICULTY", "cycle_difficulty", self._cycle_difficulty),
            MenuItem("TACTICAL CAM", "toggle_tactical_cam", self._toggle_tactical_cam),
            MenuItem("SKIP INTRO", "skip_intro_flyover", self._skip_intro),
            MenuItem("TOGGLE MINIMAP", "toggle_minimap", self._toggle_minimap),
            MenuItem("TOGGLE MUSIC", "toggle_music", self._toggle_music),
        )

    def _current_camera_pose(self) -> CameraPose:
        cam = self.scene.camera if self.scene is not None else self.base_camera
        key = CameraKey.from_camera(0.0, cam)
        return CameraPose(position=key.position, rotation=key.rotation, fov_y=key.fov_y)

    def _start_camera_blend(self) -> None:
        if self.scene is not None:
            self._cam_blend_from = self._current_camera_pose()
            self._cam_blend_t = 0.0

    def _skip_intro(self) -> None:
        if self.intro_active:
            self._start_camera_blend()
        self.intro_active = False
        # Make the skip sticky so resets, floor cycles and difficulty changes
        # do not replay the flyover the player already chose to skip.
        self.skip_intro = True
        self.intro_player.seek(self.intro_path.duration)

    def _toggle_minimap(self) -> None:
        self.show_minimap = not self.show_minimap

    def _toggle_music(self) -> None:
        self.audio.music_enabled = not self.audio.music_enabled

    def _toggle_tactical_cam(self) -> None:
        self.tactical_cam = not self.tactical_cam
        self._start_camera_blend()
        self._sync_camera_and_rig()

    def _next_floor(self) -> None:
        self.floor = 1 if self.floor >= MAX_FLOOR else self.floor + 1
        self.reset()

    def _cycle_difficulty(self) -> None:
        idx = _DIFFICULTY_ORDER.index(self.difficulty)
        self.difficulty = _DIFFICULTY_ORDER[(idx + 1) % len(_DIFFICULTY_ORDER)]
        self.reset()

    def reset(self) -> None:
        """Reset heist simulation, repopulate active Scene in-place, and reset helpers."""
        self.sim = VaultSim(seed=self.seed, floor=self.floor, difficulty=self.difficulty)
        self.animations = build_world_animator()
        self.particles = self._build_particles()
        self.sentinel_machines = [build_sentinel_state_machine() for _ in self.sim.sentinels]
        self.intro_path = build_intro_camera_path(self.sim.level)
        self.intro_player = CameraPathPlayer(self.intro_path)
        self.intro_active = not self.skip_intro
        if self.skip_intro:
            self.intro_player.seek(self.intro_path.duration)
        self.camera_shaker = CameraShaker(
            self.base_camera,
            CameraShake(seed=self.seed, amplitude=0.14, rotation_amplitude=0.02),
        )
        self.last_crosshair_hit = None
        self.last_scan_overlaps = ()
        self.tactical_cam = False
        self._cam_blend_from = None
        self._cam_blend_t = 1.0
        self.animation_events_fired = 0
        self._profile_recorded = False
        self._gate_anim_elapsed = 0.0
        # A restarted heist must not inherit the previous run's sound voices.
        self.mixer.clear()
        if self.scene is not None:
            # Mutate the Engine-held Scene in-place so live resets & floor changes render immediately.
            self._populate_scene(self.scene)

    def _find_guardian_position(self) -> Vec3:
        level = self.sim.level
        sx, sy = level.player_spawn
        for dx, dy in ((1, -1), (-1, -1), (2, 0), (0, -2)):
            cand = (sx + dx, sy + dy)
            if level.nav_grid_locked.in_bounds(cand) and level.nav_grid_locked.is_open(cand):
                return level.world_center(cand, 0.0) + Vec3(0.45, 0.0, -0.45)
        return level.world_center(level.player_spawn, 0.0) + Vec3(0.65, 0.0, -0.65)

    def build_scene(self) -> Scene:
        """Construct (or return and populate) the PBR/Shadow/Bloom/Sprite/Skinned Scene."""
        if self.scene is None:
            self.scene = Scene()
        return self._populate_scene(self.scene)

    def _populate_scene(self, scene: Scene) -> Scene:
        """Populate ``scene`` in-place so ``Engine`` sees updates across floor resets."""
        for child in list(scene.root.children):
            scene.root.remove_child(child)

        level = self.sim.level
        if self._shared_kit_cache is None:
            kit = register_shared_assets(self.assets, level)
            self._shared_kit_cache = kit
            self._hud_emblem_texture = kit["hud_emblem_tex"]
        else:
            kit = self._shared_kit_cache
            floor_mesh = level.tilemap.mesh()
            kit["floor_mesh"] = floor_mesh
            self.assets.register("mesh.vault_tilemap", floor_mesh, replace=True)

        palette = level.palette
        scene.ambient = Vec3(0.32, 0.35, 0.42)
        scene.background = palette.background
        scene.sky = palette.sky
        scene.fog_density = palette.fog_density
        scene.shadow = ShadowSettings(enabled=True)
        scene.bloom = BloomSettings(enabled=True)
        scene.sprite = SpriteSettings(enabled=True)
        scene.post = PostSettings(
            enabled=True,
            tone="aces",
            exposure=palette.exposure,
            vignette=0.22,
            anti_alias="fxaa",
        )
        scene.light = DirectionalLight(
            direction=Vec3(-0.35, -1.0, -0.45).normalized(),
            color=Vec3(0.95, 0.96, 1.0),
            intensity=1.15,
        )

        lantern_light = PointLight(
            position=self.sim.eye_position(),
            color=Vec3(0.75, 0.88, 1.0),
            intensity=1.6,
            radius=9.5,
        )
        scene.point_lights = [
            PointLight(
                position=level.world_center(cell, 1.75),
                color=Vec3(1.0, 0.86, 0.38),
                intensity=2.3,
                radius=8.5,
            )
            for cell in level.relic_cells
        ] + [
            PointLight(
                position=level.world_center(level.switch_cell, 1.75),
                color=Vec3(0.30, 0.92, 0.98),
                intensity=1.9,
                radius=7.0,
            ),
            PointLight(
                position=level.world_center(level.extraction_cell, 1.75),
                color=Vec3(0.35, 0.96, 0.56),
                intensity=1.8,
                radius=7.0,
            ),
            lantern_light,
        ]
        self._lantern_index = len(scene.point_lights) - 1

        # 1. TileMap floor + walls.
        scene.add(
            Node(
                "vault_level",
                id="vault_level",
                mesh=kit["floor_mesh"],
                material=kit["vault_floor_mat"],
                tags={"world", "tilemap"},
            )
        )

        # 2. Architectural doorway archways + wall beacon sprites.
        arch_mat = Material(color=Vec3(0.48, 0.52, 0.62), metallic=0.45, roughness=0.4)
        for idx, acell in enumerate(level.arch_cells):
            apos = level.world_center(acell, 0.0)
            scene.add(
                Node(
                    f"archway_{idx}",
                    id=f"archway_{idx}",
                    transform=Transform(position=apos),
                    mesh=kit["arch_mesh"],
                    material=arch_mat,
                    tags={"world", "archway"},
                )
            )
            scene.add(
                Node(
                    f"arch_lamp_{idx}",
                    id=f"arch_lamp_{idx}",
                    transform=Transform(position=Vec3(apos.x, 2.75, apos.z)),
                    sprite=Sprite(size=0.35, color=Vec3(0.45, 0.85, 1.0), alpha=0.8),
                    tags={"fx", "lamp"},
                )
            )

        # 3. Steppable dais + Moving Shuttle Platform.
        dais_mesh = cube(1.0)
        dais_mat = Material(color=Vec3(0.42, 0.45, 0.52), roughness=0.55, metallic=0.2)
        scene.add(
            Node(
                "dais",
                id="dais",
                transform=Transform(
                    position=level.dais_box.center,
                    scale=Vec3(
                        level.dais_box.half_extents.x * 2.0,
                        level.dais_box.half_extents.y * 2.0,
                        level.dais_box.half_extents.z * 2.0,
                    ),
                ),
                mesh=dais_mesh,
                material=dais_mat,
                tags={"world", "dais"},
            )
        )
        self._platform_node = scene.add(
            Node(
                "moving_platform",
                id="moving_platform",
                transform=Transform(position=self.sim.platform_position),
                mesh=kit["platform_mesh"],
                material=Material(
                    color=Vec3(0.38, 0.72, 0.92),
                    emissive=Vec3(0.10, 0.28, 0.45),
                    metallic=0.65,
                    roughness=0.28,
                ),
                tags={"world", "platform"},
            )
        )

        # 4. Security Gate + Skinned Sanctum Banner flanking the archway pillar.
        gate_mesh = cube(1.0)
        gate_mat = Material(
            color=Vec3(0.75, 0.20, 0.22),
            emissive=Vec3(0.45, 0.08, 0.08),
            metallic=0.65,
            roughness=0.3,
        )
        self._gate_node = scene.add(
            Node(
                "security_gate",
                id="security_gate",
                transform=Transform(
                    position=level.gate_box.center,
                    scale=Vec3(
                        level.gate_box.half_extents.x * 1.9,
                        level.gate_box.half_extents.y * 2.0,
                        level.gate_box.half_extents.z * 0.45,
                    ),
                ),
                mesh=gate_mesh,
                material=gate_mat,
                tags={"world", "gate"},
            )
        )
        banner_origin = level.world_center(level.gate_cell, 2.88) + Vec3(-1.52, 0.0, 1.08)
        banner_root = scene.add(
            Node(
                "banner_root",
                id="banner_root",
                transform=Transform(position=banner_origin),
                tags={"world", "banner"},
            )
        )
        self._banner_tip_node = Node(
            "banner_tip",
            id="banner_tip",
            transform=Transform(position=Vec3(0.0, -0.75, 0.0)),
            parent=banner_root,
        )
        self._skinned_banner_node = Node(
            "sanctum_banner",
            id="sanctum_banner",
            mesh=kit["banner_mesh"],
            material=kit["banner_mat"],
            parent=banner_root,
        )

        # 5. Security Switch & Hackable Terminal consoles on interactive layer.
        switch_pos = level.world_center(level.switch_cell, 0.0)
        switch_base = scene.add(
            Node(
                "security_switch",
                id="security_switch",
                transform=Transform(
                    position=Vec3(switch_pos.x, 0.55, switch_pos.z),
                    scale=Vec3(0.65, 1.1, 0.65),
                ),
                mesh=cube(1.0),
                material=Material(color=Vec3(0.24, 0.28, 0.36), metallic=0.6, roughness=0.35),
                tags={"interactive", "switch"},
                layer="interactive",
            )
        )
        self._switch_lever_node = Node(
            "switch_indicator",
            id="switch_indicator",
            transform=Transform(position=Vec3(0.0, 0.65, 0.0), scale=Vec3(0.55, 0.28, 0.55)),
            mesh=cube(1.0),
            material=self._mat_switch_locked,
            tags={"interactive", "switch"},
            layer="interactive",
            parent=switch_base,
        )

        term_pos = level.world_center(level.terminal_cell, 0.0)
        term_base = scene.add(
            Node(
                "security_terminal",
                id="security_terminal",
                transform=Transform(position=term_pos),
                mesh=kit["terminal_mesh"],
                material=Material(color=Vec3(0.20, 0.25, 0.34), metallic=0.55, roughness=0.35),
                tags={"interactive", "terminal"},
                layer="interactive",
            )
        )
        self._terminal_screen_node = Node(
            "terminal_screen",
            id="terminal_screen",
            transform=Transform(position=Vec3(0.0, 1.08, 0.26), scale=Vec3(0.46, 0.24, 0.08)),
            mesh=cube(1.0),
            material=self._mat_switch_locked,
            tags={"interactive", "terminal"},
            layer="interactive",
            parent=term_base,
        )

        # 6. Alarm pad, Extraction pad, Cycling Laser Barriers, and Sweeping Security Cameras.
        alarm_pos = level.world_center(level.alarm_cell, 0.03)
        scene.add(
            Node(
                "alarm_pad",
                id="alarm_pad",
                transform=Transform(position=alarm_pos, scale=Vec3(1.35, 0.06, 1.35)),
                mesh=cube(1.0),
                material=Material(
                    color=Vec3(0.88, 0.42, 0.14),
                    emissive=Vec3(0.35, 0.12, 0.03),
                    roughness=0.4,
                ),
                tags={"world", "hazard"},
            )
        )
        ext_pos = level.world_center(level.extraction_cell, 0.03)
        ext_parent = scene.add(
            Node(
                "extraction_pad",
                id="extraction_pad",
                transform=Transform(position=ext_pos),
                tags={"world", "extraction"},
            )
        )
        Node(
            "extraction_ring",
            id="extraction_ring",
            transform=Transform(position=Vec3(0.0, 0.02, 0.0), scale=Vec3(1.4, 0.06, 1.4)),
            mesh=cylinder(radius=0.5, height=1.0, segments=20),
            material=Material(
                color=Vec3(0.24, 0.92, 0.52),
                emissive=Vec3(0.16, 0.65, 0.34),
                roughness=0.3,
            ),
            components={BeaconPulseComponent: BeaconPulseComponent()},
            parent=ext_parent,
        )

        self._laser_beam_nodes.clear()
        post_mat = Material(color=Vec3(0.25, 0.26, 0.32), metallic=0.75, roughness=0.3)
        beam_mat = Material(
            color=Vec3(1.0, 0.16, 0.18),
            emissive=Vec3(0.95, 0.12, 0.12),
            roughness=0.2,
        )
        for idx, laser in enumerate(level.lasers):
            lpos = level.world_center(laser.cell, 0.0)
            offset = Vec3(0.88, 0.0, 0.0) if laser.axis == "x" else Vec3(0.0, 0.0, 0.88)
            scene.add(
                Node(
                    f"laser_post_{idx}_a",
                    id=f"laser_post_{idx}_a",
                    transform=Transform(
                        position=Vec3(lpos.x - offset.x, 0.65, lpos.z - offset.z),
                        scale=Vec3(0.12, 1.3, 0.12),
                    ),
                    mesh=cube(1.0),
                    material=post_mat,
                    tags={"world", "laser"},
                )
            )
            scene.add(
                Node(
                    f"laser_post_{idx}_b",
                    id=f"laser_post_{idx}_b",
                    transform=Transform(
                        position=Vec3(lpos.x + offset.x, 0.65, lpos.z + offset.z),
                        scale=Vec3(0.12, 1.3, 0.12),
                    ),
                    mesh=cube(1.0),
                    material=post_mat,
                    tags={"world", "laser"},
                )
            )
            beam_scale = Vec3(1.76, 0.08, 0.08) if laser.axis == "x" else Vec3(0.08, 0.08, 1.76)
            beam_node = scene.add(
                Node(
                    f"laser_beam_{idx}",
                    id=f"laser_beam_{idx}",
                    transform=Transform(position=Vec3(lpos.x, 0.95, lpos.z), scale=beam_scale),
                    mesh=cube(1.0),
                    material=beam_mat,
                    visible=is_laser_active(laser, self.sim.time),
                    tags={"hazard", "laser"},
                )
            )
            self._laser_beam_nodes.append(beam_node)

        self._camera_heads.clear()
        self._camera_cones.clear()
        cam_mat = Material(
            color=Vec3(0.28, 0.32, 0.42),
            emissive=Vec3(0.18, 0.05, 0.14),
            metallic=0.7,
            roughness=0.25,
        )
        for idx, cam in enumerate(self.sim.cameras):
            cpos = self.sim.camera_world_position(cam)
            cam_head = scene.add(
                Node(
                    f"sec_camera_{idx}",
                    id=f"sec_camera_{idx}",
                    transform=Transform(
                        position=cpos,
                        rotation=Quat.from_axis_angle(Vec3.UP, -cam.yaw),
                    ),
                    mesh=kit["camera_mesh"],
                    material=cam_mat,
                    tags={"hazard", "camera"},
                )
            )
            # Scale the 3-D wedge to this camera's real detection range so it
            # agrees with the minimap telegraph (base mesh radius is 8 m).
            cam_scale = cam.spec.sight_range / VISION_CONE_BASE_RADIUS
            cam_cone = Node(
                f"sec_camera_{idx}_cone",
                id=f"sec_camera_{idx}_cone",
                transform=Transform(
                    position=Vec3(0.0, -cpos.y - 0.015, 0.0),
                    scale=Vec3(cam_scale, 1.0, cam_scale),
                ),
                mesh=kit["camera_cone_mesh"],
                material=self._mat_cam_cone,
                tags={"fx", "vision_cone"},
                parent=cam_head,
            )
            self._camera_heads.append(cam_head)
            self._camera_cones.append(cam_cone)

        # 7. Decoy, EMP orb, and Smoke cloud sprites.
        self._decoy_node = scene.add(
            Node(
                "decoy_beacon",
                id="decoy_beacon",
                transform=Transform(position=Vec3(0.0, 0.35, 0.0), scale=Vec3(0.4, 0.4, 0.4)),
                mesh=sphere(radius=0.5, rings=10, segments=14),
                material=Material(
                    color=Vec3(0.3, 0.85, 1.0),
                    emissive=Vec3(0.35, 0.85, 1.0),
                    roughness=0.2,
                ),
                visible=False,
                tags={"fx", "decoy"},
            )
        )
        self._emp_orb_node = scene.add(
            Node(
                "emp_orb",
                id="emp_orb",
                transform=Transform(position=Vec3(0.0, 0.5, 0.0), scale=Vec3(0.44, 0.44, 0.44)),
                mesh=sphere(radius=0.5, rings=10, segments=14),
                material=Material(
                    color=Vec3(0.25, 0.92, 1.0),
                    emissive=Vec3(0.45, 0.95, 1.0),
                    roughness=0.15,
                ),
                visible=False,
                tags={"fx", "emp"},
            )
        )
        self._smoke_nodes.clear()
        for idx, offset in enumerate(_SMOKE_OFFSETS):
            snode = scene.add(
                Node(
                    f"emp_smoke_{idx}",
                    id=f"emp_smoke_{idx}",
                    transform=Transform(position=offset),
                    sprite=Sprite(size=1.35, color=Vec3(0.36, 0.82, 0.96), alpha=0.65),
                    visible=False,
                    tags={"fx", "smoke"},
                )
            )
            self._smoke_nodes.append(snode)

        # 8. Relics with distinct shapes + Point Sprites + Bonus Gold Stashes.
        relic_prefab = build_relic_prefab(
            kit["pedestal_mesh"],
            kit["crystal_mesh"],
            kit["halo_mesh"],
            kit["pedestal_mat"],
            kit["relic_gold_mat"],
            kit["halo_mat"],
        )
        relic_meshes = kit["relic_meshes"]
        relic_mats = (
            kit["relic_gold_mat"],
            Material(
                color=Vec3(0.28, 0.86, 1.0),
                emissive=Vec3(0.18, 0.56, 0.82),
                metallic=0.72,
                roughness=0.2,
            ),
            Material(
                color=Vec3(0.98, 0.28, 0.30),
                emissive=Vec3(0.68, 0.14, 0.14),
                metallic=0.72,
                roughness=0.2,
            ),
        )
        sprite_colors = (
            Vec3(1.0, 0.86, 0.32),
            Vec3(0.32, 0.90, 1.0),
            Vec3(1.0, 0.34, 0.34),
        )
        self._relic_holders.clear()
        for idx, cell in enumerate(level.relic_cells):
            holder = scene.add(
                Node(
                    f"relic_{idx}",
                    id=f"relic_{idx}",
                    transform=Transform(position=level.world_center(cell, 0.0)),
                    tags={"interactive", "relic"},
                )
            )
            instantiated = relic_prefab.instantiate(
                scene, parent=holder, instance=f"relic_inst_{idx}"
            )
            for node in instantiated:
                if node.name == "relic_crystal":
                    node.layer = "interactive"
                    node.mesh = relic_meshes[idx]
                    node.material = relic_mats[idx]
            Node(
                f"relic_sprite_{idx}",
                id=f"relic_sprite_{idx}",
                transform=Transform(position=Vec3(0.0, 1.55, 0.0)),
                sprite=Sprite(size=0.52, color=sprite_colors[idx], alpha=0.88),
                parent=holder,
            )
            self._relic_holders.append(holder)

        self._gold_nodes.clear()
        for idx, gcell in enumerate(level.gold_cells):
            gnode = scene.add(
                Node(
                    f"gold_stash_{idx}",
                    id=f"gold_stash_{idx}",
                    transform=Transform(position=level.world_center(gcell, 0.0)),
                    mesh=kit["gold_mesh"],
                    material=kit["gold_mat"],
                    tags={"loot", "gold"},
                )
            )
            self._gold_nodes.append(gnode)

        # 9. glTF Vault Guardian Monument in Entry Vestibule.
        gltf_import = kit["gltf_import"]
        guardian_root = scene.add(
            Node(
                "vault_guardian",
                id="vault_guardian",
                transform=Transform(position=self._find_guardian_position()),
                tags={"world", "gltf"},
            )
        )
        for child in list(gltf_import.scene.root.children):
            guardian_root.add_child(_clone_gltf_node(child))

        # 10. RootMotionPresenter Lobby Sweeper Drone.
        _, sweeper_body = build_sweeper_root_motion(level)
        sweeper_container = scene.add(
            Node(
                "sweeper_container",
                id="sweeper_container",
                tags={"world", "root_motion"},
            )
        )
        sweeper_root = Node(
            "sweeper_root",
            id="sweeper_root",
            transform=Transform(scale=Vec3(0.45, 0.18, 0.45)),
            mesh=cube(1.0),
            material=Material(color=Vec3(0.22, 0.30, 0.42), metallic=0.65, roughness=0.3),
            parent=sweeper_container,
        )
        Node(
            "sweeper_blades",
            id="sweeper_blades",
            transform=Transform(position=Vec3(0.0, 0.9, 0.0), scale=Vec3(1.15, 0.25, 0.22)),
            mesh=cube(1.0),
            material=Material(color=Vec3(0.32, 0.88, 0.96), emissive=Vec3(0.2, 0.6, 0.7), roughness=0.3),
            parent=sweeper_root,
        )
        self.sweeper_presenter = RootMotionPresenter(sweeper_body, sweeper_container)

        # 11. Sentinel multi-part rigs + 3D Vision Cone Wedges.
        self._sentinel_roots.clear()
        self._sentinel_cones.clear()
        body_mesh = cylinder(radius=0.34, height=1.35, segments=16)
        ring_mesh = cylinder(radius=0.46, height=0.14, segments=16)
        eye_mesh = sphere(radius=0.22, rings=10, segments=14)
        for idx, sentinel in enumerate(self.sim.sentinels):
            root = scene.add(
                Node(
                    f"sentinel_{idx}",
                    id=f"sentinel_{idx}",
                    transform=Transform(
                        position=Vec3(sentinel.position.x, 0.0, sentinel.position.z),
                        rotation=Quat.from_axis_angle(Vec3.UP, -sentinel.yaw),
                    ),
                    tags={"enemy", "sentinel"},
                )
            )
            Node(
                f"sentinel_{idx}_body",
                id=f"sentinel_{idx}_body",
                transform=Transform(position=Vec3(0.0, 0.72, 0.0)),
                mesh=body_mesh,
                material=kit["sentinel_shell_mat"],
                parent=root,
            )
            Node(
                f"sentinel_{idx}_ring",
                id=f"sentinel_{idx}_ring",
                transform=Transform(position=Vec3(0.0, 0.95, 0.0)),
                mesh=ring_mesh,
                material=Material(
                    color=Vec3(0.95, 0.62, 0.16),
                    emissive=Vec3(0.45, 0.25, 0.05),
                    metallic=0.5,
                    roughness=0.25,
                ),
                parent=root,
            )
            Node(
                f"sentinel_{idx}_eye",
                id=f"sentinel_{idx}_eye",
                transform=Transform(position=Vec3(0.0, 1.32, -0.22)),
                mesh=eye_mesh,
                material=Material(
                    color=Vec3(1.0, 0.35, 0.25),
                    emissive=Vec3(0.85, 0.22, 0.14),
                    roughness=0.2,
                ),
                parent=root,
            )
            # The wedge is authored at the base radius; scale it so the
            # telegraph covers this tier's actual detection range.
            # Sprint detection reaches farther than the walking range; show
            # the larger telegraph so it never understates the danger zone.
            cone_scale = (
                max(
                    self.sim.difficulty_spec.sight_range,
                    self.sim.difficulty_spec.sprint_sight_range,
                )
                / VISION_CONE_BASE_RADIUS
            )
            cone_node = Node(
                f"sentinel_{idx}_cone",
                id=f"sentinel_{idx}_cone",
                transform=Transform(scale=Vec3(cone_scale, 1.0, cone_scale)),
                mesh=kit["cone_mesh"],
                material=self._mat_cone_patrol,
                tags={"fx", "vision_cone"},
                parent=root,
            )
            self._sentinel_roots.append(root)
            self._sentinel_cones.append(cone_node)

        # 12. CameraRig viewmodel (Relic Scanner on overlay layer).
        self.camera_rig = CameraRig(scene.camera)
        self.camera_rig.attach(
            "scanner_body",
            position=Vec3(0.28, -0.22, -0.58),
            scale=Vec3(0.11, 0.08, 0.28),
            mesh=cube(1.0),
            material=Material(color=Vec3(0.14, 0.17, 0.22), metallic=0.8, roughness=0.25),
            tags={"viewmodel"},
        )
        self._scanner_tip_node = self.camera_rig.attach(
            "scanner_tip",
            position=Vec3(0.28, -0.19, -0.73),
            scale=Vec3(0.05, 0.04, 0.04),
            mesh=cube(1.0),
            material=self._mat_tip_hidden,
            tags={"viewmodel"},
        )
        self.camera_rig.attach_to(scene)

        self.lifecycle = ComponentRuntime(scene)
        self.lifecycle.start()
        self._sync_camera_and_rig()
        self.scene_history.clear()
        self.initial_scene_snapshot = scene_to_dict(scene, self.assets)
        self.scene_history.push(self.initial_scene_snapshot)
        return scene

    def _target_camera_pose(self) -> CameraPose:
        if self.intro_active:
            return self.intro_player.sample()
        if self.tactical_cam:
            key = CameraKey.from_view(
                0.0,
                Vec3(16.0, 22.5, 13.5),
                0.0,
                -1.42,
                fov_y=65.0,
            )
            return CameraPose(position=key.position, rotation=key.rotation, fov_y=key.fov_y)
        self.base_camera.position = self.sim.eye_position()
        self.base_camera.yaw = self.sim.player_yaw
        self.base_camera.pitch = self.sim.player_pitch
        shaken = self.camera_shaker.pose()
        key = CameraKey.from_camera(0.0, shaken)
        return CameraPose(position=key.position, rotation=key.rotation, fov_y=key.fov_y)

    def camera_blend_state(self) -> dict[str, object]:
        """Return JSON-safe camera blend progress metadata for testbed reporting."""
        return {
            "blending": self._cam_blend_t < 1.0,
            "factor": round(self._cam_blend_t, 4),
            "tactical_cam": self.tactical_cam,
            "fov_y": round(self.scene.camera.fov_y, 2) if self.scene is not None else 60.0,
        }

    def _sync_camera_and_rig(self) -> None:
        if self.scene is None:
            return
        target_pose = self._target_camera_pose()
        if self._cam_blend_from is not None and self._cam_blend_t < 1.0:
            t = self._cam_blend_t
            smooth = t * t * (3.0 - 2.0 * t)
            pose = self._cam_blend_from.blend(target_pose, smooth)
        else:
            pose = target_pose
            self._cam_blend_from = None
        applied = pose.to_camera(self.scene.camera)
        self.scene.camera.position = applied.position
        self.scene.camera.yaw = applied.yaw
        self.scene.camera.pitch = applied.pitch
        self.scene.camera.fov_y = applied.fov_y
        if self.camera_rig is not None:
            self.camera_rig.root.visible = (not self.tactical_cam) and (
                self._cam_blend_from is None or self._cam_blend_t >= 0.65
            )
        if 0 <= self._lantern_index < len(self.scene.point_lights):
            self.scene.point_lights[self._lantern_index] = replace(
                self.scene.point_lights[self._lantern_index],
                position=self.scene.camera.position,
            )
        if self.camera_rig is not None:
            self.camera_rig.sync()

    def _refresh_scan_overlaps(self) -> None:
        """Re-query the scene for the scanner banner's active window."""
        if self.scene is None:
            return
        # Apply this frame's sim state first, so a relic just collected (or a
        # laser just switched off) is not reported by the scanner.
        self._sync_scene_nodes(0.0)
        self.last_scan_overlaps = overlap_scene(
            self.scene, Sphere(self.sim.eye_position(), 10.5)
        )

    def _consume_events(self) -> None:
        for event in self.sim.events:
            self.audio.play_event(event)
            if event.startswith("relic_collected:"):
                idx = int(event.split(":")[1])
                pos = self.sim.level.world_center(self.sim.level.relic_cells[idx], 1.1)
                self.particles.burst("sparkle", 18, origin=pos)
            elif event.startswith("gold_collected:"):
                idx = int(event.split(":")[1])
                pos = self.sim.level.world_center(self.sim.level.gold_cells[idx], 0.5)
                self.particles.burst("sparkle", 10, origin=pos)
            elif event == "gate_opened":
                self.animations.loop = False
                self.animations.play("gate_opening")
                self.camera_shaker.add(0.25)
            elif event == "terminal_hacked":
                breach_pos = self.sim.level.world_center(self.sim.level.secret_wall_cell, 1.2)
                self.particles.burst("sparkle", 22, origin=breach_pos)
                self.camera_shaker.add(0.2)
                if self.scene is not None:
                    new_mesh = self.sim.level.tilemap.mesh()
                    self.assets.register("mesh.vault_tilemap", new_mesh, replace=True)
                    lvl_node = self.scene.find_by_id("vault_level")
                    if lvl_node is not None:
                        lvl_node.mesh = new_mesh
            elif event == "alarm_triggered":
                self.particles.burst(
                    "alarm",
                    20,
                    origin=self.sim.level.world_center(self.sim.level.alarm_cell, 0.6),
                )
                self.camera_shaker.add(0.35)
            elif event == "decoy_deployed" and self.sim.decoy_position is not None:
                self.particles.burst("decoy", 14, origin=self.sim.decoy_position)
            elif event == "emp_detonated" and self.sim.smoke_cloud is not None:
                self.particles.burst("decoy", 24, origin=self.sim.smoke_cloud.center)
                self.camera_shaker.add(0.22)
            elif event == "scan_pulse":
                self.particles.burst("decoy", 12, origin=self.sim.eye_position())
                self._refresh_scan_overlaps()
            elif event in ("player_hit", "laser_hit"):
                self.camera_shaker.add(0.65)
            elif event == "escaped":
                self.particles.burst(
                    "extract",
                    28,
                    origin=self.sim.level.world_center(self.sim.level.extraction_cell, 1.0),
                )

    def _sync_scene_nodes(self, dt: float) -> None:
        if self.scene is None:
            return
        for idx, holder in enumerate(self._relic_holders):
            holder.visible = not self.sim.relics[idx]
        for idx, gnode in enumerate(self._gold_nodes):
            gnode.visible = not self.sim.gold[idx]

        laser_states = self.sim.active_lasers()
        for idx, beam in enumerate(self._laser_beam_nodes):
            beam.visible = laser_states[idx]

        if self._platform_node is not None:
            self._platform_node.transform = Transform(position=self.sim.platform_position)

        gate_node = self._gate_node or self.scene.find_by_id("security_gate")
        if gate_node is not None:
            if self.sim.gate_open:
                self._gate_anim_elapsed = min(0.6, self._gate_anim_elapsed + dt)
                t = self._gate_anim_elapsed / 0.6
                base = self.sim.level.gate_box.center
                gate_node.transform = Transform(
                    position=Vec3(base.x, base.y + 3.0 * t, base.z),
                    scale=gate_node.transform.scale,
                )
                gate_node.visible = t < 0.99
            else:
                gate_node.visible = True

        if self._banner_tip_node is not None:
            sway = math.sin(self.sim.time * 2.2) * 0.16
            self._banner_tip_node.transform = Transform(
                position=Vec3(0.0, -0.75, 0.0),
                rotation=Quat.from_axis_angle(Vec3(1.0, 0.0, 0.0), sway),
            )

        if self._switch_lever_node is not None:
            self._switch_lever_node.material = (
                self._mat_switch_open if self.sim.gate_open else self._mat_switch_locked
            )
        if self._terminal_screen_node is not None:
            self._terminal_screen_node.material = (
                self._mat_switch_open if self.sim.terminal_hacked else self._mat_switch_locked
            )

        for idx, cam in enumerate(self.sim.cameras):
            if idx < len(self._camera_heads):
                cpos = self.sim.camera_world_position(cam)
                self._camera_heads[idx].transform = Transform(
                    position=cpos,
                    rotation=Quat.from_axis_angle(Vec3.UP, -cam.yaw),
                )
            if idx < len(self._camera_cones):
                ccone = self._camera_cones[idx]
                ccone.visible = cam.disabled_timer <= 0.0
                # Match the HUD/music thresholds: 1.0 is a full camera spot,
                # 0.5 is alert; the old 0.7/0.25 made a partly-acquired camera
                # look like an active chase.
                if cam.suspicion >= 1.0:
                    ccone.material = self._mat_cone_chase
                elif cam.suspicion >= 0.5:
                    ccone.material = self._mat_cone_alert
                else:
                    ccone.material = self._mat_cam_cone

        if self._decoy_node is not None:
            if self.sim.decoy_position is not None:
                self._decoy_node.visible = True
                self._decoy_node.transform = Transform(
                    position=self.sim.decoy_position,
                    scale=self._decoy_node.transform.scale,
                )
            else:
                self._decoy_node.visible = False

        if self._emp_orb_node is not None:
            if self.sim.emp_orb is not None:
                self._emp_orb_node.visible = True
                self._emp_orb_node.transform = Transform(
                    position=self.sim.emp_orb.position,
                    scale=self._emp_orb_node.transform.scale,
                )
            else:
                self._emp_orb_node.visible = False

        smoke = self.sim.smoke_cloud
        for idx, snode in enumerate(self._smoke_nodes):
            if smoke is None:
                snode.visible = False
            else:
                snode.visible = True
                snode.transform = Transform(position=smoke.center + _SMOKE_OFFSETS[idx])

        for idx, sentinel in enumerate(self.sim.sentinels):
            if idx < len(self._sentinel_roots):
                root = self._sentinel_roots[idx]
                root.transform = Transform(
                    position=Vec3(sentinel.position.x, 0.0, sentinel.position.z),
                    rotation=Quat.from_axis_angle(Vec3.UP, -sentinel.yaw),
                )
            if idx < len(self._sentinel_cones):
                cone_node = self._sentinel_cones[idx]
                cone_node.visible = sentinel.stun_timer <= 0.0
                # Derive the telegraph from alertness, not the sticky chase
                # state: a searching guard (alertness below 1.5) reads ALERT
                # everywhere else, so its cone should match.
                if sentinel.alertness >= 1.5:
                    cone_node.material = self._mat_cone_chase
                elif sentinel.alertness >= 0.5:
                    cone_node.material = self._mat_cone_alert
                else:
                    cone_node.material = self._mat_cone_patrol
            if idx < len(self.sentinel_machines):
                machine = self.sentinel_machines[idx]
                vel = sentinel.agent.body.velocity
                # A stunned guard is frozen; stale velocity must not drive
                # the walking clip in the animation blend space.
                speed_mag = (
                    0.0
                    if sentinel.stun_timer > 0.0
                    else math.hypot(vel.x, vel.z)
                )
                machine.set_parameter("speed", speed_mag)
                machine.set_parameter("alertness", sentinel.alertness)
                pose = machine.advance(dt)
                for anim_event in machine.take_events():
                    self.animation_events_fired += 1
                    self.audio.play_event(anim_event)
                remapped = {
                    f"sentinel_{idx}_ring"
                    if key == "sentinel_ring"
                    else f"sentinel_{idx}_eye"
                    if key == "sentinel_eye"
                    else key: value
                    for key, value in pose.items()
                }
                apply_pose(self.scene, remapped, mask={"position", "rotation"})

        # A camera at full suspicion is as much a sighting as a sentinel
        # chase, so the viewmodel and light mood must react to both sensors.
        spotted = (
            self.sim.alert_level >= 1.5 or self.sim.camera_suspicion >= 1.0
        )
        alert = (
            self.sim.alert_level >= 0.5
            or self.sim.camera_suspicion >= 0.5
            or self.sim.camera_tracked
            or self.sim.sentinel_tracked
        )
        if self._scanner_tip_node is not None:
            if self.sim.cloak_timer > 0.0:
                self._scanner_tip_node.material = self._mat_tip_cloaked
            elif spotted:
                self._scanner_tip_node.material = self._mat_tip_spotted
            elif alert:
                self._scanner_tip_node.material = self._mat_tip_alert
            else:
                self._scanner_tip_node.material = self._mat_tip_hidden

        palette = self.sim.level.palette
        if spotted:
            mood_color = Vec3(1.0, 0.38, 0.34)
            mood_intensity = 1.9
            mood_exposure = palette.exposure + 0.08
            mood_vignette = 0.30
        elif alert:
            # The ALERT band deserves its own cue before the full-spot red.
            mood_color = Vec3(0.98, 0.65, 0.18)
            mood_intensity = 1.7
            mood_exposure = palette.exposure + 0.03
            mood_vignette = 0.26
        elif self.sim.cloak_timer > 0.0:
            mood_color = Vec3(0.76, 0.50, 1.0)
            mood_intensity = 1.45
            mood_exposure = max(0.95, palette.exposure - 0.06)
            mood_vignette = 0.28
        else:
            acc = palette.accent_color
            mood_color = Vec3(
                0.75 * 0.6 + acc.x * 0.4,
                0.88 * 0.6 + acc.y * 0.4,
                1.0 * 0.6 + acc.z * 0.4,
            )
            mood_intensity = 1.6
            mood_exposure = palette.exposure
            mood_vignette = 0.22
        if 0 <= self._lantern_index < len(self.scene.point_lights):
            self.scene.point_lights[self._lantern_index] = replace(
                self.scene.point_lights[self._lantern_index],
                color=mood_color,
                intensity=mood_intensity,
            )
        self.scene.post = replace(
            self.scene.post,
            exposure=mood_exposure,
            vignette=mood_vignette,
        )

    def _has_nearby_interactive(self, origin: Vec3, radius: float = 4.6) -> bool:
        limit_sq = radius * radius
        level = self.sim.level
        if not self.sim.gate_open:
            sw = level.world_center(level.switch_cell, 0.85)
            dx, dy, dz = sw.x - origin.x, sw.y - origin.y, sw.z - origin.z
            if dx * dx + dy * dy + dz * dz <= limit_sq:
                return True
        if not self.sim.terminal_hacked:
            tp = level.world_center(level.terminal_cell, 0.9)
            dx, dy, dz = tp.x - origin.x, tp.y - origin.y, tp.z - origin.z
            if dx * dx + dy * dy + dz * dz <= limit_sq:
                return True
        for idx, collected in enumerate(self.sim.relics):
            if collected:
                continue
            rp = level.world_center(level.relic_cells[idx], 1.05)
            dx, dy, dz = rp.x - origin.x, rp.y - origin.y, rp.z - origin.z
            if dx * dx + dy * dy + dz * dz <= limit_sq:
                return True
        return False

    def _update_picking(self, actions: ActionState) -> None:
        if (
            self.scene is None
            or self.intro_active
            or self.tactical_cam
            or self.sim.outcome != "active"
        ):
            self.last_crosshair_hit = None
            return
        self._sync_camera_and_rig()
        cam = self.scene.camera
        if not self._has_nearby_interactive(cam.position):
            self.last_crosshair_hit = None
            return
        hit = raycast_scene(
            self.scene,
            Ray(cam.position, cam.forward()),
            layer="interactive",
            max_distance=3.8,
        )
        if hit is not None and not self.sim._has_line_of_sight(
            cam.position, hit.point, max_range=3.8, respect_smoke=False
        ):
            hit = None
        self.last_crosshair_hit = hit
        if hit is not None and "interact" in actions.pressed:
            name = hit.node_name
            if name in ("security_switch", "switch_indicator"):
                self.sim.flip_switch()
            elif name in ("security_terminal", "terminal_screen"):
                self.sim.hack_terminal()
            elif name.startswith("relic_"):
                for idx in range(len(self.sim.relics)):
                    if f"relic_inst_{idx}" in hit.node_id or name == f"relic_{idx}":
                        self.sim.collect_relic(idx)
                        break

    def _crosshair_label(self) -> str | None:
        hit = self.last_crosshair_hit
        if hit is None or self.intro_active or self.tactical_cam or self.sim.outcome != "active":
            return None
        name = hit.node_name
        if name in ("security_switch", "switch_indicator") and not self.sim.gate_open:
            return "(F) FLIP SECURITY SWITCH"
        if name in ("security_terminal", "terminal_screen") and not self.sim.terminal_hacked:
            return "(F) HACK TERMINAL"
        if "relic" in name:
            return "(F) CLAIM RELIC"
        return None

    def _scan_summary_label(self) -> str | None:
        if self.sim.scan_timer <= 0.0:
            return None
        # An entity owns several mesh nodes (a relic has crystal/pedestal/halo,
        # a sentinel has body/ring/eye/cone), so count distinct entity ids from
        # the node_id prefix rather than every overlapping mesh.
        def entity_count(prefix: str) -> int:
            ids: set[str] = set()
            for item in self.last_scan_overlaps:
                node_id = getattr(item, "node_id", "") or ""
                if not node_id.startswith(prefix):
                    continue
                digits = ""
                for ch in node_id[len(prefix):]:
                    if not ch.isdigit():
                        break
                    digits += ch
                if digits:
                    ids.add(f"{prefix}{digits}")
            return len(ids)

        relics = entity_count("relic_inst_")
        sentinels = entity_count("sentinel_")
        lasers = entity_count("laser_beam_")
        cameras = entity_count("sec_camera_")
        return f"SCANNER: {relics} RELIC - {sentinels} SENTINEL - {lasers} LASER - {cameras} CAM"

    def update(self, dt: float, actions: ActionState) -> None:
        """Advance one fixed simulation and presentation step."""
        dt = max(0.0, float(dt))
        if actions is None:
            actions = ActionState()
        # Events and mixer voices belong to the frame that produced them.
        # Zero-dt/intro frames do not step the sim, so stale events must not
        # replay; voices must not accumulate across frames either.
        self.sim.events.clear()
        self.mixer.clear()

        if "restart" in actions.pressed:
            self.reset()
            return
        if "next_floor" in actions.pressed:
            self._next_floor()
            return

        if self.intro_active:
            self.intro_player.advance(dt)
            if (
                self.intro_player.done
                or "skip_intro" in actions.pressed
                or "interact" in actions.pressed
                or "jump" in actions.pressed
            ):
                self._skip_intro()
        else:
            if "tactical_cam" in actions.pressed:
                self._toggle_tactical_cam()
            self.sim.step(dt, actions)

        # Picking can mutate the sim (flip switch, hack terminal, claim relic),
        # but a zero-length tick is not recorded in the CommandLog. Skip it so
        # the replay log stays able to reproduce every state change.
        if dt > 0.0:
            self._update_picking(actions)
        self._consume_events()
        if dt > 0.0:
            self.audio.update_music(self.sim, dt)

        if self.scene is not None:
            self._sync_scene_nodes(dt)
            if self.sim.scan_timer > 0.0:
                # Keep the tactical scanner banner in sync during its window.
                self.last_scan_overlaps = overlap_scene(
                    self.scene, Sphere(self.sim.eye_position(), 10.5)
                )
            if self.lifecycle is not None and dt > 0.0:
                self.lifecycle.update(dt)
            if self.sweeper_presenter is not None and dt > 0.0:
                self.sweeper_presenter.step(
                    self.scene,
                    dt,
                    self.sim.level.static_colliders(gate_open=self.sim.gate_open),
                )
        if dt > 0.0:
            # The gate is animated manually in _sync_scene_nodes (position
            # only); applying the generic scale output would collapse its
            # authored slab scale to the clip's default (1,1,1).
            world_pose = {
                key: value
                for key, value in self.animations.advance(dt).items()
                if key not in ("extraction_ring", "security_gate")
            }
            if self.scene is not None and world_pose:
                apply_pose(self.scene, world_pose, mask={"scale"})
            if self.particles.alive_count() > 0:
                self.particles.step(
                    dt, self.sim.level.static_colliders(gate_open=self.sim.gate_open)
                )
            else:
                self.particles.step(dt)
            self.camera_shaker.update(dt)
            if self._cam_blend_t < 1.0:
                self._cam_blend_t = min(1.0, self._cam_blend_t + dt / self._cam_blend_duration)

        self._sync_camera_and_rig()

        if (
            self.persist
            and not self._profile_recorded
            and self.sim.outcome in ("escaped", "captured")
        ):
            try:
                record_run(self.sim.snapshot())
            # hygiene: allow a bad save is retried next frame without crashing the heist
            except (OSError, ValueError):
                pass
            else:
                self._profile_recorded = True

    def snapshot(self) -> dict[str, object]:
        """Return JSON-safe simulation snapshot plus presentation flags."""
        data = self.sim.snapshot()
        data["intro_active"] = self.intro_active
        data["tactical_cam"] = self.tactical_cam
        return data

    def full_state(self) -> dict[str, object]:
        """Return hidden replay state for Keystone full_state_hash verification."""
        return self.sim.full_state()

    def status(self) -> str:
        """Return compact HUD status string."""
        return (
            f"F{self.sim.floor} relics "
            f"{self.sim.relics_collected}/{len(self.sim.relics)} - "
            f"hp {self.sim.integrity}/{self.sim.max_integrity} - "
            f"{self.sim.outcome}"
        )

    def draw_ui(self, canvas: Canvas, state: HudState) -> None:
        """Render VaultBreak's HUD overlay on Keystone's Canvas."""
        draw_vault_hud(
            canvas,
            state,
            self.sim,
            self._crosshair_label(),
            intro_active=self.intro_active,
            show_minimap=self.show_minimap,
            scan_summary=self._scan_summary_label(),
            tactical_cam_active=self.tactical_cam,
            emblem_texture=self._hud_emblem_texture,
        )

    def testbed_report(self) -> dict[str, object]:
        """Return the unified JSON-safe Keystone subsystem testbed report."""
        return build_testbed_report(self)


class VaultBreakGameLive(VaultBreakGame):
    """Interactive desktop variant with profile persistence enabled."""

    def __init__(
        self,
        *,
        seed: int = 42,
        skip_intro: bool = False,
        floor: int = 1,
        difficulty: str = "standard",
    ) -> None:
        super().__init__(
            seed=seed,
            skip_intro=skip_intro,
            persist=True,
            floor=floor,
            difficulty=difficulty,
        )
