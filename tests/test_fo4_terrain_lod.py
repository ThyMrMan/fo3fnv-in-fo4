"""FNV's prebuilt terrain LOD as FO4's: the LOD settings file and a converted tile."""

import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from fo4_import.nif import file as F
from fo4_import.nif.blocks import Reader, read_tri_shape
from fo4_import.spike import exterior as EX
from fo4_import.spike import terrain_lod as T

TILE = Path('export/FalloutNV.esm/meshes/landscape/lod/wastelandnv/wastelandnv.level16.x0.y0.nif')
#: The Lake Mead tile west of The Fort: water 3,825 vertices with its skirts, land 1,773.
LAKE_MEAD = TILE.with_name('wastelandnv.level4.x28.y12.nif')
#: Vanilla Commonwealth level-4 tile blocks after the land's texture set (commonwealth.4.-12.-12.btr).
WATER_NODE = ['BSMultiBoundNode', 'BSSubIndexTriShape', 'BSEffectShaderProperty', 'BSMultiBound', 'BSMultiBoundAABB',
              'BSMultiBound', 'BSMultiBoundAABB']


def test_lod_settings_name_the_grid_from_the_top_level_tiles():
    """South-west cell and size come from the highest level's tiles; levels 4 to it."""
    found = [(32, x, y, None) for x in (-64, -32, 0, 32) for y in (-64, -32, 0, 32)] + [(4, -64, -64, None)]
    assert struct.unpack('<hhIII', T.lod_settings(found)) == (-64, -64, 128, 4, 32)


def test_lod_settings_round_the_grid_to_a_power_of_two_top_tiles_across():
    """Freeside's 3 level-8 tiles across give a 32-cell grid (4 across)."""
    found = [(8, x, y, None) for x in (-10, -2, 6) for y in (-8, 0, 8)]
    assert struct.unpack('<hhIII', T.lod_settings(found)) == (-10, -8, 32, 4, 8)


def test_lod_settings_never_name_one_lowest_level_tile():
    """One level-4 tile gets an 8-cell grid; one level-16 tile keeps its size."""
    assert struct.unpack('<hhIII', T.lod_settings([(4, 8, -16, None)])) == (8, -16, 8, 4, 4)
    assert struct.unpack('<hhIII', T.lod_settings([(16, 0, -16, None), (4, 0, -16, None)])) == (0, -16, 16, 4, 16)


def test_a_tile_missing_a_texture_is_left_out(tmp_path):
    """Lucky38World ships tile meshes with no textures: a tile counts only with both its diffuse and normals."""
    meshes, textures = tmp_path / 'meshes/landscape/lod/w', tmp_path / 'textures/landscape/lod/w'
    for kind in ('diffuse', 'normals'):
        (textures / kind).mkdir(parents=True)
    meshes.mkdir(parents=True)
    for x in (0, 4):
        (meshes / f'w.level4.x{x}.y0.nif').write_bytes(b'')
    for kind in ('diffuse', 'normals'):
        (textures / kind / 'w.n.level4.x0.y0.dds').write_bytes(b'')
    (textures / 'diffuse' / 'w.n.level4.x4.y0.dds').write_bytes(b'')
    assert [(level, x, y) for level, x, y, _ in T.tiles(tmp_path, 'W')] == [(4, 0, 0)]


def grid(n: int, size: float) -> tuple:
    """(positions, uvs, triangles) of an n × n point tile `size` across, heights x + 2y, triangles facing up."""
    xs, ys = np.meshgrid(np.linspace(0, size, n), np.linspace(0, size, n), indexing='ij')
    pos = np.stack([xs.ravel(), ys.ravel(), (xs + 2 * ys).ravel()], axis=1)
    at = np.arange(n * n).reshape(n, n)
    a, b, c, d = at[:-1, :-1].ravel(), at[1:, :-1].ravel(), at[1:, 1:].ravel(), at[:-1, 1:].ravel()
    tris = np.concatenate([np.stack([a, b, c], axis=1), np.stack([a, c, d], axis=1)])
    return pos, pos[:, :2] / size, tris


def normals(pos: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Each triangle's (unnormalised) normal."""
    return np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])


