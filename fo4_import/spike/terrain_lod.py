"""FNV's prebuilt terrain LOD as Fallout 4's.

Each FNV tile (meshes/landscape/lod/<world>/<world>.level<L>.x<X>.y<Y>.nif,
named by its south-west cell) becomes Meshes/Terrain/<FO4 world>/<FO4 world>.<L>.<X>.<Y>.btr:
one land shape scaled by the level, positions in tile units (world / level).
FNV lays its tile textures out mirrored on both axes (u = 1 - x, v = y),
FO4 as u = x, v = 1 - y, and reads a tile's normal map by name; both
textures turn half a turn and the UVs follow. The normal map is model space
in both games, FNV's x, y, z in RGB and FO4's x, z, y, so green and blue swap.
The tile's LOD water (its unshaded shapes) becomes vanilla's WATER node: one
flat, effect-shaded shape, cut by cell into 16 segments at level 4 so the
engine hides the loaded cells' water, as Commonwealth tiles are laid out.
LODSettings/<FO4 world>.lod names the tile grid. Each tile's land shape, diffuse and
normal map come from its cells' LAND (terrain_land), with water from FNV's tile when one ships or from each
cell's XCLW on a synthesized tile grid.

See: docs/fork/fo4_pipeline.md#terrain-lod
See: docs/fork/fo4_terrain_lod_plan.md#p4
"""

import hashlib
import io
import re
import struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.nif.pyffi_monkey_patch import apply_patches
from core.build_resources import profile_cores
from fo4_import.base.ba2_pack import stage_texture
from fo4_import.base.dds_encode import BC1, encode
from fo4_import.nif import file as F
from fo4_import.nif.blocks import SHADER_LOD_LAND, pack_tri_shape
from fo4_import.pipeline.export_index import asset_chain, export_file, export_records, overlays
from fo4_import.pipeline.work_cache import cached
from fo4_import.spike import terrain_land
from fo4_import.spike.exterior import DEFAULT_LAND_TEXTURE, ltex_diffuse_rel, ltex_normal_rel
from fo4_import.spike.land_layers import quadrant_mix
from fo4_import.spike.terrain_land import CELL, MIN_LEVEL
from pyffi.formats.nif import NifFormat

apply_patches()

#: An FNV tile's file name: level, south-west cell x and y.
TILE_RE = re.compile(r'\.level(\d+)\.x(-?\d+)\.y(-?\d+)\.nif$', re.I)
#: Every vanilla .btr's vertex layout: half-float position (unused W) and UV, 12 bytes.
VERTEX_DESC = 0x300000000203
#: The work cache's site of a converted tile.
SITE = 'terrain_lod'
#: Bumped when the written files change; part of each texture's signature.
VERSION = 3
#: Vanilla's LOD-land shader fields beside the shader type, name and texture set (commonwealth.4.0.0.btr's).
SHADER = {'extra': [], 'controller': -1, 'flags1': 0x80401000, 'flags2': 3, 'uv_offset': (0.0, 0.0),
          'uv_scale': (1.0, 1.0), 'emissive_color': (0.0, 0.0, 0.0), 'emissive_multiple': 1.0, 'clamp': 0,
          'alpha': 1.0, 'refraction': 0.0, 'smoothness': 0.0, 'specular_color': (1.0, 1.0, 1.0),
          'specular_strength': 1.0, 'subsurface_rolloff': 0.0, 'rimlight_power': 3.4028234663852886e38,
          'backlight_power': 0.0, 'grayscale_scale': 1.0, 'fresnel_power': 5.0, 'wetness': (-1.0,) * 6}
#: The node and shape flags of every vanilla tile.
FLAGS = 14
#: Every vanilla tile's water vertex layout: half-float position (unused W) only, 8 bytes.
WATER_DESC = 0x100000000002
#: Vanilla's LOD water effect shader (every Commonwealth tile's WATER shape's), the name string empty.
WATER_SHADER = {'name': 2, 'extra': [], 'controller': -1, 'flags1': 0x80000000, 'flags2': 1, 'uv_offset': (0.0, 0.0),
                'uv_scale': (1.0, 1.0), 'source_texture': '', 'clamp': 3, 'lighting_influence': 255, 'env_min_lod': 0,
                'unused': 0, 'falloff': (0.0, 0.0, 0.0, 0.0), 'base_color': (1.0, 1.0, 1.0, 1.0),
                'base_color_scale': 1.0, 'soft_depth': 100.0, 'greyscale': '', 'env_map': '', 'normal': '',
                'env_mask': '', 'env_map_scale': 1.0}
#: Cells across a lowest-level tile; its water is cut into this many squared segments, one per cell.
SEGMENT_CELLS = 4
#: A segment's parent array index when it has none.
NO_PARENT = 0xFFFFFFFF
#: Vanilla's skirt depth per level step, world units (Commonwealth tiles: 1,000 at level 4 to 4,000 at 32).
SKIRT_STEP = 1000
#: Maximum adaptive skirt depth for sheer cliffs (e.g. Zion Canyon walls), world units.
MAX_SKIRT = 4096
#: How far under the water the flat land of an all-water tile lies (Far Harbor's open sea: land 0, water 450).
SEA_DEPTH = 450
#: Half-float tile-unit Z threshold above which a shape shifts Z into translation (keeps <= 16384 at 0).
Z_EXACT = 16384.0
#: WRLD PNAM flag Use Land Data: child worldspaces with it set inherit parent land and keep prebuilt tiles.
USE_PARENT_LAND = 0x1
#: Creation Engine default land height when WRLD DNAM omits DefaultLandHeight.
DEFAULT_LAND_HEIGHT = -2048.0


