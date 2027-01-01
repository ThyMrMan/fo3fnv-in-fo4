"""What does a bare IDENTIFIER mean in this script?

`_resolve_name` was a 374-line if-chain with 44 returns and no loops -- a
lookup table written as control flow.  Everything structural in it went to the
parser (operators, calls, nesting, the dotted name); what remains is exactly
the part the tree cannot answer, because a bare name is a variable, a form or a
command depending on what the PLUGIN declares.

The chain is now four ordered steps, each a dict lookup:

    1. a declared LOCAL wins over everything, including the `player` keyword
    2. a fixed READING -- `BARE_READINGS`, the names with one constant answer
    3. a COMMAND read with no arguments -- routed to the command layer
    4. a RECORD the plugin defines -> a typed property
    5. an ENGINE FUNCTION the converter has no row for -> an inert `;NE:` read

Steps 2 and 3 are data (`BARE_READINGS`, `BARE_COMMANDS`); only step 4 needs
the graph.  Any other name passes through for the later passes.
See: docs/commentary/script_convert.md#unknown-bare-names
"""

import json
import re
from pathlib import Path

from script_convert.constants import (
    FAME_GLOBALS, KNOWN_GLOBALS, NAMED_CALL, PLAYER_BASE_FORMID, TES4_MURDER_BOUNTY, _FORM_TYPE_TESTS,
    _canonical_global, _record_type_to_base_papyrus, is_player, record_type_to_papyrus, safe_property_name,
    script_type_may_override
)
from script_convert.command_rows import (
    COMMAND_ROWS, CRIME_FACTION, CRIME_REALMS, HANDLED_COMMANDS,
    ACTOR_VALUE_MAP_LOW, BARE_NO_EQUIV_COMMANDS
)
from script_convert.resolve import digit_stripped_formid
from script_convert.target import is_fallout4
from script_convert.weapon_hits import EFFECT

#: A raw FormID operand: TES4 scripts name a form by id as readily as by
#: EditorID (`additem 0000000f 500` is how Morrowind_ob hands out gold).  The
#: leading load-order zeroes are trimmed as often as not, so 6-8 digits are
#: accepted and zero-padded; 6 is the floor because that is a full 24-bit
#: object index.  A pure-DECIMAL run is an ordinary literal, so at least one
#: A-F digit or a leading zero is required -- which every real FormID here has
#: and no decimal literal in these scripts does.
_FORMID_RE = re.compile(r'[0-9A-Fa-f]{6,8}')


def is_form_id(text: str) -> bool:
    """Whether operand `text` is spelled as a FormID, not as a number."""
    return bool(_FORMID_RE.fullmatch(text)) and (not text.isdigit() or text.startswith('0'))


#: The engine function tables extracted from Oblivion.exe and SkyrimSE.exe (which keeps FO3's functions).
ENGINE_TABLES = ('fo3fnv_export/oblivion_engine_tables.json',
                 'record_convert/generated/dialog_engine_tables.json')


def _engine_functions() -> frozenset:
    """Every script function name either engine table lists, lowercased."""
    root = Path(__file__).resolve().parent.parent
    names = set()
    for rel in ENGINE_TABLES:
        with open(root / rel, encoding='utf-8') as f:
            names |= {fn['name'].lower() for fn in json.load(f)['functions']
                      if fn.get('name')}
    return frozenset(names)


#: Script function names of the engines; a bare one is a call, never a variable.
ENGINE_FUNCTIONS = _engine_functions()
#: {xNVSE, JIP LN or FOSE function: the kind of value it returns} (tools/generators/gen_extender_functions.py).
EXTENDER_FUNCTIONS = json.loads((Path(__file__).resolve().parent / 'data' / 'extender_functions.json')
                                .read_text(encoding='utf-8'))
#: The inert Papyrus value of each kind an extender function returns.
INERT_VALUES = {'number': '0', 'form': 'None', 'array': 'None', 'string': '""'}


def inert_value(name: str) -> str:
    """An unconverted function's inert read: typed by its extender return, else 0.
    See: docs/fork/nvse_script_language.md#unknown-functions
    """
    return INERT_VALUES[EXTENDER_FUNCTIONS.get(name.lower(), 'number')]

