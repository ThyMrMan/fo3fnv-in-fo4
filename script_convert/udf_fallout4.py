"""xNVSE user-defined functions on Fallout 4: `TES4Call` is a Global function on the function's own script.

A Global function reads no properties, so the forms its body names (its property table) become trailing
parameters, and each caller passes its own same-named properties, which the importer fills by name like
any other. The script's variables are the function's locals: xNVSE gives every call fresh ones. A function
calling another passes the callee's forms on, so `finish_calls` closes the set over the call graph once
every script has converted, then appends the forms to every call and declares them on each caller.
See: docs/fork/nvse_script_language.md#functions
"""

from __future__ import annotations

import os
import re

from script_convert.constants import FALLOUT4_UDF_HOST_PREFIX, is_generated_script_type
from script_convert.symbols import fits_reference, form_property, type_of_expr
from script_convert.target import is_fallout4, variable_type
from script_convert.source import nodes as N
from script_convert.source.parser import LAMBDA_BLOCK, LAMBDA_PREFIX, VAR_TYPES

#: A local's starting value by Papyrus type; any object type starts as None.
_INITIAL = {'Float': '0.0', 'Int': '0', 'Bool': 'False', 'String': '""'}
#: The `{Converted from ...}` line every converted script carries under its ScriptName.
_DOC_LINE = re.compile(r'^\{Converted from[^\n]*\}$', re.M)
#: A property declaration: (type, name).
_PROPERTY = re.compile(r'^[ \t]*([\w\[\]]+)[ \t]+Property[ \t]+(\w+)', re.M | re.I)
#: The Global TES4Call parameter list, whose parameter types `passed()` also checks for casts.
_CALL_HEADER = re.compile(r'^(?:\w+[ \t]+)?Function[ \t]+TES4Call\(([^)]*)\)[ \t]+Global', re.M | re.I)
#: Hoisted instance Event/Function opener inside a Global UDF hosting events/timers.
_HOISTED_INSTANCE = re.compile(r'^(?:Event |(?:\w+ )?Function TES4(?:Lambda|Event_|Delayed_|On_|When_|Ext_))', re.M)
#: ScriptName line on a converted `.psc`.
_SCRIPT_NAME = re.compile(r'^ScriptName[ \t]+(\w+)[^\n]*', re.M | re.I)
#: A call of a user function: (its script).
_CALL = re.compile(r'\b(\w+)\.TES4Call\(')
#: What splits a call's arguments: a whole string, a bracket or a comma.
_ARG_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()\[\],]')
#: A whole string.
_STRING = re.compile(r'"(?:\\.|[^"\\])*"')
#: One parameter of a header: (type, name).
_PARAMETER = re.compile(r'([\w\[\]]+)[ \t]+(\w+)')
#: A user function's whole TES4Call.
_CALL_BODY = re.compile(r'(^(?:\w+[ \t]+)?Function[ \t]+TES4Call\(.*?^EndFunction)', re.M | re.S | re.I)
#: A string or a comment, whichever comes first.
_NOT_CODE = re.compile(r'"(?:\\.|[^"\\\n])*"|;[^\n]*')
#: A local variable's declaration: (type, name).
_LOCAL = re.compile(r'^[ \t]+(\w+(?:\[\])?)[ \t]+(\w+)[ \t]*=(?!=)', re.M)


# ---------------------------------------------------------------------------
# The function
# ---------------------------------------------------------------------------

def is_global(tree, conv=None) -> bool:
    """Fallout 4, Function is the only block, and the script is not attached to a QUST."""
    if not (is_fallout4() and bool(tree)
            and [b.btype.lower() for b in tree.blocks if b.btype != LAMBDA_BLOCK] == ['function']):
        return False
    if conv is not None and conv.xref and conv.sc.edid:
        fid = conv.xref.edid_to_formid.get(conv.sc.edid.lower(), '')
        if fid and 'QUST' in conv.xref.attached_signatures(fid):
            return False
    return True


