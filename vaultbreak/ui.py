"""Presentation-only VaultBreak HUD, minimap, suspicion meter, tactical feed, and debrief."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from keystone.texture import TextureData
from keystone.ui import Canvas, HudState
from keystone.ui.widgets import badge, label_row, panel, progress_bar, table

if TYPE_CHECKING:
    from vaultbreak.sim import VaultSim

PANEL_BG = (0.04, 0.06, 0.10, 0.78)
PANEL_BORDER = (0.28, 0.45, 0.65, 0.9)
TEXT_MAIN = (0.93, 0.95, 0.98, 1.0)
TEXT_DIM = (0.68, 0.76, 0.86, 1.0)
ACCENT_GOLD = (0.98, 0.82, 0.28, 1.0)
ACCENT_CYAN = (0.30, 0.88, 0.96, 1.0)
ACCENT_VIOLET = (0.76, 0.44, 0.98, 1.0)
ACCENT_AMBER = (0.98, 0.65, 0.18, 1.0)
ACCENT_RED = (0.96, 0.30, 0.28, 1.0)
ACCENT_GREEN = (0.34, 0.90, 0.52, 1.0)
ACCENT_MAGENTA = (0.95, 0.38, 0.78, 1.0)


def _stealth_label(sim: VaultSim) -> tuple[str, tuple[float, float, float, float]]:
    if sim.cloak_timer > 0.0:
        return f"CLOAKED {sim.cloak_timer:.1f}S", ACCENT_VIOLET
    # Cameras are sensors too: full camera suspicion is as much a sighting as
    # a sentinel chase, so do not headline "HIDDEN" while one is tracking us.
    tracked = sim.camera_tracked or sim.sentinel_tracked
    if sim.alert_level >= 1.5 or sim.camera_suspicion >= 1.0:
        return "SPOTTED!", ACCENT_RED
    if sim.alert_level >= 0.5 or sim.camera_suspicion >= 0.5 or tracked:
        return "ALERT", ACCENT_AMBER
    return "HIDDEN", ACCENT_GREEN


def _objective_text(sim: VaultSim) -> str:
    if sim.outcome == "escaped":
        return f"Escaped F{sim.floor} (Rank {sim.rank}). Press (R) for next run or (4) next floor."
    if sim.outcome == "captured":
        # Damage can come from sentinels or cycling lasers, so don't name a
        # culprit the game does not actually track.
        return "Captured. Press (R) to retry."
    if sim.relics_collected < len(sim.relics):
        remaining = len(sim.relics) - sim.relics_collected
        if not sim.gate_open:
            noun = "relic" if remaining == 1 else "relics"
            hint = f"Grab {remaining} {noun}. Flip switch (F) for Sanctum."
            if not sim.terminal_hacked:
                hint += " Hack terminal (F) to breach."
            return hint
        return (
            f"Sanctum open! Claim remaining relics "
            f"({sim.relics_collected}/{len(sim.relics)})."
        )
    return "All relics secured! Return to Extraction Pad."


def _draw_minimap(canvas: Canvas, state: HudState, sim: VaultSim) -> None:
    # A wide but short canvas (e.g. 640x360) cannot fit the 6px map below the
    # status panel; fall back to the compact cells instead of hiding the map.
    cell = 6 if state.width >= 620 and state.height >= 480 else 4
    map_w = sim.level.width * cell
    map_h = sim.level.height * cell
    pad = 8
    margin = 12 if state.width >= 620 else 6
    x0 = margin
    y0 = state.height - (64 if state.width >= 620 else 28) - (map_h + pad * 2)
    # The 230px clearance belongs to the scale-2 layout; at compact cells
    # the status panel ends much higher, so use its actual clearance.
    if y0 < (230 if cell == 6 else 112):
        return

    canvas.rect(x0, y0, map_w + pad * 2, map_h + pad * 2, PANEL_BG)
    canvas.frame(x0, y0, map_w + pad * 2, map_h + pad * 2, PANEL_BORDER, thickness=1)

    ox = x0 + pad
    oy = y0 + pad
    for gy, row in enumerate(sim.level.layout):
        for gx, ch in enumerate(row):
            px = ox + gx * cell
            py = oy + gy * cell
            if (gx, gy) == sim.level.secret_wall_cell and sim.level.secret_opened:
                canvas.rect(px + 1, py + 1, max(2, cell - 2), max(2, cell - 2), (0.20, 0.72, 0.44, 0.85))
            elif ch == "#":
                canvas.rect(px, py, cell, cell, (0.34, 0.40, 0.50, 0.95))
            elif ch == "G" and not sim.gate_open:
                canvas.rect(px, py, cell, cell, ACCENT_RED)
            elif ch == "E":
                canvas.rect(px, py, cell, cell, ACCENT_CYAN)
            elif ch == "A":
                # The alarm pad summons a guard; telegraph it on the overlay.
                canvas.rect(px + 1, py + 1, max(2, cell - 2), max(2, cell - 2), ACCENT_AMBER)
            elif ch == "S":
                color = ACCENT_GREEN if sim.gate_open else ACCENT_AMBER
                canvas.rect(px, py, cell, cell, color)

    tcell = sim.level.terminal_cell
    tcolor = ACCENT_GREEN if sim.terminal_hacked else ACCENT_CYAN
    canvas.rect(ox + tcell[0] * cell + 1, oy + tcell[1] * cell + 1, max(2, cell - 2), max(2, cell - 2), tcolor)

    plat_x = ox + (sim.platform_position.x / sim.level.tile_size) * cell
    plat_y = oy + (sim.platform_position.z / sim.level.tile_size) * cell
    canvas.rect(plat_x - 3, plat_y - 3, 6, 6, (0.45, 0.78, 1.0, 0.95))

    for idx, gcell in enumerate(sim.level.gold_cells):
        if not sim.gold[idx]:
            canvas.rect(
                ox + gcell[0] * cell + 2,
                oy + gcell[1] * cell + 2,
                max(2, cell - 4),
                max(2, cell - 4),
                (1.0, 0.90, 0.45, 0.9),
            )

    laser_states = sim.active_lasers()
    for idx, laser in enumerate(sim.level.lasers):
        lcolor = ACCENT_RED if laser_states[idx] else (0.35, 0.20, 0.25, 0.65)
        lx = ox + laser.cell[0] * cell
        ly = oy + laser.cell[1] * cell
        if laser.axis == "x":
            canvas.line(lx, ly + cell // 2, lx + cell, ly + cell // 2, lcolor, thickness=1)
        else:
            canvas.line(lx + cell // 2, ly, lx + cell // 2, ly + cell, lcolor, thickness=1)

    for idx, rcell in enumerate(sim.level.relic_cells):
        if not sim.relics[idx]:
            canvas.rect(
                ox + rcell[0] * cell + 1,
                oy + rcell[1] * cell + 1,
                max(2, cell - 2),
                max(2, cell - 2),
                ACCENT_GOLD,
            )

    for cam in sim.cameras:
        cpos = sim.camera_world_position(cam)
        cx = ox + (cpos.x / sim.level.tile_size) * cell
        cy = oy + (cpos.z / sim.level.tile_size) * cell
        # Match the 3-D cone/HUD: a camera that fully acquired the player is
        # red, a partially tracking one amber, otherwise neutral magenta.
        if cam.disabled_timer > 0.0:
            ccolor = TEXT_DIM
        elif cam.suspicion >= 1.0:
            ccolor = ACCENT_RED
        elif cam.suspicion >= 0.5:
            ccolor = ACCENT_AMBER
        else:
            ccolor = ACCENT_MAGENTA
        if cam.disabled_timer <= 0.0:
            # Scale the indicator with the camera's real sight range so the
            # minimap agrees with the 3-D detection cone.
            reach = (
                cam.spec.sight_range / sim.level.tile_size
            ) * cell
            canvas.line(
                cx,
                cy,
                cx + math.sin(cam.yaw) * reach,
                cy - math.cos(cam.yaw) * reach,
                ccolor,
                thickness=1,
            )
        canvas.rect(cx - 1, cy - 1, 3, 3, ccolor)

    if sim.smoke_cloud is not None:
        smx = ox + (sim.smoke_cloud.center.x / sim.level.tile_size) * cell
        smy = oy + (sim.smoke_cloud.center.z / sim.level.tile_size) * cell
        sr = max(6, (sim.smoke_cloud.radius / sim.level.tile_size) * cell)
        canvas.frame(max(ox, smx - sr), max(oy, smy - sr), sr * 2, sr * 2, ACCENT_CYAN, thickness=1)

    for sentinel in sim.sentinels:
        sx = ox + (sentinel.position.x / sim.level.tile_size) * cell
        sy = oy + (sentinel.position.z / sim.level.tile_size) * cell
        # Match the 3-D cone/audio: only a full chase is red; a searching
        # guard (alertness decayed below 1.5) is amber.
        scolor = (
            ACCENT_CYAN
            if sentinel.stun_timer > 0.0
            else (
                ACCENT_RED
                if sentinel.alertness >= 1.5
                else ACCENT_AMBER
                if sentinel.alertness >= 0.5
                else ACCENT_GOLD
            )
        )
        # Match the drawn direction tick to the tier's full detection range,
        # including sprint, as the 3-D sentinel cone already does.
        reach = (
            max(
                sim.difficulty_spec.sight_range,
                sim.difficulty_spec.sprint_sight_range,
            )
            / sim.level.tile_size
        ) * cell
        # A stunned guard's 3-D cone is hidden and it senses nothing, so do
        # not draw a detection-reach tick for it.
        if sentinel.stun_timer <= 0.0:
            fx = sx + math.sin(sentinel.yaw) * reach
            fz = sy - math.cos(sentinel.yaw) * reach
            canvas.line(sx, sy, fx, fz, scolor, thickness=1)
        canvas.rect(sx - 2, sy - 2, 4, 4, scolor)

    px = ox + (sim.player.position.x / sim.level.tile_size) * cell
    py = oy + (sim.player.position.z / sim.level.tile_size) * cell
    pcolor = ACCENT_VIOLET if sim.cloak_timer > 0.0 else ACCENT_GREEN
    canvas.line(
        px,
        py,
        px + math.sin(sim.player_yaw) * (cell * 1.3),
        py - math.cos(sim.player_yaw) * (cell * 1.3),
        pcolor,
        thickness=1,
    )
    canvas.rect(px - 2, py - 2, 5, 5, pcolor)

    if sim.scan_timer > 0.0:
        canvas.frame(
            max(ox, px - 14),
            max(oy, py - 14),
            min(28, map_w),
            min(28, map_h),
            ACCENT_CYAN,
            thickness=1,
        )


def draw_vault_hud(
    canvas: Canvas,
    state: HudState,
    sim: VaultSim,
    crosshair_label: str | None = None,
    *,
    intro_active: bool = False,
    show_minimap: bool = True,
    scan_summary: str | None = None,
    tactical_cam_active: bool = False,
    emblem_texture: TextureData | None = None,
) -> None:
    """Draw VaultBreak's status card, suspicion meter, emblem crest, and debrief."""
    scale = 2 if state.width >= 620 and state.height >= 360 else 1
    margin = 12 if scale == 2 else 6
    line = 9 * scale

    # Left status panel sized cleanly between Keystone's top-left header and minimap.
    status_y = margin + line * 3 + 12 * scale
    box_w = 212 * scale
    box_h = line * 6 + 10 * scale
    panel(canvas, margin, status_y, box_w, box_h, PANEL_BG)
    canvas.frame(margin, status_y, box_w, box_h, PANEL_BORDER, thickness=1)

    emblem_sz = 12 * scale
    if emblem_texture is not None:
        canvas.image(
            margin + box_w - emblem_sz - 6 * scale,
            status_y + 4 * scale,
            emblem_sz,
            emblem_sz,
            emblem_texture,
        )
    header_max_w = box_w - (emblem_sz + 16 * scale if emblem_texture is not None else 12 * scale)

    stealth_text, stealth_color = _stealth_label(sim)
    stance = "CROUCH" if sim.crouching else "STAND"
    term_flag = "BREACHED" if sim.terminal_hacked else "LOCKED"
    gate_text = "GATE OPEN - LASERS OFF" if sim.gate_open else "GATE LOCKED"
    decoy_text = "DECOY (1)" if sim.decoy_cooldown <= 0.0 else f"DECOY {sim.decoy_cooldown:.1f}S"
    scan_text = "SCAN (2)" if sim.scan_cooldown <= 0.0 else f"SCAN {sim.scan_cooldown:.1f}S"
    cloak_text = (
        f"CLOAK {sim.cloak_timer:.1f}S"
        if sim.cloak_timer > 0.0
        else ("CLOAK (3)" if sim.cloak_cooldown <= 0.0 else f"CLOAK {sim.cloak_cooldown:.1f}S")
    )
    emp_text = "EMP (5)" if sim.emp_cooldown <= 0.0 else f"EMP {sim.emp_cooldown:.1f}S"

    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale,
        canvas.fit_text(
            f"F{sim.floor} {sim.level.floor_name.upper()} - {sim.difficulty.upper()} ({stance})",
            header_max_w,
            1,
        ),
        ACCENT_CYAN,
        1,
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line,
        canvas.fit_text(
            f"RELICS {sim.relics_collected}/{len(sim.relics)}  GOLD {sim.gold_collected}/{len(sim.gold)}  HP {sim.integrity}/{sim.max_integrity}  TERM {term_flag}",
            header_max_w,
            1,
        ),
        ACCENT_GOLD,
        1,
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line * 2,
        f"STEALTH {stealth_text}",
        stealth_color,
        scale,
    )
    # Suspicion progress bar below the emblem crest.
    bar_w = 54 * scale
    bar_x = margin + box_w - bar_w - 6 * scale
    bar_y = status_y + 5 * scale + line * 2
    bar_h = max(4, 5 * scale)
    # A camera acquisition (suspicion 1.0) is as much a spotting as a sentinel
    # chase (1.5), so normalise both to a full red bar.
    tracked = sim.camera_tracked or sim.sentinel_tracked
    fill_ratio = min(
        1.0,
        max(
            0.0,
            max(sim.alert_level / 1.5, sim.camera_suspicion),
            # Keep a visible floor while the stealth label stays latched ALERT.
            0.5 if tracked else 0.0,
        ),
    )
    fill_color = (
        ACCENT_RED
        if sim.alert_level >= 1.5 or sim.camera_suspicion >= 1.0
        else ACCENT_AMBER
    )
    progress_bar(
        canvas,
        bar_x,
        bar_y,
        bar_w,
        bar_h,
        fill_ratio,
        scale=scale,
        fill_color=fill_color,
        track_color=(0.08, 0.10, 0.16, 0.9),
    )
    canvas.frame(bar_x, bar_y, bar_w, bar_h, PANEL_BORDER, thickness=1)

    badge_label = (
        "TAC CAM"
        if tactical_cam_active
        else (
            "CLOAK"
            if sim.cloak_timer > 0.0
            else ("CROUCH" if sim.crouching else "STAND")
        )
    )
    badge_color = (
        ACCENT_MAGENTA
        if tactical_cam_active
        else (
            ACCENT_VIOLET
            if sim.cloak_timer > 0.0
            else (ACCENT_CYAN if sim.crouching else ACCENT_GREEN)
        )
    )
    badge_w = canvas.text_width(badge_label, 1) + 4
    badge_x = margin + box_w - 6 * scale - badge_w
    badge(canvas, badge_x, status_y + 4 * scale + line * 3, badge_label, scale=1, color=badge_color)

    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line * 3,
        canvas.fit_text(gate_text, box_w - badge_w - 18 * scale, scale),
        ACCENT_GREEN if sim.gate_open else ACCENT_AMBER,
        scale,
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line * 4,
        f"{decoy_text}   {scan_text}   {cloak_text}",
        ACCENT_CYAN if sim.decoy_cooldown <= 0.0 or sim.scan_cooldown <= 0.0 else TEXT_DIM,
        1,
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line * 5,
        f"{emp_text}   CROUCH (Q)   CAM (6)   FLOOR (4)",
        ACCENT_MAGENTA if tactical_cam_active else (ACCENT_VIOLET if sim.cloak_timer > 0.0 else TEXT_DIM),
        1,
    )

    # Bottom-right objective and score box, sized to clear bottom-left help bar.
    obj_w = min(200 * scale, max(160, state.width // 2 - margin - 32))
    obj_x = state.width - margin - obj_w
    obj_h = line * 4 + 10 * scale
    obj_y = state.height - margin - obj_h
    panel(canvas, obj_x, obj_y, obj_w, obj_h, PANEL_BG)
    canvas.frame(obj_x, obj_y, obj_w, obj_h, PANEL_BORDER, thickness=1)
    label_row(
        canvas,
        obj_x + 6 * scale,
        obj_y + 4 * scale,
        obj_w - 12 * scale,
        f"SCORE {sim.score}",
        f"{sim.time:.1f}S / PAR {int(sim.level.par_time)}S",
        scale=scale,
        label_color=ACCENT_GOLD,
        value_color=TEXT_MAIN,
    )
    canvas.paragraph(
        obj_x + 6 * scale,
        obj_y + 4 * scale + line,
        obj_w - 12 * scale,
        _objective_text(sim),
        TEXT_DIM,
        scale=1,
    )

    # Center crosshair + raycast interaction prompt (hidden during overhead tactical feed).
    cx = state.width // 2
    cy = state.height // 2
    if not tactical_cam_active:
        arm = 6 * scale
        cross_color = ACCENT_GOLD if crosshair_label else (0.85, 0.92, 1.0, 0.85)
        canvas.line(cx - arm, cy, cx - 2, cy, cross_color, thickness=1)
        canvas.line(cx + 2, cy, cx + arm, cy, cross_color, thickness=1)
        canvas.line(cx, cy - arm, cx, cy - 2, cross_color, thickness=1)
        canvas.line(cx, cy + 2, cx, cy + arm, cross_color, thickness=1)
        if crosshair_label:
            canvas.text_center(cx, cy + 12 * scale, crosshair_label, ACCENT_GOLD, scale)

    if show_minimap:
        _draw_minimap(canvas, state, sim)

    if not intro_active:
        banner_text: str | None = None
        banner_color = ACCENT_CYAN
        if tactical_cam_active and scan_summary and sim.scan_timer > 0.0:
            banner_text = f"TACTICAL CAM (6) - {scan_summary}"
            banner_color = ACCENT_MAGENTA
        elif tactical_cam_active:
            banner_text = "TACTICAL OVERHEAD CAM (6) - PRESS (6) FOR FIRST-PERSON"
            banner_color = ACCENT_MAGENTA
        elif scan_summary and sim.scan_timer > 0.0:
            banner_text = scan_summary
        if banner_text:
            sw = min(state.width - 40, 210 * scale)
            sx = (state.width - sw) // 2
            sy = status_y + box_h + 6
            panel(canvas, sx, sy, sw, line + 6 * scale, PANEL_BG)
            canvas.frame(sx, sy, sw, line + 6 * scale, banner_color, thickness=1)
            canvas.text_center(state.width // 2, sy + 4 * scale, banner_text, banner_color, 1)

    if intro_active:
        banner_w = min(state.width - 40, 175 * scale)
        bx = (state.width - banner_w) // 2
        by = status_y + box_h + 10
        panel(canvas, bx, by, banner_w, line * 2 + 8 * scale, PANEL_BG)
        canvas.frame(bx, by, banner_w, line * 2 + 8 * scale, ACCENT_GOLD, thickness=1)
        canvas.text_center(state.width // 2, by + 4 * scale, "VAULTBREAK", ACCENT_GOLD, scale)
        canvas.text_center(
            state.width // 2,
            by + 4 * scale + line,
            "PRESS (J) OR (SPACE) TO INFILTRATE",
            TEXT_MAIN,
            1,
        )

    if sim.outcome in ("escaped", "captured"):
        modal_w = min(state.width - 40, 235 * scale)
        modal_h = line * 6 + 22 * scale
        mx = (state.width - modal_w) // 2
        min_my = status_y + box_h + 10 if scale >= 2 else margin
        my = max(min_my, min(state.height - margin - modal_h, cy - modal_h // 2 + 24))
        accent = ACCENT_GREEN if sim.outcome == "escaped" else ACCENT_RED
        title = (
            f"VAULT ESCAPED! RANK {sim.rank}"
            if sim.outcome == "escaped"
            else "CAPTURED!"
        )
        panel(canvas, mx, my, modal_w, modal_h, (0.03, 0.04, 0.08, 0.9))
        canvas.frame(mx, my, modal_w, modal_h, accent, thickness=2)
        canvas.text_center(state.width // 2, my + 6 * scale, title, accent, scale)
        debrief_rows = (
            ("SCORE", str(sim.score)),
            (
                "RELICS / GOLD",
                f"{sim.relics_collected}/{len(sim.relics)}  GOLD {sim.gold_collected}",
            ),
            ("TIME / PAR", f"{sim.time:.1f}S / PAR {int(sim.level.par_time)}S"),
            ("STEALTH BONUS", f"GHOST +{sim.ghost_bonus}  PAR +{sim.par_bonus}"),
        )
        table_h = table(
            canvas,
            mx + 14 * scale,
            my + 8 * scale + line,
            modal_w - 28 * scale,
            debrief_rows,
            scale=1,
            gap=5 if scale == 2 else 2,
            label_color=TEXT_DIM,
            value_color=ACCENT_GOLD,
        )
        footer_y = my + 8 * scale + line + table_h + (8 if scale == 2 else 4)
        canvas.text_center(
            state.width // 2,
            footer_y,
            f"SPOTTED {sim.times_spotted + sim.camera_sightings}X  "
            f"HITS {sim.hits_taken}  UNSEEN {sim.unseen_claims}",
            TEXT_MAIN,
            1,
        )
        canvas.text_center(
            state.width // 2,
            footer_y + (line if scale == 2 else 10),
            "PRESS (R) TO RESTART OR (4) NEXT FLOOR",
            ACCENT_CYAN,
            1,
        )