#: Bare names whose reading NEVER depends on the script.  Each was an `if low
#: ==` arm returning one constant expression.
BARE_READINGS = {
    'isxbox': 'False',
    'getrandompercent': 'Utility.RandomInt(0, 99)',
    'getrandpercent': 'Utility.RandomInt(0, 99)',
    'getdisposition': '50',
    # Only the ARGUMENT-LESS spelling lands here, and with no target named
    # there is nothing to ask IsDetectedBy about.  The one-argument form --
    # which is what all 56 sites in the plugin use -- has its own row.
    'getdetectionlevel': '0',
    'isplayerinprison': 'Game.GetPlayer().IsArrested()',
    'getplayerinjail': 'Game.GetPlayer().IsArrested()',
    'isplayerinjail': 'Game.GetPlayer().IsArrested()',
    'senttojail': 'Game.GetPlayer().IsArrested()',
}

#: Bare reads with no Papyrus equivalent and no side effect, so the honest value is 0.
BARE_INERT = frozenset({
    'istimepassing',
    'getcurrentaipackage',
    'getiscurrentpackage', 'getbookread',
    'getcrimeknown', 'getstartingpos', 'getisplayerbirthsign',
    'hasbeenpickedup', 'hasvariable', 'getownership',
    'isonguard', 'isindangerouswater', 'isspelltarget',
    'isswimming', 'getspellcount',
    'getpcfactionattack', 'getpcfactionsteal', 'getpcfactionmurder',
})

#: Zero-argument commands that are ALWAYS written bare, so they never reach the
#: argument-bearing path.  Without routing, each survives into the output as an
#: undefined identifier -- a hard compile error that fails the whole script.
BARE_COMMANDS = frozenset({
    'isanimplaying', 'getiscreature', 'iscreature', 'hasvampirefed', 'isactor',
    'isplayable', 'isplayable2', 'isactorsaioff',
    'isspelltarget', 'isguard', 'getnextref', 'isowner', 'getbaseobject',
    'isonground', 'isthirdperson', 'isplayerinjail', 'getpcinfamy',
    'getrestrained', 'ispcamurderer', 'getcrimegold', 'getpcfame',
    'gettalkedtopc', 'payfine', 'getdayofweek', 'getdayoftheweek', 'getpcmovedcell',
    'isidleplaying',
})


#: Names meaning "the player is a murderer".  Takes NO arguments, so it is
#: always read bare -- which meant the real handler was unreachable dead code
#: and both sites became the literal `If 0 == 1`.  DarkBrotherhoodScript's is
#: the ONLY trigger for the entire Dark Brotherhood questline, so the questline
#: could never begin.  A violent bounty at or above the vanilla murder price is
#: what distinguishes a killing from an assault.
_MURDERER_NAMES = frozenset({'ispcamurderer', 'ispcanmurderer',
                             'getpcismurderer'})


