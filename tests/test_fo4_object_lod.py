"""Object LOD for Fallout 4: the STAT's flag and MNAM, LODGen's reference rows, the atlas packing and map, the
pass's input, the far mesh reduction of strips, and the unattended runner."""

import collections
import hashlib
import io
import struct
import sys
import types
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from asset_convert.lod.lod_far_gen import generate_far_nif, shapes_from_strips
from asset_convert.lod.lod_gen import LOD16_MIN_SIZE
from core.unattended import run_unattended
from fo4_import.base.writer import pack_fo4_record
from fo4_import.nif import convert_static as S
from fo4_import.nif import file as F
from fo4_import.pipeline import export_index
from fo4_import.pipeline import lod_atlas as A
from fo4_import.pipeline import object_lod as P
from fo4_import.spike import cell as C
from fo4_import.spike import object_lod as O
from fo4_import.spike import records as R
from fo4_import.spike import tree_billboard as TB
from record_convert.base.plugin_reader import first_sub
from record_convert.base.writer import pack_subrecord
from pyffi.formats.nif import NifFormat

FO3_TREE_TYPES = Path('export/Fallout3.esm/meshes/landscape/lod/wasteland/trees/treetypes.lst')
MEGATON_WALL = Path('export/Fallout3.esm/meshes/architecture/megaton/megatonextwall02dest.nif')


class Builder:
    """The parts of CellBuilder ObjectLod reads."""

    def __init__(self):
        """No meshes, counts empty."""
        self.export_dir, self.data_dir, self.meshes, self.counts = Path('.'), Path('.'), {}, collections.Counter()


def _lod():
    """An ObjectLod with base 0x10 named and the worldspace W being placed."""
    lod = O.ObjectLod(Builder())
    lod.bases[0x10] = 'Base\t00008000\t\tmeshes\\fnv\\a.nif\tmeshes\\fnv\\a_lod.nif\tmeshes\\fnv\\a_lod.nif\t\t'
    lod.begin('W')
    return lod


def test_stat_keeps_the_flag_and_writes_four_260_byte_lod_paths():
    """MNAM is four zero-padded 260-byte paths after DNAM, as all 3,436 of Fallout4.esm's; flags on the record."""
    rec = R.pack_stat(0x800, 'S', 'fnv\\s.nif', (0,) * 6, O.VISIBLE_DISTANT, ('fnv\\s_lod.nif', 'fnv\\s_lod.nif', '', ''))
    assert struct.unpack_from('<I', rec, 8)[0] == 0x8000
    mnam = first_sub(rec[24:], b'MNAM')
    assert len(mnam) == 4 * R.LOD_PATH and mnam[:14] == b'fnv\\s_lod.nif\0' and mnam[2 * R.LOD_PATH] == 0
    assert rec.index(b'MNAM') > rec.index(b'DNAM')


def test_a_static_without_lod_has_no_mnam():
    """No lods: no MNAM, flags 0, as before."""
    rec = R.pack_stat(0x800, 'S', 'fnv\\s.nif', (0,) * 6)
    assert first_sub(rec[24:], b'MNAM') is None and struct.unpack_from('<I', rec, 8)[0] == 0


def test_mnam_levels_follow_size():
    """Levels 4 and 8 always; 16 from LOD16_MIN_SIZE across; never 32."""
    assert O.mnam('m', LOD16_MIN_SIZE - 1) == ('m', 'm', '', '')
    assert O.mnam('m', LOD16_MIN_SIZE) == ('m', 'm', 'm', '')


def test_a_row_is_the_refr_as_written_in_degrees():
    """FormID, flags, position, rotation in degrees, scale, then the base's entry and the empty tail."""
    lod = _lod()
    lod.add(R.pack_refr(0x1234, 0x10, (1.0, 2.0, 3.0), (0.0, 0.0, 3.14159265), 2.0, persistent=False), 0)
    fields = lod.rows[0].split('\t')
    assert fields[:9] == ['00001234', '00000000', '1.0000', '2.0000', '3.0000', '0.0000', '0.0000', '180.0000',
                          '2.0000']
    assert fields[9] == 'Base' and fields[13] == 'meshes\\fnv\\a_lod.nif' and len(fields) == 27