def _words(lines: list) -> set:
    """Every word, lowercase, the code of a function has: no string, no comment."""
    return {word.lower() for line in lines for word in re.findall(r'\w+', _STRING.sub('""', line).split(';', 1)[0])}


def function(conv, variables: list, lines: list) -> list:
    """`lines`, a TES4Call, made Global: `variables` [(name, type)] its locals, the forms its code uses its last
    parameters.
    See: docs/fork/nvse_script_language.md#functions
    """
    names = {name.lower() for name, _t in variables} | conv.sc.udf_params
    used = _words(lines)
    unique = {p.lower(): (p, t) for p, t in sorted(conv.sc.property_refs.items(), reverse=True)}
    forms = sorted(form for low, form in unique.items() if form[0].isidentifier() and low not in names and low in used)
    conv.sc.udf_forms = forms
    head = lines[0][:-1] + ''.join(f', {t} {p}' for p, t in forms) + ') Global'
    return [head] + [f'  {t} {n} = {_INITIAL.get(t, "None")}' for n, t in variables] + lines[1:]


def set_result(conv, value: str, got: str) -> str:
    """The value a function's result is set to, of type `got` ('' unknown), typing the function by it.

    The first value's type other than a bare 0 (FNV's "no form" as much as zero) is the return type; a later Float
    widens an Int, and a test's answer is cast to an Int.
    See: docs/fork/nvse_script_language.md#function-result
    """
    conv.sc.udf_returns = True
    if got == 'Bool' and conv.sc.udf_return_type in ('', 'Int', 'Float'):
        value, got = conv._cast(value, 'Int'), 'Int'
    if value != '0' and (not conv.sc.udf_return_type or (conv.sc.udf_return_type, got) == ('Int', 'Float')):
        conv.sc.udf_return_type = got or 'Int'
    return value


def result_type(conv, name: str) -> str:
    """The Papyrus type user function `name` returns, '' for a script known to return nothing.

    Its script is converted to find out, once per graph; a function asking for its own type back gets ''. A lambda's
    is that of its first value.
    See: docs/fork/nvse_script_language.md#function-result
    """
    if name.startswith(LAMBDA_PREFIX):
        return _lambda_result(conv, name)
    low = name.lower()
    source = conv.xref.user_functions.sources.get(low) if is_fallout4() and conv.xref else None
    if source is None:
        return ''
    known, pending = conv.xref.user_functions.results, conv.xref.user_functions.pending
    if low in known or low in pending:
        return known.get(low, '')
    pending.append(low)
    inner = type(conv)(conv.xref)
    try:
        inner.convert_standalone(name, source, conv.xref.get_extends_class(conv.xref.edid_to_formid.get(low, '')), name)
    finally:
        pending.pop()
    found = inner.sc.udf_return_type or 'Int'
    if not pending:
        known[low] = found
    return found


def _lambda_result(conv, name: str) -> str:
    """The type of the first value lambda `name` sets, or of the one expression it is; '' for none."""
    block = next((b for b in conv._tree.blocks if b.name == name), None)
    if block is None:
        return ''
    values = [st.value for st in N.walk_stmts(block.body) if isinstance(st, N.SetFunctionValue) and st.value]
    if values:
        return type_of_expr(values[0], conv.type_of) or 'Int'
    body = [st for st in block.body if not isinstance(st, (N.Comment, N.Blank))]
    return type_of_expr(body[0].expr, conv.type_of) if len(body) == 1 and isinstance(body[0], N.ExprStmt) else ''


#: The header of a script that is one function: its parameters.
_HEADER = re.compile(r'^\s*begin\s+function\s*\{([^}\n]*)', re.M | re.I)


def parameter_types(source: str) -> list:
    """The Papyrus type of each parameter of the user function `source` is, declared in its header or above it."""
    found = _HEADER.search(source)
    words = found.group(1).replace(',', ' ').split() if found else []
    kinds = '|'.join(VAR_TYPES)
    out = []
    for i, word in enumerate(words):
        if word.lower() in VAR_TYPES:
            continue
        kind = words[i - 1] if i and words[i - 1].lower() in VAR_TYPES else \
            next(iter(re.findall(rf'^\s*({kinds})\s+{re.escape(word)}\b', source, re.M | re.I)), 'ref')
        out.append(variable_type(kind))
    return out


