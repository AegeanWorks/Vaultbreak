# Codebase Map & Symbol Catalog 🗺️

> **AUTO-GENERATED & VERIFIED BY `scripts/update_knowledge_base.py`**
> This document catalogues Python modules, classes, and exported functions. See Map Coverage for any stack it does not index.

---

## 📊 Codebase Metrics
- **Total Python Modules**: `22`
- **Total Classes**: `18`
- **Total Top-Level Functions**: `249`
- **Total Class Methods**: `98`
- **Total Source Lines**: `10608`

## 🧭 Map Coverage
- **Indexed**: python (`22` module(s))
- **Not indexed by this map**: none (no non-Python source files were found)

---

## 📦 Modules & Exported Symbols

### [`demo.py`](demo.py)
> *Headless scripted drive: prints WORLD-DELTA lines, no input, exits 0.*

**Size**: `67` lines

**Functions:**
- `def _parse_seed(argv)`

---

### [`inventory.py`](inventory.py)
> *Project-owned UI inventory: one `kind|name|locator` line per control.*

**Size**: `38` lines

---

### [`play.py`](play.py)
> *One-click VaultBreak launcher.*

**Size**: `117` lines

**Functions:**
- `def build_argv(extra)` - *Return Keystone argv, defaulting ``--game`` to VaultBreak.*
- `def ensure_paths()` - *Add VaultBreak and sibling Keystone directories to ``sys.path``.*
- `def check_prerequisites()` - *Validate Python version, sibling Keystone checkout, and game package.*
- `def main(argv)` - *Run VaultBreak through Keystone after checking prerequisites.*

---

### [`scripts/capture.py`](scripts/capture.py)
> *Capture deterministic headless VaultBreak v4 screenshots, replay log, and WAV loops.*

**Size**: `277` lines

**Functions:**
- `def export_bot_replay(out_path, *, seed, floor)` - *Record a deterministic full-escape HeistBot CommandLog compatible with ``play.py --replay``.*
- `def capture_shot(mode, out_path, report_path, *, width, height, seed, frames)` - *Drive VaultBreak headlessly and capture one PNG + optional JSON report.*
- `def capture_all_evidence(evidence_dir, *, width, height, seed, frames)` - *Generate the standard VaultBreak v4 evidence suite under ``evidence/``.*
- `def main(argv)`

---

### [`scripts/route_evidence.py`](scripts/route_evidence.py)
> *Capture deterministic headless Keystone camera-path evidence routes for VaultBreak.*

**Size**: `116` lines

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
> *Tests for VaultBreak v4 GameModule contract, input bindings, blend/cache, HUD, and bot.*

**Size**: `1142` lines

