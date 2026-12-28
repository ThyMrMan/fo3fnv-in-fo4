"""The names in xNVSE lambdas: each one's own variables, and lambdas kept in a variable.

Papyrus has no function in a function, so a lambda becomes a function of its script and shares its variables.
See: docs/fork/nvse_script_language.md#lambda-variables
"""

import collections
import re
from dataclasses import replace

from script_convert.source import nodes as N

#: The Raw text of an xNVSE lambda: this, then its number; it names the LAMBDA_BLOCK holding the lambda's body.
LAMBDA_PREFIX, LAMBDA_BLOCK = 'TES4Lambda', 'lambda'
#: Declared types that are one kind of variable.
_KINDS = {'short': 'int', 'long': 'int', 'reference': 'ref'}
#: A declared parameter in a lambda's header: (type, name).
_PARAMETER = re.compile(r'\b(short|long|int|float|ref|reference|string_var|array_var)\s+(\w+)', re.I)


def is_lambda(node) -> bool:
    """Whether `node` is a lambda, not the finished text of a call of one."""
    return isinstance(node, N.Raw) and node.text.startswith(LAMBDA_PREFIX) and node.text[len(LAMBDA_PREFIX):].isdigit()


def lambdas_in(block) -> set:
    """The names of the lambdas written in `block`, and in those."""
    return {e.text for e in N.walk_exprs_in(block.body) if is_lambda(e)}


def _declared(block) -> dict:
    """{name (lower): kind} of what a block declares, a lambda's parameters included."""
    out = {name.lower(): kind for kind, name in _PARAMETER.findall(block.filter)}
    for st in N.walk_stmts(block.body):
        if isinstance(st, N.VarDecl):
            out |= {name.lower(): st.vtype for name in (st.name, *st.more)}
        elif isinstance(st, N.ForEach) and st.vtype:
            out[st.var.lower()] = st.vtype
    return {name: _KINDS.get(kind.lower(), kind.lower()) for name, kind in out.items()}


def _renamed(st, names: dict):
    """Statement `st`, its own declared names and those in it changed as `names`."""
    new = {attr: [_renamed(s, names) for s in getattr(st, attr)] for attr in ('body', 'orelse', 'step')
           if getattr(st, attr, None)}
    if getattr(st, 'elifs', None):
        new['elifs'] = [(cond, [_renamed(s, names) for s in body], line) for cond, body, line in st.elifs]
    if isinstance(st, N.VarDecl):
        new |= {'name': names.get(st.name.lower(), st.name), 'more': tuple(names.get(n.lower(), n) for n in st.more)}
    elif isinstance(st, N.ForEach):
        new['var'] = names.get(st.var.lower(), st.var)
    return replace(st, **new) if new else st


def _rename(block, names: dict) -> None:
    """Change the variables `names` {name (lower): new name} all through `block`."""
    def change(node):
        """A renamed variable's new Ident; any other node as it is."""
        known = isinstance(node, N.Ident) and names.get(node.name.lower())
        return replace(node, name=known) if known else node
    block.filter = re.sub(r'\w+', lambda m: names.get(m[0].lower(), m[0]), block.filter)
    block.body = N.map_exprs_in([_renamed(st, names) for st in block.body], change)


def own_variables(script) -> None:
    """Give a lambda's variable another name where the script already has one of that name and another type."""
    inner = {b.name: b for b in script.blocks if b.btype == LAMBDA_BLOCK}
    if not inner:
        return
    kinds = {v.name.lower(): _KINDS.get(v.vtype.lower(), v.vtype.lower()) for v in script.variables}
    for block in script.blocks:
        if block.name not in inner:
            kinds |= _declared(block)
    for name, block in sorted(inner.items(), key=lambda pair: -int(pair[0][len(LAMBDA_PREFIX):])):
        own = _declared(block)
        clash = {var: f'{var}_L{name[len(LAMBDA_PREFIX):]}' for var, kind in own.items() if kinds.get(var, kind) != kind}
        for var, kind in own.items():
            kinds.setdefault(clash.get(var, var), kind)
        if clash:
            _rename(block, clash)
            _rename_within(block, clash, inner)


def _rename_within(block, names: dict, inner: dict) -> None:
    """Rename `names` in the lambdas written in `block` as well, but for what each declares itself."""
    for name in sorted(lambdas_in(block) & inner.keys()):
        own = _declared(inner[name])
        left = {var: new for var, new in names.items() if var not in own}
        if left:
            _rename(inner[name], left)
            _rename_within(inner[name], left, inner)


def _bodies(script) -> list:
    """Every list of statements of `script`."""
    return [block.body for block in script.blocks] + [script.body]


def stored(script) -> None:
    """Read a variable set once, to a lambda, as that lambda: `ref rFn = (begin function ...)`, then `call rFn`."""
    sets, held = collections.Counter(), {}
    for st in (st for body in _bodies(script) for st in N.walk_stmts(body)):
        name = st.name if isinstance(st, N.VarDecl) and st.value is not None else \
            st.target.name if isinstance(st, N.Assign) and isinstance(st.target, N.Ident) else ''
        sets[name.lower()] += 1
        if name and is_lambda(st.value):
            held[name.lower()] = st.value
    held = {name: node for name, node in held.items() if sets[name] == 1}
    if not held:
        return

    def change(node):
        """The lambda a held variable is; any other node as it is."""
        return held.get(node.name.lower(), node) if isinstance(node, N.Ident) else node
    for block in script.blocks:
        block.body = N.map_exprs_in(_without(block.body, held), change)
    script.body = N.map_exprs_in(_without(script.body, held), change)


def _without(body: list, held: dict) -> list:
    """`body` without the statements that set the variables `held`, at any depth."""
    out = []
    for st in body:
        name = st.name if isinstance(st, N.VarDecl) else getattr(getattr(st, 'target', None), 'name', '')
        if name.lower() in held and getattr(st, 'value', None) is not None:
            out += [N.Comment(text=st.comment, line=st.line)] if st.comment else []
            continue
        new = {attr: _without(getattr(st, attr), held) for attr in ('body', 'orelse', 'step') if getattr(st, attr, None)}
        if getattr(st, 'elifs', None):
            new['elifs'] = [(cond, _without(inner, held), line) for cond, inner, line in st.elifs]
        out.append(replace(st, **new) if new else st)
    return out
