"""xNVSE functions kept in files of their own: `CompileScript "<path>"` gives the function in that file under
`Data\\NVSE\\user_defined_functions`. Each file converts as a script named by its path (script_runner), so here the
command becomes that name, and everything that takes a function by its name takes it.

See: docs/fork/nvse_script_language.md#function-files
"""

import collections
import posixpath
import re

from script_convert.source.lexer import T, Token

#: The command, and the prefix of the script a function's file converts as.
COMMAND, PREFIX = 'compilescript', 'F3NVFile_'
#: The command and its literal path in a script's text.
USE = re.compile(r'\bCompileScript\s*\(?\s*"([^"\n]+)"', re.I)


def script_name(path: str) -> str:
    """The EditorID of function file `path`'s script; any case, either slash."""
    whole = posixpath.normpath(path.lower().replace('\\', '/'))
    return PREFIX + re.sub(r'\W+', '_', whole).strip('_')


def named(toks: list) -> list:
    """`toks` with each function file, and each variable for one, as its name."""
    if not any(t.is_ident(COMMAND) for t in toks):
        return toks
    return _variables(_commands(toks))


def _commands(toks: list) -> list:
    """`toks` with each command as its file's name, its brackets gone; one whose path is not a literal stays."""
    out, i = [], 0
    toks = [t for n, t in enumerate(toks) if not (_bracketed(toks, n - 1) or _bracketed(toks, n - 3))]
    while i < len(toks):
        if not (toks[i].is_ident(COMMAND) and toks[i + 1].kind is T.STRING):
            out.append(toks[i])
            i += 1
            continue
        name = Token(T.IDENT, script_name(toks[i + 1].text.strip('"')), toks[i].line, toks[i].col)
        i += 3 if toks[i + 2].kind is T.NUMBER else 2
        if out and out[-1].is_op('(') and toks[i].is_op(')'):
            out.pop()
            i += 1
        out.append(name)
    return out


def _bracketed(toks: list, i: int) -> bool:
    """Whether token `i` is the command with its path in brackets."""
    return i >= 0 and toks[i].is_ident(COMMAND) and toks[i + 1].is_op('(') and toks[i + 2].kind is T.STRING \
        and toks[i + 3].is_op(')')


def _variables(toks: list) -> list:
    """`toks` without the variables set once in the script, to a function's file: each use is the function's name."""
    sets, spans = collections.Counter(), {}
    for i, tok in enumerate(toks):
        start = _target(toks, i)
        if start is None:
            continue
        low = toks[start].text.lower()
        sets[low] += 1
        value, *after = toks[i + 1:i + 3]
        if value.text.startswith(PREFIX) and after and after[0].kind in (T.NEWLINE, T.COMMENT, T.EOF):
            spans[low] = (start, i + 2, value)
    spans = {low: span for low, span in spans.items() if sets[low] == 1}
    dropped = {i for start, end, _value in spans.values() for i in range(_statement(toks, start), end)}
    values = {low: value for low, (_start, _end, value) in spans.items()}
    return [values[t.text.lower()] if t.kind is T.IDENT and t.text.lower() in values and not _declared(toks, i) else t
            for i, t in enumerate(toks) if i not in dropped]


def _target(toks: list, i: int) -> 'int | None':
    """The index of the variable the `=`, `:=` or `to` at `i` sets; None at any other token."""
    if i and toks[i - 1].kind is T.IDENT:
        if toks[i].is_op('=', ':=') or toks[i].is_ident('to') and i > 1 and toks[i - 2].is_ident('set'):
            return i - 1
    return None


def _declared(toks: list, i: int) -> bool:
    """Whether the name at `i` is being declared."""
    return i > 0 and toks[i - 1].is_ident('ref', 'reference')


def _statement(toks: list, start: int) -> int:
    """Where the statement setting the variable at `start` begins."""
    if start and toks[start - 1].is_ident('let', 'set'):
        return start - 1
    return start + 1 if _declared(toks, start) else start