**Functions:**
- `def test_scan_summary_counts_entities_not_meshes()` - *One relic/sentinel is one entity, not three or four mesh nodes.*
- `def test_toggle_music_controls_soundtrack_voices()` - *The music toggle must actually gate soundtrack scheduling.*
- `def test_sentinel_cone_scaled_to_difficulty_sight_range()` - *The drawn telegraph must cover the detection range of the chosen tier.*
- `def test_sentinel_alert_is_not_reported_as_spotted()` - *A guard that noticed us but gave no chase is ALERT, not SPOTTED.*
- `def test_objective_drops_terminal_hint_after_hack()` - *Don't ask for a hack the player already performed.*
- `def test_debrief_counts_camera_only_sighting()` - *A camera-only sighting must be visible on the end screen.*
- `def test_sentinel_cone_covers_sprint_detection_range()` - *Sprinting is spotted farther than the drawn cone currently shows.*
- `def test_laser_capture_does_not_blame_sentinels()` - *Two laser hits can capture an unspotted player; don't blame guards.*
- `def test_scanner_tip_reflects_camera_tracking()` - *The scanner tip colour must react to a fully tracking camera.*
- `def test_camera_tracking_is_not_reported_as_hidden()` - *A camera watching the player is not 'HIDDEN' on the HUD.*
- `def test_camera_tracking_triggers_alert_music()` - *Adaptive music must react to camera-only tracking.*
- `def test_hud_status_card_uses_actual_relic_count()` - *The always-visible status card must not print a fixed /3.*
- `def test_status_uses_actual_relic_count()` - *Status text must not hard-code the three-relic layout.*
- `def test_headless_proof_commands_do_not_persist_profile()` - *Replay/simulate proofs must not write to the real player profile.*
- `def test_skip_intro_persists_across_restart_and_floor_change()` - *Once skipped, the flyover stays off for later runs and floors.*
- `def test_project_manifest_game_persists_profile()` - *The --project manifest game must also be persistence-enabled.*
- `def test_launcher_game_persists_profile()` - *The shipped launcher must use the persistence-enabled game class.*
- `def test_launcher_passes_standalone_commands_through()` - *The one-click launcher must not inject --game into standalone commands.*
- `def test_mixer_voices_are_per_frame_and_cleared_on_reset()` - *SFX cues belong to the frame; restarts must not inherit old voices.*
- `def test_minimap_sentinel_tick_covers_sprint_detection_range()` - *The sentinel tick must reflect sprint detection, like the 3-D cone.*
- `def test_minimap_direction_lines_scale_with_detection_range()` - *Harder tiers draw longer threat indicators on the tactical minimap.*
- `def test_zero_dt_interact_does_not_mutate_sim()` - *A zero-length tick must not run unlogged picking side effects.*
- `def test_committed_sentinel_kstate_matches_runtime_transition_order()` - *The shipped .kstate must not have the stale transition ordering.*
- `def test_debrief_does_not_count_partial_camera_tracking()` - *A camera that only noticed us is not a full SPOTTED in the debrief.*
- `def test_stealth_label_not_hidden_after_camera_tracking()` - *A latched camera sighting must keep the stealth HUD from saying HIDDEN.*
- `def test_proof_with_project_does_not_persist_profile()` - *--project must not suppress the proof game spec for replay commands.*
- `def test_camera_cone_scaled_to_camera_sight_range()` - *The 3-D camera cone must scale with the camera's detection range.*
- `def test_minimap_camera_colour_is_per_camera()` - *A global camera_tracked flag must not recolour a clean camera.*
- `def test_minimap_patrol_guard_not_amber()` - *A calm patrol guard must not be drawn in the ALERT amber.*
- `def test_minimap_camera_indicates_tracking()` - *A tracking camera must not show the same colour as an idle one.*
- `def test_light_mood_reacts_to_alert()` - *The lantern must change on ALERT, not only on a full spot.*
- `def test_minimap_searching_guard_not_red()` - *The minimap must not draw a searching guard as a full chaser.*
- `def test_camera_cone_thresholds_match_presentation()` - *Camera cone colour must use the same spot/alert thresholds as the HUD.*
- `def test_scan_overlaps_exclude_collected_relic_same_frame()` - *The scanner must not report a relic collected on the scan frame.*
- `def test_searching_guard_cone_not_chase_colour()` - *A guard whose alertness decayed below chase must not read as chasing.*
- `def test_suspicion_bar_reflects_latched_tracking()` - *An ALERT label must have a lit bar even after live suspicion fades.*
- `def test_suspicion_meter_full_and_red_on_camera_spotted()` - *A full camera acquisition must show a full red suspicion bar.*
- `def test_music_voice_is_sustained_across_frames()` - *The theme must stay scheduled across frames, not vanish after one.*
- `def test_profile_value_error_does_not_crash_frame(monkeypatch)` - *A ValueError from persistence must not terminate the engine loop.*
- `def test_profile_docstring_version_matches_schema()` - *The persistence docstring must advertise the current schema version.*
- `def test_game_music_matches_rendered_theme_amplitude()` - *The in-game theme must not be gain-staged a second time.*
- `def test_stunned_sentinel_is_not_an_active_audio_source()` - *An EMP-stunned guard must not be reported as a live threat.*
- `def test_scan_summary_refreshes_during_scan()` - *The scanner banner must track scene changes during its active window.*
- `def test_crosshair_switch_flip_no_laser_damage_same_frame()` - *Raycast F on the switch must also power lasers down before damage.*
- `def test_gate_open_animation_preserves_authored_scale()` - *The opening clip must not collapse the gate's authored slab scale.*
- `def test_minimap_visible_at_480x270()` - *Small viewports still have room for the compact minimap.*
- `def test_stunned_sentinel_animation_speed_is_zero()` - *A frozen guard must not play its walking clip.*
- `def test_minimap_visible_at_640x360()` - *The stealth overlay must not silently vanish at a common low resolution.*
- `def test_objective_text_uses_singular_for_one_relic()` - *The live objective must say '1 relic', not '1 relics'.*
- `def test_minimap_marks_alarm_pad()` - *The alarm-pad hazard must be drawn on the tactical minimap.*
- `def test_objective_text_tracks_remaining_relics()` - *The HUD objective must report how many relics are actually left.*
- `def test_zero_dt_frame_does_not_replay_previous_events()` - *A zero-length tick must not re-fire sounds/particles from the last frame.*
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

