"""The command row engine.

`_emit_function` grew as a chain of ~135 name-guarded branches, each of which
resolved a receiver, converted a few arguments, registered a property type and
returned one format string.  That is data written as control flow: the only
thing that varies between branches is *which* format string, *how* the receiver
resolves and *what* the arguments must be typed as.  Three more tables
(`ACTOR_METHOD_CALLS`, `FIXED_PROPERTY_CALLS`, `CONSTANT_CALLS`) each carried
one slice of the same data behind its own little engine.

`COMMAND_ROWS` in `constants.py` is now the one table and `emit_row` below the
one engine.

A row's `emit` is a Papyrus template over:

    {ref}   the resolved receiver, per `subj`
    {a0}..  argument n, CONVERTED to Papyrus (default from `defaults`)
    {s0}..  argument n as AUTHORED source text
    {b0}..  argument n as a Papyrus BOOL literal -- TES4 spells these `0`/`1`
    {p0}..  argument n as a PROPERTY name (sanitised), registered by `types`
    {i0}..  argument n cast to Int, but only when it reads as a Float
    {c0}..  argument n cast to Int unconditionally
    {f0}..  argument n cast to Float
    {g0}..  argument n's axis letter, uppercased (it joins a function name)
    {r1}..  arguments n on, converted and comma-joined, at most `max_args`
            in all (default from `defaults` when there are none)
    {fmt}   the WHOLE argument list as one printf-style Papyrus string
    {<v>}   a value only the converter knows -- see `_CONVERTER_VALUES`
    {?n<want>}  the row's first `arm` when argument n reads `want`,
            otherwise its second


`subj` picks how `{ref}` resolves: `ACTOR` promotes a bare `Self` to
`(Self as Actor)` the way every actor-only branch did by hand, `AV` resolves as
an actor WITHOUT that promotion, `OBJREF` routes through the reference an
effect/topic acts on, and `RAW` is the plain converted receiver defaulting to
`Self` -- or to `defaults['ref']`, for a command whose bare form names a fixed
subject rather than the running script (`GetInWorldspace` asks about the
PLAYER).

`types` registers `_property_refs[<arg n source>] = <type>`, which is how a
command tells the property writer that its argument names a Faction/Quest/Spell
rather than a local; `self_type` does the same for a FIXED property the command
always drives (the crime faction, the fame globals), a (name, type) pair or a tuple of them.  `note` marks a command with no Papyrus equivalent: the
call becomes a `;NE:` comment and the expression reads as `emit`, which
defaults to the inert `0` (`None` or `""` where the caller needs that type).
"""

import re

from script_convert.call_types import helper_type
from script_convert.constants import (
    PAPYRUS_BOOL_FUNCTIONS, is_generated_script_type, safe_property_name
)
from script_convert.command_rows import (
    ACTOR, AV, COMMAND_ROWS, COMPARISON_BOOL_FUNCTIONS, OBJREF, RAW
)

from script_convert.resolve_name import record_formid
from script_convert.source import lexer as L
from script_convert.source import nodes as N
from script_convert.symbols import type_of_expr
from script_convert.target import is_fallout4, self_as_actor
from script_convert.command_rows_fallout4 import target_row

#: A placeholder is one atom: `{a0} == {a1}` compares, `Foo({a0})` does not.
_PLACEHOLDER_RE = re.compile(r'\{[^}]*\}')


def _template_compares(template: str) -> bool:
    """Does this row's template render a comparison at its TOP level?

    Rows wrap their own output (`({ref}.GetParentCell() == {a0})`), so the
    enclosing pair is peeled first -- it is exactly as much a Bool either way.
    Depth still matters: `Foo({a0} == {a1})` calls, it does not compare.
    """
    flat = L.unwrap_parens(_PLACEHOLDER_RE.sub('', template or '').strip())
    depth = 0
    for i, ch in enumerate(flat):
        depth += (ch == '(') - (ch == ')')
        if not depth and flat.startswith(L.BOOL_OPS_LONGEST, i):
            return True
    return False


def _template_head(template: str) -> str:
    """Lowercased name a template calls: `X.GetDisabled({r})` -> `getdisabled`."""
    m = _TEMPLATE_HEAD_RE.match((template or '').strip())
    return m.group(1).lower() if m else ''


#: The call at the head of a row template: an optional receiver, then a name.
_TEMPLATE_HEAD_RE = re.compile(r'^\(?(?:[\w.()]*\.)?([A-Za-z_]\w*)\s*\(')


#: Comparison branches no row and no bool table names; getincell is dynamic.
_BRANCH_COMPARISONS = frozenset({'getinworldspace', 'ispcrace'})

