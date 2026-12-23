"""FNV MCM Extender JSON discovery, translation and FO4 bridge helpers.

Reads `MCM\\*.json` and `MCM\\Translations\\*.ini` shipped by modern FNV mods (Goodies, YUPDate, Agua Fria),
filtering to configs whose `requirements` match the active plugin. Shared by `fo4_import.spike.mcm_bridge`
(generating FO4 `Data\\MCM\\Config\\<mod>\\config.json` + `settings.ini`) and `script_convert.script_runner`
(synthesizing live `OnMCMSettingChange` + `PauseMenu`-close quest-var sync and `MCMExtUpdate` dispatch).
See: docs/fork/nvse_script_language.md
"""

import json
from pathlib import Path

from script_convert.constants import papyrus_quoted

#: FNV MCM Extender option types: 0 header/image, 1 string choice, 2 slider, 5 toggle.
OPT_HEADER, OPT_CHOICE, OPT_SLIDER, OPT_TOGGLE = 0, 1, 2, 5


# ---------------------------------------------------------------------------
# Discovery and translations
# ---------------------------------------------------------------------------

def _child_dir(root: Path, name: str) -> 'Path | None':
    """Case-insensitive direct child directory `name` under `root`, or None."""
    if not root.is_dir():
        return None
    low = name.lower()
    return next((p for p in root.iterdir() if p.is_dir() and p.name.lower() == low), None)


def _matches_plugin(data: dict, plugin: str, json_stem: str) -> bool:
    """True when `data`'s `requirements` target `plugin` (or absent and `json_stem` matches `plugin`)."""
    reqs = [r.get('file', '') for r in data.get('requirements', ())
            if isinstance(r, dict) and r.get('type', '').lower() == 'file' and r.get('file')]
    if reqs:
        return any(req.lower() == plugin.lower() for req in reqs)
    return json_stem.lower() == Path(plugin).stem.lower()


def _load_translations(mcm_dir: Path, stems: tuple) -> dict:
    """`{$Key: Value}` strings from `MCM/Translations/<stem>.ini` (case-insensitive stem match)."""
    tdir = _child_dir(mcm_dir, 'translations')
    if not tdir:
        return {}
    wanted = {s.lower() for s in stems if s}
    out = {}
    for path in sorted(tdir.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_file() or path.suffix.lower() != '.ini' or path.stem.lower() not in wanted:
            continue
        for raw in path.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            line = raw.strip()
            if not line or line.startswith((';', '[', '#')) or '=' not in line:
                continue
            key, val = line.split('=', 1)
            out[key.strip()] = val.strip()
    return out


def find_configs(dirs: tuple, plugin: str) -> list:
    """Matching FNV MCM Extender configs under `dirs` for `plugin`, each with `_strings` translations attached."""
    configs, seen = [], set()
    for base in dirs:
        mcm = _child_dir(Path(base), 'mcm')
        if not mcm:
            continue
        for path in sorted(mcm.iterdir(), key=lambda p: p.name.lower()):
            if not path.is_file() or path.suffix.lower() != '.json':
                continue
            try:
                data = json.loads(path.read_text(encoding='utf-8-sig'))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict) or not data.get('modName') or not isinstance(data.get('submenus'), dict):
                continue
            if not _matches_plugin(data, plugin, path.stem):
                continue
            key = data['modName'].lower()
            if key in seen:
                continue
            seen.add(key)
            data['_strings'] = _load_translations(mcm, (path.stem, data['modName']))
            data['_source'] = str(path)
            configs.append(data)
    return configs


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

def translate(config: dict, text: str) -> str:
    """Resolve a `$Key` translation token in `config`, returning `text` unchanged when literal or absent."""
    if not isinstance(text, str) or not text:
        return ''
    strings = config.get('_strings') or {}
    return strings.get(text, text) if text.startswith('$') else text


def fo4_mod_name(config: dict) -> str:
    """FO4 MCM `modName`, matching `saveFile` stem so its settings INI overlays Config."""
    save = str(config.get('saveFile') or '').strip()
    return Path(save).stem if save else str(config['modName']).strip()


def fo4_setting_id(config_ini: str) -> str:
    """Convert FNV `Section:Key` into FO4 MCM `Key:Section`."""
    section, key = split_ini_setting(config_ini)
    return f'{key}:{section}' if section and key else ''


