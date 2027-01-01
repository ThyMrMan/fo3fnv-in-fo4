"""FNV radioactive references (XRAD) as Fallout 4's: a hazard of FNV's own rate and radius placed where one stands.

FNV gives a reference a radiation rate (XRAD, rads a second) over its radius
(XRDS). FO4 has no such field: it places hazards (PHZD), 981 in
Fallout4.esm, nearly all its generic RadiationHazard<grade><radius>, whose
spells raise the same 0 to 1000 rads by 10, 30 or 60 a second. Each FNV
(rate, radius) pair becomes a copy of TEMPLATE: its radius in feet
(UNITS_PER_FOOT) with the template's taper scaled, its spell a copy at FNV's
rate (a ghoul's heal keeps vanilla's tenth of it). One is placed at each
radioactive reference, persistent and initially disabled as it is. An
explosion that radiates leaves one with a lifetime (Hazards.blast). XRAD, XRDS
and EXPL's radiation are read from the source plugin.

See: docs/fork/fo4_pipeline.md#radiation
See: docs/fork/fo4_pipeline.md#explosion-remains
"""

import functools
import struct

from fo4_import.base.install import source_walk
from fo4_import.base.strings import as_text
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike import records as R
from fo4_import.spike.placement import place, starts_disabled
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: The Fallout4.esm hazard every one copies, and the spell its DNAM names.
TEMPLATE, SPELL_TEMPLATE = 'RadiationHazardLight256', 'RadiationHazardLight'
#: A hazard's radius unit (feet) in game units, as RadiationHazard*256 to 2048 hold 12 to 96.
UNITS_PER_FOOT = 256 / 12
#: A radioactive reference's radius when FNV gives none (the smallest vanilla hazard's).
DEFAULT_RADIUS = 256.0
#: Byte offsets in HAZD DNAM: radius, lifetime, spell, the taper's full-effect radius.
RADIUS_AT, LIFE_AT, SPELL_AT, FULL_AT = 4, 8, 24, 40
#: Byte offset in FNV EXPL DATA of its radiation: rads a second, seconds they take to fade, radius (floats in a row).
BLAST_AT = 36
#: ledger sites: a placed hazard (key: the FNV reference), a hazard (key: rate, radius, seconds), its spell (key: rate).
HAZARD_SITE, BASE_SITE, SPELL_SITE = 'FNV radiation hazard', 'FNV radiation hazard base', 'FNV radiation hazard spell'


@functools.cache
def radioactive() -> dict:
    """{FNV reference FormID: (rads a second, radius or None)} of FalloutNV.esm's references with XRAD."""
    out = {}
    for rec, _ in source_walk(b'REFR'):
        subs = dict(subrecords(rec.body))
        if b'XRAD' in subs:
            radius = struct.unpack('<f', subs[b'XRDS'])[0] if b'XRDS' in subs else None
            out[rec.form_id] = (struct.unpack('<f', subs[b'XRAD'])[0], radius)
    return out


@functools.cache
def blasts() -> dict:
    """{FNV explosion FormID: (rads a second at first, seconds they take to fade to none, radius)} of those with all."""
    out = {}
    for rec, _ in source_walk(b'EXPL'):
        data = rec.sub(b'DATA') or b''
        found = struct.unpack_from('<3f', data, BLAST_AT) if len(data) >= BLAST_AT + 12 else (0.0,)
        if min(found) > 0:
            out[rec.form_id] = found
    return out


def named(fo4: bytes, sig: bytes, edid: str) -> tuple:
    """(FormID, [(tag, data)]) of Fallout4.esm's `sig` record named `edid`."""
    name = edid.encode() + b'\0'
    rows = ((r.form_id, list(subrecords(r.body))) for r, _ in walk(fo4, sig))
    return next(row for row in rows if row[1][0] == (b'EDID', name))


def spell_at(subs: list, edid: str, fits: list) -> bytes:
    """Spell `subs` [(tag, data)] as `edid`, its effects in order at `fits` (magnitude, seconds)."""
    out, left = b'', list(fits)
    for tag, data in subs:
        if tag == b'EDID':
            data = edid.encode() + b'\0'
        elif tag == b'EFIT':
            magnitude, seconds = left.pop(0)
            data = struct.pack('<f', magnitude) + data[4:8] + struct.pack('<I', seconds)
        out += pack_subrecord(tag.decode(), as_text(tag, data))
    return out


