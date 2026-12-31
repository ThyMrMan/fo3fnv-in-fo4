"""Assemble a whole `.psc` file from one parsed TES4 script.

`convert_standalone` was 991 lines and ~12 unnamed sequential phases sharing 34
mutable fields, with 136 `out.append` calls interleaved through them.  Nothing
said where one phase ended and the next began, so a change to the poll loop
could silently depend on state the block loop happened to leave behind.

Each phase is a named function here, and the ORDER is stated once in `build`.
A phase reads the `ScriptContext` and returns lines; it never reaches into a
later phase's state.
"""

import re
from dataclasses import replace

from script_convert.blocks import (BLOCK_MAP, WEAPON_FIRE, block_filter_guard, block_header,
                                   type_guard)
from script_convert.call_types import call_return_type
from script_convert.constants import (
    DIALOGUE_MENU_ID, FALLOUT4_MENU_ID_NAMES, FALLOUT4_UDF_HOST_PREFIX, LAST_ACTIVATOR_VAR, MENU_ID_NAMES,
    MESSAGE_BOX_MENU_ID, UDF_CALLER_PARAM, UDF_RESULT_VAR,
    POLL_BLOCKS, REF_SPECIFICITY, is_generated_script_type,
    safe_property_name, papyrus_script_name
)
from script_convert.constants_falloutnv import CARRIED_TYPES
from script_convert.command_rows import (
    COMMAND_ROWS, ACTOR_ONLY_FUNCTIONS, OBJREF_SHARED_FUNCTIONS
)
from script_convert import anim_action_falloutnv as _anim, anim_playing_falloutnv as _anim_playing, \
    atomic_adds as _adds, opening_hold as _opening, quest_var_mirrors as _quest_vars, symbols as _symbols, trace_points as _trace, \
    udf_fallout4 as _udf4
from script_convert import frame_counters as _frames, lambdas_fallout4 as _lambdas
from script_convert.load_set_refs import none_guards
from script_convert.poll_motion import relative_sets
from script_convert.poll_interval import MIN_INTERVAL, QUEST_DEFAULT, QUEST_DELAY_VAR, float_literal
from script_convert.target import (CONTROLS_PROPERTY, CONTROLS_SCRIPT, HIT_REGISTRATION, REMOTE_DEATH, arm_update,
                                   death_registration, event_opener, is_fallout4, is_hit_event, kept_alive,
                                   menu_close_guard,
                                   menu_registrations, on_talking_activator, race_menu_skipped, remote_death,
                                   run_update_now, sleep_registration,
                                   target_menu_name, variable_type)
from script_convert.emit import script as _script
from script_convert.command_rows_fallout4 import target_row
from script_convert.say_to_done import held_says
from script_convert.topic_lookup import topic_property
from script_convert.trigger_objects import guarded
from script_convert.source import nodes as N


# ---------------------------------------------------------------------------
# Assembly order
# ---------------------------------------------------------------------------

def build(conv, name: str, source: str, extends: str, editor_id: str) -> str:
    """Convert one standalone SCPT record to a full `.psc` file.

    The body converts first: resolving a name registers its property, so the property table is complete only
    once every statement has been emitted.
    """
    tree = _prepare(conv, name, source, extends, editor_id)
    extends = conv._script_extends

    conv.sc.hoists = is_fallout4()
    body = udf(conv, tree, extends)
    body += poll(conv, tree, extends)
    body += events(conv, tree, extends, skip_poll=True)
    body += sleep_listener(conv, tree, extends)
    body = defer_sleep_poll(body)
    body = late_last_activator(conv, body + menu_blocks(conv, tree, extends))
    body += trap_hit(conv, tree, extends)
    body += door_relock(conv, tree, extends)
    body = lifecycle(conv, tree, extends, body)
    body = block_activation(conv, tree, extends, body)
    body = held_says(_adds.own_reads(_trace.items(_trace.trigger(_trace.actor(fall_damage(conv, extends, body),
                                                                                 extends), extends))))
    body = guarded(body) + _lambdas.hoisted(conv, extends)
    body += helpers(conv)
    body += chargen_latch(conv)
    body += stage_latches(conv)
    body += quest_restart(conv, tree, extends, name) + _stage_mark(extends)

    out = list(header(conv, name, extends, editor_id))
    out += properties(conv, tree)
    out += body
    return '\n'.join(out)


# ---------------------------------------------------------------------------
# Loading: symbols and facts
# ---------------------------------------------------------------------------

def _host_types(conv, editor_id: str) -> set:
    """The record types the script `editor_id` rides on, as far as known."""
    xref = conv.xref
    fid = xref.edid_to_formid.get(editor_id.lower(), '') if xref else ''
    return (xref.attached_signatures(fid) if fid else set()) - {''}


def _hosted_off_actors(conv, editor_id: str) -> bool:
    """Whether a known host is no actor: `extends Actor` could never bind.
    See: docs/commentary/record_convert_dialogue.md#fallout-talking-activators
    """
    return bool(_host_types(conv, editor_id) - {'NPC_', 'CREA', 'ACHR', 'ACRE'})


def _prepare(conv, name: str, source: str, extends: str, editor_id: str):
    """Parse the script and load the context: symbols, then facts; a bare Actor-only call makes an Actor script."""
    conv.sc.edid = editor_id or name
    if extends == 'ObjectReference' and not _hosted_off_actors(conv, editor_id or name):
        extends = conv._infer_extends(source, extends)
    conv._script_extends = extends

    conv._parse_source(source)
    tree = conv._tree
    _load_symbols(conv, tree, editor_id)
    _load_facts(conv, tree)
    _promote_actor_locals(conv, tree)
    _promote_assigned_actors(conv, tree)
    _preresolve_owners(conv, tree)
    return tree


def _preresolve_owners(conv, tree) -> None:
    """Type every cross-script OWNER before any statement converts.

    `set target to DAHermaeusMora.target` is the FIRST line of its body, so
    the property that names the other script was not typed yet when the
    assignment asked what the member's type was -- the answer came back empty
    and the ObjectReference-into-Actor downcast was skipped.  Resolving the
    owners up front makes the answer independent of statement order.
    """
    for body in ([tree.preamble, tree.body]
                 + [b.body for b in tree.blocks] if tree else []):
        for expr in N.walk_exprs_in(body):
            owner = getattr(expr, 'owner', None)
            name = getattr(owner, 'name', '')
            if name and conv.xref and conv.xref.is_quest_ref(name):
                conv._convert_ref(name, conv._script_extends)


def _takes_actor(called: str) -> bool:
    """Whether `called` is a command on an actor in the target game.
    See: docs/fork/fo4_script_compile.md#actor-locals"""
    row = target_row(COMMAND_ROWS.get(called))
    actorish = called in ACTOR_ONLY_FUNCTIONS or (row is not None and row.subj in ('ACTOR', 'AV'))
    return actorish and called not in OBJREF_SHARED_FUNCTIONS


def _promote_actor_locals(conv, tree) -> None:
    """Retype a `ref` local the body calls an ACTOR-only method on, unless it also asks what kind of thing it is.

    TES4 is untyped, so `ref target` holds whatever the script puts in it; the
    Papyrus declaration has to commit. This runs before emission, as the
    assignment filling the variable is converted first and its downcast
    (`GetLinkedRef() as Actor`) depends on the answer. `target.GetDead` parses
    as a Member (owner), `target.SetActorValue x` as a Call (receiver).
    """
    sc = conv.sc
    bodies = [tree.preamble, tree.body] + [b.body for b in tree.blocks] if tree else []
    exprs = [expr for body in bodies for expr in N.walk_exprs_in(body)]
    sc.open_kinds = _symbols.kind_tested(exprs)
    for expr in exprs:
        owner = getattr(expr, 'receiver', None) or getattr(expr, 'owner', None)
        name = getattr(owner, 'name', '')
        if name and name.lower() not in sc.open_kinds and _takes_actor(expr.called or '') \
                and sc.var_types.get(name.lower()) == 'ObjectReference':
            sc.var_types[name.lower()] = sc.var_types[safe_property_name(name).lower()] = 'Actor'


def _load_symbols(conv, tree, editor_id: str) -> None:
    """Declared variables: their names, their types and their renames."""
    sc = conv.sc
    edid_low = (editor_id or '').lower()
    for var in (tree.variables if tree else ()):
        vname, vtype = var.name, var.vtype
        safe = safe_property_name(vname)
        # BOTH spellings: the body still writes the variable the TES4 way, and
        # a name that collides with a TES4 command (DiveRockScript's `short
        # message`) is only recognised as a variable -- rather than compiled as
        # that command -- if the ORIGINAL spelling is in this set.
        sc.local_vars.add(vname.lower())
        sc.local_vars.add(safe.lower())

        ptype = variable_type(vtype)
        # BOTH spellings: the graph keys on the AUTHORED name while the
        # declaration carries the Papyrus-safe one, and a renamed variable
        # (`ref faction` -> `myFaction`) matched neither table under one alone.
        keys = {(edid_low, safe.lower()), (edid_low, vname.lower())}
        if ptype == 'ObjectReference' and edid_low and conv.xref:
            if numeric := keys & conv.xref.ref_numbers.keys():
                ptype = conv.xref.ref_numbers[next(iter(numeric))]
            elif keys & conv.xref.ref_as_base_form:
                # ANOTHER script assigns a base record into this `ref`, which
                # the local pass cannot see -- it reads only this body.  Form
                # is the permissive handle both sides accept; a unanimous
                # narrower type still upgrades it in `_narrow_ref_types`.
                ptype = 'Form'
        sc.var_types[safe.lower()] = ptype
        sc.var_types[vname.lower()] = ptype
        # A DECLARED variable outranks anything the SCRO preload guessed for
        # the same name.  `_preload_scro_refs` runs first and types a name off
        # the record it binds, so DABoethiaCageOpenScript01's `Short
        # Salutation` -- which shares its name with the topic the script says
        # -- arrived here already typed `Topic`, and `Salutation = 1` then
        # compared a Topic against an Int.
        if safe in sc.property_refs and sc.property_refs[safe] != ptype:
            sc.property_refs[safe] = ptype

        # Compare CASE-SENSITIVELY: the `temp` -> `Temp` rename (which dodges
        # the compiler's ::temp* scratch-register namespace) differs only in
        # case, and a case-insensitive test skipped it -- leaving the
        # declaration renamed but every reference pointing at the old name.
        if safe != vname:
            sc.var_renames[vname.lower()] = safe

    _narrow_ref_types(conv, tree)


