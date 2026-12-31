"""FNV quest objectives on the FO4 QUST: a target's alias id comes from its authored place, not what is built.

See: docs/fork/fo4_tool_audit.md#formids
"""

import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.spike import conditions as C, quest as Q
from fo4_import.spike.say_topics import NEVER_SHOWN
from script_convert.quest_var_mirrors import Mirror

#: Two objectives: the first targets A then B, the second B again then C.
QUEST = {'FormID': '00012345', 'Objective[0].Index': '10', 'Objective[0].Text': 'Find A',
         'Objective[0].Target[0].FormID': '0000000a', 'Objective[0].Target[1].FormID': '0000000B',
         'Objective[1].Index': '20', 'Objective[1].Target[0].FormID': '0000000B',
         'Objective[1].Target[1].FormID': '0000000C', 'Objective[1].Target[1].Flags': '228'}


def test_a_target_keeps_its_alias_id_whichever_targets_are_built():
    """C is alias first+2 whether A is built or not; an unbuilt target leaves its id unused."""
    every = Q.objectives(QUEST, {'0000000A': 1, '0000000B': 2, '0000000C': 3}, first=1)
    assert every == ([(10, 'Find A', [(1, 0, b''), (2, 0, b'')]), (20, '', [(2, 0, b''), (3, 0, b'')])],
                     [(1, 'Target0000000A', 1), (2, 'Target0000000B', 2), (3, 'Target0000000C', 3)])
    some = Q.objectives(QUEST, {'0000000C': 3}, first=1)
    assert some == ([(10, 'Find A', []), (20, '', [(3, 0, b'')])], [(3, 'Target0000000C', 3)])


def test_a_target_carries_its_own_conditions():
    """Each target's conditions are packed from its own prefix, after its QSTA."""
    seen = []
    goals, _ = Q.objectives(QUEST, {'0000000A': 1}, conditions=lambda at: seen.append(at) or b'C')
    assert seen == ['Objective[0].Target[0].'] and goals[0][2] == [(0, 0, b'C')]


@pytest.mark.parametrize('func, forms, shown, counted', [
    ('GetItemCount', {0x22643: 0x02022643}, 0x02022643, []),
    ('GetHasNote', {0x22643: 0x02022643}, 0x02022643, []),
    ('GetItemCount', {}, None, ['quest marker shown always: GetItemCount (MS12)']),
    ('GetStage', {}, 'never', [])])
def test_a_marker_shows_only_while_its_conditions_pass(func, forms, shown, counted):
    """An item's or note's count converts; one that cannot convert is counted; one of a missing quest never shows.

    See: docs/fork/fo4_pipeline.md#objective-targets
    """
    raw = struct.pack('<B3xfIIIII', 0, 1.0, C.FNV.index(func), 0x22643, 0, 0, 0).hex()
    builder = SimpleNamespace(forms=forms, script_vars={}, counts=Counter())
    got = Q._target_conditions({'EditorID': 'MS12', 'Objective[0].Target[0].Condition[0].Raw': raw},
                               'Objective[0].Target[0].', builder)
    assert list(builder.counts) == counted
    if isinstance(shown, int):
        assert struct.unpack_from('<H2xI', got, 6 + 8) == (C.FO4.index('GetItemCount'), shown)
    else:
        assert got == (NEVER_SHOWN if shown else b'')


def test_a_target_without_conditions_always_shows():
    """No test is written for it and nothing is counted."""
    builder = SimpleNamespace(forms={}, script_vars={}, counts=Counter())
    assert Q._target_conditions(QUEST, 'Objective[0].Target[0].', builder) == b'' and not builder.counts


def test_a_target_keeps_compass_marker_ignores_locks():
    """FNV's target flag 1 is FO4's QSTA bit 0; other bits are dropped."""
    rec = {**QUEST, 'Objective[0].Target[0].Flags': '1'}
    goals, _ = Q.objectives(rec, {'0000000A': 1, '0000000C': 3})
    assert goals[0][2][0][1] == 1 and goals[1][2][0][1] == 0


def test_a_mod_plugin_mirrors_what_its_masters_conditions_test(monkeypatch):
    """A master's line tests objective 10 and variable 0 of its quest, its package variable 1: the mod's copy of the
    script mirrors all three, and only the package's re-evaluates packages.

    See: docs/fork/fo4_pipeline.md#master-mirrors
    """
    from record_convert.base.conditions import GET_QUEST_VARIABLE
    from script_convert import context_setup, pipeline, target
    done = struct.pack('<B3xfHHIIII', 0, 1.0, 420, 0, 0x0E5123, 10, 0, 0).hex()
    by_line, by_package = (struct.pack('<B3xfHHIIII', 0, 1.0, GET_QUEST_VARIABLE, 0, 0x0E5123, index, 0, 0).hex()
                           for index in (0, 1))
    master = {'QUST': [{'FormID': '000E5123', 'EditorID': 'VMQTops', 'SCRI': '000E5124'}],
              'SCPT': [{'FormID': '000E5124', 'EditorID': 'VMQTopsScript', 'Variable[0].Index': '0',
                        'Variable[0].Name': 'bMet', 'Variable[1].Index': '1', 'Variable[1].Name': 'bSit'}],
              'INFO': [{'Condition[0].Raw': done, 'Condition[1].Raw': by_line}],
              'PACK': [{'Condition[0].Raw': by_package}]}
    monkeypatch.setattr(context_setup, 'export_dirs_with_masters', lambda d: ['master', d])
    monkeypatch.setattr(context_setup, 'load_records', lambda d, sigs: {s: master.get(s, []) for s in sigs})
    monkeypatch.setattr(pipeline, 'export_is_fallout', lambda d: True)
    monkeypatch.setattr(target, 'is_fallout4', lambda: True)
    own = {'INFO': [], 'QUST': []}
    objectives, quest_vars = pipeline._mirrors('mod', own, pipeline._master_chain('mod', own))
    assert objectives == {('vmqtops', 10): {'Done': 'TES4ObjDone_VMQTops_10'}}
    met, sit = Mirror('TES4QVar_VMQTops_bMet', False), Mirror('TES4QVar_VMQTops_bSit', True)
    assert quest_vars == {('vmqtops', 'bmet'): met, ('vmqtopsscript', 'bmet'): met,
                          ('vmqtops', 'bsit'): sit, ('vmqtopsscript', 'bsit'): sit}


@pytest.mark.parametrize('target', ['fallout4', 'skyrim'])
def test_show_map_allows_fast_travel_only_when_asked(monkeypatch, target):
    """ShowMap shows the marker; its optional 1 also makes it a fast-travel target."""
    from script_convert.converter import ScriptConverter
    from script_convert.cross_ref import CrossRefGraph
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', target)
    src = 'scn T\nbegin GameMode\n  ShowMap AMarker\n  ShowMap BMarker 1\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Quest', 'T')
    assert 'AMarker.AddToMap(false)' in out and 'BMarker.AddToMap(true)' in out