**Size**: `390` lines

**Functions:**
- `def test_validate_project_passes()`
- `def test_export_project_bundle(tmp_path)`
- `def test_bot_escape_replay_log_verified()`
- `def test_tactical_frames_override_completes_camera_blend(tmp_path, monkeypatch)` - *A short tactical capture must still reach the overhead camera.*
- `def test_capture_modes_honour_frames_override(mode, tmp_path)` - *--frames must control the floor4/floor5/tactical step counts.*
- `def test_capture_all_does_not_ignore_report()` - *--mode all must not silently ignore --report.*
- `def test_demo_accepts_equals_seed_form()` - *The conventional --seed=N form must be honoured by demo.py.*
- `def test_inventory_lists_all_documented_controls()` - *The AI-compat control inventory must cover the README's controls.*
- `def test_demo_rank_delta_uses_real_initial_rank()` - *The scripted demo's rank delta must start from the sim's real rank.*
- `def test_route_evidence_rejects_invalid_floor(capsys)` - *An out-of-range --floor must be an argparse usage error, not a crash.*
- `def test_capture_all_honours_out_dir(monkeypatch, tmp_path)` - *--mode all must write to --out, not overwrite canonical evidence.*
- `def test_inventory_music_handler_is_runtime_toggle()` - *The music handler must point at the runtime toggle, not a WAV writer.*
- `def test_committed_replay_matches_pinned_hash()` - *The replay gate's pinned hash must match the committed evidence.*
- `def test_capture_all_honours_cli_overrides(monkeypatch)` - *--mode all must pass seed/size/frames through like single modes do.*
- `def test_keystone_web_api_endpoints()`
- `def test_cross_process_determinism_hash_seeds()`
- `def test_keystone_playtest_policies()`
- `def test_headless_opengl_render_and_report(tmp_path)`
- `def test_evidence_route_capture_and_diff(tmp_path)`

---

### [`tests/test_sim.py`](tests/test_sim.py)
> *Unit tests for VaultBreak 5-floor levels, stealth mechanics, gadgets, and determinism.*

**Size**: `1207` lines