def _narrow_ref_types(conv, tree) -> None:
    """Retype each `ref` from what the body DOES with it.

    One `ref` type covers placed references, base records and integer flags, so
    the declaration says nothing: `ref weapon` set to `GetEquippedObject` is a
    Weapon. `symbols.resolve_ref_types` answers this from the tree BEFORE
    emission, so nothing downstream repairs it. A user function's argument set to
    a record stays a Form: the record is a fallback, and callers pass others.
    See: docs/fork/nvse_script_language.md#functions
    """
    sc = conv.sc
    refs = {low for low, t in sc.var_types.items()
            if t in ('ObjectReference', 'Form')}
    if not refs or tree is None:
        return
    stmts = [st for block in tree.blocks for st in N.walk_stmts(block.body)]
    narrowed = _symbols.resolve_ref_types(
        stmts, refs, conv.type_of, conv._base_record_type)
    for low in _lambdas.form_lambda_params(tree):
        if low in refs and low not in narrowed:
            narrowed[low] = 'Form'
    params = _udf_param_names(tree)
    for low, ptype in narrowed.items():
        if low in params and ptype != 'Int' and not _symbols.fits_reference(ptype):
            ptype = 'Form'
        _retype(sc, low, ptype)
    for low in _lambdas.given_records(tree, lambda name: conv.type_of(name) or conv._base_record_type(name)):
        if low in refs and low not in narrowed:
            _retype(sc, low, 'Form')


def _retype(sc, low: str, ptype: str) -> None:
    """Give variable `low` the type `ptype`, in both its spellings and in its property."""
    for spelling in (low, safe_property_name(low).lower()):
        sc.var_types[spelling] = ptype
    for prop in [name for name in sc.property_refs if name.lower() == safe_property_name(low).lower()]:
        sc.property_refs[prop] = ptype


def _load_facts(conv, tree) -> None:
    """Feature flags, derived from the TREE rather than from the source text.

    A regex over the source matched inside comments and string literals: the
    old `\\btimer\\b` scan fired on `; count down timer` while missing the real
    `convTimer`, so 122 scripts polled at the wrong interval.
    """
    sc = conv.sc
    bodies = [tree.preamble, tree.body] + [b.body for b in tree.blocks] \
        if tree else []
    exprs = [e for b in bodies for e in N.walk_exprs_in(b)]
    called = {e.called for e in exprs if e.called}
    # A DECLARATION counts too: `Float Timer` means the script has a timer
    # even before any statement reads it.
    declared = {v.name.lower() for v in tree.variables} if tree else set()
    names = called | declared
    btypes = {b.btype.lower() for b in tree.blocks} if tree else set()

    sc.suppressed_fall_damage = 'resetfalldamagetimer' in called
    _load_time_facts(sc, tree, called, btypes)
    sc.uses_timer = 'timer' in names
    sc.uses_say = bool(called & {'say', 'sayto', 'startconversation'})
    sc.uses_anim_playing = 'isanimplaying' in called
    sc.linked_vars = _anim_playing.linked_vars(bodies)
    sc.none_guards = none_guards(tree) if is_fallout4() else {}
    every_frame = conv._script_extends != 'Quest' or 0 < sc.quest_delay < MIN_INTERVAL
    sc.counts_frames = is_fallout4() and every_frame and _frames.mark(tree.blocks if tree else ())
    sc.uses_say_timer = any(
        isinstance(st, N.Assign)
        and any(e.called in ('say', 'sayto')
                for e in N.walk_expr(st.value) if e.called)
        for b in bodies for st in N.walk_stmts(b))
    # The hour-boundary guard: `GameHour >= 23.98`.
    sc.uses_hour_window = any(
        isinstance(e, N.BinOp) and e.op in ('>=', '<=')
        and e.left.called == 'gamehour'
        and isinstance(e.right, N.Literal) and '.' in e.right.text
        for e in exprs)

    blocks = tree.blocks if tree else []
    # A bare `begin MenuMode` merges into the GameMode poll, so it needs the
    # OnUpdate loop even when the script has no GameMode block of its own.
    sc.has_gamemode = any(
        b.btype.lower() == 'gamemode'
        or (b.btype.lower() == 'menumode' and not str(b.filter or '').strip()
            and not _reads_sleep_state(b.body))
        for b in blocks)
    sc.has_menumode = any(b.btype.lower() == 'menumode' for b in blocks)
    sc.has_scripteffectupdate = any(
        b.btype.lower() == 'scripteffectupdate' for b in blocks)


def _load_time_facts(sc, tree, called: set, btypes: set) -> None:
    """Does the poll measure real elapsed time, and does it move references?

    A poll that moves glides each step over the MEASURED gap between passes,
    so it measures one too.  The elapsed variable is typed so a TES4 `short`
    timer decremented by it gets its `as Int` cast.
    """
    polls = [b for b in (tree.blocks if tree else ())
             if b.btype.lower() in POLL_BLOCKS]
    sc.uses_getsecondspassed = 'getsecondspassed' in called or _frames.counts_down(polls, 'scripteffectelapsedseconds')
    polled = {e.called for b in polls for e in N.walk_exprs_in(b.body)}
    sc.moves_in_poll = not polled.isdisjoint(('setpos', 'setangle', 'rotate'))
    sc.snaps_in_poll = not polled.isdisjoint(('setposex', 'setangleex', 'placeatreticle'))
    sc.relative_sets = relative_sets(polls) if sc.moves_in_poll else {}
    sc.gsp_realtime = sc.moves_in_poll or bool(
        (called & {'getsecondspassed', 'scripteffectelapsedseconds'})
        and (btypes & {'gamemode', 'scripteffectupdate'}))
    if sc.gsp_realtime:
        sc.var_types['tes4_secondspassed'] = 'Float'
        sc.var_types['tes4_lasttick'] = 'Float'


def _reads_sleep_state(body) -> bool:
    """Does this block body test the player's sleep state?"""
    return any(e.called in ('getpcissleeping', 'ispcsleeping',
                            'isplayersleeping')
               for e in N.walk_exprs_in(body) if e.called)


# ---------------------------------------------------------------------------
# Declarations
# ---------------------------------------------------------------------------

def header(conv, name: str, extends: str, editor_id: str) -> list:
    """The ScriptName line and the conversion docstring.

    Value-typed TES4 script variables must be readable by the engine's
    condition system: GetVMScriptVariable/GetVMQuestVariable (629/630) look up
    the mangled `::<name>_var` backing variable, which exists in the .pex only
    when BOTH the script and the auto-property carry the Conditional flag.
    Without it every converted GetScriptVariable/GetQuestVariable condition
    silently fails ("Unable to find variable ::X_var on any VM scripts").
    """
    conditional = any(t in ('Int', 'Float', 'Bool')
                      for t in conv.sc.var_types.values())
    flag = ' Conditional' if conditional else ''
    return [f'ScriptName {papyrus_script_name(name)} extends {extends}{flag}',
            f'{{Converted from TES4: {editor_id or name}}}',
            '']


def _udf_param_names(tree) -> set:
    """Lowercased names an OBSE `begin Function{a, b}` takes as parameters."""
    params = set()
    for block in (tree.blocks if tree else ()):
        if block.btype.lower() == 'function':
            for name in _udf_params(block.filter):
                params.add(name.lower())
                params.add(safe_property_name(name).lower())
    return params


def variable_properties(conv, tree) -> list:
    """(property, Papyrus type) of every TES4 variable, as its script declares it.

    A UDF's parameters are not properties: the parameter would shadow the
    property while callers write neither.  Of the two type tables the MORE
    SPECIFIC wins -- `_resolve_self_ref` upgrades the property, the pre-pass
    the variable, and either can be the one that knows.
    """
    params = _udf_param_names(tree)
    out, seen = [], set()
    for var in (tree.variables if tree else ()):
        safe = safe_property_name(var.name)
        low = safe.lower()
        if low in seen or low in params:
            continue
        seen.add(low)
        out.append((safe, _specific(conv.sc.property_refs.get(safe),
                                    conv.sc.var_types.get(low, 'Int'))))
    return out


def properties(conv, tree) -> list:
    """The script's variables, then every external record the body named, as auto-properties.

    The external ones -- a quest, a faction, a sound -- are discovered WHILE
    the body converts rather than from the declarations; missing them left the
    emitted name undefined and failed the whole script to compile. On Fallout 4
    they are `Auto Const`: the game reads them from the plugin, so a fixed fill
    reaches a save that already ran the script.
    See: docs/fork/fo4_pipeline.md#const-properties
    """
    global_udf = _udf4.is_global(tree, conv)
    if global_udf and not (conv.sc.lambdas or conv.sc.remote_events or conv.sc.hoisted_funcs):
        return []
    kept = variable_properties(conv, tree)
    out = [] if global_udf else [_declare(name, ptype) for name, ptype in kept]
    seen = {name.lower() for name, _t in kept} | _udf_param_names(tree)
    if global_udf:
        seen.add((FALLOUT4_UDF_HOST_PREFIX + safe_property_name(conv.sc.edid or 'UDF')).lower())
    for prop, ptype in sorted(conv.sc.property_refs.items()):
        low = prop.lower()
        if low in seen or not prop.isidentifier():
            continue
        seen.add(low)
        out.append(_declare(prop, ptype, const=is_fallout4()))
    if out:
        out.append('')
    return out


