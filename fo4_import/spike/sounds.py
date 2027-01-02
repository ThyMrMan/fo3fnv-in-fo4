"""FNV sounds (SOUN) as Fallout 4 sound descriptors and sound markers, for the cell spike.

An FNV SOUN names a sound file, or a folder from which one file is picked at
random, with its attenuation and flags; doors, containers and activators name
SOUNs, and placed SOUNs play ambience. Fallout 4 splits this: a sound
descriptor (SNDR) holds the files (one picked at random) and how they play;
doors (SNAM, ANAM), containers (SNAM, QNAM) and activators (SNAM) name SNDRs;
a sound marker (SOUN: EDID, OBND, SDSC, as 179 vanilla ones) places one.
Each FNV SOUN becomes an SNDR copied from the vanilla descriptor of its kind
(type, category, output model, playback flags, priority): a looping one
(FNV flag Loop) from AMBSteamVaultPipeA, any other from
DRSWoodSingleLightLoadAOpen, at FNV's static attenuation (both in
hundredths of a dB), range and pitch (Sounds.playback), and between its
hours (hours). Its files are FNV's, converted to .xwm under
Sound\\FX\\FNV and named .wav, as vanilla names its .xwm files. FormIDs are
hashed from FNV's, so no record moves.

See: docs/fork/fo4_spikes.md#spike-4-sounds
"""

import functools
import os
import re
import struct
from pathlib import Path

from fo4_import.base.ba2_pack import sound_root
from fo4_import.base.install import source_walk
from fo4_import.base.source import asset_dirs
from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.spike import conditions as C
from fo4_import.spike.records import pack_ctda, pack_u32
from fo4_import.spike.stereo_files import seconds
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: FNV SOUN SNDD flags: the pitch varies, Loop, 2D (both ears, any distance), 2D Radius (both ears, fading with it).
VARIES, LOOP, FLAT, FLAT_RADIUS = 0x1, 0x10, 0x40, 0x800
#: The flag of a sound whose file repeats its middle while it plays, and FO4's playback flags (LNAM) for one.
HELD, HELD_PLAYBACK = 0x200, bytes((0, 0x10, 0, 0))
#: A .wav's form tag for plain samples, and the offset of its loop count in its "smpl" chunk.
PCM, LOOPS_AT = 1, 28
#: Vanilla descriptors the converted ones copy: a looping one, and a one-shot (doors, containers, the rest).
LOOP_TEMPLATE, ONE_SHOT_TEMPLATE = 'AMBSteamVaultPipeA', 'DRSWoodSingleLightLoadAOpen'
#: The vanilla radio song descriptor a station's songs copy (Diamond City Radio's).
SONG_TEMPLATE = 'MUSRadioDiamondBillieHolidayCrazyHeCallsMe'
#: The template fields an SNDR keeps: type, category, output model, playback flags, priority and attenuation.
KEPT = (b'CNAM', b'GNAM', b'ONAM', b'LNAM', b'BNAM')
#: The output model of vanilla's beds: region loops and 62 of 63 acoustic space loops.
BED_MODEL = 'SOMStereo'
#: FO4 SNDR type (CNAM) of a compound: every child whose conditions pass plays.
COMPOUND = 0x54651A43
#: Vanilla's plain output models (SOPM) that fade, one per distance: heard from a spot, and in both ears.
SPOT, BOTH_EARS = 'SOMMono', 'SOMStereoRad'
#: Their names; ATTN's byte offset of the distance; the output type (MNAM) of a model playing two channels.
FADING_MODEL, AT_MAX_DISTANCE, STEREO_OUTPUT = re.compile(rf'({SPOT}|{BOTH_EARS})\d{{5}}'), 12, struct.pack('<I', 1)
#: FNV SNDD's maximum attenuation distance unit, in game units, and the byte the engine reads a 0 as.
FNV_DISTANCE_UNIT, DEFAULT_REACH = 100, 60
#: Hours in a step of FNV SNDD's start and stop times, and the last step, the end of the day.
HOUR_STEP, MIDNIGHT = 24 / 256, 255
#: Condition operators: at least, less than, and the OR flag.
AT_LEAST, LESS, OR = 0x60, 0x80, 0x01
#: The export's prefixes of a SOUN's data in an older record and in the others (the same fields).
OLDER, NEWER = 'SNDX.', 'SNDD.'
#: derive_formid sites (key: the FNV SOUN's FormID).
SNDR_SITE, SOUN_SITE = 'FNV SNDR', 'FNV SOUN'
#: derive_formid site of a SOUN's copy under conditions (key: the caller's).
LAYER_SITE = 'FNV SNDR layer'
#: The bounds of vanilla's sound markers.
MARKER_BOUNDS = (-27, -27, -12, 27, 27, 12)
#: The folder under Data\Sound\FX holding the converted FNV sounds.
FOLDER = 'FNV'
AUDIO = ('.wav', '.ogg')


