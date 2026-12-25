"""Terrain LOD tiles from the land: heights, holes, and a mesh whose edges neighbours share."""

import struct
from collections import Counter

import numpy as np
import pytest

from fo4_import.spike import terrain_land as L


def rough(seed: int, cells: list) -> dict:
    """{cell: 33 x 33 heights} of `cells`, one smooth random surface so neighbours share their edges."""
    rng = np.random.default_rng(seed)
    waves = rng.uniform(0.2, 3.0, (12, 4))

    def height(x, y):
        """The surface at world (x, y)."""
        return sum(a * 300 * np.sin(x / (f * 2000) + p) * np.cos(y / (f * 1700) + p) for a, f, p, _ in waves)

    i = np.arange(33) * L.SPACING
    return {(cx, cy): height(cx * L.CELL + i[:, None], cy * L.CELL + i[None, :]) for cx, cy in cells}


def edge_counts(tris: np.ndarray) -> Counter:
    """How many triangles use each edge."""
    return Counter(tuple(sorted(e)) for t in tris.tolist() for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])))


@pytest.mark.parametrize('level', [4, 8, 16, 32])
def test_a_tile_is_watertight_and_keeps_only_its_fixed_border_points(level):
    """Every inner edge joins two triangles (no T-junction); the border holds exactly one point every
    level x 128 units, 33 a side; the triangles face up and keep to the budget."""
    span = level * L.CELL
    heights = rough(level, [(x, y) for x in range(level) for y in range(level)])
    pos, tris = L.tile_mesh(L.tile_heights(heights, level, 0, 0), level)
    on_border = (pos[:, :2] == 0) | (pos[:, :2] == span)
    for axis in (0, 1):
        side = pos[on_border[:, 1 - axis], axis]
        assert sorted(set(side.tolist())) == list(range(0, span + 1, level * L.SPACING))
    counts = edge_counts(tris)
    single = [e for e, n in counts.items() if n == 1]
    assert max(counts.values()) == 2 and len(single) == 4 * 32
    assert all(any(pos[a, axis] == pos[b, axis] in (0, span) for axis in (0, 1)) for a, b in single)
    assert len(tris) <= L.BUDGET.get(level, L.DEFAULT_BUDGET) + 8
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    assert (np.cross(b - a, c - a)[:, 2] > 0).all()


