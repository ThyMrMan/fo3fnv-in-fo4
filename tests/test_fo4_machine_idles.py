"""A talking machine's idles as sequences of its look, its tree's rows and the calls that name one
(fo4_import.spike.machine_idles, fo4_import.nif.clip_motion, script_convert.machine_calls).

See: docs/fork/fo4_creature_audit.md#talking-machine-idles
"""

import struct
from pathlib import Path
from types import SimpleNamespace

import pytest
from pyffi.formats.nif import NifFormat

from fo4_import.nif import clip_motion as M
from fo4_import.nif.file import read, write
from fo4_import.spike import conditions as C
from fo4_import.spike import machine_idles as MI
from fo4_import.spike.talking_machines import idle_rig, speaker_assets
from fo4_import.spike.voice import OGG_RATE_AT, ogg_seconds
from script_convert import machine_calls as MC
from script_convert.package_events import package_hooks
from tests.test_fo4_nif import _node, _quad_nif

#: FNV's Mr. House screen meshes and clips.
EXPORT, SCREENS = Path('export/FalloutNV.esm'), 'creatures\\nvpenthouemaincomputer'
#: FNV IDLE loop counts: forever.
FOREVER = {'DATA.LoopMin': '255', 'DATA.LoopMax': '255'}


def _test(name: str, value: float, p1: int = 0) -> str:
    """The raw FNV condition `name`(p1) == value."""
    return struct.pack('<B3xfIIIII', 0, value, C.FNV.index(name), p1, 0, 0, 0).hex()


def _clip(name: str, cycle: int, stop: float, keys: list = ()) -> M.Clip:
    """A clip of `stop` seconds with text `keys`."""
    return M.Clip(name, None, (0.0, stop), cycle, list(keys))


@pytest.mark.parametrize('rec, cycle, played', [
    ({}, M.CLAMP, [('turn', 4.0)]),
    ({'DATA.LoopMin': '3', 'DATA.LoopMax': '3', 'DATA.AnimGroupSection': '7'}, M.LOOP, [('turn', 12.0)]),
    ({}, M.LOOP, [('turn', 0.0)]),
    (FOREVER, M.LOOP, [('turn', 0.0)])])
def test_an_idle_plays_its_clip_once_a_count_of_times_or_until_another(monkeypatch, rec, cycle, played):
    """A loop of the Idle group, or forever, has no length (0 seconds)."""
    monkeypatch.setattr(MI, '_clip', lambda kf: _clip('turn', cycle, 4.0))
    assert [tuple(p) for p in MI.plays(rec, Path('turn.kf'))] == played


def test_a_clip_held_forever_plays_up_to_its_loop_then_repeats_that(monkeypatch):
    """FNV holds a clip that does not loop by its StartLoop to EndLoop section: a second sequence repeats it."""
    keys = [(0.0, 'start'), (3.0, 'StartLoop'), (13.0, 'EndLoop'), (15.0, 'end')]
    monkeypatch.setattr(MI, '_clip', lambda kf: _clip('unplug', M.CLAMP, 15.0, keys))
    first, held = MI.plays(FOREVER, Path('unplug.kf'))
    assert (first, held) == (MI.Play('unplug', 13.0), MI.Play('unplug_loop', 0.0))
    assert M.repeating(_clip('unplug', M.CLAMP, 15.0, keys), held.clip)[2:4] == ((3.0, 13.0), M.LOOP)


@pytest.fixture
def tree(monkeypatch):
    """A machine's idles: a group (talking) of two, then `off` that needs one of them last, then `rest`; and a loose
    idle no tree reaches."""
    def idle(edid, parent='0', previous='0', tests=(), section='0', model=True) -> dict:
        """One IDLE record."""
        return {'EditorID': edid, 'ANAM.Parent': parent, 'ANAM.Previous': previous, 'DATA.AnimGroupSection': section,
                'Model.MODL': 'm\\' + (edid + '.kf' if model else ''),
                **{f'Condition[{i}].Raw': raw for i, raw in enumerate(tests)}}
    idles = {0x14: idle('rest', previous='13'), 0x10: idle('talk', tests=[_test('GetCurrentAIProcedure', 4)], model=False),
             0x12: idle('nod', '10', '11'), 0x11: idle('shake', '10', tests=[_test('GetRandomPercent', 9)]),
             0x13: idle('off', previous='10', tests=[_test('IsLastIdlePlayed', 1, 0x12)]),
             0x15: idle('loose', section='64')}
    monkeypatch.setattr(MI, 'folder_idles', lambda export_dir, folder: idles)
    monkeypatch.setattr(MI, '_clip_file', lambda export_dir, rec: Path(rec['Model.MODL']) if rec['Model.MODL'] != 'm\\' else None)
    monkeypatch.setattr(MI, '_clip', lambda kf: _clip(kf.stem, M.LOOP if kf.stem == 'rest' else M.CLAMP, 2.0))
    return idles


