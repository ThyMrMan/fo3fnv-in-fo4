"""Fallout 4 terrain LOD tiles built from the land (each cell's LAND VHGT, VCLR and texture layers), not from FNV's
prebuilt tiles.

A tile of level L at south-west cell (x, y) covers L x L cells. Its heights are the cells' 33 x 33 VHGT points
(neighbours sharing their edge rows), every point at levels 4 and 8 and every 2nd or 4th above, so a tile side
has at most MAX_SIDE points. The mesh is a right-triangle hierarchy (as Martini's RTIN) simplified by height
error to the level's triangle budget. Every tile edge keeps the same fixed points at its level, one every
L x 128 units and no others, so same-level neighbours share their edges and a coarser one's points are a
subset of a finer one's. Skirts hang as terrain_lod's; normal and diffuse maps come from VHGT, VCLR and LAND layers.

See: docs/fork/fo4_terrain_lod_plan.md#p2
"""

import struct
from collections import deque
from dataclasses import dataclass

import numpy as np
from PIL import Image

from fo4_import.base.dds_encode import resized
from record_convert.navmesh.world import decode_vhgt

#: World units a cell spans, and land points per cell side less one.
CELL, CELL_POINTS = 4096, 32
#: World units between two land points.
SPACING = CELL // CELL_POINTS
#: Most points across a tile side (2^8 + 1): levels 16 and 32 take every 2nd and 4th land point.
MAX_SIDE = 257
#: Lowest LOD level (cells across its tiles), built cell by cell.
MIN_LEVEL = 4
#: Triangle budget of a level-4 tile and of a tile above (vanilla spends about 2,050 at every level).
BUDGET = {MIN_LEVEL: 4000}
DEFAULT_BUDGET = 3000
#: {level: land points between the inner lines kept like a tile edge}; a level not listed keeps only its edges.
CELL_LINES = {}
#: Height error (world units) under which no point is added.
MIN_ERROR = 1.0
#: Side in pixels of a tile's normal map at every level (vanilla's).
NORMAL_SIZE = 512
#: Side in pixels of a level-4 diffuse map and of a higher level's diffuse map.
DIFFUSE_SIZE = {MIN_LEVEL: 1024}
DEFAULT_DIFFUSE_SIZE = 512
#: Landscape texture repeats per cell (512 world units per repeat, four per quadrant).
TILE_REPEATS = 8
#: Vertices along one side of a LAND quadrant and of a cell's VCLR grid.
QUAD_SIDE, VCLR_SIDE = CELL_POINTS // 2 + 1, CELL_POINTS + 1
#: Expected byte length of a LAND VCLR subrecord (33 x 33 RGB).
VCLR_BYTES = VCLR_SIDE * VCLR_SIDE * 3
#: The four grid neighbours of a cell.
STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))
#: Valid LOD tile levels, finest to coarsest.
TILE_LEVELS = (4, 8, 16, 32)
#: Water heights past this magnitude are engine "use default" sentinels (FLT_MAX or INT32_MIN).
WATER_SENTINEL = 1e9
#: World units per step of a terrain shadow map's texel, and the texel of height 0.
MAP_STEP, MAP_ZERO = 8, 32767
#: Longest side of a texture the game's renderer (Direct3D 11) takes.
MAX_TEXTURE_SIDE = 16384
#: Default quality preset name for standalone LOD bakes.
DEFAULT_PRESET = 'high'