**Functions:**
- `def test_all_five_floors_reachability_and_validation()`
- `def test_build_vault_level_rejects_empty_patrol_route(monkeypatch)` - *An empty patrol route must fail before the sim crashes on it.*
- `def test_full_state_hash_includes_camera_suspicion()` - *Camera suspicion drives alerts and ghost denial, so it must be hashed.*
- `def test_build_vault_level_rejects_invalid_laser_axis(monkeypatch)` - *A laser axis other than x/z silently builds the wrong beam.*
- `def test_build_vault_level_rejects_dead_camera(monkeypatch)` - *A camera with no sight range can never detect anything.*
- `def test_build_vault_level_rejects_platform_endpoint_in_wall(monkeypatch)` - *A platform embedded in a wall makes the shuttle crossing impassable.*
- `def test_build_vault_level_rejects_non_finite_camera_yaw(monkeypatch)` - *A NaN base_yaw makes a camera inert with NaN geometry.*
- `def test_build_vault_level_rejects_non_finite_laser_timing(monkeypatch)` - *NaN/Inf laser durations make a hazard vanish or lock forever.*
- `def test_build_vault_level_rejects_invalid_numeric_specs(monkeypatch)` - *NaN par time and bad platform periods must fail at build time.*
- `def test_build_vault_level_rejects_invalid_spec_fields(monkeypatch)` - *Out-of-range cameras/platforms and nonpositive timing must be rejected.*
- `def test_build_vault_level_rejects_malformed_layouts(monkeypatch)` - *Authoring typos must fail loudly instead of silently moving objectives.*
- `def test_player_grounding_wall_collision_step_up_and_jump()`
- `def test_crouch_stealth_and_moving_platform_carry()`
- `def test_emp_sphere_bounce_smoke_occlusion_and_terminal_hack()`
- `def test_sweeping_security_camera_detects_player()`
- `def test_directional_vision_cone_and_suspicion_ramp()`
- `def test_lasers_gold_abilities_and_ghost_rank()`
- `def test_heist_bot_escapes_all_five_floors(floor)`
- `def test_continuous_camera_sighting_counted_once()` - *A camera that keeps watching is one sighting, not one per cooldown.*
- `def test_stale_sighting_denies_unseen_claim_bonus()` - *A previously spotted player cannot claim silently.*
- `def test_lure_must_not_cleanse_genuine_sighting_suspicion()` - *A decoy after a real spotting must not relabel it as noise-only.*
- `def test_distinct_camera_sightings_within_cooldown_are_counted()` - *Two full acquisitions with a fade between them are two sightings.*
- `def test_decoy_investigation_does_not_forfeit_ghost()` - *A decoy lures a guard by noise; no sensor saw the player.*
- `def test_decoy_not_wasted_when_guard_cannot_reach_ping()` - *An unreachable ping must not consume the cooldown or emit cues.*
- `def test_decoy_rejected_when_no_guard_can_be_lured()` - *A wasted decoy must not consume its cooldown or emit deployment cues.*
- `def test_camera_suspicion_cancels_unseen_claim_bonus()` - *A camera tracking the player is an observation, even before guards react.*
- `def test_sentinel_alert_is_not_a_camera_sighting()` - *A guard's alert must not be attributed as a camera sighting.*
- `def test_camera_tracking_at_alert_level_denies_ghost_even_if_faded()` - *A camera tracking at 0.8 during a claim still denies the ghost award.*
- `def test_decayed_camera_sighting_still_denies_ghost_bonus()` - *A real camera spot must deny ghost even after its suspicion fades.*
- `def test_camera_sighting_denies_ghost_bonus_and_s_rank()` - *A camera seeing the player is a sighting for the ghost award too.*
- `def test_heist_bot_escapes_phantom_hard_floors(floor, seed)` - *The scripted heist solver survives the hardest tier on late floors.*
- `def test_bot_evades_close_chasing_sentinel_without_cooldowns()` - *With no defensive tool ready, the bot must run away, not into contact.*
- `def test_heist_bot_escapes_phantom_residual_cases(seed, floor)` - *Evasion suppression must not walk the bot into a nearby guard.*
- `def test_heist_bot_does_not_wedge_in_a_wall_corner()` - *Evasion must not freeze the bot against a wall while a guard hovers.*
- `def test_heist_bot_reacts_to_active_laser_underfoot()` - *A cycling beam that switches on under the bot must trigger a response.*
- `def test_par_time_and_unseen_stealth_scoring()`
- `def test_zero_dt_step_clears_stale_events()` - *Direct zero-dt steps must not leave events for the next consumer.*
- `def test_cloak_pressed_on_laser_entry_prevents_damage()` - *Cloak activated this frame protects against a laser stepped into.*
- `def test_flip_switch_in_laser_no_damage_same_frame()` - *Opening the gate powers down lasers before they can hit this frame.*
- `def test_faded_sentinel_alert_denies_unseen_claims()` - *A sentinel that saw us at alert level still denies unseen credit.*
- `def test_full_state_hash_includes_player_yaw()` - *Yaw drives movement/decoy/EMP, so it belongs in the replay proof.*
- `def test_step_ignores_non_finite_dt()` - *A malformed clock must be a no-op, not a crash or NaN leak.*
- `def test_full_state_hash_includes_gold_mask()` - *Which gold caches were collected must be part of the replay proof.*
- `def test_bot_reacts_to_camera_only_detection()` - *The solver must counter a camera sighting, not just sentinel alert.*
- `def test_full_state_hash_includes_scoring_flags()` - *Flags that drive unseen/ghost scoring must be hashed.*
- `def test_camera_relure_cooldown_not_burned_with_no_respondent()` - *A camera acquisition with all guards stunned must not burn re-lure.*
- `def test_unseen_escape_predicate_matches_claims()` - *An alerted-but-not-suspicious guard must still deny ghost/S.*
- `def test_snapshot_exports_camera_sightings_for_debrief()` - *External consumers must see the camera sighting count the HUD shows.*
- `def test_alarm_pad_no_guard_does_not_fire()` - *A pad with no respondent must not burn cooldown or claim an alarm.*
- `def test_spotted_and_hurt_run_is_not_rank_s()` - *A compromised run must not earn the stealth-top S rank via score.*
- `def test_smoke_does_not_muffle_sentinel_hearing()` - *Smoke occludes sight only; point-blank hearing must still work.*
- `def test_decoy_lures_next_sentinel_when_nearest_is_chasing()` - *A decoy must not be consumed for nothing when the nearest guard chases.*
- `def test_emp_does_not_shorten_hack_camera_disable()` - *An EMP near an already-hacked camera must not wake it early.*
- `def test_emp_stun_clears_stale_goal()` - *A stunned guard must resume patrol, not walk to the old player cell.*
- `def test_emp_stun_clears_chase_residue()` - *Stunning a chaser must reset its timer, speed and alert level.*
- `def test_full_state_hash_includes_camera_disabled_timer()` - *Public disabled flag hides very different remaining durations.*
- `def test_full_state_hash_includes_trigger_active_set()` - *An active trigger changes next-frame events, so it must be hashed.*
- `def test_full_state_hash_includes_remaining_hidden_state()` - *Alert cadence, replan cadence and aim pitch must all be hashed.*
- `def test_full_state_hash_includes_active_effects()` - *Replay proofs must cover effects that actually drive future frames.*
- `def test_full_state_hash_includes_hidden_sentinel_state()` - *Replay hashes must change when hidden sensor state diverges.*
- `def test_full_state_sections_and_replay_determinism()`

