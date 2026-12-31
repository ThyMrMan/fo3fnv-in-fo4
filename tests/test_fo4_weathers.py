"""FNV climates and weathers on FO4: the moon, the weather list's globals, DATA, and the scripts' override flag.

See: docs/fork/fo4_pipeline.md#weathers
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import weathers as WT
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: Fallout4.esm CommonwealthClear's and CommonwealthRain's DATA.
CLEAR = bytes.fromhex('780000197fff80ff80ff8901dbdcee00000f2b30')
RAIN = bytes.fromhex('730000197fff80a380fffac4c0d0fe00000d3030')


def test_fnvs_moon_is_drawn_as_fo4s_moon_with_its_phase_days():
    """0x83 (FNV's moon, 3 days) is 0x43; none stays none; Secunda stays."""
    assert [WT.moons(b) for b in (0x83, 0xC3, 0x03, 0x44)] == [0x43, 0x43, 0x03, 0x44]


def test_a_weather_takes_fnvs_class_fades_and_a_transition_on_fo4s_scale():
    """FNV cloudy, transition 255 (0.25 h) on Clear: class 2, byte 3 20 (0.25 h of FO4's 3); a rainy one keeps
    Rain's occlusion and HUD bits; a 12-byte FNV DATA keeps FO4's lightning color."""
    fnv = bytes([10, 0, 0, 255, 40, 50, 60, 70, 80, 90, 100, 0x02, 1, 2, 3])
    out = WT.weather_data(CLEAR, fnv)
    assert out[3] == 20 and out[11] == 0x02 and out[:1] + out[4:11] + out[12:15] == fnv[:1] + fnv[4:11] + fnv[12:15]
    assert out[15:] == CLEAR[15:]
    assert WT.weather_data(RAIN, fnv[:11] + bytes([0x04]))[11:15] == bytes([0xC4]) + RAIN[12:15]
    assert WT.weather_data(CLEAR, fnv[:8]) == CLEAR


def test_a_climate_keeps_its_weather_lists_globals_and_fo4s_moon(monkeypatch):
    """NVDefaultClimate's night weather keeps VNight's converted global; the clear one none; TNAM byte 5 is 0x43.
    A second world on the climate gets the same record. A climate with no list gets FNV's default weather."""
    wlst = struct.pack('<IiI', 0x10, 1, 0x99) + struct.pack('<IiI', 0x11, 100, 0)
    source = {b'EDID': b'NVDefaultClimate', b'TNAM': bytes([36, 48, 108, 120, 0, 0x83]), b'WLST': wlst}
    monkeypatch.setattr(WT, '_fnv_records', lambda: {0x50: source})
    monkeypatch.setattr(WT, 'fnv_weather', lambda builder, w: w + 0x100)
    written = []
    template = b''.join(pack_subrecord(t, bytes(6)) for t in ('EDID', 'TNAM', 'WLST'))
    builder = SimpleNamespace(globals={0x99: 0x01000999}, weather_templates={WT.CLIMATE_TEMPLATE: template},
                              fnv_id=lambda fid: fid + 0x1000, counts=Counter(), weather_ids={},
                              writer=SimpleNamespace(add_record=lambda sig, rec: written.append(rec)))
    assert [WT.climate(builder, fid) for fid in (0x50, 0x50, 0x51)] == [0x1050, 0x1050, 0] and len(written) == 1
    subs = dict(subrecords(written[0][24:]))
    assert list(struct.iter_unpack('<IiI', subs[b'WLST'])) == [(0x110, 1, 0x01000999), (0x111, 100, 0)]
    assert subs[b'TNAM'][5] == 0x43
    del source[b'WLST'], builder.weather_ids[0x50]
    WT.climate(builder, 0x50)
    assert dict(subrecords(written[1][24:]))[b'WLST'] == struct.pack('<IiI', WT.DEFAULT_WEATHER + 0x100, 100, 0)


def test_a_weather_only_a_script_names_gets_its_id_now_and_is_written_after_the_worlds(monkeypatch):
    """A Weather property (any case) reserves its weather's FormID; write_queued writes it; an unknown name is None."""
    monkeypatch.setattr(WT, '_fnv_names', lambda: {'nvwastelandclearwindy': 0x11E6E2})
    made = []
    monkeypatch.setattr(WT, 'fnv_weather', lambda builder, w: made.append(w))
    builder = SimpleNamespace(queued_weathers=set(), fnv_id=lambda fid: fid + 0x1000000)
    assert WT.named(builder, 'NVWastelandClearWindy') == 0x111E6E2
    assert WT.named(builder, 'NoSuchWeather') is None and made == []
    WT.write_queued(builder)
    assert made == [0x11E6E2]


def test_fnvs_weather_override_flag_passes_through(monkeypatch):
    """Hidden Valley's `SetWeather HVDustStorm 1` overrides (released by ReleaseWeatherOverride); without it, not."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    out = ScriptConverter(CrossRefGraph()).convert_standalone(
        'T', 'scn T\nbegin GameMode\n  SetWeather HVDustStorm 1\n  ForceWeather NVWastelandClear\n'
        '  ReleaseWeatherOverride\nend\n', 'Quest', 'T')
    assert 'HVDustStorm.SetActive(true, False)' in out
    assert 'NVWastelandClear.ForceActive(false)' in out and 'Weather.ReleaseOverride()' in out


def test_weather_converts_snam_sound_descriptors_and_sets_wnam_one(monkeypatch):
    """fnv_weather maps source SNAM SOUNs through builder.sounds.descriptor and sets WNAM visibility mult to 1.0."""
    source = {b'EDID': b'NVRainTest', b'DATA': bytes([10, 0, 0, 128, 0, 0, 0, 0, 0, 0, 0, 0x04, 0, 0, 0])}
    monkeypatch.setattr(WT, '_fnv_records', lambda: {0x90: source})
    monkeypatch.setattr(WT, '_fnv_snams', lambda: {0x90: [(0x501, 2), (0x502, 0)]})
    written = []
    template = b''.join(pack_subrecord(t, d) for t, d in (
        ('EDID', b'CommonwealthRain\0'), ('DATA', RAIN), ('SNAM', struct.pack('<II', 0x999, 1)),
        ('WNAM', struct.pack('<f', 0.25))))
    builder = SimpleNamespace(
        weather_ids={}, weather_templates={WT.RAIN_TEMPLATE: template}, counts=Counter(), fnv_id=lambda fid: fid + 0x1000,
        imagespaces=SimpleNamespace(by_fnv={}), sounds=SimpleNamespace(descriptor=lambda s: 0x02000501 if s == 0x501 else 0),
        writer=SimpleNamespace(add_record=lambda sig, rec: written.append(rec)))
    assert WT.fnv_weather(builder, 0x90) == 0x1090
    subs = list(subrecords(written[0][24:]))
    assert [struct.unpack('<II', d) for t, d in subs if t == b'SNAM'] == [(0x02000501, 2)]
    assert struct.unpack('<f', dict(subs)[b'WNAM'])[0] == 1.0