# ---------------------------------------------------------------------------
# After every script converted
# ---------------------------------------------------------------------------

def _call_end(text: str, i: int) -> tuple:
    """(index past the `)` closing the call whose arguments start at `i`, its top-level arguments)."""
    depth, start, args = 1, i, []
    for m in _ARG_TOKEN.finditer(text, i):
        depth += {'(': 1, '[': 1, ')': -1, ']': -1}.get(m.group(), 0)
        if not depth or m.group() == ',' and depth == 1:
            args.append(text[start:m.start()].strip())
            start = m.end()
        if not depth:
            break
    return start, tuple(args)


def calls_in(text: str) -> tuple:
    """([(callee script, args)], {name (lower): type}) of a written script's user function calls, for `finish_calls`.
    A fragment script is assembled from several conversions, so its calls are read back from it.
    See: docs/fork/nvse_script_language.md#functions
    """
    if '.TES4Call(' not in text or not is_fallout4():
        return [], {}
    code = '\n'.join(line for line in text.split('\n') if not line.lstrip().startswith(';'))
    calls = [(m.group(1), _call_end(code, m.end())[1]) for m in _CALL.finditer(code)]
    types = {name.lower(): kind for kind, name in _LOCAL.findall(code) + _PROPERTY.findall(code)}
    return calls, {'akspeakerref': 'ObjectReference', **types, **called_scripts(calls)}


def called_scripts(calls: list) -> dict:
    """{script (lower): script} each Fallout 4 `calls` entry names."""
    return {prop.lower(): prop for prop, _args in calls} if is_fallout4() else {}


def needed_forms(forms: dict, callers: dict) -> dict:
    """{function script (lower): [(form, type)]} its own forms, in its header's order, then sorted those it calls need."""
    need = {name: {p.lower(): (p, t) for p, t in own} for name, own in forms.items()}
    changed = True
    while changed:
        changed = False
        for script, (calls, _types) in callers.items():
            mine = need.get(script.lower())
            for callee, _args in calls if mine is not None else ():
                extra = {k: v for k, v in need.get(callee.lower(), {}).items() if k not in mine}
                mine.update(extra)
                changed |= bool(extra)
    return {name: list(forms[name]) + sorted(got[k] for k in got.keys() - {p.lower() for p, _t in forms[name]})
            for name, got in need.items()}


def _append_args(text: str, callee: str, names: list) -> str:
    """`text` with `, <names>` added to every `<callee>.TES4Call(...)`, matched by its own parenthesis."""
    out, start, opener = [], 0, f'{callee}.TES4Call('
    lower, find = text.lower(), opener.lower()
    while (at := lower.find(find, start)) >= 0:
        i = _call_end(text, at + len(opener))[0]
        out += [text[start:i - 1], ', ' + ', '.join(names), ')']
        start = i
    return ''.join(out) + text[start:]


def _passed(form: str, got: str, want: str) -> str:
    """`form`, declared a `got`, as a `want`: through Form where Papyrus casts neither into the other."""
    if got.lower() == want.lower():
        return form
    plain = 'Form' in (got, want) or is_generated_script_type(got) or is_generated_script_type(want)
    return f'{form} as {want}' if plain or fits_reference(got) == fits_reference(want) else f'({form} as Form) as {want}'


def passed(text: str, forms: list) -> list:
    """Arguments for `forms` [(form, type)], cast where `text` declares another type (property or TES4Call param).
    See: docs/fork/nvse_script_language.md#functions
    """
    declared = {name.lower(): kind for kind, name in _PROPERTY.findall(text)}
    header = _CALL_HEADER.search(text)
    if header:
        for kind, name in _PARAMETER.findall(header.group(1)):
            declared.setdefault(name.lower(), kind)
    return [_passed(p, declared.get(p.lower(), t), t) for p, t in forms]


