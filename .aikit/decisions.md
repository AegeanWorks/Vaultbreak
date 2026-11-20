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
