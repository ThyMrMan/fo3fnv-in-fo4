"""Compare the original game's run of a route with our Fallout 4 trace of it, both in the shared timeline format.

    python -m tools.validate.source_diff ORIGINAL.jsonl.gz [REPEAT.jsonl.gz ...] --ours OURS.jsonl.gz
        [--quest FalloutNV.esm:104C1C ...] [--units 256] [--out report.md]

Order, not seconds: each quest's stages, each speaker's lines begun, each actor's packages, aligned as sequences
(missing in ours, extra in ours, moved); a stream only one run has is one line. Places: where an actor stood when a
package ended, when the two are `--units` apart.
`--quest` limits both runs to the span from those quests' first stage to their last. An item that differs between
repeats of the original is noise and is left out.

See: docs/fork/fo4_source_recording_plan.md#diff
"""
import argparse
import collections
import difflib
import math
import re
import sys
from pathlib import Path

from tools.live import source_timeline as S

#: Our trace's `nearby` position field: `at 2311,1654,7359`.
AT = re.compile(r'at (-?\d+),(-?\d+),(-?\d+)$')
#: A form in the shared format.
FORM = re.compile(r'[^:|]+\.es[mpl]:[0-9A-F]{6}')
#: Each fighter's counts the fights table compares.
COMBAT = ('landed', 'taken', 'kills', 'swings', 'HitFrames', 'shots')
#: The fights columns counted from our trace's graph events (the recorder has none).
ANIM_COUNTS = {'swings': 'attackStop', 'HitFrames': 'HitFrame', 'shots': 'weaponFire'}


# ---------------------------------------------------------------------------
#  What each run did
# ---------------------------------------------------------------------------

def is_ours(header: dict) -> bool:
    """Whether a file is our Fallout 4 trace (else the original game's recording)."""
    return header.get('game') == 'fallout4'


def snapshot(events: list) -> 'int | None':
    """When an original's first sample (all quests' state) was: its first stage line."""
    return next((e['t'] for e in events if e['k'] == 'stage'), None)


def stages(events: list, ours: bool, first: 'int | None' = None) -> list:
    """(time, quest, stage) of each stage first set: ours by the stage asked, the original by its `done` lines
    (schema 4; before that its current stage), past its first sample (`first`, else snapshot())."""
    if ours:
        found = [(e['t'], e['quest'], e['asked']) for e in events if e['k'] == 'stage' and e.get('set') == 'true']
    else:
        first = snapshot(events) if first is None else first
        kind = 'done' if any(e['k'] == 'done' for e in events) else 'stage'
        found = [(e['t'], e['quest'], e['stage']) for e in events if e['k'] == kind and e['t'] != first]
    seen = set()
    return [row for row in found if row[1:] not in seen and not seen.add(row[1:])]


def lines(events: list) -> list:
    """(time, INFO, speaker) of each line begun."""
    return [(e['t'], e['info'], e.get('speaker')) for e in events if e['k'] == 'line' and e.get('phase') == 'begin']


def samples(events: list, ours: bool) -> list:
    """(time, actor, package, position or None) of each actor sample: our `nearby` lines, the package a speaker's
    `line` names and each package fragment run; the original's `pkg` and `pos` lines."""
    if not ours:
        return [(e['t'], e['ref'], e['package'] if e['k'] == 'pkg' else None,
                 (e['x'], e['y'], e['z']) if e['k'] == 'pos' else None)
                for e in events if e['k'] in ('pkg', 'pos') and e.get('ref')]
    out = [(e['t'], e['speaker'], e['package'], None) for e in events
           if e['k'] == 'line' and FORM.fullmatch(e.get('package') or '') and e.get('speaker')]
    out += [(e['t'], e['fields'][0], e['fields'][2], None) for e in events
            if e['k'] == 'package' and len(e['fields']) > 2 and FORM.fullmatch(e['fields'][0])
            and FORM.fullmatch(e['fields'][2])]
    for e in (e for e in events if e['k'] == 'nearby'):
        fields = e['fields']
        if len(fields) > 4 and FORM.fullmatch(fields[1]) and FORM.fullmatch(fields[2]):
            at = next((AT.search(f) for f in fields if AT.search(f)), None)
            out.append((e['t'], fields[1], fields[2], tuple(float(v) for v in at.groups()) if at else None))
    return sorted(out, key=lambda row: row[0])


def package_runs(rows: list) -> dict:
    """{actor: [(package, where it stood when that package ended, or last seen)]} from samples()."""
    runs, where = {}, {}
    for _, actor, package, at in rows:
        where[actor] = at or where.get(actor)
        seq = runs.setdefault(actor, [])
        if package and (not seq or seq[-1][0] != package):
            seq.append([package, where[actor]])
        elif seq:
            seq[-1][1] = where[actor]
    return {actor: [tuple(r) for r in seq] for actor, seq in runs.items()}


def span(events: list, quests: set, ours: bool) -> 'tuple | None':
    """First and last time a stage of `quests` was set, or None."""
    times = [t for t, quest, _ in stages(events, ours) if quest in quests]
    return (min(times), max(times)) if quests and times else None


