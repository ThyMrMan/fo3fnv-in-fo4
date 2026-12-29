"""xNVSE lambdas and event handlers on Fallout 4, on a script that has an instance (its blocks, not a Function).

A lambda is a `lambda` block of its script (source.parser), named where it was written. A converted command that
takes one hoists it into a function of that name on the script, so the variables it captures are the script's
own: CallAfterSeconds, CallAfterFrames and CallWhen start it on its own thread, waiting first. SetEventHandler
registers for the reference's remote event, and the script handles it, calling the lambda or user function with
the event's two forms.

See: docs/fork/fo4_plan_closing_drift.md#g18
"""

import dataclasses
import functools
import re

from fo4_import.spike.conditions import fnv_av_name
from script_convert import nvse_falloutnv as _nvse, udf_fallout4 as _udf4
from script_convert.constants import (FALLOUT4_UDF_HOST_PREFIX, UDF_CALLER_PARAM, UDF_RESULT_VAR, papyrus_quoted,
                                      papyrus_script_name, safe_property_name)
from script_convert.emit import expr as _expr, script as _script
from script_convert.target import ARRAY_TYPE, av_property, fallout4_actor_values, is_fallout4
from script_convert.source import nodes as N
from script_convert.source.lambda_scope import is_lambda, lambdas_in
from script_convert.source.parser import LAMBDA_BLOCK, LAMBDA_PREFIX, split_param_names
from script_convert.symbols import fits_reference, type_of_expr

#: A filter's xNVSE keys: the event's first and second form.
FILTERS = {'first': 0, '1': 0, 'second': 1, '2': 1}
#: ShowOff's event before an activation. Its filters count from 0: the activated, by whom, 1 while nothing stopped it.
PRE_ACTIVATE, _PRE_FILTERS = 'showoff:onpreactivate', {'0': 0, '1': 1, '2': 2, 'priority': 3}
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
#: The parameter a lambda gets its event's reference in, xNVSE's `this`, and the names that read it.
_CALLER, _THIS = ('ObjectReference', UDF_CALLER_PARAM), frozenset({'this', 'self', 'getself'})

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
#: The function running a start-up quest's load handlers for the save just loaded.
JUST_LOADED = 'Function TES4_JustLoaded()'
_LOAD = Remote('Actor', 'OnPlayerLoadGame', '', (), fixed_sender='Game.GetPlayer()')
_POST_LOAD = Remote('Actor', 'OnPlayerLoadGame', '', ('1',), fixed_sender='Game.GetPlayer()')
_NOTE = Remote('ObjectReference', 'OnItemAdded', ', Form akBaseItem, int aiItemCount, ObjectReference akItemReference, '
               'ObjectReference akSourceContainer', ('akBaseItem',),
               test='(akBaseItem is Book || akBaseItem is Holotape)', fixed_sender='Game.GetPlayer()')
_STAGE = Remote('Quest', 'OnStageSet', ', int auiStageID, int auiItemID', ('akSender', 'auiStageID'))
_AID_EQUIP = Remote('Actor', 'OnItemEquipped', ', Form akBaseObject, ObjectReference akReference',
                    ('akBaseObject',), fixed_sender='Game.GetPlayer()')
_CRIPPLE = Remote('Actor', 'OnCripple', ', ActorValue akActorValue, Bool abCrippled', ('akSender', 'akActorValue'))
_COMPLETE = Remote('Quest', 'OnQuestShutdown', '', ('akSender',))
_LOC_CHANGE = Remote('Actor', 'OnLocationChange', ', Location akOldLoc, Location akNewLoc',
                     ('Game.GetPlayer().GetParentCell()',), fixed_sender='Game.GetPlayer()')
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
#: Events F3NV.dll sends for any reference (events.cpp).
ENGINE_EVENTS = frozenset({'onstartcombat', 'ondeath', 'onhit', 'onload', 'onmagiceffecthit', 'onsell', 'oncrosshairon',
                           'oncrosshairoff', 'onfasttravel'})
#: Events whose form at this place is a base record, not a reference.
_BASE_FORM_AT = {'onadd': 0, 'showoff:onadd': 0, 'onsell': 0, 'onmagiceffecthit': 1}


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def _is_udf_host(ctx) -> bool:
    """True inside a Global UDF that hosts events on a quest."""
    return bool(ctx.sc.in_udf and _udf4.is_global(ctx._tree, ctx))


def _host_obj(ctx) -> str:
    """Object expression hosting events/timers: `Self` on an instance script, `TES4Host_<edid>` in a Global UDF."""
    if not _is_udf_host(ctx):
        return 'Self'
    edid = ctx.sc.edid or 'UDF'
    prop = FALLOUT4_UDF_HOST_PREFIX + safe_property_name(edid)
    ctx.sc.property_refs[prop] = papyrus_script_name(edid)
    return prop


def host_prefix(ctx) -> str:
    """Receiver prefix (`TES4Host_<edid>.` in a Global UDF, else `''`)."""
    return f'{_host_obj(ctx)}.' if _is_udf_host(ctx) else ''


def call_after(ctx, call):
    """`CallAfterSeconds`/`CallAfter`/`CallAfterFrames <delay> <lambda|udf> [mode] [arguments]`: on its own thread after
    waiting; mode 1 waits in menus too.
    See: docs/fork/nvse_script_language.md#delayed-calls
    """
    name, delay = call.source(1, '').strip(), call.source(0, '').strip()
    if not (_starts(ctx) and len(call) >= 2):
        return ctx.note(call.written())
    frames, wait = call.name == 'callafterframes', 'WaitMenuMode' if call.source(2, '').strip() == '1' else 'Wait'
    first, seconds = [], ''
    if re.fullmatch(r'[\d.]+', delay):
        seconds = f'{float(delay) * (FRAME if frames else 1):.4f}'
    else:
        first = [('Float', 'afDelay', _nvse.typed_text(ctx, call.args[0], call.extends, 'Float'))]
    lines = [f'  Utility.{wait}({seconds or "afDelay" + (f" * {FRAME:.4f}" if frames else "")})']
    kinds = _taken(ctx, name)
    return _delayed(ctx, call, name, lines, _sent(ctx, call, 3, kinds), first,
                    f'TES4Delayed_{safe_property_name(name)}_{(seconds or "afDelay").replace(".", "_")}')


def call_when(ctx, call):
    """`CallWhen <lambda|udf> <condition lambda|udf> [flags] [arguments]`: on its own thread once the condition holds;
    flag 1 gives the arguments to the function, 2 to the condition.
    See: docs/fork/nvse_script_language.md#delayed-calls
    """
    name, test = call.source(0, '').strip(), call.source(1, '').strip()
    flags = _flag_bits(call.source(2, '0'))
    if not _starts(ctx):
        return ctx.note(call.written())
    given = _sent(ctx, call, 3, _taken(ctx, test)) if flags & 2 else []
    first = [(kind, f'ak{kind.strip("[]")}Test{i}', value) for i, (kind, value) in enumerate(given)]
    held = _condition(ctx, call, test, first)
    if not held or re.fullmatch(r'[\s()!]*(?:false|none|0)[\s()]*', held, re.I):
        return ctx.note(call.written())
    lines = [f'  While !({held})', f'    Utility.Wait({WHEN_TEST})', '  EndWhile']
    return _delayed(ctx, call, name, lines, _sent(ctx, call, 3, _taken(ctx, name)) if flags & 1 else [], first,
                    f'TES4When_{safe_property_name(name)}', test)


def _flag_bits(written: str) -> int:
    """A flags argument, a number or a sum (`(1 + 2 + 16)`); 0 for others."""
    return sum(map(int, re.findall(r'\d+', written))) if re.fullmatch(r'[\s\d()+|]+', written) else 0


def _condition(ctx, call, test: str, first: list) -> str:
    """The Papyrus of condition `test` of a CallWhen, a lambda or user function given `first`; '' for neither."""
    block = _block(ctx, test)
    value = _only_value(block) if block else None
    if value is None:
        typed = _udf4.result_type(ctx, test) if test else ''
        return _handler(ctx, test, tuple(name for _kind, name, _value in first)) or '' if typed and not block else ''
    held = _nvse.text(ctx, value, call.extends, 'Bool')
    for name, (kind, arg, _value) in zip(split_param_names(block.filter), first):
        want = ctx.sc.var_types.get(name.lower(), 'Form')
        read = arg if want in (kind, 'Form') else f'({arg} as {want})'
        held = re.sub(rf'(?<![\w."]){re.escape(safe_property_name(name))}\b', read, held, flags=re.I)
    return held


