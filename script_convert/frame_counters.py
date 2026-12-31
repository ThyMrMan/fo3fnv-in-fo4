"""Fallout 4: a script that counts frames passes again on the next frame until the count is reached.

FO3/FNV ran GameMode every frame, and some scripts count those frames to wait a moment (`if X < 30`, `set X to X + 1`).
At a poll's half second the wait took 15 seconds. The step stands in a branch that tests the counter itself by range.

See: docs/commentary/script_convert.md#frame-counters
"""

from script_convert.constants import POLL_BLOCKS
from script_convert.source import nodes as N

#: The variable a counting script's passes re-arm at.
NEXT_PASS = 'TES4_NextPass'
#: ... while it counts: a timer this short fires on the next frame.
_NEXT_FRAME = '0.01'
#: The test that keeps a count going, by the comparison its branch makes: in the branch itself, and in its `else`.
_WHILE = {'<': '<', '<=': '<='}
_UNTIL = {'>=': '<', '>': '<='}


def mark(blocks) -> bool:
    """Make each frame counter in the polled `blocks` ask for a prompt next pass."""
    return any([_mark_body(block.body) for block in blocks if block.btype.lower() in POLL_BLOCKS])


def _mark_body(body: list) -> bool:
    """`mark` for every `if` in `body`, at any depth."""
    found = False
    for st in body:
        if not isinstance(st, N.If):
            continue
        branches = [(st.body, [st.cond], _WHILE), (st.orelse, [st.cond] + [cond for cond, _, _ in st.elifs], _UNTIL)]
        branches += [(inner, [cond], _WHILE) for cond, inner, _ in st.elifs]
        for inner, conds, keeps in branches:
            found = _mark_steps(inner, conds, keeps) or _mark_body(inner) or found
    return found


def _mark_steps(body: list, conds: list, keeps: dict) -> bool:
    """`mark` for the steps standing directly in a branch taken on `conds`, whose comparisons `keeps` reads."""
    found = False
    for at in range(len(body) - 1, -1, -1):
        test = _going_on(body[at], conds, keeps)
        if test:
            line = body[at].line
            again = N.ExprStmt(expr=N.Raw(f'{NEXT_PASS} = {_NEXT_FRAME}', line=line), line=line)
            body.insert(at + 1, N.If(cond=test, body=[again], line=line))
            found = True
    return found


def _going_on(st, conds: list, keeps: dict):
    """The test that `st`'s counter has further to go, None when it steps none of `conds`' variables up."""
    step = getattr(st, 'value', None)
    if not (isinstance(st, N.Assign) and isinstance(step, N.BinOp) and step.op == '+' and _name(st.target)
            and _name(step.left) == _name(st.target) and isinstance(step.right, N.Literal)):
        return None
    for cond in conds:
        for test in N.walk_expr(cond):
            if (isinstance(test, N.BinOp) and test.op in keeps and isinstance(test.right, N.Literal)
                    and _name(test.left) == _name(st.target)):
                return N.BinOp(keeps[test.op], st.target, test.right, line=st.line)
    return None


def _name(node) -> str:
    """A variable's name, `owner.name` for another script's, '' for anything else."""
    if isinstance(node, N.Member):
        return f'{_name(node.owner)}.{node.name.lower()}'
    return node.name.lower() if isinstance(node, N.Ident) else ''


def counts_down(blocks, clock: str) -> bool:
    """Whether a polled block takes `clock`, the seconds passed, off a timer."""
    return any(isinstance(st, N.Assign) and isinstance(st.value, N.BinOp) and st.value.op == '-'
               and any(e.called == clock for e in N.walk_expr(st.value.right))
               for block in blocks if block.btype.lower() in POLL_BLOCKS for st in N.walk_stmts(block.body))