def quest_restart(conv, tree, extends: str, name: str) -> list:
    """`TES4Start(quest)` and `TES4SetStage(quest, stage)`, keeping the quest's variables, which a start resets.

    Global, so the saved values live in the caller's frame. A stage set on a
    finished quest leaves it stopped; each stage re-checks the alias packages.
    See: docs/commentary/script_convert.md#stopquest-converts-stop-run-bit
    See: docs/commentary/script_convert.md#setstage-start-keeps-variables
    See: docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
    See: docs/reference/fallout_quests.md#started-again
    """
    if extends != 'Quest' or _udf4.is_global(tree, conv):
        return []
    kept = variable_properties(conv, tree)
    script = papyrus_script_name(name)
    out = _quest_delay(conv, script) if _delayed_quest(extends) else []
    kept += [(QUEST_DELAY_VAR, 'Float')] if out else []
    out += ['', f'Function TES4Start({script} akQuest) Global']
    out += [f'  {ptype} v{i} = akQuest.{prop}' for i, (prop, ptype) in enumerate(kept)]
    out += _trace.quest_start('asked') + ['  akQuest.Start()'] + _trace.quest_start('returned')
    out += [f'  akQuest.{prop} = v{i}' for i, (prop, _t) in enumerate(kept)]
    out += ['EndFunction', '',
            f'Bool Function TES4SetStage({script} akQuest, Int aiStage) Global',
            '  Bool TES4_Over',
            '  If !akQuest.IsRunning()',
            '    TES4_Over = TES4Polyfill.QuestOver(akQuest)',
            '    If TES4_Over && akQuest.GetStageDone(aiStage)',
            '      Return False',
            '    EndIf',
            '    TES4Start(akQuest)',
            '  EndIf',
            '  Bool TES4_StageSet = akQuest.SetStage(aiStage)',
            '  TES4Polyfill.StageSet(akQuest)' + _trace.stage_suffix(),
            '  If TES4_Over',
            '    akQuest.Stop()',
            '  EndIf',
            '  Return TES4_StageSet']
    return out + ['EndFunction']


#: How many of the quest's stage fragments are running, and since when (real seconds) (Fallout 4).
_IN_STAGE, _STAGE_SINCE = 'TES4_InStage', 'TES4_StageSince'


def _stage_mark(extends: str) -> list:
    """Fallout 4 quest scripts: the running-fragment count and the calls its fragments bracket their body with.
    See: docs/fork/fo4_pipeline.md#stage-hold
    """
    if extends != 'Quest' or not is_fallout4():
        return []
    return ['', f'Int {_IN_STAGE} = 0', f'Float {_STAGE_SINCE} = 0.0', '',
            'Function TES4StageBegan()', f'  If {_IN_STAGE} == 0',
            f'    {_STAGE_SINCE} = Utility.GetCurrentRealTime()', '  EndIf', f'  {_IN_STAGE} += 1', 'EndFunction', '',
            'Function TES4StageEnded()', f'  If {_IN_STAGE} > 0', f'    {_IN_STAGE} -= 1', '  EndIf', 'EndFunction']


def _quest_delay(conv, script: str) -> list:
    """The quest's poll delay property (its authored delay, or the source game's default) and `TES4SetDelay`, FNV's
    SetQuestDelay: the delay for good (QUEST_DEFAULT for 0 or less, else MIN_INTERVAL at least), re-armed now while
    the quest runs.
    See: docs/fork/performance.md#papyrus
    """
    return ['', f'Float Property {QUEST_DELAY_VAR} = {conv._get_update_interval()} Auto Hidden', '',
            f'Function TES4SetDelay({script} akQuest, Float afSecs) Global',
            '  If !akQuest',
            '    Return',
            '  EndIf',
            '  If afSecs <= 0.0',
            f'    afSecs = {float_literal(QUEST_DEFAULT)}',
            '  EndIf',
            f'  akQuest.{QUEST_DELAY_VAR} = Math.Max(afSecs, {MIN_INTERVAL})',
            '  If akQuest.IsRunning()',
            f'    akQuest.StartTimer(akQuest.{QUEST_DELAY_VAR})',
            '  EndIf',
            'EndFunction']


def _declare(name: str, ptype: str, const: bool = False) -> str:
    """One auto-property: value types Conditional, a Float at 0.0, a form `Auto Const` with `const`, a topic then
    a lookup (topic_lookup).
    See: docs/fork/fo4_pipeline.md#const-properties
    """
    if const and ptype == 'Topic':
        return topic_property(name)
    value = ptype in ('Int', 'Float', 'Bool', 'String')
    flag = ' Conditional' if ptype in ('Int', 'Float', 'Bool') else ' Const' if const and not value else ''
    init = ' = 0.0' if ptype == 'Float' else ''
    return f'{ptype} Property {name}{init} Auto{flag}'


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------

def udf(conv, tree, extends: str) -> list:
    """The `TES4Call` function an OBSE `begin Function{a, b}` script exposes.

    Converts the body once to infer each `ref` parameter's usage-driven type, records the
    final types before re-emitting casts, then wraps Global UDFs on Fallout 4.
    See: docs/fork/nvse_script_language.md#functions
    """
    block = next((b for b in (tree.blocks if tree else ())
                  if b.btype.lower() == 'function'), None)
    if block is None:
        return []
    params = _udf_params(block.filter)
    conv.sc.udf_params = {p.lower() for p in params}
    conv.sc.in_udf = True
    _script.emit_body(conv, block.body, extends, 1)
    types = [_param_type(conv, p) for p in params]
    for name, ptype in zip(params, types):
        for spelling in (name.lower(), safe_property_name(name).lower()):
            conv.sc.var_types[spelling] = ptype
    lines = [_SELF_RE.sub(UDF_CALLER_PARAM, line)
             for line in _script.emit_body(conv, block.body, extends, 1)]
    conv.sc.in_udf = False
    sig = ', '.join([f'ObjectReference {UDF_CALLER_PARAM}']
                    + ['%s %s' % (ptype, safe_property_name(name))
                       for name, ptype in zip(params, types)])
    conv.sc.udf_signature = ['ObjectReference'] + types
    if conv.sc.udf_returns:
        asked = conv.xref and (conv.sc.edid or '').lower() in conv.xref.user_functions.asked
        lines = _returning_udf(conv.sc.udf_return_type, sig, lines, '1' if asked else '0')
    else:
        lines = ['Function TES4Call(%s)' % sig] + lines + ['EndFunction', '']
    return _udf4.function(conv, variable_properties(conv, tree), lines) if _udf4.is_global(tree, conv) else lines


#: `Self` as a whole word, which in a user function's body is its calling reference.
_SELF_RE = re.compile(r'\bSelf\b')


def _returning_udf(rtype: str, sig: str, lines: list, unset: str = '0') -> list:
    """`TES4Call` returning the `SetFunctionValue` result, at its end and every `return`; Int when no value set
    the type, and a bare 0 set as the result reads None when the function returns a form. `unset` is an Int's until
    one is set: 1 for a handler that may stop an activation, which goes on without an answer.

    See: docs/commentary/script_convert.md#set-function-value
    """
    rtype = rtype or 'Int'
    init = {'Int': unset, 'Float': '0.0', 'String': '""', 'Bool': 'False'}.get(rtype, 'None')
    if init == 'None':
        lines = [re.sub(rf'^(\s*{UDF_RESULT_VAR} = )0$', r'\1None', line) for line in lines]
    tail = [] if lines and lines[-1].strip().startswith('Return') \
        else [f'  Return {UDF_RESULT_VAR}']
    return ([f'{rtype} Function TES4Call({sig})', f'  {rtype} {UDF_RESULT_VAR} = {init}']
            + lines + tail + ['EndFunction', ''])


def _param_type(conv, name: str) -> str:
    """The Papyrus type for one UDF parameter.

    Only a `ref` is ambiguous enough for usage to override the declaration --
    Int and Float came from an explicit TES4 type and mean what they say.  A
    `ref` with no usage evidence becomes `Form`, the permissive handle, so a
    caller passing any record still compiles.  `Form` counts as ambiguous too:
    it is what the cross-script `ref_as_base_form` pre-declaration leaves
    behind, and returning it unchanged typed `mwGetFactionWitnessesFunc`'s
    parameter Form while the body passed it to IsInFaction.
    """
    safe = safe_property_name(name)
    declared = conv.sc.var_types.get(name.lower(), 'Int')
    if declared not in ('ObjectReference', 'Form'):
        return declared
    return (conv.sc.var_types.get(safe.lower())
            if conv.sc.var_types.get(safe.lower()) not in
            (None, 'ObjectReference', 'Form')
            else conv.sc.property_refs.get(safe)
            or conv.sc.property_refs.get(safe.lower()) or 'Form')


def _udf_params(block_filter: str) -> list:
    """Parameter names from an OBSE `begin Function{a, b}` header.

    OBSE accepts either separator and Nehrim uses both -- `Function{ ItemType,
    ItemAmount }` and `Function{ refRuneSpell levelRequired}`.  Splitting on
    the comma alone read the second as ONE parameter, so the emitted signature
    took 1 argument where every caller passed 2 (170 arity failures).
    """
    text = (block_filter or '').strip().strip('{}').replace(',', ' ')
    return text.split()