---

### [`tests/test_testbed_subsystems.py`](tests/test_testbed_subsystems.py)
> *Tests verifying all 43 Keystone subsystems in the VaultBreak v4 testbed.*

**Size**: `757` lines

**Functions:**
- `def test_testbed_report_reflective_coverage_and_determinism()`
- `def test_library_roundtrips_and_material_graph(tmp_path)`
- `def test_asset_registry_files_and_content_digests()`
- `def test_spatial_audio_attenuation_and_mixer_render()`
- `def test_soundtrack_wav_roundtrip(tmp_path)`
- `def test_profile_versioned_store_migration_and_quarantine(tmp_path)`
- `def test_readme_tree_counts_match_five_floors()` - *The tree documentation must not advertise a four-floor game.*
- `def test_ui_screenshot_hook_points_to_existing_files()` - *The UI-compat before/after hook must reference real, distinct PNGs.*
- `def test_auxiliary_manifests_agree_on_ui_metadata()` - *compat/media manifests must match the authoritative project manifest.*
- `def test_social_preview_has_no_template_placeholders()` - *The shipped social preview must not carry boilerplate or truncated copy.*
- `def test_readme_tactical_context_claim_matches_runtime()` - *The README must not claim a context switch the runtime never performs.*
- `def test_asset_manifest_has_no_template_placeholder()` - *The asset manifest must contain a real inventory, not an authoring note.*
- `def test_commercial_doc_names_shipped_license()` - *COMMERCIAL.md must name the licence actually shipped in LICENSE.*
- `def test_readme_does_not_claim_tactical_cam_context_switch()` - *The docs must not claim Tactical Cam switches an InputMap context.*
- `def test_readme_has_no_phantom_paused_input_context()` - *The docs must not advertise a nonexistent 'paused' InputMap context.*
- `def test_readme_lists_all_pause_menu_actions()` - *The documented P-menu must include every action the game exposes.*
- `def test_readme_evidence_png_count_matches_tree()` - *The documented evidence PNG count must match the shipped files.*
- `def test_committed_guardian_prefab_is_loadable(tmp_path)` - *The shipped guardian prefab must resolve its glTF asset references.*
- `def test_readme_records_current_profile_and_testbed_counts()` - *Docs must match the v5 profile schema and 43-source testbed.*
- `def test_route_evidence_help_advertises_five_floors(capsys)` - *The CLI help must not understate the supported floor range.*
- `def test_profile_records_emp_uses_from_snapshot(tmp_path)` - *The sim tracks EMP uses; the snapshot must carry them to the profile.*
- `def test_profile_ghost_escape_denies_camera_only_sighting(tmp_path)` - *Profile ghost parity must include camera sightings, like the sim.*
- `def test_profile_ghost_escape_requires_unseen_and_unhurt(tmp_path)` - *+400 means unseen-but-hurt; only +650 is a flawless ghost run.*
- `def test_profile_ghost_escape_requires_zero_hits(tmp_path)` - *Profile ghost parity with the sim's ghost bonus (unseen AND unhurt).*
- `def test_record_run_surfaces_save_failure(tmp_path)` - *A held profile lock must not report a successful but unsaved run.*
- `def test_record_run_does_not_overwrite_future_schema(tmp_path)` - *A newer-schema profile must not be destroyed by an older build.*
- `def test_profile_survives_non_finite_recent_run_fields(tmp_path)` - *A corrupt numeric field must not crash the game on the next run end.*
- `def test_profile_rejects_non_finite_recent_run_values(tmp_path)` - *A corrupt recent-run entry must not emit non-standard JSON on save.*
- `def test_profile_rejects_non_finite_best_time(tmp_path)` - *NaN/Inf best times must not silently freeze the player's record.*
- `def test_profile_floor_cap_follows_level_constant(tmp_path, monkeypatch)` - *A future floor must not be silently discarded by a hardcoded cap.*
- `def test_component_lifecycle_and_sentinel_state_machine()`
- `def test_vision_cone_meshes_match_detection_cones()` - *The drawn cones must telegraph the actual sentinel/camera detection arcs.*
- `def test_project_libraries_name_navgrid_after_level(tmp_path)` - *A non-Floor-1 level must not overwrite/mislabel the Floor 1 navgrid.*
- `def test_sentinel_machine_jumps_directly_between_patrol_and_chase()` - *Threshold jumps must not waste a frame in the intermediate alert state.*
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

