"""Deterministic animations, BlendSpace1D, RootMotion, and lifecycle components."""

from __future__ import annotations

import math
from dataclasses import dataclass

from keystone.animation import AnimationClip, AnimationController, Track
from keystone.animation_blend import (
    BlendSample,
    BlendSample2D,
    BlendSpace1D,
    BlendSpace2D,
)
from keystone.animation_state import (
    AnimationState,
    AnimationStateMachine,
    AnimationTransition,
)
from keystone.character import CharacterBody, CharacterController
from keystone.lifecycle import LifecycleContext
from keystone.math3d import Quat, Vec3
from keystone.root_motion_body import RootMotionBody
from keystone.scene import Transform

from vaultbreak.level import VaultLevel


@dataclass(slots=True)
class RelicBobComponent:
    """Lifecycle-driven bobbing and rotation component for relic crystals."""

    amplitude: float = 0.14
    speed: float = 2.6
    spin_speed: float = 1.6
    base_y: float = 1.05
    elapsed: float = 0.0

    def start(self, ctx: LifecycleContext) -> None:
        self.base_y = ctx.node.transform.position.y

    def update(self, ctx: LifecycleContext) -> None:
        self.elapsed += ctx.dt
        current = ctx.node.transform
        offset_y = math.sin(self.elapsed * self.speed) * self.amplitude
        ctx.node.transform = Transform(
            position=Vec3(current.position.x, self.base_y + offset_y, current.position.z),
            rotation=Quat.from_axis_angle(Vec3.UP, self.elapsed * self.spin_speed),
            scale=current.scale,
        )

    def stop(self, ctx: LifecycleContext) -> None:
        current = ctx.node.transform
        ctx.node.transform = Transform(
            position=Vec3(current.position.x, self.base_y, current.position.z),
            rotation=Quat.identity(),
            scale=current.scale,
        )


@dataclass(slots=True)
class BeaconPulseComponent:
    """Lifecycle-driven radial pulse component for extraction/objective rings."""

    min_scale: float = 0.92
    max_scale: float = 1.16
    speed: float = 3.2
    elapsed: float = 0.0
    base_x: float = 1.0
    base_y: float = 1.0
    base_z: float = 1.0

    def start(self, ctx: LifecycleContext) -> None:
        scale = ctx.node.transform.scale
        self.base_x = scale.x
        self.base_y = scale.y
        self.base_z = scale.z

    def update(self, ctx: LifecycleContext) -> None:
        self.elapsed += ctx.dt
        factor = self.min_scale + (self.max_scale - self.min_scale) * (
            0.5 + 0.5 * math.sin(self.elapsed * self.speed)
        )
        current = ctx.node.transform
        ctx.node.transform = Transform(
            position=current.position,
            rotation=current.rotation,
            scale=Vec3(self.base_x * factor, self.base_y, self.base_z * factor),
        )

    def stop(self, ctx: LifecycleContext) -> None:
        current = ctx.node.transform
        ctx.node.transform = Transform(
            position=current.position,
            rotation=current.rotation,
            scale=Vec3(self.base_x, self.base_y, self.base_z),
        )


