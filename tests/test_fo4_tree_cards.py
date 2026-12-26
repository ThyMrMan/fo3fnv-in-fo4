"""The LOD bake's tree cards: a picture per plane, the outline round it, thin branches in the mips, and the rows."""

import io

import numpy as np
import pytest
from PIL import Image

from fo4_import.base.dds_encode import BC3, encode
from fo4_import.nif import file as F
from fo4_import.nif.convert_static import NODE_FLAGS, Converted, emit, lit_material
from fo4_import.nif.leaf_cards import outline
from fo4_import.pipeline import export_index, lod_atlas as A, mesh_cache, tree_cards as T

BARK = 'textures\\fnv\\landscape\\trees\\bark.dds'


def _box(low, high):
    """(points, UVs, triangles) of a box from `low` to `high`."""
    points = np.array([[(low, high)[(i >> axis) & 1][axis] for axis in range(3)] for i in range(8)], float)
    faces = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))
    return points, points[:, [0, 2]] / 100, np.array([t for a, b, c, d in faces for t in ((a, b, c), (a, c, d))])


def _lopsided(tall=400.0):
    """solid_shapes of a trunk, a low arm toward +X and a high one toward -Y."""
    parts = (((-10, -10, 0), (10, 10, tall)), ((10, -10, tall * 0.5), (150, 10, tall * 0.55)),
             ((-10, -150, tall * 0.8), (10, -10, tall * 0.85)))
    return [(*_box(low, high), BARK, 0) for low, high in parts]


def _solid(dds):
    """Where a DDS's top level passes the alpha threshold."""
    return np.asarray(Image.open(io.BytesIO(dds)).convert('RGBA'))[..., 3] >= A.SOLID


def _model(shapes, root):
    """The bytes of a FO4 mesh of `shapes` under a `root` block."""
    nif = F.NifFile()
    node = {'name': nif.string('Tree'), 'extra': [], 'controller': -1, 'flags': NODE_FLAGS, 'scale': 1.0,
            'translation': (0.0, 0.0, 0.0), 'rotation': (1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0), 'collision': -1, 'children': []}
    nif.blocks.append((root, node))
    for i, (points, uvs, triangles, _, _) in enumerate(shapes):
        mat = lit_material(['textures\\landscape\\trees\\bark.dds'], {}, None, False, False, None)
        node['children'].append(emit(nif, f'Part{i}', (points, uvs, np.tile((0, 0, 1.0), (len(points), 1)), None, None),
                                     triangles, mat, Converted(nif)))
    return F.write(nif)


@pytest.mark.parametrize('flags, kept', [(T.ALPHA_TEST, 50), (0, None)])
def test_unlit_leaves_are_drawn_when_the_alpha_test_cuts_them_out(flags, kept):
    """An effect shader's picture counts at its cutoff, as an aspen's leaves; without the test (haze) it does not."""
    nif = F.read(_model(_lopsided()[:2], 'NiNode'))
    leaf = [b for kind, b in nif.blocks if kind == 'BSTriShape'][1]
    leaf['shader'], leaf['alpha_property'] = len(nif.blocks), len(nif.blocks) + 1
    nif.blocks += [('BSEffectShaderProperty', {'source_texture': 'Textures\\Leaves.dds'}),
                   ('NiAlphaProperty', {'alpha_flags': flags, 'threshold': 50})]
    assert [s[3:] for s in T.solid_shapes(nif)] == [(BARK, 0)] + ([('textures\\leaves.dds', kept)] if kept else [])


def test_each_card_shows_the_tree_from_its_own_side():
    """An arm along a card ends it, at the arm's height in its picture; each card's normal is its face's."""
    dds, planes = T.draw(_lopsided(), {BARK: np.full((4, 4, 4), 200, np.uint8)}, (256, 512))
    solid = _solid(dds)
    wide = solid.shape[1]
    turned = lambda x, y, turn: x * np.cos(np.radians(turn)) + y * np.sin(np.radians(turn))
    for turn, (points, uvs, normal), tip, height in zip(T.PLANES, planes, (-1, 0, 0), (0.525, 0.825, 0.825)):
        part = solid[:, int(uvs[:, 0].min() * wide):int(np.ceil(uvs[:, 0].max() * wide))]
        across = turned(points[:, 0], points[:, 1], turn)
        ends = [turned(x, y, turn) for x, y in ((150, 0), (0, -150), (0, 0))]
        assert (across.min(), across.max()) == pytest.approx((min(ends), max(ends)), abs=20)
        assert np.abs(points @ normal).max() < 1e-6 and points[:, 2].max() == pytest.approx(400, abs=5)
        assert np.cross(points[1] - points[0], points[2] - points[0]) @ normal > 0
        tips = np.flatnonzero(part[:, np.flatnonzero(part.any(axis=0))[tip]])
        assert 1 - tips.mean() / len(part) == pytest.approx(height, abs=0.03)


