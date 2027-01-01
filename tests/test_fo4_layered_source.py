"""A source plugin read with its master: the layered export and binary source (export_index, install)."""

import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import.base import install as I
from fo4_import.base.writer import pack_fo4_header, pack_fo4_record
from fo4_import.pipeline import export_index as X
from fo4_import.spike import quest as Q
from fo4_import.spike import radio as RA
from fo4_import.spike.conversation import Conversations, Hub
from fo4_import.spike import radio_program as RP
from fo4_import.spike.conditions import raws
from fo4_import.spike.response_sounds import RADIO_TOPIC
from fo4_import.spike.say_topics import SayTopics, blocker, dlc_lines, with_quest
from record_convert.base.writer import pack_group, pack_subrecord
from tools.validate.export_master_refs import check

PISTOL, RIFLE, AMMO, MISSING, GUN = 0x1000, 0x1001, 0x1002, 0x2000, 0x01000800
#: The real exports of Broken Steel and its game, when present.
BROKEN_STEEL, FALLOUT3 = (Path(__file__).resolve().parents[1] / 'export' / p for p in ('BrokenSteel.esm', 'Fallout3.esm'))
#: The real exports of Old World Blues and its game, when present.
OLD_WORLD_BLUES, NEW_VEGAS = (BROKEN_STEEL.parent / p for p in ('OldWorldBlues.esm', 'FalloutNV.esm'))


def _plugin(path, masters: list, weapons: dict) -> None:
    """Write a plugin at `path` with `masters` and WEAP records {FormID: EditorID}."""
    recs = b''.join(pack_fo4_record('WEAP', fid, 0, pack_subrecord('EDID', f'{e}\0'.encode())) for fid, e in weapons.items())
    path.write_bytes(pack_fo4_header(masters, len(weapons), 0x800, 0, '') + pack_group(0, b'WEAP', recs))


def _export(folder, masters: list, weapons: dict) -> None:
    """Write an export folder with `masters` in _HEADER.txt and WEAP.txt of {FormID: (EditorID, ammo)}."""
    folder.mkdir()
    (folder / '_HEADER.txt').write_text(''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)), encoding='utf-8')
    blocks = [f'Signature=WEAP\nFormID={fid:08X}\nEditorID={e}\nNAM0={ammo:08X}\n' for fid, (e, ammo) in weapons.items()]
    (folder / 'WEAP.txt').write_text('\n'.join(f'---RECORD_BEGIN---\n{b}---RECORD_END---\n' for b in blocks),
                                     encoding='utf-8')


def test_a_dlc_export_reads_its_own_records_then_its_masters_it_does_not_override(tmp_path):
    """The DLC's override and gun first, then the game's gun it leaves; the game export alone is unchanged; the
    check finds the gun's ammo in the master and the override's missing one."""
    _export(tmp_path / 'Game.esm', [], {PISTOL: ('Pistol', AMMO), RIFLE: ('Rifle', AMMO)})
    _export(tmp_path / 'Dlc.esm', ['Game.esm'], {RIFLE: ('RifleDlc', MISSING), GUN: ('Gun', PISTOL)})
    X.export_masters.cache_clear()
    names = [r['EditorID'] for r in X.export_records(tmp_path / 'Dlc.esm', 'WEAP')]
    assert names == ['RifleDlc', 'Gun', 'Pistol'] and len(X.export_records(tmp_path / 'Game.esm', 'WEAP')) == 2
    found = check(tmp_path / 'Dlc.esm')
    assert (found['master'], found['own'], sum(found['missing'].values())) == (1, 0, 1)


def _records(folder, sig: str, records: list) -> None:
    """Write `folder`'s `sig`.txt of `records` (dicts of KEY=VALUE)."""
    blocks = [''.join(f'{k}={v}\n' for k, v in {'Signature': sig, **r}.items()) for r in records]
    (folder / f'{sig}.txt').write_text(''.join(f'---RECORD_BEGIN---\n{b}---RECORD_END---\n' for b in blocks),
                                       encoding='utf-8')