def events(conv, tree, extends: str, skip_poll: bool = False) -> list:
    """One Papyrus event per TES4 block, duplicates merged.

    Papyrus forbids two events of the same name, but TES4 allows several blocks
    of one type guarded on different parameters (two OnContainerChanged blocks
    with different filters), so same-typed blocks merge into one event whose
    body is the guarded arms in source order.
    """
    merged, order = {}, []
    for block in (tree.blocks if tree else ()):
        header = block_header(block)
        if header is None or (skip_poll and header[0] == 'Event OnUpdate()'):
            continue
        if block.btype.lower() == 'menumode':
            # Every MenuMode fate is handled elsewhere: the poll absorbs the
            # bare bookkeeping bodies, `sleep_listener` takes the sleep idiom,
            # and a menu-ID block has no convertible trigger at all.
            continue
        # The EVENT is context for the body: TES4's GetActionRef is legal in
        # every block, but Papyrus scopes each event's parameters, so the
        # subject a bare `GetActionRef` means depends on which event we are
        # inside (see `_get_action_ref_param`).
        conv._current_event = header[0]
        consumes = (block.btype.lower() == 'onactivate'
                    and _consumes_activation(conv, tree))
        stmts = block.body
        if block.btype.lower() == 'onactivate' and not consumes:
            stmts = [st for st in stmts if not is_self_activate(st)]
        body = _script.emit_body(conv, stmts, extends, 1)
        conv._current_event = ''
        if not body and not consumes:
            continue
        body = _guarded(conv, block, body)
        if consumes:
            body = door_preamble(conv, extends) + body
        if block.btype.lower() == 'onactivate':
            body = gate_capture(tree, extends) + body
        if header not in merged:
            merged[header] = []
            order.append(header)
        merged[header] += body

    out = (_carried_read(conv, tree, extends, merged, order)
           + _record_last_activator(conv, merged, order)
           + _track_holder(conv, tree, merged, order)
           + _trigger_repeat(merged, order)
           + _listen_for_fire(tree, merged, order) + _anim.listen(conv, tree, merged, order))
    for header in order:
        opener, closer = header
        if opener == BLOCK_MAP['ontrigger'][0]:
            out += _one_trigger_at_a_time(*(_TRIGGER_FUNCTION if is_fallout4() else header), merged[header])
        else:
            out += ([_opener(opener, extends)] + _rearm_hit(opener)
                    + kept_alive(opener, _effect_people(opener, merged[header])) + [closer, ''])
        # TES4's `begin OnTrigger` runs EVERY FRAME an object is inside the
        # volume.  Skyrim splits that: OnTriggerEnter is the entry frame and
        # OnTrigger the repeat, so a converted OnTrigger body alone never runs
        # on entry.  Emitting BOTH keeps each event's meaning, and the entry
        # event just calls the repeat one so the body exists once.  Skipped
        # when the script authors its own OnTriggerEnter -- Papyrus allows one
        # definition per event and the author's body is authoritative.
        if (opener == BLOCK_MAP['ontrigger'][0]
                and BLOCK_MAP['ontriggerenter'] not in merged):
            out += ['Event OnTriggerEnter(ObjectReference akActionRef)',
                    '  ; Entry frame: Skyrim sends OnTriggerEnter, not '
                    'OnTrigger (vanilla Tripwire/PressurePlate do the same).  '
                    'Repeat ticks still arrive on OnTrigger.',
                    '  OnTrigger(akActionRef)',
                    'EndEvent',
                    '']
    return out


#: Fallout 4 has no repeating OnTrigger: the per-frame body becomes this function.
_TRIGGER_FUNCTION = ('Function TES4_OnTrigger(ObjectReference akActionRef)', 'EndFunction')
#: The references inside the trigger, and whether the repeat loop runs, for Fallout 4's repeat loop.
_TRIGGER_INSIDE, _TRIGGER_LOOPING = 'TES4_TriggerInside', 'TES4_TriggerLooping'


def _trigger_repeat(merged: dict, order: list) -> list:
    """Fallout 4: one loop per trigger runs TES4_OnTrigger for every reference inside each pass; OnTriggerLeave
    takes a reference out, and the loop ends once none is left.

    TES4's OnTrigger ran every frame something was inside; Fallout 4 only
    sends enter and leave. The lines join any authored enter and leave blocks.
    See: docs/fork/fo4_spikes.md#spike-3-trigger
    """
    if not is_fallout4() or BLOCK_MAP['ontrigger'] not in merged:
        return []
    for block in ('ontriggerenter', 'ontriggerleave'):
        if BLOCK_MAP[block] not in merged:
            merged[BLOCK_MAP[block]] = []
            order.append(BLOCK_MAP[block])
    inside = _TRIGGER_INSIDE
    merged[BLOCK_MAP['ontriggerenter']] += [
        f'  If !{inside}', f'    {inside} = new ObjectReference[0]', '  EndIf',
        f'  If {inside}.Find(akActionRef) < 0', f'    {inside}.Add(akActionRef)', '  EndIf',
        f'  If {_TRIGGER_LOOPING}', '    Return', '  EndIf', f'  {_TRIGGER_LOOPING} = True',
        f'  While {inside}.Length > 0 && Is3DLoaded()', f'    Int TES4_At = {inside}.Length', '    While TES4_At > 0',
        '      TES4_At -= 1', f'      If TES4_At < {inside}.Length', f'        TES4_OnTrigger({inside}[TES4_At])',
        '      EndIf',
        '    EndWhile', f'    Utility.Wait({MIN_INTERVAL})', '  EndWhile', f'  {_TRIGGER_LOOPING} = False']
    merged[BLOCK_MAP['ontriggerleave']] += [
        f'  If {inside} && {inside}.Find(akActionRef) >= 0',
        f'    {inside}.Remove({inside}.Find(akActionRef))', '  EndIf']
    return [f'ObjectReference[] {inside}', f'Bool {_TRIGGER_LOOPING} = False', '']


def _effect_people(opener: str, body: list) -> list:
    """`body` of event `opener`; an effect's start and finish name its target and caster by their own parameters, as
    an instant or finished effect is already unbound.
    See: docs/commentary/script_convert.md#effect-finish-target
    """
    if opener not in (BLOCK_MAP['scripteffectstart'][0], BLOCK_MAP['scripteffectfinish'][0]):
        return body
    return [line.replace('GetTargetActor()', 'akTarget').replace('GetCasterActor()', 'akCaster') for line in body]


def _opener(opener: str, extends: str) -> str:
    """The target's opener; a reference script's OnDeath is remote."""
    text = event_opener(opener)
    return text.replace(BLOCK_MAP['ondeath'][0], REMOTE_DEATH, 1) if remote_death(extends) else text


def _rearm_hit(opener: str) -> list:
    """Fallout 4's OnHit re-registers first: each RegisterForHitEvent delivers one hit."""
    return [f'  {HIT_REGISTRATION}'] if is_fallout4() and is_hit_event(opener) else []


def _one_trigger_at_a_time(opener: str, closer: str, body: list) -> list:
    """OnTrigger that skips an event while the previous one still runs.

    TES4 finished each frame's OnTrigger before the next began.  Papyrus runs
    every event on its own thread, and a thread waiting on a game call lets
    the next one in, so a one-time block that sets its flag at the end ran
    once per overlapping event.  The body is a function so a TES4 `return`
    inside it still clears the busy flag.

    See: docs/commentary/script_convert.md#one-trigger-at-a-time
    """
    return (['Bool TES4_TriggerBusy = False', '', opener,
             '  If TES4_TriggerBusy', '    Return', '  EndIf',
             '  TES4_TriggerBusy = True', '  TES4_OnTriggerBody(akActionRef)',
             '  TES4_TriggerBusy = False', closer, '',
             'Function TES4_OnTriggerBody(ObjectReference akActionRef)']
            + body + ['EndFunction', ''])


def _record_last_activator(conv, merged: dict, order: list) -> list:
    """Declare the last-activator variable and record it first thing in OnActivate.

    Only when another event read it (`sc.uses_last_activator`).
    See: docs/commentary/script_convert.md#last-activator
    """
    if not conv.sc.uses_last_activator:
        return []
    header = BLOCK_MAP['onactivate']
    if header not in merged:
        merged[header] = []
        order.append(header)
    merged[header][:0] = [f'  {LAST_ACTIVATOR_VAR} = akActionRef']
    conv.sc.records_last_activator = True
    return [f'ObjectReference {LAST_ACTIVATOR_VAR}', '']


def late_last_activator(conv, body: list) -> list:
    """`body` recording the last activator first in OnActivate when a block emitted after events() read it (a
    message box's MenuMode 1001, TES4_MessageBoxClosed); else `body`.
    See: docs/commentary/script_convert.md#last-activator
    """
    opener = BLOCK_MAP['onactivate'][0]
    if not conv.sc.uses_last_activator or conv.sc.records_last_activator or opener not in body:
        return body
    conv.sc.records_last_activator = True
    at = body.index(opener) + 1
    return [f'ObjectReference {LAST_ACTIVATOR_VAR}', ''] + body[:at] + [f'  {LAST_ACTIVATOR_VAR} = akActionRef'] + body[at:]


#: Container holding a carried object, None while it lies in the world.
_HOLDER_VAR = 'TES4_Holder'

#: Skyrim's "this book was opened" event, wherever the book is.
_ON_READ = ('Event OnRead()', 'EndEvent')

#: Set by OnActivate, consumed by the OnRead that activation's own book-open raises.
_READ_BY_ACTIVATE_VAR = 'TES4_ReadByActivate'

#: Events that reach a carried object, each with the lines recording its holder.
_HOLDER_EVENTS = (
    (BLOCK_MAP['onadd'], (f'  {_HOLDER_VAR} = akNewContainer',)),
    (BLOCK_MAP['onequip'], (f'  {_HOLDER_VAR} = akActor',)),
)


def is_self_activate(stmt) -> bool:
    """Is this statement a bare `Activate` -- the object activating itself?"""
    return (isinstance(stmt, N.ExprStmt) and stmt.expr.called == 'activate'
            and stmt.expr.receiver is None)


def _without_self_activate(stmts: list) -> list:
    """`stmts` with every bare `Activate` removed, nested bodies included."""
    out = []
    for st in stmts:
        if is_self_activate(st):
            continue
        if isinstance(st, N.If):
            st = replace(st, body=_without_self_activate(st.body),
                         elifs=[(c, _without_self_activate(b), ln)
                                for c, b, ln in st.elifs],
                         orelse=_without_self_activate(st.orelse))
        elif isinstance(st, N.While):
            st = replace(st, body=_without_self_activate(st.body))
        out.append(st)
    return out


def _carried_read(conv, tree, extends: str, merged: dict, order: list) -> list:
    """Run a book's reading OnActivate from OnRead when no world activation opened it.

    A book OnActivate with a bare `Activate` means "the player read this" but
    misses an inventory read or perk take; OnRead sees every read.  A flag
    skips the read OnActivate's own book-open raises.  The opening `Activate`
    is dropped; a polling script then waits out the menu and runs one poll
    pass, as TES4 GameMode ran on the first frame after it.
    """
    blocks = [b for b in (tree.blocks if tree else ())
              if b.btype.lower() == 'onactivate'
              and any(is_self_activate(st) for st in N.walk_stmts(b.body))]
    if not conv.sc.on_book or not blocks:
        return []
    body = []
    conv._current_event = _ON_READ[0]
    for block in blocks:
        body += _guarded(conv, block, _script.emit_body(
            conv, _without_self_activate(block.body), extends, 1))
    conv._current_event = ''
    merged[BLOCK_MAP['onactivate']][:0] = [
        f'  {_READ_BY_ACTIVATE_VAR} = akActionRef == Game.GetPlayer()']
    held, after = [], []
    if _carried(conv):
        held = [f'    {_HOLDER_VAR} = Game.GetPlayer()']
        after = ['    Utility.Wait(0.001)', f'    {run_update_now()}']
    merged[_ON_READ] = ([f'  If {_READ_BY_ACTIVATE_VAR}',
                         f'    {_READ_BY_ACTIVATE_VAR} = False', '  Else']
                        + held
                        + ['    ObjectReference akActionRef = Game.GetPlayer()']
                        + [f'  {line}' for line in body] + after + ['  EndIf'])
    order.append(_ON_READ)
    return [f'Bool {_READ_BY_ACTIVATE_VAR}', '']


