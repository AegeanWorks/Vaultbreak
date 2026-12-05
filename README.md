# VaultBreak

<!-- aegean:media:start -->
<p align="center"><img src="assets/social-preview.svg" alt="Vaultbreak social preview" width="100%"></p>
<p align="center"><a href="LICENSE"><img src="https://img.shields.io/badge/license-AGL--1.1-7048e8" alt="License"></a> <a href="https://github.com/AegeanWorks/AIKit"><img src="https://img.shields.io/badge/AIKit-integrated-6f42c1" alt="AIKit Integrated"></a></p>
<!-- aegean:media:end -->


Multi-floor 3D relic heist game and live subsystem testbed for the **Keystone Engine** (`projects/keystone`): 5 Vault Floors, directional stealth vision cones and acoustic hearing, sweeping security cameras, hackable Security Terminal + `TileMap.with_cell` secret breach, bouncing EMP/Smoke orbs (`resolve_sphere_aabb` + `ray_sphere`), crouch stealth, moving shuttle platforms (`platform_velocity`), cycling security lasers, Tactical Overhead Cam (blended camera pose), glTF 2.0 imports, 2-bone skeletal skinning, `BlendSpace1D`, `RootMotionPresenter` + `take_events()`, `overlap_scene` Pulse Scanner, Shadow Veil Cloak, `Sprite` beacons, `write_navgrid`/`scene_from_dict`, culling/instancing/merge planners, `History` scene diffs, `AuditTrail`/`observe`, adaptive theme & alert WAV soundtracks, evidence routes, and verified `--replay` proofs.

> **Archived**: Testbed for AIKit and Keystone engine; public release complete (archived 2026-11-21). This project is read-only; its GitHub repository is archived.

Keystone owns the window, OpenGL 3.3 renderer, fixed-step clock, input sampling, libraries, exports, and headless capture (`projects/keystone`). This package owns the heist rules, AI navigation wiring, HUD, audio cues, music synth, persistence, and scene assembly, loading via `--game vaultbreak.game:VaultBreakGame` or `--project .`.

![VaultBreak opening CameraPath overlook](evidence/vaultbreak-intro.png)

![VaultBreak Pulse Scanner and Security Switch raycast picking](evidence/vaultbreak-gameplay.png)

![VaultBreak opened Sanctum archway with Crimson Core and swaying skinned banner](evidence/vaultbreak-sanctum-open.png)

![VaultBreak Floor 4 Grand Vault Core Terminal and EMP Smoke breach](evidence/vaultbreak-floor4-core.png)

![VaultBreak Tactical Overhead Cam and scanner sweep](evidence/vaultbreak-tactical-cam.png)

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
| Crouch stealth toggle | `Q` (reduces footstep noise & detection rate) |
| Flip switch / hack terminal / claim relic | `F` (crosshair `raycast_scene` or close reach) |
| Deploy acoustic decoy ping | `1` (lures nearest patrolling sentinel) |
| Pulse Scanner | `2` (`overlap_scene` sphere sweep around player) |
| Shadow Veil Cloak | `3` (hides from cones/cameras & safely crosses lasers) |
| Cycle Vault Floor (`1->2->3->4->5`) | `4` (or `NEXT FLOOR` / `CYCLE DIFFICULTY` in `P` menu) |
| Launch EMP / Smoke Orb | `5` (bounces off geometry, stuns guards/cameras & occludes LOS) |
| Tactical Overhead Cam | `6` (top-down view via a blended camera pose; gameplay input context stays active) |
| Skip intro flyover | `J` (or `Space` / `F`) |
| Restart heist | `R` |
| Pause / open menu | `P` (`RESTART HEIST`, `NEXT FLOOR`, `CYCLE DIFFICULTY`, `SKIP INTRO`, `TOGGLE MINIMAP`, `TOGGLE MUSIC`, `TACTICAL CAM`) |
| Hide HUD / release cursor / quit | `H` / `F1` / `Esc` |

## Heist Floors, Stealth & Scoring

- **Five Handcrafted Vault Floors**:
  - **Floor 1 - Outer Treasury**: twin patrolling sentinels, sweeping security cameras, moving shuttle platform, cycling doorway lasers, hackable Security Terminal (`F`) opening a secret wall shortcut, and the locked Crimson Core sanctum.
  - **Floor 2 - Laser Gallery**: 3 sentinels and staggered cross-corridor cycling lasers guarding 3 relics and gold caches.
  - **Floor 3 - Obsidian Sanctum**: dense obsidian vault with 4 cycling laser barriers and overlapping patrol lanes.
  - **Floor 4 - Grand Vault Core**: high-security core with 3 sentinels, three sweeping security cameras, a moving shuttle platform, a central Security Terminal (`F`) guarding an alternate breach wall, and 5 gold caches.
   - **Floor 5 - Aether Vault Apex**: the final vault with three patrol lanes, three sweeping cameras, four cycling lasers, a moving shuttle, five gold caches, a hackable terminal and a 65-second par time.