@dataclass(frozen=True)
class LodPreset:
    """Hashable LOD quality preset: per-level triangle budgets, diffuse/normal sizes, micro-normal strength, and
    object-LOD atlas bounds."""
    name: str
    budgets: tuple
    diffuses: tuple
    normals: tuple
    micros: tuple
    atlas_tile_max: int
    atlas_sides: tuple

    def budget_for(self, level: int) -> int:
        """Triangle budget for tile `level`."""
        return dict(self.budgets).get(level, DEFAULT_BUDGET)

    def diffuse_for(self, level: int) -> int:
        """Diffuse texture side in pixels for tile `level`."""
        return dict(self.diffuses).get(level, DEFAULT_DIFFUSE_SIZE)

    def normal_for(self, level: int) -> int:
        """Normal map (_msn) side in pixels for tile `level`."""
        return dict(self.normals).get(level, NORMAL_SIZE)

    def micro_for(self, level: int) -> float:
        """LTEX micro-normal blend strength for tile `level` (0.0 disables)."""
        return dict(self.micros).get(level, 0.0)


#: Named LOD quality presets (vanilla: smallest; high: default; ultra: maximum detail).
PRESETS = {
    'vanilla': LodPreset('vanilla', ((4, 3000), (8, 2000), (16, 2000), (32, 2000)),
                         ((4, 512), (8, 256), (16, 256), (32, 256)),
                         ((4, 256), (8, 256), (16, 256), (32, 256)), (), 512, (512, 1024, 2048, 4096)),
    'high': LodPreset('high', ((4, 6000), (8, 4000), (16, 3000), (32, 3000)),
                      ((4, 1024), (8, 512), (16, 512), (32, 512)),
                      ((4, 1024), (8, 512), (16, 512), (32, 512)), ((4, 0.35),), 512, (512, 1024, 2048, 4096)),
    'ultra': LodPreset('ultra', ((4, 8000), (8, 6000), (16, 4000), (32, 4000)),
                       ((4, 2048), (8, 1024), (16, 512), (32, 512)),
                       ((4, 1024), (8, 1024), (16, 512), (32, 512)), ((4, 0.45), (8, 0.25)),
                       1024, (512, 1024, 2048, 4096, 8192)),
}


def preset(name: str = DEFAULT_PRESET) -> LodPreset:
    """Named LodPreset `name` (vanilla, high or ultra); ValueError when unknown."""
    key = (name or DEFAULT_PRESET).lower()
    if key not in PRESETS:
        raise ValueError(f'unknown LOD preset {name!r}; expected one of {tuple(PRESETS)}')
    return PRESETS[key]


def cell_heights(cells: dict, land: dict) -> dict:
    """{(x, y): 33 x 33 heights, [x index][y index]} of grid cells `cells` ({grid: CELL}) whose LAND in `land`
    ({CELL FormID: LAND}) has readable VHGT."""
    out = {}
    for grid, cell in cells.items():
        vhgt = land.get(cell['FormID'], {}).get('VHGT')
        heights = decode_vhgt(vhgt) if vhgt else None
        if heights is not None:
            out[grid] = heights.T
    return out


def _map_texels(heights) -> np.ndarray:
    """`heights` (world units) as 16-bit terrain shadow map texels."""
    return np.clip(np.rint(np.asarray(heights) / MAP_STEP) + MAP_ZERO, 0, 0xFFFF).astype('<u2')


def _gray16_dds(texels: np.ndarray) -> bytes:
    """`texels` (uint16, row 0 at the top) as a one-mip, one-channel 16-bit (L16) DDS."""
    height, width = texels.shape
    header = struct.pack('<4s7I44x', b'DDS ', 124, 0x81007, height, width, texels.nbytes, 0, 0)
    header += struct.pack('<2I4x5I', 32, 0x20000, 16, 0xFFFF, 0, 0, 0) + struct.pack('<I16x', 0x1000)
    return header + texels.tobytes()