def test_rows_skip_other_bases_disabled_refs_and_refs_outside_a_worldspace():
    """Only bases with LOD; a disabled ref only when FNV flags it Visible When Distant; nothing when no worldspace."""
    lod = _lod()
    lod.add(R.pack_refr(1, 0x11, (0,) * 3, (0,) * 3), 0)
    lod.add(R.pack_refr(2, 0x10, (0,) * 3, (0,) * 3, disabled=True), 0)
    lod.add(R.pack_refr(3, 0x10, (0,) * 3, (0,) * 3, disabled=True), O.VISIBLE_DISTANT)
    assert [row[:8] for row in lod.rows] == ['00000003']
    lod.world = None
    lod.add(R.pack_refr(4, 0x10, (0,) * 3, (0,) * 3), 0)
    assert len(lod.rows) == 1


def test_pack_fits_the_smallest_square():
    """512 holds four 256s; a 600 texture needs 1024; short textures fill the space left beside tall ones."""
    side, places = A.pack({n: (256, 256) for n in 'abcd'})
    assert side == 512 and sorted(places.values()) == [(0, 0), (0, 256), (256, 0), (256, 256)]
    assert A.pack({'a': (600, 64), 'b': (64, 64)})[0] == 1024
    assert A.pack({n: (512, 512) for n in range(65)}) is None
    sizes = {'tall': (256, 512), **{n: (256, 128) for n in range(4)}}
    side, places = A.pack(sizes)
    taken = np.zeros((side, side), int)
    for name, (x, y) in places.items():
        taken[y:y + sizes[name][1], x:x + sizes[name][0]] += 1
    assert side == 512 and (taken == 1).all()


def test_map_lines_are_xedits_atlas_map():
    """Texture, size, place, atlas path (lowercase, under textures), atlas size."""
    found = {'textures\\fnv\\a.dds': (None, (64, 32), True)}
    line = A.map_lines('FNV_W', found, 512, {'textures\\fnv\\a.dds': (64, 0)})[0]
    assert line == 'textures\\fnv\\a.dds\t64\t32\t64\t0\ttextures\\terrain\\fnv_w\\objects\\fnv_w.objects.dds\t512\t512'


def test_tiles_take_textures_within_the_uv_range_and_size(tmp_path):
    """Our own textures whose UVs stay within 1.5 and that are at most 512 a side."""
    tex = tmp_path / 'textures'
    tex.mkdir()
    for name, side in (('a', 256), ('b', 1024), ('c', 64)):
        (tex / f'{name}.dds').write_bytes(b'DDS ' + struct.pack('<4I', 124, 0, side, side) + bytes(108))
    ranges = {'textures\\fnv\\a.dds': (0.0, 1.0, True), 'textures\\fnv\\b.dds': (0.0, 1.0, True),
              'textures\\fnv\\c.dds': (0.0, 4.0, True), 'textures\\other\\d.dds': (0.0, 1.0, True)}
    assert list(A.tiles(tmp_path, ranges)) == ['textures\\fnv\\a.dds'] and A.tiles(tmp_path, ranges)[
        'textures\\fnv\\a.dds'][2]


def test_the_input_header_is_fo4s(tmp_path):
    """GameMode FO4, the grid from LODSettings, xEdit's FO4 settings, atlas tolerance 0.5, an absolute Data path."""
    (tmp_path / 'LODSettings').mkdir()
    (tmp_path / 'LODSettings' / 'W.lod').write_bytes(struct.pack('<hhIII', -64, -64, 128, 4, 32))
    assert P.lod_settings(tmp_path, 'W') == (-64, -64, 128, 4, 32)
    head = P.header('W', P.lod_settings(tmp_path, 'W')[:2], tmp_path, Path('map.txt'))
    assert head[:3] == ['GameMode=FO4', 'Worldspace=W', 'CellSW=-64 -64'] and 'AtlasTolerance=0.5' in head
    assert head[-2].startswith('PathData=') and head[-2].endswith('\\') and head[-1] == 'TextureAtlasMap=map.txt'
    assert P.lod_settings(tmp_path, 'X') is None


