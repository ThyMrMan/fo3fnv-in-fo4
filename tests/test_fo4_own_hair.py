"""FNV's own hair and beards as FO4 head parts: their one shape, their place over the skin, their colors, their records.

See: docs/fork/fo4_facegen_plan.md#own-hair
"""

import collections
import dataclasses
import io
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image
from scipy.spatial import cKDTree

from fo4_import.face import hair, hair_palette as HP
from fo4_import.face import reshape as RS
from fo4_import.face import wrap as WR
from fo4_import.face.bake import surface
from fo4_import.nif import convert_static as C
from fo4_import.nif import file as F
from fo4_import.nif import hair_mesh as HM
from fo4_import.nif import headgear as H
from fo4_import.nif import skin_tight as ST
from fo4_import.pipeline import work_cache
from fo4_import.spike import own_hair as OW

#: A quad and its lower half's own triangle: positions, two triangles.
QUAD = np.array([[0.0, 0.0, 9.0], [1.0, 0.0, 9.0], [1.0, 1.0, 9.0], [0.0, 1.0, 9.0]])
TRIS = np.array([[0, 1, 2], [0, 2, 3]])


def _shape(tris: np.ndarray, points: np.ndarray = QUAD) -> tuple:
    """`points` and `tris` as fnv_hair gives a shape."""
    return points, points[:, :2], np.tile([0.0, 0.0, 1.0], (len(points), 1)), np.asarray(tris)


def _ball(radius: float, rows: int = 24) -> tuple:
    """(positions, triangles) of a sphere about the origin."""
    lat, lon = np.meshgrid(np.linspace(0.0, np.pi, rows), np.linspace(0, 2 * np.pi, 2 * rows), indexing='ij')
    points = radius * np.column_stack([(np.sin(lat) * np.cos(lon)).ravel(), (np.sin(lat) * np.sin(lon)).ravel(),
                                       np.cos(lat).ravel()])
    across = 2 * rows
    quads = [(r * across + c, r * across + c + 1, (r + 1) * across + c + 1, (r + 1) * across + c)
             for r in range(rows - 1) for c in range(across - 1)]
    return points, np.array([t for a, b, c, d in quads for t in ((a, c, b), (a, d, c))])


def _fit() -> H.HeadFit:
    """A head fit that moves nothing, both heads a ball of radius 8: its back on Head_skin, the rest on HEAD, all
    under -4 on the neck."""
    points, tris = _ball(8.0)
    mesh = (points, tris, surface(points, tris))
    node = {'flags': 0xE, 'translation': (0.0, 0.0, 120.0), 'rotation': C.IDENTITY, 'scale': 1.0}
    neck, back = points[:, 2] < -4, points[:, 1] < 0
    return H.HeadFit(1.0, np.eye(3), np.zeros(3), C.IDENTITY, points, np.zeros_like(points), mesh[2][0], mesh[2][0],
                     mesh, mesh, {name: (node, np.eye(3), np.zeros(3)) for name in ('HEAD', 'Head_skin', 'Neck_skin', 'Neck')},
                     np.column_stack([~neck & ~back, ~neck & back, neck, neck & False]).astype(float))


def test_hair_follows_the_skin_under_it_and_headgear_the_skull_alone():
    """Spots over the front, the back and the neck."""
    spots, fit = np.array([(0.0, 8.5, 0.0), (0.0, -8.5, 0.0), (0.0, -4.0, -8.0)]), _fit()
    assert np.allclose(fit.weights(spots, neck=True), np.eye(3, 4), atol=1e-9)
    assert np.allclose(fit.weights(spots, neck=False), [(1, 0, 0, 0), (0, 1, 0, 0), (1, 0, 0, 0)], atol=1e-9)


def test_a_hairs_two_shapes_become_one_with_the_triangles_both_have_once():
    """NoHat has the quad, Hat its second triangle (from another corner): one top triangle, then Hat's."""
    hat = _shape([[2, 3, 0]])
    (points, _, _, tris), top = HM.one_shape({'nohat': _shape(TRIS), 'hat': hat})
    assert top == 1 and tris.tolist() == [[0, 1, 2], [6, 7, 4]]
    assert np.allclose(points[tris[1]], QUAD[[2, 3, 0]])


def test_a_hair_without_the_pair_is_its_shape_and_has_no_split_of_its_own():
    """A mesh of one shape, whatever its name, is that shape."""
    only = _shape(TRIS)
    assert HM.one_shape({'beard': only}) == (only, None) and HM.one_shape({'hat': only}) == (only, None)


