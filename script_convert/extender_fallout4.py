"""FOSE, xNVSE and JIP LN command handlers on Fallout 4.

Pure Papyrus / FO4 native commands sit in `command_rows_fallout4.py`; commands whose Papyrus depends on the
script's name, active plugin, optional arguments, variadic folding or hex-literal folding live here and call
`F3NV_Extender` (`F3NV.dll`, `extender.cpp` / `auxvar.cpp`) or `TES4Polyfill`.
See: docs/fork/nvse_script_language.md
"""

import re

from script_convert.constants import papyrus_quoted, safe_property_name
from script_convert.nvse_falloutnv import format_text
from script_convert.record_names import active_plugins
from script_convert.target import is_fallout4

#: A literal hex FormID string accepted by JIP GetFormFromMod ("0055BB", "0x0055BB", "010055BB").
_HEX_LITERAL = re.compile(r'^(?:0[xX])?[0-9a-fA-F]{1,8}$')
#: JIP INI command name -> (F3NV_Extender function name, minimum argument count).
_INI_FUNCS = {
    'getinifloat': ('GetINIFloat', 1),
    'getinifloat_cached': ('GetINIFloat', 1),
    'getinistring': ('GetINIString', 1),
    'getinistring_cached': ('GetINIString', 1),
    'setinifloat': ('SetINIFloat', 2),
    'setinistring': ('SetINIString', 2),
}
#: JIP/ShowOff INI-with-default command name -> (F3NV_Extender function name, is_float).
_INI_DEFAULT_FUNCS = {
    'getinifloatordefault': ('GetINIFloatOrDefault', True),
    'getinifloatordefault_cached': ('GetINIFloatOrDefault', True),
    'getinistringordefault': ('GetINIStringOrDefault', False),
    'getinistringordefault_cached': ('GetINIStringOrDefault', False),
}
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


def _list_arg(ctx, call, index: int) -> str:
    """Argument `index` as a FormList: local variable as emitted, else a declared FormList property."""
    src = call.source(index, '').strip()
    if not src:
        return 'None'
    if ctx.sc.var_types.get(src.lower()):
        return call.arg(index)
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
    """Target Form for F4SE Form natives (GetName/SetName/GetWeight/SetWeight): explicit arg or receiver's base."""
    if len(call) > form_index:
        return call.arg(form_index)
    if call.ref:
        return f'{ctx._convert_ref(call.ref, call.extends, as_receiver=True)}.GetBaseObject()'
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
    """JIP LN `GetFormFromMod "<mod>" "<hex>"` on Fallout 4: Game.GetFormFromFile with folded or native hex."""
    if not is_fallout4() or len(call) < 2:
        return None
    mod = call.arg(0)
    raw = call.source(1).strip().strip('"')
    if _HEX_LITERAL.fullmatch(raw):
        return f'Game.GetFormFromFile(0x{int(raw, 16) & 0xFFFFFF:06X}, {mod})'
    return f'Game.GetFormFromFile(F3NV_Extender.HexToInt({call.arg(1)}), {mod})'


def is_ref_in_list(ctx, call):
    """xNVSE `[ref.]IsRefInList <list> [form]` on Fallout 4: TES4Polyfill.IsRefInList (0-based index, or -1)."""
    if not is_fallout4() or not len(call):
        return None
    flst = _list_arg(ctx, call, 0)
    if len(call) > 1:
        target = call.arg(1)
    elif call.ref:
        target = ctx._convert_ref(call.ref, call.extends)
    else:
        target = ctx._self_reference(call.extends)
    return f'TES4Polyfill.IsRefInList({flst}, {target})'


def aux_var_call(ctx, call):
    """JIP LN `AuxiliaryVariable*` / `AuxVar*` on Fallout 4: F3NV_Extender.AuxVar* (co-saved in F3NV.dll)."""
    func, val_args, dflt_idx = _AUXVAR_SPECS[call.name]
    if not is_fallout4() or not len(call):
        return None
    plugin = _plugin_literal()
    if val_args < 0:
        owner = _subject_form(ctx, call, 1)
        return f'F3NV_Extender.{func}({owner}, {call.arg(0)} as Int, {plugin})'
    if len(call) < 1 + val_args:
        return None
    if dflt_idx is None:
        owner = _subject_form(ctx, call, 1)
        return f'F3NV_Extender.{func}({owner}, {call.arg(0)}, {plugin})'
    idx_pos = 1 + val_args
    idx_arg = f'{call.arg(idx_pos)} as Int' if len(call) > idx_pos else dflt_idx
    owner = _subject_form(ctx, call, idx_pos + 1)
    mid = [call.arg(0)] + ([call.arg(1)] if val_args else []) + [idx_arg, plugin]
    return f'F3NV_Extender.{func}({owner}, {", ".join(mid)})'


def ref_map_call(ctx, call):
    """JIP LN `RefMapArray*` / `RefMap*` on Fallout 4: F3NV_Extender.RefMap* (co-saved in F3NV.dll)."""
    func, val_args, has_form = _REFMAP_SPECS[call.name]
    if not is_fallout4() or len(call) < 1 + val_args:
        return None
    plugin = _plugin_literal()
    args = [call.arg(0)] + ([call.arg(1)] if val_args else [])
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
    return f'Game.{fn}({call.arg(0)})'


