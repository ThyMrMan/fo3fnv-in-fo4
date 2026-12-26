"""What a trigger's block asks of a loose object that is inside it, on Fallout 4.

FO3/FNV send a trigger's block every object inside it. A command only a person or creature has does nothing on
another object, and a question answers 0. The converted block casts what entered to Actor: None for such an object,
and Papyrus logs an error for each call on None, ten times a second while the object lies there.

See: docs/fork/fo4_pipeline.md#trigger-objects
"""

import re

from script_convert.constants import PAPYRUS_BOOL_FUNCTIONS

_OPENER = re.compile(r'(?:Event|Function)\s+\w*OnTrigger\w*\(')
_CLOSER = re.compile(r'End(?:Event|Function)\b')
_ASSIGNED = re.compile(r'\s*(\w+) = (.*)')
_ENTERED = re.compile(r'\(?akActionRef as Actor\)?\s*(?:;.*)?$')
_COMMAND = re.compile(r'(\s*)(\w+)\.\w+\(')
_CALL = re.compile(r'(?<![\w.])(\w+)\.(\w+)\(')


def guarded(lines: list) -> list:
    """A converted script's lines where, after a trigger function's `X = akActionRef as Actor`, a call on X is
    skipped and a Bool question of X is false while X is None."""
    out, inside, names = [], False, set()
    for line in '\n'.join(lines).split('\n'):
        if _OPENER.match(line) or _CLOSER.match(line):
            inside, names = bool(_OPENER.match(line)), set()
        assigned = _ASSIGNED.match(line) if inside else None
        if assigned:
            names = names | {assigned[1]} if _ENTERED.match(assigned[2]) else names - {assigned[1]}
        command = _COMMAND.match(line)
        if command and command[2] in names:
            out += [f'{command[1]}If {command[2]}', f'  {line}', f'{command[1]}EndIf']
        else:
            out.append(_asked(line, names))
    return out


def _asked(line: str, names: set) -> str:
    """`line` with each Bool call on a variable of `names` as `(X && X.F(...))`."""
    at = 0
    while names and (call := _CALL.search(line, at)):
        at = call.end()
        if call[1] in names and call[2].lower() in PAPYRUS_BOOL_FUNCTIONS:
            end = _closed(line, at)
            line = f'{line[:call.start()]}({call[1]} && {line[call.start():end]}){line[end:]}'
            at = end + len(call[1]) + 6
    return line


def _closed(line: str, at: int) -> int:
    """The index after the parenthesis closing the one opened just before `at`."""
    depth = 1
    while depth and at < len(line):
        depth += {'(': 1, ')': -1}.get(line[at], 0)
        at += 1
    return at
