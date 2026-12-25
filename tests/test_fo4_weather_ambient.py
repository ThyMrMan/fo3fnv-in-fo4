"""Directional ambient light of converted weathers: the ground's level, vanilla's shape, dim weathers, masters.

See: docs/fork/fo4_look.md#directional-ambient
"""

import struct
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.base import install
from fo4_import.spike import weather_ambient as WA
from fo4_import.spike import weathers as WT
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: The specular color and fresnel power after a DALC's six colors.
TAIL = b'SPECFRES'


def dalc(*faces) -> bytes:
    """A DALC of six (R, G, B) faces."""
    return b''.join(bytes((*face, 0)) for face in faces) + TAIL


#: Fallout4.esm CommonwealthClear's and CommonwealthRain's DALC, day and night.
CLEAR_DAY = dalc((97, 113, 130), (75, 93, 111), (82, 96, 111), (93, 113, 132), (42, 52, 62), (101, 133, 169))
CLEAR_NIGHT = dalc((16, 24, 31), (12, 17, 23), (14, 20, 27), (16, 21, 27), (13, 19, 25), (38, 54, 71))
RAIN_NIGHT = dalc((15, 21, 25), (9, 13, 15), (9, 13, 15), (16, 21, 25), (25, 35, 41), (62, 96, 120))
#: FNV NVWastelandClear's ambient at night and by day.
FNV_NIGHT, FNV_DAY = bytes((172, 170, 215, 0)), bytes((87, 105, 138, 0))


def shown(data: bytes, normal: tuple) -> list:
    """FO4's ambient color on a surface facing `normal` (its own formula).

    See: docs/fork/fo4_look.md#directional-ambient-axis
    """
    faces = [data[4 * i:4 * i + 3] for i in range(6)]
    return [sum(f[c] for f in faces) / 6 + sum(n * (faces[2 * a + 1][c] - faces[2 * a][c]) / 2 for a, n in enumerate(normal))
            for c in range(3)]