def test_skirts_are_vanilla_s_depth_per_level():
    """1,000 units per level step from level 4, as the Commonwealth's tiles."""
    assert [T.skirt_depth(level) for level in (4, 8, 16, 32)] == [1000, 2000, 3000, 4000]


def test_fnv_skirts_give_way_to_vanilla_depth_ones_facing_out():
    """FNV's -14,098 skirt goes; each border point is repeated skirt_depth below with its UV, and each border edge
    closes down to them in two triangles facing away from the tile; the surface is untouched."""
    pos, uv, tris = grid(5, 16384.0)
    border = np.nonzero(np.any((pos[:, :2] == 0) | (pos[:, :2] == 16384), axis=1))[0]
    fnv = np.concatenate([pos, pos[border] * (1, 1, 0) - (0, 0, 14098)])
    fnv_tris = np.concatenate([tris, [[border[0], border[1], len(pos)]]])
    out, out_uv, out_tris = T.with_skirts(fnv, np.concatenate([uv, uv[border]]), fnv_tris, 8)
    assert (out[:len(pos)] == pos).all() and out_tris[:len(tris)].tolist() == tris.tolist()
    low = out[len(pos):]
    assert len(low) == len(border) == 16 and len(out_tris) - len(tris) == 2 * 16
    assert set(map(tuple, low[:, :2])) == set(map(tuple, pos[border, :2]))
    top ={tuple(p[:2]): (p[2], t) for p, t in zip(pos, uv)}
    assert all(top[tuple(p[:2])][0] - p[2] == 2000 and (top[tuple(p[:2])][1] == t).all()
               for p, t in zip(low, out_uv[len(pos):]))
    skirt = out_tris[len(tris):]
    facing = normals(out, skirt)[:, :2] * (out[skirt].mean(axis=1)[:, :2] - 8192)
    assert (facing.sum(axis=1) > 0).all() and (normals(out, skirt)[:, 2] == 0).all()


def test_strip_stitches_hang_no_skirt():
    """A strip's zero-area stitch on a border edge hangs no second skirt."""
    pos, uv, tris = grid(3, 100.0)
    stitched = np.concatenate([tris, [[0, 3, 0]]])
    assert len(T.with_skirts(pos, uv, stitched, 4)[2]) == len(T.with_skirts(pos, uv, tris, 4)[2]) + 1


@pytest.mark.skipif(not TILE.exists(), reason='needs the FalloutNV.esm export')
def test_a_tile_becomes_one_scaled_land_shape_facing_up():
    """The land shape is scaled by its level with positions in tile units, drops the strips' zero-area stitches,
    its surface faces up like vanilla's (over 90%) over walls hanging 3,000 units at level 16, lays UVs out as
    vanilla (u = x, v = 1 - y) and names its two textures."""
    nif = F.read(T.btr(TILE, 16, ('d.dds', 'n_msn.dds')))
    assert [k for k, _ in nif.blocks] == ['BSMultiBoundNode', 'BSTriShape', 'BSLightingShaderProperty',
                                          'BSShaderTextureSet', WATER_NODE[0], 'BSTriShape', *WATER_NODE[2:]]
    shape = nif.blocks[1][1]
    pos = np.array([v['position'] for v in shape['vertices']], float)
    tris = np.array(shape['triangles'])
    normal = normals(pos, tris)
    assert shape['scale'] == 16.0 and pos[:, :2].min() == 0 and pos[:, :2].max() == 4096
    edge = (pos[:, :2] == 0) | (pos[:, :2] == 4096)
    wall = (edge[tris[:, 0]] & edge[tris[:, 1]] & edge[tris[:, 2]]).any(axis=1)
    assert np.linalg.norm(normal, axis=1).min() > 0 and (normal[~wall, 2] > 0).mean() > 0.9
    walls = pos[tris[wall]].reshape(-1, 3)
    heights = {}
    for x, y, z in walls:
        heights.setdefault((x, y), []).append(z)
    assert all(abs(max(z) - min(z) - 3000 / 16) < 0.5 for z in heights.values())
    uv = np.array([v['uv'] for v in shape['vertices']], float)
    assert np.abs(uv - np.stack([pos[:, 0] / 4096, 1 - pos[:, 1] / 4096], axis=1)).max() < 1e-3
    assert nif.blocks[2][1]['shader_type'] == 18 and nif.blocks[3][1]['textures'][:2] == ['d.dds', 'n_msn.dds']


