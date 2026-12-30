"""After a play-test: the Papyrus errors this game's scripts raised.

Papyrus text comes from the newest `Papyrus.0.log`. Only lines naming this game's generated scripts (or the shared TES4 ones) are
kept. They are grouped by cause and compared with the previous session
(`Papyrus.1.log`), so the report tags what is new.

See: docs/commentary/tools_preflight.md#log-triage
"""

import re
from collections import defaultdict
from pathlib import Path

from tools.script.papyrus_tail import log_dir
from tools.validate.preflight.findings import Finding
from tools.validate.preflight.script_health import attach_mismatches
from tools.validate.vmad_property_typecheck import (MasterTables, cross_master_problems, declared_properties,
                                                    script_extends, unbound_properties)

#: `Property P on script S attached to X (ID) cannot be bound because [<nullptr form>] (ID) ...`.
_BINDING = re.compile(r'Property (\w+) on script (\w+) attached to .*?cannot be bound because (<nullptr form>)?')

#: `Unable to bind script S to X because their base types do not match`.
_UNBOUND_SCRIPT = re.compile(r'Unable to bind script (\w+) to (.*?) because')

#: `Cannot open store for class "S", missing file?`.
_MISSING_CLASS = re.compile(r'Cannot open store for class "(\w+)"')

#: `Property P on script S ... cannot be initialized because the script no longer contains that property`.
_STALE = re.compile(r'Property (\w+) on script (\w+) .*cannot be initialized')

#: A stack frame: `[owner (ID)].Script.Function()` or `<unknown self>.Script.Function()`, giving script and function.
_FRAME = re.compile(r'(?:\]|<unknown self>)\.(\w+)\.(\w+)\(\)')

#: The stack of a call the game refused before the function ran: it names no script.
_EMPTY_STACK = '<empty stack>'

#: An identifier in a runtime error message (an underscore, a digit, or an inner capital), masked to group causes.
_NAME = re.compile(r'\b\w*(?:[_\d]|[a-z][A-Z])\w*\b')

#: What a cause key and a finding say in place of the script an empty stack does not name.
NO_SCRIPT = 'no script'

#: Scripts every converted game ships, whose errors belong to each game.
_SHARED = ('tes4polyfill', 'tes4_')

#: The property slot a predicted "script cannot attach" is filed under.
ATTACH = '<attach>'

#: Samples listed per finding.
SAMPLES = 4


def strip_stamp(line: str) -> str:
    """A log line without its leading `[timestamp]`."""
    return re.sub(r'^\[[^\]]*\]\s*', '', line.rstrip('\n'))


def session_lines(papyrus: Path) -> list:
    """The lines of one session's Papyrus log, none when it is missing."""
    if not papyrus.is_file():
        return []
    return [strip_stamp(line) for line in papyrus.read_text(encoding='utf-8', errors='replace').splitlines()]


def classify(lines: list) -> list:
    """[(cause key, script, detail)] for every error or warning line, stacks folded into their error; the script is ''
    for an error with an empty stack.
    See: docs/commentary/tools_preflight.md#log-triage
    """
    out, pending = [], None
    for line in lines:
        if line.strip() == 'stack:':
            continue
        frame = _FRAME.search(line) if line.startswith('\t') else None
        if pending and (frame or line.strip() == _EMPTY_STACK):
            where = f'{frame.group(1)}.{frame.group(2)}' if frame else NO_SCRIPT
            out.append((f'runtime|{pending}|{where}', frame.group(1) if frame else '', pending))
            pending = None
            continue
        pending = None
        cause = _line_cause(line)
        if cause is None and line.startswith('error:'):
            pending = _NAME.sub('#', line[len('error:'):]).strip()[:80]
        elif cause:
            out.append(cause)
    return out


