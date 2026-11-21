"""Deterministic multi-floor stealth simulation for VaultBreak."""

from __future__ import annotations

import math
from dataclasses import dataclass

from keystone.broadphase import SpatialGrid
from keystone.character import CharacterBody, CharacterController
from keystone.input import ActionState
from keystone.math3d import Vec3
from keystone.nav_agent import NavAgent
from keystone.pathfinding import Cell
from keystone.physics import AABB, Ray, Sphere, ray_sphere, raycast, resolve_sphere_aabb
from keystone.replay import CommandLog
from keystone.rng import RandomStream
from keystone.triggers import TriggerTracker, TriggerVolume

from vaultbreak.level import (
    RELIC_NAMES,
    DifficultySpec,
    SecurityCameraSpec,
    VaultLevel,
    build_vault_level,
    get_difficulty,
    is_laser_active,
    platform_pose_and_velocity,
)

MAX_PITCH = math.radians(85.0)
PLAYER_HALF = Vec3(0.35, 0.9, 0.35)
SENTINEL_HALF = Vec3(0.35, 0.85, 0.35)
WALK_SPEED = 4.2
CROUCH_SPEED = 2.4
SPRINT_SPEED = 6.4
JUMP_SPEED = 7.4
PATROL_SPEED = 2.5
CHASE_SPEED = 3.4
VISION_HALF_ANGLE_RAD = math.radians(57.5)
VISION_CONE_COS = math.cos(VISION_HALF_ANGLE_RAD)
CAMERA_HALF_ANGLE_RAD = math.radians(42.0)
CAMERA_CONE_COS = math.cos(CAMERA_HALF_ANGLE_RAD)
HEAR_CROUCH_RANGE = 1.1
HEAR_WALK_RANGE = 2.8
HEAR_SPRINT_RANGE = 5.5


@dataclass(slots=True)
class SentinelState:
    """Mutable state for one patrolling/pursuing vault sentinel."""

    index: int
    name: str
    agent: NavAgent
    patrol_route: tuple[Cell, ...]
    patrol_index: int = 0
    state: str = "patrol"
    alertness: float = 0.0
    suspicion: float = 0.0
    alert_timer: float = 0.0
    replan_timer: float = 0.0
    stun_timer: float = 0.0
    # Suspicion raised by a noise lure, not by seeing the player. Scoring uses
    # it, and it is covered in full_state()["cooldowns"]["lure_suspicion"].
    lure_suspicion: bool = False
    yaw: float = 0.0

    @property
    def position(self) -> Vec3:
        return self.agent.position


@dataclass(slots=True)
class CameraState:
    """Mutable state for one sweeping security camera."""

    index: int
    spec: SecurityCameraSpec
    yaw: float
    suspicion: float = 0.0
    disabled_timer: float = 0.0
    alert_cooldown: float = 0.0


@dataclass(slots=True)
class EmpOrbState:
    """Flying EMP/smoke projectile resolved against level geometry via Sphere/AABB physics."""

    position: Vec3
    velocity: Vec3
    radius: float = 0.22
    fuse: float = 0.45


@dataclass(slots=True)
class SmokeCloudState:
    """Active EMP smoke sphere that blocks sentinel and camera line of sight."""

    center: Vec3
    radius: float = 3.2
    timer: float = 4.5


