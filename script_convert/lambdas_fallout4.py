"""xNVSE lambdas and event handlers on Fallout 4, on a script that has an instance (its blocks, not a Function).

A lambda is a `lambda` block of its script (tes4.parser), named where it was written. A converted command that
takes one hoists it into a function of that name on the script, so the variables it captures are the script's
own: CallAfterSeconds, CallAfterFrames and CallWhen start it on its own thread, waiting first. SetEventHandler
registers for the reference's remote event, and the script handles it, calling the lambda or user function with
the event's two forms.

See: docs/fork/fo4_plan_closing_drift.md#g18
"""

import dataclasses
import re

from script_convert.constants import papyrus_quoted, papyrus_script_name, safe_property_name
from script_convert.emit import expr as _expr, script as _script
from script_convert.target import is_fallout4
from script_convert.tes4 import nodes as N
from script_convert.tes4.parser import LAMBDA_BLOCK, LAMBDA_PREFIX, split_param_names

#: A filter's xNVSE keys: the event's first and second form.
FILTERS = {'first': 0, '1': 0, 'second': 1, '2': 1}
#: Seconds a frame lasts at 60 frames a second, and between two tests of a CallWhen condition.
FRAME, WHEN_TEST = 1 / 60, 0.1
#: Signatures a placed reference has.
PLACED = frozenset({'REFR', 'ACHR', 'ACRE', 'PGRE', 'PMIS'})
#: Scalar Papyrus types passed directly to a hoisted lambda rather than cast from Form.
_SCALARS = frozenset({'Int', 'Float', 'Bool', 'String'})
#: FNV menu ID -> Fallout 4 menu name for JIP SetOnMenuOpen/CloseEventHandler.
MENU_NAMES = {
    '1001': 'MessageBoxMenu', '1002': 'PipboyMenu', '1003': 'PipboyMenu', '1004': 'PauseMenu',
    '1008': 'ContainerMenu', '1009': 'DialogueMenu', '1012': 'SleepWaitMenu', '1013': 'PauseMenu',
    '1014': 'LockpickingMenu', '1023': 'PipboyMenu', '1027': 'LevelUpMenu', '1035': 'PipboyMenu',
    '1053': 'BarterMenu', '1057': 'TerminalMenu', '1077': 'CookingMenu',
}
#: Opener for Fallout 4's OnMenuOpenCloseEvent.
_MENU_EVENT = 'Event OnMenuOpenCloseEvent(String asMenuName, Bool abOpening)'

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
    fixed_sender: str = ''

    def header(self) -> str:
        """The event's Papyrus opener."""
        return f'Event {self.sender}.{self.name}({self.sender} akSender{self.params})'


_ADDED = Remote('ObjectReference', 'OnItemAdded', ', Form akBaseItem, int aiItemCount, ObjectReference akItemReference, '
                'ObjectReference akSourceContainer', ('akBaseItem', 'akSender'), 1, inventory=True)
_LOAD = Remote('Actor', 'OnPlayerLoadGame', '', (), fixed_sender='Game.GetPlayer()')
_POST_LOAD = Remote('Actor', 'OnPlayerLoadGame', '', ('1',), fixed_sender='Game.GetPlayer()')
_NOTE = Remote('ObjectReference', 'OnItemAdded', ', Form akBaseItem, int aiItemCount, ObjectReference akItemReference, '
               'ObjectReference akSourceContainer', ('akBaseItem',),
               test='(akBaseItem is Book || akBaseItem is Holotape)', fixed_sender='Game.GetPlayer()')
_STAGE = Remote('Quest', 'OnStageSet', ', int auiStageID, int auiItemID', ('akSender', 'auiStageID'))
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
    'postloadgame': _POST_LOAD, 'loadgame': _LOAD,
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


def _add_arm(ctx, event: Remote, test: str, handled: str) -> None:
    """Append `(test, handled)` to `event`'s remote-event arms if not already present."""
    arms = ctx.sc.remote_events.setdefault(event.header(), [])
    if (test, handled) not in arms:
        arms.append((test, handled))


def _is_form_list(ctx, name: str) -> bool:
    """Whether `name` names a FormList record in the cross-reference graph."""
    fid = ctx.xref.edid_to_formid.get(name.lower(), '') if ctx.xref else ''
    return bool(fid) and ctx.xref.record_type.get(fid) == 'FLST'


def _filter_test(ctx, event: Remote, slot: int, form: str, raw: str, text: str) -> str:
    """Condition checking event argument `form` against filter `raw` (`text`)."""
    if event.inventory and slot == 0 and _is_form_list(ctx, raw):
        return f'{text}.HasForm({form})'
    return f'{form} == {text}'