def build_sentinel_clips() -> dict[str, AnimationClip]:
    """Return sentinel animation clips used by state machine and blend space."""
    hover_idle = AnimationClip(
        name="sentinel_idle",
        position_tracks=(
            (
                "sentinel_ring",
                Track(
                    times=(0.0, 0.8, 1.6),
                    values=(
                        Vec3(0.0, 0.92, 0.0),
                        Vec3(0.0, 0.98, 0.0),
                        Vec3(0.0, 0.92, 0.0),
                    ),
                ),
            ),
        ),
        rotation_tracks=(
            (
                "sentinel_ring",
                Track(
                    times=(0.0, 0.8, 1.6),
                    values=(
                        Quat.from_axis_angle(Vec3.UP, 0.0),
                        Quat.from_axis_angle(Vec3.UP, math.pi * 0.5),
                        Quat.from_axis_angle(Vec3.UP, 0.0),
                    ),
                ),
            ),
        ),
    )

    patrol_clip = AnimationClip(
        name="sentinel_patrol",
        position_tracks=(
            (
                "sentinel_ring",
                Track(
                    times=(0.0, 0.8, 1.6),
                    values=(
                        Vec3(0.0, 0.95, 0.0),
                        Vec3(0.0, 1.07, 0.0),
                        Vec3(0.0, 0.95, 0.0),
                    ),
                ),
            ),
        ),
        rotation_tracks=(
            (
                "sentinel_ring",
                Track(
                    times=(0.0, 0.8, 1.6),
                    values=(
                        Quat.from_axis_angle(Vec3.UP, 0.0),
                        Quat.from_axis_angle(Vec3.UP, math.pi),
                        Quat.from_axis_angle(Vec3.UP, math.tau),
                    ),
                ),
            ),
        ),
    )

    alert_clip = AnimationClip(
        name="sentinel_alert",
        position_tracks=(
            (
                "sentinel_ring",
                Track(
                    times=(0.0, 0.4, 0.8),
                    values=(
                        Vec3(0.0, 1.0, 0.0),
                        Vec3(0.0, 1.15, 0.0),
                        Vec3(0.0, 1.0, 0.0),
                    ),
                ),
            ),
        ),
        rotation_tracks=(
            (
                "sentinel_eye",
                Track(
                    times=(0.0, 0.25, 0.5, 0.8),
                    values=(
                        Quat.from_axis_angle(Vec3.UP, -0.45),
                        Quat.from_axis_angle(Vec3.UP, 0.45),
                        Quat.from_axis_angle(Vec3.UP, -0.45),
                        Quat.from_axis_angle(Vec3.UP, 0.0),
                    ),
                ),
            ),
        ),
    )

    chase_clip = AnimationClip(
        name="sentinel_chase",
        position_tracks=(
            (
                "sentinel_ring",
                Track(
                    times=(0.0, 0.2, 0.4),
                    values=(
                        Vec3(0.0, 1.05, 0.0),
                        Vec3(0.0, 1.24, 0.0),
                        Vec3(0.0, 1.05, 0.0),
                    ),
                ),
            ),
        ),
        rotation_tracks=(
            (
                "sentinel_ring",
                Track(
                    times=(0.0, 0.2, 0.4),
                    values=(
                        Quat.from_axis_angle(Vec3(1.0, 0.2, 0.0).normalized(), 0.25),
                        Quat.from_axis_angle(Vec3.UP, math.pi),
                        Quat.from_axis_angle(Vec3(1.0, 0.2, 0.0).normalized(), 0.25),
                    ),
                ),
            ),
        ),
        events=((0.2, "lock_ping"),),
    )

    return {
        "idle": hover_idle,
        "patrol": patrol_clip,
        "alert": alert_clip,
        "chase": chase_clip,
    }


def build_sentinel_blend_space() -> BlendSpace1D:
    """Create a 1D locomotion blend space driven by sentinel speed."""
    clips = build_sentinel_clips()
    return BlendSpace1D(
        samples=(
            BlendSample(clip=clips["idle"], threshold=0.0),
            BlendSample(clip=clips["patrol"], threshold=2.5),
            BlendSample(clip=clips["chase"], threshold=3.8),
        )
    )


def build_sentinel_blend_space_2d() -> BlendSpace2D:
    """Create a 2D locomotion blend space across ``(speed, alertness)``."""
    clips = build_sentinel_clips()
    return BlendSpace2D(
        samples=(
            BlendSample2D(clip=clips["idle"], x=0.0, y=0.5),
            BlendSample2D(clip=clips["patrol"], x=3.4, y=0.5),
            BlendSample2D(clip=clips["alert"], x=0.0, y=1.5),
            BlendSample2D(clip=clips["chase"], x=3.4, y=1.5),
        )
    )


