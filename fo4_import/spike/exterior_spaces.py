"""FNV acoustic spaces of exterior cells (CELL XCAS) as Fallout 4 regions: their loops, sounds and incidental music.

FO4 gives acoustic spaces to interiors only and outdoors plays region
sounds, looping beds among them under time-of-day conditions (vanilla's
AMBExtFoothillsBedA01LP by day, A02LP by night, chance 1). So the exterior
cells of a worldspace sharing an FNV space (17,112 in FalloutNV.esm) list a
region of their squares with the space's loops (acoustics.beds) and the
sounds of the region it names (RDAT).

A region's incidental music (RDSI, a media set) is a day and a night sound
FNV plays at random intervals where no audio marker's music plays. The cells
whose own region (XCLR), else their space's, names one, and which no music
zone reaches, list a region of it: each sound under its hours, its chance
one over FNV's mean interval in seconds.

The cells one region gives battle music (battle_music) list a region of its
own playing the worldspace's music, so a fight there plays that region's.

See: docs/fork/fo4_pipeline.md#exterior-spaces
"""

import struct

from fo4_import.base.install import source_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.acoustics import PERIODS, acoustics_of
from fo4_import.spike.music import CELL_UNITS, SOUND
from fo4_import.spike.records import pack_u32
from fo4_import.spike.regions import regions_of, sound_entry
from fo4_import.spike.sounds import ONE_SHOT_TEMPLATE, within
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: ledger sites, keyed with the worldspace: a space's region (an ASPC), an incidental one (MSET), a battle one (REGN).
SPACE_SITE, INCIDENTAL_SITE, BATTLE_SITE = 'FNV acoustic region', 'FNV incidental region', 'FNV battle region'
#: A region's priority (FNV's default for a sound entry) and its map color.
PRIORITY, COLOR = 50, 0x00A0C80F
#: An incidental set's sound and its least and most seconds between plays, by day (first) and by night.
INCIDENTAL = ((b'HNAM', b'DNAM', b'FNAM'), (b'INAM', b'ENAM', b'GNAM'))
#: The hours an incidental set's day and night sounds play: FNV's sunrise start to its sunset end, and the rest.
HOURS = ((PERIODS[0], PERIODS[3]), (PERIODS[3], PERIODS[0]))


def squares(grids: list) -> bytes:
    """RPLI and RPLD pairs covering exterior cells `grids`, each run of cells along x a rectangle."""
    out, left = b'', sorted(set(grids), key=lambda g: (g[1], g[0]))
    while left:
        x, y = left.pop(0)
        end = x + 1
        while left and left[0] == (end, y):
            left.pop(0)
            end += 1
        corners = ((x, y), (end, y), (end, y + 1), (x, y + 1))
        points = b''.join(struct.pack('<2f', cx * CELL_UNITS, cy * CELL_UNITS) for cx, cy in corners)
        out += pack_u32('RPLI', 0) + pack_subrecord('RPLD', points)
    return out