def _delayed(ctx, call, name: str, lines: list, sent: list, first: list, wrapper: str, test: str = ''):
    """The start of a function that runs `lines` (a wait) and then lambda or user function `name` with `sent`
    [(type, value)]; it takes `first` [(type, name, value)] too. `wrapper` names the one made for a user function."""
    values = [(kind, value) for kind, _name, value in first]
    if _hoistable(ctx, name) and not _used_again(ctx, name):
        captured = _capture(ctx, call.extends, name, *filter(None, (test,)))
        ctx.sc.lambdas[name] = lines
        ctx.sc.captures[name] = [(kind, arg) for kind, arg, _value in first] + captured
        return _started(ctx, name, _filled(ctx, name, sent) + values + captured)
    names = [(kind, f'ak{kind.strip("[]")}{i}') for i, (kind, _value) in enumerate(sent)]
    ctx.sc.var_types.update({arg.lower(): kind for kind, arg in names + [(k, a) for k, a, _v in first]})
    handled = _handler(ctx, name, tuple(arg for _kind, arg in names))
    if handled is None:
        return ctx.note(call.written())
    fn_name = '_'.join([wrapper, *(arg for _kind, arg in names)])
    captured = _capture(ctx, call.extends, test) if test else []
    ctx.sc.hoisted_funcs[fn_name] = (_takes(names + [(k, a) for k, a, _v in first] + captured), [*lines, f'  {handled}'])
    return _started(ctx, fn_name, sent + values + captured)


def call_lambda(ctx, call):
    """`Call <lambda> [arguments]`: its function, run at once, whose result a value is read from.
    See: docs/fork/nvse_script_language.md#lambda-variables
    """
    name = call.source(0, '').strip()
    if not _hoistable(ctx, name) or ctx.sc.lambdas.get(name):
        return ctx.note(call.written())
    captured = _capture(ctx, call.extends, name)
    ctx.sc.lambdas[name], ctx.sc.captures[name] = [], captured
    ctx.sc.lambda_results[name] = _udf4.result_type(ctx, name)
    values = [value for _kind, value in _filled(ctx, name, _sent(ctx, call, 1, _taken(ctx, name)))]
    return f'{host_prefix(ctx)}{name}({", ".join(values + [local for _kind, local in captured])})'


def ar_foreach(ctx, call):
    """xNVSE `ar_ForEach <array|GLTA> <udf>`: iterates entries (chunked for GLTA) calling `<udf>.TES4Call`."""
    if not (is_fallout4() and len(call) >= 2):
        return ctx.note(call.written())
    hname = call.source(1).strip()
    fid = ctx.xref.edid_to_formid.get(hname.lower(), '') if ctx.xref else ''
    if not fid:
        return ctx.note(call.written())
    prop = papyrus_script_name(ctx.xref.formid_to_edid.get(fid, hname))
    ctx.sc.loop_locals += 1
    n = ctx.sc.loop_locals
    src_node = call.args[0]
    if isinstance(src_node, N.Call) and src_node.name.lower() in ('glta', 'getloadedtypearray'):
        ft = _expr.emit(ctx, src_node.args[0], call.extends) if src_node.args else '0'
        off, tot, chunk, idx = f'TES4_FEOff{n}', f'TES4_FETot{n}', f'TES4_FEChunk{n}', f'TES4_FEIdx{n}'
        it_expr = f'CRUI_Array.Iterator({chunk}, {idx})'
        ctx.sc.udf_calls.append((prop, ('None', it_expr)))
        return '\n'.join([
            f'Int {off} = 0',
            f'Int {tot} = F3NV_Extender.GetLoadedTypeCount({ctx._cast(ft, "Int")})',
            f'While {off} < {tot}',
            f'  Var[] {chunk} = CRUI_Array.FromForms(F3NV_Extender.GetLoadedTypeSlice({ctx._cast(ft, "Int")}, {off}, 100))',
            f'  Int {idx} = 0',
            f'  While {idx} < CRUI_Array.Size({chunk})',
            f'    {prop}.TES4Call(None, {it_expr})',
            f'    {idx} += 1',
            '  EndWhile',
            f'  {off} += 100',
            'EndWhile',
        ])
    arr_v, idx = f'TES4_FEArr{n}', f'TES4_FEIdx{n}'
    arr_expr = _nvse.array_text(ctx, src_node, call.extends)
    it_expr = f'CRUI_Array.Iterator({arr_v}, {idx})'
    ctx.sc.udf_calls.append((prop, ('None', it_expr)))
    return '\n'.join([
        f'Var[] {arr_v} = {arr_expr}',
        f'Int {idx} = 0',
        f'While {idx} < CRUI_Array.Size({arr_v})',
        f'  {prop}.TES4Call(None, {it_expr})',
        f'  {idx} += 1',
        'EndWhile',
    ])


def _add_arm(ctx, event: Remote, test: str, handled: str) -> None:
    """Append `(test, handled)` to `event`'s remote-event arms if not already present."""
    arms = ctx.sc.remote_events.setdefault(event.header(), [])
    if (test, handled) not in arms:
        arms.append((test, handled))


def _add_raw_arm(ctx, header: str, test: str, handled: str) -> None:
    """Append `(test, handled)` to raw event `header`'s arms if not already present."""
    arms = ctx.sc.remote_events.setdefault(header, [])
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
    """`SetEventHandler "NewGame" <handler>`: run once in a new game, each handler under its own name.
    See: docs/fork/nvse_script_language.md#new-game-handlers
    """
    handled = _handler(ctx, call.source(1), ()) if _hosted(ctx) and len(call) >= 2 else None
    if handled is None:
        return ctx.note(call.written())
    host = host_prefix(ctx) if handled.startswith(LAMBDA_PREFIX) else ''
    key = f'{ctx.sc.edid or "Script"}:{call.source(1).strip()}'
    return f'If F3NV_Extender.NewGame({papyrus_quoted(key)})\n  {host}{handled}\nEndIf'


def _custom_event_wrapper(ctx, ev_low: str, hname: str) -> 'str | None':
    """Emit a deterministic `Function TES4Event_<ev>_<h>(Var[] akArgs)` wrapper for a custom event listener.

    See: docs/fork/nvse_script_language.md#calls-by-name
    """
    fn_name = f'TES4Event_{safe_property_name(ev_low)}_{safe_property_name(hname)}'
    if hname.startswith(LAMBDA_PREFIX):
        if not _hoistable(ctx, hname):
            return None
        ctx.sc.lambdas[hname] = []
        params = split_param_names(_block(ctx, hname).filter)
        if not params:
            ctx.sc.hoisted_funcs[fn_name] = ('Var[] akArgs', [f'  {hname}()'])
            return fn_name
        types = [ctx.sc.var_types.get(p.lower(), 'Form') for p in params]
        unpacked = [f'F3NV_Arrays.ArrayOf(CRUI_Array.ValueAt(akArgs, {i}))' if t == ARRAY_TYPE
                    else f'(CRUI_Array.ValueAt(akArgs, {i}) as {t if t in _SCALARS else "Form"})'
                    for i, t in enumerate(types)]
        ctx.sc.hoisted_funcs[fn_name] = ('Var[] akArgs', [f'  {hname}({", ".join(unpacked)})'])
        return fn_name
    handled = _handler(ctx, hname, ())
    if handled is None:
        return None
    ctx.sc.hoisted_funcs[fn_name] = ('Var[] akArgs', [f'  {handled}'])
    return fn_name


#: Built-in xNVSE/JIP engine events with no FO4 remote equivalent: never routed to the custom event bus.
_UNSUPPORTED_ENGINE_EVENTS = frozenset({
    'ondrop', 'onequip', 'onunequip', 'onhitwith',
    'onmagicapply', 'onpackagechange', 'onpackagedone', 'onpackagestart', 'onfireweapon',
    'onbuy', 'oncombatend', 'onreset', 'onunload',
})


