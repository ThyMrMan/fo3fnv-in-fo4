"""Fallout 4 conversions on state and lists the build keeps: shared animations, package types, music, kept corpses.

See: docs/fork/fo4_plan_closing_drift.md#g16
"""

import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import.spike import music as M, package_types as P
from script_convert import anim_store_falloutnv as S
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV
from record_convert.base.plugin_reader import subrecords

#: The Fallout 4 helper scripts.
SCRIPTS = Path(S.__file__).parent / 'static_scripts' / 'fallout4'
#: (FormID, EditorID, signature) of the graph's records; the note makes it a Fallout export.
RECORDS = (('00000001', 'SomeRef', 'ACHR'), ('00000002', 'MyTopic', 'DIAL'), ('00000003', 'Note', 'NOTE'),
           ('00000004', 'Stinger', 'MUSC'), ('00000005', 'StealthBoy', 'ALCH'), ('00000006', 'Invis', 'MGEF'),
           ('00000007', 'BoxRef', 'REFR'), ('00000008', 'SleepNow', 'PACK'))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def graph(monkeypatch):
    """A Fallout cross-reference graph, emitting Fallout 4 Papyrus."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig
    xref._is_fallout = True
    xref.spell_effects['stealthboy'] = [('Invis', 49)]
    return xref


def _converted(graph, statements: str, extends: str = 'Quest', decls: str = '') -> str:
    """The script `statements` convert to in a GameMode block, after `decls`."""
    return ScriptConverter(graph).convert_standalone('T', f'scn T\n{decls}begin GameMode\n{statements}\nend\n', extends,
                                                     'T')


class _Writer:
    """Records by FormID; FormIDs hashed from the site and key."""

    def __init__(self):
        """No records yet."""
        self.records = {}

    def derive_formid(self, site: str, key) -> int:
        """A stable fake FormID."""
        return 0x01000000 | (hash((site, key)) & 0xFFFFFF)

    def add_record(self, sig: str, data: bytes) -> None:
        """Keep `data` by its FormID."""
        self.records[struct.unpack_from('<I', data, 12)[0]] = (sig, list(subrecords(data[24:])))


# ---------------------------------------------------------------------------
# The shared animation record
# ---------------------------------------------------------------------------

def test_an_animation_another_script_reads_is_shared():
    """DoorSCRIPT plays its own animation and Lever asks about the placed door: one key, both scripts; a script
    asking only about itself stays out."""
    scripts = [{'EditorID': 'DoorSCRIPT', 'SCTX': 'begin OnActivate\\r\\nPlayGroup Forward 1\\r\\nend'},
               {'EditorID': 'Lever', 'SCTX': 'if DoorRef.IsAnimPlaying == 0\\r\\nendif'},
               {'EditorID': 'Alone', 'SCTX': 'PlayGroup Left 1\\r\\nif IsAnimPlaying\\r\\nendif'}]
    xref = SimpleNamespace(edid_to_formid={'doorref': '20'}, record_scri={'10': '1'}, record_base={'20': '10'},
                           script_formid_to_edid={'1': 'DoorSCRIPT'}, attached_records=lambda fid: [])
    got = S.find_shared({'SCPT': scripts}, xref)
    assert got['keys'] == {'script:doorscript'} and got['scripts'] == {'doorscript', 'lever'} and not got['idles']


def test_a_script_testing_for_a_played_idle_has_idles_recorded():
    """`GetAnimAction == 13` in code asks for the record; an attack test or a comment does not."""
    def idles(text: str) -> bool:
        """The plan's idles for a plugin of one script."""
        return S.find_shared({'SCPT': [{'EditorID': 'X', 'SCTX': text}]}, None)['idles']
    assert idles('if (TunnelerREF.GetAnimAction == 13)\\r\\nendif') and idles('if getAnimAction != 13\\r\\nendif')
    assert not idles('if GetAnimAction == 2\\r\\nendif') and not idles('; if GetAnimAction == 13')


def _played(graph, ref: str, group: str = 'Backward') -> list:
    """The lines `<ref>.PlayGroup <group> 1` converts to, `ref` an activator."""
    graph.record_type['00000001'] = graph.record_type['00000007'] = 'ACTI'
    lines = [line.strip() for line in _converted(graph, f'{ref}.PlayGroup {group} 1').splitlines()]
    return [line for line in lines if ref in line and 'Property' not in line]


