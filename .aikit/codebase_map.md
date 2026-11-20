# Codebase Map & Symbol Catalog 🗺️

> **AUTO-GENERATED & VERIFIED BY `scripts/update_knowledge_base.py`**
> This document catalogues Python modules, classes, and exported functions. See Map Coverage for any stack it does not index.

---

## 📊 Codebase Metrics
- **Total Python Modules**: `22`
- **Total Classes**: `16`
- **Total Top-Level Functions**: `101`
- **Total Class Methods**: `84`
- **Total Source Lines**: `6951`

## 🧭 Map Coverage
- **Indexed**: python (`22` module(s))
- **Not indexed by this map**: none (no non-Python source files were found)

---

## 📦 Modules & Exported Symbols

### [`demo.py`](demo.py)
> *Headless scripted drive: prints WORLD-DELTA lines, no input, exits 0.*

**Size**: `61` lines

**Functions:**
- `def _parse_seed(argv)`

---

### [`inventory.py`](inventory.py)
> *Project-owned UI inventory: one `kind|name|locator` line per control.*

**Size**: `34` lines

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
> *Capture deterministic headless VaultBreak v3 screenshots, replay log, and WAV loops.*

**Size**: `231` lines

**Functions:**
- `def export_bot_replay(out_path, *, seed, floor)` - *Record a deterministic full-escape HeistBot CommandLog compatible with ``play.py --replay``.*
- `def capture_shot(mode, out_path, report_path, *, width, height, seed, frames)` - *Drive VaultBreak headlessly and capture one PNG + optional JSON report.*
- `def capture_all_evidence(evidence_dir)` - *Generate the standard VaultBreak v3 evidence suite under ``evidence/``.*
- `def main(argv)`

---

### [`scripts/route_evidence.py`](scripts/route_evidence.py)
> *Capture deterministic headless Keystone camera-path evidence routes for VaultBreak.*

**Size**: `109` lines

**Functions:**
- `def run_route_evidence(out_dir, *, width, height, frames, seed, floor, compare)` - *Run a 3-checkpoint CameraPath evidence capture and optional diff.*
- `def main(argv)`

---

### [`tests/conftest.py`](tests/conftest.py)
> *Make VaultBreak and sibling Keystone importable and isolate runtime writes.*

**Size**: `32` lines

**Functions:**
- `def _isolated_runtime_paths(tmp_path, monkeypatch)` - *Keep test profile saves and replay exports inside a temporary directory.*

---

### [`tests/test_game.py`](tests/test_game.py)
> *Tests for VaultBreak v3 GameModule contract, input bindings, picking, HUD, gadgets, and bot.*

**Size**: `238` lines

**Functions:**
- `def test_gamemodule_contract_and_describe()`
- `def test_bind_input_has_no_unbound_or_unknown_keys()`
- `def test_determinism_and_full_state()`
- `def test_raycast_crosshair_flips_switch()`
- `def test_pulse_scanner_cloak_and_in_place_floor_cycling()`
- `def test_terminal_hack_emp_smoke_and_tactical_cam()`
- `def test_intro_camera_path_and_skip()`
- `def test_ui_actions_and_hud_drawing()`
- `def test_heist_bot_escapes_and_game_drives()`

---

### [`tests/test_keystone_integration.py`](tests/test_keystone_integration.py)
> *Integration tests covering validation, web API, playtest, export, replay, and GL.*

**Size**: `158` lines

**Functions:**
- `def test_validate_project_passes()`
- `def test_export_project_bundle(tmp_path)`
- `def test_bot_escape_replay_log_verified()`
- `def test_keystone_web_api_endpoints()`
- `def test_keystone_playtest_policies()`
- `def test_headless_opengl_render_and_report(tmp_path)`
- `def test_evidence_route_capture_and_diff(tmp_path)`

---

### [`tests/test_sim.py`](tests/test_sim.py)
> *Unit tests for VaultBreak 4-floor levels, stealth mechanics, gadgets, and determinism.*

**Size**: `293` lines

