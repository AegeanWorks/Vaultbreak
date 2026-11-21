"""Multi-floor VaultBreak dungeon floorplans, TileMaps, lasers, cameras, platforms, and NavGrids."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from keystone.errors import KeystoneError
from keystone.math3d import Vec3
from keystone.nav_authoring import grid_from_boxes
from keystone.pathfinding import Cell, NavGrid
from keystone.physics import AABB
from keystone.tilemap import TileMap

TILE_SIZE = 2.0
WALL_HEIGHT = 3.2
MAP_ORIGIN = Vec3(0.0, 0.0, 0.0)
RELIC_NAMES = ("Golden Idol", "Azure Prism", "Crimson Core")
MAX_FLOOR = 5


@dataclass(frozen=True, slots=True)
class DifficultySpec:
    """Gameplay tuning parameters for one VaultBreak difficulty tier."""

    name: str
    integrity: int
    sight_range: float
    sprint_sight_range: float
    alert_rate: float
    sentinel_speed_scale: float


DIFFICULTIES: dict[str, DifficultySpec] = {
    "novice": DifficultySpec(
        name="novice",
        integrity=5,
        sight_range=8.0,
        sprint_sight_range=10.5,
        alert_rate=1.35,
        sentinel_speed_scale=0.85,
    ),
    "standard": DifficultySpec(
        name="standard",
        integrity=3,
        sight_range=10.0,
        sprint_sight_range=13.0,
        alert_rate=2.1,
        sentinel_speed_scale=1.0,
    ),
    "phantom": DifficultySpec(
        name="phantom",
        integrity=2,
        sight_range=12.0,
        sprint_sight_range=15.0,
        alert_rate=3.2,
        sentinel_speed_scale=1.18,
    ),
}


@dataclass(frozen=True, slots=True)
class LaserBarrier:
    """A cycling security laser tripwire across one grid cell."""

    name: str
    cell: Cell
    box: AABB
    axis: str = "x"
    on_duration: float = 2.2
    off_duration: float = 2.0
    phase_offset: float = 0.0


def is_laser_active(laser: LaserBarrier, sim_time: float) -> bool:
    """Return whether ``laser`` is emitting at ``sim_time``."""
    period = laser.on_duration + laser.off_duration
    if period <= 0.0:
        return True
    phase = (sim_time + laser.phase_offset) % period
    return phase < laser.on_duration


@dataclass(frozen=True, slots=True)
class SecurityCameraSpec:
    """Wall-mounted sweeping vault security camera definition."""

    name: str
    cell: Cell
    base_yaw: float
    sweep_rad: float = 0.72
    sweep_speed: float = 0.85
    sight_range: float = 8.0


@dataclass(frozen=True, slots=True)
class MovingPlatformSpec:
    """Shuttle hover platform carrying the player across open vault halls."""

    name: str
    start: Vec3
    end: Vec3
    half_extents: Vec3 = Vec3(0.85, 0.12, 0.85)
    period: float = 6.0


def platform_pose_and_velocity(spec: MovingPlatformSpec, sim_time: float) -> tuple[Vec3, Vec3]:
    """Return deterministic ``(center, velocity)`` of ``spec`` at ``sim_time``."""
    if spec.period <= 0.0:
        return spec.start, Vec3()
    omega = math.tau / spec.period
    phase = omega * sim_time
    blend = 0.5 - 0.5 * math.cos(phase)
    d_blend = 0.5 * omega * math.sin(phase)
    delta = spec.end - spec.start
    return spec.start + delta * blend, delta * d_blend


@dataclass(frozen=True, slots=True)
class FloorPalette:
    """Atmosphere palette, fog, exposure, and accent mood for one vault floor."""

    background: Vec3
    sky: Vec3
    fog_density: float
    exposure: float
    accent_color: Vec3


@dataclass(frozen=True, slots=True)
class _FloorSpec:
    floor: int
    name: str
    layout: tuple[str, ...]
    patrol_routes: tuple[tuple[Cell, ...], ...]
    gold_cells: tuple[Cell, ...]
    laser_specs: tuple[tuple[Cell, str, float, float, float], ...]
    arch_cells: tuple[Cell, ...]
    terminal_cell: Cell
    secret_wall_cell: Cell
    cameras: tuple[SecurityCameraSpec, ...]
    platform: MovingPlatformSpec
    floor_color: Vec3
    wall_color: Vec3
    par_time: float
    palette: FloorPalette


_FLOOR_SPECS: dict[int, _FloorSpec] = {
    1: _FloorSpec(
        floor=1,
        name="Outer Treasury",
        layout=(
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
        ),
        patrol_routes=(
            ((6, 5), (2, 5), (2, 8), (6, 9)),
            ((13, 5), (13, 7), (10, 9), (9, 5)),
        ),
        gold_cells=((1, 1), (14, 1), (14, 10)),
        laser_specs=(
            ((2, 4), "x", 2.2, 2.0, 0.0),
            ((13, 4), "x", 2.2, 2.0, 1.1),
        ),
        arch_cells=((1, 4), (13, 4), (8, 4)),
        terminal_cell=(3, 7),
        secret_wall_cell=(5, 2),
        cameras=(
            SecurityCameraSpec("cam_west", (5, 4), math.pi, sweep_rad=0.68, sweep_speed=0.8),
            SecurityCameraSpec("cam_east", (10, 4), math.pi, sweep_rad=0.68, sweep_speed=0.95),
        ),
        platform=MovingPlatformSpec(
            "central_shuttle",
            Vec3(13.4, 0.12, 15.0),
            Vec3(18.6, 0.12, 15.0),
            period=6.0,
        ),
        floor_color=Vec3(0.14, 0.16, 0.21),
        wall_color=Vec3(0.32, 0.36, 0.44),
        par_time=35.0,
        palette=FloorPalette(
            background=Vec3(0.05, 0.07, 0.11),
            sky=Vec3(0.06, 0.09, 0.16),
            fog_density=0.008,
            exposure=1.18,
            accent_color=Vec3(0.30, 0.92, 0.98),
        ),
    ),
    2: _FloorSpec(
        floor=2,
        name="Laser Gallery",
        layout=(
            "################",
            "#0...#....#...1#",
            "#..#.#.2..#.#..#",
            "#....#....#....#",
            "#..#####G####..#",
            "#....#....#....#",
            "#.S..#..A.#....#",
            "#.......#......#",
            "#..##..D...##..#",
            "#..............#",
            "#......PE......#",
            "################",
        ),
        patrol_routes=(
            ((2, 5), (4, 7), (2, 9), (1, 7)),
            ((6, 5), (9, 5), (9, 9), (6, 9)),
            ((11, 5), (14, 5), (14, 9), (11, 7)),
        ),
        gold_cells=((4, 1), (11, 1), (14, 6), (1, 10)),
        laser_specs=(
            ((1, 4), "x", 2.0, 2.2, 0.4),
            ((7, 5), "z", 2.0, 2.2, 1.4),
            ((14, 4), "x", 2.0, 2.2, 0.8),
        ),
        arch_cells=((1, 4), (8, 4), (13, 4)),
        terminal_cell=(12, 6),
        secret_wall_cell=(5, 2),
        cameras=(
            SecurityCameraSpec("cam_west", (4, 4), math.pi, sweep_rad=0.65, sweep_speed=0.85),
            SecurityCameraSpec("cam_east", (11, 4), math.pi, sweep_rad=0.65, sweep_speed=1.0),
        ),
        platform=MovingPlatformSpec(
            "gallery_shuttle",
            Vec3(11.0, 0.12, 19.0),
            Vec3(19.0, 0.12, 19.0),
            period=6.4,
        ),
        floor_color=Vec3(0.13, 0.17, 0.22),
        wall_color=Vec3(0.28, 0.36, 0.46),
        par_time=45.0,
        palette=FloorPalette(
            background=Vec3(0.04, 0.08, 0.12),
            sky=Vec3(0.05, 0.11, 0.17),
            fog_density=0.009,
            exposure=1.20,
            accent_color=Vec3(0.24, 0.96, 0.84),
        ),
    ),
    3: _FloorSpec(
        floor=3,
        name="Obsidian Sanctum",
        layout=(
            "################",
            "#....#....#....#",
            "#0...#..2.#...1#",
            "#..#.#....#.#..#",
            "#..#####G####..#",
            "#......A.......#",
            "#.##........##.#",
            "#....#..D.#....#",
            "#..#........S..#",
            "#.......##.....#",
            "#E.P...........#",
            "################",
        ),
        patrol_routes=(
            ((1, 5), (4, 5), (4, 9), (1, 8)),
            ((6, 6), (11, 6), (11, 8), (6, 8)),
            ((11, 5), (14, 5), (14, 9), (11, 9)),
        ),
        gold_cells=((4, 1), (11, 1), (14, 8), (1, 9)),
        laser_specs=(
            ((2, 4), "x", 2.2, 1.9, 0.0),
            ((7, 6), "x", 2.2, 1.9, 0.9),
            ((13, 4), "x", 2.2, 1.9, 1.8),
            ((7, 9), "z", 2.0, 2.0, 0.5),
        ),
        arch_cells=((1, 4), (8, 4), (13, 4)),
        terminal_cell=(2, 7),
        secret_wall_cell=(10, 2),
        cameras=(
            SecurityCameraSpec("cam_west", (5, 4), math.pi, sweep_rad=0.72, sweep_speed=0.9),
            SecurityCameraSpec("cam_east", (10, 4), math.pi, sweep_rad=0.72, sweep_speed=1.05),
        ),
        platform=MovingPlatformSpec(
            "obsidian_shuttle",
            Vec3(11.0, 0.12, 13.0),
            Vec3(19.0, 0.12, 13.0),
            period=5.8,
        ),
        floor_color=Vec3(0.11, 0.12, 0.17),
        wall_color=Vec3(0.24, 0.22, 0.34),
        par_time=55.0,
        palette=FloorPalette(
            background=Vec3(0.07, 0.05, 0.07),
            sky=Vec3(0.11, 0.07, 0.09),
            fog_density=0.011,
            exposure=1.16,
            accent_color=Vec3(0.98, 0.56, 0.24),
        ),
    ),
    4: _FloorSpec(
        floor=4,
        name="Grand Vault Core",
        layout=(
            "################",
            "#....#....#....#",
            "#.0..#..2.#..1.#",
            "#.#..#....#..#.#",
            "#..#####G####..#",
            "#......A.......#",
            "#.S..#....#..#.#",
            "#....#..D.#....#",
            "#.##........##.#",
            "#..............#",
            "#E.....P.......#",
            "################",
        ),
        patrol_routes=(
            ((1, 5), (4, 5), (4, 9), (1, 9)),
            ((6, 5), (9, 5), (9, 8), (6, 8)),
            ((11, 5), (14, 5), (14, 9), (11, 9)),
        ),
        gold_cells=((1, 1), (14, 1), (1, 7), (10, 9), (14, 10)),
        laser_specs=(
            ((2, 4), "x", 2.0, 1.8, 0.0),
            ((13, 4), "x", 2.0, 1.8, 0.9),
            ((6, 6), "z", 2.1, 1.9, 0.4),
            ((11, 7), "z", 2.1, 1.9, 1.3),
        ),
        arch_cells=((1, 4), (8, 4), (13, 4)),
        terminal_cell=(12, 7),
        secret_wall_cell=(5, 2),
        cameras=(
            SecurityCameraSpec("cam_west", (4, 4), math.pi, sweep_rad=0.68, sweep_speed=0.9),
            SecurityCameraSpec("cam_center", (10, 4), math.pi, sweep_rad=0.68, sweep_speed=1.05),
            SecurityCameraSpec("cam_east", (13, 8), 0.0, sweep_rad=0.62, sweep_speed=0.85),
        ),
        platform=MovingPlatformSpec(
            "core_shuttle",
            Vec3(11.0, 0.12, 19.0),
            Vec3(21.0, 0.12, 19.0),
            period=5.6,
        ),
        floor_color=Vec3(0.10, 0.13, 0.19),
        wall_color=Vec3(0.30, 0.25, 0.38),
        par_time=60.0,
        palette=FloorPalette(
            background=Vec3(0.05, 0.06, 0.12),
            sky=Vec3(0.08, 0.09, 0.18),
            fog_density=0.010,
            exposure=1.20,
            accent_color=Vec3(0.34, 0.96, 0.62),
        ),
    ),
    5: _FloorSpec(
        floor=5,
        name="Aether Vault Apex",
        layout=(
            "################",
            "#0...#....#...1#",
            "#..#.#.2..#.#..#",
            "#....#....#....#",
            "#..#####G####..#",
            "#..A.........S.#",
            "#.##..#..#..##.#",
            "#.....#D.#.....#",
            "#..#........#..#",
            "#..............#",
            "#E.P...........#",
            "################",
        ),
        patrol_routes=(
            ((1, 5), (5, 5), (5, 7), (1, 7)),
            ((4, 8), (11, 8), (11, 9), (4, 9)),
            ((10, 5), (14, 5), (14, 7), (10, 7)),
        ),
        gold_cells=((4, 1), (11, 1), (7, 6), (1, 8), (14, 10)),
        laser_specs=(
            ((1, 4), "x", 2.0, 2.0, 0.0),
            ((14, 4), "x", 2.0, 2.0, 0.7),
            ((7, 8), "z", 1.9, 2.1, 1.3),
            ((10, 8), "z", 2.0, 2.0, 0.4),
        ),
        arch_cells=((1, 4), (8, 4), (14, 4)),
        terminal_cell=(11, 7),
        secret_wall_cell=(5, 2),
        cameras=(
            SecurityCameraSpec("cam_west", (4, 4), math.pi, sweep_rad=0.72, sweep_speed=0.95),
            SecurityCameraSpec("cam_center", (7, 4), math.pi, sweep_rad=0.68, sweep_speed=1.05),
            SecurityCameraSpec("cam_east", (11, 4), math.pi, sweep_rad=0.72, sweep_speed=1.0),
        ),
        platform=MovingPlatformSpec(
            "apex_shuttle",
            Vec3(9.0, 0.12, 19.0),
            Vec3(23.0, 0.12, 19.0),
            period=5.2,
        ),
        floor_color=Vec3(0.15, 0.13, 0.24),
        wall_color=Vec3(0.36, 0.30, 0.50),
        par_time=65.0,
        palette=FloorPalette(
            background=Vec3(0.07, 0.05, 0.13),
            sky=Vec3(0.11, 0.07, 0.20),
            fog_density=0.009,
            exposure=1.22,
            accent_color=Vec3(0.82, 0.56, 1.0),
        ),
    ),
}

VAULT_LAYOUT: tuple[str, ...] = _FLOOR_SPECS[1].layout


def get_difficulty(name: str) -> DifficultySpec:
    """Return validated ``DifficultySpec`` or raise ``KeystoneError``."""
    key = name.strip().lower() if isinstance(name, str) else ""
    if key not in DIFFICULTIES:
        choices = ", ".join(sorted(DIFFICULTIES))
        raise KeystoneError(
            f"unknown VaultBreak difficulty {name!r}",
            f"choose one of: {choices}",
        )
    return DIFFICULTIES[key]


@dataclass(frozen=True, slots=True)
class VaultLevel:
    """Immutable spatial definition of one VaultBreak heist floor."""

    floor: int
    floor_name: str
    layout: tuple[str, ...]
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
    gold_cells: tuple[Cell, ...]
    lasers: tuple[LaserBarrier, ...]
    arch_cells: tuple[Cell, ...]
    terminal_cell: Cell
    secret_wall_cell: Cell
    secret_opened: bool
    cameras: tuple[SecurityCameraSpec, ...]
    platform: MovingPlatformSpec
    patrol_routes: tuple[tuple[Cell, ...], ...]
    par_time: float
    palette: FloorPalette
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

    def with_secret_opened(self) -> VaultLevel:
        """Return a copy of this level with ``secret_wall_cell`` breached via ``TileMap.with_cell``."""
        if self.secret_opened:
            return self
        new_tilemap = self.tilemap.with_cell(self.secret_wall_cell, False)
        new_walls = new_tilemap.colliders()
        nav_locked = grid_from_boxes(
            self.width,
            self.height,
            (*new_walls, self.gate_box),
            cell_size=self.tile_size,
            origin=self.origin,
            clearance=0.35,
        )
        nav_open = grid_from_boxes(
            self.width,
            self.height,
            new_walls,
            cell_size=self.tile_size,
            origin=self.origin,
            clearance=0.35,
        )
        return replace(
            self,
            tilemap=new_tilemap,
            wall_boxes=new_walls,
            secret_opened=True,
            nav_grid_locked=nav_locked,
            nav_grid_open=nav_open,
        )

    def static_colliders(self, *, gate_open: bool) -> tuple[AABB, ...]:
        """Return world AABBs for floor, dais, walls, and locked gate."""
        boxes = (self.floor_box, self.dais_box, *self.wall_boxes)
        if gate_open:
            return boxes
        return (*boxes, self.gate_box)


def build_vault_level(floor: int = 1) -> VaultLevel:
    """Parse floor ``1..5`` into a validated ``VaultLevel``."""
    if isinstance(floor, bool) or not isinstance(floor, int) or floor not in _FLOOR_SPECS:
        raise KeystoneError(
            f"invalid VaultBreak floor {floor!r}",
            f"choose an integer floor between 1 and {MAX_FLOOR}",
        )
    spec = _FLOOR_SPECS[floor]
    layout = spec.layout
    height = len(layout)
    width = len(layout[0])
    solid: set[Cell] = set()
    markers: dict[str, Cell] = {}
    known_tokens = frozenset("PESADG012")
    for y, row in enumerate(layout):
        if len(row) != width:
            raise KeystoneError(
                f"floor {floor} row {y} length {len(row)} != {width}",
                "make every layout row the same width",
            )
        for x, ch in enumerate(row):
            cell = (x, y)
            if ch == "#":
                solid.add(cell)
            elif ch != ".":
                if ch not in known_tokens:
                    raise KeystoneError(
                        f"floor {floor} unknown layout token {ch!r} at {cell}",
                        f"use one of {''.join(sorted(known_tokens))}, '.' or '#'",
                    )
                if ch in markers:
                    raise KeystoneError(
                        f"floor {floor} duplicate layout marker {ch!r} at {cell}",
                        "each marker token must appear exactly once per floor",
                    )
                markers[ch] = cell

    for token in sorted(known_tokens):
        if token not in markers:
            raise KeystoneError(
                f"floor {floor} missing required marker {token!r}",
                "add the marker to the floor layout",
            )

    tilemap = TileMap(
        width=width,
        height=height,
        tile_size=TILE_SIZE,
        origin=MAP_ORIGIN,
        solid=frozenset(solid),
        floor_color=spec.floor_color,
        wall_color=spec.wall_color,
        wall_height=WALL_HEIGHT,
    )
    def require_open(cell: Cell, label: str) -> None:
        if cell in solid or not (0 <= cell[0] < width and 0 <= cell[1] < height):
            raise KeystoneError(
                f"floor {floor} {label} cell {cell} is out of bounds or solid",
                "place the objective on an open layout cell",
            )

    require_open(spec.terminal_cell, "terminal")
    for gold_cell in spec.gold_cells:
        require_open(gold_cell, "gold cache")
    for route in spec.patrol_routes:
        if not route:
            raise KeystoneError(
                f"floor {floor} has an empty patrol route",
                "give each patrol route at least one open cell",
            )
        for patrol_cell in route:
            require_open(patrol_cell, "patrol route")
    for laser_cell, axis, _on, _off, _phase in spec.laser_specs:
        require_open(laser_cell, "laser")
        if axis not in ("x", "z"):
            raise KeystoneError(
                f"floor {floor} laser at {laser_cell} has invalid axis {axis!r}",
                "use 'x' or 'z' for the laser axis",
            )
    for arch_cell in spec.arch_cells:
        require_open(arch_cell, "archway")
    secret = spec.secret_wall_cell
    if not (0 <= secret[0] < width and 0 <= secret[1] < height) or secret not in solid:
        raise KeystoneError(
            f"floor {floor} secret wall cell {secret} is not a solid wall",
            "point the secret wall at a '#' layout cell",
        )
    for cam in spec.cameras:
        if not (0 <= cam.cell[0] < width and 0 <= cam.cell[1] < height):
            raise KeystoneError(
                f"floor {floor} camera {cam.name} cell {cam.cell} is out of bounds",
                "place the camera on a cell inside the layout",
            )
        if cam.cell not in solid:
            raise KeystoneError(
                f"floor {floor} camera {cam.name} cell {cam.cell} is not a wall",
                "mount the camera on a '#' layout cell",
            )
        if (
            not math.isfinite(cam.sight_range)
            or cam.sight_range <= 0.0
            or not math.isfinite(cam.sweep_rad)
            or cam.sweep_rad < 0.0
            or not math.isfinite(cam.sweep_speed)
            or not math.isfinite(cam.base_yaw)
        ):
            raise KeystoneError(
                f"floor {floor} camera {cam.name} has invalid sensing parameters",
                "sight_range must be positive and finite; sweep_rad and base_yaw finite; sweep_speed finite",
            )
    span_x = width * TILE_SIZE
    span_z = height * TILE_SIZE
    for point in (spec.platform.start, spec.platform.end):
        if not (0.0 <= point.x <= span_x and 0.0 <= point.z <= span_z):
            raise KeystoneError(
                f"floor {floor} platform point {point} is outside the map",
                "keep both platform endpoints inside the layout bounds",
            )
        pcell = (
            int(math.floor(point.x / TILE_SIZE)),
            int(math.floor(point.z / TILE_SIZE)),
        )
        if tilemap.is_solid(pcell):
            raise KeystoneError(
                f"floor {floor} platform point {point} is embedded in a wall",
                "place both platform endpoints on open cells",
            )
    if not math.isfinite(spec.par_time) or spec.par_time <= 0.0:
        raise KeystoneError(
            f"floor {floor} par time must be finite and positive",
            "set par_time to a positive finite number of seconds",
        )
    if (
        not math.isfinite(spec.platform.period)
        or spec.platform.period <= 0.0
    ):
        raise KeystoneError(
            f"floor {floor} platform period must be finite and positive",
            "set a positive finite period for the moving shuttle",
        )
    for laser_cell, _axis, on_dur, off_dur, phase in spec.laser_specs:
        if (
            not math.isfinite(on_dur)
            or not math.isfinite(off_dur)
            or not math.isfinite(phase)
            or on_dur <= 0.0
            or off_dur <= 0.0
        ):
            raise KeystoneError(
                f"floor {floor} laser at {laser_cell} has invalid timing",
                "on/off durations must be positive and finite; phase must be finite",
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

    lasers: list[LaserBarrier] = []
    for idx, (cell, axis, on_dur, off_dur, phase) in enumerate(spec.laser_specs):
        center = tilemap.cell_center(cell)
        half = (
            Vec3(TILE_SIZE * 0.45, 0.9, 0.16)
            if axis == "x"
            else Vec3(0.16, 0.9, TILE_SIZE * 0.45)
        )
        lasers.append(
            LaserBarrier(
                name=f"laser_{idx}",
                cell=cell,
                box=AABB(Vec3(center.x, 0.95, center.z), half),
                axis=axis,
                on_duration=on_dur,
                off_duration=off_dur,
                phase_offset=phase,
            )
        )

    return VaultLevel(
        floor=floor,
        floor_name=spec.name,
        layout=layout,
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
        gold_cells=spec.gold_cells,
        lasers=tuple(lasers),
        arch_cells=spec.arch_cells,
        terminal_cell=spec.terminal_cell,
        secret_wall_cell=spec.secret_wall_cell,
        secret_opened=False,
        cameras=spec.cameras,
        platform=spec.platform,
        patrol_routes=spec.patrol_routes,
        par_time=spec.par_time,
        palette=spec.palette,
        nav_grid_locked=nav_grid_locked,
        nav_grid_open=nav_grid_open,
    )
