"""What a line keeps once said, and its Random flags, on every FO4 copy of it (SayTopics.converted).

See: docs/fork/fo4_pipeline.md#say-once-a-day
See: docs/fork/fo4_pipeline.md#random-lines
"""

import struct
from types import SimpleNamespace

import pytest

from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike import say_daily as SD
from fo4_import.spike.expressions import OWN_FACE, resting_face
from fo4_import.spike.say_once import SCRIPT as SAY_ONCE_SCRIPT, SayOnce
from fo4_import.spike.say_topics import MANAGED, PART, PARTS, SayTopics
from fo4_import.spike.speech_checks import FAILED
from record_convert.base.plugin_reader import subrecords

#: The FNV line said, and another.
LINE, OTHER = '00000A01', '00000A02'
WRITER = SimpleNamespace(derive_formid=lambda site, key: 0x0A000000 | int(key, 16), own_index=0x0A)


def _said(monkeypatch, rec: dict, marked: bool = True):
    """FNV line `rec` converted by a SayTopics with no idles, scripts or thresholds."""
    say = SayTopics.__new__(SayTopics)
    say.builder = SimpleNamespace(scripts=None, idles=SimpleNamespace(
        line=lambda line: (), holds=lambda line: False, gestures=lambda line: False, switch=lambda line, topic: (0, 0)),
                                  creatures=SimpleNamespace(talking=SimpleNamespace(line=lambda line: [])))
    say.script_vars, say.by_topic, say.export_dir, say.once, say.daily = {}, {}, 'X', SayOnce(), SD.SayDaily(WRITER)
    say.dials = {}
    monkeypatch.setattr('fo4_import.spike.say_topics.line_sounds', lambda builder, dials, rec: ())
    monkeypatch.setattr('fo4_import.spike.speech_checks.outcomes', lambda export_dir: ('[FAILED]', '[SUCCESS]'))
    return say.converted({'FormID': LINE, 'ParentDIAL': 'D', 'ResponseCount': '1', 'Response[0].ResponseText': 'Hi.',
                          'DATA.Flags': '0', **rec}, {}, marked)


def _tests(blob: bytes) -> list:
    """(op, value as FormID, function, param 1, run on) per CTDA."""
    return [struct.unpack_from('<B3xIH2xI4xI', blob, at + 6) for at in range(0, len(blob), 38)]


@pytest.mark.parametrize('flags, kept', [(0x02, 0x02), (0x22, 0x22), (0x2A, 0x22), (0x81, 0), (0x06, 0x06)])
def test_a_line_keeps_fnvs_random_flags(monkeypatch, flags, kept):
    """Random and Random End go along; Goodbye and Speech Challenge do not."""
    assert _said(monkeypatch, {'DATA.Flags': str(flags)}).flags == kept


def test_a_line_shows_the_face_of_each_response(monkeypatch):
    """By the emotion's name; a neutral or weak one leaves the speaker's own face."""
    said = _said(monkeypatch, {
        'ResponseCount': '4', **{f'Response[{i}].ResponseText': 'Hi.' for i in range(4)},
        'Response[0].EmotionType': '1', 'Response[0].EmotionValue': '50', 'Response[1].EmotionValue': '50',
        'Response[2].EmotionType': '5', 'Response[2].EmotionValue': '24',
        'Response[3].EmotionType': '7', 'Response[3].EmotionValue': '100'})
    assert said.faces == (0xFA84A, OWN_FACE, OWN_FACE, 0x100286)
    info = R.pack_info(1, 0, said.lines, faces=said.faces[:3])[24:]
    assert [struct.unpack_from('<IB', data) for tag, data in subrecords(info) if tag == b'TRDA'] == [
        (0xFA84A, 1), (OWN_FACE, 2), (OWN_FACE, 3), (OWN_FACE, 4)]


@pytest.mark.parametrize('mood, face', [(0, []), (1, [0xFA84B]), (5, [0xC866F]), (7, [0xFA848]), (255, [])])
def test_a_persons_mood_is_their_resting_face(mood, face):
    """FO4's face keyword of the mood, none when neutral."""
    assert resting_face({'AIDT.Mood': str(mood)}) == face


def test_only_a_split_lines_first_part_is_picked(monkeypatch):
    """The later parts play after it: no Random, Say Once or rest."""
    said = _said(monkeypatch, {'DATA.Flags': '6', 'DATA.Flags2': '1', PART: 2, PARTS: 2})
    assert (said.flags, said.tail, said.scripts) == (0, b'', ())


def test_a_line_said_once_a_day_rests_for_its_speaker(monkeypatch):
    """The speaker's value of the line is at most GameDaysPassed, and the line's script sets it as it begins, on every
    copy alike; Fallout 4's Reset Hours, one clock for everyone, stays 0."""
    said = _said(monkeypatch, {'DATA.Flags2': '1'})
    rest = 0x0A000A01
    assert _tests(said.tail) == [(0xA0 | C.USE_GLOBAL, SD.GAME_DAYS, C.FO4.index('GetValue'), rest, R.RUN_SUBJECT)]
    assert said.scripts == ((SD.SCRIPT, {'Until': rest, 'GameDaysPassed': SD.GAME_DAYS}, {}),) and said.flags == 0
    assert SD.SCRIPT in MANAGED


@pytest.mark.parametrize('rec', [{'DATA.Flags2': '0'}, {'DATA.Flags2': '1', 'DATA.DialogType': '7'}])
def test_a_plain_or_radio_line_does_not_rest(monkeypatch, rec):
    """A radio program always needs a next line."""
    said = _said(monkeypatch, rec)
    assert said.tail == b'' and said.scripts == ()


def test_a_failing_answer_keeps_its_challenge_said_too(monkeypatch):
    """One script entry per kind of mark holds both lines' (two of one name would lose one), and both are tested."""
    challenge = {'FormID': OTHER, 'DATA.Flags': str(0x84), 'DATA.Flags2': '1'}
    said = _said(monkeypatch, {'DATA.Flags': '4', FAILED: challenge})
    names = [name for name, _, _ in said.scripts]
    assert names == [SAY_ONCE_SCRIPT, SD.SCRIPT] and said.lines == ('[FAILED] Hi.',)
    assert set(said.scripts[0][1]) == {'Marks', 'AlsoMarks'} and set(said.scripts[0][2]) == {'Stage', 'AlsoStage'}
    assert said.scripts[1][1]['Until'] == 0x0A000A02
    done = C.FO4.index('GetStageDone')
    assert [func for _, _, func, _, _ in _tests(said.tail)] == [done, done, C.FO4.index('GetValue')]


def test_the_rests_are_actor_values_in_line_order():
    """Each line's is written once, whatever order the copies came in."""
    daily = SD.SayDaily(WRITER)
    for line in (OTHER, LINE, OTHER.lower()):
        daily.rested(line)
    assert [rec[:4] + rec[12:16] for rec in daily.records()] == [
        b'AVIF' + struct.pack('<I', 0x0A000A01), b'AVIF' + struct.pack('<I', 0x0A000A02)]
