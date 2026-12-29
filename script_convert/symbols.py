"""Symbol tables for script conversion: what a name IS, resolved once.

The text pipeline answers "what type is this name?" by pattern-matching
emitted Papyrus, twice over, AFTER every script has been written:

  * `pipeline._fix_udf_call_arg_types` re-reads the whole output tree to find
    `Function TES4Call(...)` headers, because "signatures are only known once
    every script has been converted";
  * `pipeline._comment_undeclared_identifiers` re-reads it again to find which
    names a script declared, so it can comment out the ones it did not.

Both are rebuilding a symbol table by grepping generated files.  This module
holds the same facts directly:

  * `ScriptSymbols` -- one script's declarations, inferred property types and
    (if it is an OBSE user function) its parameter signature;

It also carries the six values the pipeline currently injects as MUTABLE
CLASS ATTRIBUTES on ScriptConverter (`say_durations`, `say_topics`,
`topic_unlock_globals`, `message_menus`, `chargen_menus`, `music_cues`) --
a hidden global channel that appears in no function signature and forces a
unit test to do global setup before it can convert a single line.

Nothing here converts anything; it only answers questions about names.
"""

from __future__ import annotations

import os

from script_convert.source import nodes as N

from dataclasses import dataclass, field

from fo4_import.cleanroom import SCRIPTS as CLEANROOM_SCRIPTS
from fo4_import.spike.type_tests import WEAPON_SLOT, equipped_slot
from script_convert import command_rows_fallout4 as _fo4_rows
from script_convert.target import is_fallout4
from script_convert.topic_lookup import topic_property

from script_convert.constants import (
    AXIS_COMMANDS, KIND_TESTS, KNOWN_GLOBALS, NUMERIC_RANK, RETURN_TYPES,
    _BASE_OBJECT_PAPYRUS, is_generated_script_type, is_player,
    _FORM_RETURNING,
)
from script_convert.command_rows import (
    ACTOR, ACTOR_ARG_FUNCTIONS, ACTOR_ONLY_FUNCTIONS, AV, COMMAND_ROWS, MAP,
    OBJREF, OBJREF_SHARED_FUNCTIONS,
)

#: The static_scripts/ classes the converted games ship (each target's folder too) and Cleanroom UI's, lowercase.
STATIC_SCRIPT_CLASSES = frozenset(name[:-4].lower() for _, _, names in os.walk(
    os.path.join(os.path.dirname(__file__), 'static_scripts')) for name in names if name.endswith('.psc')) | frozenset(
    name.lower() for name in CLEANROOM_SCRIPTS)

#: Names a script may use undeclared: Papyrus globals, keywords, event parameters, the static scripts.
IMPLICIT_NAMES = STATIC_SCRIPT_CLASSES | frozenset({
    'game', 'debug', 'utility', 'self', 'parent', 'math', 'input',
    # `weather` is the CLASS in `Weather.ReleaseOverride()`, not a variable.
    'weather',
    'akspeakerref', 'akactionref', 'aktarget', 'akcaster', 'akaggressor',
    'akkiller', 'akactor', 'akitem', 'aksource', 'akrefself',
    'form', 'true', 'false', 'none',
})


#: Numeric types, widest first.  Arithmetic over a mixed expression takes the
#: widest operand's type, exactly as Papyrus does.


def type_of_expr(node, lookup) -> str:
    """Papyrus type of an expression NODE, or '' when nothing says.

    Read from the tree: a name inside a string is no variable, and arithmetic
    is typed by its operands (`Int / Int` is Int, as in TES4). `lookup(name)
    -> str` gives a bare name's type (the converter's `type_of`: locals,
    properties, remote members).
    """
    if isinstance(node, N.Literal):
        return 'String' if node.is_string else ('Float' if '.' in node.text else 'Int')
    if isinstance(node, N.Ident):
        return _ident_type(node, lookup)
    if isinstance(node, N.Member):
        return lookup(f'{_bare(node.owner)}.{node.name}') or command_return_type(node.name)
    if isinstance(node, N.Call):
        return _call_type(node, lookup)
    if isinstance(node, N.Unary):
        return 'Bool' if node.op == '!' else type_of_expr(node.operand, lookup)
    if isinstance(node, N.BinOp):
        return _binop_type(node, lookup)
    return node.ptype if isinstance(node, N.Raw) else ''


