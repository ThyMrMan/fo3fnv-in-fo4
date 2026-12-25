"""FNV's companion wheel: its words, follower topics, companion scripts and records.

See: docs/fork/fo4_pipeline.md#companion-wheel
"""

import re
import shutil
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import import cleanroom
from fo4_import.base import mxmlc
from fo4_import.base.papyrus import FO4_COMPILER, compile_folder, header_dirs
from fo4_import.companion_wheel import movie
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import companion_wheel as CW
from script_convert.helpers_fallout4 import fallout4_helper

REPO = Path(__file__).resolve().parents[1]
FNV_EXPORT = REPO / 'export' / 'FalloutNV.esm'
STATIC = REPO / 'script_convert' / 'static_scripts' / 'fallout4'
WHEEL_PSC = STATIC / 'F3NV_CompanionWheel.psc'
needs_flex = pytest.mark.skipif(not mxmlc.available(), reason='the Flex SDK is not installed')
needs_compiler = pytest.mark.skipif(not FO4_COMPILER.is_file() or cleanroom.checkout() is None,
                                    reason='the FO4 Papyrus compiler or Cleanroom UI is not installed')
WORD = {'EditorID': 'SCWHEELUSESTIMPAK', 'DATA.Value': 'Heal'}


def _game(monkeypatch, gmsts: list, own: tuple = (), game: str = 'fnv') -> None:
    """An export of `game` whose GMSTs are `gmsts` and own SCPTs `own`, with no FalloutNV.exe or movie install."""
    monkeypatch.setattr(CW, 'source_game', lambda _d: game)
    monkeypatch.setattr(CW, 'export_records', lambda _d, sig: list(gmsts) if sig == 'GMST' else [])
    monkeypatch.setattr(CW, 'own_records', lambda _d, sig: list(own))
    monkeypatch.setattr(CW, 'default_text', lambda _name: '')
    monkeypatch.setattr(CW.movie, 'install', lambda _data: 1)


def _builder(tmp_path: Path, built: tuple = ()) -> SimpleNamespace:
    """A cell builder stand-in recording the records written ({type: [blob]})."""
    written = {}
    formid = lambda site, key: 0x800 + len(key)
    writer = SimpleNamespace(derive_formid=formid, own_formid=formid, from_master=lambda site, key: 0x01000900,
                             add_record=lambda sig, blob: written.setdefault(sig, []).append(blob))
    scripts = SimpleNamespace(dir=tmp_path, used=[], helper_index=2,
                              name=lambda fid: 'FalloutNV_VeronicaSCRIPT' if fid == 0x1234 else None)
    return SimpleNamespace(writer=writer, scripts=scripts, built=list(built), items=SimpleNamespace(item=lambda f: 0x900),
                           plugin_file='FalloutNV.esm', data_dir=tmp_path, counts=Counter(), written=written)


def test_the_words_take_the_games_setting_in_any_case(monkeypatch):
    """A game's setting wins, matched in any case; else our default."""
    _game(monkeypatch, [WORD])
    words = CW.texts('FalloutNV.esm')
    assert words[3] == 'Heal' and words[0] == 'Companion Commands' and words[-1] == 'Exit'


def test_the_wheel_topics_are_said_only_in_a_game_with_the_wheel(monkeypatch):
    """Fallout 3 (no wheel) says none; New Vegas says its follower topics, by EditorID in any case."""
    dials = {'000B16D1': {'EditorID': 'FollowersWait'}, '000B16D2': {'EditorID': 'followerstacticscombatmelee'},
             '000B16D3': {'EditorID': 'GREETING'}}
    _game(monkeypatch, [], game='fo3')
    assert CW.wheel_topics('Fallout3.esm', dials) == set()
    _game(monkeypatch, [])
    assert CW.wheel_topics('FalloutNV.esm', dials) == {'000B16D1', '000B16D2'}


def test_a_companion_script_declares_its_follower_variables_as_bits():
    """Bits follow VARIABLES: Waiting (1) and CombatStyleRanged (3) give 0b1010."""
    psc = ('ScriptName FalloutNV_VeronicaSCRIPT extends Actor\nInt Property Waiting Auto Conditional\n'
           'Int Property CombatStyleRanged Auto Conditional\nInt Property DoOnce Auto Conditional\n')
    assert CW.declared_bits(psc) == 0b1010


def test_the_papyrus_reads_every_word_and_topic_slot_the_build_writes():
    """The wheel script's Texts and Say slots match TEXTS and TOPICS."""
    psc = WHEEL_PSC.read_text(encoding='utf-8')
    assert max(int(i) for i in re.findall(r'Texts\[(\d+)', psc)) == len(CW.TEXTS) - 1
    assert len(re.findall(r'Int Property Say\w+ = \d+ AutoReadOnly', psc)) == len(CW.TOPICS)


