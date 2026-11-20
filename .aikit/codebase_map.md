# Codebase Map & Symbol Catalog 🗺️

> **AUTO-GENERATED & VERIFIED BY `scripts/update_knowledge_base.py`**
> This document catalogues Python modules, classes, and exported functions. See Map Coverage for any stack it does not index.

---

## 📊 Codebase Metrics
- **Total Python Modules**: `20`
- **Total Classes**: `8`
- **Total Top-Level Functions**: `58`
- **Total Class Methods**: `60`
- **Total Source Lines**: `3807`

## 🧭 Map Coverage
- **Indexed**: python (`20` module(s))
- **Not indexed by this map**: none (no non-Python source files were found)

---

## 📦 Modules & Exported Symbols

### [`demo.py`](demo.py)
> *Headless scripted drive: prints WORLD-DELTA lines, no input, exits 0.*

**Size**: `55` lines

**Functions:**
- `def _parse_seed(argv)`

---

### [`inventory.py`](inventory.py)
> *Project-owned UI inventory: one `kind|name|locator` line per control.*

**Size**: `21` lines

---

### [`play.py`](play.py)
> *One-click VaultBreak launcher.*

**Size**: `97` lines

**Functions:**
- `def build_argv(extra)` - *Return Keystone argv, defaulting ``--game`` to VaultBreak.*
- `def ensure_paths()` - *Add VaultBreak and sibling Keystone directories to ``sys.path``.*
- `def check_prerequisites()` - *Validate Python version, sibling Keystone checkout, and game package.*
- `def main(argv)` - *Run VaultBreak through Keystone after checking prerequisites.*

---

### [`scripts/capture.py`](scripts/capture.py)
> *Capture deterministic headless VaultBreak screenshots and JSON frame reports.*

**Size**: `155` lines

**Functions:**
- `def capture_shot(mode, out_path, report_path, *, width, height, seed, frames)` - *Drive VaultBreak headlessly and capture one PNG + optional JSON report.*
- `def capture_all_evidence(evidence_dir)` - *Generate the standard VaultBreak evidence suite under ``evidence/``.*
- `def main(argv)`

---

### [`tests/conftest.py`](tests/conftest.py)
> *Make VaultBreak and sibling Keystone importable and isolate runtime writes.*

**Size**: `32` lines

**Functions:**
- `def _isolated_runtime_paths(tmp_path, monkeypatch)` - *Keep test profile saves and replay exports inside a temporary directory.*

---

### [`tests/test_game.py`](tests/test_game.py)
> *Tests for VaultBreak GameModule contract, input bindings, picking, HUD, and bot.*

**Size**: `144` lines

**Functions:**
- `def test_gamemodule_contract_and_describe()`
- `def test_bind_input_has_no_unbound_or_unknown_keys()`
- `def test_determinism_and_full_state()`
- `def test_raycast_crosshair_flips_switch()`
- `def test_intro_camera_path_and_skip()`
- `def test_ui_actions_and_hud_drawing()`
- `def test_heist_bot_escapes_and_game_drives()`

---

### [`tests/test_keystone_integration.py`](tests/test_keystone_integration.py)
> *Integration tests covering Keystone project validation, web API, playtest, and GL capture.*

**Size**: `105` lines

**Functions:**
- `def test_validate_project_passes()`
- `def test_keystone_web_api_endpoints()`
- `def test_keystone_playtest_policies()`
- `def test_headless_opengl_render_and_report(tmp_path)`

---

### [`tests/test_sim.py`](tests/test_sim.py)
> *Unit tests for VaultBreak deterministic level layout and simulation.*

**Size**: `133` lines

**Functions:**
- `def test_level_reachability_and_gate_isolation()`
- `def test_player_grounding_wall_collision_step_up_and_jump()`
- `def test_triggers_relics_alarm_and_extraction_win()`
- `def test_sentinel_patrol_decoy_and_los_occlusion()`
- `def test_full_state_sections_and_replay_determinism()`

---

### [`tests/test_testbed_subsystems.py`](tests/test_testbed_subsystems.py)
> *Tests verifying every wired Keystone subsystem in the VaultBreak testbed.*

**Size**: `193` lines

**Functions:**
- `def test_testbed_report_reflective_coverage_and_determinism()`
- `def test_library_roundtrips_and_material_graph(tmp_path)`
- `def test_asset_registry_files_and_content_digests()`
- `def test_spatial_audio_attenuation_and_mixer_render()`
- `def test_profile_versioned_store_migration_and_quarantine(tmp_path)`
- `def test_component_lifecycle_and_sentinel_state_machine()`
- `def test_camera_rig_overlay_excluded_from_picking_and_batches()`

---

### [`vaultbreak/__init__.py`](vaultbreak/__init__.py)
> *VaultBreak: a deterministic 3D relic heist testbed for the Keystone Engine.*

**Size**: `27` lines

