"""The model compare tool: whose versions an object has, what a swap list says, and how a difference is called.

See: docs/fork/fo4_model_compare.md#versions
"""

import json
from types import SimpleNamespace

import moderngl
import numpy as np
import pytest

from fo4_import.app.compare import library, window
from fo4_import.app.compare.measure import Difference, Studio, apart
from fo4_import.app.compare.split import draw_split
from fo4_import.app.compare.trial import Loose, texture_detail
from fo4_import.app.preview.materials import Materials, Surface
from fo4_import.app.preview.render import Camera
from fo4_import.app.preview.scene import Part

SWAPS = """; a comment|x
[Forms]
0x0001A332~FalloutNV.esm, Barrel02|P6BarrelA,P6BarrelB|NONE|100
[Forms|SomeCell]
0x12|Other
[Properties]
Barrel03|scaleA(1)
"""


def put(path, data=b''):
    """Write `data` at `path`, its folders made."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def library_of(tmp_path, monkeypatch):
    """A Library of one plate, a base pack and two mods, one with two options."""
    textures = ['junk/plate.dds']
    put(tmp_path / 'objects.json', json.dumps({'junk/plate.nif': {'placed': 3, 'textures': textures},
                                               'junk/cup.nif': {'placed': 9, 'textures': []}}).encode())
    put(tmp_path / 'base/textures/junk/plate.dds')
    put(tmp_path / 'mods/Plates/A/Meshes/Junk/Plate.NIF')
    put(tmp_path / 'mods/Plates/B/textures/junk/plate.dds')
    put(tmp_path / 'mods/Shiny/textures/shared/shiny_e.dds')
    monkeypatch.setattr(library, 'models', lambda export: {'00000012': 'junk/plate.nif', 'other': 'junk/cup.nif'})
    return library.Library(tmp_path, tmp_path, tmp_path / 'mods', (tmp_path / 'base',))


def test_swap_list_lines():
    """Several bases on a line each get its swaps; other sections are left out."""
    assert library.swaps(SWAPS) == [('0x0001A332~FalloutNV.esm', ['P6BarrelA', 'P6BarrelB']),
                                    ('Barrel02', ['P6BarrelA', 'P6BarrelB']), ('0x12', ['Other'])]


@pytest.mark.parametrize('name, known', [('0x0001A332~FalloutNV.esm', '0001A332'), ('0x12', '00000012'), ('Barrel02', 'barrel02')])
def test_form_name(name, known):
    """Ids become eight digits, EditorIDs lowercase."""
    assert library.form_name(name) == known


def test_versions_in_order(tmp_path, monkeypatch):
    """The game's, the base's, then each option of each mod that changes it, its own folder first and the base last."""
    found = library_of(tmp_path, monkeypatch)
    versions = found.versions('junk/plate.nif')
    assert [v.name for v in versions] == ['Original', 'base', 'Plates: A', 'Plates: B']
    assert [p.name for p in versions[3].layers] == ['B', 'A', 'base']
    assert found.changed() == ['junk/plate.nif']


def test_swapped_object_is_a_version(tmp_path, monkeypatch):
    """An object a mod's swap list names for a model is drawn from that mod."""
    put(tmp_path / 'mods/Plates/A/BaseObjectSwapper/list.ini', SWAPS.encode())
    last = library_of(tmp_path, monkeypatch).versions('junk/plate.nif')[-1]
    assert (last.name, last.model, last.folder) == ('Plates: A: Other', 'junk/cup.nif', 'Plates: A')


def test_reflection_maps_are_not_named(tmp_path):
    """An object's shared reflection map is no texture of its own."""
    put(tmp_path / 'a.nif', b'\x14\0\0\0textures\\junk\\a.dds\x18\0\0\0textures\\shared\\b_e.dds\0')
    assert library.named_textures(tmp_path / 'a.nif') == ['junk/a.dds']


@pytest.mark.parametrize('outline, color, words', [(1, 1, 'hard to notice'), (.95, 1, 'small change'), (1, 15, 'clear change'),
                                                   (.5, 0, 'different look')])
def test_difference_words(outline, color, words):
    """The worse of outline and color names the difference."""
    assert Difference(outline, color).words() == words


def test_colors_apart():
    """Black and white are 100 apart; what lies outside both outlines doesn't count."""
    black, where = np.zeros((192, 192, 3), np.uint8), np.ones((192, 192), bool)
    assert apart(black, black + 255, where) == pytest.approx(100, abs=.1)
    assert apart(black, black + 255, ~where) == 0


def test_glass_has_an_outline():
    """A blended part covers what it is drawn on, like an opaque one."""
    points = np.array([(0, 0, 0), (9, 0, 0), (0, 9, 0), (0, 0, 9)], np.float32)
    part = Part('glass', points, points / 9, points[:, :2] / 9, np.array([(0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)], np.uint32))
    studio = Studio()
    one, other = (SimpleNamespace(parts=[part], surfaces=[Surface(None, None, None, -1, blend, True)]) for blend in (False, True))
    found = studio.difference(one, other)
    studio.ctx.release()
    assert found.outline == 1


def test_part_without_a_texture(tmp_path):
    """A part that names no color texture has no path, not a folder's."""
    bare = Part('bare', np.zeros((3, 3)), np.zeros((3, 3)), np.zeros((3, 2)), np.zeros((1, 3), np.uint32))
    assert not Materials(Loose(tmp_path)).diffuse_path(bare)


def test_texture_detail():
    """A 1024 texture over a 32-unit square is 32 texels a unit."""
    square = SimpleNamespace(positions=np.array([(0, 0, 0), (32, 0, 0), (0, 32, 0)]), uvs=np.array([(0, 0), (1, 0), (0, 1)]),
                             triangles=np.array([(0, 1, 2)]))
    assert texture_detail([square], [(1024, 1024)]) == pytest.approx(32)
    assert texture_detail([], []) == 0


def test_split_keeps_each_side():
    """Each renderer's clear stays on its side of the divider."""
    ctx = moderngl.create_standalone_context(require=330)
    fbo = ctx.framebuffer([ctx.renderbuffer((100, 10), 4)], ctx.depth_renderbuffer((100, 10)))

    def side(red):
        """A stand-in Renderer that fills its side."""
        return SimpleNamespace(draw=lambda f, camera: (f.use(), f.clear(red, 0, 0, 1)))

    draw_split(fbo, (side(1), side(0)), Camera(), 0.3)
    row = np.frombuffer(fbo.read(components=3, alignment=1), np.uint8).reshape(10, 100, 3)[5]
    ctx.release()
    assert (row[:29, 0] == 255).all() and (row[31:] == 0).all() and row[30, 1] > 100


def test_picks_are_kept(tmp_path):
    """Picks come back as written; a new folder has none."""
    assert window.read_picks(tmp_path) == {}
    window.write_picks(tmp_path, {'a.nif': 'Original'})
    assert window.read_picks(tmp_path) == {'a.nif': 'Original'}