def test_crossed_cards_cover_what_shows_from_each_side():
    """Three full cards 40 texels wide: 40 square on to one, 40 cos 30 between two; one card edge on covers nothing."""
    solids, lefts = [np.ones((10, 40), bool)] * 3, [-20.0] * 3
    assert [T.crossed(solids, lefts, turn) / 10 for turn in (0, 60, 30)] == pytest.approx([40, 40, 34.6], abs=2)
    alone = [solids[0], np.zeros((10, 40), bool), np.zeros((10, 40), bool)]
    assert T.crossed(alone, lefts, 90) == 0 and T.crossed(alone, [-5.0] * 3, 180) == 400


def test_cards_filling_each_others_gaps_are_thinned_to_what_the_tree_covers():
    """Scattered twigs cover too much crossed: the faintest go, to MOST_COVER; full cards stay as they are."""
    rng, lefts = np.random.default_rng(1), [-32.0] * 3
    twigs = [np.dstack([np.full((64, 64, 3), 90, np.uint8), np.where(rng.random((64, 64)) < 0.3,
             rng.integers(T.SOLID, 256, (64, 64)), 0).astype(np.uint8)]) for _ in T.PLANES]
    solid = lambda drawn: [p[..., 3] >= T.SOLID for p in drawn]
    cover = lambda drawn: np.mean([T.crossed(solid(drawn), lefts, turn) for turn in range(0, 180, T.VIEW_STEP)])
    tree, thin = np.mean([s.sum() for s in solid(twigs)]), T.thinned(twigs, lefts)
    assert cover(twigs) > 1.4 * tree and 0.95 < cover(thin) / tree <= T.MOST_COVER
    for before, after in zip(twigs, thin):
        gone = solid([before])[0] & ~solid([after])[0]
        assert gone.any() and before[gone, 3].max() <= before[solid([after])[0], 3].min()
        assert (after[..., :3] == before[..., :3]).all()
    full = [np.full((8, 8, 4), 255, np.uint8)] * 3
    assert T.thinned(full, [-4.0] * 3) is full


def test_an_outline_holds_every_solid_texel_in_at_most_eight_corners():
    """Round, triangular and slanted blobs: nothing outside, well under their box; a full box stays one."""
    y, x = np.mgrid[0:64, 0:48]
    blobs = ((x - 24) ** 2 + (y - 30) ** 2 < 400, (np.abs(x - 24) < y / 3) & (y > 4), np.abs(x - y / 2 - 5) < 6)
    for solid in blobs:
        corners = outline(solid)
        after = np.roll(corners, -1, axis=0)
        centers = np.column_stack(np.nonzero(solid)[::-1]) + 0.5
        side = [(n - c)[0] * (centers[:, 1] - c[1]) - (n - c)[1] * (centers[:, 0] - c[0]) for c, n in zip(corners, after)]
        area = abs((corners[:, 0] * after[:, 1] - corners[:, 1] * after[:, 0]).sum()) / 2
        assert 3 <= len(corners) <= 8 and np.min(side) >= -1e-6
        assert area < 0.9 * np.ptp(corners[:, 0]) * np.ptp(corners[:, 1])
    assert len(outline(np.ones((8, 8), bool))) == 4


