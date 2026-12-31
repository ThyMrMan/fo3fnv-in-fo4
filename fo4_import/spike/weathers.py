"""An FNV worldspace's climate and its weathers as Fallout 4's, so the exterior lights and fogs as FNV's.

The exterior used the Commonwealth's climate: FO4's grey sun and neutral
ambient. Each FNV climate weather becomes a copy of Fallout4.esm's
CommonwealthClear (CommonwealthRain for a rainy one) with FNV's colours (sky, fog, ambient, sunlight, sun,
stars, horizon; FNV's four times of day spread over FO4's eight) and FNV's
fog distances and power (power x 2.2, as interiors'), FNV's DATA (class, fades, transition on FO4's scale), and as
imagespaces FNV's worldspace imagespace under the weather's modifiers
(weather_imagespace), and FNV's cloud layers (weather_clouds); the rest
stays vanilla's, as Project Mojave's weathers do.
The climate is a copy of DefaultClimate with FNV's weather list (its globals too), sun
timing and moon, drawn as FO4's Moon. Records read from FalloutNV.esm keep FNV's FormIDs.

See: docs/fork/fo4_pipeline.md#weathers
"""

import functools
import struct

from fo4_import.base.install import source_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.imagespace import DISPLAY_GAMMA
from fo4_import.spike.weather_ambient import directional_ambient
from fo4_import.spike.weather_clouds import with_clouds
from fo4_import.spike.weather_imagespace import weather_imagespaces
from record_convert.base.plugin_reader import first_sub, subrecords, walk, zstr
from record_convert.base.writer import pack_subrecord

#: Fallout4.esm DefaultClimate and CommonwealthClear: the climate and weather templates.
CLIMATE_TEMPLATE, WEATHER_TEMPLATE = 0x15F, 0x2B52A
#: Colour types in a weather's NAM0: FNV's 10, FO4's 19.
FNV_ENTRIES, FO4_ENTRIES = 10, 19
#: FNV colour type -> FO4 types it fills (fog: near, far and both high; sunlight: effect lighting too).
COLOURS = {0: (0,), 1: (1, 12, 17, 18), 3: (3,), 4: (4, 9), 5: (5,), 6: (6,), 7: (7,), 8: (8,)}
#: FO4's eight times of day as indices into FNV's first four (sunrise, day, sunset, night).
FO4_TIMES = (0, 1, 2, 3, 0, 0, 2, 2)
#: Night's place in FO4's eight times.
NIGHT = 3
#: FNV fog floats: day near, day far, night near, night far, day power, night power (FO4's first six).
FOG_FLOATS, FOG_POWERS = 6, (4, 5)
#: FNV's ambient colour type; FO4 lights exteriors with the weather's DALC (one per FO4 time), not NAM0's ambient.
AMBIENT = 3
#: Fallout4.esm CommonwealthRain: the template of a weather FNV classes rainy.
RAIN_TEMPLATE = 0x1CA7E4
#: FO3/FNV's DefaultWeather, the weather of a climate that gives none.
DEFAULT_WEATHER = 0x15E
#: WTHR DATA bytes at the same place in both games: wind, sun glare and damage, fades, thunder, lightning color.
COPIED = (0, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14)
#: DATA transition and class bytes; the class bits (pleasant, cloudy, rainy, snow), rainy's.
TRANSITION, CLASS, CLASSES, RAINY = 3, 11, 0x0F, 0x04
#: Transition byte FNV -> FO4: FNV's 0.01-0.25 h (FalloutNV.exe) on FO4's 0.01-3 h (Fallout4.esm fWeatherTransMax).
TRANSITION_SCALE = (0.25 - 0.01) / (3.0 - 0.01)
#: Climate TNAM's moons byte; its phase-days bits; FO4's Moon bit (Secunda; 0x80 Masser is a red planet).
MOONS, PHASE_DAYS, SECUNDA = 5, 0x3F, 0x40


def colour_table(fo4_nam0: bytes, fnv_nam0: bytes, types: dict = None) -> bytes:
    """FO4 weather colours `fo4_nam0` with the types `types` ({FNV type: FO4 types}, default COLOURS) set to FNV
    colours `fnv_nam0`'s, per FO4_TIMES."""
    per, entry = len(fnv_nam0) // FNV_ENTRIES, len(fo4_nam0) // FO4_ENTRIES
    out = bytearray(fo4_nam0)
    for fnv_type, fo4_types in (types or COLOURS).items():
        fnv = fnv_nam0[fnv_type * per:fnv_type * per + 16]
        colours = b''.join(fnv[4 * t:4 * t + 4] for t in FO4_TIMES)
        for index in fo4_types:
            out[index * entry:(index + 1) * entry] = colours
    return bytes(out)


