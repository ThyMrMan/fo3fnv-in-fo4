"""FNV's painted eyes are cleared from its face textures; the rest of each texture is untouched.

See: docs/fork/fo4_facegen_plan.md#eye-paint
"""

import numpy as np

from fo4_import.face import eye_paint
from fo4_import.face.fnv_head import FnvHead

#: Grid columns and rows of the test head: a flat sheet from x -8 to 8, z 0 to 12.
WIDE, HIGH = 17, 13


def sheet(holes: list) -> FnvHead:
    """A flat head whose grid cells (column, row) in `holes` are open; UVs run across the sheet."""
    points = np.array([(c - (WIDE - 1) / 2, 0.0, r) for r in range(HIGH) for c in range(WIDE)], float)
    tris = [t for r in range(HIGH - 1) for c in range(WIDE - 1) if (c, r) not in holes
            for a in [r * WIDE + c] for t in ((a, a + 1, a + WIDE), (a + 1, a + WIDE + 1, a + WIDE))]
    uvs = np.column_stack([points[:, 0] / (WIDE - 1) + 0.5, points[:, 2] / (HIGH - 1)])
    return FnvHead(points, np.array(tris), points, uvs)


def test_only_the_rows_round_the_eye_holes_are_painted():
    """An eye hole's three rows count, the sheet's outer edge and a hole across the middle (the mouth) do not."""
    eyes = sheet([(4, 6), (11, 6)])
    rows = eye_paint.eye_rows(eyes.mean, eyes.triangles)
    middle = eyes.mean[eyes.triangles].mean(1)
    assert rows.any() and (np.abs(np.abs(middle[rows, 0]) - 3.5) < 4).all() and (np.abs(middle[rows, 2] - 6.5) < 4).all()
    mouth = sheet([(7, 3), (8, 3)])
    assert not eye_paint.eye_rows(mouth.mean, mouth.triangles).any()


def test_the_paint_is_filled_from_the_skin_round_it():
    """Black eyes on a skin that brightens across come out as that skin; texels outside the paint stay the same
    and a missing piece stays missing."""
    head = sheet([(4, 6), (11, 6)])
    skin = np.repeat(np.linspace(50, 200, 64)[None, :, None], 64, 0).repeat(3, 2)
    mask = eye_paint.painted(head.mean, head.triangles, head.uvs, (64, 64))
    drawn = skin.copy()
    drawn[mask] = 0
    clean, none = eye_paint.cleared(head, (drawn, None))
    assert mask.any() and none is None
    assert (clean[~mask] == drawn[~mask]).all()
    np.testing.assert_allclose(clean, skin, atol=1e-6)


def test_a_head_without_eye_holes_keeps_its_texture():
    """No hole beside the middle: the texture comes back as it was."""
    image = np.random.default_rng(3).uniform(0, 255, (32, 32, 3))
    assert (eye_paint.cleared(sheet([]), (image,))[0] == image).all()