def _tile(*sets: list) -> bytes:
    """A NIF of specular lighting shaders, one per texture set of `sets`."""
    nif = F.NifFile()
    for slots in sets:
        nif.blocks += [('BSLightingShaderProperty', S.lighting_shader(nif, '', len(nif.blocks) + 1, P.SPECULAR)),
                       ('BSShaderTextureSet', {'textures': slots + [''] * (10 - len(slots))})]
    return F.write(nif)


def test_tiles_get_vanillas_specular():
    """An atlas shape without a specular map names the atlas's; its own texture without one turns specular off, matte."""
    atlas = 'Data\\textures\\terrain\\w\\objects\\w.objects.dds'
    nif = F.read(P.with_specular(_tile([atlas, 'n.dds'], ['Data\\Textures\\a.dds'], ['b.dds'] + [''] * 6 + ['b_s.dds'],
                                         ['c.dds'] + [''] * 6 + ['c_p_s.dds'])))
    shaders = [(b['flags1'] & P.SPECULAR, nif.blocks[b['texture_set']][1]['textures'][7])
               for k, b in nif.blocks if k == 'BSLightingShaderProperty']
    assert shaders == [(1, 'Data\\textures\\terrain\\w\\objects\\w.objects_s.dds'), (0, ''), (1, 'b_s.dds'), (0, '')]
    assert [b['smoothness'] == pytest.approx(A.MATTE) for k, b in nif.blocks if k == 'BSLightingShaderProperty'] == [
        False, True, False, True]


@pytest.mark.parametrize('normal', [True, False])
def test_an_atlas_texture_without_specular_is_matte(tmp_path, normal):
    """Its specular map is black in red and MATTE in green, with or without a normal map; with specular, as bright."""
    for name in ('a.dds', 'a_n.dds')[:1 + normal]:
        Image.fromarray(np.full((8, 8, 4), 200, np.uint8), 'RGBA').save(tmp_path / name, 'DDS', pixel_format='DXT5')
    dull = A._images(tmp_path / 'a.dds', False)[2]
    assert dull[:, :, 0].max() == 0 and set(dull[:, :, 1].flat) == {round(A.MATTE * 255)}
    if normal:
        assert np.array_equal(A._images(tmp_path / 'a.dds', True)[2][:, :, 1], dull[:, :, 1])


def test_only_the_worlds_lod_levels_are_installed_each_with_specular(tmp_path):
    """A world whose LODSettings stop at level 8 gets no level-16 tile, and a kept tile is finished as installed."""
    kept = tmp_path / 'kept'
    kept.mkdir()
    for name in ('FNV_W.4.-10.-8.bto', 'FNV_W.8.-10.-8.bto', 'FNV_W.16.-10.-8.bto'):
        (kept / name).write_bytes(_tile(['Data\\textures\\terrain\\w\\objects\\w.objects.dds']))
    assert P.install(kept, tmp_path, 'FNV_W', (4, 8)) == 2
    installed = sorted((tmp_path / 'Meshes/Terrain/FNV_W/Objects').iterdir())
    assert [p.name for p in installed] == ['FNV_W.4.-10.-8.bto', 'FNV_W.8.-10.-8.bto']
    nif = F.read(installed[0].read_bytes())
    assert nif.blocks[1][1]['textures'][7] == 'Data\\textures\\terrain\\w\\objects\\w.objects_s.dds'


def test_lod_meshes_are_the_rows_lod_columns():
    """Each LOD mesh once, under Meshes; the full model is not one."""
    lod = _lod()
    lod.add(R.pack_refr(1, 0x10, (0,) * 3, (0,) * 3), 0)
    assert P.lod_meshes(lod.rows) == ['fnv\\a_lod.nif']


@pytest.mark.skipif(not MEGATON_WALL.is_file(), reason='needs the Fallout 3 export')
def test_strips_become_shapes_before_reduction(tmp_path):
    """Megaton's walls are all NiTriStrips, which the reducer skips: they become shapes and reduce."""
    data = NifFormat.Data()
    with open(MEGATON_WALL, 'rb') as f:
        data.read(f)
    assert shapes_from_strips(data) == 9
    assert generate_far_nif(MEGATON_WALL, tmp_path / 'far.nif')


def test_unattended_run_is_killed_at_its_timeout():
    """A 60 s child is ended after 1 s, timed out, its output kept."""
    out, _, timed_out = run_unattended([sys.executable, '-c', 'import time; print("hi", flush=True); time.sleep(60)'], 1)
    assert timed_out and out == 'hi'


