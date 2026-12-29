"""xNVSE's script language on Fallout 4: operators, arrays and string commands, lowered before emission.

`lower` rewrites the xNVSE parts of an expression into `Raw` nodes holding finished Papyrus, which the
expression emitter passes through, so everything else in the statement converts as before. A read of an
array element is a `Var`, which Papyrus accepts only in `If`, `!`, string concatenation and casts, so
every read is cast to what its position wants.
See: docs/fork/nvse_script_language.md#arrays
"""

from __future__ import annotations

import dataclasses

from script_convert.command_rows import param_types
from script_convert.constants import papyrus_quoted, safe_property_name
from script_convert.message_format import as_text, joined, value_specs
from script_convert.emit import expr as E
from script_convert.record_names import active_plugins
from script_convert.symbols import needs_actor, type_of_expr
from script_convert.target import ARRAY_TYPE, is_fallout4
from script_convert.source import nodes as N

#: The Papyrus scripts of the array functions (Cleanroom UI, fo4_import.cleanroom) and of arrays inside arrays (ours).
ARRAY, NESTED = 'CRUI_Array', 'F3NV_Arrays'
#: Arguments CRUI_Array.List takes after its count (xNVSE ar_List takes at most 20); unused ones pass None.
LIST_SLOTS = 20
#: xNVSE's ar_BadNumericIndex (Commands_Array.cpp `s_arrayErrorCodeNum`).
BAD_NUMERIC_INDEX = '-99999'
#: Comparison operators: each side is cast to the other's type.
_COMPARE = frozenset({'==', '!=', '<>', '<', '>', '<=', '>='})
#: Arithmetic operators: an element read is a Float there.
_ARITH = frozenset({'+', '-', '*', '/', '%'})
#: xNVSE's integer operators -> F4SE's Math native.
_BITWISE = {'|': 'LogicalOr', '&': 'LogicalAnd', '<<': 'LeftShift', '>>': 'RightShift'}
#: Unary operators only xNVSE has.
_NVSE_UNARY = frozenset({'*', '&', '#', '$', '~'})
#: Array commands that return an array.
_ARRAY_MAKERS = frozenset({
    'ar_construct', 'ar_list', 'ar_map', 'ar_null', 'ar_copy', 'ar_deepcopy',
    'ar_keys', 'ar_range', 'ar_sort', 'ar_sortalpha', 'ar_unique', 'ar_packed', 'ar_init', 'ar_initialize',
    'getlistforms', 'listtoarray', 'getkeywordforms', 'sv_split',
    'getinisection', 'getinisectionnames', 'getfilesinfolder', 'getfiles',
    'getfoldersinfolder', 'getfolders', 'getactorsbyprocessinglevel', 'getrefs', 'getrefsincell',
    'glta', 'getloadedtypearray',
})
#: Array commands -> (CRUI_Array function, Papyrus result type, which arguments are arrays).
_ARRAY_CALLS = {
    'ar_size': ('Size', 'Int', (0,)), 'ar_haskey': ('HasKey', 'Bool', (0,)),
    'ar_find': ('Find', '', (1,)), 'ar_append': ('Append', 'Bool', (0,)),
    'ar_erase': ('Erase', 'Int', (0,)), 'ar_copy': ('Copy', ARRAY_TYPE, (0,)),
    'ar_deepcopy': ('DeepCopy', ARRAY_TYPE, (0,)),
}
#: Array commands -> (TES4Polyfill function, Papyrus result type, array arg positions, int arg positions).
_POLY_ARRAY_CALLS = {
    'ar_keys': ('ArrayKeys', ARRAY_TYPE, (0,), ()), 'ar_packed': ('ArrayPacked', ARRAY_TYPE, (0,), ()),
    'ar_unique': ('ArrayUnique', ARRAY_TYPE, (0,), ()), 'ar_cat': ('ArrayCat', 'Bool', (0, 1), ()),
    'ar_insert': ('ArrayInsert', 'Bool', (0,), (1,)), 'ar_insertrange': ('ArrayInsertRange', 'Bool', (0, 2), (1,)),
    'ar_first': ('ArrayFirst', '', (0,), ()),
    'ar_last': ('ArrayLast', '', (0,), ()), 'ar_count': ('ArrayCount', 'Int', (1,), ()),
    'ar_deepequals': ('ArrayEquals', 'Bool', (0, 1), ()), 'ar_getnth': ('ArrayGetNth', '', (0,), (1,)),
    'ar_dump': ('ArrayDump', 'Int', (0,), ()), 'ar_dumpf': ('ArrayDump', 'Int', (0,), ()),
    'ar_dumpid': ('ArrayDump', 'Int', (0,), ()),
}
#: Extra xNVSE calls lowered directly in this module (not in _ARRAY_CALLS/_POLY_ARRAY_CALLS).
_EXTRA_NVSE = frozenset({'ar_exists', 'ar_next', 'ar_prev', 'ar_resize', 'dispatchevent', 'dispatcheventalt'})
#: Zero-argument array commands, read bare: their Papyrus value and type.
_ARRAY_CONSTANTS = {'ar_null': ('None', ARRAY_TYPE), 'ar_badnumericindex': (BAD_NUMERIC_INDEX, 'Float'),
                    'ar_badstringindex': ('""', 'String'),
                    'getteammates': ('TES4Polyfill.TeammateArray()', ARRAY_TYPE)}


