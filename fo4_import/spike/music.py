"""FNV music as Fallout 4's: media sets as music types, audio markers as cell music and music regions.

FNV plays music from audio markers (MMRK references): each names a media
location controller (CNAM, an ALOC) over a radius (XRDS). The controller
picks media sets (MSET) by its faction's reaction to the player; a location
set plays one of its low, mid and high stems by distance from the marker
(outer, middle, inner), day and night; a dungeon set has explore, suspense
and battle loops. A cell's
own music type (XCMO, a MUSC) names a file, or one of the default folders
FNV ships no files for. FO4 plays a music type (MUSC) made of tracks (MUST):
single files, palettes, silence, picked by conditions.

- A controller plays the sets FNV plays with none of its faction near
  (chosen), all of them; a set list its faction's reaction picks plays under
  GetFactionCombatReaction (standing). Battle sets are left out (FO4's own
  combat music plays). One with no set is silent.
- A location set's stems play inside their own boundaries (a share of the
  radius squared): a zone per boundary, each with a day track and a night
  track (GetCurrentTime 6 to 20, as Fallout4.esm's explore tracks). A
  dungeon set plays its explore loop. A MUSC naming a file plays it; one
  naming a folder plays its files in turn (FO3 ships them, FNV none); one
  whose file or folder the game doesn't ship is silence.
- A script's PlayMusic plays its MUSC's files once over that music (played).
- An interior's music is its audio marker's outer stem, else its XCMO's.
  Outdoors each zone becomes a music region (a 16-sided polygon, over every
  wider one it overlaps), listed by the cells it reaches; the worldspace's
  own music is its ZNAM's, else the default music (DOBJ's DefaultExplore).
- An outdoor marker a script turns on or off is no region: music_markers.

Music files convert to Data\\Music\\FNV with the sound jobs. Media sets,
controllers, markers, worldspace music and the default objects are read from
the source plugin (the export decodes none).

See: docs/fork/fo4_pipeline.md#music
"""

import math
import struct

from fo4_import.base.install import source_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.factions import ENGINE_FACTIONS
from fo4_import.spike.music_markers import MusicMarkers
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: FO4 MUST track types (CNAM).
SINGLE, SILENT = 0x6ED7E048, 0xA1A9C4D5
#: FNV media set types (NAM1): location, dungeon.
LOCATION, DUNGEON = 1, 2
#: A location set's layers by day, then by night: (file, boundary, enable flag in PNAM) outer to inner.
LAYERS = (((b'NAM2', b'JNAM', 0x01), (b'NAM3', b'KNAM', 0x02), (b'NAM4', b'LNAM', 0x04)),
          ((b'NAM5', b'MNAM', 0x08), (b'NAM6', b'NNAM', 0x10), (b'NAM7', b'ONAM', 0x20)))