def test_a_tile_built_from_land_has_today_s_layout_uvs_and_skirts():
    """Land, lighting shader and texture set, then the multi-bound, as an FNV tile without water; positions 0 to
    4,096 tile units at scale 8, UVs u = x, v = 1 - y, every border point hung 2,000 units at level 8."""
    rng = np.random.default_rng(2)
    heights = {(x, y): rng.uniform(0, 3000, (33, 33)) for x in range(8) for y in range(8)}
    grid = T.terrain_land.tile_heights(heights, 8, 0, 0)
    nif = F.read(T.land_btr(grid, 8, ('d.dds', 'n_msn.dds'), None))
    assert [k for k, _ in nif.blocks] == ['BSMultiBoundNode', 'BSTriShape', 'BSLightingShaderProperty',
                                          'BSShaderTextureSet', 'BSMultiBound', 'BSMultiBoundAABB']
    shape = nif.blocks[1][1]
    pos = np.array([v['position'] for v in shape['vertices']], float)
    uv = np.array([v['uv'] for v in shape['vertices']], float)
    assert shape['scale'] == 8.0 and pos[:, :2].min() == 0 and pos[:, :2].max() == 4096
    assert np.abs(uv - np.stack([pos[:, 0] / 4096, 1 - pos[:, 1] / 4096], axis=1)).max() < 1e-3
    border = np.any((pos[:, :2] == 0) | (pos[:, :2] == 4096), axis=1)
    columns = {}
    for p in pos[border]:
        columns.setdefault(tuple(p[:2]), []).append(p[2])
    assert len(columns) == 4 * 32 and all(len(z) == 2 and max(z) - min(z) >= 249 for z in columns.values())
    depths = [max(z) - min(z) for z in columns.values()]
    assert max(depths) - min(depths) < 2


def test_a_tile_in_world_coordinates_moves_to_its_own_frame():
    """A tile whose land lies in its world square (Fallout 3's washmontop) loses its corner; one in its own frame,
    or at the origin, keeps its positions."""
    pos = grid(3, 16384.0)[0]
    path = Path('w.level4.x60.y-24.nif')
    world = pos + (60 * 4096, -24 * 4096, 0)
    assert T.tile_origin(world, path).tolist() == [60 * 4096, -24 * 4096, 0]
    assert T.tile_origin(pos, path).tolist() == [0, 0, 0]
    assert T.tile_origin(pos, Path('w.level4.x0.y0.nif')).tolist() == [0, 0, 0]


#: Fallout 3's farthest washmontop tile, its land in world coordinates (x 262,144 to 278,528).
WASHMONTOP = [t for t in T.tiles(Path('export/Fallout3.esm'), 'washmontop') if t[:3] == (4, 64, -25)]


@pytest.mark.skipif(not WASHMONTOP, reason='needs the Fallout3.esm export')
def test_washmontop_s_far_tile_lands_in_vanilla_s_tile_units():
    """Its land comes out finite and 0 to 4,096, as vanilla's tiles."""
    shape = F.read(T.btr(WASHMONTOP[0][3], 4, ('d.dds', 'n_msn.dds'))).blocks[1][1]
    pos = np.array([v['position'] for v in shape['vertices']], float)
    assert np.isfinite(pos).all() and pos[:, :2].min() == 0 and pos[:, :2].max() == 4096


def test_an_all_water_tile_keeps_flat_land_under_its_water():
    """FNV's all-water land, every triangle collapsed onto one point of the water, becomes a sheet facing up over the
    whole tile 450 under it, with skirts and the tile's UVs: never a shape with no triangles."""
    pos, tris = np.array([(0, 0, -1700), (16384, 16384, -14098)], float), np.zeros((4, 3), int)
    pos, uv, tris = T.sea_floor(pos, tris, 4)
    assert (T.seen_area(pos, tris) > 0).all() and T.seen_area(pos, tris).sum() == 2 * 16384 ** 2
    assert set(pos[:, 2]) == {-2150.0} and np.allclose(uv, np.stack([1 - pos[:, 0] / 16384, pos[:, 1] / 16384], axis=1))
    pos, _, tris = T.with_skirts(pos, uv, tris, 4)
    assert len(tris) == 10 and set(pos[:, 2]) == {-2150.0, -3150.0}