# ---------------------------------------------------------------------------
# What is xNVSE
# ---------------------------------------------------------------------------

def _name(node) -> str:
    """The lower-cased command a Call, Ident or dotted constant names, else ''."""
    if isinstance(node, (N.Call, N.Ident)) or isinstance(node, N.Member) and node.name.lower() in _ARRAY_CONSTANTS:
        return node.name.lower()
    return ''


def is_array(conv, node) -> bool:
    """Does `node` evaluate to an xNVSE array?"""
    if _name(node) in _ARRAY_CONSTANTS:
        return _ARRAY_CONSTANTS[_name(node)][1] == ARRAY_TYPE
    if isinstance(node, N.Ident):
        return conv.type_of(node.name) == ARRAY_TYPE
    if isinstance(node, N.Member):
        return conv.remote_type_of(f'{E.emit_bare(conv, node.owner)}.{node.name}') == ARRAY_TYPE
    if isinstance(node, N.Unary):
        return node.op == '&'
    if _name(node) == 'call':
        return type_of_expr(node, conv.type_of) == ARRAY_TYPE
    return _name(node) in _ARRAY_MAKERS


def _is_nvse(conv, node) -> bool:
    """Is `node` itself an xNVSE construct the emitter cannot convert?"""
    if isinstance(node, N.Index):
        return True
    if isinstance(node, N.Unary):
        return node.op in _NVSE_UNARY
    if isinstance(node, N.BinOp):
        return node.op == '^' or node.op in _BITWISE
    low = _name(node)
    return (low in _ARRAY_CALLS or low in _POLY_ARRAY_CALLS or low in _EXTRA_NVSE
            or low in _ARRAY_MAKERS or low in _ARRAY_CONSTANTS or low == 'sv_construct'
            or is_array(conv, node))


def uses_nvse(conv, node) -> bool:
    """Does any part of expression `node` need lowering? Always False off Fallout 4."""
    return is_fallout4() and any(_is_nvse(conv, n) for n in N.walk_expr(node))


# ---------------------------------------------------------------------------
# Lowering
# ---------------------------------------------------------------------------

def lower(conv, node, extends: str, want: str = ''):
    """`node`, its xNVSE parts Raw Papyrus, for a `want`-typed position."""
    if node is None or not uses_nvse(conv, node):
        return node
    return _lower(conv, node, extends, want)