#: The boundary of a whole zone, a share of its radius squared in percent; a dungeon set's explore loop.
WHOLE, EXPLORE = 100.0, b'NAM3'
#: A controller's set lists by its faction's reaction (neutral, enemy, ally, friend) and its location sets (4).
SET_TAGS = (b'HNAM', b'YNAM', b'ZNAM', b'XNAM', b'LNAM')
#: The reactions with their own lists, NAM1's mask of the list played with none of them near, FNV's PlayerFaction.
REACTIONS, NONE_NEAR, PLAYER_FACTION = (1, 2, 3), 0xF, 0x1B2A4
#: Condition operators (equal, not equal), FO4's faction reaction test, and a packed CTDA's size.
EQUAL, NOT_EQUAL, REACTION_TEST, CTDA_SIZE = 0x00, 0x20, 'GetFactionCombatReaction', len(R.pack_ctda(0, 0.0, 0))
#: Day and night as Fallout4.esm's explore tracks test them: (operator and OR flags, hour) pairs.
DAY = ((0x60, 6.0), (0xA0, 20.0))
NIGHT = ((0x81, 6.0), (0x41, 20.0))
#: FO4 MUSC defaults (Fallout4.esm's MUSDungeonA): cycle tracks, priority 80, fade 4 s.
MUSC_FLAGS, PRIORITY, FADE = 0x04, 80, 4.0
#: A script's music (Fallout4.esm's MUSReward, without its ducking): one selection, not queued, over cell music.
PLAYED_FLAGS, PLAYED_PRIORITY = 0x41, 50
#: A music region's sides, its RDAT type (sound) and the priority of the widest zone.
SIDES, SOUND, BASE_PRIORITY = 16, 7, 10
#: FNV's audio marker (an engine form) and an exterior cell's size.
AUDIO_MARKER, CELL_UNITS = 0x23, 4096.0
#: The Default Music slot (DefaultExplore) in DOBJ DATA's list of FormIDs, FNV and FO3.
DEFAULT_MUSIC_SLOT = 9
#: ledger sites: a music type (key: FNV MSET, MUSC or 'silence'), a track (key: its file), a zone (key: the marker).
MUSIC_SITE, TRACK_SITE, ZONE_SITE = 'FNV music', 'FNV music track', 'FNV music zone'
#: ledger site of a script's music type (key: its MUSC's EditorID, lower case).
PLAYED_SITE = 'FNV script music'


def music_of(builder) -> 'Music':
    """`builder`'s Music, made on first use."""
    builder.music = builder.music or Music(builder)
    return builder.music


def _cell_of(stack) -> 'int | None':
    """The FormID of the cell a walk's group stack is in."""
    label = next((g.label for g in reversed(stack.groups) if g.type in (6, 8, 9, 10)), None)
    return int.from_bytes(label, 'little') if isinstance(label, bytes) else label


def polygon(x: float, y: float, radius: float) -> bytes:
    """RPLD points of a SIDES-gon of `radius` around (x, y)."""
    return b''.join(struct.pack('<2f', x + radius * math.cos(2 * math.pi * i / SIDES),
                                y + radius * math.sin(2 * math.pi * i / SIDES)) for i in range(SIDES))


def _name(subs: dict, tag: bytes) -> str:
    """The file name in subrecord `tag` of `subs` ('' without it)."""
    return subs.get(tag, b'').rstrip(b'\0').decode('cp1252')


def _form(data: bytes, slot: int) -> int:
    """The FormID at index `slot` of a list of FormIDs `data`; 0 past its end."""
    return struct.unpack_from('<I', data, slot * 4)[0] if len(data) >= (slot + 1) * 4 else 0


def ranks(circles: list) -> list:
    """The priority of each circle (x, y, radius), widest first: BASE_PRIORITY, over every wider one it overlaps."""
    out = []
    for i, (x, y, radius) in enumerate(circles):
        under = [out[j] for j, (ox, oy, other) in enumerate(circles[:i]) if math.hypot(x - ox, y - oy) < radius + other]
        out.append(max(under, default=BASE_PRIORITY - 1) + 1)
    return out


def reaches(grid: tuple, x: float, y: float, radius: float) -> bool:
    """Whether exterior cell `grid` comes within `radius` of (x, y)."""
    nx = min(max(x, grid[0] * CELL_UNITS), (grid[0] + 1) * CELL_UNITS)
    ny = min(max(y, grid[1] * CELL_UNITS), (grid[1] + 1) * CELL_UNITS)
    return math.hypot(nx - x, ny - y) <= radius


def reached(cells: dict, x: float, y: float, radius: float) -> list:
    """The grids of `cells` within `radius` of (x, y), in `cells`' order: those in its square of grids that reaches()
    passes.
    See: docs/fork/fo4_build_speed.md#music-cells
    """
    (x0, x1), (y0, y1) = ((math.floor((at - radius) / CELL_UNITS) - 1, math.ceil((at + radius) / CELL_UNITS))
                          for at in (x, y))
    return [g for g in cells if x0 <= g[0] <= x1 and y0 <= g[1] <= y1 and reaches(g, x, y, radius)]