**Size**: `432` lines

**Classes:**
- `class RelicBobComponent` - *Lifecycle-driven bobbing and rotation component for relic crystals.*
  - Method `.start(ctx)`
  - Method `.update(ctx)`
  - Method `.stop(ctx)`
- `class BeaconPulseComponent` - *Lifecycle-driven radial pulse component for extraction/objective rings.*
  - Method `.start(ctx)`
  - Method `.update(ctx)`
  - Method `.stop(ctx)`

**Functions:**
- `def build_sentinel_clips()` - *Return sentinel animation clips used by state machine and blend space.*
- `def build_sentinel_blend_space()` - *Create a 1D locomotion blend space driven by sentinel speed.*
- `def build_sentinel_blend_space_2d()` - *Create a 2D locomotion blend space across ``(speed, alertness)``.*
- `def build_sentinel_state_machine()` - *Create the parameter-driven state machine with 1D patrol and 2D alert blends.*
- `def build_sweeper_root_motion(level)` - *Create a looping root-motion sweeper drone for the Entry Vestibule.*
- `def build_world_animator()` - *Create the Engine-visible AnimationController for vault mechanisms.*

---

### [`vaultbreak/assets.py`](vaultbreak/assets.py)
> *Procedural OBJ/PNG/glTF assets, skinned meshes, MaterialGraph, Prefabs, and Keystone libraries.*

