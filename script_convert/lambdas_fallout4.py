"""xNVSE lambdas and event handlers on Fallout 4, on a script that has an instance (its blocks, not a Function).

A lambda is a `lambda` block of its script (source.parser), named where it was written. A converted command that
takes one hoists it into a function of that name on the script, so the variables it captures are the script's
own: CallAfterSeconds, CallAfterFrames and CallWhen start it on its own thread, waiting first. SetEventHandler
registers for the reference's remote event, and the script handles it, calling the lambda or user function with
the event's two forms.

See: docs/fork/fo4_plan_closing_drift.md#g18
"""

import dataclasses
import re

from script_convert.constants import papyrus_script_name, safe_property_name
from script_convert.emit import expr as _expr, script as _script
from script_convert.target import is_fallout4
from script_convert.source import nodes as N
from script_convert.source.parser import LAMBDA_BLOCK, LAMBDA_PREFIX, split_param_names

#: A filter's xNVSE keys: the event's first and second form.
FILTERS = {'first': 0, '1': 0, 'second': 1, '2': 1}
#: Seconds a frame lasts at 60 frames a second, and between two tests of a CallWhen condition.
FRAME, WHEN_TEST = 1 / 60, 0.1
#: Signatures a placed reference has.
PLACED = frozenset({'REFR', 'ACHR', 'ACRE', 'PGRE', 'PMIS'})

# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Remote:
    """A Fallout 4 remote event: its script type and name, its own parameters, xNVSE's two forms in it, which of the
    two is the reference listened to, and the test it must also pass."""
    sender: str
    name: str
    params: str
    forms: tuple
    listened: int = 0
    test: str = ''
    inventory: bool = False

    def header(self) -> str:
        """The event's Papyrus opener."""
        return f'Event {self.sender}.{self.name}({self.sender} akSender{self.params})'


_ADDED = Remote('ObjectReference', 'OnItemAdded', ', Form akBaseItem, int aiItemCount, ObjectReference akItemReference, '
                'ObjectReference akSourceContainer', ('akBaseItem', 'akSender'), 1, inventory=True)
_ACTED = ', ObjectReference akActionRef'
#: xNVSE event (lower case) -> its Fallout 4 remote event.
EVENTS = {
    'ondeath': Remote('Actor', 'OnDeath', ', Actor akKiller', ('akSender', 'akKiller')),
    'onactivate': Remote('ObjectReference', 'OnActivate', _ACTED, ('akSender', 'akActionRef')),
    'ontriggerenter': Remote('ObjectReference', 'OnTriggerEnter', _ACTED, ('akSender', 'akActionRef')),
    'ontriggerleave': Remote('ObjectReference', 'OnTriggerLeave', _ACTED, ('akSender', 'akActionRef')),
    'onload': Remote('ObjectReference', 'OnLoad', '', ('akSender',)),
    'onstartcombat': Remote('Actor', 'OnCombatStateChanged', ', Actor akTarget, int aeCombatState',
                            ('akSender', 'akTarget'), test='aeCombatState == 1'),
    'onactorequip': Remote('Actor', 'OnItemEquipped', ', Form akBaseObject, ObjectReference akReference',
                           ('akSender', 'akBaseObject')),
    'onactorunequip': Remote('Actor', 'OnItemUnequipped', ', Form akBaseObject, ObjectReference akReference',
                             ('akSender', 'akBaseObject')),
    'onadd': _ADDED, 'showoff:onadd': _ADDED,
}


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def call_after(ctx, call):
    """`CallAfterSeconds <secs> (lambda)` and `CallAfterFrames <frames> (lambda)`: the lambda on its own thread,
    after the wait; a note for a wait or function that is not written out."""
    name, wait = call.source(1, ''), call.source(0, '')
    if not (_hoistable(ctx, name) and re.fullmatch(r'[\d.]+', wait)):
        return ctx.note(call.written())
    seconds = float(wait) * (FRAME if call.name == 'callafterframes' else 1)
    ctx.sc.lambdas[name] = [f'  Utility.Wait({seconds:.4f})']
    return _started(name)


def call_when(ctx, call):
    """`CallWhen (lambda) (condition lambda)`: the lambda on its own thread, once the condition holds."""
    name, condition = call.source(0, ''), _block(ctx, call.source(1, ''))
    value = _only_value(condition) if condition else None
    if value is None or not _hoistable(ctx, name):
        return ctx.note(call.written())
    ctx.sc.lambdas[name] = [f'  While !({_expr.emit(ctx, value, call.extends)})', f'    Utility.Wait({WHEN_TEST})',
                            '  EndWhile']
    return _started(name)


def set_event_handler(ctx, call):
    """`SetEventHandler "<event>" <handler> [first::<form>] [second::<form>]` on a reference: registers for its remote
    event (EVENTS), handled by the script (hoisted); a note for another event, filter or script."""
    event, filters = EVENTS.get(call.source(0, '').strip('"').lower()), _filters(call)
    if not (event and filters and _hosted(ctx)) or _own_death(ctx, call, event) \
            or not _listens(ctx, filters.get(event.listened, '')):
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(1), event.forms)
    if handled is None:
        return ctx.note(call.written())
    texts = {i: _filter_form(ctx, text, call.extends) for i, text in filters.items()}
    tests = [f'{form} == {texts[i]}' for i, form in enumerate(event.forms)
             if i in texts and filters[i].lower() not in ctx.sc.var_types]
    arm = (' && '.join([event.test] * bool(event.test) + tests), handled)
    arms = ctx.sc.remote_events.setdefault(event.header(), [])
    arms += [] if arm in arms else [arm]
    sender = f'{texts[event.listened]} as Actor' if event.sender == 'Actor' else texts[event.listened]
    items = [f'AddInventoryEventFilter({texts.get(0, "None")})'] if event.inventory else []
    return '\n'.join([f'RegisterForRemoteEvent({sender}, "{event.name}")', *items])


