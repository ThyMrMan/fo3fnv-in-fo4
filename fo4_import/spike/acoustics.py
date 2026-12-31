"""FNV interior acoustic spaces (ASPC, a cell's XCAS) as Fallout 4's: a looping sound, region sounds, reverb.

FNV's ASPC holds four loops by time of day (SNAM: dawn or default,
afternoon, dusk, night), a walla sound, the region whose sounds play inside
(RDAT) and an environment type (ANAM, an EAX preset); FO4's holds one loop
(SNAM, a sound descriptor), the region (RDAT), a reverb record (BNAM), the
interior flag (XTRI) and weather attenuation (WNAM). A space takes FNV's
loop, or a compound of its loops each under its time of day (beds), its
region (regions, without a worldspace when FNV gives none) and its preset's
own reverb (reverbs). FO4 gives acoustic spaces only to interiors (282 of
Fallout4.esm's cells, no exterior), so an exterior cell's space becomes
regions instead (exterior_spaces). Spaces and cell XCAS are read from
FalloutNV.esm (the export has neither).

See: docs/fork/fo4_pipeline.md#acoustic-spaces
"""

import struct

from fo4_import.base.install import source_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike import conditions as C
from fo4_import.spike.records import pack_ctda, pack_u32
from fo4_import.spike.reverbs import Reverbs
from fo4_import.spike.regions import regions_of
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: The hours FNV's default climate (NVDefaultClimate) starts dawn, day, dusk and night, an ASPC's four loops.
PERIODS = (6.0, 8.0, 18.0, 20.0)
#: ledger site of a space's compound of loops (key: the FNV ASPC).
BEDS_SITE = 'FNV acoustic beds'
#: Condition operators: at least, less than, and the OR flag.
AT_LEAST, LESS, OR = 0x60, 0x80, 0x01
#: FNV environment type (ASPC ANAM) -> the Fallout4.esm REVB whose class its own takes; outdoor types have none.
REVERBS = {
    1: 'DefaultReverb', 2: 'IntGenericAReverb', 3: 'IntFakeWoodSmall', 4: 'IntRoomWoodMediumReverb',
    5: 'IntRoomStoneMediumReverb', 6: 'IntRoomWoodRoomsReverb', 7: 'IntRoomStoneMediumReverb',
    8: 'IntRoomStoneLargeReverb', 9: 'IntRoomStoneLargeExtraReverb', 10: 'IntCaveAReverb', 11: 'IntCaveLargeReverb',
    12: 'IntIndustrialLargeExtraReverb', 13: 'IntFakeWoodMedium', 14: 'IntGenericBReverb', 15: 'IntRoomStoneNarrow',
    23: 'IntCaveSewerPipeReverb', 24: 'Underwater', 25: 'IntVaultGenericRoomSmallReverb',
    26: 'IntVaultGenericRoomMediumReverb', 27: 'IntVaultGenericRoomLargeReverb', 28: 'IntIndustrialMediumReverb',
    29: 'IntIndustrialLargeReverb', 30: 'IntFakeMetalMedium',
}


def spans(loops: list) -> list:
    """[(loop, first hour, last hour)] of an ASPC's loops by period (PERIODS), a period without one playing the
    default (first), neighbours alike joined; one span (loop, 0, 0) when a single loop plays all day; [] for none."""
    full = [loop or loops[0] for loop in (loops + [0] * 4)[:4]] if loops else []
    if len(set(full)) < 2:
        return [(full[0], 0.0, 0.0)] if full and full[0] else []
    first = next(i for i in range(4) if full[i] != full[i - 1])
    out = []
    for i in (*range(first, 4), *range(first)):
        ends = PERIODS[(i + 1) % 4]
        if out and out[-1][0] == full[i]:
            out[-1] = (full[i], out[-1][1], ends)
        else:
            out.append((full[i], PERIODS[i], ends))
    return [span for span in out if span[0]]


def within(first: float, last: float) -> bytes:
    """CTDAs passing from hour `first` to `last`, across midnight when `last` is the smaller; b'' for all day."""
    if first == last:
        return b''
    flag, time = OR if last < first else 0, C.FO4.index('GetCurrentTime')
    return pack_ctda(AT_LEAST | flag, first, time) + pack_ctda(LESS | flag, last, time)


def acoustics_of(builder) -> 'AcousticSpaces':
    """`builder`'s AcousticSpaces, made on first use."""
    builder.acoustics = builder.acoustics or AcousticSpaces(builder)
    return builder.acoustics