def _is_cell_or_list(ctx, name: str) -> bool:
    """True if `name` is a CELL or FLST record in xref."""
    fid = ctx.xref.edid_to_formid.get(name.lower(), '') if ctx.xref else ''
    return bool(fid) and ctx.xref.record_type.get(fid) in ('CELL', 'FLST')


def _cell_event_handler(ctx, call, entering: bool):
    """`SetEventHandler "OnCellEnter"|"OnCellExit" <handler> first::<cell|flst>` via Player OnLocationChange."""
    filters = _filters(call)
    raw = filters.get(0, '') if filters else ''
    if not (_hosted(ctx) and isinstance(raw, str) and raw and _is_cell_or_list(ctx, raw)):
        return ctx.note(call.written())
    cur = 'Game.GetPlayer().GetParentCell()'
    last = 'F3NV_Extender.AuxVarGetRef(Game.GetPlayer(), "__f3nv_last_cell", 0, "")'
    handled = _handler(ctx, call.source(1), (cur if entering else last,))
    if handled is None:
        return ctx.note(call.written())
    prop = safe_property_name(raw)
    is_list = _is_form_list(ctx, raw)
    ctx.sc.property_refs.setdefault(prop, 'FormList' if is_list else 'Cell')
    subj = cur if entering else last
    test = f'{prop}.HasForm({subj})' if is_list else f'{subj} == {prop}'
    _add_arm(ctx, _LOC_CHANGE, test, handled)
    if not entering:
        _add_arm(ctx, _LOC_CHANGE, '', f'F3NV_Extender.AuxVarSetRef(Game.GetPlayer(), "__f3nv_last_cell", {cur}, 0, "")')
    return f'{host_prefix(ctx)}RegisterForRemoteEvent(Game.GetPlayer(), "OnLocationChange")'


def _on_add_list_test(ctx, items: tuple) -> str:
    """Disjunction testing `akBaseItem` against inline `Ar_List` form names."""
    props = []
    for item in items:
        prop = safe_property_name(item)
        ctx.sc.property_refs.setdefault(prop, 'Form')
        props.append(f'akBaseItem == {prop}')
    return '(' + ' || '.join(props) + ')'


def _can_host(ctx) -> bool:
    """Whether the script is on a form, so F3NV.dll can call its functions."""
    return _hosted(ctx) and (_is_udf_host(ctx) or ctx._script_extends in ('Quest', 'ObjectReference', 'Actor'))


def _one_sender(ctx, event, filters) -> bool:
    """Whether `filters` name the one reference remote event `event` listens to."""
    name = filters.get(event.listened) if event and filters else None
    return isinstance(name, str) and _listens(ctx, name)


def _is_engine_event(name: str) -> bool:
    """Whether F3NV.dll sends event `name` (OnCrosshairOn:27 has a type code)."""
    event, _, code = name.partition(':')
    return event in ENGINE_EVENTS and (not code or code.isdigit() and event.startswith('oncrosshair'))


def _engine_event_handler(ctx, call, name: str, filters, register: bool, at: int = 1,
                          given: tuple = (('akFirst', 'akSecond'),)):
    """Handler argument `at`, `given` the event's forms and whom it runs on, on or off ENGINE_EVENTS event `name` of
    any reference; none when a record it filters by was not made, as None is no filter. A number filters nothing.
    See: docs/fork/nvse_script_language.md#engine-events
    """
    hname = call.source(at, '').strip()
    if not _can_host(ctx) or filters is None or any(isinstance(text, tuple) for text in filters.values()):
        return ctx.note(call.written())
    filters = _named_filters(filters)
    fn_name = f'TES4On_{name.replace(":", "_")}_{safe_property_name(hname)}'
    if register:
        handled = _handler(ctx, hname, *given)
        if handled is None:
            return ctx.note(call.written())
        ctx.sc.hoisted_funcs[fn_name] = ('Form akFirst, Form akSecond', [f'  {handled}'])
    forms = _event_forms(ctx, filters, call.extends)
    script = papyrus_quoted(papyrus_script_name(ctx.sc.edid or 'Script'))
    api = 'ListenForEvent' if register else 'StopListening'
    line = (f'F3NV_Extender.{api}({papyrus_quoted(name)}, {_host_obj(ctx)}, {script}, {papyrus_quoted(fn_name)}, '
            f'{", ".join(forms)})')
    return _if_made(ctx, line, forms, filters)


def _named_filters(filters: dict) -> dict:
    """The filters of the event's two forms that name one."""
    return {i: text for i, text in filters.items() if i in (0, 1) and not text.isdigit()}


def _event_forms(ctx, filters: dict, extends: str) -> list:
    """The event's two forms as Papyrus, None without a filter."""
    return [_filter_form(ctx, filters[i], extends, not _listens(ctx, filters[i])) if i in filters else 'None'
            for i in (0, 1)]


def _if_made(ctx, line: str, forms: list, filters: dict) -> str:
    """`line` where each record `filters` names was made: a None would filter nothing."""
    named = [forms[i] for i in sorted(filters) if filters[i].lower() not in ('player', 'playerref', *ctx.sc.var_types)]
    return '\n'.join([f'If {" && ".join(named)}', f'  {line}', 'EndIf']) if named else line


def _activation_handler(ctx, call, register: bool):
    """`Set/RemoveEventHandler "ShowOff:OnPreActivate" <function> [0::<activated>] [1::<by whom>] [2::<0|1>]
    ["priority"::<n>]`: F3NV.dll holds such an activation until the functions have answered. A lambda stays a note.
    See: docs/fork/nvse_script_language.md#before-activation
    """
    hname, filters = call.source(1, '').strip(), _filters(call, _PRE_FILTERS)
    known = filters is not None and not any(isinstance(text, tuple) for text in filters.values())
    listener = _listener(ctx, 'preactivate', hname, str(register), _ACTIVATION, stops=True) \
        if known and not hname.startswith(LAMBDA_PREFIX) else None
    if listener is None:
        return ctx.note(call.written())
    named = _named_filters(filters)
    forms = _event_forms(ctx, named, call.extends)
    return _if_made(ctx, f'F3NV_Extender.ListenForActivation({listener}, {", ".join(forms)}, {filters.get(2, "-1")}, '
                         f'{filters.get(3, "1")})', forms, named)


def _custom_event_handler(ctx, call, register: bool):
    """`SetEventHandler` / `RemoveEventHandler` for a mod-defined custom event via F3NV_Extender."""
    ev_raw = call.source(0, '').strip().strip('"')
    hname = call.source(1, '').strip()
    if not (_can_host(ctx) and len(call) == 2 and ev_raw and hname) or ev_raw.lower() in _UNSUPPORTED_ENGINE_EVENTS:
        return ctx.note(call.written())
    fn_name = _custom_event_wrapper(ctx, ev_raw.lower(), hname) if register else (
        f'TES4Event_{safe_property_name(ev_raw.lower())}_{safe_property_name(hname)}')
    if fn_name is None:
        return ctx.note(call.written())
    ev_expr = papyrus_quoted(ev_raw) if call.source(0, '').strip().startswith('"') else call.arg(0)
    script = papyrus_quoted(papyrus_script_name(ctx.sc.edid or 'Script'))
    api = 'RegisterCustomEvent' if register else 'UnregisterCustomEvent'
    return f'F3NV_Extender.{api}({ev_expr}, {_host_obj(ctx)}, {script}, {papyrus_quoted(fn_name)})'


def _external_event_handler(ctx, call):
    """`SetEventHandler "OnMCMSettingChange|<mod>" <handler>`: FO4 F4SE RegisterForExternalEvent."""
    ev_raw = call.source(0, '').strip().strip('"')
    hname = call.source(1, '').strip()
    if not (_hosted(ctx) and len(call) == 2 and ev_raw and hname):
        return ctx.note(call.written())
    handled = _handler(ctx, hname, ('asModName', 'asId'))
    if handled is None:
        return ctx.note(call.written())
    fn_name = f'TES4Ext_{safe_property_name(ev_raw)}'
    ctx.sc.hoisted_funcs[fn_name] = ('String asModName, String asId', [f'  {handled}'])
    return f'{host_prefix(ctx)}RegisterForExternalEvent({papyrus_quoted(ev_raw)}, {papyrus_quoted(fn_name)})'