def heightmap(heights: dict, default: float, world: str) -> 'tuple | None':
    """(file name, DDS bytes) of worldspace EditorID `world`'s Community Shaders terrain shadow map: its cell_heights()
    `heights`, `default` where a cell has none. None without land, on flat land, or past MAX_TEXTURE_SIDE.
    See: docs/fork/fo4_terrain_lod_plan.md#shadow-maps
    """
    if not heights:
        return None
    xs, ys = zip(*heights)
    west, south, east, north = min(xs), min(ys), max(xs), max(ys)
    shape = (north - south + 1) * CELL_POINTS, (east - west + 1) * CELL_POINTS
    if max(shape) > MAX_TEXTURE_SIDE:
        return None
    texels = np.full(shape, _map_texels(default))
    for (x, y), grid in heights.items():
        row, col = (north - y) * CELL_POINTS, (x - west) * CELL_POINTS
        texels[row:row + CELL_POINTS, col:col + CELL_POINTS] = _map_texels(grid[:-1, :-1]).T[::-1]
    low, high = int(texels.min()) - MAP_ZERO, int(texels.max()) - MAP_ZERO
    if low == high:
        return None
    return f'{world}.Terrain.HeightMap.{west}.{south}.{east}.{north}.{low}.{high}.dds', _gray16_dds(texels)


def cell_vclr(cells: dict, land: dict) -> dict:
    """{(x, y): (33, 33, 3) uint8 vertex colours, [y][x] south at 0} of grid cells `cells` whose LAND has VCLR."""
    out = {}
    for grid, cell in cells.items():
        raw = land.get(cell['FormID'], {}).get('VCLR')
        if raw and len(raw) == 2 * VCLR_BYTES:
            out[grid] = np.frombuffer(bytes.fromhex(raw), np.uint8).reshape(VCLR_SIDE, VCLR_SIDE, 3)
    return out


def has_land(heights: dict, level: int, x: int, y: int) -> bool:
    """Whether any cell inside tile (`level`, x, y) has land in `heights`."""
    return any((cx, cy) in heights for cx in range(x, x + level) for cy in range(y, y + level))


def diffuse_size(level: int) -> int:
    """Side in pixels of a level-`level` tile's diffuse texture."""
    return DIFFUSE_SIZE.get(level, DEFAULT_DIFFUSE_SIZE)


def synth_tiles(heights: dict) -> list:
    """[(level, x, y, None)] tile grid covering `heights` for a worldspace with no prebuilt tiles, aligned to its
    south-west cell snapped to the top level, keeping slots that hold land.
    See: docs/fork/fo4_terrain_lod_plan.md#p5
    """
    if not heights:
        return []
    xs, ys = zip(*heights)
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    span = max(x1 - x0 + 1, y1 - y0 + 1)
    top = next((lv for lv in TILE_LEVELS if span <= lv), TILE_LEVELS[-1])
    ax, ay = x0 - x0 % top, y0 - y0 % top
    out = []
    for lv in TILE_LEVELS:
        if lv > top:
            break
        for tx in range(ax, x1 + 1, lv):
            for ty in range(ay, y1 + 1, lv):
                if has_land(heights, lv, tx, ty):
                    out.append((lv, tx, ty, None))
    return sorted(out)


def cell_water(heights: dict, cells: dict, default_water: float, level: int, x: int, y: int) -> tuple:
    """(positions, triangles) of flat distant water quads (in tile world units) for every cell of tile (`level`, x, y)
    whose land dips below its water height (XCLW.WaterHeight or `default_water`), for worlds with no prebuilt tiles.
    See: docs/fork/fo4_terrain_lod_plan.md#p5
    """
    pts, tris = [], []
    for cx in range(x, x + level):
        for cy in range(y, y + level):
            grid = heights.get((cx, cy))
            if grid is None:
                continue
            raw = cells.get((cx, cy), {}).get('XCLW.WaterHeight')
            wz = float(raw) if raw is not None else default_water
            if not np.isfinite(wz) or abs(wz) >= WATER_SENTINEL:
                wz = default_water
            if not np.isfinite(wz) or abs(wz) >= WATER_SENTINEL or float(np.nanmin(grid)) >= wz:
                continue
            x0, y0 = (cx - x) * CELL, (cy - y) * CELL
            base = len(pts)
            pts.extend(((x0, y0, wz), (x0 + CELL, y0, wz), (x0 + CELL, y0 + CELL, wz), (x0, y0 + CELL, wz)))
            tris.extend(((base, base + 1, base + 2), (base, base + 2, base + 3)))
    if not tris:
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    return np.array(pts, float), np.array(tris, int)