def test_a_tree_gives_its_rows_in_the_engines_order(tree):
    """Each leaf after its ANAM.Previous, with its parents' conditions; the dialogue procedure is speaking, a test of
    the last idle its rows' bits; the loose idle has no row."""
    rows = MI.rests(None, 'm')
    assert [row.play.clip for row in rows] == ['shake', 'nod', 'off', 'rest']
    assert [[(c['func'], c['value']) for c in map(C.parse, row.tests)] for row in rows] == [
        [('IsTalking', 1), ('GetRandomPercent', 9)], [('IsTalking', 1)], [], []]
    assert [(row.after, row.talking) for row in rows] == [(0, True), (0, True), (0b10, False), (0, False)]


def test_a_row_the_engine_never_reaches_is_left_out(tree):
    """`late` is after a row without conditions; `off` needs an idle outside the tree to have played last."""
    tree[0x16] = {**tree[0x14], 'EditorID': 'late', 'Model.MODL': 'm\\late.kf', 'ANAM.Previous': '14'}
    tree[0x13] = {**tree[0x13], 'Condition[0].Raw': _test('IsLastIdlePlayed', 1, 0x99)}
    rows = MI.rests(None, 'm')
    assert [row.play.clip for row in rows] == ['shake', 'nod', 'rest']


def test_a_lines_idles_play_as_their_responses_begin(monkeypatch):
    """A later response's idle starts once the ones before it are spoken; another actor's idle is not the machine's."""
    monkeypatch.setattr(MI, 'machine_idles', lambda export_dir: {0x11: {'EditorID': 'nod'}})
    monkeypatch.setattr(MI, 'machine_play', lambda export_dir, rec: MI.Play(rec['EditorID'], 2.0))
    monkeypatch.setattr(MI, 'spoken_seconds', lambda export_dir, info, numbers: 5.0 * len(numbers))
    key = MI.LINE_IDLE_KEYS[0]
    rec = {'FormID': '00000A01', 'ResponseCount': '3', f'Response[0].{key}': '00000011', f'Response[1].{key}': '00000022',
           f'Response[2].{key}': '00000011'}
    assert MI.line_plays(None, rec) == [(0.0, ('nod', 2.0)), (10.0, ('nod', 2.0))]


def test_an_ogg_lasts_its_last_pages_samples():
    """The last page's sample count over the rate in the first header."""
    header = b'OggS' + bytes(OGG_RATE_AT - 4) + struct.pack('<I', 44100)
    assert ogg_seconds(header + b'OggS\0\0' + struct.pack('<q', 88200) + bytes(12)) == 2.0


def test_a_script_plays_a_machines_idle_on_its_look(monkeypatch):
    """PlayIdle becomes MachineIdle on the same actor; another idle's stays."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    monkeypatch.setattr(MI, 'idle_named', lambda export_dir, edid: MI.Play('wakeup', 19.4) if edid == 'Open' else None)
    ctx = SimpleNamespace(xref=SimpleNamespace(export_dir='x'), _resolve_objref_ref=lambda ref, extends: ref)
    call = lambda idle: SimpleNamespace(source=lambda i, default: idle, ref='HouseREF', extends='Actor')
    assert MC.play_call(ctx, call('Open')) == 'TES4Polyfill.MachineIdle(HouseREF, "wakeup", 19.4000)'
    assert MC.play_call(ctx, call('Wave')) is None


def test_a_package_plays_a_machines_idle_as_it_begins(monkeypatch):
    """One whose idle list opens with a machine's idle gets an OnBegin that plays it; another package none."""
    monkeypatch.setattr(MI, 'machine_idles', lambda export_dir: {0x11: {'EditorID': 'Open'}})
    monkeypatch.setattr(MI, 'machine_play', lambda export_dir, rec: MI.Play('open', 14.0))
    packs = [{'FormID': '00000B01', 'IDLA.Idle[0]': '00000011'}, {'FormID': '00000B02', 'IDLA.Idle[0]': '00000022'}]
    opens, plain = MC.with_machine_idle(packs, 'x')
    assert MC.begin_idle(opens, 'OnBegin') == ['  TES4Polyfill.MachineIdle(akActor, "open", 14.0000)']
    assert MC.begin_idle(opens, 'OnEnd') == [] and plain is packs[1] and MC.begin_idle(plain, 'OnBegin') == []
    assert package_hooks([], [opens, plain]) == {'00000B01': {'OnBegin': []}}