#: Events with a handler of their own.
_OWN_EVENTS = {
    'newgame': _new_game_handler,
    'oncellenter': functools.partial(_cell_event_handler, entering=True),
    'oncellexit': functools.partial(_cell_event_handler, entering=False),
    PRE_ACTIVATE: functools.partial(_activation_handler, register=True),
}


def set_event_handler(ctx, call):
    """`SetEventHandler "<event>" <handler> [first::<form>] [second::<form>]`: registers for its remote event (EVENTS)
    or F3NV.dll's (ENGINE_EVENTS), NewGame, OnCellEnter/Exit, FO4 MCM external events, or a mod's custom event."""
    ev_name = call.source(0, '').strip('"').lower()
    if ev_name in _OWN_EVENTS:
        return _OWN_EVENTS[ev_name](ctx, call)
    if ev_name.startswith('onmcmsettingchange|'):
        return _external_event_handler(ctx, call)
    if (heard := _input_event(ctx, call)) and len(call) == 2:
        return _listen_for_input(ctx, call, heard[0], call.source(1), 'True', heard[1])
    event, filters = EVENTS.get(ev_name), _filters(call)
    if _is_engine_event(ev_name) and (not _one_sender(ctx, event, filters) or _own_death(ctx, event)):
        return _engine_event_handler(ctx, call, ev_name, filters, True)
    if event is None:
        return _custom_event_handler(ctx, call, True)
    if not _hosted(ctx) or filters is None:
        return ctx.note(call.written())
    if event.inventory and 1 not in filters:
        filters = {**filters, 1: 'Player'}
    if not event.fixed_sender and not _one_sender(ctx, event, filters):
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(1), event.forms)
    if handled is None:
        return ctx.note(call.written())
    texts = {i: (_on_add_list_test(ctx, val) if isinstance(val, tuple)
                 else _filter_form(ctx, val, call.extends, event.inventory and i == 0))
             for i, val in filters.items()}
    tests = [texts[i] if isinstance(filters[i], tuple)
             else _filter_test(ctx, event, i, form, filters[i], texts[i])
             for i, form in enumerate(event.forms)
             if i in texts and (isinstance(filters[i], tuple) or filters[i].lower() not in ctx.sc.var_types)]
    _add_arm(ctx, event, ' && '.join([event.test] * bool(event.test) + tests), handled)
    raw_sender = event.fixed_sender or texts[event.listened]
    sender = f'{raw_sender} as Actor' if event.sender == 'Actor' and not event.fixed_sender else raw_sender
    prefix = host_prefix(ctx)
    has_list = isinstance(filters.get(0), tuple)
    items = ([f'{prefix}AddInventoryEventFilter({texts.get(0, "None")})']
             if event.inventory and not has_list and not _has_unfiltered_on_add(ctx._tree) else [])
    return '\n'.join([*items, f'{prefix}RegisterForRemoteEvent({sender}, "{event.name}")'])


def set_on_dying(ctx, call):
    """`SetOnDyingEventHandler <1|0> <handler> <flags> [<person, base or flst>]`: the death event of any reference.
    See: docs/fork/nvse_script_language.md#engine-events
    """
    flag, who = call.source(0, '').strip(), call.source(3, '').strip()
    if len(call) < 2 or flag not in ('0', '1'):
        return ctx.note(call.written())
    return _engine_event_handler(ctx, call, 'ondeath', {0: who} if who else {}, flag == '1')


def set_on_quest_complete(ctx, call):
    """JohnnyGuitar `SetJohnnyOnCompleteQuestEventHandler <1|0> <handler> <flags> <quest|flst>` via OnQuestShutdown."""
    if not (_hosted(ctx) and len(call) >= 4):
        return ctx.note(call.written())
    flag, prefix = call.source(0).strip(), host_prefix(ctx)
    raw = call.source(3).strip()
    if flag not in ('0', '1') or not raw:
        return ctx.note(call.written())
    api = 'RegisterForRemoteEvent' if flag == '1' else 'UnregisterForRemoteEvent'
    if flag == '1':
        handled = _handler(ctx, call.source(1), _COMPLETE.forms)
        if handled is None:
            return ctx.note(call.written())
    if _is_form_list(ctx, raw):
        flst = safe_property_name(raw)
        ctx.sc.property_refs.setdefault(flst, 'FormList')
        if flag == '1':
            _add_arm(ctx, _COMPLETE, f'{flst}.HasForm(akSender) && akSender.IsCompleted()', handled)
        ctx.sc.loop_locals += 1
        n = ctx.sc.loop_locals
        i, q = f'TES4_Qi{n}', f'TES4_Q{n}'
        return '\n'.join([f'Int {i} = 0', f'While {i} < {flst}.GetSize()', f'  Quest {q} = {flst}.GetAt({i}) as Quest',
                          f'  If {q}', f'    {prefix}{api}({q}, "OnQuestShutdown")', '  EndIf', f'  {i} += 1', 'EndWhile'])
    quest = call.arg(3) if ctx.sc.var_types.get(raw.lower()) else safe_property_name(raw)
    if not ctx.sc.var_types.get(raw.lower()):
        ctx.sc.property_refs.setdefault(quest, 'Quest')
    if flag == '1':
        _add_arm(ctx, _COMPLETE, f'akSender == {quest} && akSender.IsCompleted()', handled)
    return f'{prefix}{api}({quest}, "OnQuestShutdown")'


def set_on_note_added(ctx, call):
    """JIP `SetOnNoteAddedEventHandler <handler> <1|0>`: listens to the player's OnItemAdded for books/holotapes."""
    if not (_hosted(ctx) and len(call) >= 2 and call.source(1).strip() == '1'):
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(0), _NOTE.forms)
    if handled is None:
        return ctx.note(call.written())
    _add_arm(ctx, _NOTE, _NOTE.test, handled)
    return f'{host_prefix(ctx)}RegisterForRemoteEvent({_NOTE.fixed_sender}, "{_NOTE.name}")'


def set_on_use_aid(ctx, call):
    """JIP `SetOnUseAidItemEventHandler <handler> <1|0> [aidOrList]`: listens to player OnItemEquipped for potions."""
    if not (_hosted(ctx) and len(call) >= 2):
        return ctx.note(call.written())
    flag, prefix = call.source(1).strip(), host_prefix(ctx)
    if flag == '0':
        return f'{prefix}UnregisterForRemoteEvent(Game.GetPlayer(), "OnItemEquipped")'
    if flag != '1':
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(0), _AID_EQUIP.forms, 'akSender')
    if handled is None:
        return ctx.note(call.written())
    test = 'akBaseObject is Potion'
    if len(call) >= 3:
        raw = call.source(2).strip()
        if raw.lower() not in ctx.sc.var_types:
            item = _filter_form(ctx, raw, call.extends, True)
            test = f'akBaseObject is Potion && {item}.HasForm(akBaseObject)' if _is_form_list(ctx, raw) else f'akBaseObject == {item}'
    _add_arm(ctx, _AID_EQUIP, test, handled)
    return f'{prefix}RegisterForRemoteEvent(Game.GetPlayer(), "OnItemEquipped")'


def set_on_hit(ctx, call):
    """JIP `SetOnHitEventHandler <handler> <1|0> [<person, base or flst>]`: the handler runs on whoever was hit, given
    nothing.
    See: docs/fork/nvse_script_language.md#handler-this
    """
    flag, who = call.source(1, '').strip(), call.source(2, '').strip()
    if flag not in ('0', '1'):
        return ctx.note(call.written())
    return _engine_event_handler(ctx, call, 'onhit', {0: who} if who else {}, flag == '1', 0,
                                 ((), 'akFirst as ObjectReference'))


