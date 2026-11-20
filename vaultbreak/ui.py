"""Presentation-only VaultBreak HUD, minimap, suspicion meter, tactical feed, and debrief."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from keystone.ui import Canvas, HudState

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
    if sim.alert_level >= 1.5:
        return "SPOTTED!", ACCENT_RED
    if sim.alert_level >= 0.5:
        return "ALERT", ACCENT_AMBER
    return "HIDDEN", ACCENT_GREEN


def _objective_text(sim: VaultSim) -> str:
    if sim.outcome == "escaped":
        return f"Escaped F{sim.floor} (Rank {sim.rank}). Press (R) for next run or (4) next floor."
    if sim.outcome == "captured":
        return "Captured by sentinels. Press (R) to retry."
    if sim.relics_collected < len(sim.relics):
        if not sim.gate_open:
            return "Grab 3 relics. Flip switch (F) for Sanctum. Hack terminal (F) to breach."
        return f"Sanctum open! Claim remaining relics ({sim.relics_collected}/3)."
    return "All relics secured! Return to Extraction Pad."


def _draw_minimap(canvas: Canvas, state: HudState, sim: VaultSim) -> None:
    cell = 6 if state.width >= 620 else 4
    map_w = sim.level.width * cell
    map_h = sim.level.height * cell
    pad = 8
    margin = 12 if state.width >= 620 else 6
    x0 = margin
    y0 = state.height - (64 if state.width >= 620 else 28) - (map_h + pad * 2)
    if y0 < 230:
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
        ccolor = TEXT_DIM if cam.disabled_timer > 0.0 else ACCENT_MAGENTA
        if cam.disabled_timer <= 0.0:
            canvas.line(
                cx,
                cy,
                cx + math.sin(cam.yaw) * (cell * 1.5),
                cy - math.cos(cam.yaw) * (cell * 1.5),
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
        scolor = ACCENT_CYAN if sentinel.stun_timer > 0.0 else (ACCENT_RED if sentinel.state == "chase" else ACCENT_AMBER)
        fx = sx + math.sin(sentinel.yaw) * (cell * 1.4)
        fz = sy - math.cos(sentinel.yaw) * (cell * 1.4)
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
) -> None:
    """Draw VaultBreak's status card, suspicion meter, scan/tactical banner, and minimap."""
    scale = 2 if state.width >= 620 and state.height >= 360 else 1
    margin = 12 if scale == 2 else 6
    line = 9 * scale

    # Left status panel sized cleanly between Keystone's top-left header and minimap.
    status_y = margin + line * 3 + 12 * scale
    box_w = 212 * scale
    box_h = line * 6 + 10 * scale
    canvas.rect(margin, status_y, box_w, box_h, PANEL_BG)
    canvas.frame(margin, status_y, box_w, box_h, PANEL_BORDER, thickness=1)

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
        f"F{sim.floor} {sim.level.floor_name.upper()} - {sim.difficulty.upper()} ({stance})",
        ACCENT_CYAN,
        1,
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line,
        f"RELICS {sim.relics_collected}/3  GOLD {sim.gold_collected}/{len(sim.gold)}  HP {sim.integrity}/{sim.max_integrity}  TERM {term_flag}",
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
    # Suspicion bar on right side of status box line 2.
    bar_w = 54 * scale
    bar_x = margin + box_w - bar_w - 6 * scale
    bar_y = status_y + 5 * scale + line * 2
    bar_h = max(4, 5 * scale)
    canvas.frame(bar_x, bar_y, bar_w, bar_h, PANEL_BORDER, thickness=1)
    fill_ratio = min(1.0, max(0.0, sim.max_suspicion / 1.5))
    if fill_ratio > 0.0:
        fill_color = ACCENT_RED if sim.max_suspicion >= 1.5 else ACCENT_AMBER
        canvas.rect(bar_x + 1, bar_y + 1, max(1, (bar_w - 2) * fill_ratio), bar_h - 2, fill_color)

    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line * 3,
        gate_text,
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
    canvas.rect(obj_x, obj_y, obj_w, obj_h, PANEL_BG)
    canvas.frame(obj_x, obj_y, obj_w, obj_h, PANEL_BORDER, thickness=1)
    canvas.text(obj_x + 6 * scale, obj_y + 4 * scale, f"SCORE {sim.score}", ACCENT_GOLD, scale)
    canvas.text_right(
        obj_x + obj_w - 6 * scale,
        obj_y + 4 * scale,
        f"{sim.time:.1f}S",
        TEXT_MAIN,
        scale,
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
            canvas.rect(sx, sy, sw, line + 6 * scale, PANEL_BG)
            canvas.frame(sx, sy, sw, line + 6 * scale, banner_color, thickness=1)
            canvas.text_center(state.width // 2, sy + 4 * scale, banner_text, banner_color, 1)

    if intro_active:
        banner_w = min(state.width - 40, 175 * scale)
        bx = (state.width - banner_w) // 2
        by = status_y + box_h + 10
        canvas.rect(bx, by, banner_w, line * 2 + 8 * scale, PANEL_BG)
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
        modal_h = line * 5 + 16 * scale
        mx = (state.width - modal_w) // 2
        my = max(margin, cy - modal_h // 2 + 12)
        accent = ACCENT_GREEN if sim.outcome == "escaped" else ACCENT_RED
        title = (
            f"VAULT ESCAPED! RANK {sim.rank}"
            if sim.outcome == "escaped"
            else "CAPTURED!"
        )
        canvas.rect(mx, my, modal_w, modal_h, (0.03, 0.04, 0.08, 0.9))
        canvas.frame(mx, my, modal_w, modal_h, accent, thickness=2)
        canvas.text_center(state.width // 2, my + 6 * scale, title, accent, scale)
        canvas.text_center(
            state.width // 2,
            my + 6 * scale + line,
            f"SCORE {sim.score}  RELICS {sim.relics_collected}/3  GOLD {sim.gold_collected}",
            TEXT_MAIN,
            1,
        )
        canvas.text_center(
            state.width // 2,
            my + 6 * scale + line * 2,
            f"TIME {sim.time:.1f}S  GHOST BONUS +{sim.ghost_bonus}",
            ACCENT_GOLD,
            1,
        )
        canvas.text_center(
            state.width // 2,
            my + 6 * scale + line * 3,
            f"SPOTTED {sim.times_spotted}X  HITS {sim.hits_taken}",
            TEXT_DIM,
            1,
        )
        canvas.text_center(
            state.width // 2,
            my + 6 * scale + line * 4,
            "PRESS (R) TO RESTART OR (4) NEXT FLOOR",
            ACCENT_CYAN,
            1,
        )