**Size**: `746` lines

**Functions:**
- `def _pedestal_obj_text()` - *Generate a clean octagonal stone pedestal OBJ with UVs and normals.*
- `def _guardian_gltf_text()` - *Generate a valid glTF 2.0 monument asset with embedded binary buffer.*
- `def build_skinned_banner_mesh()` - *Build a 2-bone skinned double-sided Sanctum banner MeshData.*
- `def build_archway_mesh()` - *Build a stone doorway archway using MeshBuilder.*
- `def build_gold_pile_mesh()` - *Build a stacked bullion stash using MeshBuilder.*
- `def build_relic_meshes()` - *Return distinct procedural meshes for Golden Idol, Azure Prism, Crimson Core.*
- `def build_vision_cone_mesh(radius, half_angle_rad)` - *Build a floor wedge matching the sentinel detection cone (base range).*
- `def build_camera_cone_mesh()` - *Build the narrower floor wedge that matches camera detection cones.*
- `def build_camera_mesh()` - *Build a compact security camera housing + lens barrel via MeshBuilder.*
- `def build_terminal_mesh()` - *Build a security override terminal kiosk via MeshBuilder.*
- `def build_platform_mesh()` - *Build a steel hover shuttle platform mesh via MeshBuilder.*
- `def build_hud_emblem_texture()` - *Build a deterministic 24x24 RGBA8 VaultBreak crest for ``Canvas.image``.*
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

**Size**: `170` lines

**Classes:**
- `class VaultAudio` - *Manages synth event cues and 3D spatial audio sources for sentinels.*
  - Method `.__init__()`
  - Method `.play_event(event)` - *Play one deterministic synth cue for a simulation or animation event.*
  - Method `.set_music_factories(theme, alert)` - *Inject lazy soundtrack builders (keeps audio independent of music).*
  - Method `.update_music(sim, dt)` - *Schedule the adaptive theme/alert loop when music is enabled.*
  - Method `.build_spatial_sources(sim)` - *Build 3D SoundSource entries for active sentinels and decoy pings.*
  - Method `.spatial_snapshot(sim)` - *Return Keystone spatial_report() for current listener and sources.*
  - Method `.render_spatial_preview(sim)` - *Mix attenuated 3D spatial sources into one deterministic AudioClip.*

---

### [`vaultbreak/bot.py`](vaultbreak/bot.py)
> *Deterministic headless heist solver bot across all 5 VaultBreak floors.*

**Size**: `261` lines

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

**Size**: `1611` lines