def _hair_file(monkeypatch, tmp_path):
    """A hair mesh's file, with the work cache beside it."""
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path / 'work')
    path = tmp_path / 'hair.nif'
    path.write_bytes(b'hair')
    return path


@pytest.mark.parametrize('shapes, slot, want', [
    ({'nohat': _shape(TRIS), 'hat': _shape(TRIS[1:])}, None, [(0, 1, 31), (1, 1, 30)]),
    ({'beard': _shape(TRIS)}, 48, [(0, 2, 48)]),
    ({'hair': _shape(TRIS)}, None, [(0, 1, 31), (1, 1, 30)])])
def test_a_head_part_hides_under_hats_what_fnv_does(monkeypatch, tmp_path, shapes, slot, want):
    """A pair by its shapes, a beard whole in its slot, a hair without the pair by vanilla's vote (its second triangle
    voted up); on the material, and its palette asked of it."""
    centres = np.repeat(QUAD[TRIS].mean(1), HM.FIELD_NEIGHBOURS, 0)
    field = cKDTree(centres), np.repeat([False, True], HM.FIELD_NEIGHBOURS)
    monkeypatch.setattr(HM, 'fallout4_hat_field', lambda: (field, ''))
    monkeypatch.setattr(HM, 'fnv_hair', lambda path: shapes)
    mat = {'decal': False, 'cast_shadows': True, 'two_sided': False, 'aniso_lighting': False, 'alpha_test_ref': 90, 'textures': {}}
    nif = F.read(HM.head_part(_hair_file(monkeypatch, tmp_path), _fit(), ('materials\\hair.bgsm', mat), slot))
    out, subs = HM.sub_segments(next(raw for kind, raw in nif.blocks if kind == 'BSSubIndexTriShape'))
    shader, alpha = nif.blocks[out['shader']][1], nif.blocks[out['alpha_property']][1]
    assert subs == want and nif.strings[shader['name']] == 'materials\\hair.bgsm'
    assert shader['flags1'] & HM.TO_PALETTE and (alpha['alpha_flags'], alpha['threshold']) == (HM.HAIR_ALPHA, 90)


def test_a_head_parts_triangles_go_from_the_skin_outward(monkeypatch, tmp_path):
    """Two sheets, the outer listed first: the inner is drawn first, so a blended outer one covers it."""
    points = np.vstack([QUAD + (0, 0, 1), QUAD])
    monkeypatch.setattr(HM, 'fnv_hair', lambda path: {'beard': _shape(np.vstack([TRIS, TRIS + 4]), points)})
    mat = {'decal': True, 'cast_shadows': True, 'two_sided': False, 'aniso_lighting': False, 'alpha_test_ref': 90, 'textures': {}}
    nif = F.read(HM.head_part(_hair_file(monkeypatch, tmp_path), _fit(), ('materials/b.bgsm', mat), 48))
    out, _ = HM.sub_segments(next(raw for kind, raw in nif.blocks if kind == 'BSSubIndexTriShape'))
    assert [min(t) >= 4 for t in out['triangles']] == [True, True, False, False]


@pytest.mark.parametrize('fading, lifted, want', [('left', 0.0, 1), ('left', 2.0, 0), ('both', 0.0, 2), ('both', 2.0, 0),
                                                  ('none', 0.0, 0)])
def test_only_locks_that_fade_out_on_the_skin_are_the_soft_edge(monkeypatch, tmp_path, fading, lifted, want):
    """Two triangles, one on a clear-to-solid half of the texture: the edge alone, the other alone, each once; none
    off the skin or where none fade, and both where all does."""
    alpha = np.full((8, 8), 255, np.uint8)
    alpha[:, {'left': slice(0, 3), 'both': slice(0, 8), 'none': slice(0, 0)}[fading]] = 100
    monkeypatch.setattr(HM, 'texture_alpha', lambda path: alpha)
    ways = np.array([(x, y, 8.0) for x, y in ((1, 1), (2, 1), (1, 2), (3, 1), (4, 1), (3, 2))])
    points = ways / np.linalg.norm(ways, axis=1, keepdims=True) * (8.1 + lifted)
    uvs = np.array([(0.05, 0.05), (0.45, 0.05), (0.05, 0.9), (0.55, 0.05), (0.95, 0.05), (0.55, 0.9)])
    shape = points, uvs, np.tile([0.0, 0.0, 1.0], (6, 1)), np.array([[0, 1, 2], [3, 4, 5]])
    monkeypatch.setattr(HM, 'fnv_hair', lambda path: {'nohat': shape, 'hat': shape})
    path, made = _hair_file(monkeypatch, tmp_path), []
    mat = {'decal': True, 'cast_shadows': False, 'two_sided': False, 'aniso_lighting': False, 'alpha_test_ref': 90, 'textures': {}}
    for soft in (True, False):
        nif = HM.head_part(path, _fit(), ('materials/h.bgsm', mat), edge=HM.Edge(path, soft))
        blocks = F.read(nif).blocks if nif else []
        made.append([len(HM.sub_segments(raw)[0]['triangles']) for kind, raw in blocks if kind == 'BSSubIndexTriShape'])
    assert made == [[want] if want else [], [2 - want] if want < 2 else []]


