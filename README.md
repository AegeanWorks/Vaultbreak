# VaultBreak

[![Built with AIKit](https://img.shields.io/badge/built%20with-AIKit-6f42c1)](https://github.com/AegeanWorks/AIKit)

Multi-floor 3D relic heist game and live subsystem testbed for the **Keystone Engine** (`projects/keystone`): 3 Vault Floors, directional stealth vision cones and acoustic hearing, cycling security lasers, glTF 2.0 imports, 2-bone skeletal skinning, `BlendSpace1D`, `RootMotionPresenter`, `overlap_scene` Pulse Scanner, Shadow Veil Cloak, `Sprite` beacons, culling/instancing/merge planners, `History` scene diffs, `AuditTrail`/`observe`, procedural WAV soundtrack, evidence routes, and verified `--replay` proofs.

Keystone owns the window, OpenGL 3.3 renderer, fixed-step clock, input sampling, libraries, exports, and headless capture (`projects/keystone`). This package owns the heist rules, AI navigation wiring, HUD, audio cues, music synth, persistence, and scene assembly, loading via `--game vaultbreak.game:VaultBreakGame` or `--project .`.

![VaultBreak opening CameraPath overlook](evidence/vaultbreak-intro.png)

![VaultBreak Pulse Scanner and Security Switch raycast picking](evidence/vaultbreak-gameplay.png)

![VaultBreak opened Sanctum archway with Crimson Core and swaying skinned banner](evidence/vaultbreak-sanctum-open.png)

![VaultBreak Escape Debrief modal with Rank, Ghost Bonus, and Score](evidence/vaultbreak-victory.png)

## ⚡ 30-Second Cold-Start Quick Reference

- **Runtime Prerequisites**: Python 3.10+, Keystone pinned stack (`numpy`, `PyOpenGL`, `glfw`, `pytest` from `../keystone/requirements.txt`), and an OpenGL 3.3-capable GPU driver for rendered runs (`--simulate`, `--replay`, and `--verify-determinism` run headless without a GPU).
- **Install**: `python -m pip install -r ../keystone/requirements.txt`
- **One-click start**: double-click `start-vaultbreak.cmd` (Windows) or run `./start-vaultbreak.sh` (macOS/Linux).
- **Canonical Regression Shield Gate**:
  ```bash
  python -m pytest -q
  ```
  *(run from the `projects/vaultbreak` folder).*

## Controls

| Action | Key |
|---|---|
| Move | `W` / `A` / `S` / `D` |
| Look | Mouse or Arrow keys |
| Sprint | `Left Shift` |
| Jump | `Space` |
| Flip switch / claim relic | `F` (crosshair `raycast_scene` or close reach) |
| Deploy acoustic decoy ping | `1` (lures nearest patrolling sentinel) |
| Pulse Scanner | `2` (`overlap_scene` sphere sweep around player) |
| Shadow Veil Cloak | `3` (hides from sentinel cones & safely crosses lasers) |
| Cycle Vault Floor (`1->2->3`) | `4` (or `NEXT FLOOR` / `CYCLE DIFFICULTY` in `P` menu) |
| Skip intro flyover | `J` (or `Space` / `F`) |
| Restart heist | `R` |
| Pause / open menu | `P` (`RESTART HEIST`, `NEXT FLOOR`, `CYCLE DIFFICULTY`, `SKIP INTRO`, `TOGGLE MINIMAP`, `TOGGLE MUSIC`) |
| Hide HUD / release cursor / quit | `H` / `F1` / `Esc` |

## Heist Floors, Stealth & Scoring

- **Three Handcrafted Vault Floors**:
  - **Floor 1 - Outer Treasury**: twin patrolling sentinels, cycling doorway lasers, and the locked Crimson Core sanctum.
  - **Floor 2 - Laser Gallery**: 3 sentinels and staggered cross-corridor cycling lasers guarding 3 relics and 4 gold caches.
  - **Floor 3 - Obsidian Sanctum**: dense obsidian vault with 4 cycling laser barriers and overlapping patrol lanes.
- **Stealth & Difficulty (`novice`, `standard`, `phantom`)**: Sentinels perceive the player through 57.5-degree forward vision cones (raycast-blocked by walls) plus 360-degree footstep/sprint hearing radii, smoothly ramping suspicion (`0.0 -> 2.0`). Avoid the central **Alarm Pad**, divert guards with **Decoy Pings (`1`)**, sweep threats via **Pulse Scanner (`2`)**, and slip through lasers/cones under **Shadow Veil Cloak (`3`)**.
- **Loot & Heist Rank (`S` / `A` / `B` / `C`)**: Collect **Golden Idol**, **Azure Prism**, and **Crimson Core**, flip the **Security Switch (`F`)** (which unlocks the Sanctum Gate and powers down all lasers), gather optional bullion **Gold Stashes**, and extract cleanly. Zero sightings and zero hits earn a **Ghost Bonus (+300)** toward Rank `S`.

## Run and Verify

```powershell
# from repository root (no manual PYTHONPATH needed)
python projects/vaultbreak/play.py
python projects/vaultbreak/play.py --describe
python projects/vaultbreak/play.py --simulate --frames 180
python projects/vaultbreak/play.py --verify-determinism --frames 180
python projects/vaultbreak/play.py --project projects/vaultbreak --validate-project
python projects/vaultbreak/play.py --replay projects/vaultbreak/evidence/bot_escape_replay.json
python projects/vaultbreak/play.py --project projects/vaultbreak --serve --port 8000

# headless scripted drive, screenshots/WAV/replay capture, and CameraPath route proof
python projects/vaultbreak/demo.py --scripted --seed 42
python projects/vaultbreak/scripts/capture.py
python projects/vaultbreak/scripts/route_evidence.py
```

## Keystone Testbed Matrix

`VaultBreakGame.testbed_report()` aggregates live JSON-safe reports across **31 Keystone subsystem sources** (`sources` lists every included key):

| Keystone Subsystem | VaultBreak Consumer | Verification |
|---|---|---|
| `GameModule` + `bind_input` + `ui_actions` | `vaultbreak/game.py` | `tests/test_game.py` |
| `TileMap` + `nav_authoring.grid_from_boxes` | `vaultbreak/level.py` (3 floors + cycling lasers) | `tests/test_sim.py` |
| `CharacterController` + `SpatialGrid` + `TriggerTracker` | `vaultbreak/sim.py` | `tests/test_sim.py` |
| `NavAgent` + `PathFollower` + `steering` | Sentinel patrols & multi-floor `HeistBot` | `tests/test_sim.py`, `tests/test_game.py` |
| `picking.raycast_scene` + `overlap_scene` + `physics.raycast` | Crosshair switch/relic prompt, Pulse Scanner & LOS | `tests/test_game.py`, `tests/test_sim.py` |
| `CameraPath` + `CameraShaker` + `CameraRig` | Intro flyover, hit/gate shake, scanner viewmodel | `tests/test_game.py`, `tests/test_testbed_subsystems.py` |
| `gltf` (`load_gltf` / `import_gltf_prefab`) + `skin` | `assets/vault_guardian.gltf` & 2-bone skinned `sanctum_banner` | `tests/test_testbed_subsystems.py`, `tests/test_keystone_integration.py` |
| `MaterialGraph` + `Prefab` + `AssetRegistry` + `MeshBuilder` | Relic PBR, 3-node prefab, `.obj`/`.png`, archways & stashes | `tests/test_testbed_subsystems.py` |
| `Material`/`Animation`/`StateMachine`/`CameraPath`/`Prefab`/`Scene` libraries | `materials/`, `animations/`, `state_machines/`, `paths/`, `prefabs/`, `scenes/` | `tests/test_testbed_subsystems.py`, `tests/test_keystone_integration.py` |
| `AnimationStateMachine` + `BlendSpace1D` + `RootMotionPresenter` + `ComponentRuntime` | Speed-blended sentinels, sweeper drone, `RelicBobComponent` | `tests/test_testbed_subsystems.py` |
| `Mixer` + `audio_spatial.SoundSource` + WAV I/O | Synth SFX, 3D sentinel attenuation & `vaultbreak-theme.wav` | `tests/test_testbed_subsystems.py` |
| `ParticleSystem` + `Sprite` nodes + PBR + shadows + bloom + ACES/FXAA | Particle bursts, relic/arch beacons & post chain | `scripts/capture.py`, `tests/test_keystone_integration.py` |
| `culling` + `instancing` + `merge_batches` + `plan_batches` | Live scene batching, culling & instancing metrics | `tests/test_testbed_subsystems.py` |
| `History` + `scene_diff` + `agents.AuditTrail`/`observe` | Snapshot diffs, bounded history & hash-chained agent audit | `tests/test_testbed_subsystems.py` |
| `persistence.VersionedStore` | `vaultbreak/profile.py` (`v1->v2->v3` migration & quarantine) | `tests/test_testbed_subsystems.py` |
| `CommandLog` + `replay` + `evidence` + `export_project` + `validate_project` + `web` + `playtest` | Replay proof, route capture, export bundles, `/api/*` & bots | `tests/test_keystone_integration.py` |

### 🛠️ AIKit Commands (run from the AIKit folder)

| Role | Command |
|---|---|
| Status, task and gates | `python aikit.py status vaultbreak` |
| Phase 4: every gate | `python aikit.py check vaultbreak` |
| Repair memory and map, then check | `python aikit.py fix vaultbreak` |
| Resume an interrupted task | `python aikit.py resume vaultbreak` |

## 📦 What's Inside

```text
vaultbreak/
├── .gitattributes            <- LF line endings on every platform
├── .gitignore                <- transient AIKit state, caches, saves, and replays excluded
├── LICENSE                   <- Aegean Game License 1.1 (AGL-1.1): DRM-free personal play
├── COMMERCIAL.md             <- Commercial licensing terms
├── ASSETS.md                 <- Asset/data manifest: what the license covers
├── LICENSES/                 <- REUSE license texts
├── REUSE.toml                <- Machine-readable SPDX metadata
├── README.md                 <- this guide
├── keystone.json             <- Keystone ProjectManifest (assets, glTF, entrypoint)
├── play.py                   <- one-click launcher (adds vaultbreak and keystone to sys.path)
├── start-vaultbreak.cmd      <- Windows launcher
├── start-vaultbreak.sh       <- macOS/Linux launcher
├── inventory.py              <- AI-compat control & handler inventory
├── demo.py                   <- AI-compat scripted drive (WORLD-DELTA lines)
├── assets/                   <- relic_pedestal.obj, vault_tile.png, vault_guardian.gltf, brand SVGs
├── materials/                <- .kmaterial files
├── animations/               <- .kanim sentinel idle/patrol/alert/chase clips
├── state_machines/           <- .kstate sentinel state machine
├── paths/                    <- .kpath intro flyover camera path
├── prefabs/                  <- .kprefab multi-node relic prefab
├── scenes/                   <- .kscene vault hall snapshot
├── evidence/                 <- 4 PNG screenshots, bot_escape_replay.json, vaultbreak-theme.wav, route-proof/
├── scripts/
│   ├── capture.py            <- headless screenshots, replay CommandLog & theme WAV generator
│   └── route_evidence.py     <- CameraPath route proof capture & diff script
├── vaultbreak/
│   ├── __init__.py           <- package exports
│   ├── level.py              <- 3 vault floors, difficulties, TileMap, cycling lasers, NavGrids
│   ├── sim.py                <- stealth vision/hearing sim, scanner, cloak, gold, rank, triggers
│   ├── anim.py               <- RelicBobComponent, BlendSpace1D sentinel machine, RootMotion sweeper
│   ├── audio.py              <- synth Mixer cues and 3D spatial sound sources
│   ├── music.py              <- deterministic procedural synth soundtrack & WAV writer
│   ├── assets.py             <- procedural OBJ/PNG/glTF, skinned banner, MaterialGraph, libraries
│   ├── profile.py            <- VersionedStore v3 persistence with v1->v2->v3 migration & quarantine
│   ├── ui.py                 <- HUD floor/rank/suspicion/cooldowns, scanner banner, minimap, debrief
│   ├── testbed.py            <- unified 31-source JSON-safe testbed_report()
│   ├── game.py               <- VaultBreakGame GameModule adapter + VaultBreakGameLive
│   └── bot.py                <- multi-floor A* + decoy + cloak/scanner HeistBot solver
├── tests/
│   ├── conftest.py           <- Keystone path wiring and isolated save temp paths
│   ├── test_sim.py           <- multi-floor stealth, lasers, abilities, rank, determinism
│   ├── test_game.py          <- GameModule, bindings, picking, scanner/cloak/floors, HUD, bot
│   ├── test_testbed_subsystems.py   <- 31-source report, glTF/skin/BlendSpace/RootMotion, WAV, v3 store
│   └── test_keystone_integration.py <- validate_project, export_project, replay, route evidence, GL, web
└── .aikit/                   <- project memory: config, ledger, codebase map, decisions
```

## 📜 License

Free for personal play under the Aegean Game License 1.1 (AGL-1.1); see [LICENSE](LICENSE). It is DRM-free: Licensor ships no DRM and a distributor may not add it. Streaming, modding and free mods are allowed. Commercial use, paid mods and AI training need the Aegean Commercial License 1.0 (ACL-1.0); see [COMMERCIAL.md](COMMERCIAL.md).