**Classes:**
- `class VaultBreakGame` - *Keystone GameModule for VaultBreak, the 5-floor 3D stealth heist testbed.*
  - Method `.__init__(*, seed, skip_intro, persist, floor, difficulty)`
  - Method `._build_particles()`
  - Method `.bind_input(mapping)` - *Bind VaultBreak gameplay and tactical-context controls within Keystone GL keys.*
  - Method `.actions()` - *Declare axes and buttons supported by VaultBreak.*
  - Method `.ui_actions()` - *Add VaultBreak actions to Keystone's built-in pause menu.*
  - Method `._current_camera_pose()`
  - Method `._start_camera_blend()`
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
  - Method `._target_camera_pose()`
  - Method `.camera_blend_state()` - *Return JSON-safe camera blend progress metadata for testbed reporting.*
  - Method `._sync_camera_and_rig()`
  - Method `._refresh_scan_overlaps()` - *Re-query the scene for the scanner banner's active window.*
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

**Functions:**
- `def _clone_gltf_node(src)` - *Copy a glTF subtree so cached template nodes never get reparented out.*

---

### [`vaultbreak/level.py`](vaultbreak/level.py)
> *Multi-floor VaultBreak dungeon floorplans, TileMaps, lasers, cameras, platforms, and NavGrids.*

**Size**: `789` lines

**Classes:**
- `class DifficultySpec` - *Gameplay tuning parameters for one VaultBreak difficulty tier.*
- `class LaserBarrier` - *A cycling security laser tripwire across one grid cell.*
- `class SecurityCameraSpec` - *Wall-mounted sweeping vault security camera definition.*
- `class MovingPlatformSpec` - *Shuttle hover platform carrying the player across open vault halls.*
- `class FloorPalette` - *Atmosphere palette, fog, exposure, and accent mood for one vault floor.*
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
- `def build_vault_level(floor)` - *Parse floor ``1..5`` into a validated ``VaultLevel``.*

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
> *Versioned atomic profile persistence (v5) using Keystone VersionedStore.*

**Size**: `232` lines

**Functions:**
- `def _default_profile()`
- `def _migrate_v1_to_v2(data)`
- `def _migrate_v2_to_v3(data)`
- `def _migrate_v3_to_v4(data)`
- `def _migrate_v4_to_v5(data)`
- `def _validate_profile(data)`
- `def make_store(path)` - *Return a configured VersionedStore for VaultBreak player records.*
- `def load_profile(path)` - *Load the persisted profile, recovering via migration/backup/quarantine.*
- `def record_run(summary, path)` - *Update the profile with one finished heist summary and save atomically.*

---

### [`vaultbreak/sim.py`](vaultbreak/sim.py)
> *Deterministic multi-floor stealth simulation for VaultBreak.*

**Size**: `1183` lines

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
  - Property `.camera_suspicion` - *Peak suspicion across cameras only (sentinels use alert_level).*
  - Property `.witness_alert` - *Peak sentinel alertness excluding noise-only investigation lures.*
  - Property `.witness_suspicion` - *Peak suspicion from sensors that actually observed the player.*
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
  - Method `._claim_is_unseen()` - *A claim is unseen only if no sensor is tracking or has tracked us.*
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
> *Unified 43-source JSON-safe Keystone subsystem testbed report for VaultBreak.*

**Size**: `366` lines

**Functions:**
- `def _sprite_count(scene)`
- `def _skinning_report(scene)`
- `def _gltf_report()`
- `def _agents_report(game, sim)`
- `def build_testbed_report(game)` - *Return one JSON-safe aggregate report covering every wired Keystone system.*

---

### [`vaultbreak/ui.py`](vaultbreak/ui.py)
> *Presentation-only VaultBreak HUD, minimap, suspicion meter, tactical feed, and debrief.*

**Size**: `516` lines

**Functions:**
- `def _stealth_label(sim)`
- `def _objective_text(sim)`
- `def _draw_minimap(canvas, state, sim)`
- `def draw_vault_hud(canvas, state, sim, crosshair_label, *, intro_active, show_minimap, scan_summary, tactical_cam_active, emblem_texture)` - *Draw VaultBreak's status card, suspicion meter, emblem crest, and debrief.*

---
