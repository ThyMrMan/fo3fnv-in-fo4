"""`EditorIDToFormID`: a record found by name in the exports on hand, on Fallout 4.

See: docs/fork/nvse_script_language.md#editor-ids
"""

import pytest

from asset_convert.sources import source_registry
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.record_names import PLUGINS_ENV
from script_convert.target import FALLOUT4, TARGET_ENV

#: {plugin: (its masters, {export file: [(FormID, EditorID)]})} of the exports on hand.
EXPORTS = {
    'FalloutNV.esm': ((), {'MISC': [('00012345', 'Shared')]}),
    'DeadMoney.esm': (('FalloutNV.esm',), {'ACTI': [('01014077', 'DLCOven'), ('00012399', 'Moved')]}),
    'Fallout3.esm': ((), {'MISC': [('00054321', 'Shared'), ('00000014', 'Low')], 'CELL': [('00001234', 'Tower')],
                          'QUST': [('00004321', 'CG04')], 'FLST': [('00005555', 'AList')]}),
}
DECLS = 'ref r\nref rRef\nint i\nstring_var s\n'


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
    xref.edid_to_formid.update(shared='00012345', ownstamp='01000900')
    source_registry.put(str(tmp_path), 'MyMod.esp', {'plugin': 'MyMod.esp', 'group_dir': 'My Mod'})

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


def test_a_mods_own_record_is_found_by_its_plugin_file(body):
    """Its script counts the plugin by its folder, the mod name."""
    assert 'r = Game.GetFormFromFile(0x000900, "MyMod.esp")' in body('let r := EditorIDToFormID "OwnStamp"')
    got = body('let s := "OwnSt" + s\nlet r := EditorIDToFormID s')
    assert 'r = TES4_FormNamed(s)' in got and 'Return Game.GetFormFromFile(0x000900, "MyMod.esp")' in got


@pytest.mark.parametrize('name', ['"Nobody"', '"Low"', '(s)', 's'])
def test_a_name_we_cannot_find_is_none(body, name):
    """An id below 0x800 is another record in Fallout 4."""
    assert any(line.startswith('r = None  ;NE: ') for line in body(f'let r := EditorIDToFormID {name}'))


@pytest.mark.parametrize('line', ['sv_Construct "Shar%z" s', 's + "red"', '"Shar" + s'])
def test_a_name_put_together_is_looked_up_as_the_script_runs(body, line):
    """The script carries a lookup of the records its own texts can start: `Shar` starts Shared, `red` nothing."""
    got = body(f'let s := {line}\nlet r := EditorIDToFormID s')
    if line.endswith('"red"'):
        assert any(out.startswith('r = None  ;NE: ') for out in got)
        return
    assert 'r = TES4_FormNamed(s)' in got
    at = got.index('Form Function TES4_FormNamed(String asName) Global')
    assert got[at + 1:at + 6] == ['If asName == "shared"', 'Return Game.GetFormFromFile(0x012345, "FalloutNV.esm")',
                                  'EndIf', 'Return None', 'EndFunction']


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