def build_sentinel_state_machine() -> AnimationStateMachine:
    """Create the parameter-driven state machine with 1D patrol and 2D alert blends."""
    clips = build_sentinel_clips()
    patrol_blend = build_sentinel_blend_space()
    alert_blend = build_sentinel_blend_space_2d()
    states = (
        AnimationState(
            name="patrol",
            clip=clips["patrol"],
            loop=True,
            speed=1.0,
            blend_space=patrol_blend,
            blend_parameter="speed",
        ),
        AnimationState(
            name="alert",
            clip=clips["alert"],
            loop=True,
            speed=1.2,
            blend_space2d=alert_blend,
            blend_parameters=("speed", "alertness"),
        ),
        AnimationState(name="chase", clip=clips["chase"], loop=True, speed=1.5),
    )
    # The machine uses first-match-wins, so stricter thresholds must precede
    # broader ones; otherwise a jump past 1.5 wastes a frame in "alert".
    transitions = (
        AnimationTransition(
            source="patrol",
            target="chase",
            parameter="alertness",
            operator="greater",
            value=1.5,
            duration=0.12,
        ),
        AnimationTransition(
            source="patrol",
            target="alert",
            parameter="alertness",
            operator="greater",
            value=0.5,
            duration=0.18,
        ),
        AnimationTransition(
            source="alert",
            target="chase",
            parameter="alertness",
            operator="greater",
            value=1.5,
            duration=0.12,
        ),
        AnimationTransition(
            source="chase",
            target="patrol",
            parameter="alertness",
            operator="less",
            value=0.5,
            duration=0.25,
        ),
        AnimationTransition(
            source="chase",
            target="alert",
            parameter="alertness",
            operator="less",
            value=1.5,
            duration=0.2,
        ),
        AnimationTransition(
            source="alert",
            target="patrol",
            parameter="alertness",
            operator="less",
            value=0.5,
            duration=0.25,
        ),
    )
    return AnimationStateMachine(
        states=states,
        transitions=transitions,
        parameters={"alertness": 0.0, "speed": 2.5},
        current="patrol",
    )


def build_sweeper_root_motion(level: VaultLevel) -> tuple[AnimationClip, RootMotionBody]:
    """Create a looping root-motion sweeper drone for the Entry Vestibule."""
    clip = AnimationClip(
        name="lobby_sweeper_loop",
        position_tracks=(
            (
                "sweeper_root",
                Track(
                    times=(0.0, 1.5, 3.0, 4.5, 6.0),
                    values=(
                        Vec3(0.0, 0.0, 0.0),
                        Vec3(1.6, 0.0, 0.0),
                        Vec3(1.6, 0.0, -1.2),
                        Vec3(0.0, 0.0, -1.2),
                        Vec3(0.0, 0.0, 0.0),
                    ),
                ),
            ),
        ),
        rotation_tracks=(
            (
                "sweeper_blades",
                Track(
                    times=(0.0, 1.5, 3.0, 4.5, 6.0),
                    values=(
                        Quat.from_axis_angle(Vec3.UP, 0.0),
                        Quat.from_axis_angle(Vec3.UP, math.pi),
                        Quat.from_axis_angle(Vec3.UP, math.tau),
                        Quat.from_axis_angle(Vec3.UP, math.pi * 3.0),
                        Quat.from_axis_angle(Vec3.UP, math.tau * 2.0),
                    ),
                ),
            ),
        ),
    )
    ctrl = CharacterController(gravity=24.0, step_height=0.45)
    start_pos = level.world_center(level.player_spawn, 0.25 + ctrl.skin)
    body = CharacterBody(
        position=Vec3(start_pos.x + 1.4, start_pos.y, start_pos.z - 0.6),
        half_extents=Vec3(0.24, 0.25, 0.24),
        on_ground=True,
    )
    rig = RootMotionBody(clip, "sweeper_root", ctrl, body, speed=1.0, loop=True, planar=True)
    return clip, rig


def build_world_animator() -> AnimationController:
    """Create the Engine-visible AnimationController for vault mechanisms."""
    gate_closed = AnimationClip(
        name="gate_closed",
        scale_tracks=(
            ("security_gate", Track((0.0, 1.0), (Vec3(1.0, 1.0, 1.0), Vec3(1.0, 1.0, 1.0)))),
        ),
    )
    gate_opening = AnimationClip(
        name="gate_opening",
        position_tracks=(
            (
                "security_gate",
                Track(
                    times=(0.0, 0.6),
                    values=(Vec3(17.0, 1.6, 9.0), Vec3(17.0, 4.4, 9.0)),
                ),
            ),
        ),
    )
    beacon_pulse = AnimationClip(
        name="beacon_pulse",
        scale_tracks=(
            (
                "extraction_ring",
                Track(
                    times=(0.0, 0.75, 1.5),
                    values=(
                        Vec3(1.0, 1.0, 1.0),
                        Vec3(1.12, 1.0, 1.12),
                        Vec3(1.0, 1.0, 1.0),
                    ),
                ),
            ),
        ),
    )
    controller = AnimationController(
        clips={
            "gate_closed": gate_closed,
            "gate_opening": gate_opening,
            "beacon_pulse": beacon_pulse,
        }
    )
    controller.loop = True
    controller.play("beacon_pulse")
    return controller