def test_a_soft_edge_is_told_by_fnvs_own_head_not_by_ours(monkeypatch):
    """Locks on FNV's skin stay the edge where our neck is far thinner; as far off FNV's as they are off ours, none."""
    monkeypatch.setattr(HM, 'texture_alpha', lambda path: np.tile(np.array([100, 100, 255, 255, 255], np.uint8), (4, 1)))
    small, fit = _ball(5.0), _fit()
    thin = dataclasses.replace(fit, fo4_mesh=(*small, surface(*small)))
    ways = np.array([(1, 1, 8.0), (2, 1, 8.0), (1, 2, 8.0)] * 2)
    ways /= np.linalg.norm(ways, axis=1, keepdims=True)
    uvs = np.array([(0.05, 0.05), (0.45, 0.05), (0.05, 0.9), (0.55, 0.05), (0.95, 0.05), (0.55, 0.9)])
    tris = np.array([[0, 1, 2], [3, 4, 5]])
    assert HM.halves((ways * 8.3, uvs, None, tris), None, thin)[1].tolist() == [True, False]
    assert not HM.halves((ways * 11, uvs, None, tris), None, thin)[1].any()


def test_a_sheet_nearly_all_on_the_skin_is_blended_whole(monkeypatch):
    """A strip of ten triangles whose last, or last half, lift off: the one goes with its sheet, the half do not. What
    lifts off is cut either way."""
    monkeypatch.setattr(HM, 'texture_alpha', lambda path: np.tile(np.array([100, 100, 255, 255, 255], np.uint8), (4, 1)))
    ways = np.array([(0.2 * i, 0.3 * (i % 2) + 1, 8.0) for i in range(12)])
    ways /= np.linalg.norm(ways, axis=1, keepdims=True)
    uvs, tris = np.tile((0.2, 0.5), (15, 1)), np.array([(i, i + 1, i + 2) for i in range(10)] + [(12, 13, 14)])
    uvs[12:] = (0.7, 0.5)
    for lifted, high, whole in ((3, 8.9, True), (7, 8.9, False), (3, 11.0, True)):
        off = np.where(np.arange(12) >= 12 - lifted, high, 8.2)[:, None]
        points = np.vstack([ways * off, ways[:3] * 8.2 + (0, -3, 0)])
        cut, near, _ = HM.halves((points, uvs, None, tris), None, _fit())
        assert near[:10].all() == whole and near[0] and not near[10]
        assert cut[9:].all() and not cut[0]


def _mohawk(lift: float) -> tuple:
    """(positions, UVs, normals, triangles): a patch 0.3 over the scalp, and one whose last corner is `lift` times out."""
    ways = np.array([(1, 1, 8.0), (2, 1, 8.0), (1, 2, 8.0)] * 2)
    points = ways / np.linalg.norm(ways, axis=1, keepdims=True) * 8.3
    points[5] *= lift
    return points, np.full((6, 2), 0.5), np.tile([0.0, 0.0, 1.0], (6, 1)), np.array([[0, 1, 2], [3, 4, 5]])


@pytest.mark.parametrize('alpha, lift, want', [(100, 1.3, [False, True]), (240, 1.3, [True, True]), (240, 1.0, [False, False])])
def test_a_lock_rooted_on_the_skin_is_cut_and_blended(monkeypatch, alpha, lift, want):
    """A crest is cut too, and solid hair beside it; a head shaved all over isn't."""
    monkeypatch.setattr(HM, 'texture_alpha', lambda path: np.full((4, 4), alpha, np.uint8))
    cut, soft, loose = HM.halves(_mohawk(lift), None, _fit())
    assert cut.tolist() == want and soft.all() and loose.tolist() == ([0, 0, 0, 1, 1, 1] if lift > 1 else [1] * 6)