def test_a_play_on_a_region_imposter_is_recorded_before_its_3d_is_asked_for(graph, monkeypatch):
    """The Fort's fire is disabled as its script plays it: the gate finds the record. Another object keeps none.
    See: docs/fork/fo4_pipeline.md#imposter-plays
    """
    monkeypatch.setitem(S.SHARED, 'imposters', frozenset({'00000007'}))
    asked, play = 'If TES4Polyfill.Has3D({0})', '{0}.PlayGamebryoAnimation("Backward", True)'
    assert _played(graph, 'BoxRef') == ['TES4Polyfill.AnimPlayed(BoxRef, "Backward", 0.0000)', asked.format('BoxRef'),
                                        play.format('BoxRef')]
    assert _played(graph, 'SomeRef') == [asked.format('SomeRef'), play.format('SomeRef')]


def test_an_unequip_play_lets_the_objects_bodies_fall(graph):
    """The swinging traps, the sidewalk grate and the chandelier hang until their `Unequip`; nothing else is let go.
    See: docs/fork/fo4_pipeline.md#unequip-lets-go
    """
    assert _played(graph, 'SomeRef', 'unequip')[1:] == ['SomeRef.PlayGamebryoAnimation("unequip", True)',
                                                        'TES4Polyfill.ReleaseBreakaway(SomeRef)']
    helper = (SCRIPTS.parent / 'TES4Polyfill.psc').read_text(encoding='utf-8')
    body = helper[helper.index('Function ReleaseBreakaway('):].split('EndFunction')[0]
    assert body.index('akRef.SetMotionType(akRef.Motion_Dynamic, true)') < body.index('akRef.ApplyHavokImpulse(')


def test_the_gate_resumes_what_was_played_once_it_has_enabled_a_reference():
    """Enable, then ResumeAnim, on the same card; hiding resumes nothing."""
    lines = [line.strip() for line in (SCRIPTS / 'F3NV_ImposterGate.psc').read_text(encoding='utf-8').splitlines()]
    at = lines.index('Cards[i].Enable()')
    assert lines[at + 1:at + 4] == ['TES4Polyfill.ResumeAnim(Cards[i])', 'else', 'Cards[i].Disable()']


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('source, papyrus', [
    ('SomeRef.SetPackDuration 30', 'TES4Polyfill.SetPackDuration(SomeRef as Actor, 30 as Float)'),
    ('if SomeRef.HasBeenEaten\nendif', 'If TES4Polyfill.HasBeenEaten(SomeRef)'),
    ('if SomeRef.IsTalking != 1\nendif', '!(TES4Polyfill.IsTalking(SomeRef))'),
    ('if SomeRef.IsTalking\nendif', 'If TES4Polyfill.IsTalking(SomeRef)'),
    ('if IsPlayerGrabbedRef BoxRef\nendif', 'If (Game.GetPlayerGrabbedRef() == BoxRef)'),
    ('if SomeRef.GetCurrentAIPackage != 4\nendif', 'If !TES4PackageType4.HasForm(SomeRef.GetCurrentPackage())'),
    ('if SomeRef.GetCurrentAIPackage == 36\nendif', 'If TES4PackageType36.HasForm(SomeRef.GetCurrentPackage())'),
    ('if SomeRef.GetCurrentAIPackage != 6\nendif', 'If !TES4Polyfill.InTalk(SomeRef)'),
    ('if SomeRef.GetCurrentAIPackage == 5\nendif', 'If SomeRef.IsInCombat()'),
    ('if SomeRef.GetCurrentAIPackage == SleepNow\nendif', 'If SomeRef.GetCurrentPackage() == SleepNow'),
    ('if SomeRef.GetCurrentAIPackage < 1\nendif', 'If TES4PackageType0.HasForm(SomeRef.GetCurrentPackage())'),
    ('PlayMusic Stinger', 'TES4Polyfill.PlayMusic(Stinger)'),
    ('BoxRef.ResetInventory', 'TES4Polyfill.ResetInventory(BoxRef)'),
    ('if Player.IsSpellTarget StealthBoy\nendif',
     'If (TES4Effect_invis && Game.GetPlayer().HasMagicEffect(TES4Effect_invis))'),
])
def test_rows(graph, source, papyrus):
    """Each command converts with no `;NE:` note."""
    out = _converted(graph, source)
    assert papyrus in out and ';NE:' not in out


