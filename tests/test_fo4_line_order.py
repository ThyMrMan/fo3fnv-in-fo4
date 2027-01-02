"""The order of a topic's lines and the place a plugin's new lines take in a master's topic.

See: docs/fork/fo4_pipeline.md#line-order
"""

import struct
from types import SimpleNamespace

from fo4_import.base.quest_tree import record_id
from fo4_import.spike import line_order as L
from fo4_import.spike import records as R
from fo4_import.spike.speech_checks import FAILED
from record_convert.base.plugin_reader import subrecords


def flat_order(**priorities) -> L.LineOrder:
    """A LineOrder without an export: quests of `priorities`, lines in the order given, no master's topic."""
    order = L.LineOrder(SimpleNamespace(built=[]), 'X')
    order._priorities, order._places = priorities, {}
    order.topic_rank = lambda dial: (-L.USUAL, dial)
    return order


def _info(fid: int) -> bytes:
    """A packed INFO `fid` saying x."""
    return R.pack_info(fid, 0, ('x',))


def _previous(info: bytes) -> 'int | None':
    """The line packed INFO `info` names before it; None: no PNAM."""
    found = dict(subrecords(info[24:])).get(b'PNAM')
    return struct.unpack('<I', found)[0] if found else None


def test_a_line_loads_after_the_one_it_names():
    """No link: last, or where it is already; 0 or a line not there: first."""
    order = []
    for item, previous in ((1, None), (2, None), (3, 1), (4, 0), (5, 9), (2, None), (1, 2)):
        L.place(order, item, previous)
    assert order == [5, 4, 3, 2, 1]


def test_new_lines_are_placed_among_a_masters():
    """Each goes before the first line ranking after it, two of one place in their order; the master's last ([Leave],
    without a rank) stays last, and an INFO the topic has is not moved."""
    made = [((5,), _info(0xA1)), ((20,), _info(0xA2)), ((20,), _info(0xA3)), ((40,), _info(0xA4)), ((30,), _info(4))]
    out = L.joined([1, 2, 3, 4, 9], {1: (10,), 3: (20,), 4: (30,)}, made)
    assert [_previous(info) for info in out] == [0, 3, 0xA2, 4, None]
    assert [record_id(info) for info in out] == [0xA1, 0xA2, 0xA3, 0xA4, 4]
    edited = L.joined([1, 2], {}, [((10,), _info(1)), ((15,), _info(0xA1)), ((20,), _info(2))])
    assert [_previous(info) for info in edited] == [None, 1, None]


def test_a_placed_line_names_the_one_before_it_ahead_of_its_response():
    """PNAM sits in front of TRDA, where Fallout 4's own DLC have it; nothing else changes."""
    info, = L.joined([1], {1: (1,)}, [((2,), _info(0xA1))])
    subs, plain = list(subrecords(info[24:])), list(subrecords(_info(0xA1)[24:]))
    tags = [tag for tag, _ in subs]
    assert tags[tags.index(b'PNAM') + 1] == b'TRDA' and [s for s in subs if s[0] != b'PNAM'] == plain


def test_a_topic_no_master_built_takes_its_lines_by_rank():
    """Nothing to join: every INFO made, those that did not convert left out."""
    infos = [((3,), _info(3)), ((2,), b''), ((1,), _info(1))]
    assert flat_order().joined(7, infos, ()) == [infos[2][1], infos[0][1]]


def test_rank_follows_quest_priority_then_the_quests_own_lines():
    """The higher quest first; in one quest its own lines before a shared copy; a failure copy right after its
    challenge."""
    order = flat_order(Q1=10, Q2=50)
    order._places = {'A': 0, 'B': 1, 'C': 0}
    line = lambda fid, quest, **more: {'FormID': fid, 'QSTI.Quest': quest, **more}
    a, b, c = line('A', 'Q1'), line('B', 'Q1'), line('C', 'Q2')
    shared, failed = line('A', 'Q1', **{L.SHARED: 'T'}), line('B', 'Q1', **{FAILED: a})
    assert sorted([shared, b, failed, a, c], key=order.rank) == [c, a, failed, b, shared]


def test_a_plugins_lines_and_topics_take_their_places(monkeypatch):
    """A DLC's line naming one of the game's goes after it, one naming none goes last; topics go by their priority, 50
    when none is stated, then file order."""
    line = lambda fid, **more: {'FormID': fid, 'ParentDIAL': 'D1', 'QSTI.Quest': 'Q1', **more}
    monkeypatch.setattr(L, 'export_masters', lambda folder: ['game'])
    monkeypatch.setattr(L, 'master_records', lambda folder, master, sig: [line('A'), line('B')])
    monkeypatch.setattr(L, 'own_records', lambda folder, sig: [line('X', **{L.PREVIOUS: 'A'}), line('Y')])
    monkeypatch.setattr(L, 'topic_priorities', lambda: {0xD1: 80.0})
    order = L.LineOrder(None, 'dlc')
    assert sorted(order._places, key=order._places.get) == ['A', 'X', 'B', 'Y']
    order._topics = {'000000D2': 0, '000000D1': 1, '000000D3': 2}
    assert sorted(('000000D3', '000000D2', '000000D1'), key=order.topic_rank) == ['000000D1', '000000D2', '000000D3']