#: Commands emitting a comparison; the row half reads TEMPLATES, never output.
COMPARISON_COMMANDS = frozenset(
    name for name, row in COMMAND_ROWS.items()
    if getattr(row, 'emit', None) and not row.note
    and _template_compares(row.emit)) | _BRANCH_COMPARISONS     | COMPARISON_BOOL_FUNCTIONS


def _ref(conv, row, ref_name, extends):
    """The receiver `{ref}` stands for, per the row's `subj`.

    An OBJREF receiver holding a wider handle is cast (_resolve_objref_ref).
    """
    if row.subj == OBJREF:
        return conv._resolve_objref_ref(ref_name, extends)
    if row.subj == RAW:
        if ref_name:
            return conv._convert_ref(ref_name, extends)
        return row.defaults.get('ref', 'Self')
    ref = conv._resolve_self_ref(ref_name, extends,
                                 actor_func=row.subj in (ACTOR, AV))
    # The promotion 10 branches spelled out inline: an actor-only call on a
    # script whose Self is not an Actor needs the cast, or it fails to compile.
    if row.subj == ACTOR and ref == 'Self' and extends != 'Actor':
        ref = self_as_actor()
    if ref_name and 'objref_self' in row.flags and conv.type_of(ref) == 'Form':
        ref = f'({conv._cast(ref, "ObjectReference")})'
    return ref


class _Args(dict):
    """Renders `emit`'s per-argument placeholders, on demand.

    A dict subclass so `str.format_map` drives it: only the placeholders a
    template actually names are converted, so a row costs nothing for the
    arguments it ignores.
    """

    def __init__(self, conv, row, name, extends):
        dict.__init__(self)
        self._c, self._r, self._name, self._e = conv, row, name, extends

    def __missing__(self, key):
        """Render one `{...}` placeholder; see the module docstring for each."""
        if key in _CONVERTER_VALUES:
            return _CONVERTER_VALUES[key](self._c, self._e)
        if key == 'fmt':
            return self._c._format_string_call(self._e)
        if key.startswith('?'):
            return self._arm(int(key[1]), key[2:])
        n = int(key[1:])
        return _KINDS[key[0]](self, n, self._r.defaults.get(n, ''))

    def _arm(self, n: int, want: str) -> str:
        """The row's first arm if argument n reads `want`, else its second."""
        got = self._c.arg_src(n, self._r.defaults.get(n, '')).lower()
        return self._r.arms[0] if got == want.lower() else self._r.arms[1]

    def _axis(self, n: int, default: str) -> str:
        """Argument n's axis letter, uppercased for a function name."""
        return self._c.arg_src(n, default).strip().upper()[:1]

    def _source(self, n: int, default: str) -> str:
        """Argument n as authored text, unquoted."""
        return self._c.arg_src(n, default).strip().strip('"')

    def _property(self, n: int, default: str) -> str:
        """Argument n as a property name, or the value of the command it is; a missing one defaulting to None is None."""
        name = self._c.arg_src(n, default)
        if name == 'None':
            return name
        prop, ptype = property_of(self._c, name), self._r.types.get(n, 'Form')
        nested = nested_form(self._c, n, self._e, ptype)
        if nested and f'{{p{n}}}.' in self._r.emit:
            nested = f'({nested})' if nested != 'None' else ''
        nested = nested or _held(self._c, prop, ptype)
        if is_nested(self._c, n) and not nested:
            _register(self._c.sc.property_refs, prop, ptype)
        return nested or prop

    def _expr(self, n: int, default: str) -> str:
        """Argument n converted to Papyrus, as its parameter's type."""
        return self._c.typed_arg(self._name, n, self._e, default)

    def _float_as_int(self, n: int, default: str) -> str:
        """Argument n, cast to Int only when it reads as a Float."""
        arg, nodes = self._expr(n, default), self._c._arg_nodes
        kinds = [self._c.type_of(arg), helper_type(arg)]
        kinds += [type_of_expr(nodes[n], self._c.type_of)] if n < len(nodes) else []
        return self._c._cast(arg, 'Int') if 'Float' in kinds else arg

    def _int(self, n: int, default: str) -> str:
        """Argument n cast to Int."""
        return self._c._cast(self._expr(n, default), 'Int')

    def _float(self, n: int, default: str) -> str:
        """Argument n cast to Float."""
        return self._c._cast(self._expr(n, default), 'Float')

    def _rest(self, n: int, default: str) -> str:
        """Arguments n on, converted, comma-joined, up to max_args."""
        count = len(self._c.arg_srcs())
        count = count if self._r.max_args is None else min(count, self._r.max_args)
        return ', '.join(self._expr(i, '') for i in range(n, count)) or default

    def _bool(self, n: int, default: str) -> str:
        """Argument n under TES4's truth test: any nonzero value is true.

        A literal folds to `true`/`false` (`SetIgnoreFriendlyHits 3` is on); a
        variable is cast, which Papyrus also reads as nonzero-is-true.
        """
        try:
            return 'true' if float(self._c.arg_src(n, default) or 0) else 'false'
        except ValueError:
            return self._c._cast(self._c.arg_expr(n, self._e, default), 'Bool')