def test_the_game_plugin_writes_its_table_the_list_and_the_wheel(monkeypatch, tmp_path):
    """New Vegas: its table (wheel topics, companion scripts), the tables' list and the wheel quest."""
    _game(monkeypatch, [WORD], [{'FormID': '00001234', 'EditorID': 'VeronicaSCRIPT'}])
    (tmp_path / 'FalloutNV_VeronicaSCRIPT.psc').write_text('Int Property Waiting Auto Conditional\n', encoding='utf-8')
    builder = _builder(tmp_path)
    wheel = CW.CompanionWheel(builder, Path('FalloutNV.esm'))
    wheel.saw({'000B16D1': 0x00ABCDEF, '000A0000': 0x123}, {'000B16D1': {'EditorID': 'FollowersWait'},
                                                            '000A0000': {'EditorID': 'GREETING'}})
    wheel.build()
    assert wheel.slots == [(2, 0x00ABCDEF)]
    assert [len(builder.written[sig]) for sig in ('QUST', 'FLST')] == [2, 1]
    assert b'FalloutNV_VeronicaSCRIPT' in builder.written['QUST'][0] and b'Heal' in builder.written['QUST'][1]
    assert {'F3NV_CompanionWheel', 'F3NV_CompanionWheelPlayer', 'F3NV_CompanionWheelTable'} <= set(builder.scripts.used)


def test_a_dlc_writes_only_its_table_and_fallout_3_nothing(monkeypatch, tmp_path):
    """A DLC (built masters) joins the game's list with its own table; a game without the wheel writes nothing."""
    _game(monkeypatch, [])
    dlc = _builder(tmp_path, built=['FalloutNV.esm'])
    wheel = CW.CompanionWheel(dlc, Path('DeadMoney.esm'))
    wheel.saw({'0100AAAA': 0x01000801}, {'0100AAAA': {'EditorID': 'FollowersLetsGo'}})
    wheel.build()
    assert list(dlc.written) == ['QUST'] and len(dlc.written['QUST']) == 1
    _game(monkeypatch, [], game='fo3')
    fo3 = _builder(tmp_path)
    CW.CompanionWheel(fo3, Path('Fallout3.esm')).build()
    assert fo3.written == {}


def test_an_order_stops_at_the_first_line_that_begins_from_the_companions_own_table():
    """Say asks the table with the companion's script first and no other once a line began (#213)."""
    psc = WHEEL_PSC.read_text(encoding='utf-8')
    say = psc[psc.index('Function Say(Int'):psc.index('Bool Function SayFrom(')]
    assert say.index('SayFrom(CompanionTable') < say.index('While !said') < say.index('SayFrom(t,')
    assert 'SayBegan(Companion)' in psc and 'While i >= 0 && !began' in psc


@needs_compiler
def test_the_wheel_and_ammo_scripts_compile(tmp_path):
    """The wheel's and the ammo hotkey's scripts and Fallout 4's TES4_TwoStateActivator compile against our static
    scripts, Cleanroom UI's and the game's headers."""
    src, shared, out = tmp_path / 'src', tmp_path / 'shared', tmp_path / 'out'
    for folder in (src, shared, out):
        folder.mkdir()
    for name, folder in (('TES4Polyfill', shared), ('TES4_TwoStateActivator', src)):
        text = (STATIC.parent / f'{name}.psc').read_text(encoding='utf-8')
        (folder / f'{name}.psc').write_text(fallout4_helper(name, text), encoding='utf-8')
    for path in (*STATIC.glob('F3NV_CompanionWheel*.psc'), *STATIC.glob('F3NV_AmmoSwitch*.psc')):
        shutil.copy(path, src)
    imports = (src, shared, STATIC, STATIC.parent, cleanroom.source() / 'papyrus', header_dirs())
    log = compile_folder(src, out, ';'.join(str(p) for p in imports))
    assert sorted(p.stem for p in out.glob('*.pex')) == sorted(p.stem for p in src.glob('*.psc')), log


@needs_flex
def test_the_movie_builds_to_the_same_bytes_twice(tmp_path):
    """Two builds are identical, with the class and the events the wheel script hears."""
    first, second = movie.compile_movie(tmp_path / 'a.swf'), movie.compile_movie(tmp_path / 'b.swf')
    raw = first.read_bytes()
    assert raw == second.read_bytes()
    assert all(name in raw for name in (b'F3NV_CompanionWheel', b'F3NV_WheelPick', b'F3NV_WheelClose'))


@pytest.mark.skipif(not (FNV_EXPORT / 'DIAL.txt').is_file(), reason='no FalloutNV.esm export')
def test_fnv_holds_every_wheel_topic_and_its_indicator():
    """FalloutNV.esm names each of TOPICS once and holds the wheel's indicator setting."""
    dials = {r['FormID']: r for r in export_records(FNV_EXPORT, 'DIAL')}
    names = sorted(dials[fid]['EditorID'] for fid in CW.wheel_topics(FNV_EXPORT, dials))
    assert names == sorted(CW.TOPICS)