def _ident_type(node, lookup) -> str:
    """A bare name's type: a declared variable's, else a zero-argument command's (the emitter's order).

    A GlobalVariable read emits `X.GetValue()`, which Papyrus types Float even
    for a global holding whole numbers; TES4 wrote it as a bare name (`set d to
    GameDaysPassed + 2`), and typing it Int lost the cast on assignment to a `short`.
    """
    declared = lookup(node.name)
    if declared == 'GlobalVariable' or node.name.lower() in KNOWN_GLOBALS:
        return 'Float'
    return declared or command_return_type(node.name)


def command_return_type(name: str) -> str:
    """The Papyrus type TES4 command `name` returns, or ''."""
    low = name.lower()
    if is_fallout4() and low in _fo4_rows.BOOL_VALUED:
        return 'Bool'
    return RETURN_TYPES.get(low) or RETURN_TYPES.get(_papyrus_name(low), '')


def _call_type(node, lookup) -> str:
    """A call's return type: command_return_type, the axis folded in (`GetAngle Z` is Papyrus `GetAngleZ`),
    Float for a global's read (`GetGlobalValue <g>` is `<g>.GetValue()`), or a user function's own (`lookup`)."""
    low = node.name.lower()
    if low == 'eval' and len(node.args) == 1:
        return type_of_expr(node.args[0], lookup)
    if low == 'call':
        return lookup(f'{_bare(node.args[0])}.TES4Call') or '' if node.args else ''
    hit = _equipped_type(node) or _setting_type(node) or command_return_type(low)
    axis = _bare(node.args[0]).strip().lower() if not hit and low in AXIS_COMMANDS and node.args else ''
    if axis in ('x', 'y', 'z'):
        return RETURN_TYPES.get(AXIS_COMMANDS[low] + axis, '')
    if not hit and low in ('getglobalvalue', 'getglobal'):
        return 'Float'
    return hit or ''


def _equipped_type(node) -> str:
    """Armor for FNV GetEquippedObject of a non-weapon slot on Fallout 4.
    See: docs/fork/fo4_perks.md#biped-slots
    """
    named = node.args and node.name.lower() == 'getequippedobject' and isinstance(node.args[0], N.Literal)
    slot = equipped_slot(node.args[0].text) if named else None
    return 'Armor' if is_fallout4() and slot not in (None, WEAPON_SLOT) else ''


def _setting_type(node) -> str:
    """The type of a game setting read by name, from the name's first letter as its emitter goes by; else ''."""
    if node.name.lower() not in ('getgamesetting', 'getgs') or not node.args:
        return ''
    name = getattr(node.args[0], 'text', '') or _bare(node.args[0])
    return {'i': 'Int', 's': 'String'}.get(name.strip('"')[:1], 'Float')


def _binop_type(node, lookup) -> str:
    """A comparison or logic operator is Bool; arithmetic takes its widest numeric operand's type (NUMERIC_RANK)."""
    if node.op in ('==', '!=', '>', '<', '>=', '<=', '&&', '||', '<>'):
        return 'Bool'
    left, right = type_of_expr(node.left, lookup), type_of_expr(node.right, lookup)
    return next((rank for rank in NUMERIC_RANK if rank in (left, right)), left or right)


#: Commands whose first argument is a quest, or a placed reference: what a `ref` holding some form must then be.
_FIRST_ARGUMENT = {
    **dict.fromkeys(('setstage', 'getstage', 'getstagedone', 'startquest', 'stopquest', 'getquestrunning', 'getqr',
                     'completequest', 'isquestcompleted', 'getquestcompleted', 'getqc', 'setobjectivedisplayed',
                     'setobjectivecompleted', 'setobjectivefailed', 'getobjectivedisplayed', 'getobjectivecompleted',
                     'getobjectivefailed', 'forceactivequest', 'completeallobjectives'), 'Quest'),
    **dict.fromkeys(('moveto', 'movetomarker'), 'ObjectReference')}