def _raw(node, text: str, ptype: str = '') -> N.Raw:
    """`text`, a `ptype`, as a Raw node standing where `node` stood."""
    return N.Raw(text, line=node.line, ptype=ptype if ptype != 'Var' else '')


def _read(node, element: str, want: str) -> N.Raw:
    """The array read `element` as a `want`, itself kept for another cast."""
    return dataclasses.replace(_raw(node, _cast(element, want), want), element=element)


def _cast(text: str, want: str) -> str:
    """An element read (`Var`) as `want`; '' leaves it a Var."""
    if not want or want == 'Var':
        return text
    if want == ARRAY_TYPE:
        return f'{NESTED}.ArrayOf({text})'
    return f'({text} as {want})'


def _lower(conv, node, extends: str, want: str):
    """`lower` without the fast path."""
    if isinstance(node, N.Index):
        return _read(node, f'{ARRAY}.Get({array_text(conv, node.target, extends)}, '
                           f'{value_text(conv, node.index, extends)})', want)
    if isinstance(node, N.Unary):
        return _unary(conv, node, extends, want)
    if isinstance(node, N.BinOp):
        return _binop(conv, node, extends, want)
    if isinstance(node, N.Member) and not is_array(conv, node):
        return dataclasses.replace(node, owner=_lower(conv, node.owner, extends, _receiver_type(node.name)))
    if _name(node) in _ARRAY_CONSTANTS:
        return _raw(node, *_ARRAY_CONSTANTS[_name(node)])
    if isinstance(node, N.Call):
        return _call(conv, node, extends, want)
    return node


def _unary(conv, node: N.Unary, extends: str, want: str):
    """`*` unbox, `&` box, `#` to number, `$` to string/name, `~` every bit turned; the rest keep their operator."""
    if node.op == '~':
        return _raw(node, f'Math.LogicalNot({text(conv, node.operand, extends, "Int")})', 'Int')
    if node.op == '*':
        return _read(node, f'{ARRAY}.Unbox({array_text(conv, node.operand, extends)})', want)
    if node.op == '&':
        return _raw(node, f'{ARRAY}.Box({value_text(conv, node.operand, extends)})', ARRAY_TYPE)
    if node.op == '#':
        return _raw(node, f'({text(conv, node.operand, extends, "String")} as Float)', 'Float')
    if node.op == '$':
        got = type_of_expr(node.operand, conv.type_of)
        if got and got.lower() not in {'int', 'float', 'bool', 'string', 'var', 'var[]'}:
            return _raw(node, f'{text(conv, node.operand, extends, got)}.GetName()', 'String')
        if got == 'String':
            return _raw(node, text(conv, node.operand, extends, 'String'), 'String')
        return _raw(node, as_text(text(conv, node.operand, extends, ""), got), 'String')
    inner = 'Bool' if node.op == '!' else want
    return dataclasses.replace(node, operand=_lower(conv, node.operand, extends, inner))


def _binop(conv, node: N.BinOp, extends: str, want: str):
    """Each side lowered for its operator: compared against the other side's type, Float in arithmetic."""
    if node.op == '^':
        return _raw(node, f'Math.Pow({text(conv, node.left, extends, "Float")}, '
                          f'{text(conv, node.right, extends, "Float")})', 'Float')
    if node.op in _BITWISE:
        return _raw(node, f'Math.{_BITWISE[node.op]}({text(conv, node.left, extends, "Int")}, '
                          f'{text(conv, node.right, extends, "Int")})', 'Int')
    if node.op in ('==', '!=', '<>') and _untyped_pair(conv, node):
        same = f'{ARRAY}.SameValue({text(conv, node.left, extends)}, {text(conv, node.right, extends)})'
        return _raw(node, same if node.op == '==' else f'!{same}', 'Bool')
    if node.op in _COMPARE:
        left, right = _side_type(conv, node.right), _side_type(conv, node.left)
    elif node.op in _ARITH:
        left = right = 'String' if 'String' in (_side_type(conv, node.left), _side_type(conv, node.right)) \
            and node.op == '+' else 'Float'
    else:
        left = right = 'Bool'
    return dataclasses.replace(node, left=_lower(conv, node.left, extends, left),
                               right=_lower(conv, node.right, extends, right))


