# VaultBreak

[![Built with AIKit](https://img.shields.io/badge/built%20with-AIKit-6f42c1)](https://github.com/AegeanWorks/AIKit)

3D relic heist game and live subsystem testbed for the Keystone 3D engine: TileMap, CharacterController, A* NavAgent, triggers, picking, CameraRig/Path/Shaker, spatial audio, PBR/bloom/ACES, libraries and replays.

Keystone owns the window, OpenGL 3.3 renderer, fixed-step clock, input sampling, libraries and headless capture (`projects/keystone`). This package owns the heist rules, AI navigation wiring, HUD, audio cues, persistence and scene assembly, loading via `--game vaultbreak.game:VaultBreakGame` or `--project .`.

![VaultBreak opening CameraPath overlook](evidence/vaultbreak-intro.png)

![VaultBreak crosshair picking at the Security Switch](evidence/vaultbreak-gameplay.png)

![VaultBreak opened Sanctum Gate and Crimson Core relic with particles](evidence/vaultbreak-sanctum-open.png)

## ⚡ 30-Second Cold-Start Quick Reference

- **Runtime Prerequisites**: Python 3.10+, Keystone pinned stack (`numpy`, `PyOpenGL`, `glfw`, `pytest` from `../keystone/requirements.txt`), and an OpenGL 3.3-capable GPU driver for rendered runs (headless `--simulate` needs no GPU).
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
| Skip intro flyover | `J` (or `Space` / `F`) |
| Restart heist | `R` |
| Pause / open menu | `P` (adds `RESTART HEIST`, `SKIP INTRO`, `TOGGLE MINIMAP`) |
| Hide HUD / release cursor / quit | `H` / `F1` / `Esc` |

## Heist Rules

- Infiltrate the 16x12 stone vault after the 2.0-second `CameraPath` sweep.
- Collect all three relics: **Golden Idol** (west alcove), **Azure Prism** (east hall), and **Crimson Core** inside the locked **Inner Sanctum**.
- Sneak to the east alcove and flip the **Security Switch** (`F`) to raise the Sanctum Gate and unlock **Crimson Core**.
- Two patrolling **Sentinels** navigate via `NavAgent` A* + steering separation and chase on line-of-sight (`raycast`). Avoid the central **Alarm Pad** and use acoustic **Decoy Pings** (`1`) to divert patrols.
- Once all three relics are secured, return to the southwest **Extraction Pad** to escape.

## Run and Verify

```powershell
# from repository root (no manual PYTHONPATH needed)
python projects/vaultbreak/play.py
python projects/vaultbreak/play.py --describe
python projects/vaultbreak/play.py --simulate --frames 180
python projects/vaultbreak/play.py --verify-determinism --frames 180
python projects/vaultbreak/play.py --project projects/vaultbreak --validate-project
python projects/vaultbreak/play.py --project projects/vaultbreak --serve --port 8000

# headless scripted drive & evidence capture
python projects/vaultbreak/demo.py --scripted --seed 42
python projects/vaultbreak/scripts/capture.py
```

## Keystone Testbed Matrix

`VaultBreakGame.testbed_report()` aggregates live JSON-safe reports from every wired Keystone subsystem (`sources` lists every included key):

| Keystone Subsystem | VaultBreak Consumer | Verification |
|---|---|---|
| `GameModule` + `bind_input` + `ui_actions` | `vaultbreak/game.py` | `tests/test_game.py` |
| `TileMap` + `nav_authoring.grid_from_boxes` | `vaultbreak/level.py` | `tests/test_sim.py` |
| `CharacterController` + `SpatialGrid` + `TriggerTracker` | `vaultbreak/sim.py` | `tests/test_sim.py` |
| `NavAgent` + `PathFollower` + `steering` | Sentinel patrols & `HeistBot` | `tests/test_sim.py`, `tests/test_game.py` |
| `picking.raycast_scene` + `physics.raycast` | Crosshair switch/relic prompt + sentinel LOS | `tests/test_game.py`, `tests/test_sim.py` |
| `CameraPath` + `CameraShaker` + `CameraRig` | Intro flyover, hit/gate shake, scanner overlay | `tests/test_game.py`, `tests/test_testbed_subsystems.py` |
| `MaterialGraph` + `Prefab` + `AssetRegistry` | PBR relic crystal, 3-node prefab, `.obj`/`.png` | `tests/test_testbed_subsystems.py` |
| `Material`/`Animation`/`StateMachine`/`CameraPath`/`Prefab`/`Scene` libraries | `materials/`, `animations/`, `state_machines/`, `paths/`, `prefabs/`, `scenes/` | `tests/test_testbed_subsystems.py`, `tests/test_keystone_integration.py` |
| `AnimationStateMachine` + `AnimationController` + `ComponentRuntime` | Sentinel states, gate/ring clips, `RelicBobComponent` | `tests/test_testbed_subsystems.py` |
| `Mixer` + `audio_spatial.SoundSource` | Event synth cues & 3D sentinel distance attenuation | `tests/test_testbed_subsystems.py` |
| `ParticleSystem` + PBR + shadows + bloom + ACES/FXAA | Sparkle/alarm/decoy/extract bursts & post chain | `scripts/capture.py`, `tests/test_keystone_integration.py` |
| `persistence.VersionedStore` | `vaultbreak/profile.py` (v1->v2 migration & quarantine) | `tests/test_testbed_subsystems.py` |
| `CommandLog` + `RandomStream` + `full_state_hash` | Replay capture, SplitMix64 streams, determinism gate | `tests/test_sim.py`, `tests/test_game.py` |
| `validate_project` + `web.create_server` + `playtest` | Project validation, `/api/*` endpoints, bot transcripts | `tests/test_keystone_integration.py` |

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
├── keystone.json             <- Keystone ProjectManifest (assets + game entrypoint)
├── play.py                   <- one-click launcher (adds vaultbreak and keystone to sys.path)
├── start-vaultbreak.cmd      <- Windows launcher
├── start-vaultbreak.sh       <- macOS/Linux launcher
├── inventory.py              <- AI-compat control inventory
├── demo.py                   <- AI-compat scripted drive (WORLD-DELTA lines)
├── assets/                   <- relic_pedestal.obj, vault_tile.png, brand SVGs
├── materials/                <- .kmaterial files
├── animations/               <- .kanim sentinel clips
├── state_machines/           <- .kstate sentinel state machine
├── paths/                    <- .kpath intro flyover camera path
├── prefabs/                  <- .kprefab multi-node relic prefab
├── scenes/                   <- .kscene vault hall snapshot
├── evidence/                 <- headless 960x540 PNG screenshots and JSON frame reports
├── scripts/
│   └── capture.py            <- deterministic headless OpenGL evidence capture
├── vaultbreak/
│   ├── __init__.py           <- package exports
│   ├── level.py              <- 16x12 vault floorplan, TileMap, AABBs, NavGrids
│   ├── sim.py                <- deterministic heist sim, CharacterController, NavAgent, triggers
│   ├── anim.py               <- RelicBobComponent lifecycle, sentinel state machine, world clips
│   ├── audio.py              <- synth Mixer cues and 3D spatial sound sources
│   ├── assets.py             <- procedural OBJ/PNG, MaterialGraph, Prefab, Keystone libraries
│   ├── profile.py            <- VersionedStore profile persistence with migration/quarantine
│   ├── ui.py                 <- HUD status card, objective paragraph, crosshair, minimap
│   ├── testbed.py            <- unified JSON-safe testbed_report() across subsystems
│   ├── game.py               <- VaultBreakGame GameModule adapter + VaultBreakGameLive
│   └── bot.py                <- deterministic A* + decoy HeistBot solver
├── tests/
│   ├── conftest.py           <- Keystone path wiring and isolated save/replay temp paths
│   ├── test_sim.py           <- level, physics, triggers, NavAgent, full_state determinism
│   ├── test_game.py          <- GameModule, bindings, raycast picking, HUD, HeistBot escape
│   ├── test_testbed_subsystems.py   <- testbed_report, libraries, audio, profile, lifecycle, rig
│   └── test_keystone_integration.py <- validate_project, HTTP web API, playtest, headless GL
└── .aikit/                   <- project memory: config, ledger, decisions
```

## 📜 License

Free for personal play under the Aegean Game License 1.1 (AGL-1.1); see [LICENSE](LICENSE). It is DRM-free: Licensor ships no DRM and a distributor may not add it. Streaming, modding and free mods are allowed. Commercial use, paid mods and AI training need the Aegean Commercial License 1.0 (ACL-1.0); see [COMMERCIAL.md](COMMERCIAL.md).