def window(events: list, quests: set, ours: bool) -> list:
    """The events inside span() (all when it is None)."""
    edges = span(events, quests, ours)
    return [e for e in events if edges[0] <= e['t'] <= edges[1]] if edges else events


def clip(rows: list, edges: 'tuple | None') -> list:
    """samples() inside `edges`, plus each actor's last package before them and first sample after them: the
    package it was running as the span opened, and one taken between the last stage and the next sample."""
    if not edges:
        return rows
    before, inside, after = {}, [], set()
    for row in rows:
        if row[0] < edges[0]:
            before[row[1]] = row if row[2] else before.get(row[1])
        elif row[0] <= edges[1] or row[1] not in after:
            after.update([row[1]] if row[0] > edges[1] else [])
            inside.append(row)
    return [row for row in before.values() if row] + inside


# ---------------------------------------------------------------------------
#  Aligning
# ---------------------------------------------------------------------------

def align(original: list, ours: list) -> dict:
    """Missing (original only), extra (ours only) and moved (in both, out of order) items of two sequences."""
    missing, extra = [], []
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, original, ours, autojunk=False).get_opcodes():
        if tag in ('delete', 'replace'):
            missing += original[a1:a2]
        if tag in ('insert', 'replace'):
            extra += ours[b1:b2]
    moved = [item for item in missing if item in extra]
    return {'missing': [i for i in missing if i not in moved], 'extra': [i for i in extra if i not in moved],
            'moved': moved}


def streams(events: list, ours: bool, rows: list, first: 'int | None' = None, order: 'dict | None' = None) -> dict:
    """The sequences compared: each quest's stages, each speaker's lines begun, each actor's packages (`rows`, from
    clip()). Stages set in one sample follow `order` ({(quest, stage): place in ours}), since a sample has none.

    See: docs/fork/fo4_source_recording_plan.md#diff
    """
    out = {}
    found = stages(events, ours, first)
    for _, quest, stage in sorted(found, key=lambda r: (r[0], (order or {}).get(r[1:], math.inf))):
        out.setdefault('stages ' + quest, []).append(stage)
    for _, info, speaker in lines(events):
        out.setdefault('lines %s' % speaker, []).append(info)
    for actor, seq in package_runs(rows).items():
        out['packages ' + actor] = [package for package, _ in seq]
    return out


def noise(repeats: list) -> set:
    """(stream, item) pairs the first repeat of the original and any other disagree on: not the game's rule."""
    out = set()
    for other in repeats[1:]:
        for name in set(repeats[0]) | set(other):
            found = align(repeats[0].get(name, []), other.get(name, []))
            out |= {(name, item) for items in found.values() for item in items}
    return out


def places(original: dict, ours: dict, units: float) -> list:
    """(actor, package, original spot, our spot, distance) where an actor ended a package `units` or more apart."""
    out = []
    for actor, seq in original.items():
        theirs = dict(ours.get(actor, ()))
        for package, spot in seq:
            mine = theirs.get(package)
            if spot and mine:
                gap = math.dist(spot, mine)
                if gap >= units:
                    out.append((actor, package, spot, mine, round(gap)))
    return out


# ---------------------------------------------------------------------------
#  Fights
# ---------------------------------------------------------------------------

def blows(events: list, ours: bool, kind: str) -> list:
    """(time, target, attacker or killer) of each `kind` event: hit or death."""
    if ours:
        return [(e['t'], e['fields'][0], e['fields'][1]) for e in events if e['k'] == kind and len(e['fields']) > 1]
    return [(e['t'], e['ref'], e.get('other')) for e in events if e['k'] == 'ev' and e.get('event') == 'on' + kind]


def fighters(events: list, ours: bool, targets: set) -> dict:
    """{actor: {landed, taken, kills, swings, HitFrames, shots, died}} of one run: hits counted only on `targets`,
    death in seconds from the run's first hit or death; the ANIM_COUNTS columns are ours only."""
    hits, deaths = blows(events, ours, 'hit'), blows(events, ours, 'death')
    start = min((t for t, _, _ in hits + deaths), default=0)
    out = collections.defaultdict(lambda: dict.fromkeys(COMBAT, 0) | {'died': None})
    for _, target, attacker in (row for row in hits if row[1] in targets):
        out[target]['taken'] += 1
        out[attacker]['landed'] += 1
    for t, dead, killer in deaths:
        out[dead]['died'] = round((t - start) / 1000, 1)
        out[killer]['kills'] += 1
    for e in (e for e in events if ours and e['k'] == 'anim' and len(e['fields']) > 1 and e['fields'][0] in out):
        for column, event in ANIM_COUNTS.items():
            out[e['fields'][0]][column] += e['fields'][1] == event
    out.pop(None, None)
    return dict(out)


def spread(values: list) -> str:
    """One count over runs: `n`, or `low–high` when the runs differ; `-` for none."""
    found = sorted(v for v in values if v is not None)
    if not found:
        return '-'
    return '%g' % found[0] if found[0] == found[-1] else '%g–%g' % (found[0], found[-1])


