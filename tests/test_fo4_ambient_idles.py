"""FNV's ambient idle tree on Fallout 4: what of it is built, and its records' shape.

See: docs/fork/fo4_idles.md#trees
"""

import struct
from collections import Counter, defaultdict
from types import SimpleNamespace

from fo4_import.havok.human_clip import HumanClips, sound_events
from fo4_import.spike import conditions as C
from fo4_import.spike import idles as ID
from record_convert.base.plugin_reader import sub_map

ROOT, NO_WEAPON, WEAPON, SMOKE, SCRATCH, ARMORED = 0x10, 0x11, 0x12, 0x13, 0x14, 0x15


def _raw(func: str, value: float = 1.0, op: int = 0) -> str:
    """One FNV condition on the subject, raw hex."""
    return struct.pack('<B3xfIIIII', op, value, C.FNV.index(func), 0, 0, 0, 0).hex()


def _idle(fid: int, edid: str, parent: int, clip: str = '', previous: int = 0, *conds: str) -> dict:
    """An FNV IDLE record: a group node without `clip`."""
    return {'FormID': f'{fid:08X}', 'EditorID': edid, 'ANAM.Parent': f'{parent:08X}', 'ANAM.Previous': f'{previous:08X}',
            'Model.MODL': clip or 'Characters\\_Male\\IdleAnims', 'ConditionCount': str(len(conds)),
            **{f'Condition[{i}].Raw': c for i, c in enumerate(conds)}}


def _tree() -> 'ID.Idles':
    """GeneralIdles: a weapon-out group, a no-weapon group (smoking, scratching), an armor-rated leaf."""
    recs = [_idle(ROOT, 'GeneralIdles', 0, '', 0, _raw('IsSneaking', 0.0)),
            _idle(WEAPON, 'NPCWeaponIdles', ROOT, '', 0, _raw('IsWeaponOut')),
            _idle(NO_WEAPON, 'NPCNonWeaponIdles', ROOT, '', WEAPON, _raw('IsWeaponOut', 0.0)),
            _idle(SMOKE, 'NPCSmokingIdle', NO_WEAPON, 'Characters\\_Male\\IdleAnims\\Smoking.kf'),
            _idle(ARMORED, 'Relaxed', NO_WEAPON, 'Characters\\_Male\\IdleAnims\\Relaxed.kf', SMOKE,
                  _raw('GetArmorRating', 10.0, 0xA0)),
            _idle(SCRATCH, 'ScratchingSelf', NO_WEAPON, 'Characters\\_Male\\IdleAnims\\Scratch.kf', ARMORED,
                  _raw('GetRandomPercent', 84.0, 0x80))]
    idles = ID.Idles.__new__(ID.Idles)
    idles.builder = SimpleNamespace(fnv_id=lambda fnv: 0x0B000000 | fnv, counts=Counter(), script_vars={},
                                    ids=SimpleNamespace(is_own=lambda fnv: True))
    idles.records = {int(r['FormID'], 16): r for r in recs}
    idles.names = {r['EditorID'].lower(): fid for fid, r in idles.records.items()}
    idles.used, idles.counted, idles.form_map, idles.tree, idles.groups = {}, set(), {}, {}, set()
    idles.bridged, idles.scripted, idles.clips = set(), set(), SimpleNamespace(heard=lambda *_: [])
    idles.builder.sounds = idles.builder.creatures = SimpleNamespace(sounds=SimpleNamespace(named=None))
    idles.checked = {SMOKE: '', ARMORED: '', SCRATCH: ''}
    idles.kids = defaultdict(list)
    for fid, rec in idles.records.items():
        idles.kids[int(rec['ANAM.Parent'], 16)].append(fid)
    idles._ambient_tree()
    return idles


def test_the_tree_keeps_what_converts_and_leaves_out_the_drawn_weapon_branch():
    """Root, no-weapon group, smoke, scratch built; weapon group, armor test out."""
    idles = _tree()
    assert set(idles.used) == {ROOT, NO_WEAPON, SMOKE, SCRATCH} and idles.groups == {ROOT, NO_WEAPON}
    assert idles.builder.counts['ambient idle left out (conditions)'] == 2


def test_the_root_hangs_under_action_idle_and_a_left_out_previous_is_skipped():
    """Root under ActionIdle; scratching's previous skips the left-out leaf to smoking; the group follows nothing."""
    idles = _tree()
    assert idles._links(ROOT) == (ID.ACTION_IDLE, 0)
    assert idles._links(SCRATCH) == (0x0B000000 | NO_WEAPON, 0x0B000000 | SMOKE)
    assert idles._links(NO_WEAPON) == (0x0B000000 | ROOT, 0)


def test_a_looping_sound_one_idle_leaves_is_ended_by_the_others_that_stop_sounds():
    """The smoker's hum runs on; the scratcher ends its own buzz; a sound that does not loop is no matter."""
    idles, keys = _tree(), {'Smoking': [(0, 'Sound: Hum'), (1, 'Sound: Cough')],
                            'Scratch': [(0, 'Sound: Buzz'), (1, 'Enum: StopSounds')]}
    clips, named = object.__new__(HumanClips), lambda edid: f'SoundPlay.FNV_{edid}'
    clips.heard = lambda kf, sound, running=(): sound_events(keys[kf.split('\\')[-1][:-3]], sound, running)
    idles.clips, idles.builder.sounds = clips, SimpleNamespace(loops=lambda edid: edid in ('Hum', 'Buzz'))
    idles.builder.creatures = SimpleNamespace(sounds=SimpleNamespace(named=named))
    assert idles._left_running() == ('SoundPlay.FNV_Hum',)
    assert clips.heard('Scratch.kf', named, idles._left_running()) == [
        (0.0, 'SoundPlay.FNV_Buzz'), (1.0, 'SoundStop.FNV_Hum'), (1.0, 'SoundStop.FNV_Buzz')]


