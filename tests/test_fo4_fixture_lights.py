"""The Fixture Lights plugin: a light at each lit lamp left without one, and nothing else changed.

See: docs/fork/fo4_look.md#fixture-lights
"""
import json
import struct
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import import fixture_lights as FL
from fo4_import.base.install import masters_of
from fo4_import.base.source_ids import is_light
from fo4_import.base.writer import FO4PluginWriter, pack_fo4_record
from fo4_import.nif import lit_shapes
from fo4_import.pipeline import build_steps
from fo4_import.spike import fixture_rule
from fo4_import.spike import records as R
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_group, pack_subrecord

LAMP, LIGHT, WORLD, OUTSIDE, SCRIPTED = 0x800, 0x801, 0x802, 0x803, 0x804
#: Interior cells: ten lit lamps, a lamp alone, then one lamp each that is off, switched, beside a light, following.
CELLS = {name: 0x900 + i for i, name in enumerate(('lit', 'dark', 'off', 'scripted', 'beside', 'follows'))}
#: The lamp reference of each cell that has just one, and the exterior's.
ALONE = {name: 0xA00 + i for i, name in enumerate(('dark', 'off', 'scripted', 'beside', 'follows', 'outside'))}
PARENT = 0xB00


def _text(sig: str, fid: int, **fields) -> str:
    """One export record; `__` in a field name is its dot."""
    lines = [f'Signature={sig}', f'FormID={fid:08X}', *(f"{k.replace('__', '.')}={v}" for k, v in fields.items())]
    return '\n'.join(('---RECORD_BEGIN---', *lines, '---RECORD_END---', ''))


def _placed(fid: int, base: int, cell: int, pos: tuple, **fields) -> str:
    """An export REFR of `base` at `pos` in `cell`."""
    at = {f'Pos{axis}': v for axis, v in zip('XYZ', pos)} | {f'Rot{axis}': 0.0 for axis in 'XYZ'}
    return _text('REFR', fid, **{'RecordFlags': 0, 'NAME': f'{base:08X}', 'ParentCELL': f'{cell:08X}'} | at | fields)


def _references() -> list:
    """The export's references: each lamp's light hangs 50 under it."""
    refs = []
    for i in range(10):
        refs += [_placed(0xC00 + i, LAMP, CELLS['lit'], (i * 2000.0, 0.0, 100.0)),
                 _placed(0xD00 + i, LIGHT, CELLS['lit'], (i * 2000.0, 0.0, 50.0), XRDS__Radius=-300.0)]
    extra = {'off': {'RecordFlags': 0x800}, 'follows': {'XESP__Reference': f'{PARENT:08X}'}}
    refs += [_placed(ALONE[name], SCRIPTED if name == 'scripted' else LAMP, CELLS.get(name, OUTSIDE), (0.0, 0.0, 100.0),
                     **extra.get(name, {})) for name in ALONE]
    return [*refs, _placed(0xE00, LIGHT, CELLS['beside'], (0.0, 100.0, 100.0))]


def _export(folder):
    """A masterless export with the cells above; its folder."""
    folder.mkdir()
    lamp = {'Model__MODL': 'lamp.nif'}
    files = {'LIGH': [_text('LIGH', LIGHT, EditorID='LampLight', DATA__Radius=512, DATA__Flags=0)],
             'STAT': [_text('STAT', LAMP, **lamp)], 'ACTI': [_text('ACTI', SCRIPTED, SCRI='00000F00', **lamp)],
             'CELL': [*(_text('CELL', fid, EditorID=name) for name, fid in CELLS.items()),
                      _text('CELL', OUTSIDE, ParentWRLD=f'{WORLD:08X}')],
             'REFR': _references()}
    for sig, records in files.items():
        (folder / f'{sig}.txt').write_text('\n'.join(records), encoding='utf-8')
    (folder / 'meshes').mkdir()
    (folder / 'meshes' / 'lamp.nif').write_bytes(b'')
    return folder


def _built_refs(name: str) -> bytes:
    """The built plugin's lamp of cell `name`; one follows its enable parent."""
    parent = pack_subrecord('XESP', struct.pack('<II', 0x01000000 | PARENT, 0))
    return R.pack_refr(0x01000000 | ALONE[name], 0x01000000 | LAMP, (0.0, 0.0, 100.0), (0.0, 0.0, 0.0),
                       persistent=name == 'follows', placement=parent if name == 'follows' else b'')