**Functions:**
- `def test_all_four_floors_reachability_and_validation()`
- `def test_player_grounding_wall_collision_step_up_and_jump()`
- `def test_crouch_stealth_and_moving_platform_carry()`
- `def test_emp_sphere_bounce_smoke_occlusion_and_terminal_hack()`
- `def test_sweeping_security_camera_detects_player()`
- `def test_directional_vision_cone_and_suspicion_ramp()`
- `def test_lasers_gold_abilities_and_ghost_rank()`
- `def test_heist_bot_escapes_all_four_floors(floor)`
- `def test_full_state_sections_and_replay_determinism()`

---

### [`tests/test_testbed_subsystems.py`](tests/test_testbed_subsystems.py)
> *Tests verifying all 37 Keystone subsystems in the VaultBreak v3 testbed.*

**Size**: `384` lines

**Functions:**
- `def test_testbed_report_reflective_coverage_and_determinism()`
- `def test_library_roundtrips_and_material_graph(tmp_path)`
- `def test_asset_registry_files_and_content_digests()`
- `def test_spatial_audio_attenuation_and_mixer_render()`
- `def test_soundtrack_wav_roundtrip(tmp_path)`
- `def test_profile_versioned_store_migration_and_quarantine(tmp_path)`
- `def test_component_lifecycle_and_sentinel_state_machine()`
- `def test_snapshot_restore_navgrid_input_contexts_and_tilemap(tmp_path)`
- `def test_skinning_gltf_root_motion_and_blendspace(tmp_path)`
- `def test_culling_instancing_merge_history_and_audit_trail()`
- `def test_camera_rig_overlay_excluded_from_picking_and_batches()`

---

### [`vaultbreak/__init__.py`](vaultbreak/__init__.py)
> *VaultBreak: a deterministic 3D relic heist testbed for the Keystone Engine.*

**Size**: `27` lines

**Functions:**
- `def __getattr__(name)`

---

### [`vaultbreak/anim.py`](vaultbreak/anim.py)
> *Deterministic animations, BlendSpace1D, RootMotion, and lifecycle components.*

**Size**: `365` lines

**Classes:**
- `class RelicBobComponent` - *Lifecycle-driven bobbing and rotation component for relic crystals.*
  - Method `.start(ctx)`
  - Method `.update(ctx)`
  - Method `.stop(ctx)`

**Functions:**
- `def build_sentinel_clips()` - *Return sentinel animation clips used by state machine and blend space.*
- `def build_sentinel_blend_space()` - *Create a 1D locomotion blend space driven by sentinel speed.*
- `def build_sentinel_state_machine()` - *Create the parameter-driven state machine with BlendSpace1D patrol.*
- `def build_sweeper_root_motion(level)` - *Create a looping root-motion sweeper drone for the Entry Vestibule.*
- `def build_world_animator()` - *Create the Engine-visible AnimationController for vault mechanisms.*

---

### [`vaultbreak/assets.py`](vaultbreak/assets.py)
> *Procedural OBJ/PNG/glTF assets, skinned meshes, MaterialGraph, Prefabs, and Keystone libraries.*

**Size**: `685` lines

**Functions:**
- `def _pedestal_obj_text()` - *Generate a clean octagonal stone pedestal OBJ with UVs and normals.*
- `def _guardian_gltf_text()` - *Generate a valid glTF 2.0 monument asset with embedded binary buffer.*
- `def build_skinned_banner_mesh()` - *Build a 2-bone skinned double-sided Sanctum banner MeshData.*
- `def build_archway_mesh()` - *Build a stone doorway archway using MeshBuilder.*
- `def build_gold_pile_mesh()` - *Build a stacked bullion stash using MeshBuilder.*
- `def build_relic_meshes()` - *Return distinct procedural meshes for Golden Idol, Azure Prism, Crimson Core.*
- `def build_vision_cone_mesh(radius, half_angle_rad)` - *Build a translucent-style floor wedge mesh showing sentinel vision cone.*
- `def build_camera_mesh()` - *Build a compact security camera housing + lens barrel via MeshBuilder.*
- `def build_terminal_mesh()` - *Build a security override terminal kiosk via MeshBuilder.*
- `def build_platform_mesh()` - *Build a steel hover shuttle platform mesh via MeshBuilder.*
- `def ensure_source_assets(project_dir)` - *Ensure ``.obj``, ``.png``, and ``.gltf`` assets exist on disk.*
- `def build_relic_material_graph()` - *Build a declarative PBR MaterialGraph for VaultBreak's relic crystals.*
- `def build_relic_prefab(pedestal_mesh, crystal_mesh, halo_mesh, pedestal_mat, crystal_mat, halo_mat)` - *Build a reusable 3-node relic prefab with a RelicBobComponent.*
- `def build_intro_camera_path(level)` - *Build the 2.0-second vault flyover camera path into player spawn.*
- `def register_shared_assets(registry, level, project_dir)` - *Register VaultBreak meshes, textures, and materials in ``registry``.*
- `def ensure_project_libraries(project_dir, level)` - *Materialize ``keystone.json`` and all Keystone library artifacts.*
- `def load_project_libraries(project_dir, registry, component_types)` - *Open and return all six Keystone file-backed libraries for VaultBreak.*