def set_on_crippled_limb(ctx, call):
    """JIP `SetOnCrippledLimbEventHandler <handler> <1|0> [actor]`: FO4 remote Actor.OnCripple."""
    if not (_hosted(ctx) and len(call) >= 2):
        return ctx.note(call.written())
    flag, prefix = call.source(1).strip(), host_prefix(ctx)
    raw = call.source(2).strip() if len(call) >= 3 else ''
    target = _filter_form(ctx, raw, call.extends) if raw and _listens(ctx, raw) else 'Game.GetPlayer()'
    sender = target if target == 'Game.GetPlayer()' else f'{target} as Actor'
    if flag == '0':
        return f'{prefix}UnregisterForRemoteEvent({sender}, "OnCripple")'
    if flag != '1':
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(0), _CRIPPLE.forms[1:], 'akSender')
    if handled is None:
        return ctx.note(call.written())
    _add_arm(ctx, _CRIPPLE, 'abCrippled', handled)
    return f'{prefix}RegisterForRemoteEvent({sender}, "OnCripple")'


def set_on_fast_travel(ctx, call):
    """JIP `SetOnFastTravelEventHandler <handler> <1|0>`: the handler gets the reference the player lands at.
    See: docs/fork/nvse_script_language.md#engine-events
    """
    flag = call.source(1, '').strip()
    if flag not in ('0', '1'):
        return ctx.note(call.written())
    return _engine_event_handler(ctx, call, 'onfasttravel', {}, flag == '1', 0)


def set_on_stat(ctx, call):
    """JohnnyGuitar `SetOn[NPC]ActorValueChangeEventHandler <1|0> <handler> <flags> [<who>] <value code>`: F3NV.dll calls it
    with [who], code, old and new value. An unlisted value, or none, stays a note.
    See: docs/fork/nvse_script_language.md#actor-value-events
    """
    others = 'npc' in call.name
    who, code = call.source(3, '').strip() if others else 'Player', call.source(3 + others, '').strip()
    value = fallout4_actor_values().get(fnv_av_name(int(code)).lower()) if code.isdigit() else None
    takes = (('Actor', 'akWho'),) * others + (('Int', 'aiCode'), ('Float', 'afOld'), ('Float', 'afNew'))
    listener = _listener(ctx, 'npcstat' if others else 'stat', call.source(1, '').strip(), _on(ctx, call, 0), takes) \
        if value else None
    if listener is None:
        return ctx.note(call.written())
    form = 'None' if who.lower() in _ANYONE else _filter_form(ctx, who, call.extends, not _listens(ctx, who))
    prop = av_property(value[0])
    ctx.sc.property_refs[prop] = 'ActorValue'
    line = f'F3NV_Extender.ListenForStat({listener}, {prop}, {code}, {_int(ctx, call.arg(2, "0"))}, {form})'
    return f'If {form}\n  {line}\nEndIf' if others and form != 'None' else line


def set_on_quest_stage(ctx, call):
    """JIP `SetOnQuestStageEventHandler <handler> <1|0> <quest> <stage>`: listens to Quest.OnStageSet."""
    if not (_hosted(ctx) and len(call) >= 4 and call.source(1).strip() == '1'):
        return ctx.note(call.written())
    handled = _handler(ctx, call.source(0), _STAGE.forms)
    if handled is None:
        return ctx.note(call.written())
    quest_src = call.source(2).strip()
    held = ctx.sc.var_types.get(quest_src.lower())
    quest = call.arg(2) if held else safe_property_name(quest_src)
    if held == 'Form':
        quest = f'({quest} as Quest)'
    elif not held:
        ctx.sc.property_refs.setdefault(quest, 'Quest')
    _add_arm(ctx, _STAGE, f'akSender == {quest} && auiStageID == {call.arg(3)}', handled)
    return f'{host_prefix(ctx)}RegisterForRemoteEvent({quest}, "{_STAGE.name}")'


def remove_event_handler(ctx, call):
    """`RemoveEventHandler "<event>" <handler> [first::<form>] [second::<form>]`: ends what set_event_handler
    registered."""
    if (heard := _input_event(ctx, call)) and len(call) == 2:
        return _listen_for_input(ctx, call, heard[0], call.source(1), 'False', heard[1])
    ev_name = call.source(0, '').strip('"').lower()
    if ev_name == PRE_ACTIVATE:
        return _activation_handler(ctx, call, False)
    event, filters = EVENTS.get(ev_name), _filters(call)
    if _is_engine_event(ev_name) and (not _one_sender(ctx, event, filters) or _own_death(ctx, event)):
        return _engine_event_handler(ctx, call, ev_name, filters, False)
    if event is None:
        return _custom_event_handler(ctx, call, False)
    if not _hosted(ctx) or filters is None:
        return ctx.note(call.written())
    if not event.fixed_sender and not _one_sender(ctx, event, filters):
        return ctx.note(call.written())
    raw_sender = event.fixed_sender or _filter_form(ctx, filters[event.listened], call.extends)
    sender = f'{raw_sender} as Actor' if event.sender == 'Actor' and not event.fixed_sender else raw_sender
    return f'{host_prefix(ctx)}UnregisterForRemoteEvent({sender}, "{event.name}")'


def set_on_menu_event(ctx, call):
    """JIP `SetOnMenuOpen/CloseEventHandler <handler> <1|0> <menuID>`: Register/UnregisterForMenuOpenCloseEvent."""
    if not (_hosted(ctx) and len(call) >= 3):
        return ctx.note(call.written())
    menu_id = call.source(2).strip()
    fo4_menu = MENU_NAMES.get(menu_id)
    flag, prefix = call.source(1).strip(), host_prefix(ctx)
    if not fo4_menu or flag not in ('0', '1'):
        return ctx.note(call.written())
    if flag == '0':
        return f'{prefix}UnregisterForMenuOpenCloseEvent("{fo4_menu}")'
    handled = _handler(ctx, call.source(0), (menu_id,))
    if handled is None:
        return ctx.note(call.written())
    opening = 'abOpening' if call.name == 'setonmenuopeneventhandler' else '!abOpening'
    _add_raw_arm(ctx, _MENU_EVENT, f'{opening} && asMenuName == "{fo4_menu}"', handled)
    return f'{prefix}RegisterForMenuOpenCloseEvent("{fo4_menu}")'


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------

#: xNVSE's names for JIP LN's key and control events and its own gamepad button events, `:<code>` after them.
_INPUT_EVENT = re.compile(r'"(on(?:key|control|button)(?:down|up))(?::(\d*))?"', re.I)
#: The menu id of FNV's companion wheel, the one menu of its own Fallout 4 shows here (F3NV_CompanionWheel).
_WHEEL = '1075'
#: Where its buttons are in the menu's tiles, and their names by tile id (F3NV_CompanionWheel.SendClick sends these).
_WHEEL_PATH = 'companionwheelmenu/noglow_branch/cwm_mainrect/cwm_button_'
WHEEL_BUTTONS = ('aggressive_passive', 'use_stim', 'stay_follow', 'talk_to', 'back_up', 'near_far', 'open_inventory',
                  'ranged_melee')


def _on(ctx, call, n: int) -> str:
    """Argument `n`, 1 to start and 0 to stop, as a Papyrus Bool."""
    text = call.source(n, '').strip()
    return str(text != '0') if text.isdigit() else ctx._cast(call.arg(n), 'Bool')


def _int(ctx, text: str) -> str:
    """Papyrus `text` as an Int."""
    return text if re.fullmatch(r'-?\d+', text) or ctx.type_of(text) == 'Int' else ctx._cast(text, 'Int')


#: What an activation's handler is given: the activated, which it runs on, by whom, 1 while nothing stopped it.
_ACTIVATION = (('ObjectReference', 'akCaller'), ('ObjectReference', 'akBy'), ('Int', 'aiGoing'))