def _new_game_handler(ctx, call):
    """`SetEventHandler "NewGame" <handler>`: run once on F4SE kMessage_NewGame via F3NV_Extender.NewGame."""
    handled = _handler(ctx, call.source(1), ()) if _hosted(ctx) and len(call) >= 2 else None
    if handled is None:
        return ctx.note(call.written())
    return f'If F3NV_Extender.NewGame({papyrus_quoted(ctx.sc.edid or "Script")})\n  {handled}\nEndIf'


def set_event_handler(ctx, call):
    """`SetEventHandler "<event>" <handler> [first::<form>] [second::<form>]`: registers for its remote event
    (EVENTS), handled by the script (hoisted); a note for another event, filter or script."""
    ev_name = call.source(0, '').strip('"').lower()
    if ev_name == 'newgame':
        return _new_game_handler(ctx, call)
    event, filters = EVENTS.get(ev_name), _filters(call)
    if not (event and _hosted(ctx)) or filters is None or _own_death(ctx, call, event):
        return ctx.note(call.written())
    if not event.fixed_sender and not (filters and _listens(ctx, filters.get(event.listened, ''))):
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(1), event.forms)
    if handled is None:
        return ctx.note(call.written())
    texts = {i: _filter_form(ctx, text, call.extends, event.inventory and i == 0) for i, text in filters.items()}
    tests = [_filter_test(ctx, event, i, form, filters[i], texts[i]) for i, form in enumerate(event.forms)
             if i in texts and filters[i].lower() not in ctx.sc.var_types]
    _add_arm(ctx, event, ' && '.join([event.test] * bool(event.test) + tests), handled)
    raw_sender = event.fixed_sender or texts[event.listened]
    sender = f'{raw_sender} as Actor' if event.sender == 'Actor' and not event.fixed_sender else raw_sender
    items = ([f'AddInventoryEventFilter({texts.get(0, "None")})']
             if event.inventory and not _has_unfiltered_on_add(ctx._tree) else [])
    return '\n'.join([f'RegisterForRemoteEvent({sender}, "{event.name}")', *items])


def set_on_note_added(ctx, call):
    """JIP `SetOnNoteAddedEventHandler <handler> <1|0>`: listens to the player's OnItemAdded for books/holotapes."""
    if not (_hosted(ctx) and len(call) >= 2 and call.source(1).strip() == '1'):
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(0), _NOTE.forms)
    if handled is None:
        return ctx.note(call.written())
    _add_arm(ctx, _NOTE, _NOTE.test, handled)
    return f'RegisterForRemoteEvent({_NOTE.fixed_sender}, "{_NOTE.name}")'


def set_on_quest_stage(ctx, call):
    """JIP `SetOnQuestStageEventHandler <handler> <1|0> <quest> <stage>`: listens to Quest.OnStageSet."""
    if not (_hosted(ctx) and len(call) >= 4 and call.source(1).strip() == '1'):
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(0), _STAGE.forms)
    if handled is None:
        return ctx.note(call.written())
    quest_src = call.source(2).strip()
    quest = call.arg(2) if ctx.sc.var_types.get(quest_src.lower()) else safe_property_name(quest_src)
    if not ctx.sc.var_types.get(quest_src.lower()):
        ctx.sc.property_refs.setdefault(quest, 'Quest')
    _add_arm(ctx, _STAGE, f'akSender == {quest} && auiStageID == {call.arg(3)}', handled)
    return f'RegisterForRemoteEvent({quest}, "{_STAGE.name}")'


def remove_event_handler(ctx, call):
    """`RemoveEventHandler "<event>" <handler> [first::<form>] [second::<form>]`: UnregisterForRemoteEvent."""
    event, filters = EVENTS.get(call.source(0, '').strip('"').lower()), _filters(call)
    if not (event and _hosted(ctx)) or filters is None:
        return ctx.note(call.written())
    if not event.fixed_sender and not (filters and _listens(ctx, filters.get(event.listened, ''))):
        return ctx.note(call.written())
    raw_sender = event.fixed_sender or _filter_form(ctx, filters[event.listened], call.extends)
    sender = f'{raw_sender} as Actor' if event.sender == 'Actor' and not event.fixed_sender else raw_sender
    return f'UnregisterForRemoteEvent({sender}, "{event.name}")'