---

### [`vaultbreak/audio.py`](vaultbreak/audio.py)
> *Deterministic synth audio mixer and 3D spatial sound attenuation for VaultBreak.*

**Size**: `128` lines

**Classes:**
- `class VaultAudio` - *Manages synth event cues and 3D spatial audio sources for sentinels.*
  - Method `.__init__()`
  - Method `.play_event(event)` - *Play one deterministic synth cue for a simulation or animation event.*
  - Method `.build_spatial_sources(sim)` - *Build 3D SoundSource entries for active sentinels and decoy pings.*
  - Method `.spatial_snapshot(sim)` - *Return Keystone spatial_report() for current listener and sources.*
  - Method `.render_spatial_preview(sim)` - *Mix attenuated 3D spatial sources into one deterministic AudioClip.*

---

### [`vaultbreak/bot.py`](vaultbreak/bot.py)
> *Deterministic headless heist solver bot across all 4 VaultBreak floors.*

**Size**: `172` lines

**Classes:**
- `class HeistBot` - *Navigates any VaultBreak floor via A*, decoys, cloak, EMP, and laser avoidance.*
  - Method `.__init__()`
  - Method `._current_target(sim)`
  - Method `._plan(sim)`
  - Method `.next_action(sim)` - *Compute one fixed-step ActionState toward the next heist objective.*

**Functions:**
- `def _wrap_angle(angle)`
- `def run_heist_bot_sim(seed, *, floor, difficulty, max_frames)` - *Run ``HeistBot`` on ``VaultSim`` and return the finished simulation.*

---

### [`vaultbreak/game.py`](vaultbreak/game.py)
> *VaultBreak v3 GameModule adapter connecting VaultSim to Keystone Engine.*

**Size**: `1392` lines

**Classes:**
- `class VaultBreakGame` - *Keystone GameModule for VaultBreak, the 4-floor 3D stealth heist testbed.*
  - Method `.__init__(*, seed, skip_intro, persist, floor, difficulty)`
  - Method `._build_particles()`
  - Method `.bind_input(mapping)` - *Bind VaultBreak gameplay and tactical-context controls within Keystone GL keys.*
  - Method `.actions()` - *Declare axes and buttons supported by VaultBreak.*
  - Method `.ui_actions()` - *Add VaultBreak actions to Keystone's built-in pause menu.*
  - Method `._skip_intro()`
  - Method `._toggle_minimap()`
  - Method `._toggle_music()`
  - Method `._toggle_tactical_cam()`
  - Method `._next_floor()`
  - Method `._cycle_difficulty()`
  - Method `.reset()` - *Reset heist simulation, repopulate active Scene in-place, and reset helpers.*
  - Method `._find_guardian_position()`
  - Method `.build_scene()` - *Construct (or return and populate) the PBR/Shadow/Bloom/Sprite/Skinned Scene.*
  - Method `._populate_scene(scene)` - *Populate ``scene`` in-place so ``Engine`` sees updates across floor resets.*
  - Method `._sync_camera_and_rig()`
  - Method `._consume_events()`
  - Method `._sync_scene_nodes(dt)`
  - Method `._has_nearby_interactive(origin, radius)`
  - Method `._update_picking(actions)`
  - Method `._crosshair_label()`
  - Method `._scan_summary_label()`
  - Method `.update(dt, actions)` - *Advance one fixed simulation and presentation step.*
  - Method `.snapshot()` - *Return JSON-safe simulation snapshot plus presentation flags.*
  - Method `.full_state()` - *Return hidden replay state for Keystone full_state_hash verification.*
  - Method `.status()` - *Return compact HUD status string.*
  - Method `.draw_ui(canvas, state)` - *Render VaultBreak's HUD overlay on Keystone's Canvas.*
  - Method `.testbed_report()` - *Return the unified JSON-safe Keystone subsystem testbed report.*
