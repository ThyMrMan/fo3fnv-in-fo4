"""`EditorIDToFormID`: a record found by name in the exports on hand, on Fallout 4.

See: docs/fork/nvse_script_language.md#editor-ids
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from asset_convert.sources import source_registry
from fo4_import.spike import name_tables, script_runner
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.record_names import PLUGINS_ENV
from script_convert.target import FALLOUT4, TARGET_ENV

#: {plugin: (its masters, {export file: [(FormID, EditorID)]})} of the exports on hand.
EXPORTS = {
    'FalloutNV.esm': ((), {'MISC': [('00012345', 'Shared')], 'ACTI': [('00012399', 'Old')],
                           'WEAP': [('00012400', 'Gun')], 'ACHR': [('00012600', 'PeteRef')]}),
    'DeadMoney.esm': (('FalloutNV.esm',), {'ACTI': [('01014077', 'DLCOven'), ('00012399', 'Moved'), ('00012500', 'Added')],
                                          'CREA': [('01014078', 'Ghost')]}),
    'Fallout3.esm': ((), {'MISC': [('00054321', 'Shared'), ('00000014', 'Low')], 'CELL': [('00001234', 'Tower')],
                          'QUST': [('00004321', 'CG04')], 'FLST': [('00005555', 'AList')],
                          'NPC_': [('00000A62', 'Gob')], 'ACHR': [('00006666', 'GobRef')]}),
    'Other.esp': ((), {'MISC': [('00007777', 'Token')], 'REFR': [('00007778', 'TokenRef')]}),
}
DECLS = 'array_var aNames\nref r\nref rRef\nint i\nstring_var s\n'


@pytest.fixture
def body(monkeypatch, tmp_path):
    """Convert a quest's GameMode statements beside EXPORTS; the script's lines, stripped."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'FalloutNV.esm|My Mod')
    for plugin, (masters, files) in EXPORTS.items():
        (tmp_path / plugin).mkdir()
        (tmp_path / plugin / '_HEADER.txt').write_text(
            ''.join(f'Master[{i}]={name}\n' for i, name in enumerate(masters)), encoding='utf-8')
        for sig, rows in files.items():
            (tmp_path / plugin / f'{sig}.txt').write_text(
                ''.join(f'Signature={sig}\nFormID={fid}\nEditorID={name}\n' for fid, name in rows), encoding='utf-8')
    xref = CrossRefGraph()
    xref.export_dir = str(tmp_path / 'My Mod')
    xref.edid_to_formid.update(shared='00012345', ownstamp='01000900', gun='00012400', peteref='00012600')
    xref.formid_to_edid['00012600'] = 'PeteRef'
    xref.record_type.update({'00012345': 'MISC', '01000900': 'MISC', '00012400': 'WEAP', '00012600': 'ACHR',
                             '000E6825': 'ACHR', '01000A00': 'ACRE'})
    source_registry.put(str(tmp_path), 'MyMod.esp', {'plugin': 'MyMod.esp', 'group_dir': 'My Mod'})
    source_registry.put(str(tmp_path), 'Other.esp', {'plugin': 'Other.esp', 'group_dir': 'Other.esp'})

    def convert(statements: str) -> list:
        """The whole script's lines."""
        src = f'scn T\n{DECLS}begin GameMode\n{statements}\nend\n'
        return [line.strip() for line in ScriptConverter(xref).convert_standalone('T', src, 'Quest', 'T').splitlines()]
    return convert


@pytest.mark.parametrize('line, want', [
    ('let r := EditorIDToFormID "Shared"', 'r = Game.GetFormFromFile(0x012345, "FalloutNV.esm")'),
    ('let r := EditorIDToFormID "dlcoven"', 'r = Game.GetFormFromFile(0x014077, "DeadMoney.esm")'),
    ('let r := EditorIDToFormID "Moved"', 'r = Game.GetFormFromFile(0x012399, "FalloutNV.esm")'),
    ('let r := EditorIDToFormID Moved', 'r = Game.GetFormFromFile(0x012399, "FalloutNV.esm")'),
    ('if r == EditorIDToFormID "CG04"\nendif', 'If r == Game.GetFormFromFile(0x004321, "Fallout3.esm")'),
])
def test_a_name_is_found_in_the_exports(body, line, want):
    """The masters first; a DLC's change to a record is still the master's record."""
    assert want in body(line)


