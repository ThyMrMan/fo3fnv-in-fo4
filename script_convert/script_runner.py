"""JIP LN ScriptRunner bootloader discovery and synthesis (`NVSE\\Plugins\\Scripts\\{gr,ln,gl}_*.txt`).

Modern FNV mods (Goodies, ExtraGoodies, YUPDate, Agua Fria, Bad Touch, Sunshine On My Shoulders) put their startup
`call FooOnLoadUDF` lines in loose text files under `NVSE\\Plugins\\Scripts\\`. When converting a non-vanilla mod on
Fallout 4, `attach` wraps any discovered `gr_` (game restart) and `ln_`/`gl_` (load/new game) files into one
synthetic Quest script (`F3NVScriptRunner_<stem>`) using `begin MenuMode 4` + `GetGameRestarted`/`GetGameLoaded`, so
it flows through the normal script converter and `udf_fallout4.finish_calls` (binding every callee UDF's forms).
The functions those files and the plugin's own scripts load with `CompileScript` are added as scripts of their own.
See: docs/fork/nvse_script_language.md#function-files
"""

import os
import re
from pathlib import Path

from fo4_import.base.source import GAME_PLUGINS, asset_dirs, plugin_name, source_data
from script_convert import mcm_extender
from script_convert.constants import safe_property_name
from script_convert.source import file_functions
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
#: Matches a ScriptRunner line invoking a named UDF (`call FooUDF`), not one from a file (`call CompileScript "..."`).
_CALL_RE = re.compile(r'^\s*call\s+(?!CompileScript\b)([A-Za-z_]\w*)\b', re.I)
#: Where ScriptRunner files and the functions `CompileScript` loads are, under a mod's root.
_RUNNER_DIR, _FUNCTION_DIR = ('nvse', 'plugins', 'scripts'), 'user_defined_functions'
#: The names of the files a function can be in.
_FUNCTION_FILES = ('.gek', '.txt')
#: FormID keys of the scripts made of function files: this, then their number.
_FUNCTION_FORMID = 'F3NV_FN'
#: The kinds of record in the pipeline's context whose scripts can name a function file.
_WORK = ('scpt_work', 'info_work', 'qust_work', 'pack_work', 'term_work', 'perk_work')
#: A block of a function or lambda opening or closing on a line, and an early end of the script.
_OPENS, _CLOSES, _RETURNS = (re.compile(p, re.I) for p in (r'\bbegin\s+function\b', r'^\s*end\b', r'^\s*return\b'))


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


def _folder(root: Path, parts: tuple) -> 'Path | None':
    """The folder `parts` (lower case, matched in any case) under `root`, or None."""
    cur = root
    for part in parts:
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
        folder = _folder(Path(base), _RUNNER_DIR)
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


def function_files(dirs: tuple) -> dict:
    """{script EditorID (lower): file} of the function files under `dirs`, an earlier folder's first.

    One outside the functions' own folder is named by the way there from it, as `..\\Other\\On.gek`.
    """
    out = {}
    for nvse in filter(None, (_folder(Path(base), ('nvse',)) for base in dirs)):
        paths = (p for p in nvse.rglob('*') if p.suffix.lower() in _FUNCTION_FILES and p.is_file())
        ways = sorted((os.path.relpath(str(p).lower(), str(nvse / _FUNCTION_DIR).lower()), p) for p in paths)
        for way, path in sorted(ways, key=lambda pair: pair[0].startswith('..')):
            out.setdefault(file_functions.script_name(way).lower(), path)
    return out


def _named_files(texts, files: dict) -> dict:
    """{EditorID: source} of the `files` that `texts` load, and those that they load in turn."""
    found, queue = {}, list(texts)
    while queue:
        for path in file_functions.USE.findall(queue.pop()):
            name = file_functions.script_name(path)
            if name not in found and name.lower() in files:
                found[name] = f'scn {name}\n{_read(files[name.lower()])}'
                queue.append(found[name])
    return dict(sorted(found.items()))


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------

def _read(path: Path) -> str:
    """A script file's text."""
    return path.read_text(encoding='cp1252', errors='replace')


