"""Link From: which line a chat or a station may say after the topic just said.

See: docs/reference/fallout_dialogue_start.md#link-from
"""

import struct
from types import SimpleNamespace

from fo4_import.spike import radio_program as RP
from fo4_import.spike.conversation import Conversations, Hub
from fo4_import.spike.quest import LISTENER_ALIAS, SPEAKER_ALIAS
from fo4_import.spike.say_topics import ANY_TOPIC, OR, follows

#: Topics of a chat: two questions, the goodbye both offer, and a topic with a line for neither.
ASK, TELL, BYE, LOST = '0000A001', '0000A002', '0000A003', '0000A004'


def _line(fid: str, dial: str, links: list = (), offers: list = (), **more) -> dict:
    """An FNV INFO of topic `dial` whose Link From names `links`, offering `offers`."""
    rec = {'FormID': fid, 'ParentDIAL': dial, 'LinkFromCount': str(len(links)), 'ChoiceCount': str(len(offers)), **more}
    rec.update({f'LinkFrom[{i}]': t for i, t in enumerate(links)})
    return {**rec, **{f'Choice[{i}]': t for i, t in enumerate(offers)}}


def _talk(lines: list) -> Conversations:
    """A quest's conversations over a Hub of `lines`."""
    by_topic = {}
    for i, rec in enumerate(lines):
        by_topic.setdefault(rec['ParentDIAL'], []).append((i, rec['FormID']))
    say = SimpleNamespace(infos={})
    return Conversations(say, {'FormID': 'Q1', 'EditorID': 'One'}, 1, {},
                         Hub({r['FormID']: r for r in lines}, by_topic=by_topic))


def test_a_line_follows_the_topics_it_names_or_any_and_one_with_no_data_follows_all():
    """A blank Link From with Choices only opens; without, it follows any."""
    assert follows(_line('L', BYE, [ASK]), ASK) and not follows(_line('L', BYE, [ASK]), TELL)
    assert follows(_line('L', BYE, [TELL, ANY_TOPIC]), ASK) and follows(_line('L', BYE), ASK)
    assert not follows(_line('L', BYE, [], [ASK]), ASK)


def test_a_chat_step_leaves_out_the_lines_that_may_not_follow_what_was_said():
    """Two topics offer one goodbye topic: after the first, the step keeps its own name (and form id) and says that
    topic's lines; after the second it is another step, with the second's. The answering side is the other actor's.
    See: docs/fork/fo4_pipeline.md#chat-follows
    """
    ask, tell = _line('L1', ASK, [], [BYE]), _line('L2', TELL, [], [BYE])
    talk = _talk([ask, tell, _line('B1', BYE, [ASK]), _line('B2', BYE, [TELL]), _line('B3', BYE)])
    first, second = talk._next(ask, SPEAKER_ALIAS), talk._next(tell, SPEAKER_ALIAS)
    assert first == ('chat', LISTENER_ALIAS, ('menu', (BYE,))) and second[:2] == first[:2] and second != first
    assert [r['FormID'] for r in talk._members(first)] == ['B1', 'B3']
    assert [r['FormID'] for r in talk._members(second)] == ['B2', 'B3']
    assert talk._next(ask, SPEAKER_ALIAS) == first and talk._next(tell, SPEAKER_ALIAS) == second
    assert talk._key(first) == f'Q1 {first!r}' and TELL in talk._key(second)
    assert talk._next(ask) == ('menu', (BYE,))


def test_a_chat_ends_after_a_line_nothing_may_follow():
    """Its Choices hold only lines written for another topic."""
    ask = _line('L1', ASK, [], [LOST])
    assert _talk([ask, _line('X1', LOST, [TELL])])._next(ask, SPEAKER_ALIAS) is None


def test_a_station_line_tests_the_topic_said_last():
    """A song intro plays as the program starts (0) or after the news it names, a topic the station lacks left out;
    one naming ANY, or with no data, tests nothing; an opener plays only at the start.
    See: docs/fork/fo4_radio.md#last-topic
    """
    topics = {ASK: [], TELL: [], BYE: []}

    def tests(line: dict) -> list:
        """(or with next, value) of each condition on `line`."""
        blob = RP.after(0x0100, line, topics)
        heads = [i for i in range(len(blob)) if blob[i:i + 6] == b'CTDA\x20\x00']
        assert blob.count(RP.LAST_TOPIC.encode()) == len(heads)
        return [(blob[i + 6] & OR, struct.unpack_from('<f', blob, i + 10)[0]) for i in heads]
    assert tests(_line('L', BYE, [ASK, LOST, TELL])) == [(OR, 0.0), (OR, 0xA001), (0, 0xA002)]
    assert tests(_line('L', BYE, [ASK, ANY_TOPIC])) == tests(_line('L', BYE)) == []
    assert tests(_line('L', BYE, [], [ASK])) == [(0, 0.0)]


def test_a_station_line_tells_its_topic_unless_the_station_starts_over_after_it():
    """The topic is told as an object id, so a DLC's numbering agrees; a line back to RadioHello tells 0."""
    told = []
    program = RP.Program.__new__(RP.Program)
    program.quest, program.topics = 0x0100, {RP.RADIO_HELLO: [], '0100A001': []}
    program._voice, program.next_step = lambda line: (0x0500, 0, None), lambda line: 1
    program.builder = SimpleNamespace(say=SimpleNamespace(
        info=lambda *a, helpers, **k: told.append(helpers[0][2]['SaidTopic'][1])))
    program._line(_line('L1', '0100A001', [], ['0100A001']), {})
    program._line(_line('L2', '0100A001'), {})
    assert told == [0xA001, 0]