def _sequence(name: str, node: str, seconds: float):
    """An FNV sequence moving node `node` by keys at 0 and `seconds`."""
    seq, interp = NifFormat.NiControllerSequence(), NifFormat.NiTransformInterpolator()
    seq.name, seq.stop_time, seq.frequency, seq.num_controlled_blocks = name.encode(), seconds, 1.0, 1
    seq.controlled_blocks.update_size()
    interp.data = NifFormat.NiTransformData()
    moved = interp.data.translations
    moved.num_keys, moved.interpolation = 2, 1
    moved.keys.update_size()
    moved.keys[1].time, moved.keys[1].value.x = seconds, 3.0
    block = seq.controlled_blocks[0]
    block.node_name, block.controller_type, block.interpolator = node.encode(), b'NiTransformController', interp
    return seq


def test_a_parts_clips_become_named_sequences_under_one_manager():
    """A sequence per clip that moves one of the part's nodes, the resting one under the rest; its sounds become the
    engine's Sound: keys, those out of the span left out; a clip of other nodes gets none."""
    nif = _quad_nif()
    nif.blocks.append(('NiNode', _node(nif, 'Bone')))
    nif.blocks[0][1]['children'].append(len(nif.blocks) - 1)
    clips = [M.Clip(name, _sequence(name, node, 2.0), (0.0, 2.0), cycle, [(1.0, 'Sound: Hum'), (2.5, 'Sound: Late')])
             for name, node, cycle in ((M.IDLE, 'Bone', M.LOOP), ('nod', 'Bone', M.CLAMP), ('blink', 'Eye', M.CLAMP))]
    assert M.play(nif, NifFormat.NiNode(), clips, None, lambda text: ['FNV_' + text[7:]]) == (M.IDLE, 'nod')
    nif = read(write(nif))
    seqs = [b for kind, b in nif.blocks if kind == 'NiControllerSequence']
    assert [(nif.strings[b['name']], b['cycle'], b['blocks'][0]['priority']) for b in seqs] == [
        (M.IDLE, M.LOOP, M.RESTING), ('nod', M.CLAMP, M.PLAYED)]
    assert [(t, nif.strings[s]) for t, s in nif.blocks[seqs[1]['text_keys']][1]['keys']] == [
        (0.0, 'start'), (1.0, 'Sound: FNV_Hum'), (2.0, 'end')]
    manager = nif.blocks[nif.blocks[0][1]['controller']]
    assert manager[0] == 'NiControllerManager' and len(manager[1]['sequences']) == 2
    moved = nif.blocks[nif.blocks[seqs[1]['blocks'][0]['interpolator']][1]['data']][1]['translations']['keys']
    assert [k[:2] for k in moved] == [(0.0, 0.0), (2.0, 3.0)]


@pytest.mark.skipif(not EXPORT.exists(), reason='needs the FalloutNV.esm export')
def test_mr_houses_screen_shows_each_picture_by_its_own_clip(tmp_path):
    """The resting clip shows the "Connection Lost" picture alone; House's and Yes Man's clips show theirs."""
    rel, _ = speaker_assets(EXPORT, (f'{SCREENS}\\nvdefaultscreen.nif', None), idle_rig(EXPORT, SCREENS), tmp_path)
    nif, shown = read((tmp_path / 'Meshes' / rel).read_bytes()), {}
    pictures = {nif.strings[b['name']]: nif.blocks[b['shader']][1]['source_texture'].rpartition('screen')[2]
                for kind, b in nif.blocks if kind == 'BSTriShape' and nif.blocks[b['shader']][0] == 'BSEffectShaderProperty'}
    faded = [(seq, track) for kind, seq in nif.blocks if kind == 'NiControllerSequence' for track in seq['blocks']
             if track['controller_id'] >= 0 and nif.strings[track['controller_id']] == '5']
    for seq, track in faded:
        _, interp = nif.blocks[track['interpolator']]
        keys = nif.blocks[interp['data']][1]['keys']['keys'] if interp['data'] >= 0 else [(0, interp['value'])]
        if max(key[1] for key in keys) > 0.5:
            shown.setdefault(nif.strings[seq['name']], set()).add(pictures[nif.strings[track['node']]])
    assert shown[M.IDLE] == {'lost.dds'} == shown['dynamicidle_connectionlost']
    assert shown['dynamicidle_mrhouse'] == {'house.dds'} and 'yesman.dds' in shown['dynamicidle_yesman']