def test_a_group_node_is_graph_and_conditions_only_as_vanillas_are():
    """No event, no clip, not loose; a leaf keeps its play-once event and clip."""
    idles = _tree()
    group = sub_map(ID.pack_idle(1, idles.records[NO_WEAPON], idles.tree[NO_WEAPON],
                                 (ID.ROOT_GRAPH, '', ID.HUMAN_EVENTS), idles._links(NO_WEAPON))[24:])
    leaf = sub_map(ID.pack_idle(2, idles.records[SMOKE], b'', (ID.ROOT_GRAPH, 'X.hkx', ID.HUMAN_EVENTS),
                                idles._links(SMOKE))[24:])
    assert b'ENAM' not in group and b'GNAM' not in group and group[b'DATA'][2] == 0 and b'CTDA' in group
    assert leaf[b'ENAM'].rstrip(b'\0') == ID.HUMAN_EVENTS[0].encode() and leaf[b'GNAM'].rstrip(b'\0') == b'X.hkx'


def test_a_sitter_never_takes_the_root_or_a_loose_standing_idle():
    """GetSitting == 0 comes first on the root and on a loose standing idle (a line's), not on a leaf below a
    group, which the root already gates."""
    idles, written = _tree(), {}
    loose = 0x16
    idles.records[loose] = _idle(loose, 'LooseWave', 0, 'Characters\\_Male\\IdleAnims\\Wave.kf')
    idles.used[loose] = 0x0B000000 | loose
    idles.builder.writer = SimpleNamespace(add_record=lambda sig, raw: written.update(
        {struct.unpack_from('<I', raw, 12)[0] & 0xFFFFFF: raw}))
    idles._played = lambda fnv, rec, group, data_dir: (ID.ROOT_GRAPH, '' if group else 'X.hkx', ID.HUMAN_EVENTS)
    idles.write(None)
    first = {fnv: raw[raw.find(b'CTDA'):][:len(ID.STANDING)] for fnv, raw in written.items()}
    assert first[ROOT] == first[loose] == ID.STANDING
    assert ID.STANDING not in written[SMOKE] and ID.STANDING not in written[SCRATCH]


def test_a_script_plays_an_idle_whatever_its_conditions():
    """FNV's PlayIdle tests none, FO4's all: scratching (84%) named by a script is a loose copy only a sitter fails;
    smoking, without conditions, is the idle itself, and the ambient tree keeps its own.
    See: docs/fork/fo4_idles.md#script-conditions
    """
    idles, written = _tree(), {}
    idles.builder.writer = SimpleNamespace(add_record=lambda sig, raw: written.update({struct.unpack_from('<I', raw, 12)[0]: raw}),
                                           derive_formid=lambda site, key: (0x0C000000 if site == ID.SCRIPT_SITE else 0) | key)
    assert idles.named('NPCSmokingIdle') == 0x0B000000 | SMOKE and idles.named('ScratchingSelf') == 0x0C000000 | SCRATCH
    idles._played = lambda fnv, rec, group, data_dir: (ID.ROOT_GRAPH, '' if group else 'X.hkx', ID.HUMAN_EVENTS)
    idles.write(None)
    own, copy = (sub_map(written[plugin | SCRATCH][24:]) for plugin in (0x0B000000, 0x0C000000))
    assert (own[b'EDID'], copy[b'EDID']) == (b'ScratchingSelf\0', b'ScratchingSelfScripted\0')
    assert own[b'GNAM'] == copy[b'GNAM'] and copy[b'DATA'][2] == ID.LOOSE and own[b'DATA'][2] == 0
    assert written[0x0C000000 | SCRATCH].count(b'CTDA') == 1 and ID.STANDING in written[0x0C000000 | SCRATCH]



def test_a_random_gated_group_spaces_its_leaves_by_fnvs_mean_gap():
    """A 1% group over two kept leaves: each waits 100 s x 2, unless FNV's own delay is longer."""
    idles = _tree()
    idles.records[NO_WEAPON] = _idle(NO_WEAPON, 'NPCNonWeaponIdles', ROOT, '', WEAPON, _raw('IsWeaponOut', 0.0),
                                     _raw('GetRandomPercent', 1.0, 0x80))
    idles.records[SMOKE]['DATA.ReplayDelay'] = '900'
    idles._ambient_tree()
    assert idles.delays == {SCRATCH: 200, SMOKE: 900}
    assert ID.random_chance(idles.records[SCRATCH]) == 0.84


def test_a_plugin_not_owning_the_root_builds_no_tree():
    """A DLC build (its export holds its master's idles) leaves the tree out."""
    idles = _tree()
    idles.builder.ids.is_own = lambda fnv: False
    assert idles.ambient_records() == []
