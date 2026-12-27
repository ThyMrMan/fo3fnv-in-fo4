"""Ref variables that may be unset, and the statements that call through them.

FO3/FNV are silent at a call on an unset ref; Papyrus logs it. Each statement found here is emitted inside
`If <var>`, so it is skipped while the variable is None.
See: docs/fork/fo4_pipeline.md#onload-self-unset
"""
from script_convert.source import nodes as N

#: The block type that sets the variables.
ONLOAD = 'onload'
#: Source keywords declaring a reference variable.
REF_TYPES = ('ref', 'reference')


def _refs(tree) -> dict:
    """{lower-case name: declared name} of the `ref` variables."""
    return {v.name.lower(): v.name for v in tree.variables if v.vtype.lower() in REF_TYPES}


def _assigned(st) -> str:
    """The lower-case variable of its own script `st` assigns, else ''."""
    return st.target.name.lower() if isinstance(st, N.Assign) and isinstance(st.target, N.Ident) else ''


def load_set_refs(tree) -> dict:
    """{lower-case name: declared name} of the `ref` variables that OnLoad blocks assign and nothing else does."""
    refs = _refs(tree)
    inside, outside = set(), set()
    bodies = [(b.btype.lower() == ONLOAD, b.body) for b in tree.blocks] + [(False, tree.preamble), (False, tree.body)]
    for in_onload, body in bodies:
        for st in N.walk_stmts(body):
            (inside if in_onload else outside).add(_assigned(st))
    return {low: name for low, name in refs.items() if low in inside and low not in outside}


def maybe_set_refs(tree) -> dict:
    """{lower-case name: declared name} of the refs assigned only inside an If."""
    always = {_assigned(st) for b in tree.blocks for st in b.body}
    some = {_assigned(st) for b in tree.blocks for st in N.walk_stmts(b.body)}
    return {low: name for low, name in _refs(tree).items() if low in some - always}


def none_guards(tree) -> dict:
    """{id(statement): (statement, declared names)}: each statement outside OnLoad calling through a load-set ref, and
    each command called through a maybe-set ref that nothing before it sets or tests.

    A statement nested in one already guarded for a name is not guarded for it again.
    """
    out = {}
    if not tree:
        return out
    loaded = load_set_refs(tree)
    maybe = {low: name for low, name in maybe_set_refs(tree).items() if low not in loaded}
    for block in tree.blocks:
        _mark_commands(block.body, maybe, out)
        if block.btype.lower() != ONLOAD:
            _mark(block.body, loaded, out)
    return out


def _mark_commands(body, names: dict, out: dict) -> None:
    """Record into `out` the commands of `body` (nested ones too) called through one of `names` not set or tested yet."""
    for st in body or ():
        low = _through(st.expr) if isinstance(st, N.ExprStmt) else ''
        if low in names:
            out[id(st)] = (st, (names[low],))
        branches = [(getattr(st, 'cond', None), getattr(st, 'body', None)), *(e[:2] for e in getattr(st, 'elifs', ())),
                    (None, getattr(st, 'orelse', None))]
        for cond, inner in branches if names else ():
            tested = {e.name.lower() for e in N.walk_expr(cond) if isinstance(e, N.Ident)}
            _mark_commands(inner, {k: v for k, v in names.items() if k not in tested}, out)
        names = {k: v for k, v in names.items() if k != _assigned(st)}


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