def holes(heights: dict) -> set:
    """The cells without land that land encloses: those no path through land-less cells joins to the outside of
    `heights`' bounding box."""
    if not heights:
        return set()
    xs, ys = zip(*heights)
    lo, hi = (min(xs) - 1, min(ys) - 1), (max(xs) + 1, max(ys) + 1)
    seen, queue = {lo}, deque([lo])
    while queue:
        x, y = queue.popleft()
        for dx, dy in STEPS:
            nxt = (x + dx, y + dy)
            inside = lo[0] <= nxt[0] <= hi[0] and lo[1] <= nxt[1] <= hi[1]
            if inside and nxt not in seen and nxt not in heights:
                seen.add(nxt)
                queue.append(nxt)
    every = {(x, y) for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1)}
    return every - set(heights) - seen


def _patch(heights: dict, cell: tuple) -> np.ndarray:
    """The heights of `cell` and the ring of cells around it, NaN where none."""
    out = np.full((3 * CELL_POINTS + 1,) * 2, np.nan)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if (cell[0] + dx, cell[1] + dy) in heights:
                i, j = (dx + 1) * CELL_POINTS, (dy + 1) * CELL_POINTS
                out[i:i + CELL_POINTS + 1, j:j + CELL_POINTS + 1] = heights[(cell[0] + dx, cell[1] + dy)]
    return out


def spread(grid: np.ndarray) -> np.ndarray:
    """`grid` with every NaN point that touches a known one set to their mean, repeated until none is left (or
    none touches one)."""
    grid = grid.copy()
    while np.isnan(grid).any():
        padded = np.pad(grid, 1, constant_values=np.nan)
        near = np.stack([padded[1 + dx:padded.shape[0] - 1 + dx, 1 + dy:padded.shape[1] - 1 + dy]
                         for dx, dy in STEPS])
        count = np.isfinite(near).sum(axis=0)
        if not (count[np.isnan(grid)] > 0).any():
            break
        mean = np.nansum(near, axis=0) / np.maximum(count, 1)
        grid = np.where(np.isnan(grid) & (count > 0), mean, grid)
    return grid


def filled(heights: dict) -> dict:
    """`heights` with every hole (holes()) given land spread in from the cells around it, in cell order, so every
    tile sees the same heights.
    See: docs/fork/fo4_terrain_lod_plan.md#p1
    """
    out = dict(heights)
    for cell in sorted(holes(heights)):
        out[cell] = spread(_patch(out, cell))[CELL_POINTS:2 * CELL_POINTS + 1, CELL_POINTS:2 * CELL_POINTS + 1]
    return out