def _started(name: str) -> str:
    """The call starting lambda function `name` on its own thread."""
    return f'CallFunctionNoWait("{name}", new Var[0])'


def _filters(call) -> 'dict | None':
    """{0 or 1: the filter's source} of a SetEventHandler call; None with one it cannot convert."""
    out = {}
    for i in range(2, len(call)):
        key, _, text = call.source(i).partition('::')
        slot = FILTERS.get(key.strip('"').lower())
        if slot is None or not re.fullmatch(r'\w+', text):
            return None
        out[slot] = text
    return out


def _listens(ctx, name: str) -> bool:
    """Whether filter `name` is a reference: a placed one, the player or a script variable."""
    low = name.lower()
    if low in ('player', 'playerref') or low in ctx.sc.var_types:
        return True
    fid = ctx.xref.edid_to_formid.get(low, '') if ctx.xref else ''
    return bool(fid) and ctx.xref.record_type.get(fid) in PLACED


def _own_death(ctx, call, event) -> bool:
    """Whether the script's own death block is that remote event already."""
    return event.name == 'OnDeath' and any(b.btype.lower() == 'ondeath' for b in ctx._tree.blocks)


def _filter_form(ctx, name: str, extends: str) -> str:
    """Filter `name` as Papyrus."""
    return 'Game.GetPlayer()' if name.lower() in ('player', 'playerref') else ctx._resolve_objref_ref(name, extends)


def _handler(ctx, name: str, forms: tuple) -> 'str | None':
    """The call of handler `name`, a lambda or a user function, with the event's `forms`; None for neither."""
    if name.startswith(LAMBDA_PREFIX):
        if not _hoistable(ctx, name):
            return None
        ctx.sc.lambdas[name] = []
        return f'{name}({", ".join(forms[:len(split_param_names(_block(ctx, name).filter))])})'
    fid = ctx.xref.edid_to_formid.get(name.lower(), '') if ctx.xref else ''
    if not fid:
        return None
    prop, args = papyrus_script_name(ctx.xref.formid_to_edid.get(fid, name)), ('None', *forms)
    ctx.sc.udf_calls.append((prop, args))
    return f'{prop}.TES4Call({", ".join(args)})'


# ---------------------------------------------------------------------------
# Hoisting
# ---------------------------------------------------------------------------

def _hosted(ctx) -> bool:
    """Whether the script converting can hold hoisted functions."""
    return is_fallout4() and ctx.sc.hoists


def _block(ctx, name: str):
    """The lambda block `name` names on a script that can hold it; else None."""
    blocks = ctx._tree.blocks if name.startswith(LAMBDA_PREFIX) and _hosted(ctx) else ()
    return next((b for b in blocks if b.btype == LAMBDA_BLOCK and b.name == name), None)


def _hoistable(ctx, name: str) -> bool:
    """Whether `name` is a lambda that sets no result."""
    block = _block(ctx, name)
    return block is not None and not any(isinstance(s, N.SetFunctionValue) for s in N.walk_stmts(block.body))


def _only_value(block):
    """The expression a condition lambda is; None for more than one statement."""
    body = [s for s in block.body if not isinstance(s, (N.Comment, N.Blank))]
    if len(body) != 1:
        return None
    return body[0].expr if isinstance(body[0], N.ExprStmt) else getattr(body[0], 'value', None)


def hoisted(conv, extends: str) -> list:
    """The functions of the lambdas converted commands name, those named inside them too, and the remote events."""
    out, done = [], set()
    conv.sc.poll_return_prefix = ''
    while conv.sc.lambdas.keys() - done:
        for name in sorted(conv.sc.lambdas.keys() - done):
            done.add(name)
            out += _function(conv, name, extends)
    for header, arms in sorted(conv.sc.remote_events.items()):
        out += ['', header] + [line for test, call in arms for line in (
            [f'  If {test}', f'    {call}', '  EndIf'] if test else [f'  {call}'])] + ['EndEvent']
    return out


def _function(conv, name: str, extends: str) -> list:
    """Lambda `name`'s function: its parameters into the script's variables, its wait, then its body."""
    block = _block(conv, name)
    params = [safe_property_name(p) for p in split_param_names(block.filter)]
    types = [conv.sc.var_types.get(p.lower(), 'Form') for p in params]
    takes = ', '.join(f'Form akArg{i}' for i in range(len(params)))
    sets = [f'  {p} = akArg{i}' + ('' if t == 'Form' else f' as {t}') for i, (p, t) in enumerate(zip(params, types))]
    body = _script.emit_body(conv, block.body, extends, 1)
    return ['', f'Function {name}({takes})', *sets, *conv.sc.lambdas[name], *body, 'EndFunction']