def test_an_order_of_package_types_asks_for_the_fewer(graph):
    """`> 6` is none of the types up to 6: five lists, combat and talk, each declared."""
    out = _converted(graph, 'if SomeRef.GetCurrentAIPackage > 6\nendif')
    lists = [f'TES4PackageType{code}' for code in range(5)]
    tests = [*(f'{name}.HasForm(SomeRef.GetCurrentPackage())' for name in lists), 'SomeRef.IsInCombat()',
             'TES4Polyfill.InTalk(SomeRef)']
    assert f'If !({" || ".join(tests)})' in out
    assert all(f'FormList Property {name} Auto Const' in out for name in lists)


def test_list_properties_are_declared(graph):
    """A type test's list and a music type are properties the build fills."""
    out = _converted(graph, 'PlayMusic Stinger\nif SomeRef.GetCurrentAIPackage == 4\nendif')
    assert 'FormList Property TES4PackageType4 Auto Const' in out and 'MusicType Property Stinger Auto Const' in out


def test_a_package_type_the_engine_alone_runs_stays_unconverted(graph):
    """Code 21 (get up) has no list: no type test."""
    assert 'TES4PackageType21' not in _converted(graph, 'if SomeRef.GetCurrentAIPackage == 21\nendif')


# ---------------------------------------------------------------------------
# What the build fills
# ---------------------------------------------------------------------------

def _package_builder():
    """A DLC-like builder: packages 1 and 2 made of types 4 and 12, 3 (type 4) the master's, 4 (type 4) left out."""
    packs = {f'{n:08X}': {'PKDT.Type': kind} for n, kind in ((1, '4'), (2, '12'), (3, '4'), (4, '4'))}
    ids = SimpleNamespace(is_own=lambda fid: fid < 3, held=lambda fid: 0x0200 + fid)
    return SimpleNamespace(writer=_Writer(), counts=Counter(), ids=ids, in_masters={0x0203},
                           packages=SimpleNamespace(packs=packs, made={'00000001': 0x0101, '00000002': 0x0102,
                                                                       '00000004': 0}))


def test_a_type_list_holds_the_made_and_held_packages_of_its_type():
    """Code 4's list: this build's package and the master's, not one left out or of another type."""
    builder = _package_builder()
    lists = P.PackageTypes(builder)
    fid = lists.list_form('TES4PackageType4')
    assert lists.list_form('Other') is None
    lists.write()
    sig, subs = builder.writer.records[fid]
    assert sig == 'FLST' and [struct.unpack('<I', v)[0] for k, v in subs if k == b'LNAM'] == [0x0101, 0x0203]


def _music(tmp_path, monkeypatch, names: dict):
    """A Music over MUSC records `names` {EditorID: file name} and the files in `tmp_path`."""
    monkeypatch.setattr(M, 'export_file', lambda folder, *parts: tmp_path.joinpath(*parts))
    music = M.Music.__new__(M.Music)
    music.builder = SimpleNamespace(writer=_Writer(), counts=Counter(), export_dir=tmp_path, data_dir=tmp_path,
                                    sounds=SimpleNamespace(jobs=[]))
    music.made, music.tracks, music.lists, music.jobs = {}, {}, {}, []
    music.musc = {i: {'FormID': f'{i:08X}', 'EditorID': edid, 'FNAM.FileName': file}
                  for i, (edid, file) in enumerate(names.items(), 1)}
    return music


def test_played_music_plays_one_of_its_files_once(tmp_path, monkeypatch):
    """A file plays alone and a folder's shipped files are its choices; no file or no such file gives no music."""
    (tmp_path / 'music' / 'battle').mkdir(parents=True)
    for name in ('battle/a.mp3', 'battle/b.mp3', 'sting.mp3'):
        (tmp_path / 'music' / name).write_bytes(b'')
    music = _music(tmp_path, monkeypatch, {'Stinger': 'sting.mp3', 'DefaultBattle': 'battle' + chr(92), '1NoMusic': '',
                                           'Endgame01': 'endgame' + chr(92) + 'one.mp3'})
    assert music.played('1NoMusic') is None and music.played('Endgame01') is None and music.played('Absent') is None
    for name, tracks in (('stinger', 1), ('defaultBattle', 2)):
        _, subs = music.builder.writer.records[music.played(name)]
        subs = dict(subs)
        assert len(subs[b'TNAM']) == 4 * tracks and struct.unpack('<I', subs[b'FNAM'])[0] == M.PLAYED_FLAGS