**Functions:**
- `def __getattr__(name)`

---

### [`vaultbreak/anim.py`](vaultbreak/anim.py)
> *Deterministic animations, state machines, and lifecycle components for VaultBreak.*

**Size**: `261` lines

**Classes:**
- `class RelicBobComponent` - *Lifecycle-driven bobbing and rotation component for relic crystals.*
  - Method `.start(ctx)`
  - Method `.update(ctx)`
  - Method `.stop(ctx)`

**Functions:**
- `def build_sentinel_clips()` - *Return the three sentinel animation clips used by the state machine.*
- `def build_sentinel_state_machine()` - *Create the parameter-driven state machine for a vault sentinel.*
- `def build_world_animator()` - *Create the Engine-visible AnimationController for vault mechanisms.*

---

### [`vaultbreak/assets.py`](vaultbreak/assets.py)
> *Procedural assets, MaterialGraph, Prefabs, CameraPath, and Keystone libraries.*

**Size**: `390` lines

**Functions:**
- `def _pedestal_obj_text()` - *Generate a clean octagonal stone pedestal OBJ with UVs and normals.*
- `def ensure_source_assets(project_dir)` - *Ensure ``assets/relic_pedestal.obj`` and ``assets/vault_tile.png`` exist.*
- `def build_relic_material_graph()` - *Build a declarative PBR MaterialGraph for VaultBreak's relic crystals.*
- `def build_relic_prefab(pedestal_mesh, crystal_mesh, halo_mesh, pedestal_mat, crystal_mat, halo_mat)` - *Build a reusable 3-node relic prefab with a RelicBobComponent.*
- `def build_intro_camera_path(level)` - *Build the 2.0-second vault flyover camera path into player spawn.*
- `def register_shared_assets(registry, level, project_dir)` - *Register VaultBreak meshes, textures, and materials in ``registry``.*
- `def ensure_project_libraries(project_dir, level)` - *Materialize ``keystone.json`` and all Keystone library artifacts.*
- `def load_project_libraries(project_dir, registry, component_types)` - *Open and return all six Keystone file-backed libraries for VaultBreak.*

---

### [`vaultbreak/audio.py`](vaultbreak/audio.py)
> *Deterministic synth audio mixer and 3D spatial sound attenuation for VaultBreak.*

**Size**: `100` lines

**Classes:**
- `class VaultAudio` - *Manages synth event cues and 3D spatial audio sources for sentinels.*
  - Method `.__init__()`
  - Method `.play_event(event)` - *Play one deterministic synth cue for a simulation event.*
  - Method `.build_spatial_sources(sim)` - *Build 3D SoundSource entries for active sentinels and decoy pings.*
  - Method `.spatial_snapshot(sim)` - *Return Keystone spatial_report() for current listener and sources.*
  - Method `.render_spatial_preview(sim)` - *Mix attenuated 3D spatial sources into one deterministic AudioClip.*

---

### [`vaultbreak/bot.py`](vaultbreak/bot.py)
> *Deterministic headless heist solver bot proving VaultBreak is winnable.*

**Size**: `133` lines

**Classes:**
- `class HeistBot` - *Navigates the vault via A* to flip the switch, grab 3 relics, and escape.*
  - Method `.__init__()`
  - Method `._current_target(sim)`
  - Method `._plan(sim)`
  - Method `.next_action(sim)` - *Compute one fixed-step ActionState toward the next heist objective.*

**Functions:**
- `def _wrap_angle(angle)`
- `def run_heist_bot(seed, max_frames)` - *Run ``HeistBot`` through ``VaultBreakGame`` and return the finished game.*

---

### [`vaultbreak/game.py`](vaultbreak/game.py)
> *VaultBreak GameModule adapter connecting VaultSim to Keystone Engine.*

**Size**: `798` lines

**Classes:**
- `class VaultBreakGame` - *Keystone GameModule for VaultBreak, the 3D relic heist testbed.*
  - Method `.__init__(*, seed, skip_intro, persist)`
  - Method `._build_particles()`
  - Method `.bind_input(mapping)` - *Bind VaultBreak gameplay controls on top of Keystone defaults.*
  - Method `.actions()` - *Declare axes and buttons supported by VaultBreak.*
  - Method `.ui_actions()` - *Add VaultBreak actions to Keystone's built-in pause menu.*
  - Method `._skip_intro()`
  - Method `._toggle_minimap()`
  - Method `.reset()` - *Reset heist simulation, scene, animations, particles, and intro path.*
  - Method `.build_scene()` - *Construct the full PBR/Shadow/Bloom VaultBreak scene.*
  - Method `._sync_camera_and_rig()`
  - Method `._consume_events()`
  - Method `._sync_scene_nodes(dt)`
  - Method `._update_picking(actions)`
  - Method `._crosshair_label()`
  - Method `.update(dt, actions)` - *Advance one fixed simulation and presentation step.*
  - Method `.snapshot()` - *Return JSON-safe simulation snapshot plus presentation flags.*
  - Method `.full_state()` - *Return hidden replay state for Keystone full_state_hash verification.*
  - Method `.status()` - *Return compact HUD status string.*
  - Method `.draw_ui(canvas, state)` - *Render VaultBreak's HUD overlay on Keystone's Canvas.*
  - Method `.testbed_report()` - *Return the unified JSON-safe Keystone subsystem testbed report.*
