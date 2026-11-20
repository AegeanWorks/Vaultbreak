"""VaultBreak: a deterministic 3D relic heist testbed for the Keystone Engine."""

from __future__ import annotations

__all__ = [
    "VaultBreakGame",
    "VaultBreakGameLive",
    "VaultLevel",
    "VaultSim",
    "build_vault_level",
]


def __getattr__(name: str) -> object:
    if name in ("VaultBreakGame", "VaultBreakGameLive"):
        from vaultbreak import game

        return getattr(game, name)
    if name == "VaultSim":
        from vaultbreak import sim

        return sim.VaultSim
    if name in ("VaultLevel", "build_vault_level"):
        from vaultbreak import level

        return getattr(level, name)
    raise AttributeError(f"module 'vaultbreak' has no attribute {name!r}")