def test_near_the_skin_only_solid_hair_passes_the_cut(monkeypatch, tmp_path):
    """The cut half's vertices carry vanilla hair's fading alpha, scaled by the cut's level: a texel under SURE fails
    on the scalp, and one at the level passes on the crest. The blended half has none."""
    monkeypatch.setattr(HM, 'texture_alpha', lambda path: np.full((4, 4), 240, np.uint8))
    monkeypatch.setattr(HM, 'fnv_hair', lambda path: {'hair': _mohawk(1.3)})
    path, seen = _hair_file(monkeypatch, tmp_path), {}
    mat = {'decal': False, 'cast_shadows': True, 'two_sided': False, 'aniso_lighting': False, 'alpha_test_ref': 127, 'textures': {}}
    for soft in (False, True):
        nif = F.read(HM.head_part(path, _fit(), ('materials/h.bgsm', mat), 48, HM.Edge(path, soft)))
        shape, _ = HM.sub_segments(next(raw for kind, raw in nif.blocks if kind == 'BSSubIndexTriShape'))
        seen[soft] = {v.get('color') for v in shape['vertices']}, bool(nif.blocks[shape['shader']][1]['flags2'] & HM.VERTEX_COLORS)
    assert seen == {False: ({(255, 255, 255, round(255 * 127 / HM.SURE)), (255,) * 4}, True), True: ({None}, False)}


def test_a_plugins_own_material_reuses_the_hair_its_game_made(monkeypatch, tmp_path):
    """Two plugins' materials, alike but for their paths: made once, each NIF on its own; a decal is made anew."""
    monkeypatch.setattr(HM, 'fnv_hair', lambda path: {'beard': _shape(TRIS)})
    path, made, make = _hair_file(monkeypatch, tmp_path), [], HM._head_part
    monkeypatch.setattr(HM, '_head_part', lambda *a: made.append(a) or make(*a))

    def worn(plugin: str, decal: bool) -> list:
        """The strings of `plugin`'s NIF."""
        mat = {'decal': decal, 'cast_shadows': True, 'two_sided': False, 'aniso_lighting': False, 'alpha_test_ref': 90,
               'textures': {'diffuse': f'{plugin}_d.dds'}}
        return F.read(HM.head_part(path, _fit(), (f'{plugin}.bgsm', mat), 48)).strings
    assert 'game.bgsm' in worn('game', False) and 'mod.bgsm' in worn('mod', False) and len(made) == 1
    assert 'mod.bgsm' in worn('mod', True) and len(made) == 2


def test_hair_over_fnvs_skin_is_lifted_over_a_skin_that_bulges_and_no_farther():
    """Every spot of a cap 0.1 over FNV's ball of 8 ends about GAP over FO4's of 8.2; one inside FNV's stays."""
    small, big = (ST.Skin.of((*ball, surface(*ball))) for ball in (_ball(8.0), _ball(8.2)))
    points, tris = _ball(8.1)
    up = tris[(points[tris][:, :, 2] > 0).all(1)]
    got = ST.over_skin((points, surface(points, up), up), points, (small, big), 1.0)
    heights = np.linalg.norm(surface(got, up)[0], axis=1) - 8.2
    assert heights.min() > ST.GAP / 2 and heights.max() < ST.GAP + 0.1
    inside = points * 7.5 / 8.1
    assert np.allclose(ST.over_skin((inside, surface(inside, up), up), inside, (small, big), 1.0), inside)


def test_a_corner_is_not_pushed_out_for_a_spot_that_does_not_come_free():
    """Two spots 0.2 short: over plain skin the corner goes that far out; against an ear, whose skin goes on as far as
    the spot is moved, not at all."""
    out = np.array([[1.0, 0.0, 0.0]])

    def skin(ear: bool) -> SimpleNamespace:
        """Skin at x = 0.13, or never less than 0.13 over what is held to it."""
        def height(at: np.ndarray) -> tuple:
            """(how far over it each point is, its facing)."""
            return np.full(len(at), -0.13) if ear else at[:, 0] - 0.13, np.repeat(out, len(at), 0)
        return SimpleNamespace(height=height, outward=lambda points: np.repeat(out, len(points), 0))
    corner, spots = np.zeros((1, 3)), (np.zeros((1, 3), int), np.array([[1.0, 0.0, 0.0]]))
    assert np.allclose(ST.lifted(corner, spots, np.array([ST.GAP]), skin(False)), out * 0.2)
    assert np.allclose(ST.lifted(corner, spots, np.array([ST.GAP]), skin(True)), corner)