@pytest.mark.parametrize('vanilla', [CLEAR_DAY, CLEAR_NIGHT, RAIN_NIGHT])
def test_the_ground_gets_exactly_the_source_ambient(vanilla):
    """Flat ground's light is FO3/FNV's ambient to the last bit, as it was with six equal colors."""
    colors = [FNV_NIGHT, FNV_DAY, bytes((255, 255, 255, 0)), bytes((1, 0, 3, 0)), bytes((20, 20, 20, 0)), bytes(4)]
    colors += [bytes((r, 255 - r, r // 2, 0)) for r in range(0, 256, 5)]
    for color in colors:
        out = WA.directional_ambient(vanilla, color, CLEAR_NIGHT)
        assert shown(out, (0, 0, 1)) == pytest.approx(list(color[:3]), abs=1e-9)
        assert out[24:] == TAIL


def test_light_travelling_down_is_what_lights_the_ground():
    """A DALC lit only along Z- lights an upward surface and leaves an underside dark; X- lights an east wall."""
    down = WA.surface_light(dalc(*[(0, 0, 0)] * 5, (60, 60, 60)))
    assert down[WA.GROUND].tolist() == [40] * 3 and down[WA.UNDERSIDE].tolist() == [-20] * 3
    west = dalc((0, 0, 0), (60, 60, 60), *[(0, 0, 0)] * 4)
    assert shown(west, (1, 0, 0)) == [40] * 3 == WA.surface_light(west)[1].tolist()


@pytest.mark.parametrize('vanilla, color', [(CLEAR_DAY, FNV_DAY), (CLEAR_NIGHT, FNV_NIGHT)])
def test_walls_and_undersides_keep_vanillas_share_of_the_grounds_light(vanilla, color):
    """Each surface's part of the ground's light is vanilla's, within rounding."""
    ours, theirs = (WA.surface_light(d) for d in (WA.directional_ambient(vanilla, color, CLEAR_NIGHT), vanilla))
    assert np.abs(ours / ours[WA.GROUND] - theirs / theirs[WA.GROUND]).max() < 0.012
    assert ours[:4].max() < ours[WA.GROUND].max() and ours[WA.UNDERSIDE].max() < ours[:4].min()


def test_a_dim_weather_never_gets_darker_than_vanillas_night():
    """Dead Money's ambient of 20 stays flat; 60 keeps a direction, no surface under CommonwealthClear's night."""
    dim = bytes((20, 20, 20, 0))
    assert WA.directional_ambient(CLEAR_DAY, dim, CLEAR_NIGHT) == dim * 6 + TAIL
    lit = WA.surface_light(WA.directional_ambient(CLEAR_NIGHT, bytes((40, 40, 40, 0)), CLEAR_NIGHT)) @ WA.FNV_LUMA
    night = WA.surface_light(CLEAR_NIGHT) @ WA.FNV_LUMA
    assert lit[WA.UNDERSIDE] < 30 and (lit >= np.minimum(night, 40) - 1).all()


def test_a_black_vanilla_weather_gives_the_flat_color():
    """No vanilla light on the ground: nothing to scale, so six equal colors."""
    black = dalc(*[(0, 0, 0)] * 6)
    assert WA.directional_ambient(black, FNV_DAY, black) == FNV_DAY * 6 + TAIL


def _plugin(path, masters: tuple, weathers: dict):
    """Write a plugin of WTHR records {FormID: ambient level at all four times}."""
    def record(sig, fid, body):
        return struct.pack('<4sIIIII', sig, len(body), 0, fid, 0, 0) + body
    records = b''
    for fid, level in weathers.items():
        nam0 = bytes(3 * 24) + bytes((level, level, level, 0)) * 6 + bytes(6 * 24)
        records += record(b'WTHR', fid, pack_subrecord('EDID', b'W%X\0' % fid) + pack_subrecord('NAM0', nam0))
    head = b''.join(pack_subrecord('MAST', m.encode() + b'\0') + pack_subrecord('DATA', bytes(8)) for m in masters)
    group = struct.pack('<4sI4sIII', b'GRUP', 24 + len(records), b'WTHR', 0, 0, 0) + records
    path.write_bytes(record(b'TES4', 0, pack_subrecord('HEDR', bytes(12)) + head) + group)


def test_a_dlcs_weather_and_the_one_it_overrides_get_a_direction_from_its_own_color(tmp_path, monkeypatch):
    """A DLC overriding its master's weather lights the ground with the DLC's ambient; the master's other weather
    keeps the master's. Both have eight directional DALCs."""
    _plugin(tmp_path / 'Base.esm', (), {0x10: 90, 0x11: 100})
    _plugin(tmp_path / 'DLC.esm', ('Base.esm',), {0x10: 150})
    monkeypatch.setitem(install._SOURCE, 'plugin', tmp_path / 'DLC.esm')
    monkeypatch.setitem(install._SOURCE, 'masters', ())
    monkeypatch.setattr(WT, '_fnv_records', WT._fnv_records.__wrapped__)
    monkeypatch.setattr(WT, 'with_clouds', lambda builder, template, source, times: template)
    template = pack_subrecord('EDID', b'CommonwealthClear\0') + b''.join(
        pack_subrecord('DALC', CLEAR_NIGHT if t == WT.NIGHT else CLEAR_DAY) for t in range(8))
    written = {}
    builder = SimpleNamespace(weather_ids={}, weather_templates={WT.WEATHER_TEMPLATE: template}, fnv_id=lambda fid: fid,
                              counts=Counter(), writer=SimpleNamespace(add_record=lambda sig, rec: written.update({len(written): rec})))
    for fid in (0x10, 0x11):
        assert WT.fnv_weather(builder, fid) == fid
    for index, level in ((0, 150), (1, 100)):
        light = [d for t, d in subrecords(written[index][24:]) if t == b'DALC']
        assert len(light) == 8
        for data in light:
            assert shown(data, (0, 0, 1)) == pytest.approx([level] * 3)
            assert max(shown(data, (0, 0, -1))) < level / 2