@dataclass
class VarUsage:
    """How one TES4 `ref` variable is actually USED, read off the parse tree.

    TES4 had a single `ref` type for references, base forms and (routinely)
    plain integer flags, so the declared type says nothing and the SCRIPT'S
    OWN USE has to decide.  The text pipeline answered this by grepping its
    own emitted Papyrus for `var.method(`, `var == None` and `(var` -- which
    cannot tell a real use from the same letters inside a string literal, and
    which had to run AFTER emission, when the declaration it wants to change
    is already written.

    Reading the tree answers it before a line exists, and answers it exactly.
    """

    #: Assigned an integer literal (`set myRef to 0`) -- the flag idiom.
    int_assign: bool = False
    #: Assigned anything reference-shaped, including another ref variable.
    ref_assign: bool = False
    #: Used AS a reference: a method receiver, or compared against one.
    ref_usage: bool = False
    #: Used as the receiver of an ObjectReference-specific command (e.g. GetParentWorldspace).
    objref_receiver: bool = False
    #: Called through with an ACTOR-ONLY command (`x.EvaluatePackage`), so the
    #: variable must be declared Actor -- an ObjectReference does not carry
    #: those methods and the assignment into it needs an `as Actor` cast that
    #: only a declared Actor triggers.
    actor_usage: bool = False
    #: Narrowest Papyrus type assigned from a typed call, when there is one
    #: (`set r to GetBaseObject` makes it a Form, never an ObjectReference).
    form_type: str = ''
    #: The kinds the commands it is the first argument of take (_FIRST_ARGUMENT).
    given: set = field(default_factory=set)
    #: The record kinds the commands it is an argument of take (their rows' types).
    taken: set = field(default_factory=set)
    #: Every value assigned to this variable, as parse nodes.  A caller that
    #: needs cross-ref data the symbol table does not hold -- what RECORD a
    #: name refers to, so a `ref` only ever holding SPEL records is declared
    #: `Spell` -- resolves these itself rather than re-reading the output.
    assigned: list = field(default_factory=list)
    #: Identifier names this variable is compared against with `==` / `!=`.
    compared: list = field(default_factory=list)

    @property
    def is_int_flag(self) -> bool:
        """Is this `ref` really an Int the script never uses as a reference?"""
        return self.int_assign and not self.ref_assign and not self.ref_usage


def _mark_receiver(usage: dict, expr, method: str) -> None:
    """Mark `expr` as a reference (and objref/actor when `method` requires one) if tracked."""
    entry = usage.get(_bare(expr).lower())
    if entry is None:
        return
    entry.ref_usage = True
    row = COMMAND_ROWS.get(method.lower())
    if row is not None and row.subj in (OBJREF, ACTOR, AV):
        entry.objref_receiver = True
    if needs_actor(method):
        entry.actor_usage = True


def _row_types(name: str) -> dict:
    """The record kinds command `name` takes on the target: {argument: Papyrus type}."""
    row = _fo4_rows.target_row(COMMAND_ROWS.get(name))
    return row.types if row is not None else {}


def _note_ref_usage(usage: dict, node) -> None:
    """Mark every tracked variable this AST node uses as a reference, actor or comparison operand."""
    if isinstance(node, N.Member):
        _mark_receiver(usage, node.owner, node.name)
        return
    if isinstance(node, N.Call):
        if node.receiver is not None:
            _mark_receiver(usage, node.receiver, node.name)
        actor_arg = node.name.lower() in ACTOR_ARG_FUNCTIONS
        first = usage.get(_bare(node.args[0]).lower()) if node.args else None
        if first is not None and node.name.lower() in _FIRST_ARGUMENT:
            first.given.add(_FIRST_ARGUMENT[node.name.lower()])
        types = _row_types(node.name.lower())
        for i, arg in enumerate(node.args):
            entry = usage.get(arg.name.lower()) if isinstance(arg, N.Ident) else None
            if entry is not None:
                entry.ref_usage = True
                entry.actor_usage |= actor_arg
                entry.taken.add(types.get(i, 'Form'))
        return
    if not (isinstance(node, N.BinOp) and node.op in ('==', '!=')):
        return
    for side, other in ((node.left, node.right), (node.right, node.left)):
        if isinstance(side, N.Ident) and isinstance(other, N.Ident):
            entry = usage.get(side.name.lower())
            if entry is None:
                continue
            if other.name.lower() in ('none', 'player'):
                entry.ref_usage = True
            else:
                entry.compared.append(other.name)