@pytest.mark.parametrize('line, want', [
    ('let r := EditorIDToFormID "gob"', 'r = F3NV_Extender.FormNamedIn("gob", "Fallout3.esm")'),
    ('let r := EditorIDToFormID "Ghost"', 'r = F3NV_Extender.FormNamedIn("Ghost", "DeadMoney.esm")'),
    ('let r := EditorIDToFormID "GobRef"', 'r = F3NV_Extender.FormNamedIn("GobRef", "Fallout3.esm")'),
    ('let r := EditorIDToFormID "Gun"', 'r = F3NV_Extender.FormNamed("Gun", "MyMod.esp")'),
    ('let r := EditorIDToFormID "OwnStamp"', 'r = F3NV_Extender.FormNamed("OwnStamp", "MyMod.esp")'),
    ('let r := EditorIDToFormID "Added"', 'r = F3NV_Extender.FormNamedIn("Added", "DeadMoney.esm")'),
    ('let r := EditorIDToFormID "Token"', 'r = F3NV_Extender.FormNamedIn("Token", "Other.esp")'),
    ('let r := EditorIDToFormID "TokenRef"', 'r = Game.GetFormFromFile(0x007778, "Other.esp")'),
    ('let r := GetFormFromMod "Fallout3.esm" "A62"', 'r = F3NV_Extender.FormNamedIn("Gob", "Fallout3.esm")'),
    ('let r := GetFormFromMod "Fallout3.esm" "4321"', 'r = Game.GetFormFromFile(0x004321, "Fallout3.esm")'),
    ('let r := GetFormFromMod "Fallout3.esm" "4322"', 'r = Game.GetFormFromFile(0x004322, "Fallout3.esm")'),
])
def test_a_record_the_build_numbers_again_is_found_by_name(body, line, want):
    """A person, an add-on's record in a master's id range, another mod's."""
    assert want in body(line)


@pytest.mark.parametrize('line, prop', [
    ('let r := GetFormFromMod "FalloutNV.esm" "0E6825"', 'TES4Form_000E6825'),
    ('let r := GetFormFromMod "FalloutNV.esm" "12600"', 'TES4Form_00012600'),
    ('let r := GetFormFromMod "MyMod.esp" "A00"', 'TES4Form_01000A00'),
    ('let r := EditorIDToFormID "peteref"', 'TES4Form_00012600'),
])
def test_a_placed_person_of_a_master_is_a_property(body, line, prop):
    """Placed people get a new number, which the build puts in the property."""
    got = body(line)
    assert f'r = {prop}' in got
    assert any(out.startswith(f'Actor Property {prop} ') for out in got)


@pytest.mark.parametrize('name', ['"Nobody"', '"Low"'])
def test_a_name_we_cannot_find_is_none(body, name):
    """An id below 0x800 is another record in Fallout 4."""
    assert any(line.startswith('r = None  ;NE: ') for line in body(f'let r := EditorIDToFormID {name}'))


@pytest.mark.parametrize('line, want', [
    ('let r := EditorIDToFormID s', 'r = F3NV_Extender.FormNamed(s, "MyMod.esp")'),
    ('let r := EditorIDToFormID ("Shar" + s)', 'r = F3NV_Extender.FormNamed("Shar" + s, "MyMod.esp")'),
    ('let r := EditorIDToFormID aNames[0]',
     'r = F3NV_Extender.FormNamed((CRUI_Array.Get(aNames, 0) as String), "MyMod.esp")'),
    ('let r := EditorIDToFormID (aNames["a"])',
     'r = F3NV_Extender.FormNamed((CRUI_Array.Get(aNames, "a") as String), "MyMod.esp")'),
    ('let s := GetEditorID r', 's = F3NV_Extender.EditorIDOf(r)'),
    ('let s := rRef.GetEditorID', 's = F3NV_Extender.EditorIDOf(rRef)'),
])
def test_a_name_the_running_script_knows_is_looked_up_by_the_dll(body, line, want):
    """In the tables the build writes, the script's own plugin first."""
    assert want in body(line)


def _table(data_dir, plugin: str) -> list:
    """The lines of `plugin`'s table in `data_dir`; [] without one."""
    path = data_dir / name_tables.FOLDER / f'{plugin}.txt'
    return path.read_text(encoding='utf-8').splitlines() if path.is_file() else []


@pytest.mark.parametrize('call, others', [('F3NV_Extender.FormNamed(s, "DeadMoney.esm")', True), ('Return', False),
                                          ('F3NV_Extender.FormNamedIn("Gob", "Fallout3.esm")', False)])