def _untyped_pair(conv, node: N.BinOp) -> bool:
    """Whether `node` compares an array element with another, or with 0.

    See: docs/fork/nvse_script_language.md#array-arguments
    """
    sides = (node.left, node.right)
    read = [isinstance(s, N.Index) and not is_array(conv, s) for s in sides]
    return any(read) and all(r or isinstance(s, N.Literal) and s.text.strip() == '0' for r, s in zip(read, sides))


def _side_type(conv, node) -> str:
    """The type to cast an element read compared with or combined with `node`: its own, else Float."""
    low = _name(node)
    if low in _ARRAY_CONSTANTS:
        return _ARRAY_CONSTANTS[low][1]
    if low in _ARRAY_CALLS:
        return _ARRAY_CALLS[low][1] or 'Float'
    if low in _POLY_ARRAY_CALLS:
        return _POLY_ARRAY_CALLS[low][1] or 'Float'
    if low in ('ar_exists', 'dispatchevent', 'dispatcheventalt'):
        return 'Bool'
    got = type_of_expr(node, conv.type_of) if not _is_nvse(conv, node) else ''
    return 'Float' if got in ('', 'Int', 'Bool', 'GlobalVariable') else got


def _receiver_type(command: str) -> str:
    """The type an element read is cast to when `command` is called on it."""
    return 'Actor' if needs_actor(command) else 'ObjectReference'


def _call(conv, node: N.Call, extends: str, want: str):
    """An array or string command as Papyrus; any other command with its arguments and receiver lowered."""
    low = _name(node)
    if low == 'ar_foreach':
        return node
    if (low in _ARRAY_CALLS or low in _POLY_ARRAY_CALLS or low in _EXTRA_NVSE
            or low in _ARRAY_MAKERS or low == 'sv_construct'):
        return _raw(node, _array_call(conv, node, extends, want), _array_type(low))
    receiver = _lower(conv, node.receiver, extends, _receiver_type(low)) if node.receiver is not None else None
    types = param_types(low)
    if low == 'call' and node.args and conv.xref:
        types = dict(enumerate(conv.xref.user_functions.takes.get(E.emit_source(node.args[0]).lower(), ()), 1))
    args = tuple(_lower(conv, a, extends, types.get(i, 'Form')) for i, a in enumerate(node.args))
    return dataclasses.replace(node, receiver=receiver, args=args)


def _plugin_literal() -> str:
    """Papyrus string literal for the active plugin, or '""' outside a build."""
    plugins = active_plugins()
    return papyrus_quoted(plugins[-1]) if plugins else '""'


def _int_arg(conv, node, extends: str) -> str:
    """`node` as a Papyrus Int expression."""
    if isinstance(node, N.Literal) and node.text.strip().lstrip('-').isdigit():
        return node.text.strip()
    return f'({text(conv, node, extends, "Int")} as Int)'


def _bool_expr(conv, args, index: int, extends: str) -> str:
    """Optional argument `index` as a Papyrus Bool literal or expression."""
    if len(args) <= index:
        return 'false'
    if isinstance(args[index], N.Literal) and args[index].text.strip().lstrip('-').replace('.', '', 1).isdigit():
        return 'true' if float(args[index].text.strip()) else 'false'
    return f'({text(conv, args[index], extends, "Float")} != 0)'


def _list_expr(conv, args, extends: str) -> str:
    """`CRUI_Array.List(...)` packing up to `LIST_SLOTS` values."""
    items = [value_text(conv, a, extends) for a in args[:LIST_SLOTS]]
    return f'{ARRAY}.List({", ".join([str(len(items))] + items + ["None"] * (LIST_SLOTS - len(items)))})'