def _track_holder(conv, tree, merged: dict, order: list) -> list:
    """Declare the holder variable; every `_HOLDER_EVENTS` event records it and re-arms the poll.

    TES4 ran a carried item's GameMode block from the holder's inventory, so a
    body that finishes only after pickup (read, then take) still runs, and a
    poll that died while carried restarts on the next equip (a read: see
    `_carried_read`).  A bare MenuMode block then runs in-event while the menu
    stays open (`_menu_pass_loop`).

    See: docs/commentary/script_convert.md#carried-items-and-read-books
    """
    if not _carried(conv):
        return []
    arm = _arm(conv, conv._get_update_interval(), True)
    passes = [f'  {_MENU_PASSES}()'] if _menu_passes(conv, tree) else []
    for header, holder in _HOLDER_EVENTS:
        if header not in merged:
            merged[header] = []
            order.append(header)
        merged[header][:0] = list(holder) + arm
        merged[header] += passes
    return [f'ObjectReference {_HOLDER_VAR}', '']


def _listen_for_fire(tree, merged: dict, order: list) -> list:
    """Fallout 4 OnFire: register for the wielder's weaponFire on equip, drop it on unequip; no declarations.

    See: docs/fork/fo4_timing_audit.md#fixes
    """
    if not is_fallout4() or not any(b.btype.lower() == 'onfire' for b in (tree.blocks if tree else ())):
        return []
    for header, call in ((BLOCK_MAP['onequip'], 'RegisterForAnimationEvent'),
                         (BLOCK_MAP['onunequip'], 'UnregisterForAnimationEvent')):
        if header not in merged:
            merged[header] = []
            order.append(header)
        merged[header][:0] = [f'  {call}(akActor, "{WEAPON_FIRE}")']
    return []


def helpers(conv) -> list:
    """The synthesised helpers this script's own conversions asked for."""
    return (conv.get_cell_family_helpers() + conv._emit_button_helpers()
            + notify_helper(conv)
            + _adds.adders(conv, _quest_vars.GLOBALS))


#: Seconds a Skyrim notification stays up: hudmenu.swf's MessageText clip is 80 frames at 24 fps.
NOTIFICATION_SECONDS = 80 / 24


def notify_helper(conv) -> list:
    """TES4_Notify: a `Message` re-sent while its text is still on screen is dropped.

    TES4 `Message` rewrites the one HUD line; Skyrim queues every notification.

    See: docs/commentary/script_convert.md#message-rewrites-one-line
    """
    if not conv.sc.uses_notify:
        return []
    return [
        '',
        'String TES4_NoteText',
        'Float TES4_NoteAt',
        '',
        'Function TES4_Notify(String asText)',
        '  Float TES4_since = Utility.GetCurrentRealTime() - TES4_NoteAt',
        f'  If asText != TES4_NoteText || TES4_since >= {NOTIFICATION_SECONDS:.2f} || TES4_since < 0.0',
        '    TES4_NoteText = asText',
        '    TES4_NoteAt = Utility.GetCurrentRealTime()',
        '    Debug.Notification(asText)',
        '  EndIf',
        'EndFunction',
    ]


#: The insurance arm's interval.  Long ON PURPOSE -- see `poll`.
_INSURANCE_SECS = '5.0'


def poll(conv, tree, extends: str) -> list:
    """The OnUpdate loop that replaces TES4's per-frame `begin GameMode`.

    Emitted whenever the script declares a poll block, empty or not: 19 scripts
    have an empty `begin ScriptEffectUpdate` that keeps the effect alive. Armed
    twice: a long insurance arm at the top (a runtime error aborts the event)
    and the real interval at the bottom.
    See: docs/commentary/script_convert.md#poll-arms
    """
    sc = conv.sc
    if not (sc.has_gamemode or sc.has_scripteffectupdate):
        return []

    interval = conv._get_update_interval()
    conv._current_event = 'Event OnUpdate()'
    load_gated = extends in ('ObjectReference', 'Actor')

    out = []
    if sc.gsp_realtime:
        # Backing state for TES4_SecondsPassed: plain script variables, not
        # properties -- nothing outside this script reads them and they must
        # not appear in the VMAD.
        out += [f'Float TES4_SecondsPassed = {interval}',
                'Float TES4_LastTick = 0.0', '']
    out += _pass_mark() + _trace.pass_state(extends)
    out += [f'Float {_frames.NEXT_PASS} = {interval}', ''] if sc.counts_frames else []
    out.append(event_opener('Event OnUpdate()'))
    rearm = interval
    if _delayed_quest(extends):
        out += (['  If (!IsRunning())'] + _trace.pass_line(extends, 'held: stopped', '    ')
                + ['    Return', '  EndIf'])
        rearm = QUEST_DELAY_VAR

    out += _arm(conv, _INSURANCE_SECS, load_gated) + _pass_guard(extends)
    if sc.counts_frames:
        out.append(f'  {_frames.NEXT_PASS} = {rearm}')
        rearm = _frames.NEXT_PASS

    passes = _menu_passes(conv, tree)
    sc.poll_return_prefix = _return_arm(conv, rearm, load_gated, passes)
    body = _poll_body(conv, tree, extends, rearm, load_gated)
    sc.poll_return_prefix = ''
    sc.glide_secs = ''
    arm = _pass_clear('  ') + _arm(conv, rearm, load_gated)
    if not passes:
        return out + body + arm + ['EndEvent', '']
    return (out + [f'  {_POLL_PASS}()'] + arm + ['EndEvent', '', f'Function {_POLL_PASS}()']
            + body + ['EndFunction', ''] + _menu_pass_loop(interval))


#: When the running poll pass began (real seconds), 0.0 when none runs (Fallout 4).
_PASS_STARTED = 'TES4_PassStarted'
#: Seconds a pass that never finished (aborted by an error) holds off the next.
_PASS_HOLD = '60.0'


def _pass_mark() -> list:
    """Fallout 4: the variable holding when the running pass began."""
    return [f'Float {_PASS_STARTED} = 0.0', ''] if is_fallout4() else []


def _pass_guard(extends: str) -> list:
    """Fallout 4: a pass that starts while the last still runs (the insurance arm fired) does nothing; one held
    over _PASS_HOLD is taken as aborted.
    See: docs/fork/performance.md#poll-overlap
    """
    if not is_fallout4():
        return []
    return (['  Float TES4_PassNow = Utility.GetCurrentRealTime()']
            + _held(f'{_PASS_STARTED} > 0.0', _PASS_STARTED, 'held: overlap', extends)
            + _stage_held(extends) + [f'  {_PASS_STARTED} = TES4_PassNow'])


def _held(test: str, since: str, state: str, extends: str) -> list:
    """A pass returning, traced `state`, while `test` holds under _PASS_HOLD."""
    return ([f'  If {test} && TES4_PassNow >= {since} && TES4_PassNow - {since} < {_PASS_HOLD}']
            + _trace.pass_line(extends, state, '    ') + ['    Return', '  EndIf'])


def _stage_held(extends: str) -> list:
    """A quest's pass held while one of its stage fragments runs.
    See: docs/fork/fo4_pipeline.md#stage-hold
    """
    return _held(f'{_IN_STAGE} > 0', _STAGE_SINCE, 'held: stage', extends) if extends == 'Quest' else []


def _pass_clear(indent: str) -> list:
    """Fallout 4: the line ending a pass, at `indent`."""
    return [f'{indent}{_PASS_STARTED} = 0.0'] if is_fallout4() else []


def _return_arm(conv, interval: str, load_gated: bool, passes: bool) -> str:
    """A poll `return`'s re-arm; none when the pass is a function (OnUpdate re-arms)."""
    if passes:
        return ''
    return '\n'.join(_pass_clear('') + _arm(conv, interval, load_gated, indent='')) + '\n'


def _poll_body(conv, tree, extends: str, interval: str, load_gated: bool) -> list:
    """One poll pass: the quest and dialogue gates, the prologues, every polled block, then the stage latches;
    `interval` is the pass's re-arm (a literal, or a Fallout 4 quest's live TES4_Delay)."""
    sc = conv.sc
    out = []
    if extends == 'Quest' and not _delayed_quest(extends):
        # Not running: skip the body, but the poll keeps ticking so the loop
        # resumes once the quest is started.
        out += ['  If (!IsRunning())', '    Return', '  EndIf']

    out += _opening.lines(conv, extends)
    out += _menu_hold(conv, tree, extends)
    out += _dialogue_gate(conv, tree, extends, load_gated)
    out += _trace.pass_line(extends, 'ran', '  ')
    out += _elapsed_prologue(conv, interval)
    out += _glide_prologue(sc)

    split = is_fallout4() and not _menu_hold(conv, tree, extends)
    for block in (tree.blocks if tree else ()):
        btype = block.btype.lower()
        if btype in POLL_BLOCKS or (btype == 'menumode'
                                     and _menumode_kind(block) == 'poll'):
            out += _menu_gated(conv, block, extends, split)

    # Stage-arrival latches: record the stage each guarded quest is on NOW, so
    # the next pass can tell "we have already seen this stage" from "it just
    # arrived".  Emitted at the very END so every guard above compared against
    # the PREVIOUS pass's value.
    for _, var in sorted(sc.stage_latches.items()):
        quest = var[len('TES4_LastStage_'):]
        out.append(f'  {var} = {quest}.GetStage()')
    return out


