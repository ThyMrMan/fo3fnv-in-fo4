"""The Papyrus type a rendered call yields: the commands' table, else the function's own declaration in our helpers."""

import re
from functools import lru_cache
from pathlib import Path

from script_convert import command_rows_fallout4 as _fo4_rows
from script_convert.constants import RETURN_TYPES
from script_convert.target import is_fallout4

#: The folder of the helper scripts a converted script calls.
_STATIC = Path(__file__).resolve().parent / 'static_scripts'
#: Fallout 4's helpers by script name (lower), later files adding to earlier ones.
_HELPERS = {'f3nv_extender': ('fallout4/F3NV_Extender.psc',),
            'tes4polyfill': ('TES4Polyfill.psc', 'fallout4/overrides/TES4Polyfill.psc')}
#: A helper function's header: type, name.
_HEADER = re.compile(r'^\s*(\w+(?:\[\])?)\s+Function\s+(\w+)\s*\(', re.M | re.I)
#: A value that is one call of a helper's function, as far as its opening bracket.
_HELPER_CALL = re.compile(r'(f3nv_extender|tes4polyfill)\.(\w+)\(', re.I)


def call_return_type(value: str) -> str:
    """The Papyrus type a rendered call yields, '' when no table says. Only the name of the call that makes the
    value is read: `GetLinkedRef()` is an ObjectReference wherever it appears.
    See: docs/fork/nvse_script_language.md#value-types
    """
    name = outermost_call(value)
    if not name:
        return ''
    return RETURN_TYPES.get(name) or ('Bool' if name in _fo4_rows.BOOL_CALLS else '') or helper_type(value)


def helper_type(value: str) -> str:
    """The declared type of `value` when it is, as a whole, one call of a Fallout 4 helper's function; else ''."""
    text = value.strip()
    found = _HELPER_CALL.match(text)
    if not (found and is_fallout4() and _closes_at_end(text, found.end() - 1)):
        return ''
    return _declared(found.group(1).lower()).get(found.group(2).lower(), '')


@lru_cache(maxsize=None)
def _declared(helper: str) -> dict:
    """{function (lower): the type it is declared to return} of one helper script."""
    out = {}
    for name in _HELPERS[helper]:
        out |= {fn.lower(): kind for kind, fn in _HEADER.findall((_STATIC / name).read_text(encoding='utf-8'))}
    return out


def _closes_at_end(text: str, start: int) -> bool:
    """Whether the bracket opening at `start` is closed by the last character of `text`."""
    depth, quoted = 0, False
    for i in range(start, len(text)):
        if text[i] == '"' and text[i - 1] != '\\':
            quoted = not quoted
        elif not quoted:
            depth += (text[i] == '(') - (text[i] == ')')
            if not depth:
                return i == len(text) - 1
    return False


def outermost_call(value: str) -> str:
    """The name of the call that makes this value, in lower case.

    A chain is typed by its last link: `Game.GetPlayer().PlaceAtMe(x)` yields what PlaceAtMe yields. A native
    written bare (`GetTargetActor`) has no brackets, and names itself.
    """
    text = value.strip()
    depth, tail = 0, text
    for i, ch in enumerate(text):
        if ch == '(':
            if depth == 0:
                tail = text[:i]
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0 and text[i + 1:i + 2] == '.':
                tail = text[i + 2:].partition('(')[0] or tail
    return tail.rsplit('.', 1)[-1].strip().lower()
