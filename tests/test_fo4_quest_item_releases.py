"""What an older save shows of each SetQuestObject release (spike.quest_item_releases)."""

import collections
import struct
from types import SimpleNamespace

from fo4_import.pipeline import export_index as X
from fo4_import.spike import quest_item_releases as Q
from fo4_import.spike.quest_item_releases import COMPLETED, DEAD, OBJECTIVE, STAGE, VARIABLE, Proof, Releases
from script_convert.pipeline import pack_wstring

QUEST, QUEST_SCRIPT, ITEM = '00000900', '00000901', 0x902


def _records(folder, sig: str, records: list) -> None:
    """Write `folder`'s `sig`.txt of `records` (dicts of KEY=VALUE), line ends escaped as the exporter does."""
    blocks = [''.join(f'{k}={v}\n'.replace('|', '\\r\\n') for k, v in {'Signature': sig, 'RecordFlags': 0, **r}.items())
              for r in records]
    (folder / f'{sig}.txt').write_text(''.join(f'---RECORD_BEGIN---\n{b}---RECORD_END---\n' for b in blocks),
                                       encoding='utf-8')


def _quest(stages: dict, flags: int = 0) -> dict:
    """Quest MyQuest with {stage: result script}, each one log with `flags`."""
    rec = {'FormID': QUEST, 'EditorID': 'MyQuest', 'SCRI': QUEST_SCRIPT}
    for i, (stage, text) in enumerate(stages.items()):
        rec.update({f'Stage[{i}].Index': stage, f'Stage[{i}].LogCount': 1, f'Stage[{i}].Log[0].Flags': flags,
                    f'Stage[{i}].Log[0].ResultScript': text})
    return rec


def _script(fid: str, text: str, *variables) -> dict:
    """SCPT `fid` of `text` declaring `variables`, numbered from 1."""
    rec = {'FormID': fid, 'EditorID': f'Script{fid}', 'SCTX': text, 'VariableCount': len(variables)}
    for i, name in enumerate(variables):
        rec.update({f'Variable[{i}].Index': i + 1, f'Variable[{i}].Name': name})
    return rec


def _export(tmp_path, stages: dict, scripts: tuple = (), infos: tuple = (), flags: int = 0) -> Releases:
    """Releases of an export with MyQuest (`stages`, variables done and count), `scripts` and line results `infos`."""
    folder = tmp_path / 'Game.esm'
    folder.mkdir(parents=True)
    _records(folder, 'QUST', [_quest(stages, flags)])
    _records(folder, 'SCPT', [_script(QUEST_SCRIPT, 'scn MyQuestScript', 'done', 'count'), *scripts])
    _records(folder, 'INFO', [{'FormID': f'{0xA00 + i:08X}', 'QSTI.Quest': QUEST, **info} for i, info in enumerate(infos)])
    _records(folder, 'NPC_', [{'FormID': '00000B00', 'EditorID': 'Ian', 'SCRI': '00000C00'}])
    _records(folder, 'ACTI', [{'FormID': '00000B01', 'EditorID': 'Box', 'SCRI': '00000C01'}])
    _records(folder, 'REFR', [{'FormID': '00000D01', 'NAME': '00000B01', 'RecordFlags': 0x400},
                              {'FormID': '00000D02', 'NAME': '00000B01'}])
    for cached in (X.export_masters, X._parsed):
        cached.cache_clear()
    return Releases(folder)


def _proofs(releases: Releases) -> list:
    """Each release's proofs, in order."""
    return [releases.proofs(r) for r in releases.found]


def test_a_stage_that_releases_an_item_is_its_proof(tmp_path):
    """The stage done, also when it only asks whether the player has the item; not in a branch asking something else."""
    got = _proofs(_export(tmp_path, {
        10: 'SetQuestObject MyKey 0',
        20: 'if player.GetItemCount MyKey > 0|\\tSetQuestObject MyKey 0|else|KeyRef.Disable|endif',
        30: 'if MyQuest.count == 1|SetQuestObject MyKey 0|endif',
        40: 'if MyQuest.count == 1|return|endif|SetQuestObject MyKey 0'}))
    assert got == [[Proof(STAGE, 'myquest', 10.0)], [Proof(STAGE, 'myquest', 20.0)], [], []]