- `class VaultBreakGameLive` - *Interactive desktop variant with profile persistence enabled.*
  - Method `.__init__(*, seed, skip_intro, floor, difficulty)`

---

### [`vaultbreak/level.py`](vaultbreak/level.py)
> *Multi-floor VaultBreak dungeon floorplans, TileMaps, lasers, cameras, platforms, and NavGrids.*

**Size**: `570` lines

**Classes:**
- `class DifficultySpec` - *Gameplay tuning parameters for one VaultBreak difficulty tier.*
- `class LaserBarrier` - *A cycling security laser tripwire across one grid cell.*
- `class SecurityCameraSpec` - *Wall-mounted sweeping vault security camera definition.*
- `class MovingPlatformSpec` - *Shuttle hover platform carrying the player across open vault halls.*
- `class _FloorSpec`
- `class VaultLevel` - *Immutable spatial definition of one VaultBreak heist floor.*
  - Method `.world_center(cell, y)` - *Return the world-space center of grid ``cell`` at height ``y``.*
  - Method `.cell_from_world(position)` - *Convert a world XZ position to the clamped integer grid cell.*
  - Method `.nearest_open_cell(position, *, gate_open)` - *Return ``cell_from_world`` if open, or the nearest open neighbor.*
  - Method `.with_secret_opened()` - *Return a copy of this level with ``secret_wall_cell`` breached via ``TileMap.with_cell``.*
  - Method `.static_colliders(*, gate_open)` - *Return world AABBs for floor, dais, walls, and locked gate.*

**Functions:**
- `def is_laser_active(laser, sim_time)` - *Return whether ``laser`` is emitting at ``sim_time``.*
- `def platform_pose_and_velocity(spec, sim_time)` - *Return deterministic ``(center, velocity)`` of ``spec`` at ``sim_time``.*
- `def get_difficulty(name)` - *Return validated ``DifficultySpec`` or raise ``KeystoneError``.*
- `def build_vault_level(floor)` - *Parse floor ``1..4`` into a validated ``VaultLevel``.*

---

### [`vaultbreak/music.py`](vaultbreak/music.py)
> *Deterministic procedural stealth and alert soundtracks using Keystone audio core.*

**Size**: `132` lines

**Functions:**
- `def _envelope_clip(clip, attack, release)` - *Apply a smooth linear attack/release envelope to avoid clicks.*
- `def _mix_into(buffer, clip, delay_seconds, gain)` - *Accumulate ``clip`` multiplied by ``gain`` into ``buffer`` at ``delay_seconds``.*
- `def _synth_loop(*, seed, bars, beat, bass_notes, lead_notes, name)`
- `def build_soundtrack_clip(seed, bars)` - *Synthesize a deterministic 4.0-second stealth synth loop.*
- `def build_alert_soundtrack_clip(seed, bars)` - *Synthesize a higher-tempo alert/chase synth loop.*
- `def render_soundtrack(out_path, seed)` - *Write VaultBreak's deterministic stealth WAV loop atomically and return its path.*
- `def render_alert_soundtrack(out_path, seed)` - *Write VaultBreak's deterministic alert/chase WAV loop atomically and return its path.*

---

### [`vaultbreak/profile.py`](vaultbreak/profile.py)
> *Versioned atomic profile persistence (v4) using Keystone VersionedStore.*

**Size**: `183` lines

**Functions:**
- `def _default_profile()`
- `def _migrate_v1_to_v2(data)`
- `def _migrate_v2_to_v3(data)`
- `def _migrate_v3_to_v4(data)`
- `def _validate_profile(data)`
- `def make_store(path)` - *Return a configured VersionedStore for VaultBreak player records.*
- `def load_profile(path)` - *Load the persisted profile, recovering via migration/backup/quarantine.*
- `def record_run(summary, path)` - *Update the profile with one finished heist summary and save atomically.*

---

### [`vaultbreak/sim.py`](vaultbreak/sim.py)
> *Deterministic multi-floor stealth simulation for VaultBreak.*

**Size**: `992` lines

