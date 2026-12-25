"""Region imposters that are lights lit by the hour (the Strip's at night) are kept and placed Is Full LOD.

See: docs/fork/fo4_pipeline.md#distant-lights
"""
import struct
from types import SimpleNamespace

from fo4_import.spike import glow_cards as GC
from fo4_import.spike import records as R


def test_only_imposters_lit_by_the_hour_whose_mesh_is_light_only_are_glow_cards(monkeypatch, tmp_path):
    """Of five imposters and a plain ref, the two placing the light whose script reads the hour count; not a lit
    skyline copy, an all-day light or a light with no script."""
    glow = {'Model.MODL': 'strip\\glow.nif'}
    records = {'REFR': [{'FormID': f'0000000{i}', 'NAME': base} for i, base in ((1, '0A'), (2, '0A'), (3, '0B'),
                                                                               (4, '0A'), (5, '0C'), (6, '0D'))],
               'ACTI': [{'FormID': '0000000A', 'SCRI': '000000F0', **glow},
                        {'FormID': '0000000C', 'SCRI': '000000F1', **glow}],
               'STAT': [{'FormID': '0000000B', 'Model.MODL': 'strip\\wall.nif'}, {'FormID': '0000000D', **glow}],
               'MSTT': [], 'SCPT': [{'FormID': '000000F0', 'SCTX': 'Set Time to GetCurrentTime'},
                                    {'FormID': '000000F1', 'SCTX': 'PlayGroup Left 0'}]}
    monkeypatch.setattr(GC, 'imposters', lambda: frozenset({1, 2, 3, 5, 6}))
    monkeypatch.setattr(GC, 'export_records', lambda _dir, sig: records[sig])
    monkeypatch.setattr(GC, 'light_only', lambda _dir, model: model == 'strip\\glow.nif')
    GC.glow_cards.cache_clear()
    assert GC.glow_cards(tmp_path) == {1, 2}
    GC.glow_cards.cache_clear()


def prop(kind: str, **values):
    """An FNV shape property of type name `kind`."""
    return type(kind, (), values)()


def lit(glow: bytes = b''):
    """A lit shader property, with glow map `glow`."""
    return prop('BSShaderPPLightingProperty', texture_set=SimpleNamespace(textures=[b'a.dds', b'a_n.dds', glow]))


def shape(*props):
    """An FNV shape with `props`."""
    return SimpleNamespace(get_properties=lambda: list(props))


def test_a_shape_gives_light_unlit_or_with_a_glow_map():
    """Blending does not matter: the Lucky 38's brightest bulbs are unlit and opaque."""
    assert GC.gives_light(shape(prop('BSShaderNoLightingProperty'))) and GC.gives_light(shape(lit(b'a_g.dds')))
    assert not GC.gives_light(shape(lit())) and not GC.gives_light(shape(prop('NiAlphaProperty', flags=0x10ED)))


def test_a_solid_shape_is_lit_and_nothing_hides_it():
    """An alpha property or an alpha controller (a faded dome) makes it not solid."""
    fading = prop('NiMaterialProperty', alpha=1.0, controller=prop('NiAlphaController', next_controller=None))
    assert GC.solid(shape(lit(b'a_g.dds'))) and not GC.solid(shape(prop('BSShaderNoLightingProperty')))
    assert not GC.solid(shape(lit(), prop('NiAlphaProperty', flags=0x12EC))) and not GC.solid(shape(lit(), fading))


def test_a_mesh_is_light_only_with_a_light_and_no_solid_shape(monkeypatch, tmp_path):
    """One glow-mapped or see-through shape beside unlit ones does not rule a mesh out; a solid one does."""
    unlit, thin, solid = shape(prop('BSShaderNoLightingProperty')), shape(lit(), prop('NiAlphaProperty')), shape(lit())
    meshes = {'windows.nif': [unlit, thin], 'sign.nif': [unlit, solid], 'wall.nif': [thin]}
    for name in meshes:
        (tmp_path / name).write_bytes(b'')
    monkeypatch.setattr(GC, 'export_file', lambda _dir, _kind, name: tmp_path / name)
    monkeypatch.setattr(GC, 'fnv_nif', lambda path: SimpleNamespace(tree=lambda: meshes[path.name]))
    monkeypatch.setattr(GC, 'NifFormat', SimpleNamespace(NiGeometry=SimpleNamespace))
    GC.light_only.cache_clear()
    assert [GC.light_only(tmp_path, name) for name in meshes] == [True, False, False]
    GC.light_only.cache_clear()


def test_a_full_lod_reference_carries_the_flag_beside_persistent():
    """pack_refr's full_lod sets 0x10000; persistent keeps 0x400."""
    flags = struct.unpack_from('<I', R.pack_refr(0x10, 0x20, (0, 0, 0), (0, 0, 0), full_lod=True), 8)[0]
    assert flags == R.FULL_LOD | 0x400