def resolve(conv, expr: str, extends: str) -> str:
    """Resolve one bare identifier to Papyrus text."""
    expr = expr.strip()
    if not expr or expr.isdigit():
        return is_form_id(expr) and _record(conv, expr) or expr

    if expr[0] == '"' and expr[-1] == '"' and len(expr) > 2:
        return _quoted(conv, expr[1:-1], extends)

    low = expr.lower()
    sc = conv.sc

    # A declared LOCAL always wins -- over the keywords and over any command
    # it happens to collide with.  StartCelleAufzugTriggerZone01Script declares
    # `Short Player` as its own trigger flag; rewriting that to
    # Game.GetPlayer() produced the un-assignable `Game.GetPlayer() = 1`.
    if low in sc.local_vars:
        return sc.var_renames.get(low, expr)

    fixed = _fixed_reading(conv, low, extends)
    if fixed is not None:
        return fixed

    if _is_bare_command(low):
        from script_convert.emit import dispatch as _dispatch
        return _dispatch.emit_command(conv, None, expr, extends)

    record = _record(conv, expr)
    if record is not None:
        return record

    if is_player(low):
        return 'Game.GetPlayer()'
    if low in ('getself', 'this', 'self'):
        return conv._self_reference(extends)
    if low in ('getsecondspassed', 'scripteffectelapsedseconds'):
        # In a script with a GameMode/ScriptEffectUpdate poll this is
        # TES4_SecondsPassed, a variable the OnUpdate prologue fills with the
        # MEASURED elapsed time -- a fixed per-tick constant assumed every tick
        # took exactly the registration interval, so under VM load every timer
        # drained slower than real time.  Outside such a script no prologue
        # exists, so the interval constant remains, and it MUST equal the
        # interval the script actually runs at: a 0.5 literal at a 0.1s tick
        # made every converted timer run 5x fast (Valen Dreth's 10s taunt
        # pause became 2s).
        return ('TES4_SecondsPassed' if sc.gsp_realtime
                else str(conv._get_update_interval()))
    if low in KNOWN_GLOBALS:
        canonical = _canonical_global(expr)
        conv.sc.property_refs[canonical] = 'GlobalVariable'
        return f'{canonical}.GetValue()'
    if low in ACTOR_VALUE_MAP_LOW:
        return ACTOR_VALUE_MAP_LOW[low]
    if ((low in ENGINE_FUNCTIONS or low in EXTENDER_FUNCTIONS) and low not in sc.var_renames
            and not conv._is_known_command(low)):
        return conv.note(f'TODO: {expr}', inert_value(low))
    asked = sc.scro_aliases.get(low, '')
    return asked if asked.startswith(NAMED_CALL) else sc.var_renames.get(low, expr)


def _fixed_reading(conv, low: str, extends: str):
    """A bare name with one fixed answer, or None; a self-read acts on the script's own reference.
    See: docs/commentary/script_convert.md#bare-self-reads
    """
    if low in BARE_READINGS:
        return BARE_READINGS[low]
    if low in BARE_INERT:
        return '0'
    if low in FAME_GLOBALS:
        prop, text = FAME_GLOBALS[low]
        conv.sc.property_refs[prop] = 'GlobalVariable'
        return text
    reader = _READERS.get(low)
    return None if reader is None else reader(conv, extends)


def _murderer(conv, _extends) -> str:
    """Is the player a murderer: a violent bounty at or above the murder price."""
    conv.sc.property_refs[CRIME_REALMS[0]] = CRIME_REALMS[1]
    return f'({CRIME_FACTION}.GetCrimeGoldViolent() >= {TES4_MURDER_BOUNTY})'


def _crime_gold(conv, _extends) -> str:
    """The bounty in the player's current crime realm."""
    conv.sc.property_refs[CRIME_REALMS[0]] = CRIME_REALMS[1]
    return f'{CRIME_FACTION}.GetCrimeGold()'


def _game_hour(conv, _extends) -> str:
    """GameHour in fractional hours, never truncated (bell windows)."""
    conv.sc.property_refs['GameHour'] = 'GlobalVariable'
    return 'GameHour.GetValue()'


def _sleeping(conv, _extends) -> str:
    """The sleep-idiom MenuMode flag, else whether the player is asleep now: Fallout 4's sleep states 3 and 4."""
    if conv.sc.in_sleep_menumode:
        return 'TES4_PCSleeping'
    state = 'Game.GetPlayer().GetSleepState()'
    return f'(({state} >= 3) as Int)' if is_fallout4() else state


def _sleep_hours(conv, _extends) -> 'str | None':
    """GetPCSleepHours in the sleep idiom: the player sleeps. Unknown elsewhere."""
    return 'TES4_PCSleeping' if conv.sc.in_sleep_menumode else None


def _self_call(template: str):
    """A reader rendering `template` with {me} = the script's own reference, {lst} = its destroyed list."""
    def read(conv, extends) -> str:
        """`template` filled in."""
        me = conv._self_reference(extends)
        return template.format(me=me, lst=conv._destroyed_formlist() if '{lst}' in template else '')
    return read


def _button_pressed(conv, _extends) -> str:
    """The clicked button, consumed once, for a script showing its own button box; else -1 (another's box)."""
    if conv.message_menus.get((conv.sc.edid or '').lower()):
        conv.sc.uses_msg_buttons = True
        return 'TES4_TakeMsgButton()'
    return '-1'


