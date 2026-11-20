"""Deterministic VaultBreak dungeon floorplan, TileMap, colliders, and NavGrids."""

from __future__ import annotations

import math
from dataclasses import dataclass

from keystone.math3d import Vec3
from keystone.nav_authoring import grid_from_boxes
from keystone.pathfinding import Cell, NavGrid
from keystone.physics import AABB
from keystone.tilemap import TileMap

TILE_SIZE = 2.0
WALL_HEIGHT = 3.2
MAP_ORIGIN = Vec3(0.0, 0.0, 0.0)
RELIC_NAMES = ("Golden Idol", "Azure Prism", "Crimson Core")

VAULT_LAYOUT: tuple[str, ...] = (
    "################",
    "#....#....#....#",
    "#.0..#..2.#..1.#",
    "#....#....#....#",
    "#..#####G####..#",
    "#..............#",
    "#..##...A..##..#",
    "#....#....#....#",
    "#......D....#S.#",
    "#..#...........#",
    "#EP............#",
    "################",
)


@dataclass(frozen=True, slots=True)
class VaultLevel:
    """Immutable spatial definition of the VaultBreak heist level."""

    width: int
    height: int
    tile_size: float
    wall_height: float
    origin: Vec3
    tilemap: TileMap
    wall_boxes: tuple[AABB, ...]
    floor_box: AABB
    dais_box: AABB
    gate_box: AABB
    player_spawn: Cell
    extraction_cell: Cell
    switch_cell: Cell
    alarm_cell: Cell
    dais_cell: Cell
    gate_cell: Cell
    relic_cells: tuple[Cell, Cell, Cell]
    patrol_routes: tuple[tuple[Cell, ...], ...]
    nav_grid_locked: NavGrid
    nav_grid_open: NavGrid

    def world_center(self, cell: Cell, y: float = 0.0) -> Vec3:
        """Return the world-space center of grid ``cell`` at height ``y``."""
        base = self.tilemap.cell_center(cell)
        return Vec3(base.x, y, base.z)

    def cell_from_world(self, position: Vec3) -> Cell:
        """Convert a world XZ position to the clamped integer grid cell."""
        gx = int(math.floor((position.x - self.origin.x) / self.tile_size))
        gy = int(math.floor((position.z - self.origin.z) / self.tile_size))
        cx = max(0, min(self.width - 1, gx))
        cy = max(0, min(self.height - 1, gy))
        return (cx, cy)

    def nearest_open_cell(self, position: Vec3, *, gate_open: bool) -> Cell:
        """Return ``cell_from_world`` if open, or the nearest open neighbor."""
        grid = self.nav_grid_open if gate_open else self.nav_grid_locked
        cell = self.cell_from_world(position)
        if grid.is_open(cell):
            return cell
        best: Cell | None = None
        best_dist = math.inf
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                candidate = (cell[0] + dx, cell[1] + dy)
                if not grid.in_bounds(candidate) or not grid.is_open(candidate):
                    continue
                center = self.world_center(candidate, position.y)
                dist = (center - position).length_squared()
                if dist < best_dist:
                    best_dist = dist
                    best = candidate
        if best is None:
            return self.player_spawn
        return best

    def static_colliders(self, *, gate_open: bool) -> tuple[AABB, ...]:
        """Return world AABBs for floor, dais, walls, and locked gate."""
        boxes = (self.floor_box, self.dais_box, *self.wall_boxes)
        if gate_open:
            return boxes
        return (*boxes, self.gate_box)


def build_vault_level() -> VaultLevel:
    """Parse ``VAULT_LAYOUT`` into a validated ``VaultLevel``."""
    height = len(VAULT_LAYOUT)
    width = len(VAULT_LAYOUT[0])
    solid: set[Cell] = set()
    markers: dict[str, Cell] = {}
    for y, row in enumerate(VAULT_LAYOUT):
        if len(row) != width:
            raise ValueError(f"layout row {y} length {len(row)} != {width}")
        for x, ch in enumerate(row):
            cell = (x, y)
            if ch == "#":
                solid.add(cell)
            elif ch != ".":
                markers[ch] = cell

    required = ("P", "E", "S", "A", "D", "G", "0", "1", "2")
    for token in required:
        if token not in markers:
            raise ValueError(f"VAULT_LAYOUT missing required marker {token!r}")

    tilemap = TileMap(
        width=width,
        height=height,
        tile_size=TILE_SIZE,
        origin=MAP_ORIGIN,
        solid=frozenset(solid),
        floor_color=Vec3(0.14, 0.16, 0.21),
        wall_color=Vec3(0.32, 0.36, 0.44),
        wall_height=WALL_HEIGHT,
    )
    wall_boxes = tilemap.colliders()
    span_x = width * TILE_SIZE
    span_z = height * TILE_SIZE
    floor_box = AABB(
        Vec3(MAP_ORIGIN.x + span_x * 0.5, MAP_ORIGIN.y - 0.5, MAP_ORIGIN.z + span_z * 0.5),
        Vec3(span_x * 0.5, 0.5, span_z * 0.5),
    )

    dais_cell = markers["D"]
    dais_base = tilemap.cell_center(dais_cell)
    dais_height = 0.35
    dais_box = AABB(
        Vec3(dais_base.x, dais_height * 0.5, dais_base.z),
        Vec3(TILE_SIZE * 0.425, dais_height * 0.5, TILE_SIZE * 0.425),
    )

    gate_cell = markers["G"]
    gate_base = tilemap.cell_center(gate_cell)
    gate_box = AABB(
        Vec3(gate_base.x, WALL_HEIGHT * 0.5, gate_base.z),
        Vec3(TILE_SIZE * 0.5, WALL_HEIGHT * 0.5, TILE_SIZE * 0.5),
    )

    # Exclude floor_box and steppable dais_box from NavGrid rasterization.
    nav_grid_locked = grid_from_boxes(
        width,
        height,
        (*wall_boxes, gate_box),
        cell_size=TILE_SIZE,
        origin=MAP_ORIGIN,
        clearance=0.35,
    )
    nav_grid_open = grid_from_boxes(
        width,
        height,
        wall_boxes,
        cell_size=TILE_SIZE,
        origin=MAP_ORIGIN,
        clearance=0.35,
    )

    patrol_routes: tuple[tuple[Cell, ...], ...] = (
        ((6, 5), (2, 5), (2, 8), (6, 9)),
        ((13, 5), (13, 7), (10, 9), (9, 5)),
    )

    return VaultLevel(
        width=width,
        height=height,
        tile_size=TILE_SIZE,
        wall_height=WALL_HEIGHT,
        origin=MAP_ORIGIN,
        tilemap=tilemap,
        wall_boxes=wall_boxes,
        floor_box=floor_box,
        dais_box=dais_box,
        gate_box=gate_box,
        player_spawn=markers["P"],
        extraction_cell=markers["E"],
        switch_cell=markers["S"],
        alarm_cell=markers["A"],
        dais_cell=dais_cell,
        gate_cell=gate_cell,
        relic_cells=(markers["0"], markers["1"], markers["2"]),
        patrol_routes=patrol_routes,
        nav_grid_locked=nav_grid_locked,
        nav_grid_open=nav_grid_open,
    )