def test_inner_lines_kept_like_an_edge_when_asked():
    """A level listed in CELL_LINES keeps its cell borders as it keeps its edges: no triangle crosses one."""
    heights = rough(1, [(x, y) for x in range(4) for y in range(4)])
    L.CELL_LINES[4] = L.CELL_POINTS
    try:
        pos, tris = L.tile_mesh(L.tile_heights(heights, 4, 0, 0), 4)
    finally:
        del L.CELL_LINES[4]
    corner = (pos[tris].mean(axis=1)[:, None, :2] // L.CELL) * L.CELL
    assert ((pos[tris][:, :, :2] >= corner) & (pos[tris][:, :, :2] <= corner + L.CELL)).all()
    for axis in (0, 1):
        assert (pos[pos[:, axis] % L.CELL == 0, 1 - axis] % 512 == 0).all()


def test_neighbours_of_one_level_share_their_edge():
    """Two level-8 tiles side by side put the same points at the same heights on their shared edge."""
    heights = rough(3, [(x, y) for x in range(16) for y in range(8)])
    west = L.tile_mesh(L.tile_heights(heights, 8, 0, 0), 8)[0]
    east = L.tile_mesh(L.tile_heights(heights, 8, 8, 0), 8)[0]
    edge = west[west[:, 0] == 8 * L.CELL][:, 1:]
    other = east[east[:, 0] == 0][:, 1:]
    assert len(edge) == 33 and sorted(map(tuple, edge)) == sorted(map(tuple, other))


def test_neighbours_agree_where_their_cells_disagree():
    """Where two cells' shared edge rows differ (40 of WastelandNV's 32,515), both tiles take the east cell's."""
    heights = rough(6, [(x, 0) for x in range(8)])
    heights[(3, 0)] = heights[(3, 0)].copy()
    heights[(3, 0)][-1] += 500
    west, east = (L.tile_heights(heights, 4, x, 0) for x in (0, 4))
    assert np.array_equal(west[-1], east[0], equal_nan=True)
    assert np.array_equal(east[0, :33], heights[(4, 0)][0])


def test_a_coarser_neighbour_s_edge_points_are_the_finer_one_s():
    """A level-16 tile's points on its edge are every other point of the level-8 tiles beside it."""
    heights = rough(4, [(x, y) for x in range(32) for y in range(16)])
    coarse = L.tile_mesh(L.tile_heights(heights, 16, 16, 0), 16)[0]
    fine = np.concatenate([L.tile_mesh(L.tile_heights(heights, 8, 8, y), 8)[0] + (0, y * L.CELL, 0)
                           for y in (0, 8)])
    edge = {tuple(p) for p in coarse[coarse[:, 0] == 0][:, 1:]}
    assert edge <= {tuple(p) for p in fine[fine[:, 0] == 8 * L.CELL][:, 1:]} and len(edge) == 33


def test_an_enclosed_cell_without_land_takes_its_neighbours_heights_and_the_outside_stays_empty():
    """A cell ringed by land is filled from it, its edges its neighbours'; cells past the land stay without."""
    ramp = np.repeat(np.arange(33)[:, None] * 100 / 32, 33, axis=1)
    heights = {(x, y): ramp + 100 * x for x in range(3) for y in range(3) if (x, y) != (1, 1)}
    assert L.holes(heights) == {(1, 1)}
    out = L.filled(heights)
    assert set(out) == set(heights) | {(1, 1)} and np.isfinite(out[(1, 1)]).all()
    assert (out[(1, 1)][0] == 100).all() and (out[(1, 1)][-1] == 200).all()
    assert (out[(1, 1)] >= 100).all() and (out[(1, 1)] <= 200).all()
    assert L.holes({(0, 0): heights[(0, 0)], (2, 0): heights[(2, 0)]}) == set()


def test_a_tile_past_the_land_leaves_no_ground():
    """Triangles over cells without land are left out."""
    heights = rough(5, [(x, y) for x in range(2) for y in range(4)])
    pos, tris = L.tile_mesh(L.tile_heights(heights, 4, 0, 0), 4)
    assert len(tris) and pos[np.unique(tris), 0].max() == 2 * L.CELL


def test_normal_map_is_fo4_s_model_space_layout():
    """Land rising east leans R under 128; rising north leans B under 128 (B follows y), G stays up; image row 0
    is the north edge; land missing is flat."""
    ramp = np.repeat(np.arange(65.0)[:, None], 65, axis=1) * 64
    east, north = L.normal_map(ramp, 64), L.normal_map(ramp.T, 64)
    assert (east[..., 0] < 100).all() and (abs(east[..., 2].astype(int) - 128) <= 1).all()
    assert (north[..., 2] < 100).all() and (abs(north[..., 0].astype(int) - 128) <= 1).all()
    assert (east[..., 1] > 200).all() and (east[..., 3] == 255).all()
    ridge = np.zeros((65, 65))
    ridge[:, 60:] = np.arange(5) * 200
    image = L.normal_map(ridge, 64)
    assert (image[:4, :, 2] < 120).all() and (abs(image[-8:, :, 2].astype(int) - 128) <= 1).all()
    missing = np.full((65, 65), np.nan)
    assert (abs(L.normal_map(missing, 8)[..., :3].astype(int) - (128, 255, 128)) <= 1).all()


def test_flat_land_takes_only_its_fixed_points():
    """Flat land adds no point past the fixed ones."""
    flat = {(x, y): np.zeros((33, 33)) for x in range(8) for y in range(8)}
    pos, tris = L.tile_mesh(L.tile_heights(flat, 8, 0, 0), 8)
    assert len(tris) < 1000 and len(pos) < 600


def test_has_land_checks_only_cells_inside_the_tile():
    """Cells past the tile's east or north edge do not count as land inside it."""
    assert not L.has_land({(4, 0): np.zeros((33, 33)), (0, 4): np.zeros((33, 33))}, 4, 0, 0)
    assert L.has_land({(3, 3): np.zeros((33, 33))}, 4, 0, 0)


def test_diffuse_size_is_1024_at_level_4_and_512_above():
    """Level 4 builds 1,024-square diffuses; levels 8 to 32 build 512-square."""
    assert [L.diffuse_size(lv) for lv in (4, 8, 16, 32)] == [1024, 512, 512, 512]


def test_diffuse_map_lays_out_quadrants_vclr_and_missing_cells_north_at_top():
    """NW cell lies at row 0 col 0, SE cell at the bottom right; each quadrant's texture, VCLR darkening and
    default fill for missing cells land in their place with alpha 255."""
    ones = np.ones(L.QUAD_SIDE * L.QUAD_SIDE, np.float32)
    red, green, blue, grey = (L.tiled_texture(np.full((8, 8, 3), c, np.uint8), 8)
                              for c in ((200, 0, 0), (0, 200, 0), (0, 0, 200), (100, 100, 100)))
    textures = {'R': red, 'G': green, 'B': blue}
    mixes = {(0, 3): {0: [('R', ones)], 1: [('G', ones)], 2: [('B', ones)], 3: [('R', ones)]}}
    vclr = np.full((L.VCLR_SIDE, L.VCLR_SIDE, 3), 255, np.uint8)
    vclr[L.VCLR_SIDE // 2:, :, :] = 128
    out = L.diffuse_map(mixes, {(0, 3): vclr}, textures, grey, 4, 0, 0, size=64)
    assert out.shape == (64, 64, 4) and (out[..., 3] == 255).all()
    assert out[2, 2, 2] > 90 and out[2, 2, 2] < 110 and out[2, 2, 0] == 0
    assert out[12, 2, 0] > 190 and out[12, 12, 1] > 190
    assert (out[32:, 32:, :3] == 100).all()


def test_partial_tile_with_default_height_fills_full_square_and_matches_neighbours():
    """With a finite default height, missing cells in a partial tile fill to it with zero holes and agree on both
    sides of a tile edge (east/north cell wins, including default cells)."""
    land = {(3, 0): np.full((33, 33), 12500.0)}
    west = L.tile_heights(land, 4, 0, 0, default=12288.0)
    east = L.tile_heights(land, 4, 4, 0, default=12288.0)
    assert np.isfinite(west).all() and np.array_equal(west[-1], east[0]) and (west[-1] == 12288.0).all()
    pos, tris = L.tile_mesh(west, 4)
    a, b, c = pos[tris[:, 0], :2], pos[tris[:, 1], :2], pos[tris[:, 2], :2]
    area = 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])).sum()
    assert area == (4 * L.CELL) ** 2
    land_east = {(4, 0): np.full((33, 33), 12500.0)}
    w2 = L.tile_heights(land_east, 4, 0, 0, default=12288.0)
    e2 = L.tile_heights(land_east, 4, 4, 0, default=12288.0)
    assert np.array_equal(w2[-1], e2[0]) and (w2[-1, :32] == 12500.0).all()


