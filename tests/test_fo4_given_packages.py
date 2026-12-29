"""Packages scripts give (AddScriptPackage): they start whatever their tests say, and are over once done.

See: docs/fork/fo4_pipeline.md#script-package-done
"""

import struct
from types import SimpleNamespace

import pytest

from fo4_import.spike import given_keyword as GK
from fo4_import.spike.records import pack_ctda
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.packages.aliases import build_script_assigned_packages
from script_convert import given_packages as G
from script_convert import package_events as PE
from script_convert.cross_ref import CrossRefGraph
from script_convert.package_fragments import package_psc

#: The tests a package may carry, as the export writes them.
TESTS = {'ConditionCount': '1', 'Condition[0].Raw': '00', 'PSDT.Time': '18', 'PSDT.Duration': '0'}
#: A line's end script giving every package below but Unnamed, which only a comment names.
CALLS = '\\r\\n'.join(['\\tCloverREF.addscriptpackage Greet ; CloverREF.AddScriptPackage Unnamed', 'AddScriptPackage, "Walk"',
                       *(f'A.AddScriptPackage {n}' for n in ('Listed', 'Sandbox', 'Hours', 'Rounds', 'Once', 'Chat'))])


def _pack(fid: str, name: str, kind: str, **more) -> dict:
    """PACK `fid` named `name` of type `kind`, with TESTS."""
    return {'FormID': fid, 'EditorID': name, 'PKDT.Type': kind, 'PKDT.Flags': '0', **TESTS, **more}


#: One package per rule.
PACKS = [_pack('A1', 'Greet', '15', **{'PTDT.Target': '00000014'}), _pack('A2', 'Listed', '6'), _pack('A3', 'Unnamed', '6'),
         _pack('A4', 'Walk', '6'), _pack('A5', 'Sandbox', '12'),
         _pack('A6', 'Hours', '6', **{'PKDT.Flags': '4', 'PSDT.Duration': '24'}),
         _pack('A7', 'Rounds', '13', **{'PKPT.Repeatable': '1'}), _pack('A8', 'Once', '13', **{'PKPT.Repeatable': '0'}),
         _pack('A9', 'Chat', '15', **{'PTDT.Target': '00026010'})]


@pytest.fixture
def given(monkeypatch) -> dict:
    """{EditorID: record} of PACKS as given() leaves them; an NPC lists Listed."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    monkeypatch.setattr(G, 'script_texts', lambda _: [CALLS, 'scn Other'])
    monkeypatch.setattr(G, 'export_records', lambda _, sig: [{'AIPackage[0]': 'A2'}] * (sig == 'NPC_'))
    return {r['EditorID']: r for r in G.given(PACKS, 'export')}


def test_a_given_package_loses_its_tests_unless_an_actor_lists_it(given):
    """Greetings, walks, chats and a Patrol walked once start anyway; what never ends or no script gives keeps them."""
    marked = {name for name, rec in given.items() if rec.get(G.GIVEN)}
    assert marked == {'Greet', 'Listed', 'Walk', 'Once', 'Chat'}
    assert {name for name, rec in given.items() if TESTS.keys() <= rec.keys()} == set(given) - marked | {'Listed'}
    assert {name for name, rec in given.items() if G.ends(rec)} == marked - {'Greet'}


def test_the_end_fragment_lets_the_actor_go_last(given):
    """A walk's OnEnd, made for it, closes with Finished; a chat's is F3NV_DialoguePackage's; a greeting has none."""
    hooks = PE.package_hooks([], given.values())
    assert hooks == {fid: {'OnEnd': []} for fid in ('A2', 'A4', 'A8')}
    psc = package_psc(given['Walk'], CrossRefGraph(), hooks['A4'])
    assert psc.split('EndFunction')[0].rstrip().endswith('TES4ScriptPackages.Finished(akActor, Self)')
    assert 'F3NV_ScriptPackages Property TES4ScriptPackages Auto' in psc


def test_a_listed_packages_conditions_pass_for_an_actor_given_it():
    """A or B and C becomes (given or A or B) and (given or C)."""
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x0A000123)
    a, b, c = pack_ctda(GK.OR, 1.0, 1), pack_ctda(0, 1.0, 2), pack_ctda(0, 1.0, 3)
    tests = [struct.unpack('<B3xfH2xI', data[:16]) for _, data in subrecords(GK.start_anyway(writer, a + b + c))]
    given = (GK.OR, 1.0, GK.HAS_KEYWORD, 0x0A000123)
    assert tests == [given, (GK.OR, 1.0, 1, 0), (0, 1.0, 2, 0), given, (0, 1.0, 3, 0)]
    assert GK.start_anyway(writer, b'') == b''


@pytest.mark.parametrize('own, written', [(0x0A, 1), (0x0B, 0)])
def test_only_the_game_writes_the_keyword(own, written):
    """A plugin on the game uses its master's."""
    out = []
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x0A000123, own_index=own, add_record=lambda sig, b: out.append(b))
    assert GK.write_given_keyword(writer) == 0x0A000123 and len(out) == written
    assert all(rec.form_id == 0x0A000123 for blob in out for rec, _ in walk(blob, span=(0, len(blob))))


def test_a_lines_end_script_and_a_packages_own_give_packages_too():
    """Both name the actor; a bare call at a line's end is its speaker's."""
    speaker = '00000000' '0000803f' '48000000' '00000a00' '00000000' '00000000' '00000000'
    by_type = {'INFO': [{'ResultScriptEnd': 'AddScriptPackage Walk', 'Condition[0].Raw': speaker}],
               'PACK': [{'OnEnd.Script': 'BobREF.AddScriptPackage Next'}]}
    assert build_script_assigned_packages(by_type, {1: 'Walk', 2: 'Next', 3: 'BobREF'}) == {1: {0x0A0000}, 2: {3}}
