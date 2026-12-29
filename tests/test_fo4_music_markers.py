"""Outdoor audio markers scripts turn on and off: which they are and the quest that plays their music.

See: docs/fork/fo4_pipeline.md#music-switches
"""

from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.spike import music_markers as W

WORLD, CELL = (SimpleNamespace(groups=[SimpleNamespace(type=kind)]) for kind in (1, 6))


def _markers(own_words=(), master_words=(), placed=(), changed=(), held=()) -> W.MusicMarkers:
    """MusicMarkers of a mod (its own FormIDs start 01) whose scripts and masters' scripts have these words, which
    changes its master's references `changed`; its master placed `held`."""
    records = {}
    writer = SimpleNamespace(own_index=1, derive_formid=lambda site, key: f'{site}|{key}',
                             add_record=lambda sig, rec: records.setdefault(sig, rec))
    markers = W.MusicMarkers(SimpleNamespace(
        ids=SimpleNamespace(is_own=lambda fid: fid >> 24 == 1, held=lambda fid: fid), counts=Counter(), writer=writer,
        placing=lambda ref: ref['FormID'][:2] == '01' or int(ref['FormID'], 16) in changed, in_masters=set(held),
        ref_ids={f'{fid:08X}': fid | 0x100000 for fid in placed}))
    markers.words = (frozenset(master_words), frozenset(own_words))
    return markers


def _rec(fid: int, flags: int = 0x400):
    """An audio marker's record header."""
    return SimpleNamespace(form_id=fid, flags=flags)


@pytest.mark.parametrize('fid, flags, subs, stack, taken', [
    (0x01000010, 0x400, {b'EDID': b'TownMusic\0'}, WORLD, True),
    (0x01000010, 0x400, {b'EDID': b'Unused\0'}, WORLD, False),
    (0x01000010, 0x400, {}, WORLD, False),
    (0x01000010, 0xC00, {}, WORLD, True),
    (0x01000010, 0x400, {b'XESP': bytes(8)}, WORLD, True),
    (0x01000010, 0xC00, {}, CELL, False),
    (0x00000010, 0x400, {b'EDID': b'TownMusic\0'}, WORLD, False),
])
def test_a_switched_marker_is_named_disabled_or_parented_outdoors(fid, flags, subs, stack, taken):
    """A master's marker this mod only names stays the region its master built."""
    markers = _markers(own_words=('townmusic',))
    assert markers.takes(_rec(fid, flags), subs, stack) is taken
    assert markers.holds({'FormID': f'{fid:08X}'}) is taken


def test_the_quest_carries_each_markers_circles_and_music():
    """Own markers only, with a last First past the end; one that is not placed is counted."""
    markers = _markers(placed=(0x01000010, 0x01000030))
    music = SimpleNamespace(copy_of=lambda kind, site, key, priority: kind + priority)
    for fid in (0x01000010, 0x01000020, 0x01000030, 0x00000040):
        markers.refs[fid] = fid >> 24 == 1
        assert not markers.add(music, 7, fid, [('a', (1.0, 2.0, 500.0), 1000), ('b', (1.0, 2.0, 250.0), 2000)])
    assert markers.properties() == {
        'Markers': ('objects', [0x01100010, 0x01100030]), 'Worlds': ('objects', [7, 7]), 'X': ('floats', [1.0, 1.0]),
        'Y': ('floats', [2.0, 2.0]), 'First': ('ints', [0, 2, 4]), 'Reach': ('floats', [500.0, 250.0] * 2),
        'Music': ('objects', [1075, 2075] * 2)}
    assert markers.builder.counts['music marker left out (not placed, or arrays full)'] == 1


@pytest.mark.parametrize('held, plays', [((), True), ((0x40,), False)])
def test_a_masters_marker_the_mod_gives_a_parent_becomes_switched(held, plays):
    """The mod's quest plays it and its master's region goes, unless the master placed it as switched itself."""
    markers = _markers(changed=(0x40,), held=held)
    assert markers.takes(_rec(0x40), {b'XESP': bytes(8)}, WORLD)
    music = SimpleNamespace(copy_of=lambda kind, site, key, priority: kind)
    assert markers.add(music, 7, 0x40, [('a', (1.0, 2.0, 500.0), 1000)]) is plays and len(markers.rows) == plays


def test_no_switched_marker_writes_no_quest():
    """A plugin without one gets no record and no script."""
    markers = _markers()
    markers.write()
    assert markers.properties() == {} and not markers.builder.counts