def _built(tmp_path):
    """The built plugin of _export(): its light, single-lamp interiors and one exterior cell; its path."""
    writer = FO4PluginWriter(masters=['Fallout4.esm'], is_esm=False)
    writer.add_record('LIGH', R.pack_ligh(0x01000000 | LIGHT, 'LampLight', (0,) * 6, '',
                                          (512, (255, 200, 150), 0, 1.0, 90.0, (0.2, 0.3, 0.0)), 1.0))
    cells = []
    for name in (n for n in ALONE if n in CELLS):
        fid, ref = 0x01000000 | CELLS[name], _built_refs(name)
        cells.append((pack_fo4_record('CELL', fid, 0, pack_subrecord('EDID', name.encode() + b'\0')), fid,
                      *((ref, b'') if name == 'follows' else (b'', ref))))
    writer.add_raw_group('CELL', R.pack_interior_cells(cells))
    world, cell = (struct.pack('<I', 0x01000000 | fid) for fid in (WORLD, OUTSIDE))
    kids = pack_fo4_record('CELL', 0x01000000 | OUTSIDE, 0, b'') + pack_group(6, cell, pack_group(9, cell, _built_refs('outside')))
    writer.add_raw_group('WRLD', pack_fo4_record('WRLD', 0x01000000 | WORLD, 0, pack_subrecord('EDID', b'World\0'))
                         + pack_group(1, world, pack_group(4, bytes(4), pack_group(5, bytes(4), kids))))
    writer.next_object_id = 0x1000
    writer.write(str(tmp_path / 'FalloutNV.esm'))
    return tmp_path / 'FalloutNV.esm'


@pytest.fixture
def made(tmp_path, monkeypatch):
    """(counts, the Fixture Lights plugin's bytes, a function building it again)."""
    monkeypatch.setattr(fixture_rule, 'lit_box', lambda path: (np.full(3, -10.0), np.full(3, 10.0)))
    export, plugin = _export(tmp_path / 'FalloutNV'), _built(tmp_path)

    def again() -> tuple:
        """Build into the same folder."""
        counts = FL.build(export, plugin, tmp_path / 'out')
        return counts, (tmp_path / 'out' / 'FalloutNV - Fixture Lights.esl').read_bytes()

    return SimpleNamespace(first=again(), again=again, plugin=plugin)


def test_only_dark_steady_lamps_get_a_light(made):
    """The lone, following and exterior lamps; not the off, scripted or lit ones."""
    assert +made.first[0] == {'has a light beside it': 11, 'placed disabled': 1, 'may be switched by a script': 1,
                              'added': 3, 'lights': 3}


def test_the_plugin_holds_new_lights_in_copied_cells_and_nothing_else(made):
    """Its masters end in the built plugin; every reference is its own; each cell and world is the built one's."""
    data = made.first[1]
    assert masters_of(data) == ['Fallout4.esm', 'FalloutNV.esm']
    assert is_light(made.plugin.parent / 'out' / 'FalloutNV - Fixture Lights.esl')
    found = [(rec.sig, rec.form_id, bytes(rec.body), stack.path()) for rec, stack in walk(data)]
    assert {f >> 24 for sig, f, _, _ in found if sig == b'REFR'} == {2}
    owners = {f: body for sig, f, body, _ in found if sig in (b'CELL', b'WRLD')}
    assert set(owners) == {0x01000000 | f for f in (CELLS['dark'], CELLS['follows'], OUTSIDE, WORLD)}
    built = {rec.form_id: bytes(rec.body) for rec, _ in walk(made.plugin.read_bytes(), b'CELL', b'WRLD')}
    assert owners == {f: built[f] for f in owners}
    assert {sig for sig, *_ in found} == {b'REFR', b'CELL', b'WRLD'}
    assert [k for sig, _, _, path in found if sig == b'REFR' and path[0] == (0, b'WRLD') for k, _ in path] == [0, 1, 4, 5, 6, 9]