#: A per-argument placeholder's letter -> its renderer; see the module docstring.
_KINDS = {'a': _Args._expr, 'b': _Args._bool, 'c': _Args._int, 'f': _Args._float, 'g': _Args._axis,
          'i': _Args._float_as_int, 'p': _Args._property, 'r': _Args._rest, 's': _Args._source}


def emit_row(conv, row, ref_name, func_name, args_str, extends):
    """Render one `Cmd` row, or its Fallout 4 row when that is the target.  Returns the Papyrus text."""
    row = target_row(row)
    if row.note:
        # `{f}` is the command AS WRITTEN, receiver included: a note that
        # quotes the source has to quote the whole call or it names the wrong
        # thing (`;NE: isActor` for `Target.isActor`).
        written = f'{ref_name}.{func_name}' if ref_name else func_name
        conv._line_comments.append(
            ';NE: ' + row.note.format(f=written, a=args_str or '').rstrip())
        return row.emit
    if row.self_type:
        conv.sc.property_refs.update(row.self_type if isinstance(row.self_type[0], tuple) else (row.self_type,))
    for n, ptype in row.types.items():
        name = conv.arg_src(n)
        if name and not (is_fallout4() and is_nested(conv, n)) and not _held(conv, property_of(conv, name), ptype):
            _register(conv.sc.property_refs, property_of(conv, name), ptype)
    args = _Args(conv, row, func_name, extends)
    if '{ref}' in row.emit:
        args['ref'] = _ref(conv, row, ref_name, extends)
    return row.emit.format_map(args)


def is_nested(conv, n: int) -> bool:
    """Whether argument `n` is itself a command."""
    return n < len(conv._arg_nodes) and isinstance(conv._arg_nodes[n], N.Call)


def nested_form(conv, n: int, extends: str, want: str) -> str:
    """Argument `n`, itself a command (`ListAddForm L (EditorIDToFormID "X")`), as a `want`; '' when it is a name.
    See: docs/fork/nvse_script_language.md#editor-ids
    """
    if not (is_fallout4() and is_nested(conv, n)):
        return ''
    value = conv.arg_expr(n, extends)
    got = conv.type_of(value) or type_of_expr(conv._arg_nodes[n], conv.type_of)
    return value if want in ('Form', got) else conv._cast(value, want)


def _held(conv, prop: str, want: str) -> str:
    """The script's own Form variable `prop` cast to `want`: it holds other kinds too. '' for any other name.
    See: docs/fork/fo4_script_compile.md#ref-one-use
    """
    low = prop.lower()
    form = is_fallout4() and low in conv.sc.local_vars and conv.sc.var_types.get(low) == 'Form'
    return f'({prop} as {want})' if form and want not in ('Form', 'ObjectReference') else ''


def _register(refs: dict, prop: str, ptype: str) -> None:
    """Type `prop` as `ptype`, keeping a native type (Weapon, Book) over a generic Form or ObjectReference.
    See: docs/fork/fo4_script_compile.md#region-case
    """
    current = refs.get(prop, '')
    if ptype not in ('Form', 'ObjectReference') or not current or is_generated_script_type(current):
        refs[prop] = ptype


def property_of(conv, name: str) -> str:
    """The property `name` names: its record's EditorID as `record_property` keys it."""
    fid, name = record_formid(conv, name) if conv.xref is not None else ('', name)
    return safe_property_name(conv.xref.formid_to_edid.get(fid, name) if fid else name)


#: Values a row names that come from the CONVERTER rather than from the call.
_CONVERTER_VALUES = {
    'destroyed': lambda conv, extends: conv._destroyed_formlist(),
    'event_actor': lambda conv, extends: conv._current_event_actor_param(),
    'self_ref': lambda conv, extends: conv._self_reference(extends),
    'action_ref': lambda conv, extends: conv._get_action_ref_param(),
}


#: Commands converting to a Bool call. A MAP row's `emit` is a bare name.
BOOL_TEMPLATE_COMMANDS = frozenset(
    name for name, row in COMMAND_ROWS.items()
    if getattr(row, 'emit', None) and not row.note
    and (_template_head(row.emit) in PAPYRUS_BOOL_FUNCTIONS
         or row.emit.strip().rsplit('.', 1)[-1].lower()
         in PAPYRUS_BOOL_FUNCTIONS))


#: Commands with no Papyrus equivalent: an inert literal plus a `;NE:` marker.
INERT_COMMANDS = frozenset(
    name for name, row in COMMAND_ROWS.items() if row.note)