def _map_expr(conv, args, extends: str) -> str:
    """`Ar_Map k::v, ...`. See: docs/fork/nvse_script_language.md#array-arguments"""
    pairs = [a for a in args if isinstance(a, N.Pair)]
    keys, values = (_list_expr(conv, [getattr(p, side) for p in pairs], extends) for side in ('key', 'value'))
    return f'TES4Polyfill.ArrayMap({keys}, {values})'


def _cell_arg(conv, node, extends: str) -> str:
    """Cell argument for GetRefsInCell: variable/expression or declared Cell property."""
    if isinstance(node, N.Ident) and not conv.type_of(node.name):
        prop = safe_property_name(node.name)
        conv.sc.property_refs.setdefault(prop, 'Cell')
        return prop
    return text(conv, node, extends, 'Cell')


def _refs_call(conv, node: N.Call, extends: str) -> str:
    """GetRefs or GetRefsInCell; distance and angle count from the calling reference.

    See: docs/fork/nvse_script_language.md#get-refs
    """
    args, name, call = node.args, 'GetRefs', []
    if _name(node) == 'getrefsincell':
        name, call, args = 'GetRefsInCell', [_cell_arg(conv, args[0], extends) if args else 'None'], args[1:]
    call += [_int_arg(conv, args[i], extends) if len(args) > i else '0' for i in (0, 1)]
    if len(args) > 3:
        call += [f'({text(conv, args[3], extends, "Float")} as Float)',
                 f'({text(conv, args[4], extends, "Float")} as Float)' if len(args) > 4 else '-1.0',
                 text(conv, args[5], extends, 'Form') if len(args) > 5 else 'None']
        own = 'Self' if extends in ('ObjectReference', 'Actor') else 'None'
        call.append(text(conv, node.receiver, extends, 'ObjectReference') if node.receiver is not None else own)
    return f'TES4Polyfill.{name}({", ".join(call)})'


def _io_array_call(conv, node: N.Call, extends: str) -> 'str | None':
    """INI section/directory listing and cell/actor scan commands returning a CRUI_Array."""
    low, args = _name(node), node.args
    if low == 'getinisection':
        sec = text(conv, args[0], extends, 'String') if args else '""'
        ini = text(conv, args[1], extends, 'String') if len(args) > 1 else '""'
        plug = _plugin_literal()
        return (f'TES4Polyfill.PairsToMap(F3NV_Extender.GetINISectionKeys({sec}, {ini}, {plug}), '
                f'F3NV_Extender.GetINISectionVals({sec}, {ini}, {plug}), {_bool_expr(conv, args, 2, extends)})')
    if low == 'getinisectionnames':
        ini = text(conv, args[0], extends, 'String') if args else '""'
        return f'TES4Polyfill.StringsToArray(F3NV_Extender.GetINISectionNames({ini}, {_plugin_literal()}))'
    if low in ('getfilesinfolder', 'getfiles', 'getfoldersinfolder', 'getfolders'):
        path = text(conv, args[0], extends, 'String') if args else '""'
        pat = text(conv, args[1], extends, 'String') if len(args) > 1 else '"*"'
        folders = 'true' if low.startswith('getfolders') else 'false'
        return f'TES4Polyfill.StringsToArray(F3NV_Extender.ListDirectory({path}, {pat}, {folders}))'
    if low == 'getactorsbyprocessinglevel':
        lvl = _int_arg(conv, args[0], extends) if args else '0'
        return f'TES4Polyfill.GetActorsByLevel({lvl})'
    if low in ('getrefs', 'getrefsincell'):
        return _refs_call(conv, node, extends)
    if low in ('glta', 'getloadedtypearray'):
        ft = _int_arg(conv, args[0], extends) if args else '0'
        return f'TES4Polyfill.LoadedTypeForms({ft})'
    return None


