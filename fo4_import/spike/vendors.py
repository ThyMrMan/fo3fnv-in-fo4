"""FNV vendors as Fallout 4's: a vendor faction per vendor NPC or creature, stocked from FNV's merchant container.

FNV names a vendor's merchant container on its placed reference (ACHR or
ACRE XMRC, read from the source plugin as the export keeps no creature's;
the chests stand in a holding cell, NVVendorChestsCell) and what it
trades in its AI services (AIDT.Services, its template's when it takes AI
data from one). FO4 keeps both on a vendor
faction, built in vanilla's shape (57 of 92 vendor factions): the merchant
container (VENC), a buy/sell list (VEND), vendor values (VENV: all day,
radius 500, buys stolen and non-stolen items) and the location (PLVD). FO4's
list filters both sides and FNV's bits only the vendor's, so every vendor is
a general store as vanilla's are (everything but VendorItemsMisc's no-sale
and key items) and its chest holds what its bits show (vendor_stock). The
build places each built vendor's chest, and only it, in the holding cell.

See: docs/fork/fo4_pipeline.md#vendors
"""

import functools
import struct
from pathlib import Path

from fo4_import.base.install import source_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.factions import CAN_BE_OWNER, CRIME_VALUES
from fo4_import.spike.interiors import INTERIOR
from fo4_import.spike.npcs import USE_AI_DATA, template_source
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: Vanilla general vendors' buy/sell list (61 of 92): what they do not trade, with Everything Not In List.
GENERAL_LIST = 'VendorItemsMisc'
#: FO4 FACT DATA flag Vendor.
VENDOR = 0x4000
#: Vanilla vendor PLVD (all 92): location type 12, no reference.
LOCATION = bytes([12]) + bytes(15)
#: FNV/FO3 AIDT.Services barter bits (weapons, armor, alcohol, books, food, chems, stimpaks, misc).
BARTER_SERVICES = 0x47F
SITE = 'FNV vendor'


def merchants(export_dir: Path, cell_of) -> list:
    """[(FNV actor reference, its merchant container REFR)] of the actors `cell_of` places in the build."""
    refs, chests = {int(r['FormID'], 16): r for r in export_records(export_dir, 'REFR')}, merchant_chests()
    return [(actor, refs[chests[int(actor['FormID'], 16)]]) for sig in ('ACHR', 'ACRE')
            for actor in export_records(export_dir, sig)
            if chests.get(int(actor['FormID'], 16)) in refs and cell_of(actor)]


@functools.cache
def merchant_chests() -> dict:
    """{FNV actor reference: its XMRC merchant container}, from the source plugin."""
    return {rec.form_id: struct.unpack('<I', data)[0] for rec, _ in source_walk(b'ACHR', b'ACRE')
            for data in [first_sub(rec.body, b'XMRC')] if data}


def with_chests(export_dir: Path, interiors: list, every: list, chests: list) -> tuple:
    """(`interiors`, `every`) with merchant containers `chests` in interior holding cells, and those cells; a chest
    in an exterior cell is placed with its worldspace instead."""
    cells = {r['FormID']: r for r in export_records(export_dir, 'CELL') if int(r.get('DATA.Flags', 0)) & INTERIOR}
    chests = [c for c in chests if c['ParentCELL'] in cells]
    built = {c['FormID'] for c in interiors}
    held = [cells[cell] for cell in dict.fromkeys(c['ParentCELL'] for c in chests) if cell not in built]
    placed = {r['FormID'] for r in every}
    return interiors + held, every + [c for c in chests if c['FormID'] not in placed]


def write_vendors(builder, export_dir: Path, sold: list) -> dict:
    """{FNV NPC or creature base: FO4 vendor faction} of `sold` (merchants()) and chestless barter actors, each
    faction written once."""
    npcs = {int(r['FormID'], 16): r for sig in ('NPC_', 'CREA') for r in export_records(export_dir, sig)}
    general, out = _general_list(builder.fo4), {}
    for actor, chest in sold:
        base = npcs.get(int(actor['NAME'], 16))
        if base is None or int(base['FormID'], 16) in out:
            continue
        fid = builder.writer.derive_formid(SITE, base['FormID'])
        builder.writer.add_record('FACT', _faction(fid, base, builder.fnv_id(chest['FormID']), general))
        builder.counts['vendor FACT'] += 1
        out[int(base['FormID'], 16)] = fid
    _write_chestless(builder, npcs, general, out)
    return out


def _write_chestless(builder, npcs: dict, general: int, out: dict) -> None:
    """Add vendor factions (no VENC chest) for barter-service actors without an XMRC chest."""
    built = getattr(builder, 'built', None)
    ids = getattr(builder, 'ids', None)
    for base_id, base in sorted(npcs.items()):
        if base_id in out or not (services(npcs, base) & BARTER_SERVICES):
            continue
        master = builder.writer.from_master(SITE, base['FormID']) if built else None
        if master:
            out[base_id] = master
            continue
        if ids is not None and not ids.is_own(base_id):
            continue
        fid = builder.writer.derive_formid(SITE, base['FormID'])
        builder.writer.add_record('FACT', _faction(fid, base, 0, general))
        builder.counts['vendor FACT (no chest)'] += 1
        out[base_id] = fid


def services(npcs: dict, npc: dict) -> int:
    """`npc`'s AI services, from its AI data's template (else its own)."""
    found, left = template_source(npcs, npc, USE_AI_DATA)
    return int((npc if left else found).get('AIDT.Services', 0) or 0)


def _faction(fid: int, npc: dict, chest: int, general: int) -> bytes:
    """Vendor faction `fid` of FNV NPC `npc`, a general store (list `general`) selling from FO4 container `chest`
    (0: vendor's own inventory, no VENC)."""
    body = pack_subrecord('EDID', f'FNV_{npc["EditorID"]}VendorFaction\0'.encode())
    body += pack_subrecord('DATA', struct.pack('<I', VENDOR | CAN_BE_OWNER)) + pack_subrecord('CRVA', CRIME_VALUES[False])
    body += pack_subrecord('VEND', struct.pack('<I', general))
    body += pack_subrecord('VENC', struct.pack('<I', chest)) if chest else b''
    body += pack_subrecord('VENV', struct.pack('<HHHHBBBB', 0, 24, 500, 0, 1, 1, 1, 0))
    return pack_fo4_record('FACT', fid, 0, body + pack_subrecord('PLVD', LOCATION))


def _general_list(fo4: bytes) -> int:
    """Fallout4.esm's GENERAL_LIST FormID."""
    return next(rec.form_id for rec, _ in walk(fo4, b'FLST')
                if dict(subrecords(rec.body)).get(b'EDID', b'').rstrip(b'\0').decode() == GENERAL_LIST)