def test_hair_the_sliders_buried_comes_out_and_its_parts_stay_together(monkeypatch):
    """A cheek grown 0.2 through a cap in two halves: both end over it, their shared rim in one place; a bare head and
    one no slider moved are left as they are."""
    points, tris = _ball(8.1)
    up = tris[(points[tris][:, :, 2] > 0).all(1)]
    left = (points[up][:, :, 0].mean(1) < 0)
    halves = {'Hair': up[left], 'Hairline': up[~left]}

    def head(radius: float) -> SimpleNamespace:
        """A NIF of a skin of `radius` and both halves."""
        ball = _ball(radius)
        return SimpleNamespace(blocks=[('s', ('Skin', *ball)), *(('s', (n, points, t)) for n, t in halves.items())])
    monkeypatch.setattr(WR.nif_file, 'read', head)
    monkeypatch.setattr(WR.nif_file, 'write', lambda nif: nif)
    for name, at in (('positions', 1), ('triangles', 2)):
        monkeypatch.setattr(WR.bake, name, lambda raw, at=at: raw[at])
        monkeypatch.setattr(RS, name, lambda raw, at=at: raw[at])
    monkeypatch.setattr(WR.bake, 'part_shapes', lambda nif: range(3))
    monkeypatch.setattr(WR.bake, 'shape_name', lambda nif, i: nif.blocks[i][1][0])
    monkeypatch.setattr(WR.bake, 'with_positions', lambda raw, moved: (raw[0], moved, raw[2]))
    hairs, skin = frozenset(halves), frozenset({'Skin'})
    hair, line = (raw[1] for _, raw in WR.covered(8.0, 8.2, hairs, skin).blocks[1:])
    for moved, half in ((hair, up[left]), (line, up[~left])):
        assert np.linalg.norm(surface(moved, half)[0], axis=1).min() > 8.2
    rim = np.intersect1d(up[left], up[~left])
    assert len(rim) and np.allclose(hair[rim], line[rim])
    assert WR.covered(8.0, 8.2, frozenset(), skin) == 8.2
    assert np.allclose(WR.covered(8.0, 8.0, hairs, skin).blocks[1][1][1], points)


def test_doubled_hair_cards_keep_a_facing():
    """Two triangles back to back: plain normals cancel, signed ones face as the first does."""
    points, tris, welds = np.vstack([QUAD[:3], QUAD[:3]]), np.array([[0, 1, 2], [3, 5, 4]]), np.array([0, 1, 2, 0, 1, 2])
    signs = RS.one_way(points, tris, welds)
    assert np.allclose(RS.surface_normals(points, tris, welds, signs), [0.0, 0.0, 1.0])
    single = RS.one_way(points[:3], tris[:1], welds[:3])
    assert (single == 1).all()


def _rows(colors: list) -> HP.Rows:
    """Palette rows of `colors` beside a vanilla palette of a dark and a light half with a form in each."""
    vanilla = np.zeros((512, 64, 4), np.uint8)
    vanilla[:256] = 40
    vanilla[256:] = 220
    return HP.Rows(colors, vanilla, [0.25, 0.75])


def test_a_palette_row_draws_fnvs_own_color():
    """Each of three hair colors reads its own row, texture x 2 x HCLR, at every grey."""
    colors = [(20, 10, 5), (22, 10, 5), (120, 100, 60)]
    rows, full = _rows(colors), np.array([200.0, 180.0, 160.0])
    image = np.asarray(Image.open(io.BytesIO(rows.palette(full))), float)
    assert image.shape == (HP.HEIGHT, HP.WIDTH, 4)
    grey = (np.arange(HP.WIDTH) + 0.5) / HP.WIDTH
    for color in colors:
        drawn = image[int(rows.index(color) * HP.HEIGHT), :, :3]
        assert np.abs(drawn - np.minimum(grey[:, None] * full * 2 * color / 255, 255)).max() <= 0.51


def test_a_colors_row_stays_by_the_vanilla_color_nearest_it():
    """More colors than a band holds: every row within REACH of the dark form's, neighbors in place of the rest."""
    colors = [(r, g, 8) for r in range(20) for g in range(20)]
    rows = _rows(colors)
    off = np.array([rows.index(c) for c in colors]) - 0.25
    assert np.abs(off).max() <= HP.REACH + 1 / HP.HEIGHT and len(rows.rows) == 2 * HP.REACH * HP.HEIGHT