def test_unattended_run_returns_the_exit_code():
    """A child ending on its own: its code, not timed out."""
    _, code, timed_out = run_unattended([sys.executable, '-c', 'raise SystemExit(3)'], 30)
    assert code == 3 and not timed_out


@pytest.mark.parametrize('ok', [True, False])
def test_lodgen_output_is_held_but_for_its_warnings_unless_it_fails(monkeypatch, capsys, ok):
    """A good run prints only its WARNING lines; a failed one prints everything, so the log shows why."""
    def lodgen(_input, _out, _timeout):
        """LODGen's header and tile lines, one warning, then `ok`."""
        print('Game Mode: FO4')
        print('Finished LOD level 4 coord [0, 0]')
        print('  WARNING: LODGen could not process 1 model(s)')
        return ok
    monkeypatch.setattr(P, 'run_lodgen', lodgen)
    assert P.quiet_lodgen(Path('in.txt'), Path('out')) is ok
    printed = capsys.readouterr().out.splitlines()
    assert printed == (['  WARNING: LODGen could not process 1 model(s)'] if ok else
                       ['Game Mode: FO4', 'Finished LOD level 4 coord [0, 0]',
                        '  WARNING: LODGen could not process 1 model(s)'])


def test_world_groups_writes_object_lod_lists_for_owned_and_master_worldspaces():
    """_world_groups writes object-LOD placement lists for every touched worldspace (owned and master, for
    lod_bake) and never runs terrain_lod inside the plugin build."""
    log = []
    lod = types.SimpleNamespace(begin=lambda w: log.append(('begin', w)), write=lambda d: log.append(('write',)) or 0)
    builder = types.SimpleNamespace(base=lambda fid: None, object_lod=lod, counts=collections.Counter(),
                                    ids=types.SimpleNamespace(is_own=lambda fid: fid >> 24 >= 1),
                                    writer=types.SimpleNamespace(add_raw_group=lambda sig, g: log.append(('group', g))))

    def world(fid: str, edid: str):
        """A built worldspace stand-in."""
        return types.SimpleNamespace(placement_order=list, world={'FormID': fid, 'EditorID': edid}, fo4_edid=edid,
                                     export_dir=None, cells={}, land={}, group=lambda b, *p: edid)
    C._world_groups(builder, [world('000DA726', 'Mojave'), world('01000800', 'Zion')], (None, None))
    assert log == [('begin', 'Mojave'), ('group', 'Mojave'), ('write',),
                   ('begin', 'Zion'), ('group', 'Zion'), ('write',)]


def test_disabled_master_reference_emits_tombstone_row():
    """Disabling an overridden master reference (without VISIBLE_DISTANT) emits a '-<FID>' tombstone for lod_bake."""
    builder = Builder()
    builder.writer = types.SimpleNamespace(masters=['Fallout4.esm', 'FalloutNV.esm'])
    lod = O.ObjectLod(builder)
    lod.begin('FNV_WastelandNV')
    lod.bases[0x01000100] = 'Stat\t00008000\t\tm\tl\tl\t\t'
    body = pack_subrecord('NAME', struct.pack('<I', 0x01000100)) + pack_subrecord('DATA', struct.pack('<6f', *([0.0] * 6)))
    lod.add(pack_fo4_record('REFR', 0x01000999, O.INITIALLY_DISABLED, body), 0)
    lod.add(pack_fo4_record('REFR', 0x02000999, O.INITIALLY_DISABLED, body), 0)
    assert lod.rows == ['-01000999']


def _tree_lod(monkeypatch, made: list):
    """An ObjectLod whose card conversion is recorded in `made` (rel, card) instead of run."""
    monkeypatch.setattr(O, 'card_nif', lambda export_dir, texture, rect, card: (texture, rect, card))
    monkeypatch.setattr(O, 'keep', lambda rel, card: made.append((rel, card)) or Path(rel))
    monkeypatch.setattr(O.ObjectLod, '_converted', lambda self, rel, source: f'fnv\\{rel[:-4]}_lod.nif')
    return O.ObjectLod(Builder())