- **Stealth & Difficulty (`novice`, `standard`, `phantom`)**: Sentinels and sweeping cameras perceive the player through raycast- and smoke-occluded (`ray_sphere`) vision cones plus 360-degree footstep/sprint hearing radii, smoothly ramping suspicion (`0.0 -> 2.0`). Halve footstep noise by **Crouching (`Q`)**, avoid the central **Alarm Pad**, divert guards with **Decoy Pings (`1`)**, sweep threats via **Pulse Scanner (`2`)**, cloak with **Shadow Veil (`3`)**, deploy bouncing **EMP / Smoke Orbs (`5`)** to stun sensors & break LOS, and inspect routes from the **Tactical Overhead Cam (`6`)**.
- **Loot & Heist Rank (`S` / `A` / `B` / `C`)**: Collect **Golden Idol**, **Azure Prism**, and **Crimson Core**, flip the **Security Switch (`F`)** (which unlocks the Sanctum Gate and powers down lasers), optionally hack the **Security Terminal (`F`)** to dynamically open the secret breach wall (`TileMap.with_cell`), gather optional bullion **Gold Stashes**, ride moving shuttle platforms, and extract cleanly. Zero sightings earn **+400** and zero hits **+250** (**Ghost Bonus up to +650**) toward Rank `S`.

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

`VaultBreakGame.testbed_report()` aggregates live JSON-safe reports across **43 Keystone subsystem sources** (`sources` lists every included key):