def _note_all_usage(usage: dict, node) -> None:
    """Note every reference use in expression `node` and its children."""
    for sub in N.walk_expr(node):
        _note_ref_usage(usage, sub)


def _walk_usage(usage: dict, body, lookup) -> None:
    """Walk statement list `body`, classifying assignments and VarDecl initializers into `usage`."""
    for st in body:
        if isinstance(st, N.Assign):
            entry = usage.get(_bare(st.target).lower())
            if entry is not None:
                _classify_assignment(entry, st.value, lookup)
            _note_all_usage(usage, st.value)
        elif isinstance(st, N.VarDecl) and st.value is not None:
            entry = usage.get(st.name.lower())
            if entry is not None:
                _classify_assignment(entry, st.value, lookup)
            _note_all_usage(usage, st.value)
        else:
            for attr in ('expr', 'cond', 'value'):
                _note_all_usage(usage, getattr(st, attr, None))
        for attr in ('body', 'orelse'):
            _walk_usage(usage, getattr(st, attr, None) or (), lookup)
        for cond, branch, *_ in getattr(st, 'elifs', None) or ():
            _note_all_usage(usage, cond)
            _walk_usage(usage, branch, lookup)


def scan_var_usage(stmts, names, lookup):
    """`{lowercase name: VarUsage}` for every name in `names`, over `stmts`."""
    usage = {n.lower(): VarUsage() for n in names}
    _walk_usage(usage, stmts, lookup)
    return usage


def _names_a_typed_call(value) -> bool:
    """Is this value a CALL to one of the narrow-return commands?

    TES4 writes a zero-argument command as a bare word, so `set r to
    GetBaseObject` parses as an `Ident` and `ref.GetBaseObject` as a `Member`
    -- neither is a `Call` node, though all three are calls.  The test is
    whether the NAME is one, not what the parser had to shape it as.
    """
    if not isinstance(value, (N.Call, N.Member, N.Ident)):
        return False
    low = value.name.lower()
    # Resolve the alias too: `_FORM_RETURNING` is keyed by the PAPYRUS name,
    # and TES4 reaches it under others -- `GetEquippedObject` is Skyrim's
    # `GetEquippedWeapon`, so testing the authored spelling alone missed it
    # and the variable stayed ObjectReference.
    return low in _FORM_RETURNING or _papyrus_name(low) in _FORM_RETURNING


def _returns_base_form(value, vtype: str) -> bool:
    """Is `value` a user function's call whose result `vtype` no reference holds?"""
    called = isinstance(value, N.Call) and value.name.lower() == 'call'
    return called and bool(vtype) and not fits_reference(vtype)


def _classify_assignment(usage, value, lookup):
    """Record what one assignment says about the variable's real type: a number (a literal, `y + 1`, a
    numeric call such as `GetItemCount`) is the TES4 `ref`-as-Int idiom; a typed call or record otherwise.
    See: docs/fork/fo4_script_compile.md#ref-from-call
    """
    usage.assigned.append(value)
    vtype = type_of_expr(value, lookup)
    if vtype in ('Int', 'Float'):
        usage.int_assign = True
        return
    if _names_a_typed_call(value) and vtype in _FORM_RETURNING.values() or _returns_base_form(value, vtype):
        usage.form_type = vtype if usage.form_type in ('', vtype) else 'Form'
    elif (isinstance(value, N.Index) or (isinstance(value, N.Unary) and value.op == '*')) and not usage.form_type:
        usage.form_type = 'Form'
    elif isinstance(value, N.Ident) and vtype not in ('', 'Form', 'Int', 'Float', 'Bool', 'String'):
        if not fits_reference(vtype):
            usage.form_type = 'Form'
    usage.ref_assign = True


def fits_reference(ptype: str) -> bool:
    """Whether an ObjectReference variable can hold a `ptype` value.
    See: docs/fork/fo4_script_compile.md#ref-widening
    """
    return ptype in ('ObjectReference', 'Actor') or is_generated_script_type(ptype)