def test_a_tree_lod_static_gets_fallout_3_s_card_and_the_flag(monkeypatch):
    """Has Tree LOD without Visible When Distant: a TREE_CARDS model gets its atlas card at levels 4 and 8, the
    Has Distant LOD flag and a row base; one with no card and no _lod.nif, or neither flag, gets nothing."""
    made = []
    lod = _tree_lod(monkeypatch, made)
    dead = {'RecordFlags': str(O.HAS_TREE_LOD | 0x200), 'Model.MODL': 'Landscape\\Trees\\TreeDead03.NIF'}
    flags, lods = lod.stat(0x10, dead, 'FNV_TreeDead03', 'fnv\\landscape\\trees\\treedead03.nif')
    assert flags == O.VISIBLE_DISTANT and lods == ('fnv\\landscape\\trees\\treedead03_lod.nif',) * 2 + ('', '')
    card = O.TREE_CARDS['landscape\\trees\\treedead03.nif']
    assert made == [('landscape\\trees\\treedead03.nif', (O.TREE_ATLAS, *card))]
    assert lod.bases[0x10].startswith('FNV_TreeDead03\t00008000\t\tmeshes\\fnv\\landscape\\trees\\treedead03.nif\t')
    assert lod.stat(0x11, dict(dead, **{'Model.MODL': 'Landscape\\Trees\\TreeDead01.NIF'}), 'D1', 'm') == (0, ())
    assert lod.stat(0x12, dict(dead, RecordFlags='512'), 'D3', 'm') == (0, ()) and 0x12 not in lod.bases


@pytest.mark.parametrize('loop, kind', [(0, 'STAT'), (0x77, 'MSTT')])
def test_a_static_with_a_looping_sound_has_a_row(monkeypatch, loop, kind):
    """A tree with a sound becomes a movable static, which names no LOD mesh, yet the bake still gets its rows; a
    plugin naming its master's tree does too, as either makes the base (CellBuilder._make)."""
    records, builder = [], C.CellBuilder.__new__(C.CellBuilder)
    monkeypatch.setattr(C, 'looping_sounds', lambda: {0x10: 5} if loop else {})
    monkeypatch.setattr(C, 'unshadowed_bases', lambda export: ())
    builder.export_dir, builder.counts = None, collections.Counter()
    builder.mesh = lambda model: ('fnv\\' + model, (0,) * 6)
    builder.sounds = types.SimpleNamespace(descriptor=lambda sound: loop if sound else 0)
    builder.destruction = types.SimpleNamespace(of=lambda fid: b'')
    builder.writer = types.SimpleNamespace(add_record=lambda sig, record: records.append((sig, record)))
    builder.object_lod, builder.prompts = _tree_lod(monkeypatch, []), types.SimpleNamespace(add=lambda *_: None)
    builder._make('STAT', {'FormID': '00000010', 'EditorID': 'Dead', 'RecordFlags': str(O.HAS_TREE_LOD),
                           'Model.MODL': 'landscape\\trees\\treedead03.nif'}, 0x10)
    builder.object_lod.begin('W')
    body = R.pack_refr(0x900, 0x10, (1.0, 2.0, 3.0), (0.0, 0.0, 0.0))
    builder.object_lod.add(body, 0)
    (sig, record), row = records[0], builder.object_lod.rows[0].split('\t')
    assert sig == kind and (first_sub(record[24:], b'MNAM') is None) == bool(loop)
    assert row[0] == '00000900' and 'meshes\\fnv\\landscape\\trees\\treedead03_lod.nif' in row


def test_the_atlas_keeps_a_tiles_colors_and_cutout(tmp_path):
    """A noisy tile on a sheet comes back within a small error, its see-through half still see-through."""
    rng = np.random.default_rng(1)
    tile = np.zeros((64, 64, 4), np.uint8)
    tile[..., :3] = (np.linspace(60, 160, 64)[:, None, None] + rng.integers(-12, 13, (64, 64, 1))) * (0.9, 0.7, 0.4)
    tile[:, :32, 3] = 255
    Image.fromarray(tile).save(tmp_path / 'tile.png')
    diffuse, *_ = A.compose({'a': (tmp_path / 'tile.png', (64, 64), False)}, 128, {'a': (0, 0)})
    shown = np.asarray(Image.open(io.BytesIO(diffuse)).convert('RGBA')).astype(int)[:64, :64]
    assert (shown[..., 3] == tile[..., 3]).all()
    assert np.sqrt(((shown[:, :32, :3] - tile[:, :32, :3].astype(int)) ** 2).mean()) < 5