def set_on_menu_event(ctx, call):
    """JIP `SetOnMenuOpen/CloseEventHandler <handler> <1|0> <menuID>`: Register/UnregisterForMenuOpenCloseEvent."""
    if not (_hosted(ctx) and len(call) >= 3):
        return ctx.note(call.written())
    menu_id = call.source(2).strip()
    fo4_menu = MENU_NAMES.get(menu_id)
    flag = call.source(1).strip()
    if not fo4_menu or flag not in ('0', '1'):
        return ctx.note(call.written())
    if flag == '0':
        return f'UnregisterForMenuOpenCloseEvent("{fo4_menu}")'
    handled = _handler(ctx, call.source(0), (menu_id,))
    if handled is None:
        return ctx.note(call.written())
    opening = 'abOpening' if call.name == 'setonmenuopeneventhandler' else '!abOpening'
    arms = ctx.sc.remote_events.setdefault(_MENU_EVENT, [])
    arm = (f'{opening} && asMenuName == "{fo4_menu}"', handled)
    if arm not in arms:
        arms.append(arm)
    return f'RegisterForMenuOpenCloseEvent("{fo4_menu}")'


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


def _filter_form(ctx, name: str, extends: str, allow_list: bool = False) -> str:
    """Filter `name` as Papyrus; a FormList on an inventory filter stays typed FormList."""
    if name.lower() in ('player', 'playerref'):
        return 'Game.GetPlayer()'
    if allow_list and _is_form_list(ctx, name):
        prop = safe_property_name(name)
        ctx.sc.property_refs.setdefault(prop, 'FormList')
        return prop
    return ctx._resolve_objref_ref(name, extends)


def _iter_calls(tree):
    """Yield every statement-level N.Call across `tree`'s blocks."""
    for block in tree.blocks:
        for st in N.walk_stmts(block.body):
            if isinstance(st, N.ExprStmt) and isinstance(st.expr, N.Call):
                yield st.expr


def _has_unfiltered_on_add(tree) -> bool:
    """True when `tree` registers an unfiltered OnItemAdded handler (e.g. SetOnNoteAddedEventHandler)."""
    if not tree:
        return False
    for call in _iter_calls(tree):
        low = call.name.lower()
        if low == 'setonnoteaddedeventhandler':
            return True
        if low in ('seteventhandler', 'seteventhandleralt') and len(call.args) >= 2:
            ev = getattr(call.args[0], 'text', '').strip('"').lower()
            if ev in ('onadd', 'showoff:onadd') and not any(
                    getattr(a, 'text', '').split('::', 1)[0].strip('"').lower() in ('first', '1')
                    for a in call.args[2:]):
                return True
    return False


#: Handler registration calls that require the hosting FO4 Quest to stay running.
_QUEST_EVENT_CALLS = frozenset({
    'seteventhandler', 'seteventhandleralt', 'setonnoteaddedeventhandler',
    'setonqueststageeventhandler', 'setonmenuopeneventhandler', 'setonmenucloseeventhandler',
})


def keeps_quest_alive(tree) -> bool:
    """True on Fallout 4 when `tree` hosts remote/menu events or MenuMode 4 that Stop() would unregister."""
    if not (is_fallout4() and tree):
        return False
    if any(b.btype.lower() == 'menumode' and (b.filter or '').strip() == '4' for b in tree.blocks):
        return True
    return any(call.name.lower() in _QUEST_EVENT_CALLS for call in _iter_calls(tree))


def form_lambda_params(tree) -> set:
    """Lowercased first parameter names of lambdas passed to base-Form events (OnNoteAdded, OnAdd)."""
    if not (is_fallout4() and tree):
        return set()
    by_name = {b.name: b for b in tree.blocks if b.btype == LAMBDA_BLOCK}
    out = set()
    for call in _iter_calls(tree):
        low = call.name.lower()
        node = (call.args[0] if low == 'setonnoteaddedeventhandler' and call.args else
                call.args[1] if low in ('seteventhandler', 'seteventhandleralt') and len(call.args) >= 2
                and getattr(call.args[0], 'text', '').strip('"').lower() in ('onadd', 'showoff:onadd') else None)
        target = (getattr(node, 'name', '') or getattr(node, 'text', '')) if node else ''
        lam = by_name.get(target)
        params = split_param_names(lam.filter) if lam else ()
        if params:
            out.add(params[0].lower())
    return out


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
    takes = ', '.join(f'{t if t in _SCALARS else "Form"} akArg{i}' for i, t in enumerate(types))
    sets = [f'  {p} = akArg{i}' + ('' if t == 'Form' or t in _SCALARS else f' as {t}')
            for i, (p, t) in enumerate(zip(params, types))]
    body = _script.emit_body(conv, block.body, extends, 1)
    return ['', f'Function {name}({takes})', *sets, *conv.sc.lambdas[name], *body, 'EndFunction']