class Music:
    """FO4 music types, tracks and music regions for FNV's, each written once, through a cell builder."""

    def __init__(self, builder):
        """Read the source's media sets, controllers, worldspace music, default music and audio markers, and the
        export's music types."""
        self.builder, self.made, self.tracks, self.scored = builder, {}, {}, set()
        self.switches, self.lists = MusicMarkers(builder), {}
        walked = [(r.sig, r.form_id, list(subrecords(r.body))) for r, _ in source_walk(b'MSET', b'ALOC', b'WRLD', b'DOBJ')]
        self.fnv = {fid: subs for sig, fid, subs in walked if sig in (b'MSET', b'ALOC')}
        self.worlds = {fid: _form(dict(subs).get(b'ZNAM', b''), 0) for sig, fid, subs in walked if sig == b'WRLD'}
        self.default = next((_form(dict(subs).get(b'DATA', b''), DEFAULT_MUSIC_SLOT)
                             for sig, _, subs in walked if sig == b'DOBJ'), 0)
        self.musc = {int(r['FormID'], 16): r for r in export_records(builder.export_dir, 'MUSC')}
        self.markers = {}
        for rec, stack in source_walk(b'REFR'):
            subs = dict(subrecords(rec.body))
            if b'MMRK' in subs and b'CNAM' in subs and struct.unpack('<I', subs[b'NAME'])[0] == AUDIO_MARKER:
                x, y = struct.unpack_from('<2f', subs[b'DATA'])
                radius = struct.unpack('<f', subs[b'XRDS'])[0] if b'XRDS' in subs else 0.0
                self.switches.takes(rec, subs, stack)
                self.markers.setdefault(_cell_of(stack), []).append(
                    (rec.form_id, x, y, radius, struct.unpack('<I', subs[b'CNAM'])[0]))

    def silence(self) -> int:
        """The silent music type, written once."""
        if 'silence' not in self.made:
            track = self._track('silence', SILENT, '', b'')
            self.made['silence'] = self._musc(self.builder.writer.derive_formid(MUSIC_SITE, 'silence'),
                                              'FNV_MusicSilence', [track])
        return self.made['silence']

    def interior(self, fnv_cell: int, xcmo: int) -> bytes:
        """FNV interior `fnv_cell`'s XCMO: its audio marker's music, else MUSC `xcmo`'s."""
        markers = self.markers.get(fnv_cell)
        music = self.controller(markers[0][4]) if markers else self.music_type(xcmo)
        return R.pack_u32('XCMO', music)

    def music_type(self, fnv: int) -> int:
        """MUSC `fnv`'s FO4 music type: its file, or each file of its folder in turn (_files); silence for none."""
        rec = self.musc.get(fnv, {})
        files = self._files(rec.get('FNAM.FileName', ''))
        if not files:
            return self.silence()
        if fnv not in self.made:
            tracks = [self._file_track(file, ()) for file in files]
            self.made[fnv] = self._musc(self.builder.fnv_id(fnv), f'FNV_{rec["EditorID"]}', tracks)
        return self.made[fnv]

    def world(self, fnv: int) -> int:
        """Worldspace `fnv`'s music: its ZNAM's, else the default music's."""
        return self.music_type(self.worlds.get(fnv) or self.default)

    def played(self, name: str) -> 'int | None':
        """The music type PlayMusic plays for FNV MUSC `name` (any case): one of its files, or its folder's, once
        over the cell's music; None for another name, or one with no file the game ships (1NoMusic's silence).
        See: docs/fork/fo4_plan_closing_drift.md#g17
        """
        rec = next((r for r in self.musc.values() if r.get('EditorID', '').lower() == name.lower()), {})
        key = f'played {name.lower()}'
        files = self._files(rec.get('FNAM.FileName', ''))
        if files and key not in self.made:
            fid = self.builder.writer.derive_formid(PLAYED_SITE, name.lower())
            tracks = [self._file_track(file, ()) for file in files]
            self.made[key] = self._musc(fid, f'FNV_{rec["EditorID"]}Played', tracks, PLAYED_FLAGS, PLAYED_PRIORITY, 0.0)
        return self.made.get(key)

    def _files(self, name: str) -> list:
        """The shipped music files FNV name `name` gives: itself, or a folder's; [] for none."""
        path = export_file(self.builder.export_dir, 'music', name.replace('\\', '/').rstrip('/'))
        if not name or not path.exists():
            return []
        return sorted(name + p.name.lower() for p in path.iterdir()) if path.is_dir() else [name]

    def _sets(self, fnv: int, tag: bytes) -> tuple:
        """FNV ALOC `fnv`'s media sets listed under `tag`."""
        return tuple(struct.unpack('<I', v)[0] for t, v in self.fnv.get(fnv, ()) if t == tag)

    def chosen(self, fnv: int) -> tuple:
        """The media sets FNV ALOC `fnv` plays with none of its faction near (NAM1's low bits: a SET_TAGS index, 5
        none), else its location sets, else its neutral ones.
        """
        flags = dict(self.fnv.get(fnv, ())).get(b'NAM1', b'\xff' * 4)
        tags = SET_TAGS[flags[0] & NONE_NEAR:][:1]
        return next((s for s in (self._sets(fnv, t) for t in (*tags, SET_TAGS[4], SET_TAGS[0])) if s), ())

    def standing(self, fnv: int) -> list:
        """[(media sets, ((operator, reaction) tests), faction)] of FNV ALOC `fnv`: each reaction's list that differs
        from the chosen one under its reaction, the chosen one under none of those.
        See: docs/fork/fo4_pipeline.md#music-standing
        """
        base, faction = self.chosen(fnv), dict(self.fnv.get(fnv, ())).get(b'RNAM')
        faction = self.builder.factions.get(struct.unpack('<I', faction)[0], 0) if faction else 0
        lists = {n: self._sets(fnv, SET_TAGS[n]) for n in REACTIONS} if faction else {}
        own = {n: sets for n, sets in lists.items() if sets and sets != base}
        rows = [(base, tuple((NOT_EQUAL, n) for n in own), faction)] if base else []
        return rows + [(sets, ((EQUAL, n),), faction) for n, sets in own.items()]

    def boundaries(self, fnv: int) -> list:
        """The boundaries of FNV ALOC `fnv`'s zones, widest first: the whole zone and its sets' enabled layers'."""
        found = {WHOLE}
        for sets, _, _ in self.standing(fnv):
            for subs in (dict(self.fnv.get(s, ())) for s in sets):
                found.update(b for day in LAYERS for _, b in self._enabled(subs, day))
        return sorted((b for b in found if 0 < b <= WHOLE), reverse=True)

    def controller(self, fnv: int, inside: float = WHOLE) -> int:
        """FNV ALOC `fnv`'s music within boundary `inside`, written once; silence when it has no track."""
        rows = self.standing(fnv)
        if inside == WHOLE and len(rows) == 1 and len(rows[0][0]) == 1:
            return self.media_set(rows[0][0][0])
        key = (tuple(rows), inside)
        if key not in self.made:
            tracks = [t for sets, tests, faction in rows for s in sets for t in self._set_tracks(s, inside, tests, faction)]
            tracks = list(dict.fromkeys(tracks))
            self.made[key] = self._musc(self.builder.writer.derive_formid(MUSIC_SITE, f'{fnv:08X} {inside:g}'),
                                        f'FNV_Music{fnv & 0xFFFFFF:06X}_{inside:g}', tracks) if tracks else self.silence()
        return self.made[key]

    def media_set(self, fnv: int) -> int:
        """FNV MSET `fnv`'s FO4 music type, written once (module docstring); silence when it has no track."""
        if fnv not in self.made:
            tracks = self._set_tracks(fnv, WHOLE, (), 0)
            edid = 'FNV_' + dict(self.fnv.get(fnv, ())).get(b'EDID', b'').rstrip(b'\0').decode('cp1252')
            self.made[fnv] = self._musc(self.builder.fnv_id(fnv), edid, tracks) if tracks else self.silence()
        return self.made[fnv]

    def _set_tracks(self, fnv: int, inside: float, tests: tuple, faction: int) -> list:
        """The tracks of media set `fnv` within boundary `inside`, under reaction `tests` of `faction`: a location
        set's stem by day and by night, a dungeon set's explore loop."""
        subs = dict(self.fnv.get(fnv, ()))
        kind = struct.unpack('<i', subs[b'NAM1'])[0] if b'NAM1' in subs else -1
        rows = [(_name(subs, EXPLORE), ())] if kind == DUNGEON else [
            (self._stem(subs, day, inside), when) for day, when in zip(LAYERS, (DAY, NIGHT))] if kind == LOCATION else []
        return [self._file_track(name, when, tests, faction) for name, when in rows if name]

    @staticmethod
    def _enabled(subs: dict, layers: tuple) -> list:
        """[(file, boundary)] of a location set's enabled `layers` with a file."""
        flags = subs.get(b'PNAM', b'\0')[0]
        rows = [(_name(subs, file), tag) for file, tag, flag in layers if flags & flag]
        return [(file, round(struct.unpack('<f', subs[tag])[0], 3) if tag in subs else WHOLE) for file, tag in rows if file]

    def _stem(self, subs: dict, layers: tuple, inside: float) -> str:
        """The file a location set plays just inside boundary `inside`; '': none."""
        reaching = [(boundary, file) for file, boundary in self._enabled(subs, layers) if boundary >= inside]
        return min(reaching, key=lambda row: row[0])[1] if reaching else ''

    def _file_track(self, name: str, when: tuple, tests: tuple = (), faction: int = 0) -> int:
        """The single track playing FNV music file `name` (under Data\\Music) at hours `when`, under reaction `tests` of
        FO4 `faction` (none when it is 0)."""
        tests = tests if faction else ()
        player = ENGINE_FACTIONS[PLAYER_FACTION]
        conditions = b''.join(R.pack_ctda(op, float(n), C.FO4.index(REACTION_TEST), faction, player) for op, n in tests)
        conditions += b''.join(R.pack_ctda(op, hour, C.FO4.index('GetCurrentTime')) for op, hour in when)
        stem = name.rsplit('.', 1)[0].replace('/', '\\')
        source = export_file(self.builder.export_dir, 'music', name.replace('\\', '/'))
        self.builder.sounds.jobs.append((source, self.builder.data_dir / 'Music' / 'FNV' / f'{stem}.xwm', None))
        key = f'{stem}|{when}' + (f'|{tests}|{faction & 0xFFFFFF:06X}' if tests else '')
        return self._track(key, SINGLE, f'data\\Music\\FNV\\{stem}.wav', conditions)

    def _track(self, key: str, kind: int, path: str, conditions: bytes) -> int:
        """A MUST of type `kind` playing `path` ('' for none) under `conditions` (CTDAs), written once per `key`."""
        if key not in self.tracks:
            fid = self.builder.writer.derive_formid(TRACK_SITE, key)
            edid = f'FNV_Track_{fid & 0xFFFFFF:06X}'
            subs = pack_subrecord('EDID', edid.encode() + b'\0') + R.pack_u32('CNAM', kind)
            subs += pack_subrecord('ANAM', path.encode('cp1252') + b'\0') if path else b''
            subs += R.pack_u32('CITC', len(conditions) // CTDA_SIZE) + conditions if conditions else b''
            self.builder.writer.add_record('MUST', pack_fo4_record('MUST', fid, 0, subs))
            self.builder.counts['music tracks'] += 1
            self.tracks[key] = fid
        return self.tracks[key]

    def _musc(self, fid: int, edid: str, tracks: list, flags: int = MUSC_FLAGS, priority: int = PRIORITY,
              fade: float = FADE) -> int:
        """Write a music type `edid` of `tracks` on `fid`; `fid`."""
        subs = pack_subrecord('EDID', edid.encode('cp1252') + b'\0') + R.pack_u32('FNAM', flags)
        subs += pack_subrecord('PNAM', struct.pack('<HH', priority, 0)) + pack_subrecord('WNAM', struct.pack('<f', fade))
        subs += pack_subrecord('TNAM', struct.pack(f'<{len(tracks)}I', *tracks))
        self.lists[fid] = tracks
        self.builder.writer.add_record('MUSC', pack_fo4_record('MUSC', fid, 0, subs))
        self.builder.counts['music types'] += 1
        return fid

    def copy_of(self, music: int, site: str, key: str, priority: int) -> int:
        """A copy of music type `music` at `priority`, keyed `site` and `key`."""
        return self._musc(self.builder.writer.derive_formid(site, key), f'FNV_MusicMarker{key.replace(" ", "_")}',
                          self.lists[music], priority=priority)

    def zones(self, world: int, persistent_cell: int, cells: dict) -> dict:
        """{FNV cell: [FO4 music regions]} of exterior `cells` {grid: FNV cell} of FO4 worldspace `world`, each
        outdoor audio marker written as a music region; persistent ones (in `persistent_cell`) by position. A switched
        one (music_markers) is none, and a master's region of it shrinks to nothing."""
        markers = [m for c in (*cells.values(), persistent_cell) for m in self.markers.get(c, [])
                   if reached(cells, *m[1:4])]
        for marker in (m for m in markers if m[0] in self.switches.refs):
            shapes = self._rings(*marker)
            for key, (x, y, _), music in shapes if self.switches.add(self, world, marker[0], shapes) else ():
                self._zone(world, key, (x, y, 1.0), music, BASE_PRIORITY)
        markers = [m for m in markers if m[0] not in self.switches.refs]
        rings = sorted((ring for m in markers for ring in self._rings(*m)), key=lambda ring: -ring[1][2])
        out = {}
        for (key, circle, music), priority in zip(rings, ranks([ring[1] for ring in rings])):
            region, near = self._zone(world, key, circle, music, priority), [cells[g] for g in reached(cells, *circle)]
            self.scored.update(near if music != self.silence() else ())
            for cell in near:
                out.setdefault(cell, []).append(region)
        return out

    def _rings(self, ref: int, x: float, y: float, radius: float, aloc: int) -> list:
        """[(key, circle, music)] of audio marker `ref`'s zones, widest first: one per boundary of its controller
        whose music changes there. A boundary is a share of the radius squared."""
        out = []
        for inside in self.boundaries(aloc):
            music = self.controller(aloc, inside)
            if not out or music != out[-1][2]:
                key = f'{ref:08X}' if inside == WHOLE else f'{ref:08X} {inside:g}'
                out.append((key, (x, y, radius * math.sqrt(inside / WHOLE)), music))
        return out

    def _zone(self, world: int, key: str, circle: tuple, music: int, priority: int) -> int:
        """Write the music region of audio marker zone `key`: `circle` (x, y, radius) playing `music`; its FormID."""
        fid = self.builder.writer.derive_formid(ZONE_SITE, key)
        subs = pack_subrecord('EDID', f'FNV_MusicZone{key.replace(" ", "_")}'.encode() + b'\0') + R.pack_u32('RCLR', 0x00C80F0A)
        subs += R.pack_u32('WNAM', world) + R.pack_u32('RPLI', 0) + pack_subrecord('RPLD', polygon(*circle))
        subs += pack_subrecord('RDAT', struct.pack('<IBB2x', SOUND, 1, min(priority, 255))) + R.pack_u32('RDMO', music)
        self.builder.writer.add_record('REGN', pack_fo4_record('REGN', fid, 0, subs))
        self.builder.counts['music regions'] += 1
        return fid