def test_a_shape_without_triangles_carries_no_vertex_data():
    """No triangles: no vertices either, so the data size is 0."""
    vertex = {'position': (0.0, 0.0, 0.0), 'bitangent_x': 0, 'uv': (0.0, 0.0)}
    fields = T._shape(1, np.zeros((1, 3)), np.zeros((0, 3), int), 4, 2, (T.VERTEX_DESC, [vertex]))
    assert struct.unpack('<IHI', T.pack_tri_shape(fields)[-10:]) == (0, 0, 0)


def test_segments_trailer_is_vanilla_s():
    """16 segments, start index 3 x the first triangle, an empty segment at 0, no parent (commonwealth.4.-12.-16)."""
    counts = np.zeros(16, int)
    counts[[3, 7, 8]] = 2
    trailer = T.segments(counts)
    assert struct.unpack_from('<3I', trailer) == (6, 16, 16) and len(trailer) == 12 + 16 * 16
    rows = [struct.unpack_from('<4I', trailer, 12 + 16 * j) for j in range(16)]
    assert rows[3] == (0, 2, T.NO_PARENT, 0) and rows[7] == (6, 2, T.NO_PARENT, 0) and rows[8][:2] == (12, 2)
    assert rows[0] == (0, 0, T.NO_PARENT, 0)


def test_by_cell_orders_triangles_by_the_cell_holding_their_centre():
    """Segment x * 4 + y of the level-4 tile's 4 x 4 cells (1,024 tile units each); edges clamp to the tile."""
    local = np.array([(0, 0, 0), (10, 0, 0), (0, 10, 0), (3000, 1100, 0), (3010, 1100, 0), (3000, 1110, 0),
                      (4100, 4100, 0), (4110, 4100, 0), (4100, 4110, 0)], float)
    tris, counts = T.by_cell(local, np.array([[6, 7, 8], [3, 4, 5], [0, 1, 2]]), 4)
    assert tris.tolist() == [[0, 1, 2], [3, 4, 5], [6, 7, 8]]
    assert np.nonzero(counts)[0].tolist() == [0, 2 * 4 + 1, 15]