def split_ini_setting(config_ini: str) -> tuple:
    """Split FNV `Section:Key` (or `/` / `\\` delimited) into `(section, key)`, or `('', '')`."""
    if not isinstance(config_ini, str):
        return '', ''
    for sep in (':', '/', '\\'):
        if sep in config_ini:
            sec, key = config_ini.split(sep, 1)
            if sec.strip() and key.strip():
                return sec.strip(), key.strip()
    return '', ''


def _is_image_option(opt: dict) -> bool:
    """True for splash/banner image options (`type == 0` with `filename`, no `vars`)."""
    return opt.get('type') == OPT_HEADER and bool(opt.get('filename')) and not opt.get('vars')


def ordered_options(submenu: dict) -> list:
    """Submenu options in reading order: odd-then-even for 2-column FNV layouts, numeric order otherwise."""
    raw = [(int(k), v) for k, v in submenu.get('options', {}).items() if k.isdigit() and isinstance(v, dict)]
    if submenu.get('columns') == 2:
        raw.sort(key=lambda kv: (kv[0] % 2 == 0, kv[0]))
    else:
        raw.sort(key=lambda kv: kv[0])
    return [opt for _k, opt in raw if not _is_image_option(opt)]


def iter_submenus(config: dict) -> list:
    """Non-empty, non-splash `(sid, submenu)` entries sorted by numeric submenu id."""
    out = []
    for sid, sub in sorted(config.get('submenus', {}).items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999):
        if isinstance(sub, dict) and sub.get('enable', 1) and ordered_options(sub):
            out.append((sid, sub))
    return out


def setting_kind(opt: dict, var: dict) -> str:
    """FO4 setting storage kind (`'bool'`, `'int'`, or `'float'`) for one FNV MCM option/var pair."""
    otype = opt.get('type')
    if otype == OPT_TOGGLE:
        return 'bool'
    if otype == OPT_CHOICE:
        return 'int'
    scale = opt.get('scale') or {}
    step = scale.get('valueIncrement', 1)
    default = var.get('default', 0)
    num_var = str(var.get('numVar') or '')
    _, key = split_ini_setting(var.get('configINI', ''))
    if (scale.get('valueDecimal', 0) > 0
            or (isinstance(step, float) and not step.is_integer())
            or (isinstance(default, float) and not default.is_integer())
            or num_var[:1].lower() == 'f' or key[:1].lower() == 'f'):
        return 'float'
    return 'int'


def iter_var_bindings(config: dict) -> list:
    """Deduplicated `(form, numVar, configINI, default)` tuples across every option in `config`."""
    out, seen = [], set()
    for _sid, sub in iter_submenus(config):
        for opt in ordered_options(sub):
            for var in opt.get('vars') or ():
                form = str(var.get('form') or '').strip()
                num_var = str(var.get('numVar') or '').strip()
                ini = str(var.get('configINI') or '').strip()
                if not (form and num_var and ini):
                    continue
                key = (form.lower(), num_var.lower())
                if key in seen:
                    continue
                seen.add(key)
                out.append((form, num_var, ini, var.get('default', 0)))
    return out


# ---------------------------------------------------------------------------
# ScriptRunner live-sync TES4 synthesis
# ---------------------------------------------------------------------------

def sync_tes4_lines(configs: list) -> list:
    """TES4 lines registering `OnMCMSettingChange` + `PauseMenu`-close sync/dispatch for `configs`."""
    out = []
    for cfg in configs:
        fnv_mod = str(cfg['modName']).strip()
        fo4_mod = fo4_mod_name(cfg)
        save_file = str(cfg.get('saveFile') or f'{fo4_mod}.ini').strip()
        bindings = iter_var_bindings(cfg)
        out.append(f'  ; MCM bridge: {fnv_mod}')
        out.append(f'  SetEventHandler "OnMCMSettingChange|{fo4_mod}" (begin Function {{}}')
        out.append('    set TES4_McmDirty to 1')
        out.append('  end)')
        out.append('  SetOnMenuCloseEventHandler (begin Function {int iMenuID}')
        out.append('    if TES4_McmDirty')
        out.append('      set TES4_McmDirty to 0')
        for form, num_var, ini, default in bindings:
            dflt = float(default) if isinstance(default, (int, float)) else 0.0
            dstr = str(int(dflt)) if dflt.is_integer() else repr(dflt)
            out.append(f'      {form}.{num_var} = GetINIFloatOrDefault {papyrus_quoted(ini)} {papyrus_quoted(save_file)} {dstr}')
        out.append(f'      DispatchEventAlt "MCMExtUpdate" {papyrus_quoted(fnv_mod)}')
        out.append('    endif')
        out.append('  end) 1 1013')
    return out