def test_a_grey_texture_and_its_color_give_the_texture_back():
    """One tint times grey: the grey channel times the full color is the texture, inside the palette's end texels."""
    grey = np.linspace(0, 240, 64).round()
    drawn = np.dstack([np.tile(grey * k, (4, 1)) for k in (1.0, 0.8, 0.6)] + [np.full((4, 64), 255.0)])
    out, full = HP.grey_texture(drawn)
    assert np.abs(out[..., :1] / 255 * full - drawn[..., :3]).max() < 8
    assert out[..., 0].min() >= int(HP.EDGES[0]) and out[..., 0].max() <= round(HP.EDGES[1])


def test_blended_hair_looks_in_linear_light_as_it_did_in_fnv():
    """Dark hair over skin at every alpha: FNV's blend of the stored colors is FO4's in linear light at ours."""
    alpha = np.linspace(0, 1, 11)
    ours = HP.linear_alpha(alpha)
    linear = (ours * HP.DARK ** HP.GAMMA + 1 - ours) ** (1 / HP.GAMMA)
    assert np.allclose(linear, alpha * HP.DARK + 1 - alpha) and np.allclose(ours[[0, -1]], [0, 1])


@pytest.mark.parametrize('alpha, want', [(255, {'_d': 255, '_h': 255}), (128, {'_d': 169})])
def test_blended_hair_alone_takes_the_new_alpha(monkeypatch, tmp_path, alpha, want):
    """Locks keep their diffuse and get a hairline's beside it; hair painted on the skin is blended whole."""
    own, _ = _own(monkeypatch, tmp_path, 'characters\\head\\headhuman.nif')
    written = {}
    own.heads.write_texture = lambda stem, rgba: written.update({stem: int(rgba[0, 0, 3])})
    own.rows, own._flow = lambda assets: SimpleNamespace(palette=lambda full: b'DDS'), lambda *_: None
    monkeypatch.setattr(OW, 'translucent', lambda source: alpha < 255)
    monkeypatch.setattr(OW.fnv_npc, 'drawn_hair', lambda source, hclr: np.full((4, 4, 4), float(alpha)))
    monkeypatch.setattr(OW.fnv_file, 'read', lambda mesh: SimpleNamespace(blocks=[]))
    assert own._maps(tmp_path / 'hair.dds', None, 'hair', None)['diffuse'] == 'hair_d'
    assert written == {f'hair{end}': value for end, value in want.items()}


def _own(monkeypatch, tmp_path, race_head: str, owned: bool = False, halves: tuple = (False,)) -> tuple:
    """(OwnHair over fakes for a race on `race_head`, whose every hair and beard has the `halves` (blended or not), the
    head parts asked of OwnHeads)."""
    asked = []
    heads = SimpleNamespace(export_dir='x/FalloutNV.esm', made={}, owns=lambda sig, form_id: owned)

    def head_part(key, edid, mesh, female, assets, **look):
        """Records the ask; the key made."""
        asked.append((key, edid, mesh[0], look))
        heads.made[key] = 0x800 + len(asked)
        return heads.made[key]
    fit = SimpleNamespace(fit=lambda sex, model=None: (sex, model))
    heads.head_part = head_part
    heads.builder = SimpleNamespace(equipment=SimpleNamespace(meshes=fit), data_dir=tmp_path, counts=collections.Counter())
    own = OW.OwnHair(heads)
    mesh = tmp_path / 'a.nif'
    mesh.write_bytes(b'')
    monkeypatch.setattr(OW, 'plugin_stem', lambda export_dir: 'FalloutNV')
    monkeypatch.setattr(OW.fnv_npc, 'npc_race', lambda e, edid: (None, {'MalePart[0].Model': race_head}, 'MalePart[0]'))
    monkeypatch.setattr(OW.fnv_npc, 'asset', lambda *_: mesh)
    monkeypatch.setattr(OW.fnv_npc, 'record', lambda *_: {'FormID': '01000ABC', 'EditorID': 'Mop', 'Model.MODL': 'm', 'ICON': 'i'})
    monkeypatch.setattr(OW.hair_mesh, 'fnv_hair', lambda path: {'nohat': ()})
    monkeypatch.setattr(OW.hair_mesh, 'head_part', lambda path, on, material, slot, edge: b'NIF' if edge.soft in halves else None)
    monkeypatch.setattr(OW.bgsm, 'write', str.encode)
    own._texture, own._material = lambda name: mesh, lambda m, t, a, soft: (f'materials\\{soft}.bgsm', f'soft {soft}')
    own.held = SimpleNamespace(row={(1, 2, 3): 5, (0, 0, 255): 4})
    return own, asked