def _read_lines(path: Path) -> list:
    """Non-empty lines of ScriptRunner text file `path`."""
    return [line for line in _read(path).splitlines() if line.strip()]


def _run_lines(paths: list, early: dict) -> list:
    """The lines running ScriptRunner files `paths`: their own, or a call of the one in `early` (_early_files)."""
    lines = []
    for path in paths:
        name = file_functions.script_name(f'run {path.name}')
        lines.append(f'    ; ScriptRunner {path.name}')
        lines += [f'    call {name}'] if name in early else [f'    {ln}' for ln in _read_lines(path)]
    return lines


def synthesize(edid: str, gr_files: list, ln_files: list, mcm_configs: 'list | None' = None, early=()) -> str:
    """TES4 Quest script source (`begin MenuMode 4`) running `gr_files` on restart, `ln_files` on load/new game,
    and FO4 MCM live-sync handlers for `mcm_configs`; files in `early` run as functions (_early_files)."""
    mcm = mcm_configs or []
    lines = [f'scn {edid}']
    if mcm:
        lines.append('short TES4_McmDirty')
    lines.append('begin MenuMode 4')
    if gr_files:
        lines += ['  if (GetGameRestarted)', *_run_lines(gr_files, early), '  endif']
    if ln_files:
        lines += ['  if (GetGameLoaded)', *_run_lines(ln_files, early), '  endif']
    if mcm:
        lines += mcm_extender.sync_tes4_lines(mcm)
    lines.append('end')
    return '\n'.join(lines) + '\n'


def _ends_early(path: Path) -> bool:
    """Whether ScriptRunner file `path` returns outside a function it holds."""
    depth = 0
    for line in _read_lines(path):
        if not depth and _RETURNS.match(line):
            return True
        depth += len(_OPENS.findall(line)) - bool(depth and _CLOSES.match(line))
    return False


def _early_files(paths: list) -> dict:
    """{EditorID: source} of the `paths` that end early, made functions."""
    names = {path: file_functions.script_name(f'run {path.name}') for path in paths if _ends_early(path)}
    return {name: '\n'.join([f'scn {name}', 'begin Function {}', *_read_lines(path), 'end'])
            for path, name in names.items()}


def _belongs(path: Path, own_scpts: set) -> bool:
    """True unless `path` calls a UDF missing from `own_scpts`."""
    targets = [m.group(1).lower() for ln in _read_lines(path) if (m := _CALL_RE.match(ln))]
    return not targets or all(name in own_scpts for name in targets)


def _strings(value):
    """Every string in `value`: a record, or the pair or list of them that is one package's or terminal's work."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list, tuple)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _strings(item)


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
    early = _early_files([*gr, *ln]) if len(gr) + len(ln) + bool(mcm) > 1 else {}
    runner = synthesize(script_edid(plugin), gr, ln, mcm, early) if gr or ln or mcm else ''
    files = function_files(dirs)
    texts = [text for kind in _WORK for text in _strings(ctx.get(kind, ()))
             if file_functions.COMMAND in text.lower()] if files else []
    for number, (name, text) in enumerate({**early, **_named_files([*texts, runner, *early.values()], files)}.items()):
        _add_script(ctx, f'{_FUNCTION_FORMID}{number}', name, text)
    if runner:
        _add_script(ctx, RUNNER_FORMID, script_edid(plugin), runner)
    return bool(runner)


def _add_script(ctx: dict, formid: str, edid: str, text: str) -> None:
    """Give the pipeline's `ctx` a script no record holds; other scripts can call it by name."""
    xref = ctx['initargs'][0]
    xref.script_formid_to_type[formid] = 1
    if formid != RUNNER_FORMID:
        xref.edid_to_formid[edid.lower()] = formid
        xref.formid_to_edid[formid] = xref.script_formid_to_edid[formid] = edid
        xref.record_type[formid] = 'SCPT'
        if 'setfunctionvalue' in text.lower():
            xref.user_functions.sources[edid.lower()] = text
    ctx['scpt_work'].append({'FormID': formid, 'EditorID': edid, 'SCTX': text})
    ctx['stats']['scpt_total'] += 1