def _listener(ctx, event: str, hname: str, on: str, takes: tuple, stops: bool = False) -> 'str | None':
    """The arguments that name `event`'s handler to F3NV.dll: host, script, function, on. The function is made for it
    and takes `takes`, (type, name) each, an akCaller being who the handler runs on; a stop needs only its name. With
    `stops` it returns whether the handler's result is 0. None for neither a lambda nor a user function.
    See: docs/fork/nvse_script_language.md#input
    """
    own = f'{safe_property_name(ctx.sc.edid or "Script")}_' if hname.startswith(LAMBDA_PREFIX) else ''
    fn_name = f'TES4On_{event}_{own}{safe_property_name(hname)}'
    if on == 'False':
        known = own or (ctx.xref and hname.lower() in ctx.xref.edid_to_formid)
        return f'None, "", {papyrus_quoted(fn_name)}, False' if known else None
    names = [name for _kind, name in takes]
    caller = 'akCaller' if 'akCaller' in names else 'None'
    forms = tuple(name for name in names if name != caller)
    handled = _handler(ctx, hname, forms, caller) if _can_host(ctx) else None
    if handled is None:
        return None
    body, result = [f'  {handled}'], ()
    if stops:
        answers = _udf4.result_type(ctx, hname)
        body, result = [f'  Return {handled} == 0'] if answers else [*body, '  Return False'], ('Bool',)
    ctx.sc.hoisted_funcs[fn_name] = (_takes(takes), body, *result)
    script = papyrus_quoted(papyrus_script_name(ctx.sc.edid or 'Script'))
    return f'{_host_obj(ctx)}, {script}, {papyrus_quoted(fn_name)}, {on}'


def _listen_for_input(ctx, call, event: str, hname: str, on: str, code: str) -> str:
    """Input `event`'s handler `hname` on or off for key, control or button mask `code`."""
    listener = _listener(ctx, event, hname.strip(), on, (('Int', 'aiCode'),))
    if listener is None:
        return ctx.note(call.written())
    return f'F3NV_Extender.ListenForInput({papyrus_quoted(event)}, {listener}, {code})'


def set_on_key(ctx, call):
    """JIP `SetOn<Key|Control|Trigger><Down|Up>EventHandler <handler> <1|0> [code]`: a stop without one stops all."""
    if len(call) < 2:
        return ctx.note(call.written())
    event = call.name[len('set'):-len('eventhandler')]
    return _listen_for_input(ctx, call, event, call.source(0), _on(ctx, call, 1), _int(ctx, call.arg(2, '-1')))


def _input_event(ctx, call) -> 'tuple | None':
    """(event, code) of a `Set/RemoveEventHandler` call's `"OnKeyDown:28"`, or `"OnKeyDown:" + $iKey`."""
    node = call.args[0] if call.args else None
    joined = isinstance(node, N.BinOp) and node.op == '+'
    found = _INPUT_EVENT.fullmatch(getattr(node.left if joined else node, 'text', ''))
    if not found or joined and found[2] != '':
        return None
    code = _int(ctx, _expr.emit(ctx, node.right, call.extends)) if joined else found[2] or '-1'
    return found[1].lower(), code


def message_box(ctx, call):
    """JIP `MessageBoxExAlt <handler> "[^title^]<text>[|<button>...]" [values]`: the handler gets the button's number.
    See: docs/fork/nvse_script_language.md#message-box-buttons
    """
    listener = _listener(ctx, 'button', call.source(0).strip(), 'True', (('Int', 'aiButton'),)) if len(call) >= 2 else None
    if listener is None:
        return ctx.note(call.written())
    text = _nvse.shown_text(ctx, call.args[1:], call.extends)
    return f'F3NV_Extender.ButtonBox({text}, {listener.removesuffix(", True")})'


def main_loop(ctx, call):
    """JIP `[ref.]SetGameMainLoopCallback <handler> <1|0> [frames] [modes]`: F3NV.dll calls it on the reference.
    See: docs/fork/nvse_script_language.md#main-loop
    """
    if len(call) < 2:
        return ctx.note(call.written())
    listener = _listener(ctx, 'mainloop', call.source(0).strip(), _on(ctx, call, 1),
                         (('ObjectReference', 'akCaller'),))
    if listener is None:
        return ctx.note(call.written())
    own = 'Self' if call.extends in ('ObjectReference', 'Actor') and not _is_udf_host(ctx) else 'None'
    ref = ctx._resolve_objref_ref(call.ref, call.extends) if call.ref else own
    return (f'F3NV_Extender.SetMainLoop({listener}, {_int(ctx, call.arg(2, "1"))}, {_int(ctx, call.arg(3, "3"))}, '
            f'{ref})')


def _wheel_tiles(path: str) -> list:
    """Tile ids of the companion wheel's buttons a click handler's `path` covers: `<menu>#<id>`, or a path's start."""
    path = path.strip().strip('"').lower().replace('\\', '/')
    menu, _, tile = path.partition('#')
    if tile:
        return [int(tile)] if menu == 'companionwheelmenu' and tile.isdigit() and int(tile) < len(WHEEL_BUTTONS) else []
    return [i for i, name in enumerate(WHEEL_BUTTONS) if path and (_WHEEL_PATH + name).startswith(path)]


def set_on_menu_click(ctx, call):
    """JIP `SetOnMenuClickEventHandler <handler> <1|0> "<tile path or menu#id>"`: the companion wheel's buttons.
    See: docs/fork/nvse_script_language.md#menu-clicks
    """
    hname, on, tiles = call.source(0, '').strip(), call.source(1, '').strip(), _wheel_tiles(call.source(2, ''))
    if not (tiles and on in ('0', '1') and _can_host(ctx)):
        return ctx.note(call.written())
    fn_name = _custom_event_wrapper(ctx, 'menuclick', hname)
    if fn_name is None:
        return ctx.note(call.written())
    api = 'RegisterCustomEvent' if on == '1' else 'UnregisterCustomEvent'
    script = papyrus_quoted(papyrus_script_name(ctx.sc.edid or 'Script'))
    return '\n'.join(f'F3NV_Extender.{api}("MenuClick:{_WHEEL}:{tile}", {_host_obj(ctx)}, {script}, '
                     f'{papyrus_quoted(fn_name)})' for tile in tiles)


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

def _started(ctx, name: str, sent: list) -> str:
    """The lines starting lambda or delayed function `name` on its own thread, passing it `sent` [(type, value)].

    The game takes an argument of the declared type alone, so each goes through a local of that type.
    See: docs/fork/nvse_script_language.md#calls-by-name
    """
    if not sent:
        return f'{host_prefix(ctx)}CallFunctionNoWait("{name}", new Var[0])'
    ctx.sc.loop_locals += 1
    args, lines = f'TES4_Args{ctx.sc.loop_locals}', []
    for i, (kind, value) in enumerate(sent):
        if kind == ARRAY_TYPE:
            value = f'F3NV_Arrays.VarOf({value})'
        elif ctx.sc.var_types.get(value.lower()) != kind and value != 'akSpeakerRef':
            lines.append(f'{kind} {args}_{i} = {value}')
            value = f'{args}_{i}'
        lines.append(f'{args}[{i}] = {value}')
    return '\n'.join([f'Var[] {args} = new Var[{len(sent)}]', *lines,
                      f'{host_prefix(ctx)}CallFunctionNoWait("{name}", {args})'])


def _carried(kind: str) -> str:
    """The parameter type that carries a `kind`: Form for any reference or record."""
    return kind if kind in _SCALARS or kind == ARRAY_TYPE else 'Form'


def _taken(ctx, name: str) -> list:
    """The type `_carried` gives each parameter of lambda or user function `name`; [] when unknown."""
    block = _block(ctx, name)
    if block:
        return [_carried(ctx.sc.var_types.get(p.lower(), 'Form')) for p in split_param_names(block.filter)]
    return [_carried(kind) for kind in ctx.xref.user_functions.takes.get(name.lower(), ())] if ctx.xref else []


def _sent(ctx, call, start: int, kinds: list) -> list:
    """[(type, value)] of a call's arguments from `start` on, as the `kinds` the function takes, no more than those."""
    out = []
    for i, node in enumerate(call.args[start:]):
        kind = kinds[i] if i < len(kinds) else _carried(type_of_expr(node, ctx.type_of))
        out.append((kind, _nvse.typed_text(ctx, node, call.extends, kind)))
    return out[:len(kinds)] if kinds else out


def _filled(ctx, name: str, sent: list) -> list:
    """`sent` with an empty value for each parameter of lambda `name` it leaves out."""
    return sent + [(kind, _UDF_LOCAL_INIT.get(kind, 'None')) for kind in _taken(ctx, name)[len(sent):]]