def tiles(export_dir: Path, world: str) -> list:
    """[(level, x, y, mesh)] of FNV world `world`'s LOD tiles with both their textures, sorted (Lucky38World
    ships a level-4 mesh at x-16 y-12 with none). Searches overlays() before asset_chain().
    See: docs/fork/fo4_pipeline.md#terrain-lod
    """
    low, found = world.lower(), {}
    for root in (*overlays(), *asset_chain(export_dir)):
        folder = Path(root) / 'meshes' / 'landscape' / 'lod' / low
        for path in folder.glob('*.nif') if folder.is_dir() else ():
            found.setdefault(path.name.lower(), path)
    out = []
    for path in found.values():
        match = TILE_RE.search(path.name)
        if match and all(export_file(export_dir, 'textures', 'landscape', 'lod', low, kind,
                                     f'{low}.n.level{match[1]}.x{match[2]}.y{match[3]}.dds').is_file()
                         for kind in ('diffuse', 'normals')):
            out.append((int(match[1]), int(match[2]), int(match[3]), path))
    return sorted(out)


def lod_settings(found: list) -> bytes:
    """The LODSettings file of tiles `found` (tiles()): south-west cell, size in cells (a power-of-two count of
    top-level tiles across, as every vanilla grid, and never one lowest-level tile), lowest and highest level.
    See: docs/fork/fo4_pipeline.md#lone-tile
    """
    top = max(level for level, *_ in found)
    xs, ys = [x for level, x, _, _ in found if level == top], [y for level, _, y, _ in found if level == top]
    across = (max(max(xs) - min(xs), max(ys) - min(ys)) + top) // top
    size = max(top * (1 << (across - 1).bit_length()), 2 * MIN_LEVEL)
    return struct.pack('<hhIII', min(xs), min(ys), size, MIN_LEVEL, top)


def read_tile(path: Path):
    """The pyffi data of the FNV tile at `path`."""
    data = NifFormat.Data()
    with open(path, 'rb') as f:
        data.read(f)
    return data


def _shaded(block) -> bool:
    """Whether shape `block` has a BSShaderPPLightingProperty (a tile's land)."""
    return any(isinstance(p, NifFormat.BSShaderPPLightingProperty) for p in block.get_properties())


def land_shape(data) -> tuple:
    """(positions, uvs, triangles) as arrays of FNV tile `data`'s (read_tile) land: its shaded shape (the others,
    with no properties, are the tile's LOD water).
    See: docs/fork/fo4_pipeline.md#terrain-lod
    """
    land = next(b for b in data.blocks if isinstance(b, NifFormat.NiTriShape) and _shaded(b))
    shape = land.data
    return (np.array([(v.x, v.y, v.z) for v in shape.vertices], float),
            np.array([(t.u, t.v) for t in shape.uv_sets[0]], float),
            np.array([(t.v_1, t.v_2, t.v_3) for t in shape.triangles], int))


def water_shape(data) -> tuple:
    """(positions, triangles) of FNV tile `data`'s (read_tile) LOD water, its unshaded shapes joined, in the tile's frame
    as the land's, without the skirts (walls with no area seen from above); only the vertices kept triangles use.
    See: docs/fork/fo4_pipeline.md#distant-water
    """
    pos, tris = [np.zeros((0, 3))], [np.zeros((0, 3), int)]
    for block in data.blocks:
        if isinstance(block, NifFormat.NiTriShape) and not _shaded(block) and block.data.num_triangles:
            tris.append(np.array([(t.v_1, t.v_2, t.v_3) for t in block.data.triangles], int) + sum(map(len, pos)))
            pos.append(np.array([(v.x, v.y, v.z) for v in block.data.vertices], float))
    pos, tris = np.concatenate(pos), np.concatenate(tris)
    used, tris = np.unique(tris[seen_area(pos, tris) != 0], return_inverse=True)
    return pos[used], tris.reshape(-1, 3)


def seen_area(pos: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Each of `tris`' signed area seen from above, twice over (positive facing up)."""
    a, b, c = pos[tris[:, 0], :2], pos[tris[:, 1], :2], pos[tris[:, 2], :2]
    return (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])