def test_every_atlas_mip_keeps_a_textures_solid_share():
    """One-texel branches still cover their share at the fourth mip, where plain mips lose them."""
    sheet = np.zeros((256, 256, 4), np.uint8)
    sheet[:128, :128:5, :] = 255
    data, plain = A.diffuse_dds(sheet, [(0, 0, 128, 128)]), encode(sheet, BC3)
    assert len(data) == len(plain) and data[:A.DDS_HEADER] == plain[:A.DDS_HEADER]
    share = []
    for dds in (data, plain):
        at, side = A.DDS_HEADER, 256
        for _ in range(4):
            at, side = at + side * side, side // 2
        head = encode(np.zeros((side, side, 4), np.uint8), BC3, mips=False)[:A.DDS_HEADER]
        share.append(_solid(head + dds[at:at + side * side])[:side // 2, :side // 2].mean())
    assert share[0] == pytest.approx(0.2, abs=0.06) and share[1] < 0.05


def test_clear_texels_take_the_nearest_drawn_color():
    """No clear texel keeps the sheet's black, which mips would mix into the edges."""
    sheet = np.zeros((32, 64, 4), np.uint8)
    sheet[10:12, 5:9] = (200, 100, 50, 255)
    out = T.filled(sheet)
    assert (out[..., :3] == (200, 100, 50)).all() and (out[..., 3] == sheet[..., 3]).all()


@pytest.fixture
def placed(tmp_path, monkeypatch):
    """A made-up plugin and export with a tall tree, a shrub and a rock, and a row for each."""
    mod, export, rows = tmp_path / 'mod', tmp_path / 'export', []
    models = {'landscape\\trees\\oak': (400.0, 'NiNode'), 'trees\\shrub': (170.0, 'BSLeafAnimNode'),
              'landscape\\rock': (400.0, 'NiNode')}
    for i, (stem, (tall, root)) in enumerate(models.items()):
        path = mod / 'meshes' / 'fnv' / f'{stem}.nif'.replace('\\', '/')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_model(_lopsided(tall), root))
        lod = f'meshes\\fnv\\{stem}_lod.nif'
        rows.append('\t'.join([f'0100000{i}', '0', *'0000001', stem, '00008000', '', f'meshes\\fnv\\{stem}.nif', lod, lod, '',
                               '', *[''] * 10]))
    texture = export / 'textures' / 'landscape' / 'trees' / 'bark.dds'
    texture.parent.mkdir(parents=True)
    texture.write_bytes(encode(np.full((8, 8, 4), 180, np.uint8), BC3))
    monkeypatch.setattr(T, 'CARDS', tmp_path / 'cards')
    for module in (T, export_index, A):
        monkeypatch.setattr(module, 'DRAWN', tmp_path / 'drawn')
    monkeypatch.setattr(T, 'cached', lambda site, module, inputs, make: make())
    return mod / 'Test.esm', export, rows


@pytest.mark.parametrize('quality, shrub', [('vanilla', None), ('high', [True, False]), ('ultra', [True, True])])
def test_trees_get_cards_and_shrubs_only_at_the_presets_levels(placed, quality, shrub):
    """The oak's row names one card at the levels it had, the shrub's the preset's, the rock's is left alone."""
    plugin, export, rows = placed
    out = T.TreeCards([plugin], {plugin: export}, quality).swap(rows)
    columns = {r.split('\t')[9]: r.split('\t') for r in out}
    oak = columns['landscape\\trees\\oak']
    assert out[-1] == rows[-1] and len(oak) == len(rows[0].split('\t'))
    assert oak[13] == oak[14] and '\\cards\\card_oak_' in oak[13] and oak[15] == ''
    assert ('trees\\shrub' in columns) == (shrub is not None)
    if shrub:
        assert [bool(c) for c in columns['trees\\shrub'][13:15]] == shrub


def test_a_card_mesh_is_lit_and_its_picture_reaches_the_atlas_or_ships(placed, monkeypatch):
    """Three cards of at most 18 triangles on one drawn texture the atlas finds; staged when the atlas is too small."""
    plugin, export, rows = placed
    mesh = T.TreeCards([plugin], {plugin: export}, 'ultra').swap(rows)[0].split('\t')[13]
    nif = F.read((T.CARDS / mesh.replace('\\', '/')).read_bytes())
    ((diffuse, uvs, _),) = A.shape_textures(nif)
    shape = next(b for kind, b in nif.blocks if kind == 'BSTriShape')
    material = next(s for s in nif.strings if s.lower().endswith('.bgsm'))
    assert 12 < len(shape['triangles']) <= 18 and 0 <= uvs.min() and uvs.max() <= 1
    assert (T.CARDS / material.replace('\\', '/')).is_file()
    assert list(A.tiles(export, {diffuse: (0.0, 1.0, False)})) == [diffuse]
    staged = []
    monkeypatch.setattr(A, 'stage_texture', lambda data_dir, rel, plan: staged.append(rel))
    assert A.build(export, T.CARDS, 'W', [mesh.split('\\', 1)[1]], sides=(16,)) == []
    assert staged == [diffuse.removeprefix('textures\\')]
    assert mesh_cache.mesh_bounds(nif)[5] in range(395, 415)
