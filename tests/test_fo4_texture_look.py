"""Objects shown with other textures (issue #1074).

See: docs/fork/fo4_pipeline.md#texture-looks
"""

import struct
from types import SimpleNamespace

import pytest

from fo4_import.nif import texture_look as TL
from fo4_import.nif.fnv_schema import klass
from fo4_import.spike import alternates as A


def _shape(kind: str, prop=None):
    """A reader's shape of type `kind` with property `prop`."""
    shape = klass(kind)()
    shape.flags, shape.properties = 0, [prop] if prop else []
    return shape


def _textures(geom) -> list:
    """The textures of `geom`'s shader."""
    return [t.decode() for t in geom.properties[0].texture_set.textures]


@pytest.fixture
def mesh():
    """(data, shapes): a particle system in a node, then two shapes on one lit shader and an unlit one."""
    shared, root, inner = klass('BSShaderPPLightingProperty')(), klass('NiNode')(), klass('NiNode')()
    shared.texture_set = klass('BSShaderTextureSet')()
    shared.texture_set.textures, shared.environment_map_scale = [b'a.dds', b'a_n.dds'], 0.5
    shapes = [_shape('NiParticleSystem'), _shape('NiTriShape', shared), _shape('NiTriShape', shared),
              _shape('NiTriShape', klass('BSShaderNoLightingProperty')())]
    inner.children, root.children = [shapes[0]], [inner, None, *shapes[1:]]
    return SimpleNamespace(roots=[root]), shapes


def test_a_set_replaces_all_of_one_shapes_textures(mesh):
    """The index counts the particle system; the shape sharing the shader keeps its own, the rest of it stays."""
    data, shapes = mesh
    look = ((1, ('b.dds', '', 'b_g.dds', '', 'chrome_e.dds', 'b_m.dds')),)
    assert TL.with_look(data, look) is data
    assert _textures(shapes[1]) == list(look[0][1]) and _textures(shapes[2]) == ['a.dds', 'a_n.dds']
    assert shapes[1].properties[0].environment_map_scale == 0.5 and len(shapes[1].properties) == 1


def test_the_null_set_hides_and_an_unlit_shape_or_a_missing_index_changes_nothing(mesh):
    """Index 3 is unlit, 9 is no shape, None hides."""
    data, shapes = mesh
    TL.with_look(data, ((2, None), (3, ('b.dds',) * 6), (9, ('b.dds',) * 6)))
    assert [bool(s.flags & TL.HIDDEN) for s in shapes] == [False, False, True, False]
    assert _textures(shapes[1]) == ['a.dds', 'a_n.dds']


def test_a_look_names_its_mesh():
    """Equal looks share a name, others don't, and none adds nothing."""
    one, two = ((0, ('b.dds',) * 6),), ((1, ('b.dds',) * 6),)
    assert TL.look_tag(()) == '' and TL.look_tag(one) == TL.look_tag(((0, ('b.dds',) * 6),)) != TL.look_tag(two)


def test_an_alternate_texture_list_is_read_by_index():
    """Entries are (shape name, TXST, shape index): a later one for a shape wins; no shape or no known set, no entry."""
    body = struct.pack('<I', 5)
    for name, txst, index in ((b'pipboyoff', 0x10, 5), (b'Arms', 0x99, 0), (b'Hat', 0x10, -1), (b'Arms', 0x28, 5), (b'', 0x10, 2)):
        body += struct.pack('<I', len(name)) + name + struct.pack('<Ii', txst, index)
    assert A.look(body, {0x10: ('a.dds',) * 6, 0x28: None}) == ((2, ('a.dds',) * 6), (5, None))
