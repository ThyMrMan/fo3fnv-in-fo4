"""The shared timeline format: an original game's recording, or our Fallout 4 trace, as one gzipped JSON Lines file.

    python -m tools.live.source_timeline source temp/source_record/falloutnv_timeline.log [--out X.jsonl.gz]
    python -m tools.live.source_timeline fo4 Papyrus.0.log --plugin FalloutNV.esm [--slot 0A] [--out X.jsonl.gz]
    python -m tools.live.source_timeline schema [--out schema.json]

Line 1 is the header (what made the run, and an EditorID for each form named, from our export); every other line
is one event, `{"t": ms, "gt": game hours, "k": kind, ...}`, its forms as `Plugin.esm:XXXXXX`. IDs and numbers only.

See: docs/fork/fo4_source_recording_plan.md#format
"""
import argparse
import collections
import gzip
import json
import re
import sys
from pathlib import Path

from fo4_import.base.ledger import ID, Ledger, ledger_path
from fo4_import.pipeline.export_index import master_names
from fo4_import.spike.cell import MADE_SITE
from fo4_import.spike.greet_once import SITE as DONE_SITE
from fo4_import.spike.npcs import ACHR_KEY
from output_layout import record_dir
from tools.validate import fo4_trace

REPO = Path(__file__).resolve().parents[2]
EXPORT = REPO / 'export'
#: The shared format's version: a new kind or field raises the minor, a changed one the major.
FORMAT = '1.0'
#: Export files too large to hold anything a timeline names.
UNNAMED = frozenset({'LAND.txt', 'NAVM.txt', 'NAVI.txt'})
#: A record's FormID line and the EditorID line after it, in an export file.
NAMED = re.compile(rb'^FormID=([0-9A-Fa-f]{8})\r?\nEditorID=([^\r\n]*)', re.M)
#: A form as Papyrus prints it: `[Actor < (0A104C0F)>]`.
PAPYRUS_FORM = re.compile(r'\(([0-9A-Fa-f]{8})\)')
#: A placed actor's key in the build ledger, its source FormID captured.
ACHR_LEDGER = re.compile(re.escape(repr(ACHR_KEY.format('@'))).replace('@', '([0-9A-Fa-f]{8})'))
#: A whole recorder line: its time, then its kind.
WHOLE = re.compile(r'\d+\|\w+')

#: Each recorder line kind's fields, in order, with their types (form, int, float, text, list of ints, form pairs).
KINDS = {
    'start': (('game', 'text'), ('runtime', 'text'), ('xse', 'text')),
    'schema': (('version', 'int'), ('recorder', 'text')),
    'mod': (('index', 'text'), ('name', 'text')),
    'menu': (('text', 'text'),), 'cmd': (('line', 'text'),), 'fault': (('text', 'text'),),
    'skip': (('parts', 'text'),),
    'cell': (('cell', 'form'),),
    'actor': (('ref', 'form'), ('base', 'form')),
    'loaded': (('ref', 'form'), ('loaded', 'int')),
    'pos': (('ref', 'form'), ('x', 'float'), ('y', 'float'), ('z', 'float'), ('heading', 'float')),
    'sayto': (('ref', 'form'), ('info', 'form'), ('topic', 'form')),
    'talk': (('ref', 'form'), ('talking', 'int')),
    'pkg': (('ref', 'form'), ('package', 'form')),
    'idle': (('ref', 'form'), ('idle', 'form')),
    'proc': (('ref', 'form'), ('procedure', 'int')),
    'sit': (('ref', 'form'), ('sitting', 'int')),
    'ptopic': (('topic', 'form'),),
    'quest': (('edid', 'text'), ('quest', 'form'), ('running', 'int')),
    'stage': (('edid', 'text'), ('quest', 'form'), ('stage', 'int')),
    'done': (('edid', 'text'), ('quest', 'form'), ('stage', 'int')),
    'obj': (('edid', 'text'), ('quest', 'form'), ('objective', 'int'), ('status', 'int')),
    'var': (('edid', 'text'), ('quest', 'form'), ('var', 'int'), ('value', 'float')),
    'global': (('global', 'form'), ('value', 'float')),
    'gtime': (('days', 'float'),),
    'line': (('speaker', 'form'), ('info', 'form'), ('phase', 'text'), ('callers', 'text')),
    'ev': (('event', 'text'), ('ref', 'form'), ('other', 'form')),
    'menus': (('menus', 'ints'),),
    'answer': (('menu', 'int'), ('key', 'int')),
    'topics': (('topics', 'pairs'),),
    'chose': (('info', 'form'), ('topic', 'form'), ('said', 'form')),
    'casefile': (('cases', 'int'), ('file', 'text')),
    'cases': (('passed', 'int'), ('failed', 'int')),
    'case': (('name', 'text'), ('result', 'text'), ('line', 'int'), ('why', 'text')),
    'step': (('line', 'int'), ('step', 'text')),
    'jump': (('to', 'text'),),
    'note': (('what', 'text'), ('line', 'int'), ('text', 'text')),
}
#: Our Fallout 4 trace's kinds with named fields; the rest keep theirs as `fields`.
FO4_KINDS = {
    'stage': (('quest', 'form'), ('asked', 'int'), ('set', 'text'), ('stage', 'int')),
    'line': (('speaker', 'form'), ('info', 'source'), ('phase', 'text'), ('scene', 'text'), ('talking', 'text'),
             ('package', 'form')),
}
UNITS = {'t': 'ms from the run start', 'gt': 'game hours (GameDaysPassed x 24)', 'x/y/z': 'game units',
         'heading': 'degrees', 'form': 'Plugin.esm:XXXXXX (24-bit object ID; FF:XXXXXX made at run time)'}


