"""FOSE, xNVSE and JIP LN command handlers on Fallout 4.

Pure Papyrus / FO4 native commands sit in `command_rows_fallout4.py`; commands whose Papyrus depends on the
script's name, active plugin, optional arguments, variadic folding or hex-literal folding live here and call
`F3NV_Extender` (`F3NV.dll`, `extender.cpp` / `auxvar.cpp`) or `TES4Polyfill`.
See: docs/fork/nvse_script_language.md
"""

import dataclasses
import re

from script_convert.constants import (is_generated_script_type, papyrus_quoted, papyrus_script_name,
                                      safe_property_name)
from script_convert.emit.expr import is_bool_valued
from script_convert.nvse_falloutnv import as_form_list, format_text, format_values, shown_text
from script_convert.message_format import as_text, without_art
from script_convert.named_records import ACTORS, named_call, numbered_call, own_plugin, placed_actor
from script_convert.record_names import active_plugins
from script_convert.symbols import fits_reference, type_of_expr
from script_convert.source import nodes as N
from script_convert.source.parser import split_param_names
from script_convert.target import SCRIPT_PACKAGES_PROPERTY, SCRIPT_PACKAGES_SCRIPT, is_fallout4

#: A literal hex FormID string accepted by JIP GetFormFromMod ("0055BB", "0x0055BB", "010055BB").
_HEX_LITERAL = re.compile(r'^(?:0[xX])?[0-9a-fA-F]{1,8}$')
#: JIP INI command name -> (F3NV_Extender function name, minimum argument count).
_INI_FUNCS = {
    'getinifloat': ('GetINIFloat', 1),
    'getinistring': ('GetINIString', 1),
    'setinifloat': ('SetINIFloat', 2),
    'setinistring': ('SetINIString', 2),
}
#: ShowOff's cached reads, which may give a default -> F3NV_Extender's function without one, its type.
_INI_DEFAULT_FUNCS = {
    **dict.fromkeys(('getinifloat_cached', 'getinifloatordefault', 'getinifloatordefault_cached',
                     'getinifloatorcreate_cached'), ('GetINIFloat', 'Float')),
    **dict.fromkeys(('getinistring_cached', 'getinistringordefault', 'getinistringordefault_cached',
                     'getinistringorcreate_cached'), ('GetINIString', 'String')),
}
#: ShowOff's commands on its cache of INI files, which we do not have.
_INI_CACHE = ('closefileso', 'savecachedinifile', 'reloadinicache')
#: xNVSE GetWeapon* -> GetWeaponFloat trait index (extender_traits.cpp).
_WEAP_FLOAT_GET = {
    'getweaponreach': 0, 'getweaponminrange': 1, 'getweaponmaxrange': 2,
    'getweaponfirerate': 3, 'getweaponanimmult': 3, 'getweaponanimattackmult': 3,
    'getweaponanimreloadtime': 4, 'getweaponactionpoints': 5, 'getweaponcritchance': 6,
    'getweaponfiredelaymin': 7, 'getweaponfiredelaymax': 7, 'getweaponsemiautofiredelay': 7,
    'getweaponcliprounds': 10, 'getweaponnumprojectiles': 12, 'getweaponflags1': 13,
    'getweaponisautomatic': 14, 'getweaponhasscope': 15, 'getweaponrumbleleftmotor': 16,
    'getweaponrumblerightmotor': 17, 'getweaponrumbleduration': 18, 'getweaponrumblewavelength': 19,
    'getweapontype': 20,
}
#: xNVSE SetWeapon* -> SetWeaponFloat trait index (extender_traits.cpp).
_WEAP_FLOAT_SET = {
    'setweaponreach': 0, 'setweaponminrange': 1, 'setweaponmaxrange': 2,
    'setweaponfirerate': 3, 'setweaponanimmult': 3, 'setweaponanimattackmult': 3,
    'setweaponactionpoints': 5, 'setweaponcritchance': 6, 'setweaponsemiautofiredelay': 7,
    'setweaponcliprounds': 10, 'setweaponnumprojectiles': 12, 'setweaponflags1': 13,
    'setweaponisautomatic': 14, 'setweaponrumbleleftmotor': 16, 'setweaponrumblerightmotor': 17,
    'setweaponrumbleduration': 18, 'setweaponrumblewavelength': 19,
}
#: xNVSE Get/SetWeaponAmmo and Get/SetWeaponProjectile -> (is_set, trait index).
_WEAP_FORM_OPS = {
    'getweaponammo': (False, 0), 'setweaponammo': (True, 0),
    'getweaponprojectile': (False, 1), 'setweaponprojectile': (True, 1),
}
#: xNVSE Get/SetArmor* and Get/SetEquipmentBipedMask -> (is_set, GetArmorInt/SetArmorInt trait index).
_ARMOR_INT_OPS = {
    'getarmorar': (False, 0), 'setarmorar': (True, 0),
    'getarmordt': (False, 0), 'setarmordt': (True, 0),
    'getarmoreffectivedr': (False, 0), 'getarmoreffectivedt': (False, 0),
    'getequipmentbipedmask': (False, 1), 'setequipmentbipedmask': (True, 1),
    'getarmorclass': (False, 2), 'setarmorclass': (True, 2),
    'gethealth': (False, 3), 'sethealth': (True, 3),
}
#: JIP SetCellFlag's bit for a public cell, the one a mod changes (Fallout 4: Cell.SetPublic).
_PUBLIC_CELL = '5'
#: Records SetQuestObject marks whose flag FO4 has no use for (an actor's update priority): the call stays a note.
_QUEST_ACTORS = ('NPC_', 'CREA')
#: Form flags helpers -> (FormFlags op, needs_value_arg).
_FORM_FLAG_OPS = {
    'getflagslow': (0, False), 'getflagshigh': (1, False),
    'setflagslow': (2, True), 'setflagshigh': (3, True),
    'getformflag': (6, True), 'ispersistent': (6, False),
}
#: Papyrus types of the variables GetRefVariable reads as no form.
_PLAIN_KINDS = frozenset(('Bool', 'Float', 'Int'))
#: Commands that name a base record: `<command> "name" [form]`, without a form the receiver's own.
_SET_NAMES = ('setname', 'lnsetname', 'setfullnamealt', 'setactorfullnamealt')
#: JIP AuxVar command (full + alias) -> (F3NV_Extender name, value args before idx, default idx or None).
_AUXVAR_SPECS = {
    'auxiliaryvariablegetsize': ('AuxVarSize', 0, None), 'auxvarsize': ('AuxVarSize', 0, None),
    'auxiliaryvariablegettype': ('AuxVarType', 0, '0'), 'auxvartype': ('AuxVarType', 0, '0'),
    'auxiliaryvariablegetfloat': ('AuxVarGetFlt', 0, '0'), 'auxvargetflt': ('AuxVarGetFlt', 0, '0'),
    'auxiliaryvariablegetref': ('AuxVarGetRef', 0, '0'), 'auxvargetref': ('AuxVarGetRef', 0, '0'),
    'auxiliaryvariablegetstring': ('AuxVarGetStr', 0, '0'), 'auxvargetstr': ('AuxVarGetStr', 0, '0'),
    'auxiliaryvariablesetfloat': ('AuxVarSetFlt', 1, '0'), 'auxvarsetflt': ('AuxVarSetFlt', 1, '0'),
    'auxiliaryvariablesetref': ('AuxVarSetRef', 1, '0'), 'auxvarsetref': ('AuxVarSetRef', 1, '0'),
    'auxiliaryvariablesetstring': ('AuxVarSetStr', 1, '0'), 'auxvarsetstr': ('AuxVarSetStr', 1, '0'),
    'auxiliaryvariableerase': ('AuxVarErase', 0, '-1'), 'auxvarerase': ('AuxVarErase', 0, '-1'),
    'auxiliaryvariableeraseall': ('AuxVarEraseAll', -1, None), 'auxvareraseall': ('AuxVarEraseAll', -1, None),
}
#: JIP RefMap command (full + alias) -> (F3NV_Extender name, value args, takes optional subject form).
_REFMAP_SPECS = {
    'refmaparraygetsize': ('RefMapSize', 0, False), 'refmapsize': ('RefMapSize', 0, False),
    'refmaparraygettype': ('RefMapGetType', 0, True), 'refmapgettype': ('RefMapGetType', 0, True),
    'refmaparraygetfloat': ('RefMapGetFlt', 0, True), 'refmapgetflt': ('RefMapGetFlt', 0, True),
    'refmaparraygetref': ('RefMapGetRef', 0, True), 'refmapgetref': ('RefMapGetRef', 0, True),
    'refmaparraygetstring': ('RefMapGetStr', 0, True), 'refmapgetstr': ('RefMapGetStr', 0, True),
    'refmaparraysetfloat': ('RefMapSetFlt', 1, True), 'refmapsetflt': ('RefMapSetFlt', 1, True),
    'refmaparraysetref': ('RefMapSetRef', 1, True), 'refmapsetref': ('RefMapSetRef', 1, True),
    'refmaparraysetstring': ('RefMapSetStr', 1, True), 'refmapsetstr': ('RefMapSetStr', 1, True),
    'refmaparrayerase': ('RefMapErase', 0, True), 'refmaperase': ('RefMapErase', 0, True),
    'refmaparraydestroy': ('RefMapDestroy', 0, False), 'refmapdestroy': ('RefMapDestroy', 0, False),
    'refmaparraygetfirst': ('RefMapFirst', 0, False), 'refmapfirst': ('RefMapFirst', 0, False),
    'refmaparraygetnext': ('RefMapNext', 0, False), 'refmapnext': ('RefMapNext', 0, False),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _plugin_literal() -> str:
    """Papyrus literal for the active plugin, or '""' outside a build."""
    plugins = active_plugins()
    return papyrus_quoted(plugins[-1]) if plugins else '""'


def _bool_arg(call, index: int, default: str = 'false') -> str:
    """Argument `index` as a Papyrus Bool expression, `default` when absent."""
    if len(call) <= index:
        return default
    raw = call.source(index).strip()
    if raw.lstrip('-').replace('.', '', 1).isdigit():
        return 'true' if float(raw) else 'false'
    return f'({call.arg(index)} != 0)'


def _is_expression(source: str) -> bool:
    """Whether an argument is a call or an array's element, not a name."""
    return '(' in source or '[' in source


def list_arg(ctx, call, index: int) -> str:
    """Argument `index` as a FormList: a variable (cast when typed Form), a declared FormList property, or None."""
    src = call.source(index, '').strip()
    if not src:
        return 'None'
    if ctx.sc.var_types.get(src.lower()) or _is_expression(src):
        return as_form_list(ctx, call.args[index], call.arg(index))
    prop = safe_property_name(src)
    ctx.sc.property_refs.setdefault(prop, 'FormList')
    return prop


def _subject_form(ctx, call, form_index: int) -> str:
    """Subject form for AuxVar/RefMap: explicit arg at `form_index`, else receiver, else Self/None."""
    if len(call) > form_index:
        return call.arg(form_index)
    if call.ref:
        return ctx._convert_ref(call.ref, call.extends)
    return 'Self' if call.extends in ('ObjectReference', 'Actor') else 'None'


def _form_target(ctx, call, form_index: int) -> str:
    """Target Form for a base record's natives: the explicit argument, a receiver typed as a base record, else the
    receiver's base."""
    if len(call) > form_index:
        return call.arg(form_index)
    if call.ref:
        ref = ctx._convert_ref(call.ref, call.extends, as_receiver=True)
        kind = ctx.type_of(ref)
        return ref if kind and not fits_reference(kind) else f'{ref}.GetBaseObject()'
    return f'{ctx._self_reference(call.extends)}.GetBaseObject()'


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

def game_restarted(ctx, call):
    """FO4 `GetGameRestarted`: F3NV_Extender.GameRestarted(<script>)."""
    if not is_fallout4():
        return None
    return f'F3NV_Extender.GameRestarted({papyrus_quoted(ctx.sc.edid or "TES4_Script")})'


def game_loaded(ctx, call):
    """FO4 `GetGameLoaded`: F3NV_Extender.GameLoaded(<script>)."""
    if not is_fallout4():
        return None
    return f'F3NV_Extender.GameLoaded({papyrus_quoted(ctx.sc.edid or "TES4_Script")})'


def file_exists(ctx, call):
    """FO4 `FileExists "<path>" [isDir]`: F3NV_Extender.FileExists."""
    if not is_fallout4() or not len(call):
        return None
    return f'F3NV_Extender.FileExists({call.arg(0)}, {_bool_arg(call, 1)})'


def ini_call(ctx, call):
    """JIP LN `Get/SetINIFloat` and `Get/SetINIString` on Fallout 4: F3NV_Extender's INI natives."""
    func, need = _INI_FUNCS[call.name]
    if not is_fallout4() or len(call) < need:
        return None
    file_arg = call.arg(need) if len(call) > need else '""'
    if need == 1:
        return f'F3NV_Extender.{func}({call.arg(0)}, {file_arg}, {_plugin_literal()})'
    return f'F3NV_Extender.{func}({call.arg(0)}, {call.arg(1)}, {file_arg}, {_plugin_literal()})'


def get_form_from_mod(ctx, call):
    """JIP LN `GetFormFromMod "<mod>" "<hex>"` on Fallout 4: a placed_actor's property or numbered_call of an id
    written out, else Game.GetFormFromFile."""
    if not is_fallout4() or len(call) < 2:
        return None
    mod = call.arg(0)
    raw = call.source(1).strip().strip('"')
    if _HEX_LITERAL.fullmatch(raw):
        if _spelled(ctx, call, 0):
            plugin, oid = call.source(0).strip().strip('"'), int(raw, 16) & 0xFFFFFF
            actor = placed_actor(plugin, oid, ctx.xref)
            return ctx.ref_property(actor) if actor else numbered_call(plugin, oid, ctx.xref)
        return f'Game.GetFormFromFile(0x{int(raw, 16) & 0xFFFFFF:06X}, {mod})'
    return f'Game.GetFormFromFile(F3NV_Extender.HexToInt({call.arg(1)}), {mod})'


def _spelled(ctx, call, index: int) -> bool:
    """Whether argument `index` is a name written out, quoted or not."""
    node = call.args[index]
    return (isinstance(node, N.Literal) and node.is_string
            or isinstance(node, N.Ident) and node.name.lower() not in ctx.sc.var_types)


def editor_id_to_form(ctx, call):
    """JohnnyGuitar `EditorIDToFormID "<name>"` on Fallout 4: named_call of the record the converter finds (the
    property of a placed person or creature), or F3NV_Extender.FormNamed for a name only the running script knows.
    See: docs/fork/nvse_script_language.md#editor-ids
    """
    if not is_fallout4() or not len(call):
        return None
    if not _spelled(ctx, call, 0):
        return f'F3NV_Extender.FormNamed({ctx.text_arg(0, call.extends)}, {papyrus_quoted(own_plugin(ctx.xref))})'
    name = call.source(0).strip('"')
    fid = ctx.xref.edid_to_formid.get(name.lower())
    if ctx.xref.record_type.get(fid) in ACTORS:
        return ctx.ref_property(fid)
    found = named_call(name, ctx.xref)
    return found or ctx.note(f'{call.written()} - in no plugin exported here', 'None')


def editor_id_of(ctx, call):
    """JohnnyGuitar `[ref.]GetEditorID [form]`: F3NV_Extender.EditorIDOf, a String."""
    return f'F3NV_Extender.EditorIDOf({_subject_form(ctx, call, 0)})' if is_fallout4() else None


def script_sound(ctx, call):
    """JIP LN `StopSound[Alt]` and `IsSoundPlaying <sound> [ref]`: F3NV_Extender's native of that name.
    See: docs/fork/nvse_script_language.md#stop-sound
    """
    if not is_fallout4() or not len(call):
        return None
    func = 'IsSoundPlaying' if call.name == 'issoundplaying' else 'StopSound'
    return f'F3NV_Extender.{func}({", ".join(call.arg(i) for i in range(min(len(call), 2)))})'


def _may_hold_form(ctx, scripts: list, name: str) -> bool:
    """Whether one of `scripts` (Papyrus names) declares variable `name` as a reference, or none is known to."""
    xref = ctx.xref
    kinds = {xref.script_all_vars.get(edid.lower(), {}).get(name.lower()) for edid in xref.script_formid_to_edid.values()
             if papyrus_script_name(edid) in scripts} - {None}
    return not kinds or not kinds <= _PLAIN_KINDS


def variable_by_name(ctx, call):
    """xNVSE `[ref.]SetVariable <name> <value> [quest]` and `[ref.]Get[Ref]Variable <name> [quest]` on Fallout 4: the
    property of that name in the owner's script, or in the one of the scripts declaring it that the owner has.
    See: docs/fork/nvse_script_language.md#variables-by-name
    """
    sets = call.name == 'setvariable'
    if not is_fallout4() or len(call) < 1 + sets:
        return None
    owner = _subject_form(ctx, call, 1 + sets)
    kind, spelled = ctx.type_of(owner), _spelled(ctx, call, 0)
    name = call.source(0).strip('"')
    scripts = [kind] if is_generated_script_type(kind) else ctx.xref.scripts_declaring(name) if spelled else []
    if owner == 'None' or not scripts:
        return ctx.note(f'TODO: {call.written()}', 'None' if call.name == 'getrefvariable' else '0')
    if call.name == 'getrefvariable' and spelled and not _may_hold_form(ctx, scripts, name):
        return ctx.note(f'{call.written()} - a number, which it reads as no form', 'None')
    where = f'{owner}, {papyrus_quoted("|".join(scripts))}'
    text = papyrus_quoted(safe_property_name(name)) if spelled else ctx.text_arg(0, call.extends)
    if sets:
        return f'TES4Polyfill.SetScriptVariable({where}, {text}, {ctx._cast(call.arg(1), "Float")})'
    return f'TES4Polyfill.GetScript{"Form" if call.name == "getrefvariable" else "Variable"}({where}, {text})'


def is_ref_in_list(ctx, call):
    """xNVSE `[ref.]IsRefInList <list> [form]` on Fallout 4: TES4Polyfill.IsRefInList (0-based index, or -1)."""
    if not is_fallout4() or not len(call):
        return None
    flst = list_arg(ctx, call, 0)
    if len(call) > 1:
        target = call.arg(1)
    elif call.ref:
        target = ctx._convert_ref(call.ref, call.extends)
    else:
        target = ctx._self_reference(call.extends)
    return f'TES4Polyfill.IsRefInList({flst}, {target})'


def _stored(ctx, call, func: str) -> str:
    """The value an AuxVar or RefMap setter is given: a test's answer as a number, a form's 0 as None, a string as text.
    See: docs/fork/nvse_script_language.md#value-types
    """
    if func.endswith('SetStr'):
        return ctx.text_arg(1, call.extends)
    value = call.arg(1)
    if func.endswith('SetRef'):
        return 'None' if value.split(';')[0].strip() == '0' else value
    return ctx._cast(value, 'Float') if func.endswith('SetFlt') and is_bool_valued(ctx, call.args[1]) else value


def aux_var_call(ctx, call):
    """JIP LN `AuxiliaryVariable*` / `AuxVar*` on Fallout 4: F3NV_Extender.AuxVar* (co-saved in F3NV.dll)."""
    func, val_args, dflt_idx = _AUXVAR_SPECS[call.name]
    if not is_fallout4() or not len(call):
        return None
    plugin = _plugin_literal()
    if val_args < 0:
        owner = _subject_form(ctx, call, 1)
        return f'F3NV_Extender.{func}({owner}, {ctx._cast(call.arg(0), "Int")}, {plugin})'
    if len(call) < 1 + val_args:
        return None
    if dflt_idx is None:
        owner = _subject_form(ctx, call, 1)
        return f'F3NV_Extender.{func}({owner}, {call.arg(0)}, {plugin})'
    idx_pos = 1 + val_args
    idx_arg = ctx._cast(call.arg(idx_pos), 'Int') if len(call) > idx_pos else dflt_idx
    owner = _subject_form(ctx, call, idx_pos + 1)
    mid = [call.arg(0)] + ([_stored(ctx, call, func)] if val_args else []) + [idx_arg, plugin]
    return f'F3NV_Extender.{func}({owner}, {", ".join(mid)})'


def ref_map_call(ctx, call):
    """JIP LN `RefMapArray*` / `RefMap*` on Fallout 4: F3NV_Extender.RefMap* (co-saved in F3NV.dll)."""
    func, val_args, has_form = _REFMAP_SPECS[call.name]
    if not is_fallout4() or len(call) < 1 + val_args:
        return None
    plugin = _plugin_literal()
    args = [call.arg(0)] + ([_stored(ctx, call, func)] if val_args else [])
    if has_form:
        args.append(_subject_form(ctx, call, 1 + val_args))
    args.append(plugin)
    return f'F3NV_Extender.{func}({", ".join(args)})'


def min_max(ctx, call):
    """JIP LN `GetMinOf` / `GetMaxOf` (2 to 5 args) on Fallout 4: nested Math.Min / Math.Max."""
    if not is_fallout4() or len(call) < 2:
        return None
    fn = 'Math.Min' if call.name == 'getminof' else 'Math.Max'
    acc = call.arg(0)
    for i in range(1, min(len(call), 5)):
        acc = f'{fn}({acc}, {call.arg(i)})'
    return acc


def numeric_gmst(ctx, call):
    """xNVSE `GetNumericGameSetting "<name>"` on Fallout 4: Game.GetGameSettingInt for `i*`, else Float."""
    if not is_fallout4() or not len(call):
        return None
    raw = call.source(0).strip().strip('"')
    fn = 'GetGameSettingInt' if raw[:1].lower() == 'i' else 'GetGameSettingFloat'
    return f'Game.{fn}({ctx.text_arg(0, call.extends)})'


def form_valid(ctx, call):
    """JIP LN `[ref.]IsFormValid [form]`: whether that form is there."""
    if not is_fallout4():
        return None
    return f'({_subject_form(ctx, call, 0)} != None)'


#: The base record's native each FNV reading command is on Fallout 4.
_FORM_READS = {'getname': 'GetName', 'lngetname': 'GetName', 'getweight': 'GetWeight', 'getvaluealt': 'GetGoldValue',
               'getitemvalue': 'GetGoldValue', 'getcalculateditemvalue': 'GetGoldValue'}


def _form_read(ctx, call) -> str:
    """A _FORM_READS command: its native on the form asked about, or an empty value where that form did not convert."""
    native, target = _FORM_READS[call.name], _form_target(ctx, call, 0)
    if target == 'None':
        return '""' if native == 'GetName' else '0'
    if native == 'GetName' and fits_reference(ctx.type_of(target)):
        target = f'{target}.GetBaseObject()'
    return f'{target}.{native}()'


def form_name_or_weight(ctx, call):
    """xNVSE/JIP `GetName`/`LNGetName`, a _SET_NAMES command, `GetWeight`, `SetWeight`, `GetValueAlt`, `GetItemValue`."""
    if not is_fallout4():
        return None
    if call.name in _FORM_READS:
        return _form_read(ctx, call)
    if not len(call):
        return None
    if call.name in _SET_NAMES:
        return f'{_form_target(ctx, call, 1)}.SetName({call.arg(0)})'
    return f'{_form_target(ctx, call, 1)}.SetWeight({ctx._cast(call.arg(0), "Float")})'


def remove_item_target(ctx, call):
    """JIP LN `ref.RemoveItemTarget item container [count]`: moves the items without a message; all for no count or 0."""
    if not is_fallout4() or len(call) < 2:
        return None
    count = call.source(2, '0').strip()
    count = '-1' if count == '0' else ctx._cast(call.arg(2), 'Int')
    owner = ctx._convert_ref(call.ref, call.extends, as_receiver=True) if call.ref else ctx._self_reference(call.extends)
    return f'{owner}.RemoveItem({call.arg(0)}, {count}, True, {call.arg(1)})'


def _format_lead(ctx, call) -> tuple:
    """(text, position of the string) of an `sv_` command that opens with a format string and its values.
    See: docs/fork/nvse_script_language.md#format-strings
    """
    values = format_values(call.args, 1)
    lead = format_text(ctx, call.args[:values + 1], call.extends) if values else call.arg(0)
    return lead, values + 1


def sv_call(ctx, call):
    """xNVSE `sv_Find`, `sv_Count`, `sv_Replace`, `sv_Insert`, `sv_SubString`, `sv_Compare`, `sv_Set` on Fallout 4."""
    if not is_fallout4() or len(call) < 2:
        return None
    low = call.name
    if low == 'sv_substring':
        length = ctx._cast(call.arg(2), 'Int') if len(call) > 2 else '-1'
        return f'F3NV_Extender.StrSub({call.arg(0)}, {ctx._cast(call.arg(1), "Int")}, {length})'
    lead, at = _format_lead(ctx, call)
    string = call.arg(at)
    if low == 'sv_set':
        return f'{string} = {lead}'
    if low == 'sv_compare':
        return f'F3NV_Extender.StrCompare({string}, {lead}, {_bool_arg(call, at + 1)})'
    start = ctx._cast(call.arg(at + 1), 'Int') if len(call) > at + 1 else '0'
    if low == 'sv_insert':
        return f'{string} = F3NV_Extender.StrInsert({string}, {lead}, {start})'
    length = ctx._cast(call.arg(at + 2), 'Int') if len(call) > at + 2 else '-1'
    fn = {'sv_find': 'StrFind', 'sv_count': 'StrCount', 'sv_replace': 'StrReplace'}[low]
    found = f'F3NV_Extender.{fn}({string}, {lead}, {start}, {length}, {_bool_arg(call, at + 3)})'
    return f'{string} = {found}' if low == 'sv_replace' else found


def jip_keyword(ctx, call):
    """JIP LN `HasKeyword` / `AssignKeyword` on Fallout 4: F3NV_Extender string-keyword store."""
    if not is_fallout4() or not len(call):
        return None
    fn = 'AssignKeyword' if call.name == 'assignkeyword' else 'HasKeyword'
    if len(call) >= 2:
        return f'F3NV_Extender.{fn}({call.arg(0)}, {call.arg(1)})'
    owner = _subject_form(ctx, call, 1)
    return f'F3NV_Extender.{fn}({owner}, {call.arg(0)})'


def message_ex_alt(ctx, call):
    """FO4 `MessageExAlt <secs> "<icon|$sound|fmt>"`: Debug.Notification of formatted text, which has no icon."""
    if not is_fallout4() or len(call) < 2:
        return None
    args = list(call.args[1:])
    if isinstance(args[0], N.Literal) and args[0].is_string:
        args[0] = dataclasses.replace(args[0], text=f'"{without_art(args[0].text[1:-1])}"')
    return f'Debug.Notification({shown_text(ctx, args, call.extends)})'


def to_string(ctx, call):
    """xNVSE `ToString <value>` on Fallout 4."""
    if not is_fallout4() or not len(call):
        return None
    return as_text(call.arg(0), type_of_expr(call.args[0], ctx.type_of))


def ini_default_call(ctx, call):
    """ShowOff `GetINI(Float|String)[OrDefault|OrCreate]_Cached <setting> [file] [default] [comment]` on Fallout 4: the
    default when the setting is missing, else 0 or "". What OrCreate adds stays in the FNV cache, so it reads the same.
    See: docs/fork/nvse_script_language.md#ini-files
    """
    func, kind = _INI_DEFAULT_FUNCS[call.name]
    if not is_fallout4() or not len(call):
        return None
    file_arg = call.arg(1) if len(call) > 1 else '""'
    place = f'{call.arg(0)}, {file_arg}, {_plugin_literal()}'
    if len(call) < 3:
        return f'F3NV_Extender.{func}({place})'
    default = ctx._cast(call.arg(2), 'Float') if kind == 'Float' else call.arg(2)
    return f'F3NV_Extender.{func}OrDefault({place}, {default})'


def ini_write_call(ctx, call):
    """ShowOff `SetINIValue_Cached` (a number or a text) and `SetINIInteger_Cached` on Fallout 4, written at once.

    A value with no conversion writes nothing, so the setting in the file stays.
    See: docs/fork/nvse_script_language.md#ini-files
    """
    if not is_fallout4() or len(call) < 2:
        return None
    mark = len(ctx._line_comments)
    func, value = 'SetINIString', call.arg(1)
    if any(note.startswith(';NE: TODO') for note in ctx._line_comments[mark:]):
        del ctx._line_comments[mark:]
        return ctx.note(f'TODO: {call.written()}')
    if call.name == 'setiniinteger_cached':
        value = f'(({ctx._cast(value, "Int")}) as String)'
    elif type_of_expr(call.args[1], ctx.type_of) != 'String':
        func, value = 'SetINIFloat', ctx._cast(value, 'Float')
    file_arg = call.arg(2) if len(call) > 2 else '""'
    return f'F3NV_Extender.{func}({call.arg(0)}, {value}, {file_arg}, {_plugin_literal()})'


def base_inventory(ctx, call):
    """JIP LN `BaseGetItemCount` / `BaseAddItem` / `BaseRemoveItem` on Fallout 4: F3NV_Extender."""
    if not is_fallout4() or not len(call):
        return None
    if call.name == 'basegetitemcount':
        return f'F3NV_Extender.BaseGetItemCount({_subject_form(ctx, call, 1)}, {call.arg(0)})'
    if len(call) < 2:
        return None
    fn = 'BaseAddItem' if call.name == 'baseadditem' else 'BaseRemoveItem'
    return f'F3NV_Extender.{fn}({_subject_form(ctx, call, 2)}, {call.arg(0)}, {ctx._cast(call.arg(1), "Int")})'


def self_mod_index(ctx, call):
    """JIP `GetSelfModIndex`: active plugin's load-order index."""
    return f'F3NV_Extender.GetModIndex({_plugin_literal()})' if is_fallout4() else None


def item_trait_call(ctx, call):
    """FOSE/xNVSE/JIP `GetObjectEffect`, `SetObjectEffect`, `IsPowerArmor` on FO4."""
    if not is_fallout4():
        return None
    low = call.name
    if low == 'getobjecteffect':
        return f'F3NV_Extender.GetObjectEffect({_form_target(ctx, call, 0)})'
    if low == 'ispowerarmor':
        return f'F3NV_Extender.IsPowerArmor({_form_target(ctx, call, 0)})'
    if not len(call):
        return None
    eff = call.arg(1) if len(call) > 1 else 'None'
    return f'F3NV_Extender.SetObjectEffect({call.arg(0)}, {eff})'


def weapon_trait_call(ctx, call):
    """xNVSE Get/SetWeapon* numeric and form trait calls on Fallout 4."""
    if not is_fallout4():
        return None
    low = call.name
    if low in _WEAP_FLOAT_GET:
        return f'F3NV_Extender.GetWeaponFloat({_form_target(ctx, call, 0)}, {_WEAP_FLOAT_GET[low]})'
    if low in _WEAP_FLOAT_SET:
        if not len(call):
            return None
        return f'F3NV_Extender.SetWeaponFloat({_form_target(ctx, call, 1)}, {_WEAP_FLOAT_SET[low]}, {ctx._cast(call.arg(0), "Float")})'
    is_set, trait = _WEAP_FORM_OPS[low]
    if not is_set:
        return f'F3NV_Extender.GetWeaponForm({_form_target(ctx, call, 0)}, {trait})'
    return f'F3NV_Extender.SetWeaponForm({_form_target(ctx, call, 1)}, {trait}, {call.arg(0)})' if len(call) else None


def projectile_call(ctx, call):
    """JIP `ref.GetProjectileRefWeapon` and `ref.GetProjectileRefSource`: F3NV_Extender.ProjectileForm."""
    if not is_fallout4():
        return None
    subject = _subject_form(ctx, call, 0)
    if call.name == 'getprojectilerefweapon':
        return f'F3NV_Extender.ProjectileForm({subject}, 1)'
    return f'(F3NV_Extender.ProjectileForm({subject}, 0) as ObjectReference)'


def armor_trait_call(ctx, call):
    """xNVSE Get/SetArmor*, Get/SetEquipmentBipedMask and Get/SetHealth on Fallout 4: the value, then the item.
    JIP's SetArmorClass names the item first."""
    if not is_fallout4():
        return None
    is_set, trait = _ARMOR_INT_OPS[call.name]
    if not is_set:
        return f'F3NV_Extender.GetArmorInt({_form_target(ctx, call, 0)}, {trait})'
    if not len(call):
        return None
    form, value = (0, 1) if call.name == 'setarmorclass' else (1, 0)
    return f'F3NV_Extender.SetArmorInt({_form_target(ctx, call, form)}, {trait}, {ctx._cast(call.arg(value), "Int")})'


def form_id_call(ctx, call):
    """xNVSE `GetFormIDString` / `GetFormIDString2` / `GetSourceModIndex` on Fallout 4."""
    if not is_fallout4():
        return None
    fn = 'SourceModIndex' if call.name == 'getsourcemodindex' else 'FormIDString'
    return f'F3NV_Extender.{fn}({_subject_form(ctx, call, 0)})'


def form_flag_call(ctx, call):
    """xNVSE/JIP record flag getters/setters and `SetPersistent` on Fallout 4."""
    if not is_fallout4():
        return None
    low = call.name
    if low == 'setformflag':
        op = '7' if len(call) >= 3 and call.source(2).strip() != '0' else '8'
        return f'F3NV_Extender.FormFlags({call.arg(0)}, {op}, {ctx._cast(call.arg(1), "Int")})' if len(call) >= 3 else None
    if low == 'setpersistent':
        op = '7' if len(call) and call.source(0).strip() != '0' else '8'
        return f'F3NV_Extender.FormFlags({_subject_form(ctx, call, 1)}, {op}, 1024)' if len(call) else None
    op, has_val = _FORM_FLAG_OPS[low]
    if low == 'ispersistent':
        return f'(F3NV_Extender.FormFlags({_subject_form(ctx, call, 0)}, 6, 1024) != 0)'
    if low == 'getformflag':
        return f'(F3NV_Extender.FormFlags({call.arg(0)}, 6, {ctx._cast(call.arg(1), "Int")}) != 0)' if len(call) >= 2 else None
    if has_val:
        return f'F3NV_Extender.FormFlags({_subject_form(ctx, call, 1)}, {op}, {ctx._cast(call.arg(0), "Int")})' if len(call) else None
    return f'F3NV_Extender.FormFlags({_subject_form(ctx, call, 0)}, {op}, 0)'


def sv_slice(ctx, call):
    """xNVSE's `s[a:b]` on Fallout 4, and `s` once `s[a:b] = t` set it: both ends count, below 0 from the end.
    See: docs/fork/nvse_script_language.md#slices
    """
    ends = f'{ctx._cast(call.arg(1), "Int")}, {ctx._cast(call.arg(2), "Int")}'
    if call.name == 'sv_slice':
        return f'TES4Polyfill.StrSlice({call.arg(0)}, {ends})'
    return f'TES4Polyfill.StrSetSlice({call.arg(0)}, {ends}, {call.arg(3)})'


def sv_ext_call(ctx, call):
    """xNVSE `sv_Erase`, `sv_GetChar`, `sv_Trim`, `sv_Regex*`, `ToNumber`, `sv_ToNumeric` on FO4."""
    if not is_fallout4() or not len(call):
        return None
    low = call.name
    if low == 'sv_erase':
        start = ctx._cast(call.arg(1), 'Int') if len(call) > 1 else '0'
        length = ctx._cast(call.arg(2), 'Int') if len(call) > 2 else '-1'
        return f'{call.arg(0)} = F3NV_Extender.StrErase({call.arg(0)}, {start}, {length})'
    if low == 'sv_getchar':
        return f'F3NV_Extender.StrGetChar({call.arg(0)}, {ctx._cast(call.arg(1), "Int")})' if len(call) >= 2 else None
    if low == 'sv_trim':
        return f'F3NV_Extender.StrTrim({call.arg(0)})'
    if low in ('tonumber', 'sv_tonumeric'):
        return f'F3NV_Extender.ToNumber({call.arg(0)}, {_bool_arg(call, 1)})'
    if len(call) < 2:
        return None
    if low == 'sv_regexmatch':
        return f'(F3NV_Extender.StrRegex(0, {call.arg(0)}, {call.arg(1)}, "") != "")'
    if low == 'sv_regexsearch':
        return f'F3NV_Extender.StrRegex(1, {call.arg(0)}, {call.arg(1)}, "")'
    rep = call.arg(2) if len(call) > 2 else '""'
    return f'F3NV_Extender.StrRegex(2, {call.arg(0)}, {call.arg(1)}, {rep})'


def locked_out_or_packages(ctx, call):
    """JIP `SetLockedOut <flag> [ref]` and xNVSE `RemoveAllPackages [actor]` on Fallout 4."""
    if not is_fallout4():
        return None
    if call.name == 'setlockedout':
        if not len(call):
            return None
        return f'TES4Polyfill.SetLockedOut({_subject_form(ctx, call, 1)}, {_bool_arg(call, 0)})'
    ctx.sc.property_refs[SCRIPT_PACKAGES_PROPERTY] = SCRIPT_PACKAGES_SCRIPT
    actor = _subject_form(ctx, call, 0)
    return f'{SCRIPT_PACKAGES_PROPERTY}.Remove({actor} as Actor)'


def debug_trace_call(ctx, call):
    """xNVSE `PrintDebug` / `DebugPrint` on Fallout 4: Debug.Trace."""
    if not is_fallout4() or not len(call):
        return None
    if call.name == 'printdebug':
        return f'Debug.Trace({call.arg(0)})'
    return f'Debug.Trace({format_text(ctx, call.args, call.extends)})'


def ini_manage_call(ctx, call):
    """JIP `HasINISetting(_Cached)`, `RemoveINIKey`, `RemoveINISection`, and ShowOff's INI cache commands on FO4."""
    if not is_fallout4():
        return None
    low = call.name
    if low in _INI_CACHE:
        return f'; {call.raw_name} (INI files are read and written directly)'
    if not len(call):
        return None
    file_arg = call.arg(1) if len(call) > 1 else '""'
    fn = ('HasINISetting' if low.startswith('hasinisetting') else
          'RemoveINIKey' if low == 'removeinikey' else 'RemoveINISection')
    return f'F3NV_Extender.{fn}({call.arg(0)}, {file_arg}, {_plugin_literal()})'


def read_json_call(ctx, call):
    """JohnnyGuitar `ReadFromJSON <path> <pointer> [type]` on FO4: ReadJSONString or ReadJSONFloat."""
    if not is_fallout4() or len(call) < 2:
        return None
    kind = call.source(2).strip() if len(call) > 2 else '0'
    if kind == '1':
        return f'F3NV_Extender.ReadJSONFloat({call.arg(0)}, {call.arg(1)}, 0.0)'
    if kind == '2':
        return f'(F3NV_Extender.ReadJSONFloat({call.arg(0)}, {call.arg(1)}, 0.0) as Int)'
    return f'F3NV_Extender.ReadJSONString({call.arg(0)}, {call.arg(1)}, "")'


def set_base_karma(ctx, call):
    """JIP LN `SetBaseKarma <karma> <npc>` on FO4: sets its alignment keyword."""
    if not is_fallout4() or len(call) < 2:
        return None
    return f'F3NV_Extender.SetBaseKarma({_typed_property(ctx, call, 1, "ActorBase")}, {ctx._cast(call.arg(0), "Int")})'


def base_karma(ctx, call):
    """JIP LN `GetBaseKarma <npc>` of a named actor on FO4, which keeps no karma: its record's; else declines.
    See: docs/fork/nvse_script_language.md#base-karma
    """
    fid = ctx.xref.edid_to_formid.get(call.source(0).strip().lower(), '') if ctx.xref and len(call) else ''
    karma = ctx.xref.actor_karma.get(fid) if fid else None
    return str(karma) if is_fallout4() and karma is not None else None


def pipboy_radio(ctx, call):
    """`PipBoyRadio <0|1|tune> [station]` on FO4: the Pip-Boy radio off, or on (at the station's frequency)."""
    if not is_fallout4() or not len(call):
        return None
    if call.source(0).strip() == '0':
        return 'Game.TurnPlayerRadioOn(false)'
    station = _typed_property(ctx, call, 1, 'ObjectReference') if len(call) > 1 else 'None'
    return f'TES4Polyfill.PlayerRadioOn({station})'


def _typed_property(ctx, call, index: int, kind: str) -> str:
    """Argument `index`: a script variable or an expression, else a declared property of type `kind`."""
    raw = call.source(index).strip()
    if raw.lower() in ctx.sc.var_types or _is_expression(raw):
        return f'({call.arg(index)} as {kind})'
    prop = safe_property_name(raw)
    ctx.sc.property_refs.setdefault(prop, kind)
    return prop


def text_call(ctx, call):
    """JIP `SetFormDescription <form> <format...>` and `SetObjectiveText <quest> <index> <format...>` on Fallout 4."""
    at = 2 if call.name == 'setobjectivetext' else 1
    if not is_fallout4() or len(call) <= at:
        return None
    shown = format_text(ctx, call.args[at:], call.extends)
    if at == 1:
        return f'F3NV_Extender.SetFormDescription({call.arg(0)}, {shown})'
    quest, index = _typed_property(ctx, call, 0, 'Quest'), ctx._cast(call.arg(1), 'Int')
    return f'F3NV_Extender.SetObjectiveText({quest}, {index}, {shown})'


def set_cell_flag(ctx, call):
    """JIP `SetCellFlag <cell> 5 <0|1>`: Cell.SetPublic; other flags stay a note."""
    if not is_fallout4() or len(call) < 3 or call.source(1).strip() != _PUBLIC_CELL:
        return ctx.note(call.written())
    return f'{_typed_property(ctx, call, 0, "Cell")}.SetPublic({_bool_arg(call, 2)})'


def quest_item(ctx, call):
    """`SetQuestObject <item> <0|1>` and xNVSE `[ref.]IsQuestItem [item]`: F3NV.dll's quest items; an actor's is a note.
    See: docs/fork/fo4_pipeline.md#quest-items
    """
    if not is_fallout4():
        return None
    if call.name == 'isquestitem':
        return f'F3NV_Extender.IsQuestItem({_subject_form(ctx, call, 0)})'
    fid = ctx.xref.edid_to_formid.get(call.source(0).strip().lower(), '') if ctx.xref and len(call) else ''
    if not len(call) or ctx.xref.record_type.get(fid, '') in _QUEST_ACTORS:
        return ctx.note(call.written())
    return f'F3NV_Extender.SetQuestItem({call.arg(0)}, {_bool_arg(call, 1, "true")})'


def form_type(ctx, call):
    """xNVSE `[ref.]GetType [form]`: the FNV type code of the form or base."""
    return f'F3NV_Extender.GetFormType({_subject_form(ctx, call, 0)})' if is_fallout4() else None


def read_axes(ctx, call):
    """JIP LN `ref.GetAngleEx x y z` and `ref.GetPosEx x y z`: each variable set from its own axis; the angles in the
    model's own space (a fourth argument) stay a note."""
    if not is_fallout4():
        return None
    if len(call) < 3 or call.source(3, '0').strip() != '0':
        return ctx.note(call.written())
    read = 'GetAngle' if call.name == 'getangleex' else 'GetPosition'
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    return '\n'.join(ctx._typed_assign(call.arg(i), f'{ref}.{read}{axis}()', None, call.extends)
                     for i, axis in enumerate('XYZ'))


def is_in_list(ctx, call):
    """`<form variable>.IsInList <list>`: the form or its base in the list; other receivers keep the command's row."""
    if not is_fallout4() or not call.ref or len(call) != 1:
        return None
    ref = ctx._convert_ref(call.ref, call.extends)
    return f'(TES4Polyfill.IsRefInList({list_arg(ctx, call, 0)}, {ref}) >= 0)' if ctx.type_of(ref) == 'Form' else None


def sold_item(ctx, call):
    """JIP `GetSoldItemInvRef` and `<it>.GetRefCount` in an OnSell handler: the event's item and how many were sold.
    See: docs/fork/nvse_script_language.md#engine-events
    """
    block = next((b for b in ctx._tree.blocks if b.btype.lower() == 'function'), None) if ctx._tree else None
    params = split_param_names(block.filter) if block and is_fallout4() else ()
    if not params or not any(getattr(e, 'name', '').lower() == 'getsolditeminvref' for e in N.walk_exprs_in(block.body)):
        return ctx.note(call.written(), 'None' if call.name == 'getsolditeminvref' else '0')
    if call.name == 'getrefcount':
        return f'F3NV_Extender.SoldCount({_subject_form(ctx, call, 0)})'
    return safe_property_name(params[0])


#: FOSE/xNVSE/JIP command name -> handler, merged into `commands_falloutnv.FALLOUT_HANDLERS`.
EXTENDER_HANDLERS = {
    'getangleex': read_axes, 'getposex': read_axes,
    'getgamerestarted': game_restarted,
    'getgameloaded': game_loaded,
    'fileexists': file_exists,
    'getformfrommod': get_form_from_mod,
    'editoridtoformid': editor_id_to_form, 'geteditorid': editor_id_of,
    **dict.fromkeys(('setvariable', 'getvariable', 'getrefvariable'), variable_by_name),
    **dict.fromkeys(('stopsound', 'stopsoundalt', 'issoundplaying'), script_sound),
    'isrefinlist': is_ref_in_list,
    'getminof': min_max,
    'getmaxof': min_max,
    'getnumericgamesetting': numeric_gmst,
    'isformvalid': form_valid,
    'getname': form_name_or_weight,
    'lngetname': form_name_or_weight,
    'removeitemtarget': remove_item_target,
    **dict.fromkeys(_SET_NAMES, form_name_or_weight),
    'getweight': form_name_or_weight,
    'setweight': form_name_or_weight,
    'getvaluealt': form_name_or_weight,
    'getitemvalue': form_name_or_weight, 'getcalculateditemvalue': form_name_or_weight,
    'haskeyword': jip_keyword,
    'assignkeyword': jip_keyword,
    'messageexalt': message_ex_alt, 'tostring': to_string,
    'basegetitemcount': base_inventory,
    'baseadditem': base_inventory,
    'baseremoveitem': base_inventory,
    'getselfmodindex': self_mod_index,
    'getobjecteffect': item_trait_call,
    'setobjecteffect': item_trait_call,
    'ispowerarmor': item_trait_call,
    'setlockedout': locked_out_or_packages,
    'removeallpackages': locked_out_or_packages,
    'printdebug': debug_trace_call,
    'debugprint': debug_trace_call,
    'readfromjson': read_json_call,
    'setbasekarma': set_base_karma,
    'getbasekarma': base_karma,
    'pipboyradio': pipboy_radio,
    'setformdescription': text_call,
    'setobjectivetext': text_call,
    'setcellflag': set_cell_flag,
    'setquestobject': quest_item,
    'isquestitem': quest_item,
    'gettype': form_type,
    'getprojectilerefweapon': projectile_call,
    'getprojectilerefsource': projectile_call,
    'isinlist': is_in_list,
    'getsolditeminvref': sold_item,
    'getrefcount': sold_item,
    'hasinisetting': ini_manage_call,
    'hasinisetting_cached': ini_manage_call,
    'removeinikey': ini_manage_call,
    'removeinisection': ini_manage_call,
    **dict.fromkeys(_INI_CACHE, ini_manage_call),
    **dict.fromkeys(('setinivalue_cached', 'setiniinteger_cached'), ini_write_call),
    'getformidstring': form_id_call,
    'getformidstring2': form_id_call,
    'getsourcemodindex': form_id_call,
    'setformflag': form_flag_call,
    'setpersistent': form_flag_call,
    **dict.fromkeys(_WEAP_FLOAT_GET, weapon_trait_call),
    **dict.fromkeys(_WEAP_FLOAT_SET, weapon_trait_call),
    **dict.fromkeys(_WEAP_FORM_OPS, weapon_trait_call),
    **dict.fromkeys(_ARMOR_INT_OPS, armor_trait_call),
    **dict.fromkeys(_FORM_FLAG_OPS, form_flag_call),
    'sv_slice': sv_slice, 'sv_setslice': sv_slice,
    **dict.fromkeys(('sv_erase', 'sv_getchar', 'sv_trim', 'sv_regexmatch', 'sv_regexsearch',
                     'sv_regexreplace', 'tonumber', 'sv_tonumeric'), sv_ext_call),
    **dict.fromkeys(('sv_find', 'sv_count', 'sv_replace', 'sv_insert', 'sv_substring', 'sv_compare', 'sv_set'), sv_call),
    **dict.fromkeys(_INI_FUNCS, ini_call),
    **dict.fromkeys(_INI_DEFAULT_FUNCS, ini_default_call),
    **dict.fromkeys(_AUXVAR_SPECS, aux_var_call),
    **dict.fromkeys(_REFMAP_SPECS, ref_map_call),
}