class AcousticSpaces:
    """FO4 ASPCs for FNV's, written once each, and the XCAS of FNV interiors."""

    def __init__(self, builder):
        """Read FalloutNV.esm's acoustic spaces and its interiors' XCAS, and Fallout4.esm's reverbs."""
        self.builder, self.made, self.reverbs, self.bedded = builder, {}, Reverbs(builder), {}
        self.fnv = {rec.form_id: list(subrecords(rec.body)) for rec, _ in source_walk(b'ASPC')}
        self.cells, self.outside = {}, {}
        for rec, _ in source_walk(b'CELL'):
            subs = dict(subrecords(rec.body))
            if b'XCAS' in subs:
                cells = self.outside if b'XCLC' in subs else self.cells
                cells[rec.form_id] = struct.unpack('<I', subs[b'XCAS'])[0]
        self.classes = {(first_sub(r.body, b'EDID') or b'').rstrip(b'\0').decode(): struct.unpack(
            '<I', first_sub(r.body, b'ANAM'))[0] for r, _ in walk(builder.fo4, b'REVB')}

    def named(self, fnv: int) -> int:
        """The FNV region ASPC `fnv` names; 0 for none."""
        subs = dict(self.fnv.get(fnv, ()))
        return struct.unpack('<I', subs[b'RDAT'])[0] if b'RDAT' in subs else 0

    def regions_at(self, fnv_cell: int) -> tuple:
        """The FNV regions `fnv_cell` lists, then the one its space names (or 0)."""
        space = self.cells.get(fnv_cell) or self.outside.get(fnv_cell, 0)
        return (*regions_of(self.builder).lists.get(fnv_cell, ()), self.named(space))

    def xcas(self, fnv_cell: int) -> bytes:
        """FNV interior `fnv_cell`'s XCAS as FO4's (b'': none)."""
        space = self.space(self.cells[fnv_cell]) if fnv_cell in self.cells else 0
        return pack_u32('XCAS', space) if space else b''

    def space(self, fnv: int) -> int:
        """FNV ASPC `fnv`'s FO4 ASPC, written once (0: not in FalloutNV.esm)."""
        if fnv not in self.made:
            self.made[fnv] = self._make(fnv) if fnv in self.fnv else 0
        return self.made[fnv]

    def beds(self, fnv: int) -> list:
        """FNV ASPC `fnv`'s loops as descriptors, each under its time of day (spans), written once."""
        if fnv not in self.bedded:
            edid = dict(self.fnv[fnv])[b'EDID'].rstrip(b'\0').decode('cp1252')
            rows = spans(self.loops(fnv))
            made = [self.builder.sounds.around(loop, f'ASPC {fnv:08X} {first:g}', f'FNV_{edid}Bed{first:g}', within(first, last))
                    for loop, first, last in rows]
            self.bedded[fnv] = [m for m in made if m]
        return self.bedded[fnv]

    def loops(self, fnv: int) -> list:
        """FNV ASPC `fnv`'s loop SOUNs by period (0: none)."""
        return [struct.unpack('<I', v)[0] for t, v in self.fnv[fnv] if t == b'SNAM'][:4]

    def _loop(self, fnv: int) -> int:
        """The FO4 loop of FNV ASPC `fnv`: its one loop, or a compound of its beds; 0 for none."""
        rows = spans(self.loops(fnv))
        if len(rows) < 2:
            return self.builder.sounds.descriptor(rows[0][0]) if rows else 0
        edid = dict(self.fnv[fnv])[b'EDID'].rstrip(b'\0').decode('cp1252')
        self.builder.counts['acoustic spaces with loops by time of day'] += 1
        fid = self.builder.writer.derive_formid(BEDS_SITE, f'{fnv:08X}')
        self.builder.sounds.compound(fid, f'FNV_{edid}Beds', self.beds(fnv))
        return fid

    def _reverb(self, environment: int) -> int:
        """The FO4 reverb of FNV environment type `environment`; 0 for none."""
        return self.reverbs.reverb(environment, self.classes.get(REVERBS.get(environment, ''), 0))

    def _make(self, fnv: int) -> int:
        """Write FNV ASPC `fnv` as FO4's (module docstring); its FormID."""
        subs = self.fnv[fnv]
        found = dict(subs)
        loop = self._loop(fnv)
        region = self.named(fnv)
        region = regions_of(self.builder).region(region) if region in regions_of(self.builder).fnv else 0
        reverb = self._reverb(struct.unpack('<I', found[b'ANAM'])[0] if b'ANAM' in found else 0)
        body = pack_subrecord('EDID', b'FNV_' + found[b'EDID']) + pack_subrecord('OBND', found[b'OBND'])
        body += (pack_u32('SNAM', loop) if loop else b'') + (pack_u32('RDAT', region) if region else b'')
        body += (pack_u32('BNAM', reverb) if reverb else b'') + pack_subrecord('XTRI', b'\x01')
        body += pack_subrecord('WNAM', struct.pack('<H', 0))
        fid = self.builder.fnv_id(fnv)
        self.builder.writer.add_record('ASPC', pack_fo4_record('ASPC', fid, 0, body))
        self.builder.counts['acoustic spaces'] += 1
        return fid
