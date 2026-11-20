"""Deterministic procedural stealth and alert soundtracks using Keystone audio core."""

from __future__ import annotations

from pathlib import Path

from keystone.audio import SAMPLE_RATE, AudioClip, Mixer, noise, sine, square, write_wav
from keystone.rng import RandomStream

_BASS_NOTES = (110.0, 110.0, 130.81, 146.83, 110.0, 110.0, 164.81, 146.83)
_LEAD_NOTES = (440.0, 523.25, 493.88, 392.0, 440.0, 587.33, 523.25, 493.88)
_ALERT_BASS_NOTES = (146.83, 146.83, 174.61, 196.0, 146.83, 220.0, 196.0, 174.61)
_ALERT_LEAD_NOTES = (587.33, 659.25, 698.46, 880.0, 698.46, 659.25, 587.33, 523.25)


def _envelope_clip(clip: AudioClip, attack: float = 0.04, release: float = 0.12) -> AudioClip:
    """Apply a smooth linear attack/release envelope to avoid clicks."""
    total = len(clip.samples)
    if total == 0:
        return clip
    a_n = max(1, min(total // 2, int(attack * clip.sample_rate)))
    r_n = max(1, min(total // 2, int(release * clip.sample_rate)))
    shaped: list[float] = []
    for idx, sample in enumerate(clip.samples):
        gain = 1.0
        if idx < a_n:
            gain = idx / a_n
        elif idx >= total - r_n:
            gain = max(0.0, (total - 1 - idx) / r_n)
        shaped.append(sample * gain)
    return AudioClip(samples=tuple(shaped), sample_rate=clip.sample_rate, name=clip.name)


def _mix_into(buffer: list[float], clip: AudioClip, delay_seconds: float, gain: float) -> None:
    """Accumulate ``clip`` multiplied by ``gain`` into ``buffer`` at ``delay_seconds``."""
    start = max(0, int(round(delay_seconds * clip.sample_rate)))
    limit = len(buffer)
    for idx, sample in enumerate(clip.samples):
        pos = start + idx
        if pos >= limit:
            break
        buffer[pos] += sample * gain


def _synth_loop(
    *,
    seed: int,
    bars: int,
    beat: float,
    bass_notes: tuple[float, ...],
    lead_notes: tuple[float, ...],
    name: str,
) -> AudioClip:
    rng = RandomStream(seed)
    steps = 8 * max(1, bars)
    total_seconds = steps * beat
    total_len = int(round(total_seconds * SAMPLE_RATE))
    mixed_samples = [0.0] * total_len
    hat_clip = _envelope_clip(
        noise(0.05, seed=seed, sample_rate=SAMPLE_RATE, name="hat"), 0.005, 0.03
    )

    for step in range(steps):
        when = step * beat
        bass_freq = bass_notes[step % len(bass_notes)]
        bass = _envelope_clip(
            sine(bass_freq, beat * 0.9, sample_rate=SAMPLE_RATE, name=f"bass_{step}"),
            attack=0.02,
            release=0.08,
        )
        _mix_into(mixed_samples, bass, when, 0.42)

        if step % 2 == 0:
            lead_idx = (step // 2 + rng.randint(0, 1)) % len(lead_notes)
            lead_freq = lead_notes[lead_idx]
            lead = _envelope_clip(
                square(lead_freq, beat * 1.4, sample_rate=SAMPLE_RATE, name=f"lead_{step}"),
                attack=0.03,
                release=0.14,
            )
            _mix_into(mixed_samples, lead, when, 0.16)
        if step % 2 == 1:
            _mix_into(mixed_samples, hat_clip, when, 0.12)

    clamped = tuple(max(-0.95, min(0.95, sample)) for sample in mixed_samples)
    combined = AudioClip(samples=clamped, sample_rate=SAMPLE_RATE, name=name)
    mixer = Mixer(sample_rate=SAMPLE_RATE)
    mixer.set_bus("music", 0.75)
    mixer.play(combined, bus="music", gain=0.85)
    return mixer.render()


def build_soundtrack_clip(seed: int = 42, bars: int = 2) -> AudioClip:
    """Synthesize a deterministic 4.0-second stealth synth loop."""
    return _synth_loop(
        seed=seed,
        bars=bars,
        beat=0.25,
        bass_notes=_BASS_NOTES,
        lead_notes=_LEAD_NOTES,
        name="vaultbreak_theme",
    )


def build_alert_soundtrack_clip(seed: int = 42, bars: int = 2) -> AudioClip:
    """Synthesize a higher-tempo alert/chase synth loop."""
    return _synth_loop(
        seed=seed + 7,
        bars=bars,
        beat=0.18,
        bass_notes=_ALERT_BASS_NOTES,
        lead_notes=_ALERT_LEAD_NOTES,
        name="vaultbreak_alert",
    )


def render_soundtrack(out_path: str | Path, seed: int = 42) -> Path:
    """Write VaultBreak's deterministic stealth WAV loop atomically and return its path."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    clip = build_soundtrack_clip(seed=seed)
    write_wav(target, clip)
    return target


def render_alert_soundtrack(out_path: str | Path, seed: int = 42) -> Path:
    """Write VaultBreak's deterministic alert/chase WAV loop atomically and return its path."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    clip = build_alert_soundtrack_clip(seed=seed)
    write_wav(target, clip)
    return target
