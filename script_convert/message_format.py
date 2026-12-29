"""The printf text of FO3/FNV's and xNVSE's message commands, as a Papyrus String expression."""

import re

from script_convert.constants import papyrus_quoted

#: A specifier: flags, width, precision, letter; or `%%`.
SPEC = re.compile(r'%(?:%|[-+ #0]*\d*(?:\.\d*)?[a-zA-Z])')
#: The specifiers that take no value, and what each prints, as Papyrus source.
_FIXED = {'%%': '%', '%r': '\\n', '%q': '\\"', '%e': ''}


def value_specs(fmt: str) -> list:
    """The specifiers of `fmt` that a value fills."""
    return [m for m in SPEC.finditer(fmt) if m.group(0).lower() not in _FIXED]


def joined(fmt: str, values: list) -> str:
    """`fmt` with its specifiers filled from `values` (Papyrus expressions) in order.

    One left without a value stays as written: `%` is also an ordinary character ("100% done").
    See: docs/fork/nvse_script_language.md#message-text
    """
    pieces, last = [], 0
    for m, value in zip(value_specs(fmt), values):
        pieces += [_literal(fmt[last:m.start()])] if m.start() > last else []
        pieces.append(f'({value} as String)')
        last = m.end()
    pieces += [_literal(fmt[last:])] if last < len(fmt) or not pieces else []
    return ' + '.join(pieces)


def _literal(body: str) -> str:
    """`body` as a Papyrus literal, its fixed specifiers printed."""
    return SPEC.sub(lambda m: _FIXED.get(m.group(0).lower(), m.group(0)), papyrus_quoted(body))