# ---------------------------------------------------------------------------
#  Names
# ---------------------------------------------------------------------------

def export_names(plugin: str, export: Path = EXPORT) -> dict:
    """{object ID: EditorID} of `plugin`'s own records in our export ({} without one)."""
    folder = record_dir(export, plugin)
    if not folder.is_dir():
        return {}
    own, names = len(master_names(str(folder))), {}
    for path in sorted(folder.glob('*.txt')):
        if path.name in UNNAMED:
            continue
        for form, edid in NAMED.findall(path.read_bytes()):
            if int(form[:2], 16) == own and edid:
                names[int(form, 16) & 0xFFFFFF] = edid.decode('utf-8', 'replace')
    return names


def named(events: list, export: Path = EXPORT) -> dict:
    """{form: EditorID} for every form the events name that our export knows."""
    forms = {value for event in events for value in forms_of(event)}
    out = {}
    for plugin in sorted({form.split(':')[0] for form in forms}):
        names = export_names(plugin, export)
        out.update({f: names[int(f.split(':')[1], 16)] for f in forms
                    if f.startswith(plugin + ':') and int(f.split(':')[1], 16) in names})
    return dict(sorted(out.items()))


def forms_of(event: dict) -> list:
    """The forms named in one event's fields."""
    out = []
    for value in event.values():
        items = value if isinstance(value, list) else [value]
        out += [v for item in items for v in (item if isinstance(item, list) else [item])
                if isinstance(v, str) and re.fullmatch(r'[^:|]+\.es[mpl]:[0-9A-F]{6}', v)]
    return out


# ---------------------------------------------------------------------------
#  The original game's recording
# ---------------------------------------------------------------------------

def form_name(text: str, plugins: dict) -> 'str | None':
    """A recorder FormID (`0A104C0F`) as `Plugin.esm:104C0F`; None for 0."""
    value = int(text, 16)
    if not value:
        return None
    index, low = value >> 24, '%06X' % (value & 0xFFFFFF)
    return '%s:%s' % (plugins.get(index, '%02X' % index), low)


def typed(kind: str, text: str, plugins: dict):
    """One recorder field as its type says."""
    if kind == 'form':
        return form_name(text, plugins)
    if kind == 'int':
        return int(text)
    if kind == 'float':
        return float(text)
    if kind == 'ints':
        return [int(v) for v in text.split(',') if v]
    if kind == 'pairs':
        return [[form_name(a, plugins), form_name(b, plugins)] for a, b in
                (pair.split(':') for pair in text.split(',') if pair)]
    return text


def source_events(lines: list) -> list:
    """The recorder's `ms|kind|...` lines as events, forms named by the run's own `mod` lines."""
    plugins = {int(f[2], 16): f[3] for f in (line.split('|') for line in lines) if len(f) > 3 and f[1] == 'mod'}
    events, hours = [], None
    for line in filter(WHOLE.match, lines):
        ms, kind, *rest = line.split('|')
        fields = KINDS.get(kind, ())
        if kind == 'gtime':
            hours = round(float(rest[0]) * 24, 4)
        event = {'t': int(ms), 'gt': hours, 'k': kind}
        if len(rest) > len(fields) and fields and fields[-1][1] == 'text':
            rest = rest[:len(fields) - 1] + ['|'.join(rest[len(fields) - 1:])]
        event.update({name: typed(ftype, text, plugins) for (name, ftype), text in zip(fields, rest)})
        events.append(event if fields else dict(event, fields=rest))
    return events


def convert_source(timeline: Path, export: Path = EXPORT) -> list:
    """The header and events of a recording; the header from its `.run.json` when there is one."""
    lines = [line for line in timeline.read_text(encoding='utf-8', errors='replace').splitlines() if '|' in line]
    run = timeline.with_name(timeline.name + '.run.json')
    events = source_events(lines)
    header = json.loads(run.read_text(encoding='utf-8')) if run.is_file() else {}
    return [dict(k='header', format=FORMAT, source='original game', **header, names=named(events, export))] + events


# ---------------------------------------------------------------------------
#  Our Fallout 4 trace
# ---------------------------------------------------------------------------

def made_ids(built: 'Path | None') -> dict:
    """{our object ID: source object ID} of the placed actors and the Dialogue packages' done copies the build at
    `built` gave new IDs, from its ledger."""
    if not built:
        return {}
    sites = Ledger(ledger_path(built)).sites
    done = {ours: int(key) & 0xFFFFFF for key, ours in sites.get((ID, DONE_SITE), {}).items() if key.isdigit()}
    return done | {ours: int(m[1], 16) & 0xFFFFFF for key, ours in sites.get((ID, MADE_SITE), {}).items()
                   for m in [ACHR_LEDGER.fullmatch(key)] if m}


