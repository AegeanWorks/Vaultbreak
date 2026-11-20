"""Pure deterministic VaultBreak simulation using Keystone core modules."""

from __future__ import annotations

import math
from dataclasses import dataclass

from keystone.broadphase import SpatialGrid
from keystone.character import CharacterBody, CharacterController
from keystone.input import ActionState
from keystone.math3d import Vec3
from keystone.nav_agent import NavAgent
from keystone.pathfinding import Cell
from keystone.physics import AABB, Ray, raycast
from keystone.replay import CommandLog
from keystone.rng import RandomStream
from keystone.triggers import TriggerTracker, TriggerVolume

from vaultbreak.level import RELIC_NAMES, VaultLevel, build_vault_level

MAX_PITCH = math.radians(85.0)
PLAYER_HALF = Vec3(0.35, 0.9, 0.35)
SENTINEL_HALF = Vec3(0.35, 0.85, 0.35)
WALK_SPEED = 4.2
SPRINT_SPEED = 6.4
JUMP_SPEED = 7.4
PATROL_SPEED = 2.5
CHASE_SPEED = 3.4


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
    alert_timer: float = 0.0
    replan_timer: float = 0.0
    yaw: float = 0.0

    @property
    def position(self) -> Vec3:
        return self.agent.position


class VaultSim:
    """Deterministic fixed-step simulation for the VaultBreak relic heist."""

    def __init__(self, seed: int = 42, level: VaultLevel | None = None) -> None:
        self.seed = int(seed)
        self.level = level if level is not None else build_vault_level()
        self.rng = RandomStream(self.seed)
        self.sentinel_rng = self.rng.fork("sentinels")
        self.fx_rng = self.rng.fork("fx")
        self.controller = CharacterController(gravity=24.0, step_height=0.45)
        self.broadphase = SpatialGrid(cell_size=4.0)
        self.triggers = TriggerTracker()
        self.command_log = CommandLog(seed=self.seed)

        self._wall_named_boxes: tuple[tuple[str, AABB], ...] = tuple(
            (f"wall_{idx}", box) for idx, box in enumerate(self.level.wall_boxes)
        )
        self.player: CharacterBody = CharacterBody(
            position=self.level.world_center(
                self.level.player_spawn, PLAYER_HALF.y + self.controller.skin
            ),
            half_extents=PLAYER_HALF,
            on_ground=True,
        )
        self.player_yaw: float = 0.0
        self.player_pitch: float = 0.0
        self.time: float = 0.0
        self.score: int = 0
        self.integrity: int = 3
        self.max_integrity: int = 3
        self.gate_open: bool = False
        self.relics: list[bool] = [False, False, False]
        self.outcome: str = "active"
        self.damage_cooldown: float = 0.0
        self.decoy_cooldown: float = 0.0
        self.decoy_timer: float = 0.0
        self.decoy_position: Vec3 | None = None
        self.alarm_cooldown: float = 0.0
        self.distance_moved: float = 0.0
        self.events: list[str] = []
        self.sentinels: list[SentinelState] = []

        self._populate_broadphase()
        self._init_sentinels()

    def _populate_broadphase(self) -> None:
        self.broadphase.clear()
        self.broadphase.insert("floor", self.level.floor_box)
        self.broadphase.insert("dais", self.level.dais_box)
        for key, box in self._wall_named_boxes:
            self.broadphase.insert(key, box)
        if not self.gate_open:
            self.broadphase.insert("gate", self.level.gate_box)

    def _init_sentinels(self) -> None:
        self.sentinels.clear()
        for idx, route in enumerate(self.level.patrol_routes):
            start_cell = route[0]
            sentinel_ctrl = CharacterController(gravity=24.0, step_height=0.45)
            body = CharacterBody(
                position=self.level.world_center(
                    start_cell, SENTINEL_HALF.y + sentinel_ctrl.skin
                ),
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
                speed=PATROL_SPEED,
                arrive_radius=0.25,
                diagonal=True,
                smooth=True,
                separation_weight=1.5,
            )
            next_index = 1 % len(route)
            agent.set_goal(route[next_index])
            self.sentinels.append(
                SentinelState(
                    index=idx,
                    name=f"sentinel_{idx}",
                    agent=agent,
                    patrol_route=route,
                    patrol_index=next_index,
                )
            )

    @property
    def relics_collected(self) -> int:
        return sum(1 for collected in self.relics if collected)

    @property
    def alert_level(self) -> float:
        if not self.sentinels:
            return 0.0
        return max(s.alertness for s in self.sentinels)

    def eye_position(self) -> Vec3:
        """Return the player's first-person eye position."""
        return Vec3(
            self.player.position.x,
            self.player.position.y - self.player.half_extents.y + 1.55,
            self.player.position.z,
        )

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
        alarm_pos = self.level.world_center(self.level.alarm_cell, 0.6)
        volumes.append(TriggerVolume("alarm_pad", AABB(alarm_pos, Vec3(0.75, 0.6, 0.75))))
        ext_pos = self.level.world_center(self.level.extraction_cell, 0.9)
        volumes.append(TriggerVolume("extraction_zone", AABB(ext_pos, Vec3(0.85, 1.0, 0.85))))
        return volumes

    def flip_switch(self) -> bool:
        """Unlock the inner sanctum gate and allow sentinels to path through."""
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

    def collect_relic(self, index: int) -> bool:
        """Collect relic ``index`` if not already taken."""
        if not 0 <= index < len(self.relics):
            return False
        if self.relics[index] or self.outcome != "active":
            return False
        self.relics[index] = True
        self.score += 300
        self.events.append(f"relic_collected:{index}:{RELIC_NAMES[index]}")
        if self.relics_collected == len(self.relics):
            self.events.append("all_relics")
        return True

    def deploy_decoy(self) -> bool:
        """Emit an acoustic decoy ping in front of the player to lure nearest sentinel."""
        if self.outcome != "active" or self.decoy_cooldown > 0.0:
            return False
        probe = self.player.position + self.forward_horizontal() * 2.5
        target_cell = self.level.nearest_open_cell(probe, gate_open=self.gate_open)
        self.decoy_position = self.level.world_center(target_cell, 0.35)
        self.decoy_timer = 5.0
        self.decoy_cooldown = 6.0
        self.events.append("decoy_deployed")
        self._lure_nearest_sentinel(target_cell, duration=5.0)
        return True

    def _lure_nearest_sentinel(self, cell: Cell, *, duration: float) -> None:
        if not self.sentinels:
            return
        target_pos = self.level.world_center(cell, SENTINEL_HALF.y)
        nearest = min(
            self.sentinels,
            key=lambda s: (s.position - target_pos).length_squared(),
        )
        if nearest.state == "chase":
            return
        if nearest.agent.set_goal(cell):
            nearest.state = "alert"
            nearest.alertness = 1.0
            nearest.alert_timer = duration

    def _has_line_of_sight(self, origin: Vec3, target: Vec3, *, max_range: float) -> bool:
        delta = target - origin
        dist_sq = delta.length_squared()
        if dist_sq < 1e-9:
            return True
        dist = math.sqrt(dist_sq)
        if dist > max_range:
            return False
        ray = Ray(origin, delta / dist, t_max=dist)
        colliders: tuple[tuple[str, AABB], ...] = (
            self._wall_named_boxes
            if self.gate_open
            else (*self._wall_named_boxes, ("gate", self.level.gate_box))
        )
        hit = raycast(ray, colliders)
        if hit is not None and hit.distance < dist - 0.1:
            return False
        return True

    def _update_player(self, dt: float, actions: ActionState, sprinting: bool) -> None:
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
        speed = SPRINT_SPEED if sprinting else WALK_SPEED
        wish = move_dir * speed

        body = self.player
        if "jump" in actions.pressed and body.on_ground:
            body = CharacterBody(
                position=body.position,
                half_extents=body.half_extents,
                velocity=Vec3(body.velocity.x, JUMP_SPEED, body.velocity.z),
                on_ground=False,
            )
            self.events.append("player_jump")

        prev_pos = body.position
        nearby = self._colliders_near(body.box())
        self.player = self.controller.step(body, wish, dt, nearby)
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
            elif name == "alarm_pad" and self.alarm_cooldown <= 0.0:
                self.alarm_cooldown = 4.0
                self.events.append("alarm_triggered")
                self._lure_nearest_sentinel(self.level.alarm_cell, duration=6.0)
            elif name == "extraction_zone" and self.relics_collected == len(self.relics):
                self._complete_escape()

        if "extraction_zone" in events.active and self.relics_collected == len(self.relics):
            self._complete_escape()

        if "interact" in actions.pressed and self.outcome == "active":
            switch_pos = self.level.world_center(self.level.switch_cell, 1.0)
            if (switch_pos - self.player.position).length() <= 2.4:
                self.flip_switch()

        if "distract" in actions.pressed and self.outcome == "active":
            self.deploy_decoy()

    def _complete_escape(self) -> None:
        if self.outcome != "active":
            return
        self.outcome = "escaped"
        time_bonus = max(0, int((180.0 - self.time) * 2.0))
        self.score += 500 + time_bonus
        self.events.append("escaped")

    def _update_sentinels(self, dt: float, sprinting: bool) -> None:
        player_cell = self.level.nearest_open_cell(
            self.player.position, gate_open=self.gate_open
        )
        sight_range = 12.0 if sprinting else 9.5
        player_eye = self.eye_position()

        for sentinel in self.sentinels:
            sentinel.replan_timer = max(0.0, sentinel.replan_timer - dt)
            sentinel_eye = Vec3(sentinel.position.x, 1.35, sentinel.position.z)
            sees_player = self._has_line_of_sight(
                sentinel_eye, player_eye, max_range=sight_range
            )

            if sees_player:
                if sentinel.state != "chase":
                    self.events.append(f"sentinel_spotted:{sentinel.index}")
                sentinel.state = "chase"
                sentinel.alertness = 2.0
                sentinel.alert_timer = 3.5
                sentinel.agent.speed = CHASE_SPEED
                if sentinel.agent.goal != player_cell or sentinel.replan_timer <= 0.0:
                    sentinel.agent.set_goal(player_cell)
                    sentinel.replan_timer = 0.25
            elif sentinel.alert_timer > 0.0:
                sentinel.alert_timer = max(0.0, sentinel.alert_timer - dt)
                if sentinel.alert_timer == 0.0:
                    sentinel.state = "patrol"
                    sentinel.alertness = 0.0
                    sentinel.agent.speed = PATROL_SPEED
                    sentinel.agent.set_goal(sentinel.patrol_route[sentinel.patrol_index])
            else:
                sentinel.state = "patrol"
                sentinel.alertness = 0.0
                sentinel.agent.speed = PATROL_SPEED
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
                self.integrity = max(0, self.integrity - 1)
                self.damage_cooldown = 1.5
                self.events.append("player_hit")
                if self.integrity == 0:
                    self.outcome = "captured"
                    self.events.append("captured")

    def step(self, dt: float, actions: ActionState | None = None) -> None:
        """Advance the VaultBreak simulation by ``dt`` seconds."""
        if actions is None:
            actions = ActionState()
        if dt <= 0.0:
            return
        self.events.clear()
        self.command_log.record(actions)

        if self.outcome != "active":
            return

        self.time += dt
        self.damage_cooldown = max(0.0, self.damage_cooldown - dt)
        self.decoy_cooldown = max(0.0, self.decoy_cooldown - dt)
        self.alarm_cooldown = max(0.0, self.alarm_cooldown - dt)
        if self.decoy_timer > 0.0:
            self.decoy_timer = max(0.0, self.decoy_timer - dt)
            if self.decoy_timer == 0.0:
                self.decoy_position = None

        sprinting = "sprint" in actions.held
        self._update_player(dt, actions, sprinting)
        self._update_triggers_and_actions(actions)
        if self.outcome == "active":
            self._update_sentinels(dt, sprinting)

    def snapshot(self) -> dict[str, object]:
        """Return the JSON-safe public simulation snapshot."""
        player_cell = self.level.cell_from_world(self.player.position)
        return {
            "time": round(self.time, 4),
            "score": self.score,
            "relics_collected": self.relics_collected,
            "relics_total": len(self.relics),
            "relics": list(self.relics),
            "integrity": self.integrity,
            "max_integrity": self.max_integrity,
            "gate_open": self.gate_open,
            "alert_level": round(self.alert_level, 3),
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
            "distance_moved": round(self.distance_moved, 4),
            "sentinels": [
                {
                    "name": s.name,
                    "state": s.state,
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
        """Return hidden replay-critical state under Keystone STATE_SECTIONS."""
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
                "decoy_timer": round(self.decoy_timer, 6),
                "alarm": round(self.alarm_cooldown, 6),
                "sentinel_alerts": [round(s.alert_timer, 6) for s in self.sentinels],
                "sentinel_replans": [round(s.replan_timer, 6) for s in self.sentinels],
            },
        }