def without_skirts(pos: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """`tris` without FNV's skirts: a border vertex (on the tile's outer edge) under another at the same x, y
    hangs a skirt, and every triangle touching one goes.
    See: docs/fork/fo4_pipeline.md#terrain-lod
    """
    lo, hi = pos[:, :2].min(axis=0), pos[:, :2].max(axis=0)
    border = np.any((pos[:, :2] == lo) | (pos[:, :2] == hi), axis=1)
    top = {}
    for x, y, z in pos[border]:
        top[(x, y)] = max(top.get((x, y), z), z)
    skirt = border & np.array([z < top.get((x, y), z) for x, y, z in pos])
    return tris[~skirt[tris].any(axis=1)]


def tile_origin(pos: np.ndarray, path: Path) -> np.ndarray:
    """What to take from the tile at `path`'s land positions `pos` for its own frame (0 to level x CELL across):
    its south-west corner when every point lies in the tile's world square (authored in world coordinates, as
    Fallout 3's washmontop), else nothing.
    See: docs/fork/fo4_pipeline.md#terrain-lod-world-frame
    """
    level, x, y = map(int, TILE_RE.search(path.name).groups())
    corner = np.array([x * CELL, y * CELL, 0.0])
    inside = len(pos) and ((pos[:, :2] >= corner[:2]) & (pos[:, :2] <= corner[:2] + level * CELL)).all()
    return corner if inside and corner.any() else np.zeros(3)


def skirt_depth(level: int) -> int:
    """Vanilla's skirt depth at `level`: SKIRT_STEP per level step from level 4."""
    return SKIRT_STEP * (level.bit_length() - MIN_LEVEL.bit_length() + 1)


def border_edges(pos: np.ndarray, tris: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """[(a, b)] of `tris`' edges on the tile's outer edge (the square `lo` to `hi`), each as its triangle runs it
    (a to b); triangles with no area seen from above (strip stitches) give none.
    See: docs/fork/fo4_terrain_lod_plan.md#p0
    """
    tris = tris[seen_area(pos, tris) != 0]
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    a, b = pos[edges[:, 0], :2], pos[edges[:, 1], :2]
    side = ((a == lo) & (b == lo)) | ((a == hi) & (b == hi))
    return edges[side.any(axis=1) & np.any(a != b, axis=1)]


def with_skirts(pos: np.ndarray, uv: np.ndarray, tris: np.ndarray, level: int) -> tuple:
    """hang_skirts() of an FNV tile's land, its own skirts gone.
    See: docs/fork/fo4_terrain_lod_plan.md#p0
    """
    return hang_skirts(pos, uv, without_skirts(pos, tris), level, pos[:, :2].min(axis=0), pos[:, :2].max(axis=0), False)


def adaptive_skirt(pos: np.ndarray, hung: np.ndarray, level: int, lo: np.ndarray, hi: np.ndarray) -> float:
    """Skirt depth for border vertices `hung` on `lo`..`hi` at `level`: at least skirt_depth(level), extended up
    to MAX_SKIRT when any border side's cross-level midpoint chord deviation exceeds it."""
    base = float(skirt_depth(level))
    if not len(hung):
        return base
    pts, worst = pos[hung], 0.0
    for axis in (0, 1):
        for val in (lo[axis], hi[axis]):
            side = pts[pts[:, axis] == val]
            if len(side) >= 3:
                z = side[np.argsort(side[:, 1 - axis]), 2]
                worst = max(worst, float(np.abs(z[1:-1:2] - 0.5 * (z[:-2:2] + z[2::2])).max()))
    return min(float(MAX_SKIRT), max(base, worst))


def hang_skirts(pos: np.ndarray, uv: np.ndarray, tris: np.ndarray, level: int, lo: np.ndarray,
                hi: np.ndarray, adaptive: bool = True) -> tuple:
    """(positions, uvs, triangles) of a tile's land with vanilla's skirts: every point on the square `lo` to `hi`'s
    edge repeated adaptive_skirt() (or skirt_depth() when `adaptive` is False) below itself with its UV, each
    border edge closed down to it, facing out; only the vertices kept triangles use, in their order.
    See: docs/fork/fo4_terrain_lod_plan.md#p0
    """
    edges = border_edges(pos, tris, lo, hi)
    hung, index = np.unique(edges.ravel(), return_inverse=True)
    a, b = edges.T
    a2, b2 = len(pos) + index.reshape(-1, 2).T
    skirt = np.concatenate([np.stack([b, a, a2], axis=1), np.stack([b, a2, b2], axis=1)])
    used, tris = np.unique(np.concatenate([tris, skirt]), return_inverse=True)
    depth = adaptive_skirt(pos, hung, level, lo, hi) if adaptive else float(skirt_depth(level))
    pos = np.concatenate([pos, pos[hung] - (0, 0, depth)])
    return pos[used], np.concatenate([uv, uv[hung]])[used], tris.reshape(-1, 3)


def sea_floor(pos: np.ndarray, tris: np.ndarray, level: int) -> tuple:
    """(positions, uvs, triangles), laid out as FNV's, of the flat land under an all-water tile: FNV collapses such
    a tile's land `tris` onto one point of the water's surface, vanilla keeps a sheet SEA_DEPTH under it.
    See: docs/fork/fo4_pipeline.md#all-water-tiles
    """
    corner = np.array([(0, 0), (1, 0), (0, 1), (1, 1)], float)
    floor = np.full(4, pos[tris][..., 2].min() - SEA_DEPTH)
    return (np.column_stack([corner * level * CELL, floor]), np.column_stack([1 - corner[:, 0], corner[:, 1]]),
            np.array([(0, 1, 2), (1, 3, 2)]))


def z_shift(pos: np.ndarray, level: int) -> float:
    """World-unit Z offset (stored in shape translation) when `pos` exceeds Z_EXACT tile units; else 0.0."""
    if not len(pos) or float(np.abs(pos[:, 2]).max()) / level <= Z_EXACT:
        return 0.0
    step = level * 8.0
    return round(0.5 * (float(pos[:, 2].min()) + float(pos[:, 2].max())) / step) * step


def tile_units(pos: np.ndarray, tris: np.ndarray, level: int) -> tuple:
    """(half-float tile-unit positions, the triangles with area in them)."""
    local = (pos / level).astype(np.float16).astype(float)
    area = np.linalg.norm(np.cross(local[tris[:, 1]] - local[tris[:, 0]], local[tris[:, 2]] - local[tris[:, 0]]), axis=1)
    return local, tris[area > 0]


def _multi_bound_node(name: int, children: list, bound: int) -> bytes:
    """A BSMultiBoundNode named string `name` holding `children`, its multi-bound `bound`, culling 1."""
    head = F.BLOCKS['NiNode'][1]({'name': name, 'extra': [], 'controller': -1, 'flags': FLAGS,
                                  'translation': (0.0, 0.0, 0.0), 'rotation': (1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0),
                                  'scale': 1.0, 'collision': -1, 'children': children})
    return head + struct.pack('<iI', bound, 1)


def _shape(name: int, local: np.ndarray, tris: np.ndarray, level: int, shader: int, vertices: tuple,
           translation: tuple = (0.0, 0.0, 0.0)) -> dict:
    """A tile BSTriShape's fields: (vertex layout, vertex dicts) `vertices` at `local` positions (tile units)
    scaled by `level` and offset by world-unit `translation`."""
    lo, hi = local.min(axis=0), local.max(axis=0)
    return {'name': name, 'extra': [], 'controller': -1, 'flags': FLAGS, 'translation': translation,
            'rotation': (1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0), 'scale': float(level), 'collision': -1,
            'bound': (*(lo + hi) / 2, float(np.linalg.norm((hi - lo) / 2))), 'skin': -1, 'shader': shader,
            'alpha_property': -1, 'vertex_desc': vertices[0], 'triangles': [tuple(map(int, t)) for t in tris],
            'vertices': vertices[1]}


def _aabb(local: np.ndarray, level: int, z_offset: float = 0.0) -> bytes:
    """BSMultiBoundAABB of `local` at `level` plus world-unit `z_offset`."""
    lo, hi = local.min(axis=0), local.max(axis=0)
    return struct.pack('<6f', *((lo + hi) / 2 * level + (0.0, 0.0, z_offset)), *((hi - lo) / 2 * level))


def by_cell(local: np.ndarray, tris: np.ndarray, level: int) -> tuple:
    """(`tris` ordered by segment, triangles per segment): one per cell (module notes).
    See: docs/fork/fo4_pipeline.md#distant-water
    """
    cell = np.clip(local[tris].mean(axis=1)[:, :2] * level // 4096, 0, SEGMENT_CELLS - 1).astype(int)
    segment = cell[:, 0] * SEGMENT_CELLS + cell[:, 1]
    return tris[np.argsort(segment, kind='stable')], np.bincount(segment, minlength=SEGMENT_CELLS ** 2)


def segments(counts: np.ndarray) -> bytes:
    """A BSSubIndexTriShape trailer of segments of `counts` triangles; an empty one starts at 0.
    See: docs/fork/fo4_pipeline.md#distant-water
    """
    starts = np.concatenate([[0], np.cumsum(counts)[:-1]]) * 3
    out = struct.pack('<3I', int(counts.sum()), len(counts), len(counts))
    return out + b''.join(struct.pack('<4I', int(s) if n else 0, int(n), NO_PARENT, 0) for s, n in zip(starts, counts))


def _water_blocks_from_mesh(pos: np.ndarray, tris: np.ndarray, level: int, first: int) -> list:
    """The WATER node's blocks (node, shape, effect shader, multi-bound, AABB) at block `first` from tile-frame
    water (`pos`, `tris`); [] when empty. Level 4's shape is cut into segments by cell."""
    if not len(tris):
        return []
    shift = z_shift(pos, level)
    local, tris = tile_units(pos - (0.0, 0.0, shift), tris, level)
    if not len(tris):
        return []
    used, tris = np.unique(tris, return_inverse=True)
    local, tris = local[used], tris.reshape(-1, 3)
    if level == MIN_LEVEL:
        tris, counts = by_cell(local, tris, level)
    fields = _shape(2, local, tris, level, first + 2, (WATER_DESC, [{'position': tuple(p), 'bitangent_x': 0}
                                                                    for p in local]), (0.0, 0.0, shift))
    shape = ('BSSubIndexTriShape', pack_tri_shape(fields) + segments(counts)) if level == MIN_LEVEL \
        else ('BSTriShape', fields)
    return [('BSMultiBoundNode', _multi_bound_node(3, [first + 1], first + 3)), shape,
            ('BSEffectShaderProperty', dict(WATER_SHADER)), ('BSMultiBound', struct.pack('<i', first + 4)),
            ('BSMultiBoundAABB', _aabb(local, level, shift))]


def _water_blocks(data, level: int, first: int, origin: np.ndarray) -> list:
    """WATER blocks of FNV tile `data` at `first`, less `origin`."""
    pos, tris = water_shape(data)
    return _water_blocks_from_mesh(pos - origin, tris, level, first)


def btr(path: Path, level: int, textures: tuple) -> bytes:
    """The .btr of the FNV tile at `path` of `level`, textured by (diffuse, normal) Data paths (_tile())."""
    data = read_tile(path)
    pos, uv, tris = land_shape(data)
    origin = tile_origin(pos, path)
    pos = pos - origin
    if not seen_area(pos, tris).any():
        pos, uv, tris = sea_floor(pos, tris, level)
    pos, uv, tris = with_skirts(pos, uv, tris, level)
    shift = z_shift(pos, level)
    local, tris = tile_units(pos - (0.0, 0.0, shift), tris, level)
    return _tile(local, 1 - uv, tris, level, textures, _water_blocks(data, level, 4, origin), shift)


def land_btr(heights: np.ndarray, level: int, textures: tuple, path: 'Path | None',
             water_mesh: 'tuple | None' = None, budget: int = 0) -> bytes:
    """The .btr of a level-`level` tile built from its land grid `heights` (terrain_land.tile_heights) at
    triangle `budget`, with water from FNV tile `path` when given or from synthesized `water_mesh`.
    See: docs/fork/fo4_terrain_lod_plan.md#p2
    """
    pos, tris = terrain_land.tile_mesh(heights, level, budget)
    span = level * CELL
    uv = np.stack([pos[:, 0], span - pos[:, 1]], axis=1) / span
    pos, uv, tris = hang_skirts(pos, uv, tris, level, np.zeros(2), np.full(2, span))
    shift = z_shift(pos, level)
    local, tris = tile_units(pos - (0.0, 0.0, shift), tris, level)
    water = []
    if path:
        data = read_tile(path)
        water = _water_blocks(data, level, 4, tile_origin(land_shape(data)[0], path))
    elif water_mesh is not None:
        water = _water_blocks_from_mesh(*water_mesh, level, 4)
    return _tile(local, uv, tris, level, textures, water, shift)


def _tile(local: np.ndarray, uv: np.ndarray, tris: np.ndarray, level: int, textures: tuple, water: list,
          z_offset: float = 0.0) -> bytes:
    """The .btr of land `local` (tile units) with `uv` and `tris` at `level` and world-unit `z_offset`, textured
    by (diffuse, normal) Data paths, then the WATER node's blocks `water` when any, in vanilla's block order."""
    nif = F.NifFile(strings=['chunk', 'Land', ''] + ['WATER'] * bool(water))
    land = _shape(1, local, tris, level, 2, (VERTEX_DESC, [{'position': tuple(p), 'bitangent_x': 0, 'uv': tuple(t)}
                                                           for p, t in zip(local, uv)]), (0.0, 0.0, z_offset))
    bound = 4 + len(water)
    nif.blocks = [('BSMultiBoundNode', _multi_bound_node(0, [1] + [4] * bool(water), bound)), ('BSTriShape', land),
                  ('BSLightingShaderProperty', {**SHADER, 'shader_type': SHADER_LOD_LAND, 'name': 2, 'texture_set': 3,
                                                'root_material': 2}),
                  ('BSShaderTextureSet', {'textures': [*textures] + [''] * 8}), *water,
                  ('BSMultiBound', struct.pack('<i', bound + 1)), ('BSMultiBoundAABB', _aabb(local, level, z_offset))]
    return F.write(nif)


def lod_texture(source: Path, target: Path, normals: bool) -> None:
    """FNV LOD texture `source` in FO4's layout, as BC1 with mips at `target`.
    See: docs/fork/fo4_facegen_plan.md#own-dds-encoder
    """
    rgba = np.asarray(Image.open(source).convert('RGBA'))[::-1, ::-1]
    rgba = rgba[:, :, [0, 2, 1, 3]] if normals else rgba
    target.write_bytes(encode(np.ascontiguousarray(rgba), BC1))


def _signature(path: Path) -> str:
    """VERSION and `path`'s size and time: a texture's signature."""
    stat = path.stat()
    return f'terrain lod {VERSION} {stat.st_size} {stat.st_mtime_ns}'


def _ltex_file(export_dir: Path, icon: str) -> 'Path | None':
    """Resolved file of LTEX `icon` (ltex_diffuse_rel), or None."""
    rel = ltex_diffuse_rel(export_dir, icon)
    return export_file(export_dir, rel.replace('\\', '/')) if rel else None


def ltex_paths(export_dir: Path) -> dict:
    """{LTEX FormID ('' for the default): texture file} of `export_dir`, falling back to DEFAULT_LAND_TEXTURE."""
    default = _ltex_file(export_dir, DEFAULT_LAND_TEXTURE)
    if default is None:
        return {}
    out = {'': default}
    for rec in export_records(export_dir, 'LTEX'):
        icon = rec.get('ICON', '')
        out[rec['FormID']] = (_ltex_file(export_dir, icon) if icon else None) or default
    return out


def _used_textures(mixes: dict) -> set:
    """Every LTEX FormID appearing in `mixes` plus the default ('')."""
    used = {''}
    for quads in mixes.values():
        for entries in quads.values():
            used.update(entries if isinstance(entries, dict) else (tex for tex, _ in entries))
    return used


def _normal_for_diffuse(export_dir: Path, path: Path) -> 'Path | None':
    """Overlay-resolved or sibling `_n.dds` normal map for diffuse `path`, or None."""
    low = str(path).replace('\\', '/').lower()
    marker = '/textures/'
    if marker in low:
        found = ltex_normal_rel(export_dir, low[low.rfind(marker) + 1:].replace('/', '\\'))
        if found:
            return export_file(export_dir, found.replace('\\', '/'))
    stems = (path.stem, path.stem[:-2]) if path.stem.lower().endswith('_d') else (path.stem,)
    for stem in stems:
        cand = path.with_name(f'{stem}_n.dds')
        if cand.is_file():
            return cand
    return None


def _load_normal_palette(export_dir: Path, used: set, paths: dict, norm_halves: set) -> tuple:
    """(normal_palette, flat_normal, normal_digests) tiled at `norm_halves` for LTEX micro-normal blending."""
    palette = {h: {} for h in norm_halves}
    flat = {h: np.zeros((h, h, 2), np.float32) for h in norm_halves}
    digests, by_file = {}, {}
    for tex_id in used:
        npath = _normal_for_diffuse(export_dir, paths.get(tex_id, paths['']))
        if npath is None:
            digests[tex_id] = 'flat'
            for half in norm_halves:
                palette[half][tex_id] = flat[half]
            continue
        if npath not in by_file:
            raw = npath.read_bytes()
            rgb = np.asarray(Image.open(io.BytesIO(raw)).convert('RGB'))
            by_file[npath] = (hashlib.sha1(raw).hexdigest()[:16],
                              {h: terrain_land.tiled_normal(rgb, h) for h in norm_halves})
        digests[tex_id], tiled = by_file[npath]
        for half, arr in tiled.items():
            palette[half][tex_id] = arr
    return palette, flat, digests


def diffuse_state(export_dir: Path, ground: tuple, levels: set,
                  cfg: 'terrain_land.LodPreset | None' = None) -> 'dict | None':
    """Preloaded LAND texture shares, VCLRs, tiled quadrant diffuse/micro-normal palettes and content digests for
    diffuse_plan() and normal_plan(), or None when `ground` has no cells or no landscape textures can be read.
    See: docs/fork/fo4_terrain_lod_plan.md#p3
    """
    if not ground or not ground[0] or not levels:
        return None
    paths = ground[3] if len(ground) > 3 and ground[3] else ltex_paths(export_dir)
    if '' not in paths:
        return None
    cfg = cfg or terrain_land.preset()
    cells, land = ground[:2]
    mixes = ground[2] if len(ground) > 2 and ground[2] else {
        grid: quadrant_mix(land[cell['FormID']]) for grid, cell in cells.items() if cell['FormID'] in land}
    vclrs = terrain_land.cell_vclr(cells, land)
    halves = {cfg.diffuse_for(lv) // (2 * lv) for lv in levels}
    used = _used_textures(mixes)
    palette, digests, by_file = {h: {} for h in halves}, {}, {}
    for tex_id in used:
        path = paths.get(tex_id, paths[''])
        if path not in by_file:
            raw = path.read_bytes()
            rgb = np.asarray(Image.open(io.BytesIO(raw)).convert('RGB'))
            by_file[path] = (hashlib.sha1(raw).hexdigest()[:16],
                             {h: terrain_land.tiled_texture(rgb, h) for h in halves})
        digests[tex_id], tiled = by_file[path]
        for half, arr in tiled.items():
            palette[half][tex_id] = arr
    norm_halves = {cfg.normal_for(lv) // (2 * lv) for lv in levels if cfg.micro_for(lv) > 0.0}
    n_pal, flat, n_dig = _load_normal_palette(export_dir, used, paths, norm_halves) if norm_halves else ({}, {}, {})
    return {'mixes': mixes, 'vclrs': vclrs, 'palette': palette, 'digests': digests, 'default_digest': digests[''],
            'normal_palette': n_pal, 'flat_normal': flat, 'normal_digests': n_dig,
            'default_normal_digest': n_dig.get('', 'flat')}


def _hash_cell(digest, state: dict, cell: tuple, offset: tuple, include_vclr: bool = True,
               digests_key: str = 'digests', default_key: str = 'default_digest') -> None:
    """Update `digest` with `cell`'s texture mixes (and optional VCLR) at tile-relative `offset`."""
    quads = state['mixes'].get(cell)
    if quads:
        digest.update(struct.pack('<2i', *offset))
        table, fallback = state[digests_key], state[default_key]
        for quad in range(4):
            entries = quads.get(quad, ())
            items = sorted(entries.items()) if isinstance(entries, dict) else entries
            for tex_id, shares in items:
                digest.update(f'{quad}:{tex_id}:{table.get(tex_id, fallback)}\0'.encode())
                digest.update(np.asarray(shares, np.float32).tobytes())
    vclr = state['vclrs'].get(cell) if include_vclr else None
    if vclr is not None:
        digest.update(b'V')
        digest.update(vclr.tobytes())


def _diffuse_signature(state: dict, level: int, x: int, y: int, size: int) -> str:
    """Content signature of one LAND-built tile's diffuse: its cells' mixes, VCLRs and texture file digests."""
    digest = hashlib.sha1(f'terrain lod diffuse {VERSION} {level} {size} {state["default_digest"]}'.encode())
    for cx in range(x, x + level):
        for cy in range(y, y + level):
            _hash_cell(digest, state, (cx, cy), (cx - x, cy - y))
    return f'terrain lod diffuse {VERSION} {digest.hexdigest()}'


def _micro_signature(state: dict, level: int, x: int, y: int, size: int, strength: float) -> str:
    """Content signature of one tile's LTEX micro-normal mix at `size` and `strength`."""
    digest = hashlib.sha1(f'micro {level} {size} {strength:.4f} {state["default_normal_digest"]}'.encode())
    for cx in range(x, x + level):
        for cy in range(y, y + level):
            _hash_cell(digest, state, (cx, cy), (cx - x, cy - y), False, 'normal_digests', 'default_normal_digest')
    return digest.hexdigest()


def diffuse_plan(heights: dict, state: 'dict | None', tile: tuple, diffuse: 'Path | None',
                 size: int = 0) -> tuple:
    """The stage_texture plan of `tile`'s diffuse map: composited from its cells' LAND (terrain_land.diffuse_map)
    when it has land in `heights` and `state` is ready, else FNV's `diffuse` in FO4's layout (or flat grey if none).
    See: docs/fork/fo4_terrain_lod_plan.md#p3
    """
    level, x, y, _ = tile
    size = size or terrain_land.diffuse_size(level)
    if not state or not terrain_land.has_land(heights, level, x, y):
        if diffuse is None:
            return f'terrain lod flat {VERSION} {size}', lambda t: t.write_bytes(
                encode(np.full((size, size, 4), (128, 128, 128, 255), np.uint8), BC1))
        return _signature(diffuse), lambda t: lod_texture(diffuse, t, False)
    half = size // (2 * level)
    textures = state['palette'][half]
    signature = _diffuse_signature(state, level, x, y, size)
    return signature, lambda t: t.write_bytes(encode(
        terrain_land.diffuse_map(state['mixes'], state['vclrs'], textures, textures[''], level, x, y, size), BC1))


def world_land_height(export_dir: Path, world: str) -> 'float | None':
    """Default land height of `world` (WRLD DNAM), or None when it uses its parent's land (PNAM bit 0).
    See: docs/fork/fo4_terrain_lod_plan.md#p1
    """
    rec = next((r for r in export_records(export_dir, 'WRLD') if r.get('EditorID') == world), None)
    if rec is None or int(rec.get('PNAM.Flags', 0)) & USE_PARENT_LAND:
        return None
    return float(rec.get('DNAM.DefaultLandHeight', DEFAULT_LAND_HEIGHT))


def world_water_height(export_dir: Path, world: str) -> float:
    """Default water height of `world` (WRLD DNAM), or 0.0 when omitted."""
    rec = next((r for r in export_records(export_dir, 'WRLD') if r.get('EditorID') == world), None)
    return float(rec.get('DNAM.DefaultWaterHeight', 0.0)) if rec else 0.0


def _texture_jobs(export_dir: Path, world: str, fo4_world: str, tile: tuple, heights: dict,
                  state: 'dict | None' = None, default: float = np.nan,
                  cfg: 'terrain_land.LodPreset | None' = None) -> list:
    """[(rel under Textures, plan)] of one tile's diffuse and normal map (stage_texture plans), both from the land
    when `heights` and `state` cover the tile; sized and micro-normal blended per `cfg`."""
    level, x, y, path = tile
    cfg = cfg or terrain_land.preset()
    low = world.lower()
    name = f'{low}.n.level{level}.x{x}.y{y}.dds'
    stem = f'Terrain\\{fo4_world}\\{fo4_world}.{level}.{x}.{y}'
    diffuse = export_file(export_dir, 'textures', 'landscape', 'lod', low, 'diffuse', name) if path else None
    normals = export_file(export_dir, 'textures', 'landscape', 'lod', low, 'normals', name) if path else None
    dsize, nsize, strength = cfg.diffuse_for(level), cfg.normal_for(level), cfg.micro_for(level)
    return [(f'{stem}.dds', lambda: diffuse_plan(heights, state, tile, diffuse, dsize)),
            (f'{stem}_msn.dds', lambda: normal_plan(heights, tile, normals, default, state, nsize, strength))]


def normal_plan(heights: dict, tile: tuple, normals: 'Path | None', default: float = np.nan,
                state: 'dict | None' = None, size: int = 0, strength: float = 0.0) -> tuple:
    """The stage_texture plan of `tile`'s normal map: from its land in `heights` (terrain_land.normal_map, with
    optional LTEX micro-normals when `state` and `strength` > 0) when it has land, else FNV's `normals`.
    See: docs/fork/fo4_terrain_lod_plan.md#p3
    """
    level, x, y, _ = tile
    if not heights or not terrain_land.has_land(heights, level, x, y):
        return _signature(normals), lambda t: lod_texture(normals, t, True)
    size = size or terrain_land.NORMAL_SIZE
    land = terrain_land.tile_heights(heights, level, x, y, 1, default)
    land_hash = hashlib.sha1(land.tobytes()).hexdigest()
    half = size // (2 * level)
    use_micro = bool(state and strength > 0.0 and half in state.get('normal_palette', {}))
    if use_micro:
        micro_sig = _micro_signature(state, level, x, y, size, strength)
        signature = f'terrain lod land {VERSION} {size} {land_hash} {micro_sig}'

        def _write_micro(target: Path) -> None:
            """Composite micro-normals and encode the blended model-space normal map."""
            micro = terrain_land.micro_normal_map(state['mixes'], state['normal_palette'][half],
                                                  state['flat_normal'][half], level, x, y, size)
            target.write_bytes(encode(terrain_land.normal_map(land, size, micro, strength), BC1))
        return signature, _write_micro
    tag = f'{VERSION}' if size == terrain_land.NORMAL_SIZE else f'{VERSION} {size}'
    signature = f'terrain lod land {tag} {land_hash}'
    return signature, lambda t: t.write_bytes(encode(terrain_land.normal_map(land, size), BC1))


def made(heights: dict, level: int, x: int, y: int, path: 'Path | None', names: tuple,
         default: float = np.nan, water_mesh: 'tuple | None' = None, budget: int = 0) -> bytes:
    """The work-cached .btr of tile (level, x, y) textured by `names`: land from `heights` at triangle `budget`
    (with FNV `path` water or synthesized `water_mesh`) when the tile has land, else FNV tile `path`.
    See: docs/fork/fo4_terrain_lod_plan.md#p4
    """
    if heights and terrain_land.has_land(heights, level, x, y):
        grid = terrain_land.tile_heights(heights, level, x, y, default=default)
        water_key = (path.read_bytes() if path else
                     ((water_mesh[0].tobytes(), water_mesh[1].tobytes()) if water_mesh is not None else b''))
        key = ('land', grid.tobytes(), water_key, level, names, budget)
        return cached(SITE, __name__, key, lambda: land_btr(grid, level, names, path, water_mesh, budget))
    return cached(SITE, __name__, (path.read_bytes(), level, names), lambda: btr(path, level, names))


def ground_heights(ground: tuple) -> dict:
    """Filled heights of `ground` when it holds cells and land, else {}."""
    return terrain_land.filled(terrain_land.cell_heights(*ground[:2])) if ground and ground[0] and ground[1] else {}


def _write_btr(meshes: Path, fo4_world: str, tile: tuple, heights: dict, cells: dict, default: float,
               default_water: float, budget: int = 0) -> None:
    """Write one tile's .btr into `meshes`, synthesizing XCLW water when `tile` has no FNV .nif."""
    level, x, y, path = tile
    stem = f'Data\\Textures\\Terrain\\{fo4_world}\\{fo4_world}.{level}.{x}.{y}'
    names = (f'{stem}.dds', f'{stem}_msn.dds')
    water_mesh = terrain_land.cell_water(heights, cells, default_water, level, x, y) if path is None else None
    (meshes / f'{fo4_world}.{level}.{x}.{y}.btr').write_bytes(
        made(heights, level, x, y, path, names, default, water_mesh, budget))


def write(export_dir: Path, data_dir: Path, world: str, fo4_world: str, ground: tuple = ({}, {}),
          quality: 'str | terrain_land.LodPreset' = terrain_land.DEFAULT_PRESET) -> int:
    """Write FNV worldspace `world`'s terrain LOD as FO4 worldspace EditorID `fo4_world`'s into `data_dir`
    using LOD `quality` preset (vanilla, high or ultra); the tile count, 0 when neither prebuilt tiles nor LAND
    exist. `ground` is (grid cells, {CELL FormID: LAND}[, mixes[, ltex paths]])."""
    cfg = quality if isinstance(quality, terrain_land.LodPreset) else terrain_land.preset(quality)
    default = world_land_height(export_dir, world)
    heights = ground_heights(ground) if default is not None else {}
    found = tiles(export_dir, world) or (terrain_land.synth_tiles(heights) if heights else [])
    if not found:
        return 0
    meshes = Path(data_dir) / 'Meshes' / 'Terrain' / fo4_world
    meshes.mkdir(parents=True, exist_ok=True)
    settings = Path(data_dir) / 'LODSettings' / f'{fo4_world}.lod'
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_bytes(lod_settings(found))
    state = diffuse_state(export_dir, ground, {level for level, *_ in found}, cfg) if heights else None
    jobs = [job for tile in found for job in _texture_jobs(export_dir, world, fo4_world, tile, heights, state,
                                                           default, cfg)]
    stage_texture(data_dir, *jobs[0])
    with ThreadPoolExecutor(profile_cores()) as pool:
        list(pool.map(lambda job: stage_texture(data_dir, *job), jobs[1:]))
    cells, default_water = (ground[0] if ground else {}), world_water_height(export_dir, world)
    _write_btr(meshes, fo4_world, found[0], heights, cells, default, default_water, cfg.budget_for(found[0][0]))
    with ThreadPoolExecutor(profile_cores()) as pool:
        list(pool.map(lambda t: _write_btr(meshes, fo4_world, t, heights, cells, default, default_water,
                                           cfg.budget_for(t[0])), found[1:]))
    return len(found)
