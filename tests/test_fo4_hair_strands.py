"""Hair textures drawn finer: still the painting, with strands along its own; cropped hair, fades and large ones left.

See: docs/fork/fo4_hair_shading.md#strands
"""

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter

from fo4_import.face import hair_flow as HF
from fo4_import.face import hair_strands as HS

#: A painting's side.
SIZE = 96


def _painting(alpha: int = 255, strong: float = 20) -> np.ndarray:
    """A grey RGBA hair of slanted strands, `strong` dark to light."""
    v, u = np.mgrid[:SIZE, :SIZE]
    grey = 127 + strong * np.sin((u + v) * 2 * np.pi / 8) + 20 * np.sin((u + v) * 2 * np.pi / 32)
    return np.dstack([grey, grey, grey, np.full_like(grey, alpha)]).astype(np.uint8)


def _back(fine: np.ndarray, by: int) -> np.ndarray:
    """`fine` evened out to the painting's texels."""
    return fine.reshape(len(fine) // by, by, -1, by, 4).astype(float).mean((1, 3))


def test_finer_hair_is_still_its_painting():
    """Four times larger; back at its size and evened out a little, the same greys."""
    paint = _painting()
    fine = HS.finer(paint)
    assert fine.shape == (4 * SIZE, 4 * SIZE, 4) and (fine[..., 3] == 255).all()
    apart = gaussian_filter((_back(fine, 4) - paint)[..., 0], 2, mode='wrap')
    assert np.abs(apart).max() < 4 and paint[..., 0].std() > 15


def test_strong_strands_are_calmed_to_fo4s():
    """Strands of any strength past FO4's come out as strong as FO4's; weaker ones are left."""
    weak, strong = _painting(strong=10), _painting(strong=70)
    assert np.allclose(HS.calmer(weak), weak[..., 0], atol=0.1)
    grey = HS.calmer(strong)
    assert 0.1 < grey.std() / grey.mean() < 0.2 < strong[..., 0].std() / strong[..., 0].mean()
    assert abs(grey.mean() - strong[..., 0].mean()) < 2


def test_a_wide_dark_shade_stays():
    """What is wider than strands (a part, a hair tie) keeps its depth beside calmed strands."""
    paint = _painting(strong=70)
    paint[:, SIZE // 2:, :3] //= 2
    grey = HS.calmer(paint)
    light, dark = grey[:, 8:40].mean(), grey[:, 56:88].mean()
    assert dark / light == pytest.approx(0.5, abs=0.05)


def test_the_drawn_strands_run_along_the_painted():
    """What is finer than the painting shows changes across its strands, not along them."""
    fine = HS.finer(_painting())[..., 0].astype(float)
    near = fine - gaussian_filter(fine, 2, mode='wrap')
    along, across = near - np.roll(near, (2, -2), (0, 1)), near - np.roll(near, (2, 2), (0, 1))
    assert near.std() > 5 and across.std() > 2 * along.std()


def test_the_same_painting_is_drawn_the_same():
    """Every build's textures are the same bytes."""
    assert (HS.finer(_painting()) == HS.finer(_painting())).all()


def test_cropped_hair_gets_no_strands():
    """Dots: what is drawn on them runs no way."""
    dots = np.random.default_rng(1).integers(100, 160, (512, 512, 1)).repeat(4, 2).astype(np.uint8)
    dots[..., 3] = 255
    paint = _painting()
    assert not HS._clear(HF.strands(dots), dots[..., 3] > 0).any()
    assert HS._clear(HF.strands(paint), paint[..., 3] > 0).all()


def test_a_half_clear_scalp_is_not_frayed():
    """Alpha with no edge stays even."""
    fine = HS.finer(_painting(alpha=120))
    assert np.ptp(fine[..., 3].astype(int)) <= 2


@pytest.mark.parametrize('side, by', [(256, 4), (512, 4), (1024, 2), (2048, 1), (4096, 1)])
def test_no_hair_is_drawn_larger_than_fo4s(side, by):
    """A mod's own large texture is left as it is."""
    assert HS.times((side, side, 4)) == by


def test_a_flow_map_is_as_large_as_the_finer_hair():
    """The same ways, larger, each texel keeping its root end."""
    paint = _painting()
    sheet = np.array([(-1, 0, 9), (1, 0, 9), (1, 0, 0), (-1, 0, 0)], float), np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
    worn = [(*sheet, None, np.array([[0, 1, 2], [0, 2, 3]]))]
    plain, large = HF.flow(paint, worn), HF.flow(paint, worn, HS.finer(paint))
    assert large.shape == (4 * SIZE, 4 * SIZE, 4)
    ways = (_back(large, 4)[..., :2] / 127.5 - 1) * (plain[..., :2] / 127.5 - 1)
    assert (ways[8:-8, 8:-8].sum(-1) > 0.8).all()