def _used_again(ctx, name: str) -> bool:
    """Whether lambda `name`, kept in a variable, is named at more than one place."""
    bodies = [block.body for block in ctx._tree.blocks] + [ctx._tree.body]
    return sum(is_lambda(e) and e.text == name for body in bodies for e in N.walk_exprs_in(body)) > 1


def _names(body) -> set:
    """The lowercased names the expressions of statements `body` read or set."""
    return {e.name.lower() for e in N.walk_exprs_in(body) if isinstance(e, N.Ident)}


def _lambda_names(ctx, name: str) -> set:
    """The lowercased names lambda `name` and those written in it use, but for their own parameters."""
    block = _block(ctx, name)
    if block is None:
        return set()
    inner = set().union(*(_lambda_names(ctx, other) for other in lambdas_in(block)))
    return (_names(block.body) | inner) - {p.lower() for p in split_param_names(block.filter)}


def _holds(ctx, block, names: set) -> bool:
    """Whether one of the lambdas `names` is written in `block`, at any depth."""
    inner = lambdas_in(block)
    return bool(inner & names) or any(_holds(ctx, _block(ctx, name), names) for name in inner)


def _capture(ctx, extends: str, *lambdas: str) -> list:
    """[(type, name)] of the locals a function made of `lambdas` takes; [] on a script whose variables they share.

    A fragment is one function, as a user function is, so the lambdas hoisted from it do not see its locals: the
    reference a fragment runs on, and each variable named both in a lambda and in what it is written in.
    See: docs/fork/nvse_script_language.md#delayed-in-fragments
    """
    if not (ctx.sc.fragment or _udf4.is_global(ctx._tree, ctx)):
        return []
    outside = _names(ctx._tree.body).union(*(
        _names(b.body) | {p.lower() for p in split_param_names(b.filter)}
        for b in ctx._tree.blocks if _holds(ctx, b, set(lambdas))))
    shared = outside & set().union(*(_lambda_names(ctx, name) for name in lambdas))
    captured = [('ObjectReference', 'akSpeakerRef')] if ctx.sc.fragment and extends == 'TopicInfo' else []
    return captured + [(ctx.sc.var_types[v.name.lower()], safe_property_name(v.name))
                       for v in ctx._tree.variables if v.name.lower() in shared]


def _takes(captured: list) -> str:
    """A function's parameter list for `captured`."""
    return ', '.join(f'{kind} {name}' for kind, name in captured)


def _filters(call, keys: dict = FILTERS) -> 'dict | None':
    """{place of its key in `keys`: filter source or tuple of Ar_List form names}; None when unconvertible."""
    out = {}
    for i in range(2, len(call)):
        key, _, text = call.source(i).partition('::')
        slot = keys.get(key.strip('"').lower())
        if slot is None:
            return None
        stripped = text.strip()
        if re.fullmatch(r'\w+', stripped):
            out[slot] = stripped
        elif stripped.lower().startswith('(ar_list') and stripped.endswith(')'):
            items = tuple(re.findall(r'\w+', stripped[8:-1]))
            if not items:
                return None
            out[slot] = items
        else:
            return None
    return out


def _listens(ctx, name: str) -> bool:
    """Whether filter `name` is a reference: a placed one, the player or a script variable."""
    low = name.lower()
    if low in ('player', 'playerref') or low in ctx.sc.var_types:
        return True
    fid = ctx.xref.edid_to_formid.get(low, '') if ctx.xref else ''
    return bool(fid) and ctx.xref.record_type.get(fid) in PLACED


def _own_death(ctx, event) -> bool:
    """Whether the script's own death block is that remote event already."""
    return event is not None and event.name == 'OnDeath' and any(b.btype.lower() == 'ondeath' for b in ctx._tree.blocks)


def _filter_form(ctx, name: str, extends: str, allow_list: bool = False) -> str:
    """Filter `name` as Papyrus, a number as written; an inventory item/FormList stays typed FormList or Form."""
    if name.isdigit():
        return name
    if name.lower() in ('player', 'playerref'):
        return 'Game.GetPlayer()'
    if allow_list and name.lower() not in ctx.sc.var_types:
        prop = safe_property_name(name)
        ctx.sc.property_refs.setdefault(prop, 'FormList' if _is_form_list(ctx, name) else 'Form')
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


#: JohnnyGuitar's commands that listen for an actor value, the player's and anyone else's, and their longer names.
STAT_EVENTS = ('setonactorvaluechangeeventhandler', 'setjohnnyonactorvaluechangeeventhandler',
               'setonnpcactorvaluechangeeventhandler', 'setjohnnyonnpcactorvalueeventhandler')
#: What such a command's actor filter says for everyone: JohnnyGuitar takes no filter by the base record xMarker.
_ANYONE = ('', '0', 'xmarker')
#: Handler registration calls that require the hosting FO4 Quest to stay running.
_QUEST_EVENT_CALLS = frozenset({
    'seteventhandler', 'seteventhandleralt', 'setonnoteaddedeventhandler',
    'setonqueststageeventhandler', 'setonmenuopeneventhandler', 'setonmenucloseeventhandler',
    'setonuseaiditemeventhandler', 'setonhiteventhandler', 'setoncrippledlimbeventhandler',
    'setonfasttraveleventhandler', 'setjohnnyoncompletequesteventhandler',
    'setonkeydowneventhandler', 'setonkeyupeventhandler', 'setoncontroldowneventhandler',
    'setoncontrolupeventhandler', 'setontriggerdowneventhandler', 'setontriggerupeventhandler', 'setonmenuclickeventhandler', 'setgamemainloopcallback', 'sgmlc', *STAT_EVENTS,
})


def keeps_quest_alive(tree) -> bool:
    """True on Fallout 4 when `tree` hosts remote/menu events or MenuMode 4 that Stop() would unregister."""
    if not (is_fallout4() and tree):
        return False
    if any(b.btype.lower() == 'menumode' and (b.filter or '').strip() == '4' for b in tree.blocks):
        return True
    return any(call.name.lower() in _QUEST_EVENT_CALLS for call in _iter_calls(tree))


def form_lambda_params(tree) -> set:
    """Lowercased names of the lambda parameters an event gives a base record (_BASE_FORM_AT, OnNoteAdded, OnUseAid)."""
    if not (is_fallout4() and tree):
        return set()
    by_name = {b.name: b for b in tree.blocks if b.btype == LAMBDA_BLOCK}
    out = set()
    for call in _iter_calls(tree):
        low = call.name.lower()
        node, at = None, 0
        if low in ('setonnoteaddedeventhandler', 'setonuseaiditemeventhandler') and call.args:
            node = call.args[0]
        elif low in ('seteventhandler', 'seteventhandleralt') and len(call.args) >= 2:
            at = _BASE_FORM_AT.get(getattr(call.args[0], 'text', '').strip('"').lower())
            node = call.args[1] if at is not None else None
        target = (getattr(node, 'name', '') or getattr(node, 'text', '')) if node else ''
        lam = by_name.get(target)
        params = split_param_names(lam.filter) if lam else ()
        if node and at < len(params):
            out.add(params[at].lower())
    return out


#: Where a delayed call names the lambdas its arguments (from the fourth on) go to.
_DELAYED_AT = {'callafterseconds': (1,), 'callafter': (1,), 'callafterframes': (1,), 'callwhen': (0, 1)}


def given_records(tree, lookup) -> set:
    """Lowercased names of the lambda parameters a delayed call gives a record, no reference (`lookup`: type_of_expr's).
    See: docs/fork/nvse_script_language.md#delayed-calls
    """
    by_name, out = {b.name: b for b in tree.blocks if b.btype == LAMBDA_BLOCK}, set()
    for call in _iter_calls(tree):
        for at in _DELAYED_AT.get(call.name.lower(), ()):
            block = by_name.get(getattr(call.args[at], 'text', '')) if at < len(call.args) else None
            params = split_param_names(block.filter) if block else ()
            kinds = [type_of_expr(node, lookup) for node in call.args[3:]]
            out |= {p.lower() for p, kind in zip(params, kinds) if kind and not fits_reference(kind)}
    return out