def test_synth_tiles_covers_all_levels_and_cell_water_emits_only_underwater_cells():
    """synth_tiles aligns L4..L32 corners to power-of-two grids; cell_water emits quads only where water exceeds
    the cell's minimum height, falling back to default_water on WATER_SENTINEL."""
    heights = {(0, 0): np.full((33, 33), -500.0), (1, 0): np.full((33, 33), 500.0),
               (4, 0): np.full((33, 33), -100.0)}
    tiles = L.synth_tiles(heights)
    assert [(lv, x, y) for lv, x, y, p in tiles if p is None] == [(4, 0, 0), (4, 4, 0), (8, 0, 0)]
    big = L.synth_tiles({(0, 0): heights[(0, 0)], (20, 0): heights[(0, 0)]})
    assert max(lv for lv, *_ in big) == 32
    cells = {(0, 0): {'XCLW.WaterHeight': str(L.WATER_SENTINEL)}, (1, 0): {'XCLW.WaterHeight': '0.0'}}
    pos, tris = L.cell_water(heights, cells, 100.0, 4, 0, 0)
    assert len(tris) == 2 and set(pos[:, 2]) == {100.0}
    assert pos[:, 0].max() == L.CELL and pos[:, 1].max() == L.CELL
    empty_pos, empty_tris = L.cell_water({(1, 0): heights[(1, 0)]}, cells, 100.0, 4, 0, 0)
    assert len(empty_pos) == 0 and len(empty_tris) == 0