def test_a_hair_is_one_part_per_head_it_is_worn_on_and_keeps_a_mods_old_ids(monkeypatch, tmp_path):
    """An old man's hair is made on the old head and named so; a mod's own is handed its old key of every color."""
    npc = {'EditorID': 'Man', 'HNAM.Hair': '01000ABC'}
    young, asked = _own(monkeypatch, tmp_path, 'Characters\\Head\\HeadHuman.NIF', owned=True)
    young.hair(npc, False, None)
    assert asked == [('HAIR 01000ABC male', 'FNV_Mop_male', 'fnv\\own\\falloutnv\\Mop_male.nif', {
        'moves': False, 'own': True, 'kind': hair.HAIR,
        'legacy': ('HAIR 01000ABC male 0000ff', 'HAIR 01000ABC male 010203')})]
    old, asked = _own(monkeypatch, tmp_path, 'Characters\\Head\\HeadOld.NIF')
    assert old.hair(npc, False, None) == old.hair(npc, False, None) and len(asked) == 1
    assert asked[0][0] == 'HAIR 01000ABC male_headold' and asked[0][3]['legacy'] == ()
    mods, asked = _own(monkeypatch, tmp_path, 'Mod Race\\HeadOld.NIF')
    assert mods.hair(npc, False, None) and asked[0][0] == 'HAIR 01000ABC male_mod_race_headold'


def test_a_hairs_blended_half_is_an_extra_part_of_the_cut_one(monkeypatch, tmp_path):
    """The hairline first, its key the hair's; the hair lists it. A hair on the skin whole is the blended half."""
    own, asked = _own(monkeypatch, tmp_path, 'characters\\head\\headhuman.nif', halves=(False, True))
    npc = {'EditorID': 'Man', 'HNAM.Hair': '01000ABC'}
    assert own.hair(npc, False, None) == 0x802
    assert [a[:3] for a in asked] == [
        ('HAIR 01000ABC male hairline', 'FNV_Mop_male_Hairline', 'fnv\\own\\falloutnv\\Mop_male_hairline.nif'),
        ('HAIR 01000ABC male', 'FNV_Mop_male', 'fnv\\own\\falloutnv\\Mop_male.nif')]
    assert asked[0][3] == {'extra': True, 'moves': False, 'own': True} and asked[1][3]['extras'] == (0x801,)
    assert {p.name for p in (tmp_path / 'materials').iterdir()} == {'False.bgsm', 'True.bgsm'}
    (tmp_path / 'shaved').mkdir()
    shaved, asked = _own(monkeypatch, tmp_path / 'shaved', 'characters\\head\\headhuman.nif', halves=(True,))
    assert shaved.hair(npc, False, None) == 0x801 and 'extras' not in asked[0][3]
    assert [p.name for p in (tmp_path / 'shaved/materials').iterdir()] == ['True.bgsm']


@pytest.mark.parametrize('partial, soft, flow, want', [
    (False, False, True, ('LOCKS', 90, False, 'a_d.dds', 'a_f.dds', '.bgsm')),
    (False, False, False, ('LOCKS', 90, False, 'a_d.dds', '', '.bgsm')),
    (False, True, True, ('LOCKS', 90, True, 'a_h.dds', '', '_hairline.bgsm')),
    (True, True, True, ('PAINTED', 90, None, 'a_d.dds', '', '.bgsm')),
    (True, False, True, ('LOCKS', 127, False, 'a_d.dds', 'a_f.dds', '_locks.bgsm'))])
def test_each_half_of_a_hair_wears_vanillas_material_for_it(monkeypatch, tmp_path, partial, soft, flow, want):
    """Locks cut, or blended as a hairline on a diffuse of its own; a partly clear texture blended as vanilla's shaved
    hair, or cut where its changed alpha is the locks' 90. Cut locks with a flow map alone are shaded as hair."""
    own, _ = _own(monkeypatch, tmp_path, 'characters\\head\\headhuman.nif')
    del own._material
    monkeypatch.setattr(OW.hair_mesh, 'two_sided', lambda path: False)
    monkeypatch.setattr(OW, 'translucent', lambda source: partial)
    monkeypatch.setattr(OW.bgsm, 'read', lambda raw: {'of': raw, 'alpha_test_ref': 90, 'textures': {'glow': 'vanilla'},
                                                     **dict.fromkeys(('hair', 'glowmap'), raw == 'LOCKS')})
    own._maps = lambda *_: {'diffuse': 'a_d', 'normal': 'a_n'} | ({'glow': 'a_f'} if flow else {})
    monkeypatch.setattr(own, 'folder', lambda: 'a')
    monkeypatch.setattr(OW, 'texture_source', lambda name: 'textures\\.dds')
    archives = SimpleNamespace(read=lambda path: 'PAINTED' if path == OW.PAINTED else 'LOCKS')
    path, mat = own._material(tmp_path, 'hair.dds', SimpleNamespace(archives=archives), soft)
    assert (mat['of'], mat['alpha_test_ref'], mat.get('alpha_blend', None if mat['of'] == 'PAINTED' else False),
            mat['textures']['diffuse'], mat['textures']['glow'], path.removeprefix('materials\\a')) == want
    assert mat['hair'] == mat['glowmap'] == bool(want[4])


