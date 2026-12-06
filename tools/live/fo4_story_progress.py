"""How a route sweep's run moved the story: per stage, played, forced, or never reached.

    py -3.14 -m tools.live.fo4_story_progress RUN.log CASES... [--out report.md]

Reads the route cases (`fo4_stage_sweep --routes`, a chain or one case per
quest) for each block's route kind and fallback, and the run's log for which
fallbacks ran. A stage is `played` when it held before its fallback (by its
route, or on its own for a gap), `forced` when its route ran and the fallback
set it, `gap` when it had no route and the fallback set it, `not run` when the
log never reached it. Prints per quest counts, the first forced stage in run
order (how far the story played itself) and each forced stage's failed checks.

See: docs/fork/fo4_test_layers_plan.md#story-progress
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from tools.live.fo4_route_steps import ROUTE

#: A block's fallback line in a case file and in the log: the condition, then the console command run when it fails.
FALLBACK = re.compile(r'^(?:\. )?unless (.+?) \| run ((?:setstage|startquest|completequest) .+)$')
#: A failed soft check in the log: its note (`FNV_MQ01 stage 20: talk 1 with X`) and why.
FAILED = re.compile(r'^CHECK FAILED (\S+ (?:stage \d+|start|complete))[^:]*: (.*)$')
#: A block's note from its fallback command: `setstage Q N` -> `Q stage N`.
NOTES = {'setstage': '%s stage %s', 'startquest': '%s start', 'completequest': '%s complete'}
#: A message box nothing waited for (a world event: a DLC notice, a radio signal), as the runner logs it.
BOX = 'unexpected box accepted: '
#: What a failed talk adds when someone was fighting (fo4_story_talk.fighting).
COMBAT = '; in combat: '
#: The outcomes, in the order they are listed.
OUTCOMES = ('played', 'forced', 'gap', 'not run')
#: A forced stage's failed checks listed at most, and the characters kept of each.
SHOWN, REASON_CHARS = 3, 140


def note_of(command: str) -> str:
    """The note of fallback `command` (`setstage FNV_MQ01 20` -> `FNV_MQ01 stage 20`)."""
    verb, *args = command.split()
    return NOTES[verb] % tuple(args) if len(args) == NOTES[verb].count('%s') else command


def blocks(case_files: list) -> list:
    """[(note, route kind)] of every route block in `case_files`, in order; `gap` for a block with none."""
    found, kind = [], 'gap'
    for path in case_files:
        for line in path.read_text(encoding='utf-8').splitlines():
            if (route := ROUTE.match(line)) and ' else ' not in line:
                kind = route.group(1)
            elif fallback := FALLBACK.match(line):
                found.append((note_of(fallback.group(2)), kind))
                kind = 'gap'
    return found


def ran(log: list) -> tuple:
    """({note: whether its fallback ran}, [notes in run order], {note: [failed check reasons]}) from the log's
    lines; a later run of a block replaces an earlier one."""
    forced, order, failed, since = {}, [], {}, []
    for raw in log:
        line = raw.strip()
        if bad := FAILED.match(line):
            failed.setdefault(bad.group(1), []).append(bad.group(2))
        if not line.startswith('. '):
            since.append(line)
            continue
        if fallback := FALLBACK.match(line):
            note = note_of(fallback.group(2))
            forced[note] = any(seen.startswith(fallback.group(2) + ' -> ') for seen in since)
            order = [n for n in order if n != note] + [note]
        since = []
    return forced, order, failed


def outcome(kind: str, forced: 'bool | None') -> str:
    """A block's outcome: its route `kind`, whether its fallback ran (None: never)."""
    if forced is None:
        return 'not run'
    return ('gap' if kind == 'gap' else 'forced') if forced else 'played'


def progress(case_files: list, log: list) -> tuple:
    """([(note, kind, outcome)] in case order, the first forced note in run order or '', {note: failures})."""
    forced, order, failed = ran(log)
    rows = [(note, kind, outcome(kind, forced.get(note))) for note, kind in blocks(case_files)]
    kinds = {note: out for note, _, out in rows}
    first = next((note for note in order if kinds.get(note) == 'forced'), '')
    return rows, first, failed


def quest_counts(rows: list) -> dict:
    """{quest: Counter of outcomes} in case order."""
    counts = {}
    for note, _, out in rows:
        counts.setdefault(note.split()[0], Counter())[out] += 1
    return counts


def world_events(log: list, failed: dict) -> list:
    """The report's world events: each unexpected message box with its count, and the stages a fight was near.
    See: docs/fork/fo4_test_layers_plan.md#world-events
    """
    boxes = Counter(line.strip()[len(BOX):][:REASON_CHARS] for line in log if line.strip().startswith(BOX))
    fights = [note for note, reasons in failed.items() if any(COMBAT in r for r in reasons)]
    return (['', '## World events', ''] + ['- %dx box: %s' % (n, text) for text, n in boxes.items()]
            + ['- a fight near the talk: **%s**' % note for note in fights])


def report(rows: list, first: str, failed: dict) -> list:
    """The report's lines: the totals, the first forced stage, a table per quest, each forced stage's failures."""
    total = Counter(out for _, _, out in rows)
    lines = ['# Story progress', '', '%d blocks: %s.' % (len(rows), ', '.join(
        '%d %s' % (total[o], o) for o in OUTCOMES if total[o])), '',
             'First stage forced after its route failed: %s.' % (first or 'none'), '',
             '| Quest | %s |' % ' | '.join(OUTCOMES), '|---|%s' % ('---|' * len(OUTCOMES))]
    lines += ['| %s | %s |' % (quest, ' | '.join(str(c[o]) for o in OUTCOMES))
              for quest, c in quest_counts(rows).items()]
    lines += ['', '## Forced stages', '']
    lines += ['- **%s** (%s): %s' % (note, kind, '; '.join(r[:REASON_CHARS] for r in failed.get(
        note, ['no check failed'])[:SHOWN])) for note, kind, out in rows if out == 'forced']
    return lines


def case_paths(paths: list) -> list:
    """The case files named, a folder's `.f4test` files by name."""
    return [p for path in paths for p in (sorted(path.glob('*.f4test')) if path.is_dir() else [path])]


def main(argv=None) -> int:
    """Prints the report (and writes it with --out); 1 when no block was found."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('log', type=Path, help='the run log (fo4_laptop run output, or run.log)')
    ap.add_argument('cases', type=Path, nargs='+', help='the route case files or their folder')
    ap.add_argument('--out', type=Path, help='also write the report here')
    args = ap.parse_args(argv)
    log = args.log.read_text(encoding='utf-8', errors='replace').splitlines()
    rows, first, failed = progress(case_paths(args.cases), log)
    text = '\n'.join(report(rows, first, failed) + world_events(log, failed)) + '\n'
    print(text)
    if args.out:
        args.out.write_text(text, encoding='utf-8')
    return 0 if rows else 1


if __name__ == '__main__':
    sys.exit(main())