def _extra_array_call(conv, node: N.Call, extends: str, want: str) -> 'str | None':
    """Extended ar_* helpers and DispatchEvent/DispatchEventAlt."""
    low, args = _name(node), node.args
    if low == 'ar_exists':
        return f'({ARRAY}.Kind({array_text(conv, args[0], extends)}) != 0)' if args else 'False'
    if low in ('ar_next', 'ar_prev') and len(args) >= 2:
        delta = 1 if low == 'ar_next' else -1
        call = f'TES4Polyfill.ArrayStep({array_text(conv, args[0], extends)}, {value_text(conv, args[1], extends)}, {delta})'
        return _cast(call, want or 'Float')
    if low in ('ar_sort', 'ar_sortalpha') and args:
        alpha = 'true' if low == 'ar_sortalpha' else 'false'
        return f'TES4Polyfill.ArraySort({array_text(conv, args[0], extends)}, {_bool_expr(conv, args, 1, extends)}, {alpha})'
    if low == 'ar_range' and len(args) >= 2:
        step = _int_arg(conv, args[2], extends) if len(args) > 2 else '1'
        return f'TES4Polyfill.ArrayRange({_int_arg(conv, args[0], extends)}, {_int_arg(conv, args[1], extends)}, {step})'
    if low in ('ar_init', 'ar_initialize') and len(args) >= 2:
        return f'TES4Polyfill.ArrayInit({_int_arg(conv, args[0], extends)}, {value_text(conv, args[1], extends)})'
    if low == 'ar_resize' and len(args) >= 2:
        pad = value_text(conv, args[2], extends) if len(args) > 2 else 'None'
        return f'TES4Polyfill.ArrayResize({array_text(conv, args[0], extends)}, {_int_arg(conv, args[1], extends)}, {pad})'
    if low == 'dispatchevent' and args:
        ev = text(conv, args[0], extends, 'String')
        payload = array_text(conv, args[1], extends) if len(args) > 1 else 'None'
        return f'TES4Polyfill.DispatchEvent({ev}, {payload})'
    if low == 'dispatcheventalt' and args:
        ev = text(conv, args[0], extends, 'String')
        return f'TES4Polyfill.DispatchEvent({ev}, {_list_expr(conv, args[1:], extends)})'
    return None


def _array_type(low: str) -> str:
    """The Papyrus type array command `low` answers with, '' where it depends on the array."""
    found = _ARRAY_CALLS.get(low) or _POLY_ARRAY_CALLS.get(low)
    if found:
        return found[1]
    return 'String' if low == 'sv_construct' else ARRAY_TYPE if low in _ARRAY_MAKERS else ''


