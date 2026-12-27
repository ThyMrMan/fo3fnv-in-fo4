"""Two quests with one EditorID: each keeps a script and a name of its own (#485)."""

from core.shared_names import parted_names
from fo4_import.pipeline.export_index import export_records
from script_convert.cross_ref import CrossRefGraph
from script_convert.scro_refs import parted_text


def _export(root, plugin: str, masters: list, quests: dict):
    """An export folder of `plugin` holding `quests` ({FormID: EditorID})."""
    folder = root / plugin
    folder.mkdir()
    (folder / '_HEADER.txt').write_text(''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)), encoding='utf-8')
    (folder / 'QUST.txt').write_text(''.join(
        f'---RECORD_BEGIN---\nSignature=QUST\nFormID={fid}\nEditorID={edid}\nRecordFlags=0\n---RECORD_END---\n'
        for fid, edid in quests.items()), encoding='utf-8')
    return folder


def _patch(tmp_path):
    """A patch whose own quest repeats the game's MS03, and which edits that one."""
    (tmp_path / 'sources.json').write_text('{}', encoding='utf-8')
    _export(tmp_path, 'Game.esm', [], {'00014E96': 'MS03', '00014E97': 'MS04'})
    return _export(tmp_path, 'Patch.esm', ['Game.esm'], {'01001119': 'MS03', '00014E96': 'MS03'})


def test_the_oldest_record_keeps_the_name():
    """The case of the letters does not matter."""
    assert parted_names({'01001119': 'ms03', '00014E96': 'MS03', '00000001': 'Q'}) == {'01001119': 'ms03_001119'}


def test_scripts_find_the_old_quest_by_the_shared_name(tmp_path):
    """And the new one by its own."""
    xref = CrossRefGraph()
    xref.load_from_export(str(_patch(tmp_path)), 1)
    assert xref.edid_to_formid['ms03'] == '00014E96'
    assert xref.edid_to_formid['ms03_001119'] == '01001119'
    assert xref.formid_to_edid['01001119'] == 'MS03_001119'


def test_records_carry_the_same_names_as_the_scripts(tmp_path):
    """The build reads quests with the names their scripts are written under."""
    names = {r['FormID']: r['EditorID'] for r in export_records(_patch(tmp_path), 'QUST')}
    assert names == {'00014E96': 'MS03', '01001119': 'MS03_001119', '00014E97': 'MS04'}


def test_the_reference_list_says_which_quest_a_script_means(tmp_path):
    """The new quest only when the list holds it and not the old one."""
    xref = CrossRefGraph()
    xref.load_from_export(str(_patch(tmp_path)), 1)
    body = 'StartQuest ms03 ; not MS03done'
    assert parted_text(body, ['01001119'], xref) == 'StartQuest MS03_001119 ; not MS03done'
    assert parted_text(body, ['01001119', '00014E96'], xref) == body
    assert parted_text(body, ['00014E96'], xref) == body
