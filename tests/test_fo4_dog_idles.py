"""The dog idles lines, packages and scripts name, on Dogmeat's graph.

See: docs/fork/fo4_idles.md#dog-idles
"""

from types import SimpleNamespace

import pytest

from fo4_import.base.install import FALLOUT4_ESM
from fo4_import.spike import idles
from fo4_import.spike.destruction import fo4_names
from fo4_import.spike.idles import DOG_IDLES, Idles

#: FNV's dog idles of the test export: a bark Fallout 4 has, a counted one (LoopMax 3), and one it has not.
BARK, WHIMPER, TONGUE = 0x171D9E, 0x171DA0, 0x16C38C
RECORDS = """---RECORD_BEGIN---
Signature=IDLE
FormID=00171D9E
EditorID=LooseDogBarkSingleHighPriority
Model.MODL=Creatures\\\\Dog\\\\IdleAnims\\\\specialidle_barksingleHighPriority.kf
---RECORD_END---
---RECORD_BEGIN---
Signature=IDLE
FormID=00171DA0
EditorID=LooseDogWhimper
Model.MODL=Creatures\\\\Dog\\\\IdleAnims\\\\specialidle_whimper.kf
DATA.LoopMin=3
DATA.LoopMax=3
---RECORD_END---
---RECORD_BEGIN---
Signature=IDLE
FormID=0016C38C
EditorID=NVDogHangTounge
Model.MODL=Creatures\\\\Dog\\\\IdleAnims\\\\SpecialIdle_ToungeHang.kf
---RECORD_END---
"""


@pytest.fixture
def made(tmp_path, monkeypatch):
    """The idles of a FalloutNV.esm whose dog has the tongue clip, over a Fallout4.esm of Dogmeat's."""
    export = tmp_path / 'FalloutNV.esm'
    clips = export / 'meshes' / 'creatures' / 'dog' / 'idleanims'
    clips.mkdir(parents=True)
    (clips / 'specialidle_toungehang.kf').write_bytes(b'')
    (export / 'IDLE.txt').write_text(RECORDS, encoding='utf-8')
    vanilla = {name: 0x20BBE + n for n, name in enumerate(sorted(set(DOG_IDLES.values())))}
    monkeypatch.setattr(idles, 'fo4_names', lambda fo4, sig: vanilla)
    builder = SimpleNamespace(fo4=b'', counts={'idle left out (no human clip)': 0}, creatures=SimpleNamespace(routes={}),
                              fnv_id=lambda fid: 0x0B000000 | fid)
    return Idles(builder, export)


def _line(speaker: int, listener: int = 0) -> dict:
    """An FNV line of one response, its speaker and its listener playing an idle."""
    return {'ResponseCount': '1', 'Response[0].SpeakerIdle': f'{speaker:08X}', 'Response[0].ListenerIdle': f'{listener:08X}'}


def test_a_scripts_dog_bark_is_dogmeats(made):
    """Rex's scripted bark is Fallout4.esm's; the hanging tongue, which Dogmeat has not, is FNV's own; none unknown."""
    assert made.named('loosedogbarksinglehighpriority') == made.vanilla['Dogmeat_Bark_Alert']
    assert made.named('NVDogHangTounge') == 0x0B000000 | TONGUE
    assert made.named('NoSuchIdle') is None
    assert made.used == {TONGUE: 0x0B000000 | TONGUE}


def test_a_dogs_line_plays_its_idle_on_the_dog_alone(made):
    """An idle named for the listener, who is the player, plays nothing."""
    assert made.line(_line(BARK)) == ((made.vanilla['Dogmeat_Bark_Alert'], 0),)
    assert made.line(_line(TONGUE, TONGUE)) == ((0x0B000000 | TONGUE, 0),)


def test_an_idle_of_dogmeats_neither_holds_nor_gestures(made):
    """FNV loops the whimper three times; Fallout 4's plays once."""
    assert not made.holds(_line(WHIMPER)) and not made.gestures(_line(WHIMPER))
    assert made.switch(_line(WHIMPER), [_line(WHIMPER)]) == (0, 0)


@pytest.mark.skipif(not FALLOUT4_ESM.exists(), reason='needs Fallout4.esm')
def test_every_dogmeat_idle_is_in_fallout_4():
    """Each name DOG_IDLES gives is an IDLE of Fallout4.esm."""
    assert set(DOG_IDLES.values()) <= set(fo4_names(FALLOUT4_ESM.read_bytes(), b'IDLE'))