def _array_call(conv, node: N.Call, extends: str, want: str) -> str:
    """Papyrus for one array command, DispatchEvent, INI/directory scan, or sv_Construct."""
    low = _name(node)
    if low == 'sv_construct':
        return format_text(conv, node.args, extends)
    if low == 'ar_construct':
        kind = node.args[0].text if node.args and isinstance(node.args[0], N.Literal) else '"Array"'
        return f'{ARRAY}.Construct({kind})'
    if low in ('ar_list', 'ar_map'):
        return (_list_expr if low == 'ar_list' else _map_expr)(conv, node.args, extends)
    if low in ('getlistforms', 'listtoarray'):
        flst = as_form_list(conv, node.args[0], text(conv, node.args[0], extends, 'FormList')) if node.args else 'None'
        return f'TES4Polyfill.ListToArray({flst})'
    if low == 'getkeywordforms':
        kw = text(conv, node.args[0], extends, 'String') if node.args else '""'
        return f'{ARRAY}.FromForms(F3NV_Extender.GetKeywordForms({kw}))'
    if low == 'sv_split':
        src = text(conv, node.args[0], extends, 'String') if node.args else '""'
        delim = text(conv, node.args[1], extends, 'String') if len(node.args) > 1 else '" "'
        return f'TES4Polyfill.StringsToArray(F3NV_Extender.StrSplit({src}, {delim}))'
    found = _io_array_call(conv, node, extends) or _extra_array_call(conv, node, extends, want)
    if found is not None:
        return found
    if low in _POLY_ARRAY_CALLS:
        func, rtype, arrays, ints = _POLY_ARRAY_CALLS[low]
        args = [array_text(conv, a, extends) if i in arrays
                else _int_arg(conv, a, extends) if i in ints
                else value_text(conv, a, extends) for i, a in enumerate(node.args)]
        call = f'TES4Polyfill.{func}({", ".join(args)})'
        return call if rtype else _cast(call, want or 'Float')
    if low == 'ar_erase' and len(node.args) == 1:
        return f'{ARRAY}.Clear({array_text(conv, node.args[0], extends)})'
    func, rtype, arrays = _ARRAY_CALLS[low]
    args = [array_text(conv, a, extends) if i in arrays else value_text(conv, a, extends)
            for i, a in enumerate(node.args)]
    call = f'{NESTED if func == "DeepCopy" else ARRAY}.{func}({", ".join(args)})'
    return call if rtype else _cast(call, want or 'Float')


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

def text(conv, node, extends: str, want: str = '') -> str:
    """Papyrus for `node` lowered for a `want` position."""
    return E.emit(conv, lower(conv, node, extends, want), extends)


def typed_text(conv, node, extends: str, want: str) -> str:
    """Papyrus for `node` as a `want`: an array, a number or text cast to it, or a form, where a bare 0 is none."""
    if want == ARRAY_TYPE:
        return array_text(conv, node, extends)
    if want and getattr(node, 'element', ''):
        return _cast(node.element, want)
    if want == 'Form' and isinstance(node, N.Literal) and not node.is_string:
        return 'None'
    got = type_of_expr(node, conv.type_of)
    value = text(conv, node, extends, want)
    plain = want in ('Int', 'Float', 'Bool', 'String') and got not in ('', want) and not uses_nvse(conv, node)
    return conv._cast(value, want) if plain else value


def as_form_list(conv, node, papyrus: str) -> str:
    """`papyrus`, converted from `node`, as a FormList: a Form one is cast."""
    return f'({papyrus} as FormList)' if type_of_expr(node, conv.type_of) == 'Form' else papyrus


def value_text(conv, node, extends: str) -> str:
    """Papyrus for a value stored as a Var: an array goes through VarOf, and a quoted name is a text."""
    if isinstance(node, N.Literal) and node.is_string:
        return papyrus_quoted(node.text[1:-1])
    if is_array(conv, node):
        return f'{NESTED}.VarOf({array_text(conv, node, extends)})'
    return text(conv, node, extends)


def array_text(conv, node, extends: str) -> str:
    """Papyrus for `node` used as an array; anything that is not one (an unconverted command) is a noted None."""
    if isinstance(node, N.Literal) and node.text.strip() == '0':
        return 'None'
    if is_array(conv, node) or isinstance(node, (N.Index, N.Unary)) or _name(node) in _ARRAY_CONSTANTS:
        return text(conv, node, extends, ARRAY_TYPE)
    conv._line_comments.append(f';NE: {E.emit_source(node)} - not an xNVSE array this converter makes')
    return 'None'


def format_values(args, after: int) -> int:
    """How many of `args` the format at args[0] takes, `after` more being needed."""
    if not (args and isinstance(args[0], N.Literal) and args[0].is_string):
        return 0
    return max(0, min(len(value_specs(args[0].text)), len(args) - 1 - after))


