"""A converted face has FNV's brows and no other: the painted one of its head skin, moved off the stock skin, and its
brow meshes drawn over it.

See: docs/fork/fo4_facegen_plan.md#fnv-brows
"""

import numpy as np
import pytest
from PIL import Image

from fo4_import.face import brows, npc_skin, tint
from fo4_import.face.fnv_head import FnvHead
from fo4_import.face.texture import face_colours
from tests.test_fo4_eye_paint import sheet

#: Test head with eye holes at |x| 3 to 4, z 6 to 7, so its painted brows' boxes are |x| 2.5 to 4.6, z 7.2 to 8.3.
HEAD = sheet([(4, 6), (11, 6)])
SIDE = 64


def _texels() -> tuple:
    """(|x|, z) of each texel of HEAD's texture at SIDE."""
    at = (np.arange(SIDE) + 0.5) / SIDE
    x, z = np.meshgrid(at * 16 - 8, at * 12)
    return np.abs(x), z


def _drawn(skin: float, brow: float) -> np.ndarray:
    """A head skin of value `skin` with a brow of value `brow` painted well inside both boxes."""
    across, up = _texels()
    image = np.full((SIDE, SIDE, 3), skin)
    image[(across > 3) & (across < 4.2) & (up > 7.5) & (up < 8)] = brow
    return image


def test_the_box_is_over_each_eye_hole_and_not_behind_it():
    """The mask is the box over both holes; the back of the skull at that height and a head with no holes have none."""
    back = sheet([])
    both = FnvHead(np.vstack([HEAD.mean, back.mean - [0, 9, 0]]), np.vstack([HEAD.triangles, back.triangles + len(HEAD.mean)]),
                   None, np.vstack([HEAD.uvs * [0.5, 1], back.uvs * [0.5, 1] + [0.5, 0]]))
    mask = brows.over_eyes(both.mean, both.triangles, both.uvs)
    rows, cols = np.nonzero(mask)
    x, z = np.abs((cols + 0.5) / brows.SIZE * 32 - 8), (rows + 0.5) / brows.SIZE * 12
    assert mask.any() and cols.max() < brows.SIZE / 2
    np.testing.assert_allclose([x.min(), x.max(), z.min(), z.max()], [2.5, 4.6, 7.2, 8.3], atol=0.04)
    assert not brows.over_eyes(back.mean, back.triangles, back.uvs).any()


@pytest.mark.parametrize('race', [None, _drawn(90.0, 90.0) - _drawn(150.0, 30.0)])
def test_the_stock_brow_moves_to_the_races_skin(race):
    """The stock skin comes back without its brow, the skin drawn is the same, and texels off the brows do not move."""
    stock, offset = _drawn(150.0, 30.0), np.ones((SIDE, SIDE, 3))
    bare, kept, own = brows.carried(HEAD, (stock, offset, race))
    np.testing.assert_allclose(bare, 150.0, atol=1e-6)
    assert kept is offset
    np.testing.assert_allclose(bare + own, stock + (0 if race is None else race))


@pytest.mark.parametrize('skin, brow, darker', [(None, 30.0, True), (90.0, 90.0, False), (90.0, 20.0, True)])
def test_a_base_npcs_face_gets_the_brow_its_race_skin_has(skin, brow, darker):
    """On FO4's browless face: a stock race's painted brow and a race skin's show, and one without stays without."""
    stock = _drawn(150.0, 30.0)
    race = None if skin is None else _drawn(skin, brow) - stock
    pieces = brows.carried(HEAD, (stock, np.zeros((SIDE, SIDE, 3)), race))
    template = np.full((SIDE, SIDE, 3), 100, np.uint8)
    points = HEAD.mean + np.column_stack([np.zeros(len(HEAD.mean)), 6 - 0.04 * (HEAD.mean ** 2).sum(1), np.zeros(len(HEAD.mean))])
    bulged = FnvHead(points, HEAD.triangles, points, HEAD.uvs)
    out = face_colours(template, (points, HEAD.uvs, HEAD.triangles), bulged, pieces, 'T1')[0]
    across, up = _texels()
    on, off = out[(np.abs(across - 3.6) < 0.2) & (np.abs(up - 7.75) < 0.1)], out[(across < 2) & (up > 7) & (up < 8)]
    assert len(on) and len(off) and np.ptp(off) < 1
    assert (on < off.mean() * 0.6).all() if darker else np.allclose(on, off.mean(), atol=1)


def test_the_brow_meshes_go_over_the_skin_at_their_alpha():
    """Solid, none and half alpha; the skin's own alpha stays."""
    skin, drawn = np.full((1, 3, 4), 100.0), np.array([[[20, 20, 20, 255], [20, 20, 20, 0], [0, 0, 0, 127.5]]])
    assert npc_skin.browed(skin, drawn).tolist() == [[[20, 20, 20, 100], [100] * 4, [50, 50, 50, 100]]]


@pytest.mark.skipif(not all(p(f).exists() for p in (brows.basis_path, tint.basis_path) for f in (False, True)),
                    reason='needs the face bases')
@pytest.mark.parametrize('female', [False, True])
def test_the_browless_face_is_the_template_but_for_its_brow(female):
    """The measured faces differ over the eyes alone, where the template's brow is darker."""
    bare, whole = (np.asarray(Image.fromarray(f).resize((512, 512), Image.BOX))[..., :3].astype(float)
                   for f in (brows.face(female), tint.load_basis(female)[2]))
    rows, cols = np.nonzero(np.abs(bare - whole).max(-1) > 4)
    assert len(rows) > 1000 and rows.min() > 512 * 0.18 and rows.max() < 512 * 0.33
    assert (whole[rows, cols].mean() < bare[rows, cols].mean() - 10) and cols.min() > 512 * 0.25 and cols.max() < 512 * 0.75