def test_a_tree_gets_a_card_of_its_billboard_at_its_billboard_size(monkeypatch, tmp_path):
    """A TREE's card is its .spt name's billboard in textures\\trees\\billboards, whole, at BNAM's width and
    height; none without the billboard."""
    made = []
    lod = _tree_lod(monkeypatch, made)
    lod.builder.export_dir = tmp_path
    rec = {'Model.MODL': '\\WastelandShrub01.spt', 'BNAM.BillboardWidth': '175.0', 'BNAM.BillboardHeight': '175.0'}
    assert lod.tree(0x20, rec, 'FNV_WastelandShrub01', 'fnv\\trees\\x.nif') == (0, ())
    (tmp_path / 'textures' / 'trees' / 'billboards').mkdir(parents=True)
    (tmp_path / 'textures' / 'trees' / 'billboards' / 'wastelandshrub01.dds').write_bytes(b'')
    flags, lods = lod.tree(0x20, rec, 'FNV_WastelandShrub01', 'fnv\\trees\\x.nif')
    assert flags == O.VISIBLE_DISTANT and lods[:2] == ('fnv\\trees\\wastelandshrub01_lod.nif',) * 2
    assert made == [('trees\\wastelandshrub01.nif', ('trees\\billboards\\wastelandshrub01.dds', O.WHOLE,
                                                    (175.0, 175.0)))]


@pytest.mark.skipif(not O.export_file(Path('export/FalloutNV.esm'), O.CARD_TEMPLATES['fnv']).is_file(),
                    reason='needs the FalloutNV.esm export')
def test_a_card_is_two_crossed_quads_on_the_template_s_properties():
    """Two crossed quads standing on 0, UVs the rect with v0 at the top, the atlas named with no normal map (FNV
    ships none), and the template's alpha test and two-sided stencil kept."""
    raw = O.card_nif(Path('export/FalloutNV.esm'), O.TREE_ATLAS, (0.5, 0.1, 0.6, 0.5), (160.0, 750.0))
    data = NifFormat.Data()
    data.read(io.BytesIO(raw))
    shape = data.roots[0].children[0]
    pos = np.array([(v.x, v.y, v.z) for v in shape.data.vertices])
    uv = np.array([(t.u, t.v) for t in shape.data.uv_sets[0]])
    assert isinstance(shape, NifFormat.NiTriShape) and shape.data.num_triangles == 4
    assert pos[:, 2].min() == 0 and pos[:, 2].max() == 750 and np.abs(pos[:, :2]).max() == 80
    assert np.allclose(uv[pos[:, 2] == 750][:, 1], 0.1) and np.allclose(uv[pos[:, 2] == 0][:, 1], 0.5)
    assert np.allclose(sorted(set(uv[:, 0].round(4))), (0.5, 0.6))
    kinds = {type(p).__name__ for p in shape.properties}
    assert {'NiAlphaProperty', 'NiStencilProperty', 'BSShaderPPLightingProperty'} <= kinds
    slots = next(p for p in shape.properties if isinstance(p, NifFormat.BSShaderPPLightingProperty)).texture_set
    assert slots.textures[0] == b'textures\\landscape\\trees\\treedeadlod.dds' and slots.textures[1] == b''


@pytest.mark.skipif(not O.export_file(Path('export/Fallout3.esm'), O.CARD_TEMPLATES['fo3']).is_file(),
                    reason='needs the Fallout3.esm export')
def test_a_fallout3_card_is_unlit_on_fallout3_s_own_template():
    """An FO3 card keeps FO3's unlit LOD tree properties, its shader and base texture naming the billboard."""
    raw = O.card_nif(Path('export/Fallout3.esm'), 'trees\\billboards\\pine01.dds', O.WHOLE, (100.0, 400.0))
    data = NifFormat.Data()
    data.read(io.BytesIO(raw))
    props = data.roots[0].children[0].properties
    unlit = next(p for p in props if isinstance(p, NifFormat.BSShaderNoLightingProperty))
    base = next(p for p in props if isinstance(p, NifFormat.NiTexturingProperty)).base_texture.source
    assert unlit.file_name == base.file_name == b'textures\\trees\\billboards\\pine01.dds'


