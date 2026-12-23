"""JIP LN ScriptRunner bootloader discovery and synthesis (`NVSE\\Plugins\\Scripts\\{gr,ln,gl}_*.txt`).

Modern FNV mods (Goodies, ExtraGoodies, YUPDate, Agua Fria, Bad Touch, Sunshine On My Shoulders) put their startup
`call FooOnLoadUDF` lines in loose text files under `NVSE\\Plugins\\Scripts\\`. When converting a non-vanilla mod on
Fallout 4, `attach` wraps any discovered `gr_` (game restart) and `ln_`/`gl_` (load/new game) files into one
synthetic Quest script (`F3NVScriptRunner_<stem>`) using `begin MenuMode 4` + `GetGameRestarted`/`GetGameLoaded`, so
it flows through the normal script converter and `udf_fallout4.finish_calls` (binding every callee UDF's forms).
See: docs/fork/nvse_script_language.md
"""

import re
from pathlib import Path

from fo4_import.base.source import GAME_PLUGINS, asset_dirs, plugin_name, source_data
from script_convert import mcm_extender
from script_convert.constants import safe_property_name
from script_convert.target import is_fallout4

#: EditorID prefix of the synthesized ScriptRunner Quest script.
RUNNER_PREFIX = 'F3NVScriptRunner_'
#: Synthetic FormID key registered as Quest type (1) on CrossRefGraph.
RUNNER_FORMID = 'F3NV_SR'
#: Vanilla game and official DLC filenames (lowercase), never scanned for loose ScriptRunner files.
_VANILLA = frozenset(name.lower() for names in GAME_PLUGINS.values() for name in names)
#: Base game ESM filenames; a source directory holding one is a shared game Data folder, not a single mod.
_BASE_ESMS = ('FalloutNV.esm', 'Fallout3.esm')
#: Filename prefixes for game-restart (`gr_`) and load/new-game (`ln_`, `gl_`) ScriptRunner files.
_RESTART_PREFIXES = ('gr_',)
_LOAD_PREFIXES = ('ln_', 'gl_')
#: Matches a ScriptRunner line invoking a named UDF (`call FooUDF`).
_CALL_RE = re.compile(r'^\s*call\s+([A-Za-z_]\w*)\b', re.I)


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

def script_edid(plugin: str) -> str:
    """Deterministic EditorID of the ScriptRunner quest script for `plugin`."""
    return RUNNER_PREFIX + safe_property_name(Path(plugin).stem)


def is_vanilla_plugin(plugin: str) -> bool:
    """True for FO3/FNV base ESMs and official DLC plugins."""
    return Path(plugin).name.lower() in _VANILLA


def mod_dirs(export_dir) -> tuple:
    """Asset roots of a non-vanilla mod: `asset_dirs(export_dir)`, their ingested `misc/` subfolders and `source_data`."""
    base = list(asset_dirs(export_dir))
    data = source_data(export_dir)
    if data and data.is_dir() and data not in base and not any((data / esm).exists() for esm in _BASE_ESMS):
        base.append(data)
    roots = []
    for root in base:
        roots.append(root)
        misc = Path(root) / 'misc'
        if misc.is_dir() and misc not in roots:
            roots.append(misc)
    return tuple(roots)


def _scripts_dir(root: Path) -> 'Path | None':
    """Case-insensitive `NVSE/Plugins/Scripts` folder under `root`, or None."""
    cur = root
    for part in ('nvse', 'plugins', 'scripts'):
        if not cur.is_dir():
            return None
        match = next((p for p in cur.iterdir() if p.is_dir() and p.name.lower() == part), None)
        if match is None:
            return None
        cur = match
    return cur


def find_scripts(dirs: tuple) -> tuple:
    """([gr_*.txt paths], [ln_*/gl_*.txt paths]) found under `dirs`, deduplicated by lowercase name and sorted."""
    gr, ln, seen = [], [], set()
    for base in dirs:
        folder = _scripts_dir(Path(base))
        if not folder:
            continue
        for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
            low = path.name.lower()
            if not path.is_file() or not low.endswith('.txt') or low in seen:
                continue
            seen.add(low)
            if low.startswith(_RESTART_PREFIXES):
                gr.append(path)
            elif low.startswith(_LOAD_PREFIXES):
                ln.append(path)
    return gr, ln


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------

def _read_lines(path: Path) -> list:
    """Non-empty lines of ScriptRunner text file `path`."""
    return [line for line in path.read_text(encoding='cp1252', errors='replace').splitlines() if line.strip()]


def synthesize(edid: str, gr_files: list, ln_files: list, mcm_configs: 'list | None' = None) -> str:
    """TES4 Quest script source (`begin MenuMode 4`) running `gr_files` on restart, `ln_files` on load/new game,
    and FO4 MCM live-sync handlers for `mcm_configs`."""
    mcm = mcm_configs or []
    lines = [f'scn {edid}']
    if mcm:
        lines.append('short TES4_McmDirty')
    lines.append('begin MenuMode 4')
    if gr_files:
        lines.append('  if (GetGameRestarted)')
        for path in gr_files:
            lines.append(f'    ; ScriptRunner {path.name}')
            lines += [f'    {ln}' for ln in _read_lines(path)]
        lines.append('  endif')
    if ln_files:
        lines.append('  if (GetGameLoaded)')
        for path in ln_files:
            lines.append(f'    ; ScriptRunner {path.name}')
            lines += [f'    {ln}' for ln in _read_lines(path)]
        lines.append('  endif')
    if mcm:
        lines += mcm_extender.sync_tes4_lines(mcm)
    lines.append('end')
    return '\n'.join(lines) + '\n'


def _belongs(path: Path, own_scpts: set) -> bool:
    """True unless `path` calls a UDF missing from `own_scpts`."""
    targets = [m.group(1).lower() for ln in _read_lines(path) if (m := _CALL_RE.match(ln))]
    return not targets or all(name in own_scpts for name in targets)


def attach(export_dir: str, ctx: dict) -> bool:
    """Append a synthetic ScriptRunner SCPT to `ctx['scpt_work']` for a non-vanilla Fallout 4 mod; True if added."""
    if not (is_fallout4() and export_dir):
        return False
    try:
        plugin = plugin_name(export_dir)
    except SystemExit:
        return False
    if is_vanilla_plugin(plugin):
        return False
    dirs = mod_dirs(export_dir)
    own_scpts = {r['EditorID'].lower() for r in ctx['scpt_work'] if r.get('EditorID')}
    gr, ln = find_scripts(dirs)
    gr = [p for p in gr if _belongs(p, own_scpts)]
    ln = [p for p in ln if _belongs(p, own_scpts)]
    mcm = mcm_extender.find_configs(dirs, plugin)
    if not (gr or ln or mcm):
        return False
    edid = script_edid(plugin)
    xref = ctx['initargs'][0]
    xref.script_formid_to_type[RUNNER_FORMID] = 1
    ctx['scpt_work'].append({'FormID': RUNNER_FORMID, 'EditorID': edid, 'SCTX': synthesize(edid, gr, ln, mcm)})
    ctx['stats']['scpt_total'] += 1
    return True