def _menu_gated(conv, block, extends: str, split: bool) -> list:
    """A polled block's body; with `split`, MenuMode runs on FO3/FNV's menu frames (MenuFrame), the rest outside
    menus and dialogue.

    See: docs/commentary/script_convert.md#bare-menumode-on-fallout-4
    """
    if not split:
        return _script.emit_body(conv, block.body, extends, 1)
    menu = block.btype.lower() == 'menumode'
    test = 'TES4Polyfill.MenuFrame()' if menu else 'TES4Polyfill.Busy() == 0'
    return [f'  If {test}'] + _script.emit_body(conv, block.body, extends, 2) + ['  EndIf']


def _menu_hold(conv, tree, extends: str) -> list:
    """Fallout 4: a pass while a pausing menu is open re-arms and does nothing, as FO3/FNV's GameMode.

    A script whose MenuMode blocks poll (run every frame in a menu) keeps
    its passes; one that only answers a menu closing does not. The answer,
    _BUSY, serves the dialogue hold too.
    See: docs/reference/fallout_script_timing.md#busy
    """
    if not is_fallout4() or any(b.btype.lower() == 'menumode' and _menumode_kind(b) == 'poll'
                                for b in (tree.blocks if tree else ())):
        return []
    return ([f'  Int {_BUSY} = TES4Polyfill.Busy()']
            + _opening.hold(conv, extends, f'{_BUSY} == 1', 'menu'))


#: The poll body as a function, for a script whose MenuMode must run in-event; see `_menu_passes`.
_POLL_PASS = 'TES4_PollPass'

#: Runs the poll body while a menu is open; a newer run ends an older one.
_MENU_PASSES = 'TES4_MenuPasses'


def _menu_passes(conv, tree) -> bool:
    """Must a carried item's bare MenuMode block run from its own events?"""
    return _carried(conv) and any(
        b.btype.lower() == 'menumode' and _menumode_kind(b) == 'poll'
        for b in (tree.blocks if tree else ()))


def _menu_pass_loop(interval: str) -> list:
    """TES4_MenuPasses: a poll pass every `interval` seconds while any menu is open.

    A script on an item in a container has no native object, so it cannot
    register for updates; TES4 ran MenuMode on those menu frames anyway.

    See: docs/commentary/script_convert.md#carried-menumode-runs-in-event
    """
    return ['Int TES4_MenuPassRun', '',
            f'Function {_MENU_PASSES}()',
            '  TES4_MenuPassRun += 1',
            '  Int TES4_mine = TES4_MenuPassRun',
            '  While TES4_mine == TES4_MenuPassRun && Utility.IsInMenuMode()',
            f'    {_POLL_PASS}()',
            f'    Utility.WaitMenuMode({interval})',
            '  EndWhile',
            'EndFunction', '']


def _carried(conv) -> bool:
    """Can this script's object be picked up while its GameMode poll runs?"""
    return conv._script_extends == 'ObjectReference' and conv.sc.has_gamemode


def _gate(conv) -> str:
    """The poll gate: a reference in the world is live, or a carried one still exists and its holder is live.

    A carried item never tests itself: one without a native object errors on every native call.
    See: docs/commentary/script_convert.md#carried-menumode-runs-in-event
    """
    if not _carried(conv):
        return conv._GAMEMODE_GATE
    return (f'{_HOLDER_VAR} == None && {conv._GAMEMODE_GATE} || '
            f'Self != None && TES4Polyfill.SafeGameModeGate({_HOLDER_VAR})')


def _delayed_quest(extends: str) -> bool:
    """A Fallout 4 quest script: polls at its quest delay while it runs.
    See: docs/fork/performance.md#papyrus
    """
    return extends == 'Quest' and is_fallout4()


def _arm(conv, secs: str, load_gated: bool, indent: str = '  ') -> list:
    """Re-arm the poll, gated on the script's reference being live."""
    if not load_gated:
        return [f'{indent}{arm_update(secs)}']
    return [f'{indent}If ({_gate(conv)})',
            f'{indent}  {arm_update(secs)}',
            f'{indent}EndIf']


#: Fallout 4: what holds the running pass, asked once: 1 a menu is open, 2 the player talks, 0 neither.
_BUSY = 'TES4_Busy'


def _dialogue_gate(conv, tree, extends: str, load_gated: bool) -> list:
    """Skip this pass while the player is in dialogue, running the `MenuMode 1009` bodies instead.

    FO3/FNV's GameMode stops in every menu, dialogue included: on Fallout 4
    every poll the menu hold covers is held (the rest hold their GameMode
    bodies, `_menu_gated`). Skyrim holds only an Actor or Quest poll that speaks.
    See: docs/reference/fallout_script_timing.md#dialogue-hold
    """
    bodies = _dialogue_bodies(conv, tree, extends)
    speaks = bool(conv.sc.uses_say or bodies) and extends in ('Actor', 'Quest')
    if not is_fallout4():
        return _speaker_gate(conv, extends, load_gated) if speaks else []
    menu_held = _menu_hold(conv, tree, extends)
    if not (speaks or menu_held):
        return []
    test = f'{_BUSY} == 2' if menu_held else 'TES4Polyfill.PlayerTalks()'
    if speaks and extends == 'Actor':
        test = f'{test} || IsInDialogueWithPlayer()'
    return _opening.hold(conv, extends, test, 'dialogue', bodies if speaks else ())


def _speaker_gate(conv, extends: str, load_gated: bool) -> list:
    """Skyrim: a speaking poll skips its pass while the player is in a dialogue menu.
    See: docs/commentary/script_convert.md#the-dialogue-poll-gate
    """
    test = ('IsInDialogueWithPlayer() || TES4Polyfill.PlayerIsInDialogue()'
            if extends == 'Actor' else 'TES4Polyfill.PlayerIsInDialogue()')
    return ([f'  If {test}  '
             '; TES4 GameMode did not run while a menu was open']
            + _trace.pass_line(extends, 'held: dialogue', '    ') + _arm(conv, '0.5', load_gated, indent='    ')
            + ['    Return', '  EndIf'])


def _dialogue_bodies(conv, tree, extends: str) -> list:
    """The `begin MenuMode 1009` (dialogue menu) bodies, for the dialogue gate (Fallout 4 only).
    See: docs/commentary/script_convert.md#menumode-dialogue
    """
    if not is_fallout4():
        return []
    blocks = [b for b in (tree.blocks if tree else ()) if _is_dialogue_menu(b)]
    return [line for b in blocks for line in _script.emit_body(conv, b.body, extends, 2)]


def _is_dialogue_menu(block) -> bool:
    """Whether a block is `begin MenuMode 1009`, the dialogue menu's."""
    return block.btype.lower() == 'menumode' and str(block.filter or '').strip() == DIALOGUE_MENU_ID


def _glide_prologue(sc) -> list:
    """This pass's SetPos/SetAngle glide goals, and `sc.glide_secs` armed so the body emits glides.

    A glide lasts the measured gap since the last pass, so it ends as the next
    one starts however late the VM delivers it.

    See: docs/commentary/morrowind_runtime.md#move-and-rotate-are-rates
    """
    if not sc.moves_in_poll:
        return []
    sc.glide_secs = 'TES4_SecondsPassed'
    return ['  ObjectReference[] TES4_GlideRefs = new ObjectReference[8]',
            '  Float[] TES4_GlideGoals = new Float[96]']


def _elapsed_prologue(conv, interval: str) -> list:
    """Measure the REAL time this pass took, for getSecondsPassed, as TES4 returned the time the frame took.

    RegisterForSingleUpdate delivers late under VM load, so a fixed tick drains
    counted timers slower than real time. Every read this pass sees the same
    value, like TES4's per-frame constant. A gap below 0 or over 2 s (the first
    pass, or resuming after unload, menus or a save-load, which TES4 never
    counted) counts one `interval`, the re-arm the poll runs at now.
    """
    if not conv.sc.gsp_realtime:
        return []
    return ['  Float TES4_Now = Utility.GetCurrentRealTime()',
            '  TES4_SecondsPassed = TES4_Now - TES4_LastTick',
            '  If TES4_SecondsPassed < 0.0 || TES4_SecondsPassed > 2.0',
            f'    TES4_SecondsPassed = {interval}',
            '  EndIf',
            '  TES4_LastTick = TES4_Now']


#: The event a reference's 3D loading raises.
LOADED = 'Event OnLoad()'


def lifecycle(conv, tree, extends: str, body: list) -> list:
    """`body` with the events that START the poll loop, the sleep listener and the menu listeners.

    All arm identically from one `start`.  An object or actor arms on
    OnCellAttach and OnLoad (its own opens with it) unconditionally and on OnInit behind the poll
    gate; nothing unregisters on OnCellDetach.  A script with only menu blocks
    still needs this, since `OnMenuClose` is inert until registered for.

    See: docs/commentary/script_convert.md#poll-lifecycle
    """
    sc = conv.sc
    sleeps = any(b.btype.lower() == 'menumode' and _menumode_kind(b) == 'sleep'
                 for b in (tree.blocks if tree else ()))
    menus = sorted({menu_name(b) for b in (tree.blocks if tree else ())
                    if b.btype.lower() == 'menumode'
                    and _menumode_kind(b) == 'menu' and menu_name(b)})
    declared = {b.btype.lower() for b in (tree.blocks if tree else ())}
    hits = is_fallout4() and bool(declared & {'onhit', 'onhitwith'})
    deaths = remote_death(extends) and 'ondeath' in declared
    startup = any(_is_main_menu(b, extends) for b in (tree.blocks if tree else ()))
    if not (sc.has_gamemode or sc.has_scripteffectupdate or sleeps or menus or hits or deaths or startup):
        return body
    interval = QUEST_DELAY_VAR if _delayed_quest(extends) else conv._get_update_interval()
    polls = ([f'  {arm_update(interval)}']
             if (sc.has_gamemode or sc.has_scripteffectupdate) else [])
    boot = ['  RegisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")', '  TES4_MenuMode4()'] if startup else []
    boot += ['  TES4_JustLoaded()'] if _lambdas.JUST_LOADED in body else []
    start = boot + polls + ([f'  {HIT_REGISTRATION}'] if hits else []) + (death_registration() if deaths else [])
    if sleeps:
        start.append(f'  {sleep_registration(True)}')
    start += [f'  {line}' for m in menus for line in menu_registrations(m)]

    if extends not in ('ObjectReference', 'Actor'):
        restart = ['Event OnQuestInit()'] + polls + ['EndEvent', ''] if polls and _delayed_quest(extends) else []
        return body + (restart if 'oninit' in declared else ['Event OnInit()'] + start + ['EndEvent', ''] + restart)

    out = ['Event OnCellAttach()'] + start + ['EndEvent', '']
    if sleeps:
        out += ['Event OnCellDetach()', f'  {sleep_registration(False)}',
                'EndEvent', '']
    if LOADED in body:
        at = body.index(LOADED) + 1
        body = body[:at] + start + body[at:]
    else:
        out += [LOADED] + start + ['EndEvent', '']
    if 'oninit' not in declared:
        out += (['Event OnInit()', f'  If ({_gate(conv)})']
                + [f'  {line}' for line in start]
                + ['  EndIf', 'EndEvent', ''])
    return body + out


