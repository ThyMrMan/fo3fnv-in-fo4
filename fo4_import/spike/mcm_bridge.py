"""Generate Fallout 4 Mod Configuration Menu (`Data\\MCM\\Config\\<mod>\\`) files from FNV MCM Extender JSONs.

Translates each mod's `misc\\MCM\\*.json` (plus `MCM\\Translations\\*.ini` and `Config\\<saveFile>`) into a native
FO4 MCM `config.json` + `settings.ini` pair. User edits written by FO4 MCM to `Data\\MCM\\Settings\\<mod>.ini`
overlay `Data\\Config\\<saveFile>` inside `F3NV.dll`'s INI readers, while `F3NVScriptRunner_<stem>` syncs quest
variables and dispatches `MCMExtUpdate` when PauseMenu closes.
See: docs/fork/nvse_script_language.md
"""

import json
from pathlib import Path

from script_convert import mcm_extender as me
from script_convert.constants import papyrus_script_name
from script_convert.script_runner import is_vanilla_plugin, mod_dirs

#: FO4 MCM `sourceType` by normalized storage kind (`ModSetting*` and `PropertyValue*`).
_MOD_SOURCES = {'bool': 'ModSettingBool', 'int': 'ModSettingInt', 'float': 'ModSettingFloat'}
_PROP_SOURCES = {'bool': 'PropertyValueBool', 'int': 'PropertyValueInt', 'float': 'PropertyValueFloat'}


# ---------------------------------------------------------------------------
# Control conversion
# ---------------------------------------------------------------------------

def _format_string(opt: dict, kind: str) -> str:
    """FO4 MCM slider `formatString` matching FNV `scale.valueDecimal` and optional prefix/suffix."""
    decimals = int((opt.get('scale') or {}).get('valueDecimal', 0)) if kind == 'float' else 0
    core = '{' + str(max(0, min(decimals, 2))) + '}'
    prefix = str(opt.get('prefix') or '')
    suffix = str(opt.get('suffix') or '')
    return f'{prefix}{core}{suffix}'


def _value_options(config: dict, opt: dict, var: dict, kind: str, plugin: str, quest_info: dict) -> tuple:
    """`(control_id, valueOptions)` for one FNV MCM option: `ModSetting*` with `configINI`, else `PropertyValue*`."""
    ini = str(var.get('configINI') or '').strip()
    if ini:
        cid = me.fo4_setting_id(ini)
        opts: dict = {'sourceType': _MOD_SOURCES[kind]}
    else:
        cid = ''
        form = str(var.get('form') or '').strip()
        num_var = str(var.get('numVar') or '').strip()
        qfid, qscript = quest_info.get(form.lower(), (0, ''))
        if not (qfid and qscript and num_var):
            return '', {}
        opts = {
            'sourceType': _PROP_SOURCES[kind],
            'sourceForm': f'{plugin}|{qfid & 0xFFFFFF:X}',
            'scriptName': qscript,
            'propertyName': num_var,
        }
    if opt.get('type') == me.OPT_SLIDER:
        scale = opt.get('scale') or {}
        opts['min'] = scale.get('valueMin', 0)
        opts['max'] = scale.get('valueMax', 100)
        opts['step'] = scale.get('valueIncrement', 1)
        opts['formatString'] = _format_string(opt, kind)
    elif opt.get('type') == me.OPT_CHOICE:
        opts['options'] = [me.translate(config, s) for s in (opt.get('strings') or ())]
    return cid, opts


def _control(config: dict, opt: dict, plugin: str, quest_info: dict) -> 'dict | None':
    """One FO4 MCM `content` entry from FNV MCM Extender option `opt`, or None if unsupported."""
    otype = opt.get('type')
    text = me.translate(config, opt.get('title', ''))
    if otype == me.OPT_HEADER:
        return {'type': 'section', 'text': text} if text else None
    kind_name = {me.OPT_TOGGLE: 'switcher', me.OPT_SLIDER: 'slider', me.OPT_CHOICE: 'stepper'}.get(otype)
    if not kind_name or not opt.get('vars'):
        return None
    var = opt['vars'][0]
    kind = me.setting_kind(opt, var)
    cid, vopts = _value_options(config, opt, var, kind, plugin, quest_info)
    if not vopts:
        return None
    entry: dict = {'type': kind_name, 'text': text, 'valueOptions': vopts}
    if cid:
        entry['id'] = cid
    help_text = me.translate(config, opt.get('mouse', ''))
    if help_text:
        entry['help'] = help_text
    return entry