def test_a_light_hangs_where_its_twins_do_and_follows_its_lamp(made):
    """50 under the lamp, the twins' radius (512 - 300) as an offset, the lamp's enable parent and persistence."""
    refs = [(rec, dict(subrecords(rec.body)), stack.path()[-1]) for rec, stack in walk(made.first[1], b'REFR')]
    for _, subs, _ in refs:
        assert struct.unpack('<I', subs[b'NAME'])[0] == 0x01000000 | LIGHT
        assert struct.unpack_from('<3f', subs[b'DATA']) == pytest.approx((0.0, 0.0, 50.0))
        assert struct.unpack_from('<f', subs[b'XRDS'])[0] == pytest.approx(-300.0)
    follows = [(rec, group) for rec, subs, group in refs if b'XESP' in subs]
    assert [(bool(rec.flags & FL.PERSISTENT), group) for rec, group in follows] == [
        (True, (8, struct.pack('<I', 0x01000000 | CELLS['follows'])))]
    assert struct.unpack_from('<I', first_sub(follows[0][0].body, b'XESP'))[0] == 0x01000000 | PARENT


@pytest.mark.parametrize('scale, below', [(0.5, 25.0), (1.0, 50.0), (2.0, 100.0), (5.0, 50.0)])
def test_an_enlarged_lamp_keeps_its_light_within_reach(scale, below):
    """The light moves with the lamp's size, but not out of its own reach (212)."""
    ref = {'PosX': 0.0, 'PosY': 0.0, 'PosZ': 100.0, 'RotX': 0.0, 'RotY': 0.0, 'RotZ': 0.0, 'XSCL.Scale': scale}
    lamp = fixture_rule.Lamp(ref, 'lamp.nif', ('', ''), (np.full(3, -10.0), np.full(3, 10.0)))
    assert lamp.at(np.array([0.0, 0.0, -50.0]), 212.0) == pytest.approx((0.0, 0.0, 100.0 - below))


@pytest.mark.parametrize('model, longest, named', [
    ('clutter\\lampgeneric01.nif', 32, True), ('office\\lights\\offrmlight02b.nif', 241, True),
    ('office\\lights\\offrmlightoff02b.nif', 207, False), ('urban\\emergencylightoff.nif', 24, False),
    ('lamplight\\xmaslightslng01.nif', 906, False), ('dungeons\\lights\\console01.nif', 90, False)])
def test_a_lamp_goes_by_its_file_name_and_size(model, longest, named):
    """A lit lamp's own name, not its folder's; no dark copy and no string of bulbs."""
    assert fixture_rule.named_lamp(model, (np.zeros(3), np.array([1.0, 2.0, longest]))) == named


@pytest.mark.parametrize('model, lit, added', [
    ('lamp.nif', 6, [6, 7]), ('lamp.nif', 5, []), ('console.nif', 6, []), ('lampoff.nif', 6, [])])
def test_a_named_lamp_gets_lights_where_its_makers_light_the_ones_standing_alone(tmp_path, monkeypatch, model, lit, added):
    """Eight alone in an interior, `lit` of them by lights at no common spot: six make the dark two exceptions; the
    ninth, which the first one's light just reaches, stays."""
    monkeypatch.setattr(fixture_rule, 'lit_box', lambda path: (np.full(3, -10.0), np.full(3, 10.0)))
    export = _export(tmp_path / 'FalloutNV')
    (export / 'meshes' / model).write_bytes(b'')
    (export / 'STAT.txt').write_text(_text('STAT', LAMP, Model__MODL=model), encoding='utf-8')
    around = [(100, 0, 0), (-100, 0, 0), (0, 100, 0), (0, -100, 0), (0, 0, 100), (0, 0, -100)][:lit]
    refs = [_placed(0xC00 + i, LAMP, CELLS['dark'], (i * 2000.0, 0.0, 100.0)) for i in range(8)]
    refs += [_placed(0xC08, LAMP, CELLS['dark'], (300.0, 0.0, 100.0))]
    refs += [_placed(0xD00 + i, LIGHT, CELLS['dark'], (i * 2000.0 + x, float(y), 100.0 + z), XRDS__Radius=-300.0)
             for i, (x, y, z) in enumerate(around)]
    (export / 'REFR.txt').write_text('\n'.join(refs), encoding='utf-8')
    made = fixture_rule.FixtureLights(export).added(lambda ref: True)
    assert [int(light.fixture, 16) - 0xC00 for light in made] == added