def form_name_or_weight(ctx, call):
    """xNVSE/JIP `GetName`, `SetName`/`LNSetName`, `GetWeight`, `SetWeight`, `GetValueAlt` on Fallout 4."""
    if not is_fallout4():
        return None
    if call.name == 'getname':
        return f'{_form_target(ctx, call, 0)}.GetName()'
    if call.name == 'getweight':
        return f'{_form_target(ctx, call, 0)}.GetWeight()'
    if call.name == 'getvaluealt':
        return f'{_form_target(ctx, call, 0)}.GetGoldValue()'
    if not len(call):
        return None
    if call.name in ('setname', 'lnsetname'):
        return f'{_form_target(ctx, call, 1)}.SetName({call.arg(0)})'
    return f'{_form_target(ctx, call, 1)}.SetWeight({call.arg(0)} as Float)'


def sv_call(ctx, call):
    """xNVSE `sv_Find`, `sv_Count`, `sv_Replace`, `sv_Insert`, `sv_SubString`, `sv_Compare` on Fallout 4."""
    if not is_fallout4() or len(call) < 2:
        return None
    low = call.name
    if low in ('sv_find', 'sv_count'):
        fn = 'StrFind' if low == 'sv_find' else 'StrCount'
        start = f'{call.arg(2)} as Int' if len(call) > 2 else '0'
        length = f'{call.arg(3)} as Int' if len(call) > 3 else '-1'
        return f'F3NV_Extender.{fn}({call.arg(1)}, {call.arg(0)}, {start}, {length}, {_bool_arg(call, 4)})'
    if low == 'sv_replace':
        start = f'{call.arg(2)} as Int' if len(call) > 2 else '0'
        length = f'{call.arg(3)} as Int' if len(call) > 3 else '-1'
        return f'{call.arg(1)} = F3NV_Extender.StrReplace({call.arg(1)}, {call.arg(0)}, {start}, {length}, {_bool_arg(call, 4)})'
    if low == 'sv_insert':
        pos = f'{call.arg(2)} as Int' if len(call) > 2 else '0'
        return f'{call.arg(1)} = F3NV_Extender.StrInsert({call.arg(1)}, {call.arg(0)}, {pos})'
    if low == 'sv_substring':
        length = f'{call.arg(2)} as Int' if len(call) > 2 else '-1'
        return f'F3NV_Extender.StrSub({call.arg(0)}, {call.arg(1)} as Int, {length})'
    return f'F3NV_Extender.StrCompare({call.arg(1)}, {call.arg(0)}, {_bool_arg(call, 2)})'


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
    """FO4 `MessageExAlt <secs> "<fmt>"`: Debug.Notification of formatted text."""
    if not is_fallout4() or len(call) < 2:
        return None
    return f'Debug.Notification({format_text(ctx, call.args[1:], call.extends)})'


def ini_default_call(ctx, call):
    """ShowOff/JIP `GetINI(Float|String)OrDefault(_Cached) <setting> [file] <default>` on Fallout 4."""
    func, is_float = _INI_DEFAULT_FUNCS[call.name]
    if not is_fallout4() or len(call) < 2:
        return None
    file_arg = call.arg(1) if len(call) >= 3 else '""'
    dflt = call.arg(2) if len(call) >= 3 else call.arg(1)
    if is_float and not dflt.endswith(' as Float'):
        dflt = f'{dflt} as Float'
    return f'F3NV_Extender.{func}({call.arg(0)}, {file_arg}, {_plugin_literal()}, {dflt})'


def base_inventory(ctx, call):
    """JIP LN `BaseGetItemCount` / `BaseAddItem` / `BaseRemoveItem` on Fallout 4: F3NV_Extender."""
    if not is_fallout4() or not len(call):
        return None
    if call.name == 'basegetitemcount':
        return f'F3NV_Extender.BaseGetItemCount({_subject_form(ctx, call, 1)}, {call.arg(0)})'
    if len(call) < 2:
        return None
    fn = 'BaseAddItem' if call.name == 'baseadditem' else 'BaseRemoveItem'
    return f'F3NV_Extender.{fn}({_subject_form(ctx, call, 2)}, {call.arg(0)}, {call.arg(1)} as Int)'


#: FOSE/xNVSE/JIP command name -> handler, merged into `commands_falloutnv.FALLOUT_HANDLERS`.
EXTENDER_HANDLERS = {
    'getgamerestarted': game_restarted,
    'getgameloaded': game_loaded,
    'fileexists': file_exists,
    'getformfrommod': get_form_from_mod,
    'isrefinlist': is_ref_in_list,
    'getminof': min_max,
    'getmaxof': min_max,
    'getnumericgamesetting': numeric_gmst,
    'getname': form_name_or_weight,
    'setname': form_name_or_weight,
    'lnsetname': form_name_or_weight,
    'getweight': form_name_or_weight,
    'setweight': form_name_or_weight,
    'getvaluealt': form_name_or_weight,
    'haskeyword': jip_keyword,
    'assignkeyword': jip_keyword,
    'messageexalt': message_ex_alt,
    'basegetitemcount': base_inventory,
    'baseadditem': base_inventory,
    'baseremoveitem': base_inventory,
    **dict.fromkeys(('sv_find', 'sv_count', 'sv_replace', 'sv_insert', 'sv_substring', 'sv_compare'), sv_call),
    **dict.fromkeys(_INI_FUNCS, ini_call),
    **dict.fromkeys(_INI_DEFAULT_FUNCS, ini_default_call),
    **dict.fromkeys(_AUXVAR_SPECS, aux_var_call),
    **dict.fromkeys(_REFMAP_SPECS, ref_map_call),
}