- `class VaultBreakGameLive` - *Interactive desktop variant with profile persistence enabled.*
  - Method `.__init__(*, seed, skip_intro)`

---

### [`vaultbreak/level.py`](vaultbreak/level.py)
> *Deterministic VaultBreak dungeon floorplan, TileMap, colliders, and NavGrids.*

**Size**: `201` lines

**Classes:**
- `class VaultLevel` - *Immutable spatial definition of the VaultBreak heist level.*
  - Method `.world_center(cell, y)` - *Return the world-space center of grid ``cell`` at height ``y``.*
  - Method `.cell_from_world(position)` - *Convert a world XZ position to the clamped integer grid cell.*
  - Method `.nearest_open_cell(position, *, gate_open)` - *Return ``cell_from_world`` if open, or the nearest open neighbor.*
  - Method `.static_colliders(*, gate_open)` - *Return world AABBs for floor, dais, walls, and locked gate.*

**Functions:**
- `def build_vault_level()` - *Parse ``VAULT_LAYOUT`` into a validated ``VaultLevel``.*

---

### [`vaultbreak/profile.py`](vaultbreak/profile.py)
> *Versioned atomic profile persistence for VaultBreak using Keystone VersionedStore.*

**Size**: `107` lines

**Functions:**
- `def _default_profile()`
- `def _migrate_v1_to_v2(data)`
- `def _validate_profile(data)`
- `def make_store(path)` - *Return a configured VersionedStore for VaultBreak player records.*
- `def load_profile(path)` - *Load the persisted profile, recovering via migration/backup/quarantine.*
- `def record_run(summary, path)` - *Update the profile with one finished heist summary and save atomically.*

---

### [`vaultbreak/sim.py`](vaultbreak/sim.py)
> *Pure deterministic VaultBreak simulation using Keystone core modules.*

**Size**: `508` lines

**Classes:**
- `class SentinelState` - *Mutable state for one patrolling/pursuing vault sentinel.*
  - Property `.position`
- `class VaultSim` - *Deterministic fixed-step simulation for the VaultBreak relic heist.*
  - Method `.__init__(seed, level)`
  - Method `._populate_broadphase()`
  - Method `._init_sentinels()`
  - Property `.relics_collected`
  - Property `.alert_level`
  - Method `.eye_position()` - *Return the player's first-person eye position.*
  - Method `.forward_horizontal()` - *Return the horizontal unit forward vector for player yaw.*
  - Method `.right_horizontal()` - *Return the horizontal unit right vector for player yaw.*
  - Method `._colliders_near(box)`
  - Method `._trigger_volumes()`
  - Method `.flip_switch()` - *Unlock the inner sanctum gate and allow sentinels to path through.*
  - Method `.collect_relic(index)` - *Collect relic ``index`` if not already taken.*
  - Method `.deploy_decoy()` - *Emit an acoustic decoy ping in front of the player to lure nearest sentinel.*
  - Method `._lure_nearest_sentinel(cell, *, duration)`
  - Method `._has_line_of_sight(origin, target, *, max_range)`
  - Method `._update_player(dt, actions, sprinting)`
  - Method `._update_triggers_and_actions(actions)`
  - Method `._complete_escape()`
  - Method `._update_sentinels(dt, sprinting)`
  - Method `.step(dt, actions)` - *Advance the VaultBreak simulation by ``dt`` seconds.*
  - Method `.snapshot()` - *Return the JSON-safe public simulation snapshot.*
  - Method `.full_state()` - *Return hidden replay-critical state under Keystone STATE_SECTIONS.*

---

### [`vaultbreak/testbed.py`](vaultbreak/testbed.py)
> *Unified JSON-safe Keystone subsystem testbed report for VaultBreak.*

**Size**: `110` lines

**Functions:**
- `def build_testbed_report(game)` - *Return one JSON-safe aggregate report covering every wired Keystone system.*

---

### [`vaultbreak/ui.py`](vaultbreak/ui.py)
> *Presentation-only VaultBreak HUD, minimap, crosshair, and outcome overlays.*

**Size**: `237` lines

**Functions:**
- `def _stealth_label(sim)`
- `def _objective_text(sim)`
- `def _draw_minimap(canvas, state, sim)`
- `def draw_vault_hud(canvas, state, sim, crosshair_label, *, intro_active, show_minimap)` - *Draw VaultBreak's status card, crosshair, objective panel, and minimap.*

---