def _line_cause(line: str):
    """(cause key, script, detail) for a single-line error or warning, or None."""
    match = _BINDING.search(line)
    if match:
        kind = 'names no record' if match.group(3) else 'wrong type'
        return f'binding|{match.group(2)}|{match.group(1)}', match.group(2), f'property {match.group(1)}: {kind}'
    match = _UNBOUND_SCRIPT.search(line)
    if match:
        return f'bind-script|{match.group(1)}', match.group(1), f'cannot attach to {match.group(2)[:60]}'
    match = _MISSING_CLASS.search(line)
    if match:
        return f'missing-class|{match.group(1)}', match.group(1), 'no .pex loaded'
    match = _STALE.search(line)
    if match:
        return f'stale|{match.group(2)}|{match.group(1)}', match.group(2), f'save holds removed property {match.group(1)}'
    return None


def ours(script: str, prefix: str) -> bool:
    """Whether a script belongs to this game, or is a shared TES4 script."""
    name = script.lower()
    return name.startswith(prefix.lower()) or name.startswith(_SHARED)


def predicted_bindings(ctx, output: Path) -> set:
    """{(script lower, property lower)} the static scripts audit already reports as unbindable."""
    source = str(Path(output) / ctx.game / 'scripts' / 'source')
    declared, extends = declared_properties(source), script_extends(source)
    tables = MasterTables(ctx.game, ctx.index, str(Path(output) / ctx.game / ctx.game), str(output))
    _checked, bad, _unresolved = cross_master_problems(tables, ctx.index, declared, extends)
    return ({(row[0], row[1].lower()) for row in bad}
            | {(script, prop.lower()) for script, prop, _t in unbound_properties(ctx.index, declared)}
            | {(script, ATTACH) for rows in attach_mismatches(ctx.index, extends).values() for script, _f in rows})


def _predicted_finding(game: str, rows: list):
    """One review folding the binding and attach errors the scripts audit already reports, or None."""
    if not rows:
        return None
    return Finding('logs', f'logs|{game}|binding|predicted', 'review',
                   f'{len(rows)} binding errors the scripts audit already reports',
                   tuple(sorted(rows)[:SAMPLES]))


def papyrus_findings(game: str, prefix: str, current: list, predicted: set = frozenset()) -> list:
    """One finding per cause; stale-save warnings are reviews, the rest errors.

    Binding errors the static scripts audit predicts fold into one review, so
    the ones it missed stand out.
    """
    grouped, folded = defaultdict(list), set()
    for key, script, detail in current:
        parts = key.split('|')
        if script and not ours(script, prefix):
            continue
        if ((parts[0] == 'binding' and (parts[1].lower(), parts[2].lower()) in predicted)
                or (parts[0] == 'bind-script' and (parts[1].lower(), ATTACH) in predicted)):
            folded.add('.'.join(parts[1:]))
            continue
        grouped[key].append(f'{script or NO_SCRIPT}: {detail}')
    out = [f for f in (_predicted_finding(game, sorted(folded)),) if f]
    for key, rows in sorted(grouped.items()):
        kind = key.split('|', 1)[0]
        summary = {'binding': 'property cannot be bound', 'bind-script': 'script cannot attach to its record',
                   'missing-class': 'script class is missing', 'stale': 'save holds a property the script lost',
                   'runtime': 'runtime error'}[kind]
        detail = sorted(set(rows))
        out.append(Finding('logs', f'logs|{game}|{key}', 'review' if kind == 'stale' else 'error',
                           f'{summary}: {key.split("|", 1)[1]} (x{len(rows)})',
                           tuple(detail[:SAMPLES]) + ((f'... {len(detail) - SAMPLES} more',) if len(detail) > SAMPLES else ())))
    return out


def audit(ctx, output: Path, logs: Path = None) -> tuple:
    """(the play-test findings for one game, the previous session's finding keys)."""
    folder = Path(logs) if logs else log_dir()
    predicted = predicted_bindings(ctx, output)
    current = classify(session_lines(folder / 'Papyrus.0.log'))
    previous = papyrus_findings(ctx.game, ctx.prefix, classify(session_lines(folder / 'Papyrus.1.log')), predicted)
    return papyrus_findings(ctx.game, ctx.prefix, current, predicted), {f.key for f in previous}