def stride(level: int) -> int:
    """Land points between two of a level-`level` tile's grid points."""
    return max(1, level * CELL_POINTS // (MAX_SIDE - 1))


def tile_heights(heights: dict, level: int, x: int, y: int, step: int = 0,
                 default: float = np.nan) -> np.ndarray:
    """The heights of the level-`level` tile at south-west cell (x, y), [x index][y index] every `step` (stride()
    by default) land points, `default` (NaN by default) where no cell has land. A point cells share takes the east,
    then north, cell's height (including `default` when finite), so neighbouring tiles agree.
    See: docs/fork/fo4_terrain_lod_plan.md#p1
    """
    side = level * CELL_POINTS + 1
    full = np.full((side + CELL_POINTS,) * 2, default)
    fill = np.isfinite(default)
    for cx in range(x, x + level + 1):
        for cy in range(y, y + level + 1):
            i, j = (cx - x) * CELL_POINTS, (cy - y) * CELL_POINTS
            if (cx, cy) in heights:
                full[i:i + CELL_POINTS + 1, j:j + CELL_POINTS + 1] = heights[(cx, cy)]
            elif fill:
                full[i:i + CELL_POINTS + 1, j:j + CELL_POINTS + 1] = default
    step = step or stride(level)
    return full[:side:step, :side:step]


def _blend_micro(world_n: np.ndarray, micro: np.ndarray, strength: float) -> np.ndarray:
    """Perturb world-space macro normals `world_n` (H, W, 3: +X east, +Y north, +Z up) by tangent-space
    `micro` (H, W, 2: +X east, +Y north) at `strength`, clamped upright and re-normalized."""
    nx, nz = world_n[..., 0], world_n[..., 2]
    elen = np.hypot(nz, nx)
    safe = elen > 1e-6
    ex = np.where(safe, nz / np.where(safe, elen, 1.0), 1.0)
    ez = np.where(safe, -nx / np.where(safe, elen, 1.0), 0.0)
    east = np.stack([ex, np.zeros_like(ex), ez], axis=-1)
    north = np.cross(world_n, east)
    tx, ty = micro[..., 0] * strength, micro[..., 1] * strength
    tz = np.sqrt(np.clip(1.0 - tx * tx - ty * ty, 0.04, 1.0))
    out = east * tx[..., None] + north * ty[..., None] + world_n * tz[..., None]
    out[..., 2] = np.maximum(out[..., 2], 0.05)
    return out / np.linalg.norm(out, axis=-1, keepdims=True)


def normal_map(full: np.ndarray, size: int = NORMAL_SIZE, micro: 'np.ndarray | None' = None,
               strength: float = 0.0) -> np.ndarray:
    """The (size, size, 4) uint8 model-space normal map of land grid `full` ([x][y], SPACING apart) in FO4's
    layout: R x, G up, B y; image column along x, row 0 at the north edge; flat where land is missing. When
    `micro` (size, size, 2) and `strength` > 0 are given, blends LTEX micro-normals in the surface tangent frame.
    See: docs/fork/fo4_terrain_lod_plan.md#p3
    """
    gx, gy = np.gradient(full, SPACING)
    normal = np.stack([-gx, -gy, np.ones_like(gx)], axis=-1)
    normal[~np.isfinite(normal).all(axis=-1)] = (0.0, 0.0, 1.0)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    world_n = normal.transpose(1, 0, 2)[::-1]
    if micro is not None and strength > 0.0:
        filt = Image.BOX if size <= world_n.shape[0] else Image.BILINEAR
        chs = [np.asarray(Image.fromarray(world_n[..., c].astype(np.float32), 'F').resize((size, size), filt))
               for c in range(3)]
        scaled = np.stack(chs, axis=-1)
        scaled /= np.maximum(np.linalg.norm(scaled, axis=-1, keepdims=True), 1e-6)
        world_n = _blend_micro(scaled, micro, strength)
        rgb = np.round((world_n[..., [0, 2, 1]] * 0.5 + 0.5) * 255.0)
        return np.concatenate([rgb, np.full((size, size, 1), 255.0)], axis=-1).astype(np.uint8)
    rgb = np.round((world_n[..., [0, 2, 1]] * 0.5 + 0.5) * 255)
    rgba = np.concatenate([rgb, np.full(rgb.shape[:2] + (1,), 255.0)], axis=-1).astype(np.uint8)
    return resized(rgba, (size, size))


def _sample_grid(grid: np.ndarray, size: int) -> np.ndarray:
    """Bilinearly sample `grid` ([y][x], south at 0) onto `size` x `size` pixel centres with north at row 0."""
    span = grid.shape[0] - 1
    u = (np.arange(size, dtype=np.float32) + 0.5) / size * span
    i0 = np.floor(u).astype(int)
    i1 = np.minimum(i0 + 1, span)
    frac = u - i0
    fy = frac[:, None] if grid.ndim == 2 else frac[:, None, None]
    fx = frac[None, :] if grid.ndim == 2 else frac[None, :, None]
    south = grid[i0[:, None], i0[None, :]] * (1.0 - fx) + grid[i0[:, None], i1[None, :]] * fx
    north = grid[i1[:, None], i0[None, :]] * (1.0 - fx) + grid[i1[:, None], i1[None, :]] * fx
    return (south * (1.0 - fy) + north * fy)[::-1]


def tiled_texture(rgb: np.ndarray, half: int) -> np.ndarray:
    """`rgb` (uint8 H x W x 3) box-filtered and tiled across one quadrant of `half` x `half` pixels, float32 [0, 1]."""
    repeats = TILE_REPEATS // 2
    if half < repeats:
        mean = rgb.mean(axis=(0, 1), dtype=np.float32) / 255.0
        return np.broadcast_to(mean, (half, half, 3)).copy()
    step = half // repeats
    patch = np.asarray(Image.fromarray(rgb, 'RGB').resize((step, step), Image.BOX), np.float32) / 255.0
    tiled = np.tile(patch, (repeats, repeats, 1))
    if tiled.shape[0] == half:
        return tiled
    return np.asarray(Image.fromarray(np.round(tiled * 255).astype(np.uint8), 'RGB').resize(
        (half, half), Image.BILINEAR), np.float32) / 255.0


def tiled_normal(rgb: np.ndarray, half: int) -> np.ndarray:
    """Tangent-space `_n` RGB (DirectX: +R east, +G south) tiled to (`half`, `half`, 2) float32 (+X east, +Y north)."""
    tiled = tiled_texture(rgb, half)
    tx = tiled[..., 0] * 2.0 - 1.0
    ty = -(tiled[..., 1] * 2.0 - 1.0)
    return np.stack([tx, ty], axis=-1)


def _cell_blend(quads: dict, textures: dict, default_tex: np.ndarray, cell_px: int) -> np.ndarray:
    """Blend quadrant `textures` ({key: (half, half, C)}) by `quads` shares into (`cell_px`, `cell_px`, C)."""
    half, channels = cell_px // 2, default_tex.shape[-1]
    out = np.zeros((cell_px, cell_px, channels), np.float32)
    for quad in range(4):
        entries = quads.get(quad, ())
        items = entries.items() if isinstance(entries, dict) else entries
        patch = np.zeros((half, half, channels), np.float32)
        for tex_id, shares in items:
            if (shares > 1e-4).any():
                weight = _sample_grid(np.asarray(shares, np.float32).reshape(QUAD_SIDE, QUAD_SIDE), half)
                patch += textures.get(tex_id, default_tex) * weight[..., None]
        qx, qy = quad % 2, quad // 2
        out[(1 - qy) * half:(2 - qy) * half, qx * half:(qx + 1) * half] = patch
    return out


def cell_diffuse(quads: dict, vclr: 'np.ndarray | None', textures: dict, default_tex: np.ndarray,
                 cell_px: int) -> np.ndarray:
    """One cell's (`cell_px` x `cell_px` x 3 float32, north at row 0) diffuse from quadrant texture shares `quads`,
    tiled quadrant `textures` ({LTEX FormID: (half, half, 3)}), fallback `default_tex`, and optional `vclr`.
    See: docs/fork/fo4_terrain_lod_plan.md#p3
    """
    out = _cell_blend(quads, textures, default_tex, cell_px)
    if vclr is not None:
        out *= _sample_grid(vclr.astype(np.float32) / 255.0, cell_px)
    return out


def micro_normal_map(mixes: dict, normals: dict, default_norm: np.ndarray, level: int, x: int, y: int,
                     size: int) -> np.ndarray:
    """Tile (`size`, `size`, 2) float32 tangent-space micro-normals (+X east, +Y north) composited from `mixes`."""
    cell_px = size // level
    tile = np.tile(default_norm, (2 * level, 2 * level, 1))
    for cx in range(x, x + level):
        for cy in range(y, y + level):
            quads = mixes.get((cx, cy))
            if quads:
                iy, ix = (y + level - 1 - cy) * cell_px, (cx - x) * cell_px
                tile[iy:iy + cell_px, ix:ix + cell_px] = _cell_blend(quads, normals, default_norm, cell_px)
    return tile


def diffuse_map(mixes: dict, vclrs: dict, textures: dict, default_tex: np.ndarray, level: int, x: int, y: int,
                size: int = 0) -> np.ndarray:
    """The (size, size, 4) uint8 diffuse of the level-`level` tile at (x, y), north at row 0, composited from each
    cell's LAND texture shares `mixes` and `vclrs`; missing cells keep `default_tex` so mipmaps never bleed black.
    See: docs/fork/fo4_terrain_lod_plan.md#p3
    """
    size = size or diffuse_size(level)
    cell_px = size // level
    tile = np.tile(default_tex, (2 * level, 2 * level, 1))
    for cx in range(x, x + level):
        for cy in range(y, y + level):
            quads = mixes.get((cx, cy))
            if quads:
                iy, ix = (y + level - 1 - cy) * cell_px, (cx - x) * cell_px
                tile[iy:iy + cell_px, ix:ix + cell_px] = cell_diffuse(
                    quads, vclrs.get((cx, cy)), textures, default_tex, cell_px)
    rgb = np.round(np.clip(tile, 0.0, 1.0) * 255.0).astype(np.uint8)
    return np.concatenate([rgb, np.full((size, size, 1), 255, np.uint8)], axis=-1)


def _roots(n: int) -> tuple:
    """(a, b, c) of the two triangles halving an n x n grid along its diagonal."""
    m = n - 1
    return np.array([[0, 0], [m, m]]), np.array([[m, m], [0, 0]]), np.array([[m, 0], [0, m]])


def _splits(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Whether each hypotenuse a to b has a grid midpoint."""
    return (np.abs(a - b).max(axis=1) > 1) | (a == b).any(axis=1)


def levels(n: int) -> list:
    """[(a, b, c)] point arrays of every level of the right-triangle hierarchy on an n x n grid (n = 2^k + 1),
    coarsest first: hypotenuse a to b, right angle c; a triangle's children are (c, a, m) and (b, c, m)."""
    a, b, c = _roots(n)
    out = []
    while _splits(a[:1], b[:1])[0]:
        out.append((a, b, c))
        mid = (a + b) // 2
        a, b, c = np.concatenate([c, b]), np.concatenate([a, c]), np.concatenate([mid, mid])
    return out


def fixed_points(n: int, border: int, lines: int) -> tuple:
    """(forced, forbidden) masks of an n x n grid: the points on a fixed line (every `lines` points) at every
    `border` points along it are kept, the others on it never added."""
    i = np.arange(n)
    on_x, on_y = (i % lines == 0)[:, None], (i % lines == 0)[None, :]
    every_x, every_y = (i % border == 0)[:, None], (i % border == 0)[None, :]
    forced = (on_x & every_y) | (on_y & every_x)
    return forced, (on_x | on_y) & ~forced


def _at(grid: np.ndarray, points: np.ndarray) -> np.ndarray:
    """`grid`'s values at `points` ([(i, j)])."""
    return grid[points[:, 0], points[:, 1]]


def forbidden_cone(tree: list, forbidden: np.ndarray) -> np.ndarray:
    """`forbidden` and every point whose adding needs one of them: a triangle whose hypotenuse midpoint is never
    added never adds its legs' midpoints."""
    forbidden = forbidden.copy()
    for a, b, c in tree[:-1]:
        bad = _at(forbidden, (a + b) // 2)
        for leg in ((c + a) // 2, (b + c) // 2):
            forbidden[leg[bad, 0], leg[bad, 1]] = True
    return forbidden


def errors(heights: np.ndarray, tree: list, forced: np.ndarray, forbidden: np.ndarray) -> np.ndarray:
    """Each point's height error: how far it lies off its triangle's hypotenuse, at least its descendants'; inf
    where `forced`, -1 where `forbidden` (forbidden_cone()'s). A point is added when its error passes a threshold.
    See: docs/fork/fo4_terrain_lod_plan.md#p2
    """
    out = np.zeros(heights.shape)
    for depth, (a, b, c) in reversed(list(enumerate(tree))):
        mid = (a + b) // 2
        own = np.nan_to_num(np.abs(_at(heights, mid) - (_at(heights, a) + _at(heights, b)) / 2))
        np.maximum.at(out, (mid[:, 0], mid[:, 1]), own)
        if depth < len(tree) - 1:
            for leg in ((c + a) // 2, (b + c) // 2):
                np.maximum.at(out, (mid[:, 0], mid[:, 1]), _at(out, leg))
        out[forbidden], out[forced] = -1.0, np.inf
    return out


def threshold(error: np.ndarray, border_points: int, budget: int) -> float:
    """The error over which added points fit `budget` triangles, at least MIN_ERROR."""
    added = max(0, (budget + border_points + 2) // 2 - 4)
    ranked = np.sort(error.ravel())[::-1]
    return max(MIN_ERROR, float(ranked[added]) if added < len(ranked) else MIN_ERROR)


def triangles(n: int, chosen: np.ndarray) -> np.ndarray:
    """[(a, b, c)] grid points of the hierarchy's triangles on an n x n grid, split where `chosen` holds their
    hypotenuse midpoint."""
    a, b, c = _roots(n)
    out = []
    while len(a):
        mid = (a + b) // 2
        split = _splits(a, b) & _at(chosen, mid)
        out.append(np.stack([a[~split], b[~split], c[~split]], axis=1))
        a, b, c, mid = a[split], b[split], c[split], mid[split]
        a, b, c = np.concatenate([c, b]), np.concatenate([a, c]), np.concatenate([mid, mid])
    return np.concatenate(out)


def facing_up(pos: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """`tris` each wound counter-clockwise seen from above."""
    a, b, c = pos[tris[:, 0], :2], pos[tris[:, 1], :2], pos[tris[:, 2], :2]
    down = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]) < 0
    out = tris.copy()
    out[down] = tris[down][:, [0, 2, 1]]
    return out


def tile_mesh(heights: np.ndarray, level: int, budget: int = 0) -> tuple:
    """(positions in world units from the tile's south-west corner, triangles facing up) of the level-`level`
    tile with grid `heights` (tile_heights()), simplified to `budget` (default BUDGET); triangles over a point
    without land are left out.
    See: docs/fork/fo4_terrain_lod_plan.md#p2
    """
    n, step = len(heights), stride(level)
    border = level // step
    tree = levels(n)
    forced, forbidden = fixed_points(n, border, CELL_LINES.get(level, (n - 1) * step) // step)
    error = errors(heights, tree, forced, forbidden_cone(tree, forbidden))
    chosen = error > threshold(error, 4 * (n - 1) // border, budget or BUDGET.get(level, DEFAULT_BUDGET))
    tris = triangles(n, chosen)
    used, index = np.unique(tris[:, :, 0] * n + tris[:, :, 1], return_inverse=True)
    i, j = used // n, used % n
    pos = np.stack([i * step * SPACING, j * step * SPACING, heights[i, j]], axis=1).astype(float)
    tris = index.reshape(-1, 3)
    tris = facing_up(pos, tris[np.isfinite(pos[tris, 2]).all(axis=1)])
    kept, tris = np.unique(tris, return_inverse=True)
    return pos[kept], tris.reshape(-1, 3)
