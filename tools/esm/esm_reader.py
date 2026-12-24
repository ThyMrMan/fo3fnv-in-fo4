#!/usr/bin/env python3
"""Reading a plugin with 24-byte record headers (Skyrim, Fallout 4) into records and their subrecords."""

import argparse
import struct
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from record_convert.base.plugin_reader import REC_HDR, subrecords, walk

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: File-level flag in the TES4/file header record.
FLAG_LOCALIZED = 0x00000080

#: GRUP type 7 -- topic children, labelled with the owning DIAL's FormID.
GRP_TOPIC_CHILDREN = 7


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class Sub:
    """A single subrecord."""
    type: str
    data: bytes


@dataclass
class TES5Record:
    """A parsed TES5/FO4 record with subrecords, header form version (bytes 20-21) and enclosing GRUP parents."""
    type:         str
    data_size:    int
    flags:        int
    form_id:      int
    form_version: int
    subrecords:   list = field(default_factory=list)
    parent_wrld:  int = 0
    parent_cell:  int = 0
    parent_dial:  int = 0


# ---------------------------------------------------------------------------
# Low-level parsing
# ---------------------------------------------------------------------------

def _parse_subrecords(data: bytes) -> list:
    """Parse 6-byte-header subrecords from raw record data."""
    return [Sub(type=t.decode('ascii', errors='replace'), data=d)
            for t, d in subrecords(data)]


def _shape(rec, wrld: int, cell: int, dial: int, parse: bool) -> TES5Record:
    """One shared-reader Record restated as this tool's TES5Record."""
    out = TES5Record(type=rec.sig.decode('ascii', errors='replace'),
                     data_size=rec.size, flags=rec.flags,
                     form_id=rec.form_id, form_version=rec.form_version,
                     parent_wrld=wrld, parent_cell=cell, parent_dial=dial)
    if parse:
        out.subrecords = _parse_subrecords(rec.body)
    return out


def read_tes5_file(filepath: str, parse_types=None):
    """
    Read a TES5 ESM/ESP.

    parse_types: optional set of record signatures to fully parse; records of
    other types are returned with header fields (type/form_id/flags) only.

    Returns:
        header_rec: TES5Record (the TES4/file header)
        all_records: list[TES5Record]
        is_localized: bool

    parent_wrld/cell/dial come from the enclosing GRUP's label, which is scoped
    by the walk. A record that labels a group sits OUTSIDE it and correctly
    reports 0.
    See: docs/reference/python_tools.md#tes5-record-parent-fields
    """
    raw = Path(filepath).read_bytes()
    size = struct.unpack_from('<I', raw, 4)[0]
    header = TES5Record(type='TES4', data_size=size,
                        flags=struct.unpack_from('<I', raw, 8)[0],
                        form_id=struct.unpack_from('<I', raw, 12)[0],
                        form_version=struct.unpack_from('<H', raw, 20)[0])
    header.subrecords = _parse_subrecords(raw[REC_HDR:REC_HDR + size])
    is_localized = bool(header.flags & FLAG_LOCALIZED)

    want = None if parse_types is None else frozenset(
        s.encode('ascii') for s in parse_types)
    records = []
    for rec, stack in walk(raw, bodies=want):
        topic = stack.of_type(GRP_TOPIC_CHILDREN)
        records.append(_shape(
            rec, stack.worldspace or 0, stack.cell or 0,
            0 if topic is None else topic.label_fid,
            want is None or rec.sig in want))
    return header, records, is_localized


# ---------------------------------------------------------------------------
# Generic text dumper CLI
# ---------------------------------------------------------------------------

_LSTRINGS = frozenset({'FULL', 'DESC', 'RNAM', 'NAM1', 'SHRT', 'DNAM', 'NNAM'})
_RAW_LIMIT = 96


def _format_sub(sub: Sub, localized: bool) -> list:
    """Format one subrecord as KEY=VALUE lines in the generic text dump format."""
    data = sub.data
    if localized and sub.type in _LSTRINGS and len(data) == 4:
        return [f'{sub.type}=LSTRING:{struct.unpack("<I", data)[0]:08X}']
    if len(data) == 4:
        val, flt = struct.unpack('<I', data)[0], struct.unpack('<f', data)[0]
        return [f'{sub.type}={val:08X}  (uint={val}  float={flt:.5g})']
    if data and data.endswith(b'\0') and all(32 <= b < 127 or b in (9, 10, 13) for b in data[:-1]):
        return [f'{sub.type}={data[:-1].decode("latin-1")}']
    if len(data) <= _RAW_LIMIT:
        return [f'{sub.type}.size={len(data)}', f'{sub.type}.hex={data.hex().upper()}']
    head = data[:_RAW_LIMIT].hex().upper()
    return [f'{sub.type}.size={len(data)}', f'{sub.type}.hex={head}... ({len(data)} bytes total)']