def trace_form(text: str, plugin: str, slot: int, made: 'dict | None' = None) -> str:
    """A Papyrus form (`[Actor < (0A104C0F)>]`) as its source record when it sits in our plugin's `slot`; a placed
    actor's made ID through `made` (made_ids)."""
    m = PAPYRUS_FORM.search(text)
    if not m:
        return text
    value = int(m[1], 16)
    low = value & 0xFFFFFF
    if value >> 24 == slot:
        return '%s:%06X' % (plugin, (made or {}).get(low, low))
    return '%s:%06X' % ('Fallout4.esm' if value >> 24 == 0 else '%02X' % (value >> 24), low)


def our_slot(events: list) -> int:
    """The load-order slot most forms in the trace sit in, past Fallout4.esm's: our converted plugin's."""
    slots = collections.Counter(int(m, 16) >> 24 for _, _, f in events for text in f
                                for m in PAPYRUS_FORM.findall(text))
    slots.pop(0, None)
    return slots.most_common(1)[0][0] if slots else 1


def fo4_event(kind: str, fields: list, plugin: str, slot: int, made: 'dict | None' = None) -> dict:
    """One trace line as an event; `line` and `stage` get named fields, the rest keep theirs in order."""
    named_fields = FO4_KINDS.get(kind)
    if not named_fields:
        return {'k': kind, 'fields': [trace_form(f, plugin, slot, made) for f in fields]}
    out = {'k': kind}
    for (name, ftype), text in zip(named_fields, fields):
        out[name] = (trace_form(text, plugin, slot, made) if ftype == 'form' else int(float(text)) if ftype == 'int'
                     else '%s:%06X' % (plugin, int(text, 16) & 0xFFFFFF) if ftype == 'source' else text.lower())
    return out


def convert_trace(log: Path, plugin: str, slot: 'int | None' = None, export: Path = EXPORT,
                  built: 'Path | None' = None) -> list:
    """The header and events of a Fallout 4 trace, forms in our plugin named by their source records (placed actors
    through the ledger of the plugin `built`)."""
    raw = fo4_trace.read(log)
    slot = our_slot(raw) if slot is None else slot
    made = made_ids(built)
    start = raw[0][0] if raw else 0
    events = [dict(t=round((t - start) * 1000), gt=None, **fo4_event(kind, f, plugin, slot, made))
              for t, kind, f in raw]
    header = {'k': 'header', 'format': FORMAT, 'source': 'fallout4 trace', 'game': 'fallout4', 'plugin': plugin,
              'slot': '%02X' % slot, 'log': log.name, 'actors_named': len(made)}
    return [dict(header, names=named(events, export))] + events


# ---------------------------------------------------------------------------
#  Files
# ---------------------------------------------------------------------------

def write(rows: list, out: Path) -> Path:
    """Writes the rows as gzipped JSON Lines."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, 'wt', encoding='utf-8') as f:
        f.writelines(json.dumps(row, separators=(',', ':')) + '\n' for row in rows)
    return out


def read(path: Path) -> tuple:
    """(header, events) of a shared-format file."""
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        rows = [json.loads(line) for line in f]
    return rows[0], rows[1:]


def schema() -> dict:
    """The format's kinds and fields, as shipped beside a dataset."""
    def table(kinds):
        return {k: dict(fields) for k, fields in kinds.items()}
    return {'format': FORMAT, 'units': UNITS, 'header': 'line 1: k=header, format, source, game, names, ...',
            'original': table(KINDS), 'fallout4': table(FO4_KINDS),
            'unknown': 'a kind without named fields keeps them in order as `fields`; readers skip what they lack'}


def main(argv=None) -> int:
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('what', choices=('source', 'fo4', 'schema'))
    ap.add_argument('path', type=Path, nargs='?')
    ap.add_argument('--out', type=Path)
    ap.add_argument('--plugin', default='FalloutNV.esm', help='fo4: the source plugin our build converted')
    ap.add_argument('--slot', help="fo4: our plugin's load-order slot, hex (default: the trace's commonest)")
    ap.add_argument('--built', type=Path, help='fo4: the built plugin, whose ledger names our placed actors')
    ap.add_argument('--export', type=Path, default=EXPORT)
    args = ap.parse_args(argv)
    if args.what == 'schema':
        text = json.dumps(schema(), indent=1)
        if args.out:
            args.out.write_text(text, encoding='utf-8')
        else:
            print(text)
        return 0
    rows = (convert_source(args.path, args.export) if args.what == 'source' else
            convert_trace(args.path, args.plugin, int(args.slot, 16) if args.slot else None, args.export,
                          args.built))
    out = write(rows, args.out or args.path.with_name(args.path.stem + '.jsonl.gz'))
    print('%s: %d events, %d named' % (out, len(rows) - 1, len(rows[0]['names'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
