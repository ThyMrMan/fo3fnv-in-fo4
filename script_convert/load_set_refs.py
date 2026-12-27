"""Ref variables that may be unset, and what reads or calls through them.

FO3/FNV run a command on an unset ref on some other object, and read any value through one as 0, silently. Papyrus logs
both. A statement found here is emitted inside `If <var>`; an If that 0 may pass gets conditions that read 0 instead.
See: docs/fork/fo4_pipeline.md#onload-self-unset
"""
import dataclasses
import operator

from script_convert.source import nodes as N

#: The block type that sets the variables.
ONLOAD = 'onload'
#: Source keywords declaring a reference variable.
REF_TYPES = ('ref', 'reference')
#: Operators whose sides are conditions of their own.
JOINS = ('&&', '||')
#: What each other operator does with two numbers.
MATH = {'==': operator.eq, '!=': operator.ne, '<': operator.lt, '<=': operator.le, '>': operator.gt, '>=': operator.ge,
        '+': operator.add, '-': operator.sub, '*': operator.mul}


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

    A statement nested in one already guarded for a name is not guarded for it again. An If whose tests 0 may pass is
    not guarded: its conditions in `tree` are changed to read 0 (_read_zero).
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
        hit = sorted({low for expr in _own_exprs(st) for low in _reads(expr, names)})
        if isinstance(st, N.If) and _may_pass(st, names):
            st.cond = _read_zero(st.cond, names)
            st.elifs = [(_read_zero(cond, names), *rest) for cond, *rest in st.elifs]
            hit = []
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


def _reads(expr, names) -> list:
    """The lower-case variables of `names` that `expr` calls or reads through, sorted."""
    return sorted({low for e in N.walk_expr(expr) if (low := _through(e)) in names})


def _may_pass(st: N.If, names) -> bool:
    """Whether the If reads through `names` and may run some of it with them unset."""
    conds = [st.cond] + [e[0] for e in st.elifs]
    return any(_reads(c, names) for c in conds) and bool(st.elifs or st.orelse or _value(_zeroed(st.cond, names)) != 0)


def _zeroed(expr, names):
    """`expr` with 0 for every value read through one of `names`."""
    if _through(expr) in names:
        return N.Literal('0', line=expr.line)
    if isinstance(expr, N.BinOp):
        return dataclasses.replace(expr, left=_zeroed(expr.left, names), right=_zeroed(expr.right, names))
    if isinstance(expr, N.Unary):
        return dataclasses.replace(expr, operand=_zeroed(expr.operand, names))
    return expr


def _value(expr):
    """The number `expr` always has, None when it depends on play."""
    if isinstance(expr, N.Literal) and not expr.is_string:
        try:
            return float(expr.text)
        except ValueError:
            return None
    if isinstance(expr, N.Unary):
        value = _value(expr.operand)
        return value if value is None else -value if expr.op == '-' else float(not value) if expr.op == '!' else None
    if not isinstance(expr, N.BinOp):
        return None
    sides = _value(expr.left), _value(expr.right)
    if expr.op in JOINS:
        ends = expr.op == '||'
        if any(side is not None and bool(side) == ends for side in sides):
            return float(ends)
        return None if None in sides else float(not ends)
    return None if None in sides or expr.op not in MATH else float(MATH[expr.op](*sides))


def _read_zero(expr, names):
    """Condition `expr` with each test through one of `names` made to read 0 while the variable is unset; a test
    through two reads 0 for both unless both are set."""
    hit = _reads(expr, names)
    if not hit:
        return expr
    if isinstance(expr, N.BinOp) and expr.op in JOINS:
        return dataclasses.replace(expr, left=_read_zero(expr.left, names), right=_read_zero(expr.right, names))
    if isinstance(expr, N.Unary) and expr.op == '!':
        return dataclasses.replace(expr, operand=_read_zero(expr.operand, names))
    known = N.Ident(names[hit[0]], line=expr.line)
    for low in hit[1:]:
        known = N.BinOp('&&', known, N.Ident(names[low], line=expr.line), line=expr.line)
    unset, zeroed = N.Unary('!', known, line=expr.line), _zeroed(expr, names)
    value = _value(zeroed)
    if value is None:
        return _guard('||', N.BinOp('&&', unset, zeroed, line=expr.line), _guard('&&', known, expr))
    return _guard('||', unset, expr) if value else _guard('&&', known, expr)


def _guard(op: str, left, right) -> N.BinOp:
    """`(left op right)`, nothing when `right` converts to nothing."""
    return N.BinOp(op, left, right, line=left.line, parenthesised=True, guard=True)