**Classes:**
- `class SentinelState` - *Mutable state for one patrolling/pursuing vault sentinel.*
  - Property `.position`
- `class CameraState` - *Mutable state for one sweeping security camera.*
- `class EmpOrbState` - *Flying EMP/smoke projectile resolved against level geometry via Sphere/AABB physics.*
- `class SmokeCloudState` - *Active EMP smoke sphere that blocks sentinel and camera line of sight.*
- `class VaultSim` - *Deterministic fixed-step simulation for the VaultBreak relic heist.*
  - Method `.__init__(seed, level, *, floor, difficulty)`
  - Method `._refresh_wall_boxes()`
  - Method `._populate_broadphase()`
  - Method `._init_sentinels()`
  - Method `._init_cameras()`
  - Property `.relics_collected`
  - Property `.alert_level`
  - Property `.max_suspicion`
  - Method `.active_lasers()` - *Return active state for each floor laser barrier.*
  - Method `.eye_position()` - *Return the player's first-person eye position.*
  - Method `.camera_world_position(cam)` - *Return the lens world position for a wall-mounted security camera.*
  - Method `.forward_horizontal()` - *Return the horizontal unit forward vector for player yaw.*
  - Method `.right_horizontal()` - *Return the horizontal unit right vector for player yaw.*
  - Method `._colliders_near(box)`
  - Method `._trigger_volumes()`
  - Method `.flip_switch()` - *Unlock the inner sanctum gate, disable lasers, and allow sentinels through.*
  - Method `.hack_terminal()` - *Disable all security cameras and breach the secret wall via TileMap.with_cell.*
  - Method `.collect_relic(index)` - *Collect relic ``index`` if not already taken.*
  - Method `.collect_gold(index)` - *Collect bonus gold cache ``index``.*
  - Method `.deploy_decoy()` - *Emit an acoustic decoy ping in front of the player to lure nearest sentinel.*
  - Method `.activate_scan()` - *Activate the Pulse Scanner sonar ring.*
  - Method `.activate_cloak()` - *Activate Shadow Veil cloak to shrink detection cones and bypass lasers.*
  - Method `.launch_emp()` - *Launch a bouncing EMP/smoke sphere that stuns sentinels and blocks vision.*
  - Method `._lure_nearest_sentinel(cell, *, duration)`
  - Method `._has_line_of_sight(origin, target, *, max_range, respect_smoke)`
  - Method `._sentinel_detects_player(sentinel, sprinting)` - *Return ``(detected, speed_factor)`` using directional cone + hearing.*
  - Method `._update_cameras(dt)`
  - Method `._update_emp_and_smoke(dt)`
  - Method `._detonate_emp(center)`
  - Method `._apply_damage(event_name)`
  - Method `._update_platform_and_player(dt, actions, sprinting)`
  - Method `._update_triggers_and_actions(actions)`
  - Method `._complete_escape()`
  - Method `._update_sentinels(dt, sprinting)`
  - Method `.step(dt, actions)` - *Advance the VaultBreak simulation by ``dt`` seconds.*
  - Method `.snapshot()` - *Return the JSON-safe public simulation snapshot.*
  - Method `.full_state()` - *Return hidden replay state under Keystone STATE_SECTIONS.*

---

### [`vaultbreak/testbed.py`](vaultbreak/testbed.py)
> *Unified 37-source JSON-safe Keystone subsystem testbed report for VaultBreak.*

**Size**: `290` lines

**Functions:**
- `def _sprite_count(scene)`
- `def _skinning_report(scene)`
- `def _gltf_report()`
- `def _agents_report(game, sim)`
- `def build_testbed_report(game)` - *Return one JSON-safe aggregate report covering every wired Keystone system.*

---

### [`vaultbreak/ui.py`](vaultbreak/ui.py)
> *Presentation-only VaultBreak HUD, minimap, suspicion meter, tactical feed, and debrief.*

**Size**: `378` lines

**Functions:**
- `def _stealth_label(sim)`
- `def _objective_text(sim)`
- `def _draw_minimap(canvas, state, sim)`
- `def draw_vault_hud(canvas, state, sim, crosshair_label, *, intro_active, show_minimap, scan_summary, tactical_cam_active)` - *Draw VaultBreak's status card, suspicion meter, scan/tactical banner, and minimap.*

---