def combat(originals: list, ours: list, names: dict) -> list:
    """The fights as Markdown lines: each actor's counts over the original's runs (event lists) against ours.
    See: docs/fork/fo4_source_recording_plan.md#fights
    """
    targets = {target for events in ours for _, target, _ in blows(events, True, 'hit')}
    theirs = [fighters(e, False, targets) for e in originals]
    mine = [fighters(e, True, targets) for e in ours]
    actors = sorted({a for run in theirs + mine for a in run})
    if not actors:
        return []
    out = ['## fights', '', 'Hits count only on targets both games record. Original / ours, over %d / %d runs.' % (
        len(theirs), len(mine)), '', '| actor | ' + ' | '.join(COMBAT + ('died s',)) + ' |',
        '|' + '---|' * (len(COMBAT) + 2)]
    for actor in actors:
        cells = ['%s / %s' % (spread([r.get(actor, {}).get(k) for r in theirs]),
                              spread([r.get(actor, {}).get(k) for r in mine])) for k in COMBAT + ('died',)]
        out.append('| %s | %s |' % (label(actor, names), ' | '.join(cells)))
    return out + ['']


# ---------------------------------------------------------------------------
#  Report
# ---------------------------------------------------------------------------

def label(form: str, names: dict) -> str:
    """A form with its EditorID when one is known."""
    return '%s (%s)' % (form, names[form]) if form in names else str(form)


def report(diffs: dict, lone: dict, spots: list, names: dict) -> str:
    """The differences as Markdown: the streams only one run has, one line each; then one section per stream that
    differs; then places."""
    out = ['# Original against ours', '']
    if lone:
        out += ['## only one run', ''] + ['- %s %s: only %s, %d items' % (
            name.partition(' ')[0], label(name.partition(' ')[2], names), side, count)
            for name, (side, count) in sorted(lone.items())] + ['']
    for name, found in sorted(diffs.items()):
        if not any(found.values()):
            continue
        kind, _, subject = name.partition(' ')
        out.append('## %s %s' % (kind, label(subject, names) if subject else ''))
        for what in ('missing', 'extra', 'moved'):
            out += ['- %s: %s' % (what, label(item, names) if isinstance(item, str) else item)
                    for item in found[what]]
        out.append('')
    if spots:
        out += ['## places', ''] + ['- %s ended %s at %s, ours at %s: %d units' % (
            label(a, names), label(p, names), s, m, d) for a, p, s, m, d in spots]
    if len(out) == 2:
        out.append('No differences.')
    return '\n'.join(out) + '\n'


def compare(originals: list, ours: list, quests: set, units: float) -> str:
    """The report over (header, events) runs: orders() of our first, the fights of all."""
    fights = combat([window(e, quests, False) for _, e in originals], [window(e, quests, True) for _, e in ours],
                    {k: v for h, _ in originals + ours for k, v in h.get('names', {}).items()})
    return orders(originals, ours[0], quests, units) + '\n'.join(fights)


def orders(originals: list, ours: tuple, quests: set, units: float) -> str:
    """The order and places report for the original's repeats and one run of ours, each (header, events)."""
    runs = [(h, window(e, quests, is_ours(h)), None if is_ours(h) else snapshot(e),
             clip(samples(e, is_ours(h)), span(e, quests, is_ours(h)))) for h, e in originals + [ours]]
    mine = streams(runs[-1][1], True, runs[-1][3])
    order = {(name[7:], s): i for name, seq in mine.items() if name.startswith('stages ') for i, s in enumerate(seq)}
    seqs = [streams(e, False, rows, first, order) for _, e, first, rows in runs[:-1]] + [mine]
    skip = noise(seqs[:-1])
    diffs, lone = {}, {}
    for name in sorted(set(seqs[0]) | set(seqs[-1])):
        if name.startswith('stages ') and quests and name[7:] not in quests:
            continue
        theirs, mine = seqs[0].get(name, []), seqs[-1].get(name, [])
        if not theirs or not mine:
            lone[name] = ('ours' if mine else 'the original', len(theirs or mine))
            continue
        found = align(theirs, mine)
        diffs[name] = {k: [i for i in v if (name, i) not in skip] for k, v in found.items()}
    spots = places(package_runs(runs[0][3]), package_runs(runs[-1][3]), units)
    names = {**runs[-1][0].get('names', {}), **runs[0][0].get('names', {})}
    return report(diffs, lone, spots, names)


def main(argv=None) -> int:
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('original', type=Path, nargs='+', help="the original game's runs (repeats of one route)")
    ap.add_argument('--ours', type=Path, nargs='+', required=True, help='our runs; order compares the first')
    ap.add_argument('--quest', action='append', default=[], help='Plugin.esm:XXXXXX; limits both runs to its span')
    ap.add_argument('--units', type=float, default=256)
    ap.add_argument('--out', type=Path)
    args = ap.parse_args(argv)
    text = compare([S.read(p) for p in args.original], [S.read(p) for p in args.ours], set(args.quest), args.units)
    if args.out:
        args.out.write_text(text, encoding='utf-8')
    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