def test_a_master_reference_the_dlc_deletes_stays_disabled_and_other_deleted_records_go(tmp_path):
    """A deleted game reference reads as the game's, Initially Disabled; a deleted game gun is gone."""
    _export(tmp_path / 'Game.esm', [], {PISTOL: ('Pistol', AMMO)})
    _export(tmp_path / 'Dlc.esm', ['Game.esm'], {})
    _records(tmp_path / 'Game.esm', 'REFR', [{'FormID': '00003000', 'NAME': '00001000', 'RecordFlags': '0'}])
    _records(tmp_path / 'Dlc.esm', 'REFR', [{'FormID': '00003000', 'RecordFlags': '32'}])
    _records(tmp_path / 'Dlc.esm', 'WEAP', [{'FormID': f'{PISTOL:08X}', 'RecordFlags': '32'}])
    X.export_masters.cache_clear()
    refs = X.export_records(tmp_path / 'Dlc.esm', 'REFR')
    assert [(r['NAME'], r['RecordFlags']) for r in refs] == [('00001000', str(X.DISABLED))]
    assert X.export_records(tmp_path / 'Dlc.esm', 'WEAP') == ()


def _radio_line(fid: str, dial: str, *choices, text: str = '') -> dict:
    """An exported line of station quest 00000100 in `dial`, choosing `choices`."""
    return {'FormID': fid, 'ParentDIAL': dial, 'QSTI.Quest': '00000100', 'ChoiceCount': str(len(choices)),
            **{f'Choice[{i}]': c for i, c in enumerate(choices)}, 'Response[0].ResponseText': text}


def test_a_dlc_program_on_its_games_station_reads_the_games_lines_and_keeps_its_steps(tmp_path):
    """Broken Steel on Galaxy News: a DLC build's program on its game's station quest reads the game's lines (with
    the quest's conditions) beside its own, in the game's order (its changed game line in the game's place); the
    game's steps keep their places, its new step follows. Without masters both are as before.
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    hello, news, sports, extra = RP.RADIO_HELLO, '00000900', '00000901', '01000900'
    game = [_radio_line('00000A01', hello, news), _radio_line('00000A02', news, sports),
            _radio_line('00000A03', sports, hello)]
    dlc = [_radio_line('01000A10', hello, extra), _radio_line('00000A02', news, sports, text='changed'),
           _radio_line('01000A11', extra)]
    _export(tmp_path / 'Game.esm', [], {})
    _export(tmp_path / 'Dlc.esm', ['Game.esm'], {})
    _records(tmp_path / 'Game.esm', 'INFO', game)
    _records(tmp_path / 'Dlc.esm', 'INFO', dlc)
    X.export_masters.cache_clear()
    view = X.export_records(tmp_path / 'Dlc.esm', 'INFO')
    say = SayTopics.__new__(SayTopics)
    say.export_dir = tmp_path / 'Dlc.esm'
    say.dials = {d: {'DATA.Type': RADIO_TOPIC} for d in (hello, news, sports, extra)}
    say.infos = {'00000100': [r for r in view if r['FormID'] in ('01000A10', '00000A02', '01000A11')]}
    say.theirs = {'00000100': [r for r in view if r['FormID'] in ('00000A01', '00000A03')]}
    test = (bytes(8) + struct.pack('<II', 72, 7) + bytes(12)).hex()
    say.quest_conditions = {'00000100': [test]}
    lines = RP.radio_lines(say, {'FormID': '00000100'})
    assert [r['FormID'] for r in lines] == ['00000A01', '00000A02', '00000A03', '01000A10', '01000A11']
    assert lines[1]['Response[0].ResponseText'] == 'changed' and lines[0]['Condition[0].Raw'] == test
    older = RP.older_lines(say, {'FormID': '00000100'})
    assert [[r['FormID'] for r in view] for view in older] == [['00000A01', '00000A02', '00000A03']]
    assert RP.steps(RP.by_topic(lines)) == [(hello,), (news,), (extra,), (sports,)]
    assert RP.views(older, lines)[-1][1] == [(hello,), (news,), (sports,), (extra,)]
    assert RP.views([], game)[-1][1] == [(hello,), (news,), (sports,)]
    assert X.oldest_first(tmp_path / 'Game.esm', 'INFO', game[::-1]) == game[::-1]


def test_a_dlc_program_keeps_the_games_step_and_song_numbers_when_it_deletes_a_game_line():
    """A DLC deleting a game song line and making a game line a song: the game's steps keep their places and the
    game's songs (as the game has them) their numbers; the DLC's new songs are numbered after them.
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    hello, news, sports, extra = RP.RADIO_HELLO, '00000900', '00000901', '01000900'
    game = [_radio_line('00000A01', hello, news), _radio_line('00000A02', news, sports),
            _radio_line('00000A03', sports, hello), _radio_line('00000A04', sports, hello)]
    dlc = [game[0], game[1], game[3], _radio_line('01000A10', hello, extra), _radio_line('01000A11', extra)]
    songs = {1: {'00000A03', '00000A04'}, 0: {'00000A02', '00000A04', '01000A11'}}
    program = RP.Program.__new__(RP.Program)
    program.views, program.numbers = RP.views([game], dlc), {}
    program._voice = lambda line, skip: (1, 0, 'song' if line['FormID'] in songs[skip] else None)
    program._number()
    assert program.views[-1][1] == [(hello,), (news,), (sports,), (extra,)]
    assert program.numbers == {'00000A03': 1, '00000A04': 2, '00000A02': 3, '01000A11': 4}