| Keystone Subsystem | VaultBreak Consumer | Verification |
|---|---|---|
| `GameModule` + `bind_input` + tactical camera context + `ui_actions` | `vaultbreak/game.py` | `tests/test_game.py`, `tests/test_testbed_subsystems.py` |
| `TileMap` (`with_cell` dynamic wall breach) + `nav_authoring` (`scene_boxes`/`write_navgrid`) | `vaultbreak/level.py`, `nav/vault_f1.navgrid.json` | `tests/test_sim.py`, `tests/test_testbed_subsystems.py` |
| `CharacterController(..., platform_velocity=...)` + `SpatialGrid` + `TriggerTracker` | `vaultbreak/sim.py` (crouch, EMP orb, shuttle carry) | `tests/test_sim.py` |
| `resolve_sphere_aabb` + `ray_sphere` + `picking.raycast_scene` + `overlap_scene` | Bouncing EMP/Smoke orb, smoke LOS block, terminal/switch picking | `tests/test_sim.py`, `tests/test_game.py` |
| `NavAgent` + `PathFollower` + `steering` | Sentinel patrols & 5-floor `HeistBot` | `tests/test_sim.py`, `tests/test_game.py` |
| `CameraPath` + `CameraShaker` + `CameraRig` | Intro flyover, Tactical Overhead Cam, hit/gate shake | `tests/test_game.py`, `tests/test_testbed_subsystems.py` |
| `gltf` (`load_gltf` / `import_gltf_prefab`) + `skin` | `assets/vault_guardian.gltf` & 2-bone skinned `sanctum_banner` | `tests/test_testbed_subsystems.py`, `tests/test_keystone_integration.py` |
| `MaterialGraph` + `Prefab` + `AssetRegistry` + `MeshBuilder` | Relic PBR, cameras/terminals/platforms, `.obj`/`.png` | `tests/test_testbed_subsystems.py` |
| `Material`/`Animation`/`StateMachine`/`CameraPath`/`Prefab`/`Scene` libraries | `materials/`, `animations/`, `state_machines/`, `paths/`, `prefabs/`, `scenes/` | `tests/test_testbed_subsystems.py`, `tests/test_keystone_integration.py` |
| `scene_to_dict` / `scene_from_dict` / `restore_scene` | Live `.kscene` round-trip serialization (`scene_snapshot`) | `tests/test_testbed_subsystems.py` |
| `AnimationStateMachine` (`take_events`) + `BlendSpace1D` + `RootMotionPresenter` + `ComponentRuntime` | Speed-blended sentinels, footstep/alert anim events, sweeper, `RelicBobComponent` | `tests/test_testbed_subsystems.py` |
| `Mixer` + `audio_spatial.SoundSource` + WAV I/O | Synth SFX, 3D attenuation, `vaultbreak-theme.wav` & `vaultbreak-alert.wav` | `tests/test_testbed_subsystems.py` |
| `ParticleSystem` + `Sprite` nodes + PBR + shadows + bloom + ACES/FXAA | Particle bursts, relic/smoke/arch sprites & post chain | `scripts/capture.py`, `tests/test_keystone_integration.py` |
| `culling` + `instancing` + `merge_batches` + `plan_batches` | Live scene batching, culling & instancing metrics | `tests/test_testbed_subsystems.py` |
| `History` + `scene_diff` + `agents.AuditTrail`/`observe` | Snapshot diffs, bounded history & hash-chained agent audit | `tests/test_testbed_subsystems.py` |
| `persistence.VersionedStore` | `vaultbreak/profile.py` (`v1->v2->v3->v4->v5` migration & quarantine) | `tests/test_testbed_subsystems.py` |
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
├── nav/                      <- vault_f1.navgrid.json authored navigation grid
├── evidence/                 <- 7 PNG screenshots, bot_escape_replay.json, vaultbreak-theme.wav, vaultbreak-alert.wav, route-proof/
├── scripts/
│   ├── capture.py            <- headless screenshots, replay CommandLog & theme/alert WAV generator
│   └── route_evidence.py     <- CameraPath route proof capture & diff script
├── vaultbreak/
│   ├── __init__.py           <- package exports
│   ├── level.py              <- 5 vault floors, cameras, terminals, moving platforms, TileMap.with_cell
│   ├── sim.py                <- stealth cones/cameras/crouch, EMP/smoke orbs, shuttle carry, rank, triggers
│   ├── anim.py               <- RelicBobComponent, BlendSpace1D sentinel machine, RootMotion sweeper
│   ├── audio.py              <- synth Mixer cues and 3D spatial sound sources
│   ├── music.py              <- deterministic procedural theme & alert synth soundtracks + WAV writers
│   ├── assets.py             <- procedural OBJ/PNG/glTF, skinned banner, MaterialGraph, navgrid & libraries
│   ├── profile.py            <- VersionedStore v5 persistence with v1->v2->v3->v4->v5 migration & quarantine
│   ├── ui.py                 <- HUD floor/rank/suspicion/cooldowns, tactical banner, minimap, debrief
│   ├── testbed.py            <- unified 43-source JSON-safe testbed_report()
│   ├── game.py               <- VaultBreakGame GameModule + in-place Scene rebuilds + InputMap contexts
│   └── bot.py                <- 5-floor A* + decoy + cloak/scanner/EMP HeistBot solver
├── tests/
│   ├── conftest.py           <- Keystone path wiring and isolated save temp paths
│   ├── test_sim.py           <- 5-floor stealth, cameras, terminal breach, EMP/smoke, platform carry
│   ├── test_game.py          <- GameModule, bindings, picking, Tactical Cam, in-place floor swap, bot
│   ├── test_testbed_subsystems.py   <- 43-source report, scene_from_dict, write_navgrid, contexts, v5 store
│   └── test_keystone_integration.py <- validate_project, export_project, replay, route evidence, GL, web
└── .aikit/                   <- project memory: config, ledger, codebase map, decisions
```

<!-- aegean:brand-assets:start -->
## 🎨 Brand Assets

> **AI-Generated Brand Artwork.** The banner and logo are **AI-generated brand assets**. They are illustrative and may not literally depict every feature or the full project scope.
<!-- aegean:brand-assets:end -->

## 📜 License

Free for personal play under the Aegean Game License 1.1 (AGL-1.1); see [LICENSE](LICENSE). It is DRM-free: Licensor ships no DRM and a distributor may not add it. Streaming, modding and free mods are allowed. Commercial use, paid mods and AI training need the Aegean Commercial License 1.0 (ACL-1.0); see [COMMERCIAL.md](COMMERCIAL.md).

## Vendored Keystone engine

This archived copy bundles the former Python Keystone engine under `vendor/keystone/` (frozen snapshot from before the Rust rewrite, commit `b2823fc^`) so it stays runnable without a Keystone checkout: `python play.py --simulate --frames 120` uses the vendored engine automatically. Headless simulation needs numpy; rendered runs need the pinned PyOpenGL/glfw stack in `vendor/requirements.txt`.

