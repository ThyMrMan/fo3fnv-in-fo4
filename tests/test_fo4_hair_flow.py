"""Flow maps of converted hair: the strands' line, their root end, and hair that gets none; the preview's shine on them.

See: docs/fork/fo4_hair_shading.md
"""

import numpy as np
import pytest

from fo4_import.app.preview import render as RD
from fo4_import.app.preview.materials import Materials, Surface, Texture
from fo4_import.app.preview.scene import Part
from fo4_import.face import hair_flow as HF

#: A texture's side.
SIZE = 128


def _striped(across: int, down: int) -> np.ndarray:
    """An RGBA texture of stripes, light to dark along (`across`, `down`)."""
    v, u = np.mgrid[:SIZE, :SIZE]
    grey = 127 + 100 * np.sin((u * across + v * down) * 2 * np.pi / 8)
    return np.dstack([grey, grey, grey, np.full_like(grey, 255)]).astype(np.uint8)


def _sheet(top: float, bottom: float) -> tuple:
    """A flat hair, its texture's top at height `top`, bottom at `bottom`."""
    points = np.array([(-1, 0, top), (1, 0, top), (1, 0, bottom), (-1, 0, bottom)], float)
    uvs = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
    return points, uvs, None, np.array([[0, 1, 2], [0, 2, 3]])


def _ways(texture: np.ndarray, *sheets: tuple) -> np.ndarray:
    """The flow of `texture` on `sheets` as (U, V), past the texture's edges."""
    return (HF.flow(texture, list(sheets))[16:-16, 16:-16, :2] / 127.5 - 1).reshape(-1, 2)


@pytest.mark.parametrize('top, bottom, root', [(10.0, 0.0, -1), (0.0, 10.0, 1)])
def test_flow_runs_along_the_strands_to_their_root_on_top(top, bottom, root):
    """Strands down the texture, hung either way up."""
    ways = _ways(_striped(1, 0), _sheet(top, bottom))
    assert np.abs(ways[:, 0]).max() < 0.35 and (ways[:, 1] * root > 0.9).all()


def test_flow_follows_slanted_strands():
    """Strands at 45 degrees are followed though the root is straight up."""
    ways = _ways(_striped(1, 1), _sheet(10.0, 0.0))
    assert np.allclose(np.median(ways, axis=0), (0.7, -0.7), atol=0.06)


def test_every_hair_wearing_a_texture_counts():
    """Two hairs hung one way outvote one hung the other."""
    ways = _ways(_striped(1, 0), _sheet(0.0, 10.0), _sheet(10.0, 0.0), _sheet(10.0, 0.0))
    assert (ways[:, 1] < -0.9).all()


def test_cropped_hair_has_no_flow_map():
    """Dots in every direction, and a texture no hair shows."""
    dots = np.random.default_rng(1).integers(60, 200, (512, 512, 1)).repeat(4, 2).astype(np.uint8)
    dots[..., 3] = 255
    assert HF.flow(dots, [_sheet(10.0, 0.0)]) is None
    clear = _striped(1, 0)
    clear[..., 3] = 0
    assert HF.flow(clear, [_sheet(10.0, 0.0)]) is None and HF.flow(_striped(1, 0), [_sheet(10.0, 10.0)]) is None


def test_curly_hair_has_no_flow_map():
    """Plain strands that keep turning round."""
    v, u = np.mgrid[:512, :512]
    grey = 127 + 100 * np.sin(np.hypot(u % 32 - 16, v % 32 - 16) * 2 * np.pi / 8)
    curls = np.dstack([grey, grey, grey, np.full_like(grey, 255)]).astype(np.uint8)
    assert HF.flow(curls, [_sheet(10.0, 0.0)]) is None


def test_a_strip_has_its_root_at_one_end():
    """Two strips, half of each told the other way: most of it decides, and a patch of no one way is left."""
    seen = np.ones((40, 60), bool)
    seen[:, 20] = seen[:, 40] = False
    run, way = np.zeros((40, 60, 2)), np.zeros((40, 60, 2))
    run[..., 1], way[..., 1] = -1, -1
    run[25:, :20, 1] = way[25:, :20, 1] = 1
    run[10:, 21:40, 1] = way[10:, 21:40, 1] = 1
    run[20:, 41:] = 1, 0
    one = HF._one_way(run, way, seen)
    assert (one[:, :20, 1] == -1).all() and (one[:, 21:40, 1] == 1).all() and (one[:, 41:] == run[:, 41:]).all()


@pytest.mark.parametrize('hair, glowmap', [(True, True), (True, False), (False, True)])
def test_only_a_hair_materials_glow_map_is_a_flow_map(monkeypatch, hair, glowmap):
    """A glow map on anything else glows."""
    maps = dict.fromkeys(('diffuse', 'normal', 'smooth_spec', 'greyscale'), '') | {'glow': 'flow'}
    material = {'textures': maps, 'hair': hair, 'glowmap': glowmap, 'specular': False, 'alpha_test': False,
                'alpha_blend': False, 'two_sided': True}
    materials = Materials(None)
    monkeypatch.setattr(materials, '_material', lambda name: material)
    monkeypatch.setattr(materials, 'texture', lambda path, whole=False: path or None)
    assert materials.surface(Part('Hair', None, None, None, None)).flow == ('flow' if hair and glowmap else None)


def test_a_heads_own_shader_names_its_flow_map(monkeypatch):
    """A FaceGen head's hair, of no material file."""
    materials = Materials(None)
    monkeypatch.setattr(materials, 'texture', lambda path, whole=False: path or None)
    part = Part('Hair', None, None, None, None, textures=['d', 'n', 'flow', '', '', '', '', ''])
    assert materials.surface(part).flow is None
    part.flow = True
    assert materials.surface(part).flow == 'flow'


def _shine(way: 'tuple | None') -> np.ndarray:
    """The brightness down the middle of a lying half pipe lit from the side, its strands running (U, V) `way`."""
    turn = np.linspace(-1.4, 1.4, 41)
    points = np.array([(np.cos(t), x, np.sin(t)) for t in turn for x in (-1, 1)], np.float32)
    normals = np.array([(np.cos(t), 0, np.sin(t)) for t in turn for _ in (0, 1)], np.float32)
    uvs = np.array([(x, 0.5 - t / 2.8) for t in turn for x in (0, 1)], np.float32)
    tris = np.array([t for i in range(0, 80, 2) for t in ((i, i + 1, i + 3), (i, i + 3, i + 2))], np.uint32)
    grey = Texture(1, 1, bytes((90, 90, 90, 255)))
    run = way and Texture(1, 1, bytes((*np.rint((np.array((*way, 0)) + 1) * 127.5).astype(int), 255)))
    surface = Surface(grey, None, Texture(1, 1, bytes((0, 0, 0, 255))), -1, False, True, flow=run)
    try:
        image = RD.render_image([Part('Hair', points, normals, uvs, tris)], [surface], (64, 64),
                                RD.Camera(yaw=0, pitch=0, light=80))
    except Exception as error:
        pytest.skip(f'no OpenGL 3.3 here: {error}')
    return np.asarray(image)[:, 32, 0].astype(int)


def test_the_shine_is_a_band_across_the_strands():
    """Light added in a few rows, and in others when the strands are turned round."""
    plain = _shine(None)
    up, down = _shine((0, -1)) - plain, _shine((0, 1)) - plain
    assert up.max() > 30 and down.max() > 30 and (up > 10).sum() < 12 and min(up.min(), down.min()) >= 0
    assert abs(int(up.argmax()) - int(down.argmax())) > 3