#: FNV base types with a looping or random sound the export drops, and its subrecord.
LOOP_FIELDS = {b'STAT': b'RNAM', b'MSTT': b'SNAM', b'CONT': b'RNAM'}
#: The SNDD flag of a sound played at random (RNAM: its percent chance each second), and the silent file's name.
AT_RANDOM, SILENCE = 0x2, b'placeholder_silence'


@functools.cache
def base_sounds() -> dict:
    """{FNV base FormID: its looping or random SOUN} of the source plugins' LOOP_FIELDS."""
    out = {}
    for rec, _ in source_walk(*LOOP_FIELDS):
        value = dict(subrecords(rec.body)).get(LOOP_FIELDS[rec.sig])
        if value:
            out[rec.form_id] = struct.unpack('<I', value)[0]
    return out


@functools.cache
def chances() -> dict:
    """{SOUN FormID: its percent chance each second} of the source plugins' sounds played at random; 0 for silence.
    See: docs/fork/fo4_pipeline.md#random-sounds
    """
    out = {}
    for rec, _ in source_walk(b'SOUN'):
        subs = dict(subrecords(rec.body))
        flags = struct.unpack_from('<I', subs.get(b'SNDD') or subs.get(b'SNDX') or bytes(8), 4)[0]
        if SILENCE in subs.get(b'FNAM', b'').lower():
            out[rec.form_id] = 0
        elif flags & AT_RANDOM:
            out[rec.form_id] = subs.get(b'RNAM', b'\0')[0]
    return out


@functools.cache
def looping_sounds() -> dict:
    """{FNV base FormID: its SOUN} of the base_sounds that loop."""
    return {base: sound for base, sound in base_sounds().items() if sound not in chances()}


def own_sounds(export_dir) -> set:
    """The folders of the sound files the plugin of `export_dir` brings itself, voices aside, and those files without
    their extension: paths under Data\\Sound, lower case."""
    out = set()
    for root in (Path(folder) / 'sound' for folder in asset_dirs(export_dir)):
        for at, folders, files in os.walk(root):
            folders[:] = [name for name in folders if name.lower() != 'voice']
            rel = Path(at).relative_to(root).as_posix().lower()
            out.update({rel, *(f'{rel}/{Path(name).stem.lower()}' for name in files)} if files else ())
    return out


def _named_file(rec: dict) -> str:
    """The file or folder SOUN `rec` names, under Data\\Sound, lower case."""
    return rec.get('FNAM.Filename', '').replace('\\', '/').strip('/').lower()


def within(first: float, last: float) -> bytes:
    """CTDAs passing from hour `first` to `last`, across midnight when `last` is the smaller; b'' for all day."""
    if first == last:
        return b''
    flag, time = OR if last < first else 0, C.FO4.index('GetCurrentTime')
    return pack_ctda(AT_LEAST | flag, first, time) + pack_ctda(LESS, last, time)


def _number(rec: dict, field: str) -> int:
    """SOUN `rec`'s SNDD `field`, 0 for none."""
    return int(rec.get(NEWER + field, 0) or 0)


def hours(rec: dict) -> bytes:
    """The conditions of the hours SOUN `rec` plays in (b'': all day).
    See: docs/fork/fo4_pipeline.md#sound-records
    """
    return within(*(_number(rec, end) % MIDNIGHT * HOUR_STEP for end in ('StartTime', 'StopTime')))


def repeats(path: Path) -> bool:
    """Whether `path` is a .wav of plain samples naming a part to repeat.
    See: docs/fork/fo4_spikes.md#gun-hums
    """
    raw = path.read_bytes() if path.suffix.lower() == '.wav' else b''
    at, form, loops = 12, 0, 0
    while at + 8 <= len(raw):
        tag, size = raw[at:at + 4], int.from_bytes(raw[at + 4:at + 8], 'little')
        form = int.from_bytes(raw[at + 8:at + 10], 'little') if tag == b'fmt ' else form
        loops = int.from_bytes(raw[at + 8 + LOOPS_AT:at + 12 + LOOPS_AT], 'little') if tag == b'smpl' else loops
        at += 8 + size + (size & 1)
    return form == PCM and loops > 0