@pytest.mark.skipif(not (BROKEN_STEEL / 'INFO.txt').is_file() or not (FALLOUT3 / 'INFO.txt').is_file(),
                    reason='needs the BrokenSteel.esm and Fallout3.esm exports')
def test_broken_steels_galaxy_news_program_hears_the_games_station_and_keeps_the_games_steps():
    """Broken Steel's build of Galaxy News: the game's transmitter (in the built Fallout3.esm, not this build) maps,
    so no line falls to its quest's GetIsID test (all did: no program); the game's lines read in the game's order
    and its steps keep the game build's places, Broken Steel's new ones after.
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    X.export_masters.cache_clear()
    gnr, station = '00022486', 0x00022487
    radio = RA.Radio.__new__(RA.Radio)
    radio.stations, radio.made = RA.radio_stations(BROKEN_STEEL), set()
    radio.builder = SimpleNamespace(in_masters=frozenset({0x02000000 | station}), fnv_id=lambda f: 0x02000000 | f)
    say = SayTopics.__new__(SayTopics)
    say.export_dir, own = BROKEN_STEEL, dlc_lines(BROKEN_STEEL)
    say.dials = {r['FormID'].upper(): r for r in X.export_records(BROKEN_STEEL, 'DIAL')}
    quest = next(q for q in X.export_records(BROKEN_STEEL, 'QUST') if q['FormID'] == gnr)
    lines = [r for r in X.export_records(BROKEN_STEEL, 'INFO') if r.get('QSTI.Quest') == gnr]
    say.infos = {gnr: [with_quest(r, raws(quest)) for r in lines if r['FormID'] in own]}
    say.theirs, say.quest_conditions = {gnr: [r for r in lines if r['FormID'] not in own]}, {gnr: raws(quest)}
    lines, older = RP.radio_lines(say, quest), RP.older_lines(say, quest)
    form_map = {**{int(q['FormID'], 16): 1 for q in X.export_records(BROKEN_STEEL, 'QUST')}, **radio.form_map()}
    assert station in form_map and not [r for r in lines if blocker(r, form_map, {}).startswith('GetIsID')]
    game = [r for r in X.export_records(FALLOUT3, 'INFO') if r.get('QSTI.Quest') == gnr
            and say.dials.get(r['ParentDIAL'].upper(), {}).get('DATA.Type') == RADIO_TOPIC]
    assert [[r['FormID'] for r in view] for view in older] == [[r['FormID'] for r in game]]
    built, ours = RP.steps(RP.by_topic(game)), RP.views(older, lines)[-1][1]
    assert ours[:len(built)] == built and len(ours) > len(built)


def test_a_dlc_export_with_its_master_missing_says_so(tmp_path):
    """An export naming a master not exported stops the build with its name."""
    _export(tmp_path / 'Dlc.esm', ['Game.esm'], {})
    X.export_masters.cache_clear()
    with pytest.raises(SystemExit, match='Game.esm'):
        X.export_records(tmp_path / 'Dlc.esm', 'WEAP')


def test_the_binary_source_walks_the_dlc_then_its_masters_records(tmp_path, monkeypatch):
    """source_walk: the DLC's records (its override first), then the master's it leaves, each FormID once; past
    the DLC (skip), the master's alone."""
    _plugin(tmp_path / 'Game.esm', [], {PISTOL: 'Pistol', RIFLE: 'Rifle'})
    _plugin(tmp_path / 'Dlc.esm', ['Game.esm'], {RIFLE: 'RifleDlc', GUN: 'Gun'})
    monkeypatch.setitem(I._SOURCE, 'plugin', tmp_path / 'Dlc.esm')
    I._read.cache_clear()
    walked = [(r.form_id, r.body) for r, _ in I.source_walk(b'WEAP')]
    assert [f for f, _ in walked] == [RIFLE, GUN, PISTOL] and b'RifleDlc' in walked[0][1]
    walked = [(r.form_id, r.body) for r, _ in I.source_walk(b'WEAP', skip=1)]
    assert [f for f, _ in walked] == [PISTOL, RIFLE] and b'RifleDlc' not in walked[1][1]
    assert [r.form_id for r, _ in I.plugin_walk((tmp_path / 'Game.esm').read_bytes(), b'WEAP')] == [PISTOL, RIFLE]
    assert I.masters_of((tmp_path / 'Dlc.esm').read_bytes()) == ['Game.esm']