@pytest.mark.skipif(not FO3_TREE_TYPES.is_file(), reason='needs the Fallout3.esm export')
def test_tree_cards_are_fallout_3_s_tree_types():
    """Every TREE_CARDS entry is one of the 8 types Fallout 3's Wasteland treetypes.lst lists (index, width,
    height, u0, v0, u1, v1, 0), to float precision."""
    raw = FO3_TREE_TYPES.read_bytes()
    types = [struct.unpack_from('<I6fI', raw, 4 + 32 * i) for i in range(struct.unpack_from('<I', raw)[0])]
    listed = [(t[3:7], t[1:3]) for t in types]
    for rect, card in O.TREE_CARDS.values():
        assert any(np.allclose(rect, r, atol=1e-6) and np.allclose(card, c, atol=1e-3) for r, c in listed)


def test_a_masters_lod_mesh_and_its_material_are_staged_for_the_run_then_removed(tmp_path, monkeypatch):
    """A LOD mesh only a master's archive holds, and the material it names (loose in the master), are copied in
    for LODGen; the plugin's own mesh is left alone; unstage removes only the copies.

    See: docs/fork/fo4_pipeline.md#object-lod-masters
    """
    data, master = tmp_path / 'dlc', tmp_path / 'game'
    monkeypatch.setattr(P, 'work_dir', lambda data_dir: tmp_path / 'work')
    (tmp_path / 'work').mkdir()
    archive = types.SimpleNamespace(by_name={'meshes\\fnv\\a_lod.nif': None}, read=lambda key: b'nif')
    monkeypatch.setattr(P, 'Archives', lambda folder, pattern: archive)
    monkeypatch.setattr(P.F, 'read', lambda raw: types.SimpleNamespace(
        strings=['materials\\fnv\\a.bgsm'] if raw == b'nif' else []))
    (master / 'materials' / 'fnv').mkdir(parents=True)
    (master / 'materials' / 'fnv' / 'a.bgsm').write_bytes(b'mat')
    own = data / 'Meshes' / 'fnv' / 'own_lod.nif'
    own.parent.mkdir(parents=True)
    own.write_bytes(b'own')
    assert P.stage_masters(data, ['fnv\\a_lod.nif', 'fnv\\own_lod.nif', 'fnv\\gone_lod.nif'], [master]) == 2
    assert (data / 'Meshes' / 'fnv' / 'a_lod.nif').read_bytes() == b'nif'
    assert (data / 'materials' / 'fnv' / 'a.bgsm').read_bytes() == b'mat'
    assert P.unstage(data) == 2 and P.unstage(data) == 0
    assert own.read_bytes() == b'own' and not (data / 'Meshes' / 'fnv' / 'a_lod.nif').exists()


def test_disabled_ref_with_xesp_is_kept_for_toggle_lod():
    """An initially-disabled REFR with an XESP enable parent stays in the LODGen list (matching xEdit wbLOD)."""
    lod = _lod()
    body = (pack_subrecord('NAME', struct.pack('<I', 0x10))
            + pack_subrecord('XESP', struct.pack('<II', 0x0006D4AE, 1))
            + pack_subrecord('DATA', struct.pack('<6f', *([0.0] * 6))))
    lod.add(pack_fo4_record('REFR', 0x100, O.INITIALLY_DISABLED, body), 0)
    assert [row[:8] for row in lod.rows] == ['00000100']