class ExteriorSpaces:
    """The regions of one worldspace's acoustic spaces and incidental music, written through a cell builder."""

    def __init__(self, builder, world: int, cells: dict):
        """`world`: the FO4 worldspace; `cells`: {grid: FNV cell FormID}."""
        self.builder, self.world, self.cells = builder, world, cells
        self.spaces, self.regions = acoustics_of(builder), regions_of(builder)
        self.sets = {r.form_id: dict(subrecords(r.body)) for r, _ in source_walk(b'MSET')}
        self.incidental = {}
        for rec, _ in source_walk(b'REGN'):
            subs = dict(subrecords(rec.body))
            if b'RDSI' in subs:
                self.incidental[rec.form_id] = struct.unpack('<I', subs[b'RDSI'])[0]

    def by_cell(self, music, source: int) -> dict:
        """{FNV cell: [its regions]} of FNV worldspace `source`, written; `music`: its Music, the zones written."""
        out = {}
        for space, grids in self._grouped(lambda cell: self.spaces.outside.get(cell)).items():
            self._list(out, grids, self._space(space, grids) if space in self.spaces.fnv else 0)
        quiet = self._grouped(lambda cell: self._set_of(cell) if cell not in music.scored else 0)
        for media_set, grids in quiet.items():
            self._list(out, grids, self._incidental(media_set, grids))
        for region, grids in self._grouped(music.battles.region).items():
            plays = pack_u32('RDMO', music.world(source, region))
            self._list(out, grids, self._region(BATTLE_SITE, region, f'FNV_Battle{region & 0xFFFFFF:06X}', grids, plays))
        return out

    def _grouped(self, key) -> dict:
        """{key(FNV cell): its grids} of the cells with a key."""
        out = {}
        for grid, cell in self.cells.items():
            found = key(cell)
            if found:
                out.setdefault(found, []).append(grid)
        return out

    def _list(self, out: dict, grids: list, region: int) -> None:
        """Add `region` (0: none) to the cells at `grids` in `out`."""
        for grid in grids if region else ():
            out.setdefault(self.cells[grid], []).append(region)

    def _set_of(self, cell: int) -> int:
        """The incidental media set of FNV cell `cell`, its own regions' first; 0: none."""
        return next((self.incidental[r] for r in self.spaces.regions_at(cell) if r in self.incidental), 0)

    def _space(self, space: int, grids: list) -> int:
        """Write the region of FNV ASPC `space` over `grids`; its FormID, 0 when it plays nothing."""
        entries = [sound_entry(bed, 1.0) for bed in self.spaces.beds(space)]
        for tag, data in self.regions.fnv.get(self.spaces.named(space), ()):
            entries += self.regions.entries(data) if tag == b'RDSD' else []
        edid = dict(self.spaces.fnv[space])[b'EDID'].rstrip(b'\0').decode('cp1252')
        return self._region(SPACE_SITE, space, f'FNV_Space{edid}', grids, _sounds(entries))

    def _incidental(self, media_set: int, grids: list) -> int:
        """Write the region of incidental media set `media_set` over `grids`; its FormID, 0 when it plays nothing."""
        subs, entries = self.sets.get(media_set, {}), []
        for (tag, least, most), hours in zip(INCIDENTAL, HOURS):
            sound = struct.unpack('<I', subs[tag])[0] if tag in subs else 0
            made = self.builder.sounds.around(sound, f'MSET {media_set:08X} {hours[0]:g}',
                                              f'FNV_Incidental{media_set & 0xFFFFFF:06X}_{hours[0]:g}', within(*hours),
                                              ONE_SHOT_TEMPLATE)
            seconds = sum(struct.unpack('<f', subs[t])[0] for t in (least, most)) / 2 if made else 0.0
            entries += [sound_entry(made, 1.0 / max(seconds, 1.0))] if made else []
        edid = f'FNV_Incidental{media_set & 0xFFFFFF:06X}'
        return self._region(INCIDENTAL_SITE, media_set, edid, grids, _sounds(entries))

    def _region(self, site: str, source: int, edid: str, grids: list, plays: bytes) -> int:
        """Write region `edid` of FNV `source` over `grids`, whose sound entry `plays`; its FormID, 0 for nothing."""
        if not plays:
            return 0
        fid = self.builder.writer.derive_formid(site, f'{source:08X} {self.world & 0xFFFFFF:06X}')
        subs = pack_subrecord('EDID', f'{edid}_{self.world & 0xFFFFFF:06X}'.encode() + b'\0') + pack_u32('RCLR', COLOR)
        subs += pack_u32('WNAM', self.world) + squares(grids)
        subs += pack_subrecord('RDAT', struct.pack('<IBB2x', SOUND, 0, PRIORITY)) + plays
        self.builder.writer.add_record('REGN', pack_fo4_record('REGN', fid, 0, subs))
        self.builder.counts[f'{site.removeprefix("FNV ")}s'] += 1
        return fid


def _sounds(entries: list) -> bytes:
    """The RDSA of `entries` (regions.sound_entry); b'' for none."""
    return pack_subrecord('RDSA', b''.join(entries)) if entries else b''