def format_text(conv, args, extends: str) -> str:
    """sv_Construct's printf: the format's text, its specifiers filled from the arguments after it."""
    if not args:
        return '""'
    if not (isinstance(args[0], N.Literal) and args[0].is_string):
        return text(conv, args[0], extends, 'String')
    fmt = args[0].text[1:-1]
    return joined(fmt, [(text(conv, value, extends, 'String'), type_of_expr(value, conv.type_of))
                        for value in args[1:1 + len(value_specs(fmt))]])


def shown_text(conv, args, extends: str) -> str:
    """`format_text` for a message on screen: F3NV.dll fills a format only the running script knows.
    See: docs/fork/nvse_script_language.md#message-text
    """
    if not args or isinstance(args[0], N.Literal) and args[0].is_string:
        return format_text(conv, args, extends)
    values = [f'({text(conv, value, extends, "String")} as String)' for value in args[1:5]]
    return f'F3NV_Extender.FormatText({", ".join([text(conv, args[0], extends, "String"), str(len(values)), *values])})'


# ---------------------------------------------------------------------------
# Statements
# ---------------------------------------------------------------------------

def target_type(conv, target) -> str:
    """The declared Papyrus type of an assignment target, '' when unknown."""
    if isinstance(target, N.Member):
        return conv.remote_type_of(f'{E.emit_bare(conv, target.owner)}.{target.name}')
    if isinstance(target, N.Ident):
        return conv.type_of(target.name)
    return ''


def assignment(conv, stmt: N.Assign, extends: str):
    """Papyrus text for an array write, else `stmt` with its xNVSE parts lowered for the target's type."""
    if not is_fallout4():
        return stmt
    if isinstance(stmt.target, N.Index):
        return _element_write(conv, stmt, extends)
    want = target_type(conv, stmt.target)
    if want == ARRAY_TYPE:
        return f'{text(conv, stmt.target, extends)} = {array_text(conv, stmt.value, extends)}'
    if stmt.op == '^':
        pow_ = N.BinOp('^', stmt.target, stmt.value, line=stmt.line)
        return dataclasses.replace(stmt, op='', value=_lower(conv, pow_, extends, want))
    if not uses_nvse(conv, stmt.value):
        return stmt
    return dataclasses.replace(stmt, value=_lower(conv, stmt.value, extends, want or 'Float'))


def _element_write(conv, stmt: N.Assign, extends: str) -> str:
    """`arr[k] := v` (and `arr[k] += v`) as CRUI_Array.Set."""
    arr = array_text(conv, stmt.target.target, extends)
    key = value_text(conv, stmt.target.index, extends)
    value = value_text(conv, stmt.value, extends)
    current = _cast(f'{ARRAY}.Get({arr}, {key})', 'Float')
    if stmt.op == '^':
        value = f'Math.Pow({current}, {text(conv, stmt.value, extends, "Float")})'
    elif stmt.op:
        value = f'{current} {stmt.op} {text(conv, stmt.value, extends, "Float")}'
    return f'{ARRAY}.Set({arr}, {key}, {value})'


def foreach_head(conv, st: N.ForEach, extends: str) -> 'tuple | None':
    """(lines before the loop, While condition, first body line, last body line) of an array ForEach.

    The source is captured once, as xNVSE iterates the array it started with; the iterator gets a
    StringMap with `key` and `value` each pass. None when this is not an array loop (a container or a
    string), which the caller keeps commented out.
    """
    if not is_fallout4() or conv.type_of(st.var) != ARRAY_TYPE:
        return None
    conv.sc.loop_locals += 1
    arr, idx = f'TES4_Each{conv.sc.loop_locals}', f'TES4_EachIndex{conv.sc.loop_locals}'
    var = text(conv, N.Ident(st.var, line=st.line), extends)
    return ([f'{ARRAY_TYPE} {arr} = {array_text(conv, st.source, extends)}', f'Int {idx} = 0'],
            f'{idx} < {ARRAY}.Size({arr})', f'{var} = {ARRAY}.Iterator({arr}, {idx})', f'{idx} += 1')
