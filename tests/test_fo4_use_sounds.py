"""Activators' use sounds (ACTI VNAM) on Fallout 4's records (spike.activators)."""
import struct
from types import SimpleNamespace

from fo4_import.spike import records as R
from fo4_import.spike.activators import Activators
from record_convert.base.plugin_reader import subrecords

SWITCH, SINK, RADIO, CLICK = 0xA1, 0xA2, 0xA3, 0x5001


def _activators(monkeypatch, sounds: dict) -> Activators:
    """Activators over `sounds` {activator: SOUN}, with SINK drinkable."""
    made = Activators.__new__(Activators)
    made.water, made.use_sounds = {SINK: 1}, sounds
    made.builder = SimpleNamespace(counts={}, sounds=SimpleNamespace(loop=lambda *_: 0, descriptor=lambda s: s + 0x100),
                                   radio=SimpleNamespace(receiver=lambda f: bytes(14) if f == RADIO else b'',
                                                         add_on=lambda *_: None))
    monkeypatch.setattr(made, '_drink', lambda _: b'')
    monkeypatch.setattr('fo4_import.spike.activators.base_prompts', dict)
    return made


def test_only_an_activator_without_fallout_4s_own_sound_takes_the_sources(monkeypatch):
    """A switch takes its sound; drinkable water and a receiver have vanilla's; one without a sound has none."""
    made = _activators(monkeypatch, {SWITCH: CLICK, SINK: CLICK, RADIO: CLICK})
    heard = {}
    for fnv in (SWITCH, SINK, RADIO, 0xA4):
        record = made.record(0x801, {'FormID': f'{fnv:08X}', 'EditorID': 'X', 'FULL': 'X'}, 'x.nif', (0,) * 6)
        heard[fnv] = dict(subrecords(record[24:])).get(b'VNAM')
    assert heard == {SWITCH: struct.pack('<I', CLICK + 0x100), SINK: None, RADIO: None, 0xA4: None}


def test_the_sound_stands_between_the_loop_and_the_prompt():
    """xEdit's order: SNAM, VNAM, ATTX, FNAM."""
    record = R.pack_acti(0x801, 'X', '', 'x.nif', (0,) * 6, b'', 'Use', 1, b'', b'', 2)
    tags = [tag for tag, _ in subrecords(record[24:])]
    assert tags[-4:] == [b'SNAM', b'VNAM', b'ATTX', b'FNAM']
