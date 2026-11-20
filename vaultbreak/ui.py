"""Presentation-only VaultBreak HUD, minimap, crosshair, and outcome overlays."""

from __future__ import annotations

from typing import TYPE_CHECKING

from keystone.ui import Canvas, HudState

from vaultbreak.level import VAULT_LAYOUT

if TYPE_CHECKING:
    from vaultbreak.sim import VaultSim

PANEL_BG = (0.04, 0.06, 0.10, 0.78)
PANEL_BORDER = (0.28, 0.45, 0.65, 0.9)
TEXT_MAIN = (0.93, 0.95, 0.98, 1.0)
TEXT_DIM = (0.68, 0.76, 0.86, 1.0)
ACCENT_GOLD = (0.98, 0.82, 0.28, 1.0)
ACCENT_CYAN = (0.30, 0.88, 0.96, 1.0)
ACCENT_AMBER = (0.98, 0.65, 0.18, 1.0)
ACCENT_RED = (0.96, 0.30, 0.28, 1.0)
ACCENT_GREEN = (0.34, 0.90, 0.52, 1.0)


def _stealth_label(sim: VaultSim) -> tuple[str, tuple[float, float, float, float]]:
    if sim.alert_level >= 1.5:
        return "SPOTTED!", ACCENT_RED
    if sim.alert_level >= 0.5:
        return "ALERT", ACCENT_AMBER
    return "HIDDEN", ACCENT_GREEN


def _objective_text(sim: VaultSim) -> str:
    if sim.outcome == "escaped":
        return "Escape complete. Press R to run another heist."
    if sim.outcome == "captured":
        return "Captured by sentinels. Press R to retry."
    if sim.relics_collected < len(sim.relics):
        if not sim.gate_open:
            return "Claim 3 relics. Flip east switch (F) to open Sanctum Gate."
        return f"Sanctum Gate open! Collect remaining relics ({sim.relics_collected}/3)."
    return "All relics secured! Return to Extraction Pad (southwest)."


def _draw_minimap(canvas: Canvas, state: HudState, sim: VaultSim) -> None:
    cell = 6 if state.width >= 620 else 4
    map_w = sim.level.width * cell
    map_h = sim.level.height * cell
    pad = 8
    margin = 12 if state.width >= 620 else 6
    x0 = margin
    y0 = state.height - (64 if state.width >= 620 else 28) - (map_h + pad * 2)
    if y0 < 170:
        return

    canvas.rect(x0, y0, map_w + pad * 2, map_h + pad * 2, PANEL_BG)
    canvas.frame(x0, y0, map_w + pad * 2, map_h + pad * 2, PANEL_BORDER, thickness=1)

    ox = x0 + pad
    oy = y0 + pad
    for gy, row in enumerate(VAULT_LAYOUT):
        for gx, ch in enumerate(row):
            px = ox + gx * cell
            py = oy + gy * cell
            if ch == "#":
                canvas.rect(px, py, cell, cell, (0.34, 0.40, 0.50, 0.95))
            elif ch == "G" and not sim.gate_open:
                canvas.rect(px, py, cell, cell, ACCENT_RED)
            elif ch == "E":
                canvas.rect(px, py, cell, cell, ACCENT_CYAN)
            elif ch == "S":
                color = ACCENT_GREEN if sim.gate_open else ACCENT_AMBER
                canvas.rect(px, py, cell, cell, color)

    for idx, rcell in enumerate(sim.level.relic_cells):
        if not sim.relics[idx]:
            canvas.rect(
                ox + rcell[0] * cell + 1,
                oy + rcell[1] * cell + 1,
                max(2, cell - 2),
                max(2, cell - 2),
                ACCENT_GOLD,
            )

    for sentinel in sim.sentinels:
        sx = ox + (sentinel.position.x / sim.level.tile_size) * cell
        sy = oy + (sentinel.position.z / sim.level.tile_size) * cell
        scolor = ACCENT_RED if sentinel.state == "chase" else ACCENT_AMBER
        canvas.rect(sx - 2, sy - 2, 4, 4, scolor)

    px = ox + (sim.player.position.x / sim.level.tile_size) * cell
    py = oy + (sim.player.position.z / sim.level.tile_size) * cell
    canvas.rect(px - 2, py - 2, 5, 5, ACCENT_GREEN)


def draw_vault_hud(
    canvas: Canvas,
    state: HudState,
    sim: VaultSim,
    crosshair_label: str | None = None,
    *,
    intro_active: bool = False,
    show_minimap: bool = True,
) -> None:
    """Draw VaultBreak's status card, crosshair, objective panel, and minimap."""
    scale = 2 if state.width >= 620 and state.height >= 360 else 1
    margin = 12 if scale == 2 else 6
    line = 9 * scale

    # Left status panel placed cleanly below Keystone's top-left header.
    status_y = margin + line * 3 + 12 * scale
    box_w = 180 * scale
    box_h = line * 4 + 8 * scale
    canvas.rect(margin, status_y, box_w, box_h, PANEL_BG)
    canvas.frame(margin, status_y, box_w, box_h, PANEL_BORDER, thickness=1)

    stealth_text, stealth_color = _stealth_label(sim)
    gate_text = "GATE OPEN" if sim.gate_open else "GATE LOCKED"
    decoy_text = (
        "DECOY (1) READY"
        if sim.decoy_cooldown <= 0.0
        else f"DECOY {sim.decoy_cooldown:.1f}S"
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale,
        f"RELICS {sim.relics_collected}/3  HP {sim.integrity}/{sim.max_integrity}",
        ACCENT_GOLD,
        scale,
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line,
        f"STEALTH {stealth_text}",
        stealth_color,
        scale,
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line * 2,
        gate_text,
        ACCENT_GREEN if sim.gate_open else ACCENT_AMBER,
        scale,
    )
    canvas.text(
        margin + 6 * scale,
        status_y + 4 * scale + line * 3,
        decoy_text,
        ACCENT_CYAN if sim.decoy_cooldown <= 0.0 else TEXT_DIM,
        scale,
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

    # Center crosshair + raycast interaction prompt.
    cx = state.width // 2
    cy = state.height // 2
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
        modal_w = min(state.width - 40, 220 * scale)
        modal_h = line * 4 + 14 * scale
        mx = (state.width - modal_w) // 2
        my = max(margin, cy - modal_h // 2 - 20)
        accent = ACCENT_GREEN if sim.outcome == "escaped" else ACCENT_RED
        title = "VAULT ESCAPED!" if sim.outcome == "escaped" else "CAPTURED!"
        canvas.rect(mx, my, modal_w, modal_h, (0.03, 0.04, 0.08, 0.9))
        canvas.frame(mx, my, modal_w, modal_h, accent, thickness=2)
        canvas.text_center(state.width // 2, my + 6 * scale, title, accent, scale)
        canvas.text_center(
            state.width // 2,
            my + 6 * scale + line,
            f"SCORE {sim.score}  RELICS {sim.relics_collected}/3",
            TEXT_MAIN,
            scale,
        )
        canvas.text_center(
            state.width // 2,
            my + 6 * scale + line * 2,
            f"TIME {sim.time:.1f}S",
            TEXT_DIM,
            scale,
        )
        canvas.text_center(
            state.width // 2,
            my + 6 * scale + line * 3,
            "PRESS (R) TO RESTART",
            ACCENT_CYAN,
            1,
        )