# ---------------------------------------------------------------------------
# Synthesised events
# ---------------------------------------------------------------------------

def trap_hit(conv, tree, extends: str) -> list:
    """The contact-damage event TES4's ENGINE used to raise.

    When a Havok body on layer 14 (OL_TRAP) struck an actor, Oblivion read this
    script's own `fTrapDamage` variables and dealt the hit itself.  Skyrim
    raises OnTrapHitStart instead and leaves the damage to the script, exactly
    as vanilla TrapHitBase.psc does -- so a script that DECLARES those
    variables gets the event synthesised for it.
    """
    if extends not in ('ObjectReference', 'Actor'):
        return []
    damage = _declared(tree, 'ftrapdamage')
    if not damage:
        return []
    levelled = _declared(tree, 'flevelleddamage')
    pushback = _declared(tree, 'ftrappushback') or '0.0'
    total = damage + (f' + {levelled} * victim.GetLevel()' if levelled else '')
    return [
        'Event OnTrapHitStart(ObjectReference akTarget, float afXVel, '
        'float afYVel, float afZVel, float afXPos, float afYPos, '
        'float afZPos, int aeMaterial, bool abInitialHit, int aeMotionType)',
        "  ; TES4's engine read this script's fTrapDamage variables when an "
        'OL_TRAP',
        '  ; body struck an actor.  Skyrim raises OnTrapHitStart instead and '
        'the',
        '  ; script deals the hit itself, like vanilla TrapHitBase.psc.',
        '  Actor victim = akTarget as Actor',
        '  If victim == None',
        '    Return',
        '  EndIf',
        f'  Float totalDamage = {total}',
        '  If totalDamage <= 0.0',
        '    Return   ; not armed yet - TES4 variables start at 0',
        '  EndIf',
        f'  akTarget.ProcessTrapHit(Self, totalDamage, {pushback}, '
        'afXVel, afYVel, afZVel, afXPos, afYPos, afZPos, aeMaterial, 0.0)',
        'EndEvent',
        '']


def _declared(tree, name_low: str):
    """The Papyrus-safe name of a variable this script declares, or None."""
    for var in (tree.variables if tree else ()):
        if var.name.lower() == name_low:
            return safe_property_name(var.name)
    return None


def door_relock(conv, tree, extends: str) -> list:
    """OnClose restoring the lock `door_preamble` lifted for an AI door passage; TES4 has no OnClose to collide."""
    if not ai_skips_door_script(conv, extends) or not _consumes_activation(conv, tree):
        return []
    if not any(b.btype.lower() == 'onactivate'
               for b in (tree.blocks if tree else ())):
        return []
    return ['Int TES4_pendingRelock = 0',
            '',
            'Event OnClose(ObjectReference akActionRef)',
            '  ; Restore the authored lock lifted for an AI door passage '
            '(see OnActivate).',
            '  If TES4_pendingRelock > 0',
            '    Lock(true)',
            '    SetLockLevel(TES4_pendingRelock)',
            '    TES4_pendingRelock = 0',
            '  EndIf',
            'EndEvent',
            '']


def _consumes_activation(conv, tree) -> bool:
    """Does this script's OnActivate REPLACE default activation? Always on a Fallout 4 talking activator, whose
    bare Activate opens its greeting (on_talking_activator)."""
    blocks = [(b.btype.lower(), b.filter, b.body)
              for b in (tree.blocks if tree else ())]
    return on_talking_activator(conv) or conv._onactivate_consumes(blocks)


def gate_capture(tree, extends: str) -> list:
    """Remember the Oblivion gate the player just entered, before it is lost.

    The authored line `set MQ00.nearOblivionGate to 0` marks the entry AND
    discards the gate's identity, so the capture goes AHEAD of the body.  All
    5 vanilla gate scripts use the idiom; nothing else writes that variable 0.
    """
    if extends not in ('ObjectReference', 'Actor') \
            or not _is_gate_entry(tree):
        return []
    return ['  If akActionRef == Game.GetPlayer()',
            '    TES4Polyfill.EnterOblivionGate(Self)',
            '  EndIf']


def _is_gate_entry(tree) -> bool:
    """Does an OnActivate clear `MQ00.nearOblivionGate` behind a player test?"""
    for block in (tree.blocks if tree else ()):
        if block.btype.lower() != 'onactivate':
            continue
        if 'isactionref' not in {e.called for e in N.walk_exprs_in(block.body)}:
            continue
        for st in N.walk_stmts(block.body):
            target = getattr(st, 'target', None)
            if (isinstance(st, N.Assign) and isinstance(target, N.Member)
                    and target.name.lower() == 'nearobliviongate'
                    and isinstance(st.value, N.Literal)
                    and st.value.text.strip() == '0'):
                return True
    return False


def ai_skips_door_script(conv, extends: str) -> bool:
    """Whether an NPC opening the door bypasses its script: Oblivion, not FO3/FNV.
    See: docs/commentary/script_convert.md#ai-door-use"""
    return extends == 'ObjectReference' and not (conv.xref and conv.xref.is_fallout())


def door_preamble(conv, extends: str) -> list:
    """OnActivate lines letting an NPC through the door past the script and the lock (`ai_skips_door_script`); the
    lock comes back on close (`door_relock`)."""
    if not ai_skips_door_script(conv, extends):
        return []
    return ['  If (GetBaseObject() as Door) && (akActionRef as Actor) && '
            'akActionRef != Game.GetPlayer()',
            '    ; TES4 parity: AI door-use ignores this script and the lock; '
            'the authored lock is restored when the door next closes.',
            '    If GetOpenState() >= 3',
            '      TES4_pendingRelock = GetLockLevel()',
            '      If IsLocked()',
            '        Lock(false)',
            '      EndIf',
            '      Activate(akActionRef, true)',
            '    EndIf',
            '    Return',
            '  EndIf']


def fall_damage(conv, extends: str, body: list) -> list:
    """Restore the fall-damage threshold a ResetFallDamageTimer raised.

    The OBSE call raises a GLOBAL GMST, so leaving it set disables fall damage
    permanently.  The restore joins the teardown event the script ALREADY has;
    only a script with none gets a synthesized one.
    """
    if not conv.sc.suppressed_fall_damage:
        return body
    return conv._append_fall_damage_restore(body, extends)


def _only_carried(conv, tree) -> bool:
    """Whether it rides on items only: by known records, else an OnAdd block.
    See: docs/commentary/script_convert.md#block-carried
    """
    types = _host_types(conv, conv.sc.edid)
    return types <= CARRIED_TYPES if types else any(b.btype.lower() == 'onadd' for b in (tree.blocks if tree else ()))


def block_activation(conv, tree, extends: str, body: list) -> list:
    """Block default activation for a script whose OnActivate CONSUMES it.

    TES4's contract: an OnActivate block REPLACES the default activation, and
    Papyrus runs both unless told otherwise. The call comes first in OnLoad,
    ahead of any gate, as vanilla's defaultBlockActivation.psc. Fallout 4 also
    blocks in OnInit, before the cell has ever loaded, except a carried item.
    See: docs/commentary/script_convert.md#block-before-load
    """
    if extends not in ('ObjectReference', 'Actor') or not _consumes_activation(conv, tree):
        return body
    early = is_fallout4() and not _only_carried(conv, tree)
    for opener in ('Event OnLoad()', 'Event OnInit()') if early else ('Event OnLoad()',):
        body = _first_in_event(body, opener, '  BlockActivation(true)')
    return body


def _first_in_event(body: list, opener: str, line: str) -> list:
    """`line` as the first statement of the event `opener` starts, added when the script has none."""
    for i, have in enumerate(body):
        if have.strip() == opener:
            return body[:i + 1] + [line] + body[i + 1:]
    return body + [opener, line, 'EndEvent', '']


def _guarded(conv, block, body: list) -> list:
    """Wrap a block body in the condition its TES4 FILTER stood for.

    `begin OnEquip player` fires ONLY when the player equips the item;
    `begin OnPackageDone SomePkg` only when that package ends.  Papyrus events
    carry no filter, so the restriction becomes an `If` around the body --
    without it an item's "you cannot equip this" message fired for every NPC
    the moment they loaded in.
    """
    btype = block.btype.lower()
    guard = block_filter_guard(conv, btype, block.filter or '')
    state = type_guard(conv, btype)
    if state and guard is not None and f'{state} == ' not in guard:
        guard = f'{state} && {guard}' if guard else state

    if guard is None:
        # The filter EXISTS but cannot be expressed, and running the body for
        # every event would be wrong -- keep it visible but inert.
        return (['  ; TES4 block filter could not be converted; '
                 'body preserved but NOT executed:']
                + [f'  ;{line.strip()}' for line in body])
    if not guard:
        return body
    return ([f'  If {guard}']
            + [f'  {line}' for line in body]
            + ['  EndIf'])


# ---------------------------------------------------------------------------
# MenuMode
# ---------------------------------------------------------------------------