def ambient_color(fnv_nam0: bytes, time: int) -> bytes:
    """FNV's ambient color (RGB, unused) at FO4 time `time`."""
    start = AMBIENT * (len(fnv_nam0) // FNV_ENTRIES) + 4 * FO4_TIMES[time]
    return fnv_nam0[start:start + 4]


def fog_table(fo4_fnam: bytes, fnv_fnam: bytes) -> bytes:
    """FO4 weather fog `fo4_fnam` with FNV's distances and powers (x DISPLAY_GAMMA) in its first six floats."""
    values = list(struct.unpack(f'<{FOG_FLOATS}f', fnv_fnam[:4 * FOG_FLOATS]))
    for i in FOG_POWERS:
        values[i] *= DISPLAY_GAMMA
    return struct.pack(f'<{FOG_FLOATS}f', *values) + fo4_fnam[4 * FOG_FLOATS:]


@functools.cache
def _fnv_records() -> dict:
    """{FormID: {tag: data}} of FalloutNV.esm's climates and weathers."""
    return {r.form_id: dict(subrecords(r.body)) for r, _ in source_walk(b'CLMT', b'WTHR')}


@functools.cache
def _fnv_snams() -> dict:
    """{WTHR FormID: [(SOUN FormID, sound type), ...]} of the source's weather sounds."""
    out = {}
    for r, _ in source_walk(b'WTHR'):
        snams = [struct.unpack('<II', d) for t, d in subrecords(r.body) if t == b'SNAM' and len(d) == 8]
        if snams:
            out[r.form_id] = snams
    return out


def moons(byte: int) -> int:
    """FNV moons byte `byte` as FO4's: its moon FO4's Moon (SECUNDA), phase days kept."""
    return (byte & PHASE_DAYS) | (SECUNDA if byte & ~PHASE_DAYS & 0xFF else 0)


def climate(builder, fnv: int) -> int:
    """Write FNV climate `fnv` and its weathers (one with no weather list: FNV's default) as FO4 records, once per
    build; the climate's FormID (0 when FNV has none).
    See: docs/fork/fo4_pipeline.md#empty-climate
    """
    source = _fnv_records().get(fnv)
    if source is None or fnv in builder.weather_ids:
        return builder.weather_ids.get(fnv, 0)
    weathers = [(fnv_weather(builder, w), chance, builder.globals.get(glob, 0) if glob else 0)
                for w, chance, glob in struct.iter_unpack(
                    '<IiI', source.get(b'WLST') or struct.pack('<IiI', DEFAULT_WEATHER, 100, 0))]
    tnam = source[b'TNAM']
    replace = {b'EDID': b'FNV_' + source[b'EDID'], b'TNAM': tnam[:MOONS] + bytes([moons(tnam[MOONS])]),
               b'WLST': b''.join(struct.pack('<IiI', *entry) for entry in weathers if entry[0])}
    subs = b''.join(pack_subrecord(t.decode(), replace.get(t, d)) for t, d in subrecords(_template(builder, CLIMATE_TEMPLATE)))
    fid = builder.weather_ids[fnv] = builder.fnv_id(fnv)
    builder.writer.add_record('CLMT', pack_fo4_record('CLMT', fid, 0, subs))
    builder.counts['climates'] += 1
    return fid


def _template(builder, fid: int) -> bytes:
    """The body of Fallout4.esm climate or weather `fid`, read once per build."""
    if fid not in builder.weather_templates:
        builder.weather_templates[fid] = next(r.body for r, _ in walk(builder.fo4, b'CLMT', b'WTHR') if r.form_id == fid)
    return builder.weather_templates[fid]


def _imagespaces(builder, source: dict, vanilla: bytes) -> bytes:
    """IMSP of FNV weather `source`'s imagespaces per FO4_TIMES, else `vanilla`."""
    fnv = weather_imagespaces(builder, source, struct.unpack_from('<4I', vanilla))
    return struct.pack(f'<{len(FO4_TIMES)}I', *(fnv[t] for t in FO4_TIMES)) if fnv else vanilla


def fnv_weather(builder, fnv: int) -> int:
    """The FO4 weather of FNV weather `fnv`, written once per build (weather()); a rainy one on RAIN_TEMPLATE."""
    if fnv not in builder.weather_ids:
        data = _fnv_records().get(fnv, {}).get(b'DATA', b'')
        rainy = len(data) > CLASS and data[CLASS] & RAINY
        builder.weather_ids[fnv] = weather(builder, fnv, _template(builder, RAIN_TEMPLATE if rainy else WEATHER_TEMPLATE))
    return builder.weather_ids[fnv]


def named(builder, edid: str) -> 'int | None':
    """The FO4 FormID of the FNV weather whose EditorID is `edid` (any case), queued for write_queued; None if none.
    See: docs/fork/fo4_pipeline.md#script-weathers
    """
    fnv = _fnv_names().get(edid.lower())
    if fnv is None:
        return None
    builder.queued_weathers.add(fnv)
    return builder.fnv_id(fnv)


def write_queued(builder) -> None:
    """Write the queued weathers no climate or region made; run last."""
    for fnv in sorted(builder.queued_weathers):
        fnv_weather(builder, fnv)


@functools.cache
def _fnv_names() -> dict:
    """{lower-case EditorID: FormID} of the source's weathers."""
    return {zstr(first_sub(r.body, b'EDID') or b'').lower(): r.form_id for r, _ in source_walk(b'WTHR')}


def weather_data(fo4_data: bytes, fnv_data: bytes) -> bytes:
    """FO4 weather DATA `fo4_data` with FNV DATA `fnv_data`'s wind, sun, fades, thunder, class (FO4's other flags
    kept) and lightning color (when it has one), and its transition on FO4's scale; `fo4_data` without a class."""
    if len(fnv_data) <= CLASS:
        return fo4_data
    out = bytearray(fo4_data)
    for i in (i for i in COPIED if i < len(fnv_data)):
        out[i] = fnv_data[i]
    out[CLASS] = (fo4_data[CLASS] & ~CLASSES & 0xFF) | (fnv_data[CLASS] & CLASSES)
    out[TRANSITION] = round(fnv_data[TRANSITION] * TRANSITION_SCALE)
    return bytes(out)


def _weather_snams(builder, fnv: int) -> bytes:
    """Packed FO4 SNAM subrecords for source weather `fnv`'s sounds (descriptor + type); b'' when none."""
    if not hasattr(builder, 'sounds'):
        return b''
    out = b''
    for soun, kind in _fnv_snams().get(fnv, ()):
        desc = builder.sounds.descriptor(soun)
        if desc:
            out += pack_subrecord('SNAM', struct.pack('<II', desc, kind))
    return out


def weather(builder, fnv: int, template: bytes) -> int:
    """Write FNV weather `fnv` as a copy of `template` with FNV's colours, fog, data, imagespaces, clouds,
    visibility (1.0: FO3/FNV weather never shortens NPC sight), and SNAM sounds; its FormID (0 if absent)."""
    source = _fnv_records().get(fnv)
    if source is None:
        return 0
    replace = {b'EDID': b'FNV_' + source[b'EDID']}
    edits = {b'NAM0': lambda d: colour_table(d, source[b'NAM0']), b'FNAM': lambda d: fog_table(d, source[b'FNAM']),
             b'IMSP': lambda d: _imagespaces(builder, source, d), b'DATA': lambda d: weather_data(d, source.get(b'DATA', b'')),
             b'WNAM': lambda _: struct.pack('<f', 1.0)}
    custom_snams = _weather_snams(builder, fnv)
    vanilla = [data for tag, data in subrecords(template) if tag == b'DALC']
    subs, dalc, wrote_snam = b'', 0, False
    for tag, data in with_clouds(builder, list(subrecords(template)), source, FO4_TIMES):
        if tag == b'SNAM' and custom_snams:
            if not wrote_snam:
                subs, wrote_snam = subs + custom_snams, True
            continue
        if tag == b'DALC':
            data, dalc = directional_ambient(data, ambient_color(source[b'NAM0'], dalc), vanilla[NIGHT]), dalc + 1
        data = edits[tag](data) if tag in edits else data
        subs += pack_subrecord(tag.decode('latin1'), replace.get(tag, data))
    if custom_snams and not wrote_snam:
        subs += custom_snams
    fid = builder.fnv_id(fnv)
    builder.writer.add_record('WTHR', pack_fo4_record('WTHR', fid, 0, subs))
    builder.counts['weathers'] += 1
    return fid