def format_record(rec: TES5Record, localized: bool = False) -> str:
    """Format `rec` as a ---RECORD_BEGIN--- / ---RECORD_END--- block."""
    edid = next((s.data.split(b'\0', 1)[0].decode('latin-1') for s in rec.subrecords if s.type == 'EDID'), '')
    lines = ['---RECORD_BEGIN---', f'Signature={rec.type}', f'FormID={rec.form_id:08X}']
    if edid:
        lines.append(f'EditorID={edid}')
    lines += [f'RecordFlags={rec.flags}', f'FormVersion={rec.form_version}']
    for label, value in (('ParentWRLD', rec.parent_wrld), ('ParentCELL', rec.parent_cell),
                         ('ParentDIAL', rec.parent_dial)):
        if value:
            lines.append(f'{label}={value:08X}')
    for sub in rec.subrecords:
        if sub.type != 'EDID':
            lines += _format_sub(sub, localized)
    return '\n'.join(lines + ['---RECORD_END---'])


def _export_header(header: TES5Record, out_dir: Path, localized: bool) -> None:
    """Write `_HEADER.txt` into `out_dir`."""
    lines = ['---FILE_HEADER---', f'IsLocalized={localized}', f'Flags=0x{header.flags:08X}']
    for sub in header.subrecords:
        if sub.type == 'HEDR' and len(sub.data) >= 12:
            ver, count, nxt = struct.unpack_from('<fII', sub.data, 0)
            lines += [f'HEDR.Version={ver:.4f}', f'HEDR.RecordCount={count}', f'HEDR.NextID={nxt:08X}']
        else:
            lines += _format_sub(sub, localized)
    (out_dir / '_HEADER.txt').write_text('\n'.join(lines + ['---FILE_HEADER_END---', '']), encoding='utf-8')


def _dump_files(header: TES5Record, records: list, out_dir: Path, want, localized: bool) -> None:
    """Write `_HEADER.txt` and one `<TYPE>.txt` per record type into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    _export_header(header, out_dir, localized)
    by_type = defaultdict(list)
    for rec in records:
        if want is None or rec.type in want:
            by_type[rec.type].append(format_record(rec, localized))
    for sig, blocks in sorted(by_type.items()):
        (out_dir / f'{sig}.txt').write_text('\n\n'.join(blocks) + '\n', encoding='utf-8')
    print(f'Wrote {len(by_type)} type files to {out_dir}')


def main(argv=None) -> int:
    """Dump a TES5/FO4 plugin to per-type text files, or print selected FormIDs or type counts."""
    parser = argparse.ArgumentParser(description='Dump a TES5/FO4 ESM/ESP plugin to KEY=VALUE text.')
    parser.add_argument('esm', help='Path to the .esm/.esp/.esl plugin')
    parser.add_argument('--outdir', help='Output directory (default: references/<basename>)')
    parser.add_argument('--types', nargs='+', help='Record signatures to dump (e.g. FURN SPEL)')
    parser.add_argument('--formid', nargs='+', help='Print records matching these hex FormIDs (low 24 bits)')
    parser.add_argument('--list-types', action='store_true', help='Print record counts per type and exit')
    parser.add_argument('--generic', action='store_true', help='Generic subrecord dump (always active)')
    args = parser.parse_args(argv)
    esm_path = Path(args.esm)
    if not esm_path.is_file():
        print(f'ERROR: File not found: {esm_path}', file=sys.stderr)
        return 1
    want = set(args.types) if args.types else None
    header, records, localized = read_tes5_file(str(esm_path), None if args.formid or args.list_types else want)
    if args.list_types:
        counts = defaultdict(int)
        for rec in records:
            counts[rec.type] += 1
        for sig in sorted(counts):
            print(f'{sig:6s}  {counts[sig]:>8,}')
        return 0
    if args.formid:
        wanted = {int(f, 16) & 0xFFFFFF for f in args.formid}
        matched = [r for r in records if (r.form_id & 0xFFFFFF) in wanted and (want is None or r.type in want)]
        print('\n\n'.join(format_record(r, localized) for r in matched) if matched else 'No records matched.')
        return 0
    out_dir = Path(args.outdir) if args.outdir else Path('references') / esm_path.name
    _dump_files(header, records, out_dir, want, localized)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