def _menumode_kind(block) -> str:
    """Which of the three MenuMode fates this block takes.

    `begin MenuMode <id>` fires ONLY while that specific menu is open (1014 =
    lockpicking, 1030 = class, 1002 = inventory).  Skyrim has no per-menu
    equivalent -- Utility.IsInMenuMode() is only "some menu is open" -- so
    there is nothing to convert the trigger to.  Merging those into the
    GameMode poll ran them on the first tick as if every menu were open at
    once: MQ01Script's 1014 and 1030 blocks `setstage MQ01 70`/`84`
    unconditionally, so the tutorial blew through its whole stage machine on a
    new game and hit stage 100's `stopquest MQ01`.

    A BARE block reading isPCSleeping is the SLEEP idiom: in Oblivion the only
    frames where isPCSleeping is 1 are sleep-menu frames, so those bodies are
    self-gated and exist purely to observe sleep (Rufio's murder, vampirism
    onset, MG04's inn ambush).  Skyrim's native equivalent is
    RegisterForSleep().

    A bare block that does NOT read it is time-and-inventory bookkeeping that
    Oblivion ran on the frames GameMode did not -- wait/sleep and inventory
    frames.  Censused over the corpus, not one bare block is a menu-specific
    trigger, and dropping them silently deletes logic: MelisandeScript's body
    holds the ONLY `set MS40.cureready to 1` in the plugin.  Merging them into
    the poll reproduces the union of frames rather than half of it; they are
    all idempotent state machines guarded by their own doonce variables.
    """
    if str(block.filter or '').strip():
        return 'menu'
    return 'sleep' if _reads_sleep_state(block.body) else 'poll'


def sleep_listener(conv, tree, extends: str) -> list:
    """Sleep-idiom MenuMode bodies, as real Papyrus sleep listeners.

    Oblivion ran the body every menu frame while the player slept; the two
    Skyrim-observable moments are the start and stop events, so the body runs
    once in each (several bodies need two passes: MG04 records GameHour on the
    first and arms its trigger on the second).  isPCSleeping reads inside the
    body compile to the TES4_PCSleeping flag, which is 1 for BOTH passes --
    matching Oblivion, where every frame that executed the body had it set.
    """
    blocks = [b for b in (tree.blocks if tree else ())
              if b.btype.lower() == 'menumode' and _menumode_kind(b) == 'sleep']
    if not blocks:
        return []

    conv._current_event = 'Function TES4_MenuModeSleepBody()'
    conv.sc.in_sleep_menumode = True
    body = []
    for block in blocks:
        body += _script.emit_body(conv, block.body, extends, 1)
    conv.sc.in_sleep_menumode = False
    conv._current_event = ''

    out = ['Int TES4_PCSleeping = 0', '', 'Function TES4_MenuModeSleepBody()']
    if extends == 'Quest':
        out += ['  If (!IsRunning())', '    Return', '  EndIf']
    out += body + ['EndFunction', '']
    out += [event_opener('Event OnSleepStart(float afSleepStartTime, float afDesiredSleepEndTime)'),
            '  TES4_PCSleeping = 1',
            '  TES4_MenuModeSleepBody()',
            'EndEvent',
            '',
            event_opener('Event OnSleepStop(bool abInterrupted)'),
            '  TES4_MenuModeSleepBody()',
            '  TES4_PCSleeping = 0',
            'EndEvent',
            '']
    return out


def defer_sleep_poll(body: list) -> list:
    """Defer the poll timer in OnActivate when a script also listens for sleep, so the 0.5 s poll
    cannot clear a pending-sleep flag before SleepWaitMenu opens."""
    if 'Function TES4_MenuModeSleepBody()' not in body:
        return body
    if not any(line.startswith(('Event OnTimer(', 'Event OnUpdate(')) for line in body):
        return body
    out = []
    for line in body:
        out.append(line)
        if line == 'Event OnActivate(ObjectReference akActionRef)':
            out.append(f'  {arm_update("2.0")}')
    return out


def menu_name(block) -> str:
    """The Skyrim menu whose close runs this block, or '' when the id is
    unmapped.

    See: docs/commentary/script_convert.md#menumode-with-a-menu-id
    """
    menu_id = str(block.filter or '').strip()
    fallout4 = FALLOUT4_MENU_ID_NAMES.get(menu_id) if is_fallout4() else None
    return fallout4 or MENU_ID_NAMES.get(menu_id, '')


def menu_blocks(conv, tree, extends: str) -> list:
    """Menu-ID MenuMode bodies.

    MAPPED ids become one OnMenuClose listener with an arm per block: TES4 ran
    a body every frame its menu was up, and the observable moment is the
    close, so the body runs once there (one event, as a script may hold two
    mapped blocks: CGTutorial's Pip-Boy and VATS). The message box runs when
    this script's own box closes (message_box_closed). An UNMAPPED id keeps the
    comment treatment, never executed.
    See: docs/commentary/script_convert.md#menumode-with-a-menu-id
    """
    blocks = [b for b in (tree.blocks if tree else ())
              if b.btype.lower() == 'menumode' and _menumode_kind(b) == 'menu']
    out, arms, menus = message_box_closed(conv, blocks, extends), [], set()
    for block in blocks:
        if conv.sc.msgbox_hook and _is_message_box(block) or is_fallout4() and _is_dialogue_menu(block):
            continue
        if _is_main_menu(block, extends):
            out += _lambdas.startup_block(conv, lambda block=block: _script.emit_body(conv, block.body, extends, 1))
            continue
        label, menu = ('MenuMode %s' % (block.filter or '')).strip(), menu_name(block)
        body = _script.emit_body(conv, block.body, extends, 2 if menu else 1)
        if not menu:
            out.append('; --- TES4 `begin %s` - no Skyrim equivalent; body preserved but NOT executed ---' % label)
            out += [';  %s' % ln.strip() for ln in body if ln.strip()] + ['']
            continue
        menus.add(menu)
        arms += [f'  ; TES4 `begin {label}` - runs when {menu} closes',
                 f'  If TES4_MenuName == "{target_menu_name(menu)}"'] + body + ['  EndIf']
    if not arms:
        return out
    out += [event_opener('Event OnMenuClose(String TES4_MenuName)')] + menu_close_guard()
    out += ['  If (!IsRunning())', '    Return', '  EndIf'] if extends == 'Quest' else []
    skipped = race_menu_skipped(menus)
    if skipped:
        conv.sc.property_refs[CONTROLS_PROPERTY] = CONTROLS_SCRIPT
    return out + arms + ['EndEvent', ''] + skipped


def _is_main_menu(block, extends: str) -> bool:
    """Whether `block` is a Fallout 4 Quest `begin MenuMode 4` startup block."""
    return is_fallout4() and extends == 'Quest' and str(block.filter or '').strip() == '4'


def _is_message_box(block) -> bool:
    """Whether a menu-ID MenuMode block is the message box's (1001)."""
    return str(block.filter or '').strip() == MESSAGE_BOX_MENU_ID


def message_box_closed(conv, blocks: list, extends: str) -> list:
    """`begin MenuMode 1001` bodies as TES4_MessageBoxClosed, run as this script's box closes.

    Only for a script that shows its own button box (TES4_ShowMsg): the body
    reads that box's button, and TES4_ShowMsg calls this once Show() returns.
    See: docs/commentary/script_convert.md#menumode-message-box
    """
    boxes = [b for b in blocks if _is_message_box(b)]
    if not boxes or not conv.sc.uses_msg_buttons:
        return []
    conv.sc.msgbox_hook = True
    out = ['; --- TES4 `begin MenuMode %s` - runs as this script\'s message box closes ---'
           % MESSAGE_BOX_MENU_ID, 'Function TES4_MessageBoxClosed()']
    if extends == 'Quest':
        out += ['  If (!IsRunning())', '    Return', '  EndIf']
    for block in boxes:
        out += _script.emit_body(conv, block.body, extends, 1)
    return out + ['EndFunction', '']


def stage_latches(conv) -> list:
    """Declare the stage-arrival latches `stage_latch.guard_stage_timer` reads.

    Initialised to -1 so the FIRST pass at a stage never satisfies
    `latch == N`: the guard then waits one pass, which is what lets that
    stage's fragment charge the timer before the poll tests it.
    """
    if not conv.sc.stage_latches:
        return []
    out = ['']
    for _, var in sorted(conv.sc.stage_latches.items()):
        quest = var[len('TES4_LastStage_'):]
        out.append('Int %s = -1  ; stage of %s on the previous poll pass'
                   % (var, quest))
    return out


def chargen_latch(conv) -> list:
    """Declare the re-entrancy latch the modal chargen menus read.

    Papyrus parks only the thread that called Show(), so the poll's next tick
    re-enters the same body while the menu is still open.  Without the latch
    every queued tick re-showed the menu ("I had to click through it multiple
    times").
    """
    if not conv.sc.uses_chargen_menus:
        return []
    return ['', 'Bool TES4_ChargenMenuBusy = False']



def _specific(a: str, b: str) -> str:
    """The more specific of two candidate types for one variable.

    A generated script type outranks everything: it is what cross-script
    variable reads through the property need.
    See: docs/commentary/script_convert.md#generated-script-types
    """
    if not a:
        return b
    if not b or a == b:
        return a
    if a in REF_SPECIFICITY and b in REF_SPECIFICITY:
        return max(a, b, key=REF_SPECIFICITY.index)
    if is_generated_script_type(a):
        return a
    return b if is_generated_script_type(b) else a


def _promote_assigned_actors(conv, tree) -> None:
    """Retype a `ref` local FILLED by an Actor-returning native.

    TES4 declares `ref combatTarget` and then writes `GetCombatTarget` into
    it; the Papyrus native returns an Actor, so the variable is one even when
    the script never calls an actor-only method through it (CGEmperorScript
    only compares it and passes it on).  Without this the declaration stayed
    ObjectReference and the pass-on needed a cast HEAD does not emit.
    """
    sc = conv.sc
    for body in ([tree.preamble, tree.body]
                 + [b.body for b in tree.blocks] if tree else []):
        for st in N.walk_stmts(body):
            if not isinstance(st, N.Assign):
                continue
            name = getattr(st.target, 'name', '')
            called = getattr(st.value, 'called', '') or ''
            if not name or not called:
                continue
            if call_return_type(called) != 'Actor':
                continue
            low = name.lower()
            if sc.var_types.get(low) == 'ObjectReference':
                sc.var_types[low] = 'Actor'
                sc.var_types[safe_property_name(name).lower()] = 'Actor'
