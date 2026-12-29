"""The dog idles a script plays, on Dogmeat's graph.

See: docs/fork/fo4_idles.md#dog-idles
"""

from types import SimpleNamespace

from fo4_import.spike import idles
from fo4_import.spike.idles import DOG_IDLES, Idles

RECORDS = """---RECORD_BEGIN---
Signature=IDLE
FormID=00171D9E
EditorID=LooseDogBarkSingleHighPriority
Model.MODL=Creatures\\Dog\\IdleAnims\\specialidle_barksingleHighPriority.kf
---RECORD_END---
---RECORD_BEGIN---
Signature=IDLE
FormID=0016C38C
EditorID=NVDogHangTounge
Model.MODL=Creatures\\Dog\\IdleAnims\\SpecialIdle_ToungeHang.kf
---RECORD_END---
"""


def test_a_scripts_dog_bark_is_dogmeats(tmp_path, monkeypatch):
    """Rex's scripted bark is Fallout4.esm's; an unknown idle, and a dog's own clip, stay None."""
    export = tmp_path / 'FalloutNV.esm'
    export.mkdir()
    (export / 'IDLE.txt').write_text(RECORDS, encoding='utf-8')
    monkeypatch.setattr(idles, 'fo4_names', lambda fo4, sig: {name: 0x20BBE for name in DOG_IDLES.values()})
    builder = SimpleNamespace(fo4=b'', counts={'idle left out (no human clip)': 0}, creatures=SimpleNamespace(routes={}))
    made = Idles(builder, export)
    assert made.named('loosedogbarksinglehighpriority') == 0x20BBE
    assert made.named('NVDogHangTounge') is None
    assert made.named('NoSuchIdle') is None
