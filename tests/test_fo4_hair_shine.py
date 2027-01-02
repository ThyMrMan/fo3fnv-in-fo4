"""The preview's shine on hair with a flow map, as the game's: which maps are flow maps, and where the shine lies.

See: docs/fork/fo4_hair_shading.md#formula
"""

import numpy as np
import pytest

from fo4_import.app.preview import render as RD
from fo4_import.app.preview.materials import Materials, Surface, Texture
from fo4_import.app.preview.scene import Part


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