def test_a_dlc_asset_is_its_own_file_else_its_masters(tmp_path):
    """export_file: the DLC's file, else the game's, else the DLC's own path; AssetRoot joins the same way."""
    _export(tmp_path / 'Game.esm', [], {})
    _export(tmp_path / 'Dlc.esm', ['Game.esm'], {})
    for folder, name in (('Game.esm', 'base.nif'), ('Game.esm', 'both.nif'), ('Dlc.esm', 'both.nif'), ('Dlc.esm', 'new.nif')):
        (tmp_path / folder / 'meshes').mkdir(exist_ok=True)
        (tmp_path / folder / 'meshes' / name).write_bytes(folder.encode())
    X.export_masters.cache_clear()
    dlc = tmp_path / 'Dlc.esm'
    assert [X.export_file(dlc, 'meshes', n).read_bytes() for n in ('base.nif', 'both.nif', 'new.nif')] == [
        b'Game.esm', b'Dlc.esm', b'Dlc.esm']
    assert X.export_file(dlc, 'meshes', 'gone.nif') == dlc / 'meshes' / 'gone.nif'
    assert (X.asset_root(dlc, 'meshes') / 'base.nif').read_bytes() == b'Game.esm'
    assert (X.asset_root(dlc, 'meshes') / 'sub' / 'deep.nif').path() == dlc / 'meshes' / 'sub' / 'deep.nif'
    (tmp_path / 'Game.esm' / 'meshes' / 'sub').mkdir()
    (tmp_path / 'Game.esm' / 'meshes' / 'sub' / 'deep.nif').write_bytes(b'x')
    (dlc / 'meshes' / 'sub').mkdir()
    assert str(X.asset_root(dlc, 'meshes') / 'sub' / 'deep.nif') == str(tmp_path / 'Game.esm' / 'meshes' / 'sub' / 'deep.nif')