def test_a_hair_that_draws_nothing_leaves_the_person_bald(monkeypatch, tmp_path):
    """YUP's HairNone, one hidden shape: the hair part with no mesh, and nothing made of its own."""
    box = HM.NifFormat.NiTriShape()
    box.flags = 15
    monkeypatch.setattr(HM.fnv_file, 'read', lambda path: SimpleNamespace(blocks=[box]))
    assert HM.fnv_hair('none.nif') == {}
    own, asked = _own(monkeypatch, tmp_path, 'characters\\head\\headhuman.nif')
    own.heads.no_hair = lambda: 0x900
    monkeypatch.setattr(OW.hair_mesh, 'fnv_hair', lambda path: {})
    assert own.hair({'EditorID': 'Man', 'HNAM.Hair': '01000ABC'}, False, None) == 0x900 and not asked


def test_a_beard_and_mustache_are_one_facial_hair_with_an_extra(monkeypatch, tmp_path):
    """Two parts: the second an extra part of the first, whose key names both; no part, no beard."""
    own, asked = _own(monkeypatch, tmp_path, 'characters\\head\\headhuman.nif')
    parts = [(0x10, 'Goatee', 'g.nif'), (0x20, 'Mustache', 'm.nif')]
    monkeypatch.setattr(OW, 'face_shape', lambda nif: (None,))
    monkeypatch.setattr(OW.sculpt, 'load_basis', lambda female: (None, None, None))
    monkeypatch.setattr(OW.fnv_npc, 'frame', lambda *_: None)
    monkeypatch.setattr(OW.fnv_npc, 'facial_parts', lambda e, at: parts)
    monkeypatch.setattr(OW.fnv_npc, 'part_texture', lambda e, part: {0x20: 'thin.dds'}.get(part, ''))
    drawn = []
    own._material = lambda m, texture, a, soft: drawn.append(texture) or ('materials\\a.bgsm', 'a')
    monkeypatch.setattr(OW.hair, 'fnv_shape', lambda mesh: (None, None, None, 'beard.dds'))
    assert own.beard({'EditorID': 'Man'}, False, None) == 0x802
    assert [a[0] for a in asked] == ['BEARD 00000020 male extra', 'BEARD 00000010+00000020 male']
    assert asked[0][3] == {'moves': True, 'own': True, 'extra': True}
    assert set(drawn) == {"thin.dds", "beard.dds"}
    assert asked[1][3] == {'moves': True, 'own': True, 'kind': hair.FACIAL_HAIR, 'extras': (0x801,)}
    parts.clear()
    assert own.beard({'EditorID': 'Man'}, False, None) is None


def test_a_beard_lists_the_blended_half_of_every_part(monkeypatch, tmp_path):
    """A goatee and a mustache of two halves each: the beard's extras are the mustache, its stubble and the beard's."""
    own, asked = _own(monkeypatch, tmp_path, 'characters\\head\\headhuman.nif', halves=(False, True))
    monkeypatch.setattr(OW, 'face_shape', lambda nif: (None,))
    monkeypatch.setattr(OW.sculpt, 'load_basis', lambda female: (None, None, None))
    monkeypatch.setattr(OW.fnv_npc, 'frame', lambda *_: None)
    monkeypatch.setattr(OW.fnv_npc, 'facial_parts', lambda e, at: [(0x10, 'Goatee', 'g.nif'), (0x20, 'Mustache', 'm.nif')])
    monkeypatch.setattr(OW.fnv_npc, 'part_texture', lambda e, part: '')
    monkeypatch.setattr(OW.hair, 'fnv_shape', lambda mesh: (None, None, None, 'beard.dds'))
    lead = own.beard({'EditorID': 'Man'}, False, None)
    made = own.heads.made
    assert lead == made['BEARD 00000010+00000020 male'] and all(look['moves'] for *_, look in asked)
    assert [look.get('extras') for *_, look in asked] == [None, None, None, (
        made['BEARD 00000020 male extra'], made['BEARD 00000020 male extra hairline'],
        made['BEARD 00000010+00000020 male hairline'])]