def _papyrus_name(tes4_name: str) -> str:
    """The Papyrus name a TES4 command converts to, lowercased.

    `RETURN_TYPES` is keyed by the PAPYRUS name so that TES4's aliases cost
    nothing: `getav`, `getactorvalue` and `getbaseav` all resolve through the
    one row that already lists them, instead of every alias being repeated
    here to be kept in sync by hand.
    """
    row = COMMAND_ROWS.get(tes4_name)
    name = row.emit if row is not None and row.subj == MAP else None
    if not name:
        return ''
    # A mapped name may be QUALIFIED (`Utility.RandomFloat`, `Game.GetPlayer`).
    # RETURN_TYPES is keyed by the bare method, since that is what a receiver
    # call reaches it as, so the class prefix comes off: without this,
    # `rand 1 5` -> `Utility.RandomFloat(1, 5)` looked untyped and lost the
    # `as Int` on assignment to a TES4 `short`.
    return name.lower().rsplit('.', 1)[-1]


def _bare(node) -> str:
    """Source spelling of a name-like node, for a dotted lookup."""
    if isinstance(node, N.Ident):
        return node.name
    if isinstance(node, N.Member):
        return f'{_bare(node.owner)}.{node.name}'
    return node.text if isinstance(node, N.Raw) else ''


def _assigned_kinds(use: VarUsage, record_type_of) -> set:
    """Distinct non-empty base-record Papyrus types assigned directly to `use`."""
    kinds = {(_assigned_type(v.name, record_type_of) if v.name.lower() != 'none' else '')
             if isinstance(v, N.Ident) else '' for v in use.assigned}
    kinds.discard('')
    return kinds


def _holds_other_kinds(use: VarUsage, record_type_of) -> bool:
    """Whether a variable typed by a call's base record is also a reference, or is set to another kind of record."""
    if fits_reference(use.form_type):
        return False
    return use.objref_receiver or any(not fits_reference(kind) and kind != use.form_type
                                      for kind in _assigned_kinds(use, record_type_of))


def _one_kind(use: VarUsage, only: str) -> str:
    """`only`, all it is set to, or Form when a command takes another kind."""
    if not fits_reference(only) and use.taken - {only, 'Form', 'ObjectReference', 'Actor'}:
        return 'Form'
    return only if only != 'ObjectReference' else ''


def _resolve_one_ref(use: VarUsage, record_type_of) -> str:
    """Resolved Papyrus type for one `ref` variable's `VarUsage`, or '' if unchanged."""
    if use.is_int_flag:
        return 'Int'
    if use.form_type and use.form_type != 'Form':
        return 'Form' if _holds_other_kinds(use, record_type_of) else use.form_type
    if use.actor_usage:
        return 'Actor'
    kinds = _assigned_kinds(use, record_type_of)
    if use.form_type and len(use.given) == 1 and not kinds:
        return next(iter(use.given))
    if use.int_assign:
        return use.form_type or _mixed_record_type(use, record_type_of)
    if not kinds:
        if use.form_type:
            return use.form_type
        return 'Form' if _compared_base_form(use, record_type_of) else ''
    if len(kinds) == 1:
        return _one_kind(use, next(iter(kinds)))
    if all(k in _BASE_OBJECT_PAPYRUS for k in kinds):
        return 'Form'
    return use.form_type


def kind_tested(exprs) -> set:
    """The variables in `exprs` whose kind is asked for: `x.GetType`, `GetType x`.
    See: docs/fork/fo4_script_compile.md#actor-locals"""
    asked = [e for e in exprs if e.called in KIND_TESTS]
    named = [getattr(e, 'receiver', None) or getattr(e, 'owner', None) or next(iter(getattr(e, 'args', ())), None)
             for e in asked]
    return {getattr(node, 'name', '').lower() for node in named}


def resolve_ref_types(stmts, ref_vars, lookup, record_type_of):
    """Final Papyrus type for every TES4 `ref` variable, decided from the parse tree before emission.

    `record_type_of(name) -> str` gives the Papyrus type of the base record `name` refers to, or ''.
    Returns `{lowercase name: Papyrus type}` for variables whose type changes from ObjectReference.
    """
    usage = scan_var_usage(stmts, ref_vars, lookup)
    for low in kind_tested(N.walk_exprs_in(stmts)) & set(usage):
        usage[low].actor_usage = False
    out = {low: resolved for low, use in usage.items() if (resolved := _resolve_one_ref(use, record_type_of))}
    return _copied_types(usage, out)


def _compared_base_form(use: VarUsage, record_type_of) -> bool:
    """True when `use` compares against a non-ObjectReference base record."""
    return any((rtype := _assigned_type(name, record_type_of)) and not fits_reference(rtype)
               for name in use.compared)