def _container(conv, extends) -> str:
    """Bare GetContainer (a comparison is answered on its BinOp): who holds the weapon of a hit script (weapon_hits;
    no other effect script asks), an equip event's actor, Fallout 4's native on a reference script, else None with
    a note."""
    if is_fallout4() and extends == EFFECT:
        return 'GetCasterActor()'
    actor = conv._current_event_actor_param()
    if actor:
        return actor
    if is_fallout4() and extends == 'ObjectReference':
        return 'GetContainer()'
    return conv.note('GetContainer has no Papyrus equivalent', value='None')


#: Bare names whose reading needs the converter's state: name -> reader(conv, extends).
_READERS = {
    **dict.fromkeys(_MURDERER_NAMES, _murderer),
    'getcrimegold': _crime_gold,
    'getactionref': lambda conv, _extends: conv._get_action_ref_param(),
    'isactionref': lambda conv, _extends: conv._get_action_ref_param(),
    'getcurrenttime': _game_hour,
    'gamehour': _game_hour,
    **dict.fromkeys(('getpcissleeping', 'ispcsleeping', 'isplayersleeping'), _sleeping),
    'getpcsleephours': _sleep_hours,
    'isininterior': _self_call('{me}.GetParentCell().IsInterior()'),
    'getdisabled': _self_call('TES4Polyfill.GetDisabled({me}, {lst})'),
    'isdisabled': _self_call('TES4Polyfill.GetDisabled({me}, {lst})'),
    'getdestroyed': _self_call('TES4Polyfill.GetDestroyed({me}, {lst})'),
    'reset': _self_call('{me}.Reset()'),
    'getbuttonpressed': _button_pressed,
    'getcontainer': _container,
}


def _is_bare_command(low: str) -> bool:
    """Should this bare name route to the command layer?

    A handler-only name normally falls through on purpose: bare reads like
    getSecondsPassed are rewritten by dedicated later passes, and routing them
    here TODOs them mid-expression, leaving `timer = timer - `.  The names
    below have no such pass and no same-named form, so they must be routed or
    they survive into the output as undefined identifiers.
    """
    if low in BARE_COMMANDS or low in _FORM_TYPE_TESTS:
        return True
    if low in COMMAND_ROWS:
        return True
    if low in HANDLED_COMMANDS and low in BARE_NO_EQUIV_COMMANDS:
        return True
    # Prefix-matched no-equivalent families (OBSE menu/UI, console commands,
    # array/string helpers).  One row per variant would have to be added by
    # hand, and every one missed becomes an undefined identifier.
    return bool(re.match(r'^(?:get|set)menu\w*$', low)
                or low.startswith(('con_', 'ar_', 'sv_')))


def _quoted(conv, inner: str, extends: str) -> str:
    """A quoted operand -- TES4 allows quoting any EditorID.

    An unresolved one keeps its QUOTES: it is a genuine string, and handing
    back the bare content made `sTime = (ihour as String) + ":"` emit a lone
    `:`, which is not even scannable and took every script referencing
    `HMSfromFloat24h` down with it.
    """
    low = inner.lower()
    # A LOCAL VARIABLE may be quoted too: NQ15Turret01SCRIPT declares
    # `ref TowerTargetRef` and then writes `GetDistance "TowerTargetRef"`.
    # There is no form by that name, so the quotes survived and Papyrus got a
    # String where an ObjectReference was required.
    if low in conv.sc.local_vars:
        return conv.sc.var_renames.get(low, inner)
    if is_player(low):
        return 'Game.GetPlayer()'
    resolved = _record(conv, inner)
    return resolved if resolved is not None else '"%s"' % inner


def papyrus_type_for(xref, fid: str, rtype: str) -> str:
    """Papyrus property type for a record, as the IMPORTER writes it.

    A BOOK carrying an ENAM leaves the importer as a SCRL, so a `Book`
    property naming one cannot bind and reads None in-game; on Fallout 4 a
    voice NOTE is a holotape.
    See: docs/commentary/script_convert.md#script-type-property-binding
    """
    ptype = record_type_to_papyrus(rtype)
    if (ptype == 'Book' and xref
            and fid in getattr(xref, 'enchanted_books', ())):
        return 'Scroll'
    if ptype == 'Book' and is_fallout4() and xref and fid in getattr(xref, 'voice_notes', ()):
        return 'Holotape'
    return ptype