def build_config(config: dict, plugin: str, quest_info: 'dict | None' = None) -> dict:
    """Convert one FNV MCM Extender JSON dict into a FO4 MCM `config.json` dict."""
    qinfo = quest_info or {}
    submenus = me.iter_submenus(config)
    pages = []
    uses_v2 = len(submenus) > 1
    for _sid, sub in submenus:
        items = [c for opt in me.ordered_options(sub) if (c := _control(config, opt, plugin, qinfo))]
        if not items:
            continue
        if any(c.get('type') == 'stepper' for c in items):
            uses_v2 = True
        pages.append({'pageDisplayName': me.translate(config, sub.get('listTitle', sub.get('pageTitle', 'Options'))),
                      'content': items})
    out: dict = {
        'modName': me.fo4_mod_name(config),
        'displayName': me.translate(config, config.get('displayName', config['modName'])),
        'minMcmVersion': 2 if uses_v2 else 1,
    }
    if len(pages) == 1:
        out['content'] = pages[0]['content']
    else:
        out['pages'] = pages
    return out


# ---------------------------------------------------------------------------
# Default settings.ini
# ---------------------------------------------------------------------------

def _parse_ini(path: Path) -> dict:
    """Read an INI file into `{section: {key: value}}`, preserving case while deduplicating case-insensitively."""
    sections: dict = {}
    if not path.is_file():
        return sections
    cur = ''
    for raw in path.read_text(encoding='cp1252', errors='replace').splitlines():
        line = raw.strip()
        if not line or line.startswith((';', '#')):
            continue
        if line.startswith('[') and line.endswith(']'):
            cur = line[1:-1].strip()
            sections.setdefault(cur, {})
            continue
        if '=' in line and cur:
            k, v = line.split('=', 1)
            sections[cur][k.strip()] = v.split(';', 1)[0].strip()
    return sections


def _format_default(value, kind: str) -> str:
    """INI default spelling for `value` (`0`/`1` for bool, integer for int, decimal for float)."""
    if kind == 'bool':
        return '1' if value else '0'
    if kind == 'int':
        return str(int(round(float(value)))) if isinstance(value, (int, float)) else str(value)
    return str(float(value)) if isinstance(value, (int, float)) else str(value)


def build_settings_ini(config: dict, base_ini: 'Path | None') -> str:
    """Merged `settings.ini` text: `base_ini` values plus any defaults declared in `config` missing from `base_ini`."""
    sections = _parse_ini(base_ini) if base_ini else {}
    sec_low = {s.lower(): s for s in sections}
    for _sid, sub in me.iter_submenus(config):
        for opt in me.ordered_options(sub):
            for var in opt.get('vars') or ():
                sec, key = me.split_ini_setting(var.get('configINI', ''))
                if not (sec and key):
                    continue
                target_sec = sec_low.setdefault(sec.lower(), sec)
                bucket = sections.setdefault(target_sec, {})
                if not any(k.lower() == key.lower() for k in bucket):
                    bucket[key] = _format_default(var.get('default', 0), me.setting_kind(opt, var))
    lines = []
    for sec, kv in sections.items():
        lines.append(f'[{sec}]')
        lines += [f'{k}={v}' for k, v in kv.items()]
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


# ---------------------------------------------------------------------------
# Installation
# ---------------------------------------------------------------------------

def _quest_info(builder) -> dict:
    """`{quest_edid_lower: (fo4_formid, papyrus_script_name)}` for fallback `PropertyValue*` controls."""
    if builder is None or not getattr(builder, 'quests', None):
        return {}
    out = {}
    scripts = getattr(builder, 'scripts', None)
    for edid, fid in getattr(builder, 'quest_edids', {}).items():
        qscript = getattr(scripts, 'quest_scripts', {}).get(edid.lower(), '') if scripts else ''
        if qscript:
            out[edid.lower()] = (fid, papyrus_script_name(qscript))
    return out


def install(export_dir: Path, data_dir: Path, plugin: str, builder=None) -> int:
    """Write `Data/MCM/Config/<mod>/` (`config.json`, `settings.ini`) for each matching FNV MCM JSON; files written."""
    if is_vanilla_plugin(plugin):
        return 0
    configs = me.find_configs(mod_dirs(export_dir), plugin)
    if not configs:
        return 0
    qinfo = _quest_info(builder)
    written = 0
    for cfg in configs:
        fo4_cfg = build_config(cfg, plugin, qinfo)
        if not (fo4_cfg.get('content') or fo4_cfg.get('pages')):
            continue
        mod = fo4_cfg['modName']
        folder = Path(data_dir) / 'MCM' / 'Config' / mod
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'config.json').write_text(json.dumps(fo4_cfg, indent=2) + '\n', encoding='utf-8')
        save = str(cfg.get('saveFile') or f'{mod}.ini').strip()
        base_ini = Path(data_dir) / 'Config' / save
        (folder / 'settings.ini').write_text(build_settings_ini(cfg, base_ini), encoding='utf-8')
        written += 2
    return written
