"""The game settings the original sets that differ in what Fallout 4 runs: Fallout4.esm's value, or our override.

    py -3.14 -m tools.validate.fo4_settings_diff EXPORT_DIR FALLOUT4_ESM [OUR_PLUGIN...] [--out report.md]

EXPORT_DIR is one plugin's export (`.../export/Fallout3.esm`); its GMST.txt
holds the settings the original game's master sets. Each numeric one (`f`,
`i`, `u`, `b`) is compared with the same EditorID in Fallout4.esm and in our
plugins (the last one setting it wins, as in a load order):

- `FO4 wins`: no plugin of ours sets it and Fallout4.esm's value differs;
- `ours differs`: our override is not the original's value;
- `exe default`: Fallout4.esm has no such setting (FO4's exe default, unread).

Settings our override carries exactly are counted, not listed.

See: docs/fork/fo4_found_differences.md#settings
"""
import argparse
import struct
import sys
from collections import Counter
from pathlib import Path

from record_convert.base.text_reader import get_str, parse_export_file
from record_convert.base.plugin_reader import subrecords, walk

#: The EditorID prefixes of numeric settings and how each packs in DATA.
FORMATS = {'f': '<f', 'i': '<i', 'u': '<I', 'b': '<I'}
#: Two floats closer than this are the same setting value.
SAME = 1e-4


def plugin_settings(path: Path) -> dict:
    """{lower EditorID: (EditorID, value)} of the numeric GMSTs in plugin `path`."""
    out = {}
    for rec, _ in walk(path.read_bytes(), b'GMST'):
        subs = dict(subrecords(rec.body))
        edid = subs.get(b'EDID', b'').rstrip(b'\0').decode('latin-1')
        raw = subs.get(b'DATA', b'')
        if edid[:1] in FORMATS and len(raw) >= 4:
            out[edid.lower()] = (edid, struct.unpack_from(FORMATS[edid[0]], raw)[0])
    return out


def export_settings(folder: Path) -> dict:
    """{lower EditorID: (EditorID, value)} of the numeric GMSTs in an export's GMST.txt."""
    out = {}
    for rec in parse_export_file(str(folder / 'GMST.txt')):
        edid, value = get_str(rec, 'EditorID'), get_str(rec, 'DATA.Value')
        if edid[:1] in FORMATS and value:
            out[edid.lower()] = (edid, float(value))
    return out


def same(a: float, b: float) -> bool:
    """Whether two setting values are equal (floats within SAME)."""
    return abs(a - b) <= SAME * max(1.0, abs(a), abs(b))


def compare(source: dict, fo4: dict, ours: dict) -> list:
    """[(status, EditorID, original, FO4, ours or None)] of the original's settings, `ours carries` included."""
    rows = []
    for key, (edid, value) in sorted(source.items()):
        base, mine = fo4.get(key, (edid, None))[1], ours.get(key, (edid, None))[1]
        if mine is not None:
            status = 'ours carries' if same(mine, value) else 'ours differs'
        elif base is None:
            status = 'exe default'
        else:
            status = 'same' if same(base, value) else 'FO4 wins'
        rows.append((status, edid, value, base, mine))
    return rows


def report(rows: list) -> list:
    """The report's lines: the counts by status, then a table of every row but `same` and `ours carries`."""
    counts = Counter(row[0] for row in rows)
    shown = [row for row in rows if row[0] not in ('same', 'ours carries')]
    show = lambda v: '—' if v is None else '%g' % v
    return (['# Settings: the original against what Fallout 4 runs', '',
             ', '.join('%d %s' % (n, status) for status, n in sorted(counts.items())) + '.', '',
             '| Status | Setting | Original | Fallout4.esm | Ours |', '|---|---|---|---|---|']
            + ['| %s | %s | %s | %s | %s |' % (status, edid, show(value), show(base), show(mine))
               for status, edid, value, base, mine in sorted(shown)])


def main(argv=None) -> int:
    """Prints the report (and writes it with --out); 1 when the export holds no numeric setting."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('export', type=Path, help="the original master's export folder")
    ap.add_argument('fo4', type=Path, help='Fallout4.esm')
    ap.add_argument('ours', type=Path, nargs='*', help='our plugins, in load order')
    ap.add_argument('--out', type=Path, help='also write the report here')
    args = ap.parse_args(argv)
    ours = {}
    for path in args.ours:
        ours.update(plugin_settings(path))
    rows = compare(export_settings(args.export), plugin_settings(args.fo4), ours)
    text = '\n'.join(report(rows)) + '\n'
    print(text)
    if args.out:
        args.out.write_text(text, encoding='utf-8')
    return 0 if rows else 1


if __name__ == '__main__':
    sys.exit(main())