def _handler(ctx, name: str, forms: tuple, caller: str = 'None') -> 'str | None':
    """The call of handler `name`, a lambda or a user function, on `caller` with the event's `forms`; None for neither.
    See: docs/fork/nvse_script_language.md#handler-this
    """
    if name.startswith(LAMBDA_PREFIX):
        if not _hoistable(ctx, name):
            return None
        ctx.sc.lambdas[name] = []
        kinds = _taken(ctx, name)
        given = [f'{form} as Int' if kind == 'Int' and form.startswith('af') else form for kind, form in zip(kinds, forms)]
        given += [_UDF_LOCAL_INIT.get(kind, 'None') for kind in kinds[len(given):]]
        if caller != 'None' and _names(_block(ctx, name).body) & _THIS:
            ctx.sc.captures[name] = [_CALLER]
            given.append(caller)
        return f'{name}({", ".join(given)})'
    fid = ctx.xref.edid_to_formid.get(name.lower(), '') if ctx.xref else ''
    if not fid:
        return None
    prop, args = papyrus_script_name(ctx.xref.formid_to_edid.get(fid, name)), (caller, *forms)
    ctx.sc.udf_calls.append((prop, args))
    return f'{prop}.TES4Call({", ".join(args)})'


# ---------------------------------------------------------------------------
# Hoisting
# ---------------------------------------------------------------------------

def _hosted(ctx) -> bool:
    """Whether the script converting can hold hoisted functions."""
    return is_fallout4() and ctx.sc.hoists


def _starts(ctx) -> bool:
    """Whether the script can hold a function it starts: `_hosted`, or a fragment."""
    return _hosted(ctx) or ctx.sc.fragment


def _block(ctx, name: str):
    """The lambda block `name` names on a script that can hold it; else None."""
    blocks = ctx._tree.blocks if name.startswith(LAMBDA_PREFIX) and _starts(ctx) else ()
    return next((b for b in blocks if b.btype == LAMBDA_BLOCK and b.name == name), None)


def _hoistable(ctx, name: str) -> bool:
    """Whether `name` is a lambda this script can hold."""
    return _block(ctx, name) is not None


def _only_value(block):
    """The expression a condition lambda is; None for more than one statement."""
    body = [s for s in block.body if not isinstance(s, (N.Comment, N.Blank))]
    if len(body) != 1:
        return None
    return body[0].expr if isinstance(body[0], N.ExprStmt) else getattr(body[0], 'value', None)


def hoisted(conv, extends: str) -> list:
    """The functions of the lambdas converted commands name, generated wrappers, and the remote events."""
    conv.sc.poll_return_prefix = ''
    out = functions(lambda_functions(conv, extends)) + functions(dict(sorted(conv.sc.hoisted_funcs.items())))
    for header, arms in sorted(conv.sc.remote_events.items()):
        out += ['', header, *_arm_lines(arms), 'EndEvent']
    return out


def _arm_lines(arms: list) -> list:
    """The Papyrus lines of an event's (test, call) `arms`."""
    return [line for test, call in arms for line in (
        [f'  If {test}', f'    {call}', '  EndIf'] if test else [f'  {call}'])]


def startup_block(conv, emit) -> list:
    """The start menu's block as TES4_MenuMode4, its lines from `emit()`, and TES4_JustLoaded with the load handlers it sets.

    The first is also the load event's first handler. The second runs them for the save that started this quest,
    whose load event came before the quest could listen for it.
    See: docs/fork/nvse_script_language.md#started-saves
    """
    before = list(conv.sc.remote_events.get(_LOAD.header(), ()))
    out = ['Function TES4_MenuMode4()', *emit(), 'EndFunction', '']
    arms = conv.sc.remote_events.setdefault(_LOAD.header(), [])
    late = [arm for arm in arms if arm not in before]
    if ('', 'TES4_MenuMode4()') not in arms:
        arms.insert(0, ('', 'TES4_MenuMode4()'))
    if late:
        key = papyrus_quoted(f'{conv.sc.edid or "Script"}:TES4_JustLoaded')
        out += [JUST_LOADED, f'  If F3NV_Extender.NewGame({key})', '    Return', '  EndIf', *_arm_lines(late),
                'EndFunction', '']
    return out


def lambda_functions(conv, extends: str) -> dict:
    """{name: (parameters, body, result type)} of the lambdas converted commands name, and of those they name in turn."""
    out = {}
    while conv.sc.lambdas.keys() - out.keys():
        for name in sorted(conv.sc.lambdas.keys() - out.keys()):
            out[name] = _function(conv, name, extends)
    return out


def functions(made: dict) -> list:
    """The Papyrus of `made`, {name: (parameters, body[, result type])}."""
    return [line for name, (params, body, *result) in made.items()
            for line in ('', f'{" ".join([*filter(None, result), "Function"])} {name}({params})', *body, 'EndFunction')]


#: Initial values for local variables declared inside a Global UDF's hoisted lambda.
_UDF_LOCAL_INIT = {'Float': '0.0', 'Int': '0', 'Bool': 'False', 'String': '""'}


def _lambda_locals(conv, param_names: set, body: list) -> list:
    """Local declarations for a Global UDF's or a fragment's variables that its hoisted lambda names."""
    if not (conv.sc.fragment or _udf4.is_global(conv._tree, conv)):
        return []
    joined = '\n'.join(body)
    out, seen = [], set(param_names)
    for var in (conv._tree.variables if conv._tree else ()):
        safe = safe_property_name(var.name)
        low = safe.lower()
        if low in seen or not re.search(rf'\b{re.escape(safe)}\b', joined, re.I):
            continue
        seen.add(low)
        ptype = conv.sc.var_types.get(low, 'Int')
        out.append(f'  {ptype} {safe} = {_UDF_LOCAL_INIT.get(ptype, "None")}')
    return out


def _function(conv, name: str, extends: str) -> tuple:
    """Lambda `name`'s function as (parameters, body, result type): the wait, its parameters into the script's variables
    (locals in a Global UDF), as late as that since another call sets the same ones, then its statements."""
    block = _block(conv, name)
    params = [safe_property_name(p) for p in split_param_names(block.filter)]
    types = [conv.sc.var_types.get(p.lower(), 'Form') for p in params]
    captured = conv.sc.captures.get(name, [])
    takes = _takes([(_carried(t), f'akArg{i}') for i, t in enumerate(types)] + captured)
    is_glob = _udf4.is_global(conv._tree, conv)
    sets = [f'  {t + " " if is_glob else ""}{p} = akArg{i}'
            + ('' if t == _carried(t) else f' as {t}')
            for i, (p, t) in enumerate(zip(params, types))]
    result = conv.sc.lambda_results.get(name, '')
    conv.sc.in_hoisted, conv.sc.hoisted_result, conv.sc.hoisted_caller = True, result, _CALLER in captured
    body = _returning(conv, block, result, extends) if result else _script.emit_body(conv, block.body, extends, 1)
    conv.sc.in_hoisted, conv.sc.hoisted_result, conv.sc.hoisted_caller = False, '', False
    known = {p.lower() for p in params} | {local.lower() for _t, local in captured}
    return takes, [*conv.sc.lambdas[name], *sets, *_lambda_locals(conv, known, body), *body], result


def set_result(conv, stmt, extends: str) -> str:
    """A hoisted lambda's `SetFunctionValue`; nothing where no caller reads a result."""
    if not conv.sc.hoisted_result:
        return ';SetFunctionValue: nothing reads this handler\'s result'
    value = _nvse.typed_text(conv, stmt.value, extends, conv.sc.hoisted_result) if stmt.value else '0'
    return f'{UDF_RESULT_VAR} = {value}'


def _returning(conv, block, result: str, extends: str) -> list:
    """The body of a lambda returning a `result`: what its SetFunctionValue sets, or the one expression it is."""
    if not any(isinstance(st, N.SetFunctionValue) for st in N.walk_stmts(block.body)):
        return [f'  Return {_nvse.typed_text(conv, _only_value(block), extends, result)}']
    return [f'  {result} {UDF_RESULT_VAR} = {_UDF_LOCAL_INIT.get(result, "None")}',
            *_script.emit_body(conv, block.body, extends, 1), f'  Return {UDF_RESULT_VAR}']
