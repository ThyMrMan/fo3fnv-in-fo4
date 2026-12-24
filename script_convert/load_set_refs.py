"""Ref variables only OnLoad sets, and the statements outside OnLoad that call through them.

FO3/FNV stop a block silently at a call on an unset ref; Papyrus logs the call and carries on. Each statement found
here is emitted inside `If <var>`, so it is skipped while the variable is None, as the source skips it.
See: docs/fork/fo4_pipeline.md#onload-self-unset
"""
from script_convert.source import nodes as N

#: The block type that sets the variables.
ONLOAD = 'onload'
#: Source keywords declaring a reference variable.
REF_TYPES = ('ref', 'reference')


def load_set_refs(tree) -> dict:
    """{lower-case name: declared name} of the `ref` variables that OnLoad blocks assign and nothing else does."""
    refs = {v.name.lower(): v.name for v in tree.variables if v.vtype.lower() in REF_TYPES}
    inside, outside = set(), set()
    bodies = [(b.btype.lower() == ONLOAD, b.body) for b in tree.blocks] + [(False, tree.preamble), (False, tree.body)]
    for in_onload, body in bodies:
        for st in N.walk_stmts(body):
            if isinstance(st, N.Assign) and isinstance(st.target, N.Ident):
                (inside if in_onload else outside).add(st.target.name.lower())
    return {low: name for low, name in refs.items() if low in inside and low not in outside}


def none_guards(tree) -> dict:
    """{id(statement): (statement, declared names)} for each statement outside OnLoad calling through a load-set ref.

    A statement nested in one already guarded for a name is not guarded for it again.
    """
    names = load_set_refs(tree) if tree else {}
    out = {}
    if names:
        for block in tree.blocks:
            if block.btype.lower() != ONLOAD:
                _mark(block.body, names, out)
    return out


def _mark(body, names: dict, out: dict) -> None:
    """Record into `out` the statements of `body` (nested ones too) whose own expressions call through `names`."""
    for st in body or ():
        hit = sorted({low for expr in _own_exprs(st) for e in N.walk_expr(expr)
                      if (low := _through(e)) in names})
        if hit:
            out[id(st)] = (st, tuple(names[low] for low in hit))
        rest = {low: name for low, name in names.items() if low not in hit}
        for child in [getattr(st, 'body', None), getattr(st, 'orelse', None)] + [e[1] for e in getattr(st, 'elifs', ())]:
            _mark(child, rest, out)


def _through(e) -> str:
    """The lower-case variable `e` calls or reads through (`x.F args`, `x.F`), else ''."""
    owner = e.receiver if isinstance(e, N.Call) else e.owner if isinstance(e, N.Member) else None
    return owner.name.lower() if isinstance(owner, N.Ident) else ''


def _own_exprs(st) -> tuple:
    """What a statement evaluates first: an If's own condition, never an ElseIf's."""
    if isinstance(st, N.If):
        return (st.cond,)
    return tuple(getattr(st, attr, None) for attr in ('expr', 'value', 'target', 'cond'))
