"""VaultBreak GameModule adapter connecting VaultSim to Keystone Engine."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from keystone.animation import apply_pose
from keystone.assets import AssetRegistry
from keystone.camera import PerspectiveCamera
from keystone.camera_path import CameraPathPlayer
from keystone.camera_rig import CameraRig
from keystone.camera_shake import CameraShake
from keystone.camera_shaker import CameraShaker
from keystone.geometry import Material
from keystone.input import ActionState, InputMap
from keystone.lifecycle import ComponentRuntime
from keystone.math3d import Quat, Vec3
from keystone.particles import Emitter, ParticleSystem
from keystone.picking import SceneHit, raycast_scene
from keystone.physics import Ray
from keystone.primitives import cube, cylinder, sphere
from keystone.scene import (
    BloomSettings,
    DirectionalLight,
    Node,
    PointLight,
    PostSettings,
    Scene,
    ShadowSettings,
    Transform,
)
from keystone.ui import Canvas, HudState, MenuItem

from vaultbreak.anim import (
    RelicBobComponent,
    build_sentinel_state_machine,
    build_world_animator,
)
from vaultbreak.assets import (
    build_intro_camera_path,
    build_relic_prefab,
    register_shared_assets,
)
from vaultbreak.audio import VaultAudio
from vaultbreak.profile import record_run
from vaultbreak.sim import VaultSim
from vaultbreak.testbed import build_testbed_report
from vaultbreak.ui import draw_vault_hud

REPLAY_DIR = Path(__file__).resolve().parents[1] / "evidence" / "replays"


class VaultBreakGame:
    """Keystone GameModule for VaultBreak, the 3D relic heist testbed."""

    name = "vaultbreak"

    def __init__(
        self,
        *,
        seed: int = 42,
        skip_intro: bool = False,
        persist: bool = False,
    ) -> None:
        self.seed = int(seed)
        self.skip_intro = bool(skip_intro)
        self.persist = bool(persist)

        self.sim = VaultSim(seed=self.seed)
        self.assets = AssetRegistry()
        self.component_types: dict[str, type] = {"RelicBobComponent": RelicBobComponent}
        self.audio = VaultAudio()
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
        self.scene: Scene | None = None
        self.last_crosshair_hit: SceneHit | None = None
        self.show_minimap = True
        self._profile_recorded = False

        self._relic_holders: list[Node] = []
        self._sentinel_roots: list[Node] = []
        self._sentinel_eyes: list[Node] = []
        self._gate_node: Node | None = None
        self._switch_lever_node: Node | None = None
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
        """Bind VaultBreak gameplay controls on top of Keystone defaults."""
        mapping.bind("jump", "space")
        mapping.bind("interact", "f")
        mapping.bind("distract", "1")
        mapping.bind("restart", "r")
        mapping.bind("skip_intro", "j")

    def actions(self) -> dict[str, object]:
        """Declare axes and buttons supported by VaultBreak."""
        return {
            "axes": ["forward", "right", "look_yaw", "look_pitch"],
            "buttons": [
                "sprint",
                "jump",
                "interact",
                "distract",
                "restart",
                "skip_intro",
            ],
        }

    def ui_actions(self) -> tuple[MenuItem, ...]:
        """Add VaultBreak actions to Keystone's built-in pause menu."""
        return (
            MenuItem("RESTART HEIST", "restart_heist", self.reset),
            MenuItem("SKIP INTRO", "skip_intro_flyover", self._skip_intro),
            MenuItem("TOGGLE MINIMAP", "toggle_minimap", self._toggle_minimap),
        )

    def _skip_intro(self) -> None:
        self.intro_active = False
        self.intro_player.seek(self.intro_path.duration)

    def _toggle_minimap(self) -> None:
        self.show_minimap = not self.show_minimap

    def reset(self) -> None:
        """Reset heist simulation, scene, animations, particles, and intro path."""
        self.sim = VaultSim(seed=self.seed, level=self.sim.level)
        self.animations = build_world_animator()
        self.particles = self._build_particles()
        self.sentinel_machines = [build_sentinel_state_machine() for _ in self.sim.sentinels]
        self.intro_player.reset()
        self.intro_active = not self.skip_intro
        if self.skip_intro:
            self.intro_player.seek(self.intro_path.duration)
        self.camera_shaker = CameraShaker(
            self.base_camera,
            CameraShake(seed=self.seed, amplitude=0.14, rotation_amplitude=0.02),
        )
        self.last_crosshair_hit = None
        self._profile_recorded = False
        self._gate_anim_elapsed = 0.0
        if self.scene is not None:
            self.build_scene()

    def build_scene(self) -> Scene:
        """Construct the full PBR/Shadow/Bloom VaultBreak scene."""
        level = self.sim.level
        kit = register_shared_assets(self.assets, level)

        scene = Scene()
        scene.ambient = Vec3(0.32, 0.35, 0.42)
        scene.background = Vec3(0.05, 0.07, 0.11)
        scene.sky = Vec3(0.06, 0.09, 0.16)
        scene.fog_density = 0.008
        scene.shadow = ShadowSettings(enabled=True)
        scene.bloom = BloomSettings(enabled=True)
        scene.post = PostSettings(
            enabled=True,
            tone="aces",
            exposure=1.18,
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

        # 2. Steppable dais.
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

        # 3. Security Gate.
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

        # 4. Security Switch console.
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

        # 5. Alarm pad & Extraction pad.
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
            parent=ext_parent,
        )

        # 6. Decoy acoustic ping marker.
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

        # 7. Instantiate the 3 Relic Prefabs.
        relic_prefab = build_relic_prefab(
            kit["pedestal_mesh"],
            kit["crystal_mesh"],
            kit["halo_mesh"],
            kit["pedestal_mat"],
            kit["relic_gold_mat"],
            kit["halo_mat"],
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
            self._relic_holders.append(holder)

        # 8. Build Sentinel multi-part rigs.
        self._sentinel_roots.clear()
        self._sentinel_eyes.clear()
        body_mesh = cylinder(radius=0.34, height=1.35, segments=16)
        ring_mesh = cylinder(radius=0.46, height=0.14, segments=16)
        eye_mesh = sphere(radius=0.22, rings=10, segments=14)
        for idx, sentinel in enumerate(self.sim.sentinels):
            root = scene.add(
                Node(
                    f"sentinel_{idx}",
                    id=f"sentinel_{idx}",
                    transform=Transform(position=Vec3(sentinel.position.x, 0.0, sentinel.position.z)),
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
            eye = Node(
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
            self._sentinel_roots.append(root)
            self._sentinel_eyes.append(eye)

        # 9. CameraRig viewmodel (Relic Scanner on overlay layer).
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

        self.scene = scene
        self.lifecycle = ComponentRuntime(scene)
        self.lifecycle.start()
        self._sync_camera_and_rig()
        return scene

    def _sync_camera_and_rig(self) -> None:
        if self.scene is None:
            return
        if self.intro_active:
            pose = self.intro_player.sample()
            target = pose.to_camera(self.scene.camera)
            self.scene.camera.position = target.position
            self.scene.camera.yaw = target.yaw
            self.scene.camera.pitch = target.pitch
            self.scene.camera.fov_y = target.fov_y
        else:
            self.base_camera.position = self.sim.eye_position()
            self.base_camera.yaw = self.sim.player_yaw
            self.base_camera.pitch = self.sim.player_pitch
            shaken = self.camera_shaker.pose()
            self.scene.camera.position = shaken.position
            self.scene.camera.yaw = shaken.yaw
            self.scene.camera.pitch = shaken.pitch
            self.scene.camera.fov_y = shaken.fov_y
        if 0 <= self._lantern_index < len(self.scene.point_lights):
            self.scene.point_lights[self._lantern_index] = replace(
                self.scene.point_lights[self._lantern_index],
                position=self.scene.camera.position,
            )
        if self.camera_rig is not None:
            self.camera_rig.sync()

    def _consume_events(self) -> None:
        for event in self.sim.events:
            self.audio.play_event(event)
            if event.startswith("relic_collected:"):
                idx = int(event.split(":")[1])
                pos = self.sim.level.world_center(self.sim.level.relic_cells[idx], 1.1)
                self.particles.burst("sparkle", 18, origin=pos)
            elif event == "gate_opened":
                self.animations.loop = False
                self.animations.play("gate_opening")
                self.camera_shaker.add(0.25)
            elif event == "alarm_triggered":
                self.particles.burst(
                    "alarm",
                    20,
                    origin=self.sim.level.world_center(self.sim.level.alarm_cell, 0.6),
                )
                self.camera_shaker.add(0.35)
            elif event == "decoy_deployed" and self.sim.decoy_position is not None:
                self.particles.burst("decoy", 14, origin=self.sim.decoy_position)
            elif event == "player_hit":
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

        if self._switch_lever_node is not None:
            self._switch_lever_node.material = (
                self._mat_switch_open if self.sim.gate_open else self._mat_switch_locked
            )

        if self._decoy_node is not None:
            if self.sim.decoy_position is not None:
                self._decoy_node.visible = True
                self._decoy_node.transform = Transform(
                    position=self.sim.decoy_position,
                    scale=self._decoy_node.transform.scale,
                )
            else:
                self._decoy_node.visible = False

        for idx, sentinel in enumerate(self.sim.sentinels):
            if idx < len(self._sentinel_roots):
                root = self._sentinel_roots[idx]
                root.transform = Transform(
                    position=Vec3(sentinel.position.x, 0.0, sentinel.position.z),
                    rotation=Quat.from_axis_angle(Vec3.UP, -sentinel.yaw),
                )
            if idx < len(self.sentinel_machines):
                machine = self.sentinel_machines[idx]
                machine.set_parameter("alertness", sentinel.alertness)
                pose = machine.advance(dt)
                remapped = {
                    f"sentinel_{idx}_ring"
                    if key == "sentinel_ring"
                    else f"sentinel_{idx}_eye"
                    if key == "sentinel_eye"
                    else key: value
                    for key, value in pose.items()
                }
                apply_pose(self.scene, remapped, mask={"position", "rotation"})

        if self._scanner_tip_node is not None:
            if self.sim.alert_level >= 1.5:
                self._scanner_tip_node.material = self._mat_tip_spotted
            elif self.sim.alert_level >= 0.5:
                self._scanner_tip_node.material = self._mat_tip_alert
            else:
                self._scanner_tip_node.material = self._mat_tip_hidden

    def _update_picking(self, actions: ActionState) -> None:
        if self.scene is None or self.intro_active or self.sim.outcome != "active":
            self.last_crosshair_hit = None
            return
        self._sync_camera_and_rig()
        cam = self.scene.camera
        hit = raycast_scene(
            self.scene,
            Ray(cam.position, cam.forward()),
            layer="interactive",
            max_distance=3.8,
        )
        if hit is not None and not self.sim._has_line_of_sight(
            cam.position, hit.point, max_range=3.8
        ):
            hit = None
        self.last_crosshair_hit = hit
        if hit is not None and "interact" in actions.pressed:
            name = hit.node_name
            if name in ("security_switch", "switch_indicator"):
                self.sim.flip_switch()
            elif name.startswith("relic_"):
                for idx in range(len(self.sim.relics)):
                    if f"relic_inst_{idx}" in hit.node_id or name == f"relic_{idx}":
                        self.sim.collect_relic(idx)
                        break

    def _crosshair_label(self) -> str | None:
        hit = self.last_crosshair_hit
        if hit is None or self.intro_active or self.sim.outcome != "active":
            return None
        name = hit.node_name
        if name in ("security_switch", "switch_indicator") and not self.sim.gate_open:
            return "(F) FLIP SECURITY SWITCH"
        if "relic" in name:
            return "(F) CLAIM RELIC"
        return None

    def update(self, dt: float, actions: ActionState) -> None:
        """Advance one fixed simulation and presentation step."""
        dt = max(0.0, float(dt))
        if actions is None:
            actions = ActionState()

        if "restart" in actions.pressed:
            self.reset()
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
            self.sim.step(dt, actions)

        self._update_picking(actions)
        self._consume_events()

        if self.scene is not None:
            self._sync_scene_nodes(dt)
            if self.lifecycle is not None and dt > 0.0:
                self.lifecycle.update(dt)
        if dt > 0.0:
            world_pose = self.animations.advance(dt)
            if self.scene is not None:
                apply_pose(self.scene, world_pose, mask={"scale"})
            if self.particles.alive_count() > 0:
                self.particles.step(
                    dt, self.sim.level.static_colliders(gate_open=self.sim.gate_open)
                )
            else:
                self.particles.step(dt)
            self.camera_shaker.update(dt)

        self._sync_camera_and_rig()

        if (
            self.persist
            and not self._profile_recorded
            and self.sim.outcome in ("escaped", "captured")
        ):
            self._profile_recorded = True
            record_run(self.sim.snapshot())

    def snapshot(self) -> dict[str, object]:
        """Return JSON-safe simulation snapshot plus presentation flags."""
        data = self.sim.snapshot()
        data["intro_active"] = self.intro_active
        return data

    def full_state(self) -> dict[str, object]:
        """Return hidden replay state for Keystone full_state_hash verification."""
        return self.sim.full_state()

    def status(self) -> str:
        """Return compact HUD status string."""
        return (
            f"relics {self.sim.relics_collected}/3 - "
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
        )

    def testbed_report(self) -> dict[str, object]:
        """Return the unified JSON-safe Keystone subsystem testbed report."""
        return build_testbed_report(self)


class VaultBreakGameLive(VaultBreakGame):
    """Interactive desktop variant with profile persistence enabled."""

    def __init__(self, *, seed: int = 42, skip_intro: bool = False) -> None:
        super().__init__(seed=seed, skip_intro=skip_intro, persist=True)
