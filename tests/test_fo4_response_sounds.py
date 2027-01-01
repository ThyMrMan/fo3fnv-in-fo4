"""The sounds dialogue responses name in place of a recording (spike.response_sounds).

See: docs/fork/fo4_pipeline.md#response-sounds
"""
import struct
from types import SimpleNamespace

from fo4_import.spike import records as R
from fo4_import.spike import response_sounds as RS
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

BARK, MUSIC = 0x71, 0x72
BUILDER = SimpleNamespace(sounds=SimpleNamespace(descriptor=lambda fnv: fnv and 0x2000 | fnv))


def _response(number: int, sound: int, size: int = 24) -> bytes:
    """One TRDT of `size` bytes."""
    return pack_subrecord('TRDT', struct.pack('<IiIIII', 0, 50, 0, number, sound, 1)[:size])


def _source(monkeypatch) -> None:
    """A barked line, a spoken one, one of the old short form and a song."""
    lines = {0x10: _response(1, 0) + _response(2, BARK), 0x11: _response(1, 0), 0x12: _response(1, BARK, 16),
             0x13: _response(1, MUSIC)}
    walked = [(SimpleNamespace(sig=b'INFO', form_id=fid, body=body), None) for fid, body in lines.items()]
    monkeypatch.setattr(RS, 'source_walk', lambda *sigs, bodies, skip: walked)
    RS.response_sounds.cache_clear()


def test_a_line_plays_the_sounds_its_responses_name(monkeypatch):
    """By the response's own number, so a split line's later part finds its; a radio's songs stay with its playlist."""
    _source(monkeypatch)
    dials = {'000000AA': {'DATA.Type': '0'}, '000000BB': {'DATA.Type': RS.RADIO_TOPIC}}
    line = {'FormID': '00000010', 'ParentDIAL': '000000aa', 'ResponseCount': '2'}
    assert RS.line_sounds(BUILDER, dials, line) == (0, 0x2000 | BARK)
    part = {**line, 'ResponseCount': '1', 'Response[0].ResponseNumber': '2'}
    assert RS.line_sounds(BUILDER, dials, part) == (0x2000 | BARK,)
    assert [RS.line_sounds(BUILDER, dials, {**line, 'FormID': fid}) for fid in ('00000011', '00000012')] == [(), ()]
    assert RS.line_sounds(BUILDER, dials, {**line, 'FormID': '00000013', 'ParentDIAL': '000000BB'}) == ()
    assert RS.response_sounds()[0x13] == [(1, MUSIC)]
    RS.response_sounds.cache_clear()


def test_a_response_names_its_sound_in_the_record():
    """TRDA's sound descriptor, after the response's number; none for a spoken one."""
    subs = subrecords(R.pack_info(0x800, 0, ('<bark>', 'Good dog.'), sounds=(0x2071,))[24:])
    assert [struct.unpack_from('<BI', data, 4) for tag, data in subs if tag == b'TRDA'] == [(1, 0x2071), (2, 0)]
