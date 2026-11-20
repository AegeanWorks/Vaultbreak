# Decisions

Why this project is built the way it is, oldest first. One entry per decision that changes a
contract, a dependency, a data format or the architecture; IDs are consecutive and never reused.

<!-- Entry format:
### ADR-NNN: <decision in one line>
- **Date**: YYYY-MM-DD
- **Status**: Accepted
- **Context**: <what forced the decision>
- **Decision**: <what was decided>
- **Consequences**: <what follows, including what it costs>
-->

### ADR-001: VaultBreak architecture and live Keystone subsystem testbed
- **Date**: 2026-11-20
- **Status**: Accepted
- **Context**: Keystone Engine needs a living external 3D game testbed following the GameModule contract and keystone.json project layout.
- **Decision**: Build VaultBreak as a deterministic 3D relic heist with modular sim/level/assets/anim/audio/profile/ui/testbed/game layers, wiring every major Keystone subsystem into live gameplay and exposing a unified testbed_report().
- **Consequences**: Every Keystone regression surfaces in playable mechanics and deterministic tests; game stays strictly external to projects/keystone.

### ADR-002: VaultBreak v2 multi-floor stealth mechanics and full Keystone subsystem coverage
- **Date**: 2026-11-20
- **Status**: Accepted
- **Context**: v1 covered core TileMap/NavAgent/picking/libraries; players need deeper stealth mechanics and Keystone has additional subsystems (glTF, skinning, BlendSpace1D, RootMotionPresenter, overlap_scene, Sprites, evidence routes, export) needing live testbed coverage.
- **Decision**: Add 3 vault floors, 3 difficulties, directional vision cones with suspicion buildup, cycling laser tripwires, bonus gold caches, Pulse Scanner (overlap_scene) and Shadow Veil Cloak, rank scoring, glTF guardian prop, 2-bone skinned Sanctum banner, BlendSpace1D sentinel motion, RootMotionPresenter lobby sweeper, procedural WAV soundtrack, and camera_path_route evidence.
- **Consequences**: Higher gameplay replayability and comprehensive regression coverage across Keystone's runtime, animation, asset, rendering, and tooling stack.

### ADR-003: VaultBreak v3 tactical stealth, dynamic TileMap breach, and in-place Scene resets
- **Date**: 2026-11-20
- **Status**: Accepted
- **Context**: v2 revealed that Engine caches build_scene() once and leaves untapped Keystone subsystems (platform_velocity, sphere physics, TileMap.with_cell, scene_from_dict, InputMap contexts, AnimationStateMachine.take_events)
- **Decision**: Mutate Engine's existing Scene in-place on reset/floor swap, add Floor 4, security cameras, hackable terminal + TileMap.with_cell secret passage, EMP/smoke sphere physics, moving platform carry, crouch, tactical cam, and expand testbed_report() to 37 sources
- **Consequences**: Live play supports seamless 4-floor resets without Engine modifications, binds within 30 GLContext._KEYS (q/5/6), and upgrades profiles to v4
