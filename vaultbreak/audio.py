"""Deterministic synth audio mixer and 3D spatial sound attenuation for VaultBreak."""

from __future__ import annotations

from keystone.audio import AudioClip, Mixer, noise, sine, square
from keystone.audio_spatial import SoundSource, spatial_mix, spatial_report
from keystone.math3d import Vec3

from collections.abc import Callable

from vaultbreak.sim import VaultSim


class VaultAudio:
    """Manages synth event cues and 3D spatial audio sources for sentinels."""

    def __init__(self) -> None:
        self.mixer = Mixer()
        self.mixer.set_bus("sfx", 0.9)
        self.mixer.set_bus("alert", 0.95)
        self.mixer.set_bus("ambient", 0.45)
        self.music_enabled = True
        self.music_timer = 0.0
        self.music_alert = False
        self.music_clips: dict[str, AudioClip] = {}
        self.music_factories: dict[str, Callable[[], AudioClip]] = {}

        self.clips: dict[str, AudioClip] = {
            "pickup": sine(880.0, 0.14, name="pickup"),
            "gold": sine(1046.5, 0.10, name="gold"),
            "all_relics": sine(1174.66, 0.25, name="all_relics"),
            "switch": square(520.0, 0.12, name="switch"),
            "terminal_hack": sine(987.77, 0.18, name="terminal_hack"),
            "alarm": square(340.0, 0.22, name="alarm"),
            "decoy": sine(660.0, 0.16, name="decoy"),
            "scan": sine(784.0, 0.18, name="scan"),
            "cloak": sine(310.0, 0.20, name="cloak"),
            "emp_throw": sine(460.0, 0.08, name="emp_throw"),
            "emp_detonate": noise(0.24, seed=41, name="emp_detonate"),
            "camera_alert": square(620.0, 0.16, name="camera_alert"),
            "lock_ping": sine(1396.91, 0.06, name="lock_ping"),
            "hit": noise(0.18, seed=13, name="hit"),
            "laser_hit": square(220.0, 0.20, name="laser_hit"),
            "jump": sine(280.0, 0.08, name="jump"),
            "spotted": square(440.0, 0.14, name="spotted"),
            "escaped": sine(1318.51, 0.3, name="escaped"),
            "captured": noise(0.26, seed=29, name="captured"),
            "sentinel_hum": sine(165.0, 0.12, name="sentinel_hum"),
            "sentinel_chase": square(240.0, 0.12, name="sentinel_chase"),
        }

    def play_event(self, event: str) -> None:
        """Play one deterministic synth cue for a simulation or animation event."""
        if event.startswith("relic_collected"):
            self.mixer.play(self.clips["pickup"], bus="sfx", gain=0.85, pitch=1.1)
        elif event.startswith("gold_collected"):
            self.mixer.play(self.clips["gold"], bus="sfx", gain=0.75, pitch=1.15)
        elif event == "all_relics":
            self.mixer.play(self.clips["all_relics"], bus="sfx", gain=0.95, pitch=1.0)
        elif event == "gate_opened":
            self.mixer.play(self.clips["switch"], bus="sfx", gain=0.9, pitch=1.0)
        elif event == "terminal_hacked":
            self.mixer.play(self.clips["terminal_hack"], bus="sfx", gain=0.9, pitch=1.05)
        elif event == "alarm_triggered":
            self.mixer.play(self.clips["alarm"], bus="alert", gain=0.95, pitch=1.0)
        elif event == "decoy_deployed":
            self.mixer.play(self.clips["decoy"], bus="sfx", gain=0.75, pitch=1.15)
        elif event == "scan_pulse":
            self.mixer.play(self.clips["scan"], bus="sfx", gain=0.7, pitch=1.0)
        elif event == "cloak_activated":
            self.mixer.play(self.clips["cloak"], bus="sfx", gain=0.65, pitch=0.9)
        elif event == "emp_launched":
            self.mixer.play(self.clips["emp_throw"], bus="sfx", gain=0.7, pitch=1.2)
        elif event == "emp_detonated":
            self.mixer.play(self.clips["emp_detonate"], bus="sfx", gain=0.95, pitch=0.85)
        elif event.startswith("camera_alert"):
            self.mixer.play(self.clips["camera_alert"], bus="alert", gain=0.8, pitch=1.0)
        elif event == "lock_ping":
            self.mixer.play(self.clips["lock_ping"], bus="alert", gain=0.45, pitch=1.0)
        elif event == "player_hit":
            self.mixer.play(self.clips["hit"], bus="sfx", gain=0.95, pitch=1.0)
        elif event == "laser_hit":
            self.mixer.play(self.clips["laser_hit"], bus="alert", gain=0.95, pitch=1.0)
        elif event == "player_jump":
            self.mixer.play(self.clips["jump"], bus="sfx", gain=0.45, pitch=1.0)
        elif event.startswith("sentinel_spotted"):
            self.mixer.play(self.clips["spotted"], bus="alert", gain=0.85, pitch=1.0)
        elif event == "escaped":
            self.mixer.play(self.clips["escaped"], bus="sfx", gain=1.0, pitch=1.0)
        elif event == "captured":
            self.mixer.play(self.clips["captured"], bus="alert", gain=1.0, pitch=0.8)

    def set_music_factories(
        self, theme: Callable[[], AudioClip], alert: Callable[[], AudioClip]
    ) -> None:
        """Inject lazy soundtrack builders (keeps audio independent of music)."""
        self.music_factories = {"theme": theme, "alert": alert}

    def update_music(self, sim: VaultSim, dt: float) -> None:
        """Schedule the adaptive theme/alert loop when music is enabled."""
        if not self.music_enabled:
            self.music_timer = 0.0
            return
        alerting = sim.alert_level >= 1.5 or sim.camera_suspicion >= 1.0
        if alerting != self.music_alert:
            self.music_alert = alerting
            self.music_timer = 0.0
        name = "alert" if alerting else "theme"
        if name not in self.music_clips:
            factory = self.music_factories.get(name)
            if factory is None:
                return
            self.music_clips[name] = factory()
        clip = self.music_clips[name]
        duration = len(clip.samples) / clip.sample_rate
        self.music_timer += dt
        if duration > 0.0 and self.music_timer >= duration:
            self.music_timer -= duration
        # The mixer is cleared every frame, so the soundtrack must be
        # re-scheduled each frame to stay audible. It is already rendered and
        # gained, so play it on the neutral master bus at unity.
        self.mixer.play(clip, bus="master", gain=1.0)

    def build_spatial_sources(self, sim: VaultSim) -> list[SoundSource]:
        """Build 3D SoundSource entries for active sentinels and decoy pings."""
        sources: list[SoundSource] = []
        for sentinel in sim.sentinels:
            # An EMP-stunned guard is incapacitated, not an active threat.
            if sentinel.stun_timer > 0.0:
                continue
            # Match the cone/HUD: a guard still labelled "chase" but whose
            # alertness has decayed is searching, not actively chasing.
            chasing = sentinel.alertness >= 1.5
            clip = self.clips["sentinel_chase" if chasing else "sentinel_hum"]
            sources.append(
                SoundSource(
                    position=Vec3(sentinel.position.x, 1.1, sentinel.position.z),
                    clip=clip,
                    gain=0.9 if chasing else 0.55,
                    pitch=1.15 if chasing else 1.0,
                    min_distance=1.5,
                    max_distance=16.0,
                    bus="alert" if chasing else "ambient",
                )
            )
        if sim.decoy_position is not None:
            sources.append(
                SoundSource(
                    position=sim.decoy_position,
                    clip=self.clips["decoy"],
                    gain=0.8,
                    pitch=1.0,
                    min_distance=1.0,
                    max_distance=14.0,
                    bus="sfx",
                )
            )
        return sources

    def spatial_snapshot(self, sim: VaultSim) -> dict:
        """Return Keystone spatial_report() for current listener and sources."""
        return spatial_report(sim.eye_position(), self.build_spatial_sources(sim))

    def render_spatial_preview(self, sim: VaultSim) -> AudioClip:
        """Mix attenuated 3D spatial sources into one deterministic AudioClip."""
        return spatial_mix(
            sim.eye_position(),
            self.build_spatial_sources(sim),
            bus_gains=self.mixer.buses,
        )