def test_what_a_line_sets_with_the_release_proves_it_unless_something_else_sets_it(tmp_path):
    """A variable set in or below the release's branch does; not one another script sets too, a zero, or a sum."""
    release = 'SetQuestObject MyKey 0|if MyQuest.done == 0|set MyQuest.done to 1|endif'
    infos = ({'ResultScriptEnd': release},)
    assert _proofs(_export(tmp_path / 'a', {}, infos=infos)) == [
        [Proof(VARIABLE, 'myquest', 1.0, 'done')]]
    for name, other in (('b', 'set MyQuest.done to 1'), ('c', 'set MyQuest.done to MyQuest.done + 1')):
        assert _proofs(_export(tmp_path / name, {}, infos=(*infos, {'ResultScript': other}))) == [[]]
    other = _script('00000C09', 'scn X|begin GameMode|set MyQuest.done to 2|end')
    assert _proofs(_export(tmp_path / 'd', {}, (other,), infos)) == [[Proof(VARIABLE, 'myquest', 1.0, 'done')]]
    zero = ({'ResultScript': 'SetQuestObject MyKey 0|set MyQuest.count to 0|set MyQuest.done to MyQuest.count'},)
    assert _proofs(_export(tmp_path / 'e', {}, infos=zero)) == [[]]


def test_an_objective_proves_a_release_unless_the_quest_completes_them_all_without_it(tmp_path):
    """The objective set beside it does, until CompleteAllObjectives runs elsewhere."""
    infos = ({'ResultScript': 'SetObjectiveCompleted MyQuest 40 1|SetQuestObject MyKey 0'},)
    assert _proofs(_export(tmp_path / 'a', {}, infos=infos)) == [[Proof(OBJECTIVE, 'myquest', 40.0)]]
    assert _proofs(_export(tmp_path / 'b', {90: 'CompleteAllObjectives MyQuest'}, infos=infos)) == [[]]


def test_object_scripts_are_proven_by_their_references_and_actors(tmp_path):
    """An OnDeath by the dead actor, GetQC by the completed quest, a bare variable by the persistent reference."""
    scripts = (_script('00000C00', 'scn Ian|begin OnDeath|SetQuestObject MyKey 0|end'),
               _script('00000C01', 'scn Box|short once|begin OnActivate|if once == 0|SetQuestObject MyKey 0|'
                                   'set once to 1|endif|end', 'once'),
               _script('00000C02', 'scn Key|begin OnAdd player|if GetQC MyQuest|SetQuestObject MyKey 0|endif|end'))
    assert _proofs(_export(tmp_path, {}, scripts)) == [
        [Proof(DEAD, 'ian')], [Proof(VARIABLE, '00000d01', 1.0, 'once')], [Proof(COMPLETED, 'myquest')]]


def test_an_item_made_a_quest_item_again_is_released_only_when_that_came_first(tmp_path):
    """A line needing the variable the release moves for good, or on the quest the release ends, came first."""
    needs = {'Condition[0].Raw': struct.pack('<B3xfIIIII', 0, 0.0, 79, int(QUEST, 16), 1, 0, 0).hex(), 'ConditionCount': 1}
    hold, stages = {'ResultScript': 'SetQuestObject MyKey 1'}, {90: 'SetQuestObject MyKey 0|set MyQuest.done to 4'}
    want = [[Proof(STAGE, 'myquest', 90.0)]]
    for name, infos, flags, expect in (('a', ({**hold, **needs},), 0, want), ('b', (hold,), 0, [[]]), ('c', (hold,), 2, want),
                                       ('d', ({**hold, **needs}, {'ResultScript': 'set MyQuest.done to 0'}), 0, [[]])):
        assert _proofs(_export(tmp_path / name, stages, infos=infos, flags=flags)) == expect, name


def test_the_plugin_gets_one_start_game_quest_of_its_rows(tmp_path):
    """write(): one F3NV_QuestItemReleases quest naming item, quest and variable property; none without a proof."""
    releases, written = _export(tmp_path, {10: 'SetQuestObject MyKey 0'}, infos=(
        {'ResultScript': 'SetQuestObject MyKey 0|set MyQuest.done to 1'},)), []
    builder = SimpleNamespace(
        export_dir=releases.export_dir, forms={int(QUEST, 16): 0x03000900}, counts=collections.Counter(),
        items=SimpleNamespace(records={ITEM: ('KEYM', {'EditorID': 'MyKey'})}, item=lambda fid: 0x03000000 | fid),
        script_vars={int(QUEST, 16): ('FALLOUTNV_MyQuestScript', {1: 'Done', 2: 'count'})},
        scripts=SimpleNamespace(used=[]),
        writer=SimpleNamespace(own_formid=lambda site, key: 0x03000A00, add_record=lambda sig, rec: written.append((sig, rec))))
    Q.write(builder)
    (sig, quest), = written
    assert sig == 'QUST' and b'FNV_QuestItemReleases_Game\0' in quest and builder.scripts.used == [Q.SCRIPT]
    assert quest.count(struct.pack('<I', 0x03000902)) == quest.count(struct.pack('<I', 0x03000900)) == 2
    assert all(pack_wstring(text) in quest for text in (Q.SCRIPT, 'FALLOUTNV_MyQuestScript', 'Done'))
    assert builder.counts == {'quest item releases an older save shows': 2}
    builder.forms.clear(), written.clear()
    Q.write(builder)
    assert not written