def _assigned_type(name: str, record_type_of) -> str:
    """The type a `ref` set to `name` holds: the player is an Actor.
    See: docs/fork/fo4_script_compile.md#ref-widening
    """
    return 'Actor' if is_player(name) else record_type_of(name)


def _copied_types(usage: dict, out: dict) -> dict:
    """`out` with each undecided variable assigned only other variables (or None) taking their one decided type.
    See: docs/commentary/script_convert.md#ref-copied-type
    """
    changed = True
    while changed:
        changed = False
        for low, use in usage.items():
            names = {v.name.lower() for v in use.assigned if isinstance(v, N.Ident)} - {'none'}
            whole = all(isinstance(v, N.Ident) for v in use.assigned)
            types = {out[n] for n in names if n in out}
            if low not in out and whole and names and names <= out.keys() and len(types) == 1:
                out[low], changed = types.pop(), True
    return out


def _mixed_record_type(use, record_type_of) -> str:
    """`Form` when an int-assigned `ref` ALSO holds base records, else ''.

    TES4's clear idiom (`let r := 0`) sits in the same variable as a real base
    record, and Papyrus accepts neither in the other's declared type: an Armor
    will not go into an ObjectReference, and 0 will not go into an Armor.
    `Form` is the one handle that takes every record, so the mixture widens
    rather than narrowing to the record's own class.
    """
    for value in use.assigned:
        rtype = _assigned_type(value.name, record_type_of) if isinstance(value, N.Ident) else ''
        if rtype and not fits_reference(rtype):
            return 'Form'
    return ''


def needs_actor(name: str) -> bool:
    """Does calling `name` on a receiver require that receiver to be an Actor?

    Two authorities agree on this and both are consulted: the
    `ACTOR_ONLY_FUNCTIONS` census, and the command row's own `subj` -- a row
    written `Cmd(..., ACTOR)` or `Cmd(..., AV)` says so by construction, which
    keeps the answer correct for every command added since the census.

    A name in `OBJREF_SHARED_FUNCTIONS` says nothing about its receiver, and an
    ALIAS is consulted under the name it maps to as well.
    See: docs/commentary/script_convert.md#commands-that-must-not-promote
    """
    low = name.lower()
    if low in OBJREF_SHARED_FUNCTIONS:
        return False
    if low in ACTOR_ONLY_FUNCTIONS:
        return True
    row = COMMAND_ROWS.get(low)
    if row is None:
        return False
    if row.subj in (ACTOR, AV):
        return True
    return row.subj == MAP and row.emit.lower() in ACTOR_ONLY_FUNCTIONS


def property_declarations(property_refs, declared) -> list:
    """`Type Property Name Auto` lines for a script's external references.

    `declared` is the set of names already taken by variables, updated in
    place so a caller can keep adding to it.

    Two EditorID spellings differing only in case are ONE Papyrus property, so
    they merge -- and the SPECIFIC type wins over the generic `Quest`, which is
    what `_preload_scro_refs` assigns before the converter learns the script
    type.  Declaring the generic one instead made every cross-script variable
    read through it fail to compile.
    """
    from script_convert.constants import safe_property_name

    merged = {}
    for pname, ptype in sorted(property_refs.items()):
        key = safe_property_name(pname).lower()
        known = merged.get(key)
        if known is None or (known[1] == 'Quest' and ptype != 'Quest'):
            merged[key] = (pname, ptype)

    out = []
    for pname, ptype in sorted(merged.values(), key=lambda x: x[0].lower()):
        safe = safe_property_name(pname)
        if safe.lower() in declared:
            continue
        declared.add(safe.lower())
        out.append(form_property(ptype, safe))
    return out


def form_property(ptype: str, name: str) -> str:
    """`Type Property Name Auto`, `Auto Const` for a Fallout 4 form, a lookup (topic_lookup) for a Fallout 4 topic.
    See: docs/fork/fo4_pipeline.md#const-properties
    """
    if is_fallout4() and ptype == 'Topic':
        return topic_property(name)
    const = is_fallout4() and ptype not in ('Int', 'Float', 'Bool', 'String')
    return '%s Property %s Auto%s' % (ptype, name, ' Const' if const else '')