def test_swamp_and_anchorage_tree_cards_and_zero_obnd_sizing(monkeypatch, tmp_path):
    """Point Lookout SWAMP_TREE_CARDS and Anchorage TREE_CARDS produce crossed cards at levels 4 and 8."""
    made = []
    lod = _tree_lod(monkeypatch, made)
    lod.builder.export_dir = tmp_path
    swamp_tex = tmp_path / 'textures' / 'landscape' / 'trees' / 'treeswamplod.dds'
    swamp_tex.parent.mkdir(parents=True)
    swamp_tex.write_bytes(b'')
    canopy = {'RecordFlags': str(O.HAS_TREE_LOD), 'Model.MODL': 'Landscape\\DLC04\\Trees\\DLC04SwampTree02Canopy.NIF'}
    flags, lods = lod.stat(0x30, canopy, 'DLC04Canopy', 'fnv\\dlc04\\canopy.nif')
    assert flags == O.VISIBLE_DISTANT and lods == ('fnv\\landscape\\dlc04\\trees\\dlc04swamptree02canopy_lod.nif',) * 2 + ('', '')
    anch = {'RecordFlags': str(O.HAS_TREE_LOD), 'Model.MODL': 'Landscape\\Trees\\DLCAnchTreeWastelandEvergreen01.nif'}
    a_flags, a_lods = lod.stat(0x31, anch, 'DLC02Evergreen', 'fnv\\dlc02\\evg.nif')
    assert a_flags == O.VISIBLE_DISTANT and a_lods[:2] == ('fnv\\landscape\\trees\\dlcanchtreewastelandevergreen01_lod.nif',) * 2
    assert made[0][1][0] == O.SWAMP_ATLAS and made[1][1][0] == O.TREE_ATLAS


def test_tree_billboard_filter_and_rendered_card_atlas_lookup(monkeypatch, tmp_path):
    """is_tree_model accepts trees\\ and landscape\\trees\\ only; rendered billboards are kept in DRAWN under
    their bytes' hash, drive LOD16 sizing when OBND is 0, and are resolved by lod_atlas.fnv_texture."""
    assert TB.is_tree_model('trees\\nv_jtown_trees\\nv_westjuniper03.nif')
    assert TB.is_tree_model('landscape\\trees\\nvsassafras01.nif')
    assert not TB.is_tree_model('clutter\\creosotebush\\creosotebushsm.nif')
    assert not TB.is_tree_model('architecture\\strip\\nv_stripmrplatform_interior.nif')
    fake_dds = b'DDS ' + struct.pack('<4I', 124, 0, 256, 256) + bytes(108)
    for module in (O, export_index):
        monkeypatch.setattr(module, 'DRAWN', tmp_path / 'billboards')
    monkeypatch.setattr(TB, 'render', lambda exp, rel: (fake_dds, (600.0, float(LOD16_MIN_SIZE))))
    staged = []
    monkeypatch.setattr(O, 'stage_texture', lambda data, rel, plan: staged.append(rel))
    made = []
    lod = _tree_lod(monkeypatch, made)
    lod.builder.export_dir = tmp_path
    rec = {'RecordFlags': str(O.HAS_TREE_LOD), 'Model.MODL': 'Trees\\NV_JTown_Trees\\NV_WestJuniper03.NIF'}
    flags, lods = lod.stat(0x40, rec, 'NVWestJuniper03', 'fnv\\trees\\juniper.nif')
    assert flags == O.VISIBLE_DISTANT and lods[2] != ''
    name = f'gen_nv_westjuniper03_{hashlib.sha1(fake_dds).hexdigest()[:8]}.dds'
    assert staged == [f'fnv\\trees\\billboards\\{name}']
    found = A.fnv_texture(tmp_path, f'textures\\fnv\\trees\\billboards\\{name}')
    assert found is not None and found.read_bytes() == fake_dds


def test_a_shape_keeps_a_diffuse_we_drew(monkeypatch, tmp_path):
    """A lit shape's material names a picture only DRAWN holds, and FO4's white for one nobody holds; the
    export's own file comes first."""
    monkeypatch.setattr(export_index, 'DRAWN', tmp_path / 'drawn')
    drawn = tmp_path / 'drawn' / 'textures' / 'trees' / 'gen_aspen.dds'
    drawn.parent.mkdir(parents=True)
    drawn.write_bytes(b'')
    export = tmp_path / 'export'
    lit = lambda name: S.lit_material([name], {}, None, True, False, export).data['textures']['diffuse']
    assert lit('textures\\trees\\gen_aspen.dds') == 'fnv/trees/gen_aspen.dds'
    assert lit('textures\\trees\\gen_other.dds') == S.WHITE_DIFFUSE
    ours = export / 'textures' / 'trees' / 'gen_aspen.dds'
    ours.parent.mkdir(parents=True)
    ours.write_bytes(b'')
    assert export_index.texture_file(export, 'textures\\trees\\gen_aspen.dds') == ours