def test_a_build_writes_the_name_tables(body, tmp_path, call, others):
    """Its own references as it numbers them, no edit of a master's; the games' when a script looks a name up."""
    scripts, data = tmp_path / 'psc', tmp_path / 'data'
    scripts.mkdir()
    (scripts / 'A.psc').write_text(call, encoding='utf-8')
    ids = SimpleNamespace(held={0x01000900: 0x05000801, 0x01000901: None}.get)
    held = [({'FormID': '00014079', 'Signature': 'ACHR'}, 0x04ABCDEF), ({'FormID': '00014077', 'Signature': 'REFR'}, 9)]
    builder = SimpleNamespace(export_dir=tmp_path / 'My Mod', scripts=SimpleNamespace(dir=scripts), ids=ids,
                              actor_ids={'01000A01': 0x05000802}, master_held=held)
    builder.export_dir.mkdir()
    (builder.export_dir / '_HEADER.txt').write_text('Master[0]=DeadMoney.esm\n', encoding='utf-8')
    (builder.export_dir / 'REFR.txt').write_text(
        'FormID=01000900\nEditorID=OwnRef\nFormID=00014077\nEditorID=Edited\nFormID=01000901\nEditorID=Gone\n'
        'FormID=01000014\nEditorID=Low\n', encoding='utf-8')
    (builder.export_dir / 'ACHR.txt').write_text('FormID=01000A01\nEditorID=OwnMan\nFormID=01000A02\nEditorID=Unbuilt\n',
                                                 encoding='utf-8')
    (tmp_path / 'DeadMoney.esm' / 'ACHR.txt').write_text('FormID=01014079\nEditorID=Dog\n', encoding='utf-8')
    (builder.export_dir / 'MISC.txt').write_text('FormID=01000902\nEditorID=OwnStamp\n', encoding='utf-8')
    assert name_tables.write(builder, data) == (4 if others else 1)
    assert _table(data, 'MyMod.esp') == ['FalloutNV.esm\tDeadMoney.esm', '000801 OwnRef', '000802 OwnMan']
    assert _table(data, 'DeadMoney.esm') == (['FalloutNV.esm', 'ABCDEF Dog'] if others else [])
    assert _table(data, 'Fallout3.esm') == ([''] if others else [])


@pytest.mark.parametrize('call, made', [('F3NV_Extender.FormNamed(s, "MyMod.esp")', ['horn', 'tfdchmg']), ('Return', [])])
def test_a_build_makes_the_records_a_config_file_names(body, tmp_path, call, made):
    """A setting's value that is one name, when a script looks names up; no number, key, comment or sentence."""
    scripts, config = tmp_path / 'psc', tmp_path / 'My Mod' / 'misc' / 'Config' / 'Cars'
    scripts.mkdir()
    config.mkdir(parents=True)
    (scripts / 'A.psc').write_text(call, encoding='utf-8')
    (config / 'Car.ini').write_text('[Sounds]\nrSound=Horn ; loud\nrWeapon= TFDCHMG\nfMass=1500\n;rOld=Bell\nsText=a b\n',
                                    encoding='utf-8')
    asked = []
    builder = SimpleNamespace(export_dir=tmp_path / 'My Mod',
                              scripts=SimpleNamespace(dir=scripts, by_name=lambda name: asked.append(name) or 1))
    assert script_runner.make_named(builder) == len(made)
    assert asked == made


def test_the_dll_reads_the_folder_the_build_writes():
    """And registers the look-ups."""
    source = (Path(__file__).parents[1] / 'fo4_runtime/fo4_condition/names.cpp').read_text(encoding='utf-8')
    folder = 'Data/' + name_tables.FOLDER.as_posix()
    assert f'FOLDER = "{folder}"'.replace('/', '\\\\') in source
    assert all(f'"{name}", EXTENDER_SCRIPT' in source for name in ('FormNamed', 'FormNamedIn', 'EditorIDOf'))


@pytest.mark.parametrize('line, want', [
    ('ListAddForm MyList (EditorIDToFormID "Shared")',
     'TES4Polyfill.ListAddForm(MyList, Game.GetFormFromFile(0x012345, "FalloutNV.esm"))'),
    ('ListAddForm (EditorIDToFormID "AList") r',
     'TES4Polyfill.ListAddForm(Game.GetFormFromFile(0x005555, "Fallout3.esm") as FormList, r)'),
    ('SetStage (EditorIDToFormID "CG04") 5', 'TES4Polyfill.SetStage(Game.GetFormFromFile(0x004321, "Fallout3.esm") as Quest, 5)'),
    ('let i := GetStage (EditorIDToFormID "CG04")', 'i = (Game.GetFormFromFile(0x004321, "Fallout3.esm") as Quest).GetStage()'),
    ('if player.HasPerk (EditorIDToFormID "Nobody")\nendif',
     'If Game.GetPlayer().HasPerk(None)  ;NE: EditorIDToFormID "Nobody" - in no plugin exported here'),
    ('if SomeRef.GetDistance (EditorIDToFormID "Shared") < 9\nendif',
     'If SomeRef.GetDistance(Game.GetFormFromFile(0x012345, "FalloutNV.esm") as ObjectReference) < 9'),
    ('let i := GetStage (EditorIDToFormID "Nobody")', 'i = 0  ;NE: EditorIDToFormID "Nobody" - in no plugin exported here'),
    ('if SomeRef.GetInCell (EditorIDToFormID "Tower")\nendif',
     'If (SomeRef.GetParentCell() == (Game.GetFormFromFile(0x001234, "Fallout3.esm") as Cell))'),
])
def test_a_command_given_as_an_argument_is_converted(body, line, want):
    """Its text became a property nothing filled."""
    got = body(line)
    assert want in got
    assert not any('_EditorIDToFormID_' in out for out in got)