class Sounds:
    """FNV SOUNs made into FO4 SNDRs and sound markers once each; `jobs` are the audio conversions to run."""

    def __init__(self, builder, export_dir: Path):
        """Index FNV's SOUNs; the templates come from `builder`'s Fallout4.esm."""
        self.builder, self.export_dir, self.jobs, self.made, self.markers = builder, export_dir, [], {}, {}
        self.written, self.stereo = set(), set()
        self.records = {int(r['FormID'], 16): {key.replace(OLDER, NEWER, 1): value for key, value in r.items()}
                        for r in export_records(export_dir, 'SOUN')}
        self.templates, self.by_name = {}, None
        for rec, _ in walk(builder.fo4, b'SNDR'):
            subs = dict(subrecords(rec.body))
            name = subs.get(b'EDID', b'').rstrip(b'\0').decode()
            if name in (LOOP_TEMPLATE, ONE_SHOT_TEMPLATE, SONG_TEMPLATE):
                self.templates[name] = subs
        self.models, self.stereo_models, self.bed_model = {SPOT: {}, BOTH_EARS: {}}, set(), 0
        for rec, _ in walk(builder.fo4, b'SOPM'):
            subs = dict(subrecords(rec.body))
            name = subs.get(b'EDID', b'').rstrip(b'\0').decode()
            self.stereo_models |= {rec.form_id} if subs.get(b'MNAM') == STEREO_OUTPUT else set()
            self.bed_model = rec.form_id if name == BED_MODEL else self.bed_model
            fading = FADING_MODEL.fullmatch(name)
            if fading and b'ATTN' in subs:
                self.models[fading[1]].setdefault(struct.unpack_from('<f', subs[b'ATTN'], AT_MAX_DISTANCE)[0], rec.form_id)

    def playback(self, rec: dict, template: dict) -> dict:
        """Template fields `template` playing FNV SOUN `rec` at its own static attenuation and pitch variation, in both
        ears for a 2D one, and to its own maximum distance (as the vanilla model nearest it).
        See: docs/fork/fo4_pipeline.md#sound-records
        """
        out, flags = dict(template), _number(rec, 'Flags')
        reach = (_number(rec, 'MaxAttDist') or DEFAULT_REACH) * FNV_DISTANCE_UNIT
        if flags & (FLAT | FLAT_RADIUS) == FLAT:
            out[b'ONAM'] = struct.pack('<I', self.bed_model)
        else:
            models = self.models[BOTH_EARS if flags & FLAT_RADIUS else SPOT]
            out[b'ONAM'] = struct.pack('<I', models[min(models, key=lambda d: (abs(d - reach), d))])
        quiet, varies = max(0, _number(rec, 'StaticAttenuation')), flags & VARIES and min(abs(_number(rec, 'FreqAdj')), 127)
        if b'BNAM' in template:
            out[b'BNAM'] = bytes((0, varies)) + template[b'BNAM'][2:4] + struct.pack('<H', quiet)
        return out

    def loops(self, sound: 'int | str') -> bool:
        """Whether FNV SOUN `sound`, a FormID or an EditorID, loops."""
        fnv = self._named(sound) if isinstance(sound, str) else sound
        return bool(_number(self.records.get(fnv, {}), 'Flags') & LOOP)

    @functools.cached_property
    def hums(self) -> set:
        """The SOUNs a weapon names as its idle sound."""
        return {int(rec['UNAM'], 16) for rec in export_records(self.export_dir, 'WEAP') if rec.get('UNAM')}

    def held(self, fnv: int, files: list) -> bool:
        """Whether SOUN `fnv` is a drawn gun's hum FO4 holds on its own `files`.
        See: docs/fork/fo4_spikes.md#gun-hums
        """
        return bool(_number(self.records[fnv], 'Flags') & HELD) and fnv in self.hums and all(
            repeats(export_file(self.export_dir, 'sound', name)) for name in files)

    def descriptor(self, fnv: int) -> int:
        """The FO4 SNDR of FNV SOUN `fnv`, made once; 0 when it is not an FNV SOUN or has no sound file."""
        if fnv not in self.made:
            rec = self.records.get(fnv)
            files = self.files(rec) if rec else []
            self.made[fnv] = self._write(fnv, rec, files) if files else 0
        return self.made[fnv]

    def named(self, edid: str) -> int:
        """descriptor() of the FNV SOUN named `edid` (any case); 0 for none.
        See: docs/fork/fo4_pipeline.md#sound-properties
        """
        return self.descriptor(self._named(edid))

    def named_by_meshes(self, played: dict) -> int:
        """Make the descriptors the meshes play (`played`: mesh_cache.SOUNDS); how many.
        See: docs/fork/fo4_pipeline.md#mesh-sounds
        """
        names = {name.lower() for names in played.values() for name in names}
        return sum(bool(self.named(name)) for name in sorted(names))

    def marker_named(self, edid: str) -> 'int | None':
        """marker() of the FNV SOUN named `edid` (any case); None for none."""
        fnv = self._named(edid)
        return self.marker(fnv) if fnv else None

    def loop(self, rec: dict, key: str) -> int:
        """field() of a looping sound; 0 for one played at random (placed_sounds)."""
        return 0 if int(rec.get(key) or '0', 16) in chances() else self.field(rec, key)

    def _named(self, edid: str) -> int:
        """The FormID of the FNV SOUN named `edid` (any case); 0 for none."""
        if self.by_name is None:
            self.by_name = {r['EditorID'].lower(): fnv for fnv, r in self.records.items() if r.get('EditorID')}
        return self.by_name.get(edid.lower(), 0)

    def layer(self, fnv: int, key: str, edid: str, conditions: bytes) -> int:
        """SOUN `fnv`'s descriptor copied as `edid` under `conditions`; 0 if none."""
        rec = self.records.get(fnv)
        files = self.files(rec) if rec else []
        return self._write(fnv, rec, files, layer=(key, edid, conditions)) if files else 0

    def lasts(self, fnv: int) -> float:
        """How long SOUN `fnv`'s longest file plays, in seconds; 0 without one."""
        files = self.files(self.records[fnv]) if fnv in self.records else []
        return max((seconds(export_file(self.export_dir, 'sound', name)) for name in files), default=0.0)

    def looped(self, fnv: int) -> int:
        """SOUN `fnv`'s descriptor when it loops, else a looping copy; 0 if it has no file."""
        rec = self.records.get(fnv)
        files = self.files(rec) if rec and not self.loops(fnv) else []
        if not files:
            return self.descriptor(fnv)
        layer = f'loop {fnv:08X}', f'FNV_{rec["EditorID"]}Loop', b''
        return self._write(fnv, rec, files, self.playback(rec, self.templates[LOOP_TEMPLATE]), layer)

    def around(self, fnv: int, key: str, edid: str, conditions: bytes, kind: str = LOOP_TEMPLATE) -> int:
        """SOUN `fnv` as `edid` under `conditions`, of template `kind` and in both ears whatever its flags (BED_MODEL);
        0 if it has no file."""
        rec = self.records.get(fnv)
        files = self.files(rec) if rec else []
        template = {**self.playback(rec, self.templates[kind]),
                    b'ONAM': struct.pack('<I', self.bed_model)} if files else None
        return self._write(fnv, rec, files, template, (key, edid, conditions)) if files else 0

    def compound(self, fid: int, edid: str, parts: list) -> None:
        """Write compound descriptor `edid` of descriptors `parts` on `fid`."""
        subs = pack_subrecord('EDID', edid.encode() + b'\0') + pack_u32('CNAM', COMPOUND)
        subs += b''.join(pack_u32('DNAM', part) for part in parts)
        self.builder.writer.add_record('SNDR', pack_fo4_record('SNDR', fid, 0, subs))
        self.builder.counts['SNDR'] += 1

    def marker(self, fnv: int) -> 'int | None':
        """The FO4 sound marker placing FNV SOUN `fnv`'s descriptor, made once; None without one. One played at random
        repeats (REPT: least and most seconds between plays, which may overlap) as often as in FNV.
        See: docs/fork/fo4_pipeline.md#random-sounds
        """
        if fnv not in self.markers:
            sndr = self.descriptor(fnv)
            fid = self.builder.writer.derive_formid(SOUN_SITE, f'{fnv:08X}') if sndr else None
            if fid:
                subs = pack_subrecord('EDID', f'FNV_{self.records[fnv]["EditorID"]}Marker'.encode() + b'\0')
                subs += pack_subrecord('OBND', struct.pack('<6h', *MARKER_BOUNDS)) + pack_u32('SDSC', sndr)
                chance = chances().get(fnv)
                subs += pack_subrecord('REPT', struct.pack('<ff?', 1.0, 200 / min(chance, 100) - 1, True)) if chance else b''
                self.builder.writer.add_record('SOUN', pack_fo4_record('SOUN', fid, 0, subs))
                self.builder.counts['SOUN marker'] += 1
            self.markers[fnv] = fid
        return self.markers[fnv]

    def field(self, rec: dict, key: str) -> int:
        """descriptor() of the FNV SOUN in `rec`'s field `key` (0 for none)."""
        return self.descriptor(int(rec[key], 16)) if rec.get(key) else 0

    def files(self, rec: dict) -> list:
        """The FNV sound files of SOUN `rec` (paths under Data\\Sound): its file, or every file of its folder. A
        file missing as named is its stem with another AUDIO extension, as the engine falls back (.wav named, .ogg
        shipped: FNV's music stingers).
        See: docs/fork/fo4_pipeline.md#sound-properties
        """
        name = _named_file(rec)
        source = export_file(self.export_dir, 'sound', name)
        if source.is_dir():
            return sorted(f'{name}/{p.name}' for p in source.iterdir() if p.suffix.lower() in AUDIO)
        stem = name.rsplit('.', 1)[0] if '.' in name.rsplit('/', 1)[-1] else name
        found = [f for f in (name, *(stem + ext for ext in AUDIO)) if export_file(self.export_dir, 'sound', f).is_file()]
        return found[:1]

    def make_replaced(self) -> None:
        """Make the descriptors the masters made of SOUNs the plugin brings its own files for: what plays one may be a
        master's record used as it is (spike.master_weapons), and its files ship with the descriptor.
        See: docs/fork/fo4_build_speed.md#master-weapons
        """
        own = own_sounds(self.export_dir)
        for fnv, rec in self.records.items() if own else ():
            name = _named_file(rec)
            if not own.isdisjoint((name, name.rsplit('.', 1)[0])) and \
                    self.builder.writer.from_master(SNDR_SITE, f'{fnv:08X}') is not None:
                self.descriptor(fnv)

    def song(self, fnv: int, file: str) -> int:
        """FNV song SOUN `fnv` as a radio song SNDR playing `file`, made once."""
        if fnv not in self.made:
            self.made[fnv] = self._write(fnv, self.records[fnv], [file], self.templates[SONG_TEMPLATE])
        return self.made[fnv]

    def _write(self, fnv: int, rec: dict, files: list, template: dict = None, layer: tuple = None) -> int:
        """Write the SNDR of FNV SOUN `rec` playing `files` (on `template`, else its kind's), queueing their
        conversion (`stereo`: the files a stereo model plays), once; its FormID. A `layer` (key, EditorID,
        conditions) writes a copy under conditions instead, after the sound's own hours."""
        template = template or self.playback(rec, self.templates[LOOP_TEMPLATE if self.loops(fnv) else ONE_SHOT_TEMPLATE])
        site, key, edid, conditions = (LAYER_SITE, *layer) if layer else (SNDR_SITE, f'{fnv:08X}',
                                                                         f'FNV_{rec["EditorID"]}', b'')
        fid = self.builder.writer.derive_formid(site, key)
        if fid in self.written:
            return fid
        self.written.add(fid)
        subs = pack_subrecord('EDID', edid.encode() + b'\0')
        subs += b''.join(pack_subrecord(k.decode(), template[k]) for k in KEPT[:2] if k in template)
        both_ears = int.from_bytes(template.get(b'ONAM', b''), 'little') in self.stereo_models
        held = self.held(fnv, files)
        template = {**template, b'LNAM': HELD_PLAYBACK} if held else template
        for name in files:
            stem = str(Path(name).with_suffix('')).replace('/', '\\')
            subs += pack_subrecord('ANAM', f'data\\Sound\\FX\\{FOLDER}\\{stem}.wav'.encode('cp1252') + b'\0')
            target = sound_root(self.builder.data_dir) / 'Sound' / 'FX' / FOLDER / f'{stem}{".wav" if held else ".xwm"}'
            self.jobs.append((export_file(self.export_dir, 'sound', name), target, None))
            self.stereo |= {target} if both_ears else set()
        subs += b''.join(pack_subrecord(k.decode(), template[k]) for k in KEPT[2:3] if k in template) + hours(rec) + conditions
        subs += b''.join(pack_subrecord(k.decode(), template[k]) for k in KEPT[3:] if k in template)
        self.builder.writer.add_record('SNDR', pack_fo4_record('SNDR', fid, 0, subs))
        self.builder.counts['SNDR'] += 1
        return fid