def _infos(folder, masters: list, infos: dict) -> None:
    """Write an export folder with `masters` and INFO.txt of {FormID: (previous line, text)}."""
    folder.mkdir()
    (folder / '_HEADER.txt').write_text(''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)), encoding='utf-8')
    blocks = [f'Signature=INFO\nFormID={fid:08X}\nPNAM.PrevInfo={prev:08X}\nResponse[0].ResponseText={text}\n'
              for fid, (prev, text) in infos.items()]
    (folder / 'INFO.txt').write_text('\n'.join(f'---RECORD_BEGIN---\n{b}---RECORD_END---\n' for b in blocks),
                                     encoding='utf-8')


def test_a_dlcs_lines_are_its_own_and_its_overrides_changing_more_than_their_place(tmp_path):
    """Its own line and a game line it rewords are the DLC's; a game line it only moved (PNAM) stays the game's;
    a plugin without masters has no such filter."""
    root = tmp_path
    _infos(root / 'Game.esm', [], {0x10: (0, 'Hi'), 0x11: (0x10, 'Bye')})
    _infos(root / 'Dlc.esm', ['Game.esm'], {0x10: (0x01000800, 'Hi'), 0x11: (0x10, 'Later'), 0x01000800: (0, 'New')})
    assert dlc_lines(root / 'Dlc.esm') == {'00000011', '01000800'}
    assert dlc_lines(root / 'Game.esm') is None


def _build_say(export_dir) -> SayTopics:
    """A SayTopics of `export_dir`'s build holding only its lines (dlc_lines), by quest."""
    say, own = SayTopics.__new__(SayTopics), dlc_lines(export_dir)
    say.export_dir, say.infos = export_dir, {}
    for rec in X.export_records(export_dir, 'INFO'):
        if own is None or rec['FormID'].upper() in own:
            say.infos.setdefault(rec.get('QSTI.Quest', '').upper(), []).append(rec)
    return say


def _quest_aliases(export_dir, quest: str) -> list:
    """The alias ids `export_dir`'s build gives FNV quest `quest`: Speaker and Listener when Conversations says it
    has lines, its objective targets (every one built) after Speaker."""
    rec = next(q for q in X.own_records(export_dir, 'QUST') if q['FormID'] == quest)
    speaker = Conversations(_build_say(export_dir), rec, 1, {}, Hub()).has_lines()
    built = {v.upper(): 1 for k, v in rec.items() if k.startswith('Objective[') and k.endswith('.FormID')}
    _, targets = Q.objectives(rec, built, int(speaker))
    return [Q.SPEAKER_ALIAS] * speaker + [alias for alias, _, _ in targets] + [Q.LISTENER_ALIAS] * speaker


@pytest.mark.skipif(not all((p / 'INFO.txt').is_file() for p in (BROKEN_STEEL, FALLOUT3, OLD_WORLD_BLUES, NEW_VEGAS)),
                    reason='needs the Broken Steel, Old World Blues and their games exports')
def test_a_dlc_override_of_a_game_quest_with_lines_keeps_the_game_builds_speaker_and_alias_ids():
    """Broken Steel's MS11, Old World Blues' Generic and GenericFeralGhoul hold no line of their own: their override
    keeps the game build's Speaker and Listener, and its objective targets their ids; a DLC quest without lines
    gets neither.
    See: docs/fork/fo4_plugin_layout.md#dlc-quest-speakers
    """
    X.export_masters.cache_clear()
    for dlc, game, quest in ((BROKEN_STEEL, FALLOUT3, '00014E9E'), (OLD_WORLD_BLUES, NEW_VEGAS, '000038B2'),
                             (OLD_WORLD_BLUES, NEW_VEGAS, '0007AE95')):
        ours = _quest_aliases(dlc, quest)
        assert ours == _quest_aliases(game, quest) and ours[0] == Q.SPEAKER_ALIAS, (dlc.name, quest)
    assert _quest_aliases(BROKEN_STEEL, '00014E9E') == [*range(10), Q.LISTENER_ALIAS]
    say = _build_say(BROKEN_STEEL)
    silent = [q['FormID'] for q in X.own_records(BROKEN_STEEL, 'QUST')
              if q['FormID'].startswith('01') and q['FormID'] not in say.infos]
    assert silent and not any(say.spoken(q) for q in silent)