def script_type_binds(xref, ptype: str, fid: str) -> bool:
    """Whether an attached script class may stand in for `ptype` HERE.

    See: docs/commentary/script_convert.md#script-type-property-binding
    """
    if script_type_may_override(ptype):
        return True
    return (xref.record_type.get(fid, '') in ('ACTI', 'LIGH')
            and bool(xref.unique_placed_ref(fid)))


def unplaced_person(xref, fid: str, rtype: str) -> bool:
    """Whether `fid` is a base no single placed person stands for (Fallout 4).
    See: docs/commentary/script_convert.md#unplaced-people
    """
    return (is_fallout4() and rtype in ('NPC_', 'CREA') and fid != PLAYER_BASE_FORMID
            and not xref.unique_placed_ref(fid))


def record_property_type(conv, fid: str, canon_edid: str) -> str:
    """Property type for record `fid`: its attached script class when that binds, else its record type; the base type
    for a name a GetIsID tests (base_operands) or an unplaced_person.

    The script is found by the CANONICAL EditorID, so a leading-digit record
    named by its stripped spelling still gets its class.  Base objects
    (Armor/Weapon/...) keep the record type: the VM will not bind an
    ObjectReference-derived class to one, except a unique-placed ACTI/LIGH.
    See: docs/commentary/script_convert.md#script-type-property-binding
    """
    rtype = conv.xref.record_type.get(fid, '')
    if safe_property_name(canon_edid) in conv.sc.base_operands or unplaced_person(conv.xref, fid, rtype):
        return _record_type_to_base_papyrus(rtype)
    ptype = papyrus_type_for(conv.xref, fid, rtype)
    script_type = conv.xref.get_record_script_type(canon_edid)
    return script_type if script_type and script_type_binds(conv.xref, ptype, fid) else ptype


def record_formid(conv, name: str) -> tuple:
    """(FormID, the EditorID it was found under) of the record `name` names; ('', name) when none does.

    A leading-digit EditorID arrives stripped (no Papyrus name starts with a digit), and a stale source
    spelling is recovered from the record's SCRO table (register_scro_alias_pool).
    """
    low = name.lower()
    fid = conv.xref.edid_to_formid.get(low, '') or digit_stripped_formid(conv.xref, low)
    alias = '' if fid else conv._scro_alias_for(name)
    if alias:
        name, fid = alias, conv.xref.edid_to_formid.get(alias.lower(), '')
    return fid, name


def record_property(conv, name: str) -> str:
    """The property for the record `name` names, registered with its type; '' when no record has that name.

    A more specific type already registered (an Actor from an actor-only call) is never downgraded to a
    generic ObjectReference.
    """
    fid, name = record_formid(conv, name)
    if not fid:
        return ''
    canon = conv.xref.formid_to_edid.get(fid, name)
    ptype = record_property_type(conv, fid, canon)
    safe = safe_property_name(canon)
    current, generic = conv.sc.property_refs.get(safe, ''), ('', 'ObjectReference')
    if not current or ptype not in generic or current in generic:
        conv.sc.property_refs[safe] = ptype
    return safe


def _record(conv, expr: str):
    """A record the plugin defines, as a typed property.  None if unknown."""
    xref = conv.xref
    if xref is None:
        return None
    unnamed = conv.unnamed_ref_property(expr)
    if unnamed:
        return unnamed

    if is_form_id(expr):
        expr = xref.formid_to_edid.get(expr.upper().zfill(8), '') or expr

    fid, expr = record_formid(conv, expr)
    if not fid:
        return None

    # Key the property on the CANONICAL EditorID, not the spelling this script
    # happened to use.  TES4 name lookup is case-insensitive, so keying on the
    # local spelling created a SECOND entry differing only in case -- and since
    # Papyrus is also case-insensitive the two declarations collided, the
    # caller's type lost, and the call became "undefined function".
    canon = xref.formid_to_edid.get(fid, expr)
    safe = safe_property_name(canon)
    ptype = conv.sc.property_refs[safe] = record_property_type(conv, fid, canon)
    return conv._global_read(safe) if ptype == 'GlobalVariable' else safe