class Hazards:
    """FO4 hazards and their spells for FNV rates, radii and lifetimes, written once each through a cell builder."""

    def __init__(self, builder):
        """Read Fallout4.esm's templates."""
        self.builder, self.made, self.spells = builder, {}, {}
        self.hazard, self.spell = named(builder.fo4, b'HAZD', TEMPLATE)[1], named(builder.fo4, b'SPEL', SPELL_TEMPLATE)[1]
        self.fits = [struct.unpack('<f4xI', data) for tag, data in self.spell if tag == b'EFIT']

    def of(self, rate: float, radius: 'float | None', seconds: float = 0.0) -> int:
        """The hazard of `rate` rads a second over `radius` game units for `seconds` (0: for good), written once."""
        key = (rate, radius or DEFAULT_RADIUS, seconds)
        if key not in self.made:
            self.made[key] = self._write(*key)
        return self.made[key]

    def blast(self, fnv: int) -> int:
        """The hazard FNV explosion `fnv` leaves, at its mean rate; 0 for none."""
        rate, seconds, radius = blasts().get(fnv, (0.0, 0.0, 0.0))
        return self.of(rate / 2, radius, seconds) if rate else 0

    def _write(self, rate: float, radius: float, seconds: float) -> int:
        """Write the hazard of `rate` over `radius` for `seconds`; its FormID."""
        key = f'{rate:g} {radius:g}' + (f' {seconds:g}s' if seconds else '')
        fid = self.builder.writer.derive_formid(BASE_SITE, key)
        subs = b''
        for tag, data in self.hazard:
            if tag == b'EDID':
                data = f'FNV_Radiation{fid & 0xFFFFFF:06X}'.encode() + b'\0'
            elif tag == b'DNAM':
                data = self._data(bytearray(data), rate, radius, seconds)
            subs += pack_subrecord(tag.decode(), as_text(tag, data))
        self.builder.writer.add_record('HAZD', pack_fo4_record('HAZD', fid, 0, subs))
        self.builder.counts['radiation hazard bases'] += 1
        return fid

    def _data(self, dnam: bytearray, rate: float, radius: float, seconds: float) -> bytes:
        """Template DNAM `dnam` at `rate`, `radius` and `seconds`, its taper starting at the same share of the radius."""
        full = struct.unpack_from('<f', dnam, FULL_AT)[0] / struct.unpack_from('<f', dnam, RADIUS_AT)[0]
        feet = radius / UNITS_PER_FOOT
        struct.pack_into('<2f', dnam, RADIUS_AT, feet, seconds)
        struct.pack_into('<I', dnam, SPELL_AT, self._spell(rate))
        struct.pack_into('<f', dnam, FULL_AT, feet * full)
        return bytes(dnam)

    def _spell(self, rate: float) -> int:
        """The hazard spell of `rate` rads a second, written once."""
        if rate not in self.spells:
            fid = self.spells[rate] = self.builder.writer.derive_formid(SPELL_SITE, f'{rate:g}')
            scale = rate / self.fits[0][0]
            body = spell_at(self.spell, f'FNV_RadiationSpell{fid & 0xFFFFFF:06X}',
                            [(magnitude * scale, seconds) for magnitude, seconds in self.fits])
            self.builder.writer.add_record('SPEL', pack_fo4_record('SPEL', fid, 0, body))
        return self.spells[rate]


def hazards_of(builder) -> Hazards:
    """Cell builder `builder`'s Hazards, made on first use."""
    builder.hazards = builder.hazards or Hazards(builder)
    return builder.hazards


def hazard_ref(builder, ref: dict, persistent: bool) -> bytes:
    """The PHZD placing FNV reference `ref`'s radiation, persistent as `persistent`; b'' when it has none."""
    found = radioactive().get(int(ref['FormID'], 16))
    if not found:
        return b''
    fid = builder.writer.derive_formid(HAZARD_SITE, ref['FormID'])
    builder.counts['radiation hazards'] += 1
    return R.pack_refr(fid, hazards_of(builder).of(*found), *place(ref), persistent=persistent,
                       disabled=starts_disabled(ref, builder.ref_ids), sig='PHZD')