def _called_live(text: str, callee: str) -> bool:
    """Whether `text` calls `callee` outside a comment line.
    See: docs/fork/nvse_script_language.md#functions
    """
    return bool(re.search(rf'^[ \t]*(?!;).*?\b{re.escape(callee)}\.TES4Call\(', text, re.I | re.M))


def _with_properties(text: str, forms: list) -> str:
    """`text` with `forms` declared under its `{Converted from ...}` line, or a fragment's ScriptName line."""
    if not forms:
        return text
    block = '\n'.join(form_property(t, p) for p, t in forms)
    return (_DOC_LINE if _DOC_LINE.search(text) else _SCRIPT_NAME).sub(
        lambda m: f'{m.group(0)}\n\n{block}', text, count=1)


def _declare(text: str, forms: list, is_function: bool) -> str:
    """`text` declaring `forms` it does not: a function's TES4Call gains parameters, any other script (or a Global
    UDF hosting instance events) gains properties."""
    code = _NOT_CODE.sub('', text)
    if is_function:
        body = _CALL_BODY.search(code)
        called = body.group() if body else code
        missing = [(p, t) for p, t in forms if not re.search(rf'\b\w+(?:\[\])?\s+{re.escape(p)}\b', called, re.I)]
        if missing:
            text = re.sub(r'(Function TES4Call\(.*)\) Global', lambda m: m.group(1) + ''.join(
                f', {t} {p}' for p, t in missing) + ') Global', text, count=1)
        if not _HOISTED_INSTANCE.search(code):
            return text
        own = (_SCRIPT_NAME.search(code).group(1).lower() if _SCRIPT_NAME.search(code) else '')
        declared = {name.lower() for _kind, name in _PROPERTY.findall(code)}
        return _with_properties(text, [(p, t) for p, t in forms if p.lower() not in declared
                                       and not (p.startswith(FALLOUT4_UDF_HOST_PREFIX) and t.lower() == own)])
    missing = [(p, t) for p, t in forms if not re.search(rf'\b\w+(?:\[\])?\s+(?:Property\s+)?{re.escape(p)}\b', code, re.I)]
    return _with_properties(text, missing)


def _own_host_as_self(text: str, script: str) -> str:
    """`text` with function `script`'s own host written `Self` in its event functions, which run on that host.
    See: docs/fork/nvse_script_language.md#functions
    """
    header = _CALL_HEADER.search(text)
    host = next((name for kind, name in _PARAMETER.findall(header.group(1) if header else '')
                 if name.startswith(FALLOUT4_UDF_HOST_PREFIX) and kind.lower() == script.lower()), '')
    if not host:
        return text
    own = re.compile(rf'\b{re.escape(host)}\b', re.I)
    before, body, after = _CALL_BODY.split(text, maxsplit=1)
    return own.sub('Self', before) + body + own.sub('Self', after)


def finish_calls(output_dir: str, forms: dict, callers: dict) -> int:
    """Pass each function's forms at every call and declare them on its callers; how many files changed.

    `forms` is {function script (lower): [(form, type)]}; `callers` the pipeline's {script: (calls, types)},
    each call `(callee script, args)`.
    """
    need = needed_forms(forms, callers)
    changed = 0
    for script in sorted(set(callers) | set(need)):
        path = os.path.join(output_dir, script + '.psc')
        if not os.path.isfile(path):
            continue
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        calls = callers.get(script, ((), {}))[0]
        new = _declare(text, need.get(script.lower(), []), script.lower() in need)
        for callee in sorted({c for c, _a in calls if need.get(c.lower()) and _called_live(text, c)}):
            new = _declare(_append_args(new, callee, passed(new, need[callee.lower()])),
                           need[callee.lower()], script.lower() in need)
        new = _own_host_as_self(new, script)
        if new != text:
            with open(path, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(new)
            changed += 1
    return changed