@pytest.mark.skipif(not LAKE_MEAD.exists(), reason='needs the FalloutNV.esm export')
def test_lake_mead_tile_carries_land_and_vanilla_s_water_node():
    """Land, then the WATER node laid out as vanilla's: half-float positions only, flat at Lake Mead's 2600 with the
    skirts gone, vanilla's effect shader, cut into 16 cell segments each holding only its cell's triangles."""
    nif = F.read(T.btr(LAKE_MEAD, 4, ('d.dds', 'n_msn.dds')))
    assert len(nif.blocks[1][1]['triangles']) == 10
    assert [k for k, _ in nif.blocks][4:] == WATER_NODE and nif.strings == ['chunk', 'Land', '', 'WATER']
    assert nif.blocks[0][1][-20:] == struct.pack('<5I', 2, 1, 4, 9, 1)
    assert nif.blocks[4][1][-16:] == struct.pack('<4I', 1, 5, 7, 1)
    reader = Reader(nif.blocks[5][1])
    shape = read_tri_shape(reader)
    trailer = nif.blocks[5][1][reader.pos:]
    pos = np.array([v['position'] for v in shape['vertices']], float)
    assert shape['vertex_desc'] == T.WATER_DESC and shape['scale'] == 4.0 and shape['shader'] == 6
    assert set(pos[:, 2] * 4) == {2600.0}
    assert nif.blocks[6][1] == T.WATER_SHADER
    tris = np.array(shape['triangles'])
    assert struct.unpack_from('<3I', trailer) == (len(tris), 16, 16)
    for j in range(16):
        start, count = struct.unpack_from('<2I', trailer, 12 + 16 * j)
        centre = pos[tris[start // 3:start // 3 + count]].mean(axis=1)
        assert (np.clip(centre[:, :2] // 1024, 0, 3) == (j // 4, j % 4)).all()
    assert struct.unpack('<6f', nif.blocks[8][1])[2::3] == (2600.0, 0.0)


def _write_dds(path: Path, rgb: tuple) -> None:
    """Write a small solid-colour `rgb` DDS at `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(T.encode(np.full((8, 8, 4), (*rgb, 255), np.uint8), T.BC1, mips=False))


def _fake_export(root: Path) -> tuple:
    """A scratch export with one DLC-style LTEX under textures/ and one painted cell (0, 0)."""
    export = root / 'export'
    _write_dds(export / 'textures/landscape/dirtwasteland01.dds', (80, 60, 40))
    _write_dds(export / 'textures/nvdlc02/landscape/rock.dds', (220, 40, 40))
    (export / 'LTEX.txt').write_text(
        '---RECORD_BEGIN---\nSignature=LTEX\nFormID=01000010\nICON=nvdlc02\\\\landscape\\\\rock.dds\n'
        '---RECORD_END---\n', encoding='utf-8')
    cells = {(0, 0): {'FormID': '00001000'}}
    land = {'00001000': {'FormID': '00002000', 'VCLR': 'ffffff' * (33 * 33)}}
    mixes = {(0, 0): {q: [('01000010', np.ones(17 * 17, np.float32))] for q in range(4)}}
    fallback = root / 'fallback.dds'
    _write_dds(fallback, (10, 10, 10))
    return export, (cells, land, mixes), {(0, 0): np.zeros((33, 33))}, fallback


def test_border_only_land_falls_back_to_fnv_textures(tmp_path):
    """A tile whose only nearby land lies past its east edge keeps FNV's textures instead of crashing on empty mesh."""
    src = tmp_path / 'fnv.dds'
    _write_dds(src, (40, 80, 120))
    heights = {(4, 0): np.zeros((33, 33))}
    tile = (4, 0, 0, None)
    assert T.normal_plan(heights, tile, src)[0] == T._signature(src)
    assert T.diffuse_plan(heights, {'mixes': {}}, tile, src)[0] == T._signature(src)


def test_diffuse_plan_writes_1024_at_level_4_and_512_at_level_8(tmp_path, monkeypatch):
    """By default, level 4 writes 1,024-square BC1 with 11 mips and level 8 writes 512-square with 10,
    resolving DLC paths under textures/ and filling missing cells with the default."""
    export, ground, heights, fallback = _fake_export(tmp_path)
    monkeypatch.delenv('F3NV_OVERLAYS', raising=False)
    state = T.diffuse_state(export, ground, {4, 8})
    _, write4 = T.diffuse_plan(heights, state, (4, 0, 0, None), fallback)
    out4 = tmp_path / 'l4.dds'
    write4(out4)
    raw4 = out4.read_bytes()
    assert struct.unpack_from('<II8xI', raw4, 12) == (1024, 1024, 11) and raw4[84:88] == b'DXT1'
    img4 = np.asarray(Image.open(out4).convert('RGB'))
    assert img4[-16, 16, 0] > 180 and img4[16, -16, 0] < 110
    _, write8 = T.diffuse_plan(heights, state, (8, 0, 0, None), fallback)
    out8 = tmp_path / 'l8.dds'
    write8(out8)
    assert struct.unpack_from('<II8xI', out8.read_bytes(), 12) == (512, 512, 10)


def test_diffuse_plan_follows_texture_overlays(tmp_path, monkeypatch):
    """An overlay replacing a landscape texture changes the diffuse signature and colours; empty ground disables it."""
    export, ground, heights, fallback = _fake_export(tmp_path)
    monkeypatch.delenv('F3NV_OVERLAYS', raising=False)
    sig1, _ = T.diffuse_plan(heights, T.diffuse_state(export, ground, {4}), (4, 0, 0, None), fallback)
    overlay = tmp_path / 'overlay'
    _write_dds(overlay / 'textures/nvdlc02/landscape/rock.dds', (30, 220, 40))
    monkeypatch.setenv('F3NV_OVERLAYS', str(overlay))
    sig2, write2 = T.diffuse_plan(heights, T.diffuse_state(export, ground, {4}), (4, 0, 0, None), fallback)
    out2 = tmp_path / 'l4_ov.dds'
    write2(out2)
    img2 = np.asarray(Image.open(out2).convert('RGB'))
    assert sig2 != sig1 and img2[-16, 16, 1] > 180 and img2[-16, 16, 0] < 80
    assert T.diffuse_state(export, ({}, {}), {4}) is None


def test_landscape_textures_resolves_dlc_paths_and_d_suffix_normals(tmp_path):
    """Loaded LTEX textures resolve under textures/landscape/ then textures/ (Zion's NVDLC02 paths), and strip `_d`
    when looking up `_n` normal maps (FNV's rock formations), staging diffuse, normal and specular maps."""
    export, data = tmp_path / 'export', tmp_path / 'data'
    _write_dds(export / 'textures/nvdlc02/landscape/terrain/sand.dds', (180, 140, 100))
    _write_dds(export / 'textures/nvdlc02/landscape/terrain/sand_n.dds', (128, 128, 255))
    _write_dds(export / 'textures/landscape/nv_rocks/rock_d.dds', (120, 110, 100))
    _write_dds(export / 'textures/landscape/nv_rocks/rock_n.dds', (128, 128, 255))
    assert EX.ltex_diffuse_rel(export, 'nvdlc02\\landscape\\terrain\\sand.dds') == (
        'textures\\nvdlc02\\landscape\\terrain\\sand.dds')
    assert EX.ltex_normal_rel(export, 'textures\\landscape\\nv_rocks\\rock_d.dds') == (
        'textures\\landscape\\nv_rocks\\rock_n.dds')
    d1, n1, s1 = EX.landscape_textures(export, {'ICON': 'NVDLC02\\landscape\\Terrain\\sand.dds'}, data)
    d2, n2, s2 = EX.landscape_textures(export, {'ICON': 'NV_Rocks\\rock_D.dds'}, data)
    assert d1.endswith('sand.dds') and n1.endswith('sand_n.dds') and s1.endswith('.dds')
    assert d2.endswith('rock_d.dds') and n2.endswith('rock_n.dds') and s2.endswith('.dds')
    assert EX.landscape_textures(export, {'ICON': 'missing.dds'}, data) == ('', '', '')


def test_z_shift_keeps_normal_tiles_at_zero_and_centers_extreme_elevation():
    """Tiles within Z_EXACT keep translation (0, 0, 0); extreme elevations shift into translation so half-float
    vertices stay finite and accurate, including synthesized XCLW water."""
    assert T.z_shift(np.array([[0.0, 0.0, 20000.0]]), 4) == 0.0
    high = np.full((65, 65), 100000.0)
    water = (np.array([[0, 0, 100500], [4096, 0, 100500], [4096, 4096, 100500], [0, 4096, 100500]], float),
             np.array([[0, 1, 2], [0, 2, 3]], int))
    nif = F.read(T.land_btr(high, 4, ('d.dds', 'n_msn.dds'), None, water))
    land = nif.blocks[1][1]
    assert land['translation'][2] > 90000.0
    assert np.isfinite([v['position'] for v in land['vertices']]).all()
    assert 'WATER' in nif.strings and nif.blocks[5][0] == 'BSSubIndexTriShape'


def test_tiles_prefer_overlay_meshes_and_textures(tmp_path, monkeypatch):
    """Phase 6: F3NV_OVERLAYS wins over export_dir for prebuilt terrain LOD meshes and textures."""
    exp, ov = tmp_path / 'export', tmp_path / 'overlay'
    for root, tag in ((exp, b'base'), (ov, b'over')):
        p = root / 'meshes/landscape/lod/mini/mini.level4.x0.y0.nif'
        p.parent.mkdir(parents=True)
        p.write_bytes(tag)
    for kind in ('diffuse', 'normals'):
        _write_dds(exp / f'textures/landscape/lod/mini/{kind}/mini.n.level4.x0.y0.dds', (50, 50, 50))
    monkeypatch.setenv('F3NV_OVERLAYS', str(ov))
    found = T.tiles(exp, 'Mini')
    assert len(found) == 1 and found[0][3].read_bytes() == b'over'


def test_adaptive_skirt_extends_only_for_steep_border_relief():
    """Smooth slopes keep vanilla skirt_depth(); sharp cross-level chord spikes extend up to MAX_SKIRT."""
    lo, hi = np.array([0.0, 0.0]), np.array([1024.0, 1024.0])
    slope = np.array([[0.0, 0.0, 0.0], [512.0, 0.0, 2000.0], [1024.0, 0.0, 4000.0]])
    cliff = np.array([[0.0, 0.0, 0.0], [512.0, 0.0, 2800.0], [1024.0, 0.0, 0.0]])
    huge = np.array([[0.0, 0.0, 0.0], [512.0, 0.0, 9000.0], [1024.0, 0.0, 0.0]])
    idx = np.array([0, 1, 2])
    assert T.adaptive_skirt(slope, idx, 4, lo, hi) == 1000.0
    assert T.adaptive_skirt(cliff, idx, 4, lo, hi) == 2800.0
    assert T.adaptive_skirt(huge, idx, 4, lo, hi) == float(T.MAX_SKIRT)


def test_normal_plan_blends_ltex_micro_normals_and_follows_overlays(tmp_path, monkeypatch):
    """At high preset, normal_plan writes 1,024-square BC1 with 11 mips blended with LTEX _n.dds and invalidates
    when an overlay replaces the normal map."""
    export, ground, heights, fallback = _fake_export(tmp_path)
    _write_dds(export / 'textures/nvdlc02/landscape/rock_n.dds', (220, 128, 255))
    monkeypatch.delenv('F3NV_OVERLAYS', raising=False)
    cfg = T.terrain_land.preset('high')
    state1 = T.diffuse_state(export, ground, {4}, cfg)
    sig1, write1 = T.normal_plan(heights, (4, 0, 0, None), fallback, 0.0, state1, cfg.normal_for(4), cfg.micro_for(4))
    out1 = tmp_path / 'n1.dds'
    write1(out1)
    assert struct.unpack_from('<II8xI', out1.read_bytes(), 12) == (1024, 1024, 11)
    ov = tmp_path / 'overlay'
    _write_dds(ov / 'textures/nvdlc02/landscape/rock_n.dds', (40, 128, 255))
    monkeypatch.setenv('F3NV_OVERLAYS', str(ov))
    state2 = T.diffuse_state(export, ground, {4}, cfg)
    sig2, _ = T.normal_plan(heights, (4, 0, 0, None), fallback, 0.0, state2, cfg.normal_for(4), cfg.micro_for(4))
    assert sig2 != sig1


def test_world_land_height_reads_dnam_and_skips_parent_land_worlds(tmp_path):
    """world_land_height reads WRLD DNAM.DefaultLandHeight, falls back to DEFAULT_LAND_HEIGHT when omitted, and
    returns None for child worlds with PNAM Use Land Data (bit 0, e.g. ParadiseFalls)."""
    export = tmp_path / 'export'
    export.mkdir()
    (export / 'WRLD.txt').write_text(
        '---RECORD_BEGIN---\nSignature=WRLD\nFormID=00000100\nEditorID=WashMonTop\n'
        'PNAM.Flags=65476\nDNAM.DefaultLandHeight=12288.0\n---RECORD_END---\n'
        '---RECORD_BEGIN---\nSignature=WRLD\nFormID=00000101\nEditorID=ParadiseFalls\n'
        'PNAM.Flags=61\n---RECORD_END---\n'
        '---RECORD_BEGIN---\nSignature=WRLD\nFormID=00000102\nEditorID=BareWorld\n---RECORD_END---\n',
        encoding='utf-8')
    assert T.world_land_height(export, 'WashMonTop') == 12288.0
    assert T.world_land_height(export, 'ParadiseFalls') is None
    assert T.world_land_height(export, 'BareWorld') == T.DEFAULT_LAND_HEIGHT