class VaultSim:
    """Deterministic fixed-step simulation for the VaultBreak relic heist."""

    def __init__(
        self,
        seed: int = 42,
        level: VaultLevel | None = None,
        *,
        floor: int = 1,
        difficulty: str = "standard",
    ) -> None:
        self.seed = int(seed)
        self.difficulty_spec: DifficultySpec = get_difficulty(difficulty)
        self.difficulty = self.difficulty_spec.name
        self.level = level if level is not None else build_vault_level(floor)
        self.floor = self.level.floor

        self.rng = RandomStream(self.seed)
        self.sentinel_rng = self.rng.fork("sentinels")
        self.fx_rng = self.rng.fork("fx")
        self.controller = CharacterController(gravity=24.0, step_height=0.45)
        self.broadphase = SpatialGrid(cell_size=4.0)
        self.triggers = TriggerTracker()
        self.command_log = CommandLog(seed=self.seed)

        self._wall_named_boxes: tuple[tuple[str, AABB], ...] = ()
        self._refresh_wall_boxes()
        self.player: CharacterBody = CharacterBody(
            position=self.level.world_center(
                self.level.player_spawn, PLAYER_HALF.y + self.controller.skin
            ),
            half_extents=PLAYER_HALF,
            on_ground=True,
        )
        self.player_yaw: float = 0.0
        self.player_pitch: float = 0.0
        self.crouching: bool = False
        self.time: float = 0.0
        self.score: int = 0
        self.max_integrity: int = self.difficulty_spec.integrity
        self.integrity: int = self.max_integrity
        self.gate_open: bool = False
        self.terminal_hacked: bool = False
        self.relics: list[bool] = [False, False, False]
        self.gold: list[bool] = [False] * len(self.level.gold_cells)
        self.gold_collected: int = 0
        self.times_spotted: int = 0
        # Presentation-only: camera alerts deny the ghost award but do not
        # increment times_spotted, so the debrief needs its own count.
        self.camera_sightings: int = 0
        # Cumulative flag: any camera reaching alert level at any frame.
        self.camera_tracked: bool = False
        # Cumulative sentinel sighting (non-lure suspicion >= 0.5), including
        # alert-level detection that later fades without a full chase.
        self.sentinel_tracked: bool = False
        self.hits_taken: int = 0
        self.ghost_bonus: int = 0
        self.par_bonus: int = 0
        self.unseen_claims: int = 0
        self.rank: str = "-"
        self.outcome: str = "active"
        self.damage_cooldown: float = 0.0
        self.decoy_cooldown: float = 0.0
        self.decoy_timer: float = 0.0
        self.decoy_position: Vec3 | None = None
        self.scan_cooldown: float = 0.0
        self.scan_timer: float = 0.0
        self.cloak_cooldown: float = 0.0
        self.cloak_timer: float = 0.0
        self.emp_cooldown: float = 0.0
        self.emp_uses: int = 0
        self.emp_orb: EmpOrbState | None = None
        self.smoke_cloud: SmokeCloudState | None = None
        self.alarm_cooldown: float = 0.0
        self.distance_moved: float = 0.0
        self.events: list[str] = []
        self.sentinels: list[SentinelState] = []
        self.cameras: list[CameraState] = []

        plat_pos, plat_vel = platform_pose_and_velocity(self.level.platform, 0.0)
        self.platform_position: Vec3 = plat_pos
        self.platform_velocity: Vec3 = plat_vel
        self.on_platform: bool = False

        self._populate_broadphase()
        self._init_sentinels()
        self._init_cameras()

    def _refresh_wall_boxes(self) -> None:
        self._wall_named_boxes = tuple(
            (f"wall_{idx}", box) for idx, box in enumerate(self.level.wall_boxes)
        )

    def _populate_broadphase(self) -> None:
        self.broadphase.clear()
        self.broadphase.insert("floor", self.level.floor_box)
        self.broadphase.insert("dais", self.level.dais_box)
        self.broadphase.insert(
            "platform",
            AABB(self.platform_position, self.level.platform.half_extents),
        )
        for key, box in self._wall_named_boxes:
            self.broadphase.insert(key, box)
        if not self.gate_open:
            self.broadphase.insert("gate", self.level.gate_box)

    def _init_sentinels(self) -> None:
        self.sentinels.clear()
        patrol_speed = PATROL_SPEED * self.difficulty_spec.sentinel_speed_scale
        for idx, route in enumerate(self.level.patrol_routes):
            start_cell = route[0]
            sentinel_ctrl = CharacterController(gravity=24.0, step_height=0.45)
            start_pos = self.level.world_center(
                start_cell, SENTINEL_HALF.y + sentinel_ctrl.skin
            )
            body = CharacterBody(
                position=start_pos,
                half_extents=SENTINEL_HALF,
                on_ground=True,
            )
            agent = NavAgent(
                self.level.nav_grid_locked,
                sentinel_ctrl,
                body,
                cell_size=self.level.tile_size,
                origin=self.level.origin,
                height=SENTINEL_HALF.y + sentinel_ctrl.skin,
                speed=patrol_speed,
                arrive_radius=0.25,
                diagonal=True,
                smooth=True,
                separation_weight=1.5,
            )
            next_index = 1 % len(route)
            agent.set_goal(route[next_index])
            next_pos = self.level.world_center(route[next_index], start_pos.y)
            init_yaw = math.atan2(next_pos.x - start_pos.x, -(next_pos.z - start_pos.z))
            self.sentinels.append(
                SentinelState(
                    index=idx,
                    name=f"sentinel_{idx}",
                    agent=agent,
                    patrol_route=route,
                    patrol_index=next_index,
                    yaw=init_yaw,
                )
            )

    def _init_cameras(self) -> None:
        self.cameras = [
            CameraState(index=idx, spec=spec, yaw=spec.base_yaw)
            for idx, spec in enumerate(self.level.cameras)
        ]

    @property
    def relics_collected(self) -> int:
        return sum(1 for collected in self.relics if collected)

    @property
    def alert_level(self) -> float:
        if not self.sentinels:
            return 0.0
        return max(s.alertness for s in self.sentinels)

    @property
    def camera_suspicion(self) -> float:
        """Peak suspicion across cameras only (sentinels use alert_level)."""
        return max((cam.suspicion for cam in self.cameras), default=0.0)

    @property
    def witness_alert(self) -> float:
        """Peak sentinel alertness excluding noise-only investigation lures."""
        return max(
            (s.alertness for s in self.sentinels if not s.lure_suspicion),
            default=0.0,
        )

    @property
    def witness_suspicion(self) -> float:
        """Peak suspicion from sensors that actually observed the player.

        Noise lures raise a guard's suspicion without any sighting, so they
        must not forfeit unseen claims or the ghost award.
        """
        guard_max = max(
            (
                sentinel.suspicion
                for sentinel in self.sentinels
                if not sentinel.lure_suspicion
            ),
            default=0.0,
        )
        return max(guard_max, self.camera_suspicion)

    @property
    def max_suspicion(self) -> float:
        s_max = max((s.suspicion for s in self.sentinels), default=0.0)
        c_max = max((c.suspicion for c in self.cameras), default=0.0)
        return max(s_max, c_max)

    def active_lasers(self) -> tuple[bool, ...]:
        """Return active state for each floor laser barrier."""
        if self.gate_open:
            return tuple(False for _ in self.level.lasers)
        return tuple(is_laser_active(laser, self.time) for laser in self.level.lasers)

    def eye_position(self) -> Vec3:
        """Return the player's first-person eye position."""
        eye_height = 1.05 if self.crouching else 1.55
        return Vec3(
            self.player.position.x,
            self.player.position.y - self.player.half_extents.y + eye_height,
            self.player.position.z,
        )

    def camera_world_position(self, cam: CameraState) -> Vec3:
        """Return the lens world position for a wall-mounted security camera."""
        base = self.level.world_center(cam.spec.cell, 2.55)
        fwd_x = math.sin(cam.spec.base_yaw)
        fwd_z = -math.cos(cam.spec.base_yaw)
        return Vec3(base.x + fwd_x * 1.05, base.y, base.z + fwd_z * 1.05)

    def forward_horizontal(self) -> Vec3:
        """Return the horizontal unit forward vector for player yaw."""
        return Vec3(math.sin(self.player_yaw), 0.0, -math.cos(self.player_yaw))

    def right_horizontal(self) -> Vec3:
        """Return the horizontal unit right vector for player yaw."""
        return Vec3(math.cos(self.player_yaw), 0.0, math.sin(self.player_yaw))

    def _colliders_near(self, box: AABB) -> list[AABB]:
        query_box = AABB(
            box.center,
            Vec3(
                box.half_extents.x + 2.0,
                box.half_extents.y + 2.5,
                box.half_extents.z + 2.0,
            ),
        )
        result: list[AABB] = []
        for key in self.broadphase.query(query_box):
            found = self.broadphase.get(key)
            if found is not None:
                result.append(found)
        return result

    def _trigger_volumes(self) -> list[TriggerVolume]:
        volumes: list[TriggerVolume] = []
        for idx, cell in enumerate(self.level.relic_cells):
            if not self.relics[idx]:
                pos = self.level.world_center(cell, 0.9)
                volumes.append(TriggerVolume(f"relic_{idx}", AABB(pos, Vec3(0.75, 1.0, 0.75))))
        for idx, cell in enumerate(self.level.gold_cells):
            if not self.gold[idx]:
                pos = self.level.world_center(cell, 0.6)
                volumes.append(TriggerVolume(f"gold_{idx}", AABB(pos, Vec3(0.65, 1.0, 0.65))))
        if not self.gate_open:
            for laser in self.level.lasers:
                if is_laser_active(laser, self.time):
                    volumes.append(TriggerVolume(laser.name, laser.box))
        alarm_pos = self.level.world_center(self.level.alarm_cell, 0.6)
        volumes.append(TriggerVolume("alarm_pad", AABB(alarm_pos, Vec3(0.75, 0.6, 0.75))))
        ext_pos = self.level.world_center(self.level.extraction_cell, 0.9)
        volumes.append(TriggerVolume("extraction_zone", AABB(ext_pos, Vec3(0.85, 1.0, 0.85))))
        return volumes

    def flip_switch(self) -> bool:
        """Unlock the inner sanctum gate, disable lasers, and allow sentinels through."""
        if self.gate_open or self.outcome != "active":
            return False
        self.gate_open = True
        self.broadphase.remove("gate")
        self.score += 150
        self.events.append("gate_opened")
        for sentinel in self.sentinels:
            sentinel.agent.grid = self.level.nav_grid_open
            sentinel.agent.replan()
        return True

    def hack_terminal(self) -> bool:
        """Disable all security cameras and breach the secret wall via TileMap.with_cell."""
        if self.terminal_hacked or self.outcome != "active":
            return False
        self.terminal_hacked = True
        self.score += 200
        self.level = self.level.with_secret_opened()
        self._refresh_wall_boxes()
        self._populate_broadphase()
        for cam in self.cameras:
            cam.disabled_timer = max(cam.disabled_timer, 14.0)
            cam.suspicion = 0.0
        for sentinel in self.sentinels:
            sentinel.agent.grid = (
                self.level.nav_grid_open if self.gate_open else self.level.nav_grid_locked
            )
            sentinel.agent.replan()
        self.events.append("terminal_hacked")
        return True

    def _claim_is_unseen(self) -> bool:
        """A claim is unseen only if no sensor is tracking or has tracked us."""
        return (
            self.witness_alert < 0.5
            and self.witness_suspicion < 0.5
            and not self.camera_tracked
            and not self.sentinel_tracked
            and self.times_spotted == 0
            and self.camera_sightings == 0
        )

    def collect_relic(self, index: int) -> bool:
        """Collect relic ``index`` if not already taken."""
        if not 0 <= index < len(self.relics):
            return False
        if self.relics[index] or self.outcome != "active":
            return False
        self.relics[index] = True
        self.score += 300
        # A claim is "unseen" only while no sentinel is alerted AND no sensor
        # (including a security camera) is currently tracking the player.
        if self._claim_is_unseen():
            self.unseen_claims += 1
            self.score += 40
        self.events.append(f"relic_collected:{index}:{RELIC_NAMES[index]}")
        if self.relics_collected == len(self.relics):
            self.events.append("all_relics")
        return True

    def collect_gold(self, index: int) -> bool:
        """Collect bonus gold cache ``index``."""
        if not 0 <= index < len(self.gold):
            return False
        if self.gold[index] or self.outcome != "active":
            return False
        self.gold[index] = True
        self.gold_collected += 1
        self.score += 100
        if self._claim_is_unseen():
            self.unseen_claims += 1
            self.score += 40
        self.events.append(f"gold_collected:{index}")
        return True

    def deploy_decoy(self) -> bool:
        """Emit an acoustic decoy ping in front of the player to lure nearest sentinel."""
        if self.outcome != "active" or self.decoy_cooldown > 0.0:
            return False
        if not any(
            s.stun_timer <= 0.0 and s.state != "chase" for s in self.sentinels
        ):
            # Nobody can be redirected; do not spend the cooldown or emit
            # cues for a decoy that would have no effect.
            return False
        probe = self.player.position + self.forward_horizontal() * 2.5
        target_cell = self.level.nearest_open_cell(probe, gate_open=self.gate_open)
        # Only spend the cooldown and emit cues once a guard actually takes
        # the bait; an unreachable ping must not look like a successful decoy.
        if not self._lure_nearest_sentinel(target_cell, duration=5.0):
            return False
        self.decoy_position = self.level.world_center(target_cell, 0.35)
        self.decoy_timer = 5.0
        self.decoy_cooldown = 6.0
        self.events.append("decoy_deployed")
        return True

    def activate_scan(self) -> bool:
        """Activate the Pulse Scanner sonar ring."""
        if self.outcome != "active" or self.scan_cooldown > 0.0:
            return False
        self.scan_timer = 2.8
        self.scan_cooldown = 5.0
        self.events.append("scan_pulse")
        return True

    def activate_cloak(self) -> bool:
        """Activate Shadow Veil cloak to shrink detection cones and bypass lasers."""
        if self.outcome != "active" or self.cloak_cooldown > 0.0:
            return False
        self.cloak_timer = 3.5
        self.cloak_cooldown = 10.0
        self.events.append("cloak_activated")
        return True

    def launch_emp(self) -> bool:
        """Launch a bouncing EMP/smoke sphere that stuns sentinels and blocks vision."""
        if self.outcome != "active" or self.emp_cooldown > 0.0 or self.emp_orb is not None:
            return False
        fwd = self.forward_horizontal()
        spawn = self.eye_position() + fwd * 0.65
        velocity = fwd * 8.5 + Vec3(0.0, 2.4, 0.0)
        self.emp_orb = EmpOrbState(position=spawn, velocity=velocity, radius=0.22, fuse=0.45)
        self.emp_cooldown = 12.0
        self.emp_uses += 1
        self.events.append("emp_launched")
        return True

    def _lure_nearest_sentinel(self, cell: Cell, *, duration: float) -> bool:
        if not self.sentinels:
            return False
        target_pos = self.level.world_center(cell, SENTINEL_HALF.y)
        # A guard already chasing cannot be redirected; try the next nearest
        # one instead of silently wasting the decoy/alarm/camera alert.
        candidates = [
            s
            for s in self.sentinels
            if s.stun_timer <= 0.0
            and s.state != "chase"
            and s.agent.grid.in_bounds(cell)
            and s.agent.grid.is_open(cell)
        ]
        if not candidates:
            return False
        nearest = min(
            candidates,
            key=lambda s: (s.position - target_pos).length_squared(),
        )
        if not nearest.agent.set_goal(cell):
            return False
        # Preserve a genuine sighting: a guard already suspicious from
        # seeing the player must stay a witness even if a noise lure also
        # redirects it. Only pure noise investigations are flagged.
        genuine = nearest.suspicion >= 0.5 and not nearest.lure_suspicion
        nearest.state = "alert"
        nearest.suspicion = max(nearest.suspicion, 0.85)
        nearest.alertness = max(1.0, nearest.suspicion)
        nearest.lure_suspicion = not genuine
        nearest.alert_timer = duration
        return True

    def _has_line_of_sight(
        self,
        origin: Vec3,
        target: Vec3,
        *,
        max_range: float,
        respect_smoke: bool = True,
    ) -> bool:
        delta = target - origin
        dist_sq = delta.length_squared()
        if dist_sq < 1e-9:
            return True
        dist = math.sqrt(dist_sq)
        if dist > max_range:
            return False
        ray = Ray(origin, delta / dist, t_max=dist)
        if respect_smoke and self.smoke_cloud is not None:
            smoke_hit = ray_sphere(ray, Sphere(self.smoke_cloud.center, self.smoke_cloud.radius))
            if smoke_hit is not None and smoke_hit <= dist:
                return False
        colliders: tuple[tuple[str, AABB], ...] = (
            self._wall_named_boxes
            if self.gate_open
            else (*self._wall_named_boxes, ("gate", self.level.gate_box))
        )
        hit = raycast(ray, colliders)
        if hit is not None and hit.distance < dist - 0.1:
            return False
        return True

    def _sentinel_detects_player(
        self, sentinel: SentinelState, sprinting: bool
    ) -> tuple[bool, float]:
        """Return ``(detected, speed_factor)`` using directional cone + hearing."""
        if sentinel.stun_timer > 0.0:
            return False, 0.0
        sentinel_eye = Vec3(sentinel.position.x, 1.35, sentinel.position.z)
        player_eye = self.eye_position()
        dx = player_eye.x - sentinel_eye.x
        dz = player_eye.z - sentinel_eye.z
        dist_xz = math.hypot(dx, dz)

        if self.cloak_timer > 0.0:
            if dist_xz <= 2.0 and self._has_line_of_sight(
                sentinel_eye, player_eye, max_range=2.2
            ):
                return True, 1.2
            return False, 0.0

        hear_range = (
            HEAR_SPRINT_RANGE
            if sprinting
            else (HEAR_CROUCH_RANGE if self.crouching else HEAR_WALK_RANGE)
        )
        sight_range = (
            self.difficulty_spec.sprint_sight_range
            if sprinting
            else self.difficulty_spec.sight_range
        )
        # Hearing is acoustic: smoke occludes sight, not sound.
        if dist_xz <= hear_range and self._has_line_of_sight(
            sentinel_eye, player_eye, max_range=hear_range + 0.5, respect_smoke=False
        ):
            return True, 1.4 if dist_xz <= 2.2 else 1.0

        if dist_xz > sight_range or dist_xz < 1e-6:
            return False, 0.0

        fwd_x = math.sin(sentinel.yaw)
        fwd_z = -math.cos(sentinel.yaw)
        dot = (dx * fwd_x + dz * fwd_z) / dist_xz
        if dot < VISION_CONE_COS:
            return False, 0.0

        if not self._has_line_of_sight(sentinel_eye, player_eye, max_range=sight_range):
            return False, 0.0
        closeness = 1.6 if dist_xz < 4.0 else 1.0
        if self.crouching:
            closeness *= 0.65
        return True, closeness

    def _update_cameras(self, dt: float) -> None:
        player_eye = self.eye_position()
        for cam in self.cameras:
            cam.disabled_timer = max(0.0, cam.disabled_timer - dt)
            cam.alert_cooldown = max(0.0, cam.alert_cooldown - dt)
            cam.yaw = cam.spec.base_yaw + math.sin(self.time * cam.spec.sweep_speed) * cam.spec.sweep_rad
            if cam.disabled_timer > 0.0 or self.cloak_timer > 0.0:
                cam.suspicion = max(0.0, cam.suspicion - 0.8 * dt)
                continue
            origin = self.camera_world_position(cam)
            dx = player_eye.x - origin.x
            dz = player_eye.z - origin.z
            dist_xz = math.hypot(dx, dz)
            seen = False
            if 0.2 <= dist_xz <= cam.spec.sight_range:
                fwd_x = math.sin(cam.yaw)
                fwd_z = -math.cos(cam.yaw)
                dot = (dx * fwd_x + dz * fwd_z) / dist_xz
                if dot >= CAMERA_CONE_COS and self._has_line_of_sight(
                    origin, player_eye, max_range=cam.spec.sight_range + 1.5
                ):
                    seen = True
            if seen:
                rate = 0.85 * self.difficulty_spec.sentinel_speed_scale * (0.65 if self.crouching else 1.0)
                was_suspicious = cam.suspicion >= 1.0
                cam.suspicion = min(1.0, cam.suspicion + rate * dt)
                # One continuous watch is one sighting: fire on the rising
                # edge only, while the cooldown still governs guard re-lures.
                if not was_suspicious and cam.suspicion >= 1.0:
                    # A fresh acquisition is a sighting even if the guard
                    # re-lure cooldown is still running; the cooldown only
                    # decides whether to divert a sentinel this frame.
                    self.camera_sightings += 1
                    self.events.append(f"camera_alert:{cam.index}")
                    if cam.alert_cooldown <= 0.0:
                        cell = self.level.nearest_open_cell(
                            self.player.position, gate_open=self.gate_open
                        )
                        # Only spend the re-lure cooldown when a guard was
                        # actually diverted, matching decoy/alarm behaviour.
                        if self._lure_nearest_sentinel(cell, duration=4.5):
                            cam.alert_cooldown = 5.0
            else:
                cam.suspicion = max(0.0, cam.suspicion - 0.65 * dt)
            if cam.suspicion >= 0.5:
                self.camera_tracked = True

    def _update_emp_and_smoke(self, dt: float) -> None:
        if self.smoke_cloud is not None:
            self.smoke_cloud.timer = max(0.0, self.smoke_cloud.timer - dt)
            if self.smoke_cloud.timer == 0.0:
                self.smoke_cloud = None

        orb = self.emp_orb
        if orb is None:
            return
        vel = Vec3(orb.velocity.x, orb.velocity.y - 14.0 * dt, orb.velocity.z)
        pos = orb.position + vel * dt
        sphere = Sphere(pos, orb.radius)
        nearby = self._colliders_near(AABB(pos, Vec3(orb.radius, orb.radius, orb.radius)))
        for box in nearby:
            resolved = resolve_sphere_aabb(sphere, box)
            if resolved != pos:
                delta = resolved - pos
                vx = -vel.x * 0.45 if abs(delta.x) > 1e-6 else vel.x * 0.85
                vy = max(1.2, -vel.y * 0.45) if delta.y > 1e-6 else vel.y
                vz = -vel.z * 0.45 if abs(delta.z) > 1e-6 else vel.z * 0.85
                pos = resolved
                vel = Vec3(vx, vy, vz)
                sphere = Sphere(pos, orb.radius)

        orb.position = pos
        orb.velocity = vel
        orb.fuse = max(0.0, orb.fuse - dt)
        if orb.fuse <= 0.0:
            self._detonate_emp(pos)

    def _detonate_emp(self, center: Vec3) -> None:
        self.emp_orb = None
        smoke_center = Vec3(center.x, max(0.8, center.y), center.z)
        self.smoke_cloud = SmokeCloudState(center=smoke_center, radius=3.2, timer=4.5)
        for sentinel in self.sentinels:
            if (sentinel.position - center).length() <= 4.8:
                sentinel.stun_timer = 4.5
                sentinel.suspicion = 0.0
                sentinel.alertness = 0.0
                sentinel.state = "patrol"
                # Clear chase residue: a stunned guard must not keep chase
                # speed or a stale alert timer when the stun wears off.
                sentinel.alert_timer = 0.0
                sentinel.agent.speed = PATROL_SPEED * self.difficulty_spec.sentinel_speed_scale
                # Retarget to the patrol route immediately, otherwise the
                # guard wakes and walks to the old player cell instead.
                sentinel.agent.set_goal(
                    sentinel.patrol_route[sentinel.patrol_index]
                )
        for cam in self.cameras:
            if (self.camera_world_position(cam) - center).length() <= 6.5:
                # Never shorten a longer disable already earned by a hack.
                cam.disabled_timer = max(cam.disabled_timer, 8.0)
                cam.suspicion = 0.0
        self.events.append("emp_detonated")

    def _apply_damage(self, event_name: str) -> None:
        if self.damage_cooldown > 0.0 or self.outcome != "active":
            return
        self.integrity = max(0, self.integrity - 1)
        self.hits_taken += 1
        self.damage_cooldown = 1.5
        self.events.append(event_name)
        if self.integrity == 0:
            self.outcome = "captured"
            self.events.append("captured")

    def _update_platform_and_player(
        self, dt: float, actions: ActionState, sprinting: bool
    ) -> None:
        prev_plat = AABB(self.platform_position, self.level.platform.half_extents)
        next_pos, next_vel = platform_pose_and_velocity(self.level.platform, self.time)
        self.platform_position = next_pos
        self.platform_velocity = next_vel
        self.broadphase.insert(
            "platform",
            AABB(self.platform_position, self.level.platform.half_extents),
        )

        feet_y = self.player.position.y - self.player.half_extents.y
        plat_top = prev_plat.center.y + prev_plat.half_extents.y
        riding = (
            self.player.on_ground
            and abs(feet_y - plat_top) <= 0.14
            and abs(self.player.position.x - prev_plat.center.x)
            <= prev_plat.half_extents.x + self.player.half_extents.x + 0.06
            and abs(self.player.position.z - prev_plat.center.z)
            <= prev_plat.half_extents.z + self.player.half_extents.z + 0.06
        )
        self.on_platform = bool(riding)

        if "crouch" in actions.pressed:
            self.crouching = not self.crouching
        if sprinting:
            self.crouching = False

        self.player_yaw = (self.player_yaw + float(actions.look_yaw)) % math.tau
        self.player_pitch = max(
            -MAX_PITCH, min(MAX_PITCH, self.player_pitch + float(actions.look_pitch))
        )
        fwd = self.forward_horizontal()
        right = self.right_horizontal()
        move_dir = fwd * float(actions.forward) + right * float(actions.right)
        length_sq = move_dir.length_squared()
        if length_sq > 1.0:
            move_dir = move_dir / math.sqrt(length_sq)
        speed = SPRINT_SPEED if sprinting else (CROUCH_SPEED if self.crouching else WALK_SPEED)
        wish = move_dir * speed

        body = self.player
        if "jump" in actions.pressed and body.on_ground:
            self.crouching = False
            body = CharacterBody(
                position=body.position,
                half_extents=body.half_extents,
                velocity=Vec3(body.velocity.x, JUMP_SPEED, body.velocity.z),
                on_ground=False,
            )
            self.events.append("player_jump")

        prev_pos = body.position
        nearby = self._colliders_near(body.box())
        self.player = self.controller.step(
            body,
            wish,
            dt,
            nearby,
            platform_velocity=next_vel if riding else None,
        )
        delta_xz = Vec3(
            self.player.position.x - prev_pos.x,
            0.0,
            self.player.position.z - prev_pos.z,
        )
        self.distance_moved += delta_xz.length()

    def _update_triggers_and_actions(self, actions: ActionState) -> None:
        events = self.triggers.update(self.player.box(), self._trigger_volumes())
        for name in events.entered:
            if name.startswith("relic_"):
                idx = int(name.split("_", 1)[1])
                self.collect_relic(idx)
            elif name.startswith("gold_"):
                idx = int(name.split("_", 1)[1])
                self.collect_gold(idx)
            elif name == "alarm_pad" and self.alarm_cooldown <= 0.0:
                # Only raise a real alarm (and burn the cooldown) if a guard
                # can actually respond; otherwise the pad is inert.
                if self._lure_nearest_sentinel(self.level.alarm_cell, duration=6.0):
                    self.alarm_cooldown = 4.0
                    self.events.append("alarm_triggered")
            elif name == "extraction_zone" and self.relics_collected == len(self.relics):
                self._complete_escape()

        # Abilities pressed this frame take effect before hazard damage: a
        # reactively-toggled cloak protects against a laser stepped into now.
        if "interact" in actions.pressed and self.outcome == "active":
            switch_pos = self.level.world_center(self.level.switch_cell, 1.0)
            if (switch_pos - self.player.position).length() <= 2.4:
                self.flip_switch()
            term_pos = self.level.world_center(self.level.terminal_cell, 1.0)
            if not self.terminal_hacked and (term_pos - self.player.position).length() <= 2.4:
                self.hack_terminal()

        if "distract" in actions.pressed and self.outcome == "active":
            self.deploy_decoy()
        if "scan" in actions.pressed and self.outcome == "active":
            self.activate_scan()
        if "cloak" in actions.pressed and self.outcome == "active":
            self.activate_cloak()
        if "emp" in actions.pressed and self.outcome == "active":
            self.launch_emp()

        for active_name in events.active:
            # The switch may have opened the gate this frame, powering down
            # lasers; re-check at damage time instead of trusting stale events.
            if (
                active_name.startswith("laser_")
                and self.cloak_timer <= 0.0
                and not self.gate_open
            ):
                if self.damage_cooldown <= 0.0 and self.outcome == "active":
                    idx = int(active_name.split("_", 1)[1])
                    self._apply_damage("laser_hit")
                    if 0 <= idx < len(self.level.lasers):
                        self._lure_nearest_sentinel(self.level.lasers[idx].cell, duration=5.0)

        if "extraction_zone" in events.active and self.relics_collected == len(self.relics):
            self._complete_escape()

    def _complete_escape(self) -> None:
        if self.outcome != "active":
            return
        self.outcome = "escaped"
        time_bonus = max(0, int((180.0 - self.time) * 2.0))
        # Camera sightings are cumulative like sentinel ones: a camera that
        # tracked us at any point (even partially) denies the unseen award,
        # but only FULL acquisitions (camera_sightings) count in the debrief.
        # Reuse the exact claim predicate so a visibly alerted guard can never
        # be scored as unseen at extraction.
        unseen = self._claim_is_unseen()
        unhurt = self.hits_taken == 0
        self.ghost_bonus = (400 if unseen else 0) + (250 if unhurt else 0)
        self.par_bonus = 250 if self.time <= self.level.par_time else 0
        self.score += 500 + time_bonus + self.ghost_bonus + self.par_bonus
        # Rank S is the stealth rank: it requires a clean, unseen, unhurt run.
        # A high score alone on a compromised run can only reach A.
        if unseen and unhurt:
            self.rank = "S"
        elif self.score >= 1800:
            self.rank = "A"
        elif self.score >= 1300:
            self.rank = "B"
        else:
            self.rank = "C"
        self.events.append("escaped")

    def _update_sentinels(self, dt: float, sprinting: bool) -> None:
        player_cell = self.level.nearest_open_cell(
            self.player.position, gate_open=self.gate_open
        )
        speed_scale = self.difficulty_spec.sentinel_speed_scale
        patrol_spd = PATROL_SPEED * speed_scale
        chase_spd = CHASE_SPEED * speed_scale

        for sentinel in self.sentinels:
            sentinel.replan_timer = max(0.0, sentinel.replan_timer - dt)
            if sentinel.stun_timer > 0.0:
                sentinel.stun_timer = max(0.0, sentinel.stun_timer - dt)
                sentinel.suspicion = 0.0
                sentinel.alertness = 0.0
                sentinel.state = "patrol"
                continue

            detected, urgency = self._sentinel_detects_player(sentinel, sprinting)
            if (
                sentinel.suspicion >= 0.5
                and not sentinel.lure_suspicion
            ):
                # Latch a real sentinel sighting so fading suspicion cannot
                # retroactively restore unseen-claim/ghost credit. Suspicion
                # this high only arises from a genuine detection (lures are
                # flagged separately).
                self.sentinel_tracked = True

            if detected:
                prev_state = sentinel.state
                sentinel.lure_suspicion = False
                sentinel.suspicion = min(
                    2.0,
                    sentinel.suspicion + self.difficulty_spec.alert_rate * urgency * dt,
                )
                sentinel.alertness = sentinel.suspicion
                if sentinel.suspicion >= 1.5:
                    if prev_state != "chase":
                        self.times_spotted += 1
                        self.events.append(f"sentinel_spotted:{sentinel.index}")
                    sentinel.state = "chase"
                    sentinel.alert_timer = 3.5
                    sentinel.agent.speed = chase_spd
                else:
                    sentinel.state = "alert"
                    sentinel.alert_timer = 2.5
                    sentinel.agent.speed = patrol_spd
                if sentinel.agent.goal != player_cell or sentinel.replan_timer <= 0.0:
                    sentinel.agent.set_goal(player_cell)
                    sentinel.replan_timer = 0.25
            elif sentinel.alert_timer > 0.0:
                sentinel.alert_timer = max(0.0, sentinel.alert_timer - dt)
                sentinel.suspicion = max(0.55, sentinel.suspicion - 0.55 * dt)
                sentinel.alertness = sentinel.suspicion

                if sentinel.alert_timer == 0.0:
                    sentinel.state = "patrol"
                    sentinel.suspicion = 0.0
                    sentinel.alertness = 0.0
                    sentinel.lure_suspicion = False
                    sentinel.agent.speed = patrol_spd
                    sentinel.agent.set_goal(sentinel.patrol_route[sentinel.patrol_index])
            else:
                sentinel.suspicion = max(0.0, sentinel.suspicion - 0.8 * dt)
                sentinel.alertness = sentinel.suspicion
                sentinel.state = "patrol" if sentinel.suspicion < 0.5 else "alert"
                sentinel.agent.speed = patrol_spd
                if sentinel.agent.done or sentinel.agent.goal is None:
                    jitter = self.sentinel_rng.randint(0, 4)
                    step_inc = 2 if (jitter == 0 and len(sentinel.patrol_route) > 2) else 1
                    sentinel.patrol_index = (sentinel.patrol_index + step_inc) % len(
                        sentinel.patrol_route
                    )
                    sentinel.agent.set_goal(sentinel.patrol_route[sentinel.patrol_index])

            nearby = self._colliders_near(sentinel.agent.body.box())
            neighbours = [other.agent for other in self.sentinels if other is not sentinel]
            sentinel.agent.step(dt, nearby, neighbours=neighbours)

            vel = sentinel.agent.body.velocity
            if vel.x * vel.x + vel.z * vel.z > 0.01:
                sentinel.yaw = math.atan2(vel.x, -vel.z)

            dist_xz = math.hypot(
                sentinel.position.x - self.player.position.x,
                sentinel.position.z - self.player.position.z,
            )
            if dist_xz <= 1.05 and self.damage_cooldown <= 0.0 and self.outcome == "active":
                self._apply_damage("player_hit")

    def step(self, dt: float, actions: ActionState | None = None) -> None:
        """Advance the VaultBreak simulation by ``dt`` seconds."""
        if actions is None:
            actions = ActionState()
        # Events belong to this call, even when it is a no-op tick: leaving
        # them lets a later consumer replay sounds and particles twice.
        self.events.clear()
        if not math.isfinite(dt) or dt <= 0.0:
            return
        self.command_log.record(actions)

        if self.outcome != "active":
            return

        self.time += dt
        self.damage_cooldown = max(0.0, self.damage_cooldown - dt)
        self.decoy_cooldown = max(0.0, self.decoy_cooldown - dt)
        self.scan_cooldown = max(0.0, self.scan_cooldown - dt)
        self.scan_timer = max(0.0, self.scan_timer - dt)
        self.cloak_cooldown = max(0.0, self.cloak_cooldown - dt)
        self.cloak_timer = max(0.0, self.cloak_timer - dt)
        self.emp_cooldown = max(0.0, self.emp_cooldown - dt)
        self.alarm_cooldown = max(0.0, self.alarm_cooldown - dt)
        if self.decoy_timer > 0.0:
            self.decoy_timer = max(0.0, self.decoy_timer - dt)
            if self.decoy_timer == 0.0:
                self.decoy_position = None

        sprinting = "sprint" in actions.held
        self._update_platform_and_player(dt, actions, sprinting)
        self._update_emp_and_smoke(dt)
        self._update_triggers_and_actions(actions)
        if self.outcome == "active":
            self._update_cameras(dt)
            self._update_sentinels(dt, sprinting)

    def snapshot(self) -> dict[str, object]:
        """Return the JSON-safe public simulation snapshot."""
        player_cell = self.level.cell_from_world(self.player.position)
        return {
            "floor": self.floor,
            "floor_name": self.level.floor_name,
            "difficulty": self.difficulty,
            "time": round(self.time, 4),
            "score": self.score,
            "relics_collected": self.relics_collected,
            "relics_total": len(self.relics),
            "relics": list(self.relics),
            "gold_collected": self.gold_collected,
            "gold_total": len(self.gold),
            "integrity": self.integrity,
            "max_integrity": self.max_integrity,
            "gate_open": self.gate_open,
            "terminal_hacked": self.terminal_hacked,
            "secret_opened": self.level.secret_opened,
            "crouching": self.crouching,
            "on_platform": self.on_platform,
            "alert_level": round(self.alert_level, 3),
            "max_suspicion": round(self.max_suspicion, 3),
            "times_spotted": self.times_spotted,
            "camera_sightings": self.camera_sightings,
            "hits_taken": self.hits_taken,
            "ghost_bonus": self.ghost_bonus,
            "par_time": self.level.par_time,
            "par_bonus": self.par_bonus,
            "unseen_claims": self.unseen_claims,
            "rank": self.rank,
            "outcome": self.outcome,
            "player_pos": [
                round(self.player.position.x, 4),
                round(self.player.position.y, 4),
                round(self.player.position.z, 4),
            ],
            "player_yaw": round(self.player_yaw, 4),
            "player_cell": [player_cell[0], player_cell[1]],
            "on_ground": self.player.on_ground,
            "decoy_cooldown": round(self.decoy_cooldown, 3),
            "scan_cooldown": round(self.scan_cooldown, 3),
            "scan_active": self.scan_timer > 0.0,
            "cloak_cooldown": round(self.cloak_cooldown, 3),
            "cloak_active": self.cloak_timer > 0.0,
            "emp_cooldown": round(self.emp_cooldown, 3),
            "emp_active": self.emp_orb is not None,
            "emp_uses": self.emp_uses,
            "smoke_active": self.smoke_cloud is not None,
            "active_lasers": list(self.active_lasers()),
            "distance_moved": round(self.distance_moved, 4),
            "platform_pos": [
                round(self.platform_position.x, 4),
                round(self.platform_position.y, 4),
                round(self.platform_position.z, 4),
            ],
            "cameras": [
                {
                    "name": c.spec.name,
                    "yaw": round(c.yaw, 4),
                    "suspicion": round(c.suspicion, 3),
                    "disabled": c.disabled_timer > 0.0,
                }
                for c in self.cameras
            ],
            "sentinels": [
                {
                    "name": s.name,
                    "state": s.state,
                    "suspicion": round(s.suspicion, 3),
                    "stunned": s.stun_timer > 0.0,
                    "yaw": round(s.yaw, 4),
                    "pos": [
                        round(s.position.x, 4),
                        round(s.position.y, 4),
                        round(s.position.z, 4),
                    ],
                }
                for s in self.sentinels
            ],
        }

    def full_state(self) -> dict[str, object]:
        """Return hidden replay state under Keystone STATE_SECTIONS."""
        return {
            "rng": {
                "main": self.rng.snapshot().to_dict(),
                "sentinels": self.sentinel_rng.snapshot().to_dict(),
                "fx": self.fx_rng.snapshot().to_dict(),
            },
            "spawn_queue": [
                {
                    "name": s.name,
                    "state": s.state,
                    "patrol_index": s.patrol_index,
                    "waypoint_index": s.agent.follower.index,
                    "stun_timer": round(s.stun_timer, 4),
                    "suspicion": round(s.suspicion, 6),
                    "alert_timer": round(s.alert_timer, 6),
                    "speed": round(s.agent.speed, 6),
                    "yaw": round(s.yaw, 6),
                    "goal": None if s.agent.goal is None else list(s.agent.goal),
                    "path": [
                        [round(pt.x, 4), round(pt.y, 4), round(pt.z, 4)]
                        for pt in s.agent.follower.path
                    ],
                }
                for s in self.sentinels
            ],
            "velocity": {
                "player": [
                    round(self.player.velocity.x, 6),
                    round(self.player.velocity.y, 6),
                    round(self.player.velocity.z, 6),
                ],
                "platform": [
                    round(self.platform_velocity.x, 6),
                    round(self.platform_velocity.y, 6),
                    round(self.platform_velocity.z, 6),
                ],
                "sentinels": [
                    [
                        round(s.agent.body.velocity.x, 6),
                        round(s.agent.body.velocity.y, 6),
                        round(s.agent.body.velocity.z, 6),
                    ]
                    for s in self.sentinels
                ],
            },
            "cooldowns": {
                "damage": round(self.damage_cooldown, 6),
                "decoy": round(self.decoy_cooldown, 6),
                "scan": round(self.scan_cooldown, 6),
                "cloak": round(self.cloak_cooldown, 6),
                "emp": round(self.emp_cooldown, 6),
                "alarm": round(self.alarm_cooldown, 6),
                "smoke": round(self.smoke_cloud.timer, 6) if self.smoke_cloud is not None else 0.0,
                "camera_alerts": [round(c.alert_cooldown, 6) for c in self.cameras],
                "camera_disabled": [round(c.disabled_timer, 6) for c in self.cameras],
                "camera_suspicion": [round(c.suspicion, 6) for c in self.cameras],
                "triggers_active": sorted(str(name) for name in self.triggers.active),
                "replan": [round(s.replan_timer, 6) for s in self.sentinels],
                "player_yaw": round(self.player_yaw, 6),
                "player_pitch": round(self.player_pitch, 6),
                "camera_tracked": self.camera_tracked,
                "sentinel_tracked": self.sentinel_tracked,
                "gold": list(self.gold),
                "lure_suspicion": [s.lure_suspicion for s in self.sentinels],
                "cloak_active": round(self.cloak_timer, 6),
                "scan_active": round(self.scan_timer, 6),
                "decoy_active": round(self.decoy_timer, 6),
                "emp_orb": (
                    None
                    if self.emp_orb is None
                    else {
                        "position": [
                            round(self.emp_orb.position.x, 6),
                            round(self.emp_orb.position.y, 6),
                            round(self.emp_orb.position.z, 6),
                        ],
                        "velocity": [
                            round(self.emp_orb.velocity.x, 6),
                            round(self.emp_orb.velocity.y, 6),
                            round(self.emp_orb.velocity.z, 6),
                        ],
                        "fuse": round(self.emp_orb.fuse, 6),
                    }
                ),
                "smoke_center": (
                    None
                    if self.smoke_cloud is None
                    else [
                        round(self.smoke_cloud.center.x, 6),
                        round(self.smoke_cloud.center.y, 6),
                        round(self.smoke_cloud.center.z, 6),
                        round(self.smoke_cloud.radius, 6),
                    ]
                ),
            },
        }