def test_presets_and_micro_normal_axis_orientation():
    """Named presets validate cleanly; DirectX _n (+R east, +G south) perturbs FO4 _msn (+R east, +G up, +B north)
    with matching +R and inverted +G->-B sign while keeping zero strength identical to macro normals."""
    assert L.preset('vanilla').diffuse_for(4) == 512 and L.preset('ultra').diffuse_for(4) == 2048
    assert L.preset('high').normal_for(4) == 1024 and L.preset('high').micro_for(4) > 0.0
    with pytest.raises(ValueError):
        L.preset('bogus')
    flat = np.zeros((33, 33))
    base = L.normal_map(flat, size=32)
    dx_n = L.tiled_normal(np.full((8, 8, 3), (220, 220, 255), np.uint8), 8)
    assert dx_n[..., 0].mean() > 0.5 and dx_n[..., 1].mean() < -0.5
    blended = L.normal_map(flat, size=32, micro=np.broadcast_to(dx_n[:1, :1], (32, 32, 2)), strength=0.5)
    assert blended[..., 0].mean() > base[..., 0].mean() + 20
    assert blended[..., 2].mean() < base[..., 2].mean() - 20
    assert blended[..., 1].mean() > 200


def test_heightmap_reads_back_two_cells_north_at_top_with_the_default_elsewhere():
    """Cells (0, 0) and (1, 1): each land point sits at its texel, north at the top, the two cells between without
    land hold the default height, and the name gives the bounds and the lowest and highest texel."""
    east, north = np.meshgrid(np.arange(33), np.arange(33), indexing='ij')
    heights = {(0, 0): 80.0 * east + 8.0 * north, (1, 1): np.full((33, 33), 4000.0)}
    name, dds = L.heightmap(heights, -2048.0, 'FNV_Two')
    assert name == 'FNV_Two.Terrain.HeightMap.0.0.1.1.-256.500.dds'
    assert dds[:4] == b'DDS ' and struct.unpack_from('<2I', dds, 12) == (64, 64)
    assert struct.unpack_from('<2I4x2I', dds, 76) == (32, 0x20000, 16, 0xFFFF)
    texels = np.frombuffer(dds, '<u2', offset=128).reshape(64, 64)
    world = (texels.astype(int) - 32767) * 8
    assert world[63, 0] == 0 and world[63, 31] == 80 * 31 and world[32, 0] == 8 * 31
    assert (world[:32, 32:] == 4000).all()
    assert (world[:32, :32] == -2048).all() and (world[32:, 32:] == -2048).all()


def test_heightmap_is_none_without_land_on_flat_land_or_past_the_texture_limit():
    """The reader refuses a flat map and a texture over 16,384 texels, so neither is written."""
    flat = np.zeros((33, 33))
    assert L.heightmap({}, 0.0, 'W') is None
    assert L.heightmap({(0, 0): flat}, 0.0, 'W') is None
    assert L.heightmap({(0, 0): flat, (511, 0): flat}, 800.0, 'W') is not None
    assert L.heightmap({(0, 0): flat, (512, 0): flat}, 800.0, 'W') is None
