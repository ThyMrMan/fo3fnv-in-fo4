"""The printf text of FO3/FNV's and xNVSE's message commands, as a Papyrus String expression."""

import re

from script_convert.constants import papyrus_quoted
from script_convert.target import is_fallout4

#: A value that ends in a cast.
_CASTS = re.compile(r' as \w+$')
#: What a MessageExAlt text names before its last bar: an icon, a sound (`$name`), a face (`#3`).
_MESSAGE_ART = re.compile(r'^(?:[^|]*\|)+(?=.)', re.S)

#: A specifier: flags, width, precision, letter; or `%%`.
SPEC = re.compile(r'%(?:%|[-+ #0]*\d*(?:\.\d*)?[a-zA-Z])')
#: The specifiers that take no value, and what each prints, as Papyrus source.
_FIXED = {'%%': '%', '%r': '\\n', '%q': '\\"', '%e': ''}


def value_specs(fmt: str) -> list:
    """The specifiers of `fmt` that a value fills."""
    return [m for m in SPEC.finditer(fmt) if m.group(0).lower() not in _FIXED]


def _operand(value: str) -> str:
    """`value` for one more cast: Papyrus takes no `x as Int as String`."""
    return f'({value})' if _CASTS.search(value) else value


def as_text(value: str, ptype: str = '', spec: str = '%g') -> str:
    """`value` as a String: a Float, or a Var under `%f`, by `spec`.
    See: docs/fork/nvse_script_language.md#message-text
    """
    made, number = f'({_operand(value)} as String)', ptype == 'Float' or ptype == 'Var' and spec[-1] in 'fF'
    return f'F3NV_Extender.FormatText("{spec}", 1, {made})' if number and is_fallout4() else made


def without_art(body: str) -> str:
    """A MessageExAlt text without the icon and sound it names."""
    return _MESSAGE_ART.sub('', body)


def joined(fmt: str, values: list) -> str:
    """`fmt` with its specifiers filled from `values` (Papyrus expression, its type) in order.

    One left without a value stays as written: `%` is also an ordinary character ("100% done").
    See: docs/fork/nvse_script_language.md#message-text
    """
    pieces, last = [], 0
    for m, (value, ptype) in zip(value_specs(fmt), values):
        pieces += [_literal(fmt[last:m.start()])] if m.start() > last else []
        pieces.append(as_text(value, ptype, m.group(0)))
        last = m.end()
    pieces += [_literal(fmt[last:])] if last < len(fmt) or not pieces else []
    return ' + '.join(pieces)


def _literal(body: str) -> str:
    """`body` as a Papyrus literal, its fixed specifiers printed."""
    return SPEC.sub(lambda m: _FIXED.get(m.group(0).lower(), m.group(0)), papyrus_quoted(body))