@pytest.mark.parametrize('away, added', [(180.0, 0), (250.0, 1)])
def test_a_lamp_a_neighbors_light_just_reaches_gets_none(tmp_path, monkeypatch, away, added):
    """Beside ten lit lamps, whose lights reach 212: one light serves several lamps, however weakly."""
    monkeypatch.setattr(fixture_rule, 'lit_box', lambda path: (np.full(3, -10.0), np.full(3, 10.0)))
    export = _export(tmp_path / 'FalloutNV')
    with open(export / 'REFR.txt', 'a', encoding='utf-8') as refs:
        refs.write('\n' + _placed(0xF00, LAMP, CELLS['lit'], (-away, 0.0, 100.0)))
    made = fixture_rule.FixtureLights(export).added(lambda ref: ref['FormID'] == '00000F00')
    assert len(made) == added


def test_a_second_build_is_the_same_file(made):
    """Same FormIDs, same bytes."""
    assert made.again()[1] == made.first[1]


def _installed(made, tmp_path, *mods):
    """A mods folder with the built plugin, stamped, in its own mod, and `mods`: {mod: its lights plugin's bytes}."""
    built = tmp_path / 'mods' / 'NV' / made.plugin.name
    build_steps.stamp_path(built).parent.mkdir(parents=True)
    built.write_bytes(made.plugin.read_bytes())
    build_steps.stamp_path(built).write_text(json.dumps({'argv': ['--export', str(tmp_path / 'FalloutNV'), '--out', 'x']}))
    for mod, plugin in mods:
        (tmp_path / 'mods' / mod).mkdir()
        (tmp_path / 'mods' / mod / plugin).write_bytes(b'old')
    return built


def _run_here(cmd: list, **_) -> int:
    """The Fixture Lights command line `cmd` run in this process."""
    assert cmd[1:3] == ['-m', 'fo4_import.fixture_lights']
    was, sys.argv = sys.argv, cmd[2:]
    try:
        FL.main()
    finally:
        sys.argv = was
    return 0


def test_a_build_makes_its_installed_lights_again(made, tmp_path, monkeypatch):
    """The game's own lights plugin, in whichever mod it is; not a DLC's, and none where there was none."""
    monkeypatch.setattr(build_steps, 'call_inherited', _run_here)
    name, other = 'FalloutNV - Fixture Lights.esl', 'DeadMoney - Fixture Lights.esl'
    built = _installed(made, tmp_path, ('Lights', name), ('Lights DLC', other), ('Empty', 'Other.esl'))
    build_steps.remake_lights(tmp_path / 'mods', built)
    assert (tmp_path / 'mods' / 'Lights' / name).read_bytes() == made.first[1]
    assert (tmp_path / 'mods' / 'Lights DLC' / other).read_bytes() == b'old'
    assert [p.parent.name for p in (tmp_path / 'mods').rglob(name)] == ['Lights']


def test_lights_that_cannot_be_made_again_are_named_and_the_build_stands(made, tmp_path, monkeypatch, capsys):
    """A failing run raises nothing and says which plugin is left from an earlier build."""
    monkeypatch.setattr(build_steps, 'call_inherited', lambda cmd, **_: 1)
    built = _installed(made, tmp_path, ('Lights', 'FalloutNV - Fixture Lights.esl'))
    build_steps.remake_lights(tmp_path / 'mods', built)
    assert 'FalloutNV - Fixture Lights.esl: NOT made again' in capsys.readouterr().out


def _shape(emissive: float, strength: float = 1.0) -> tuple:
    """(shape, properties) of a lit FNV surface of grey `emissive` colour."""
    color = SimpleNamespace(r=emissive, g=emissive, b=emissive)
    shader = SimpleNamespace(shader_flags=SimpleNamespace(sf_external_emittance=0))
    return None, {'BSShaderPPLightingProperty': shader,
                  'NiMaterialProperty': SimpleNamespace(emissive_color=color, emit_multi=strength)}


def test_a_switched_off_bulb_does_not_glow():
    """Emissive colour tells a lit bulb from the same lamp switched off."""
    assert lit_shapes.glows(*_shape(0.6))
    assert not lit_shapes.glows(*_shape(0.0))
    assert not lit_shapes.glows(*_shape(0.6, 0.0))
