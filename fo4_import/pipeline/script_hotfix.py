"""The MO2 mods fo4_hotfix ships changed scripts into between builds: which one a plugin's go to, installing them,
keeping the versions other mods have of them, and clearing them once a build holds them.

See: docs/fork/fo4_hotfix.md#where
"""

import json
import math
import shutil
import time
from collections import defaultdict
from pathlib import Path

from fo4_import.base.ba2_pack import data_file
from fo4_import.pipeline.build_steps import stamp_path
from fo4_import.pipeline.script_versions import game_of, hidden, installed

#: Per source game, the MO2 mod holding the changed scripts of the game and its DLC.
HOTFIX_MODS = {'fnv': 'F3NV - Hotfix', 'fo3': 'F3NV - Fallout 3 Hotfix'}
#: A converted mod's hotfix mod is the mod's own folder name and this.
MOD_SUFFIX = ' Hotfix'
#: A hotfix mod's record of its files: {plugin: {'shipped': epoch seconds, 'files': [relative paths]}}, and KEPT.
HOTFIX_MANIFEST = 'F3NV_Hotfix.json'
#: The manifest entry of a mod's own versions, as built, of scripts another hotfix ships: {'plugin', 'files'}.
KEPT = 'as built'


def hotfix_mod(mods: Path, plugin: Path) -> Path:
    """The mod in `mods` for `plugin`'s hotfix: its game's for the game and its DLC, else the mod's own.
    See: docs/fork/fo4_hotfix.md#where
    """
    game = game_of(plugin.name)
    if game:
        return mods / HOTFIX_MODS[game]
    if plugin.parent.parent == mods:
        return mods / (plugin.parent.name + MOD_SUFFIX)
    found = (p.parent.name for p in installed(mods) if p.name == plugin.name)
    return mods / (next(found, f'F3NV - {plugin.stem}') + MOD_SUFFIX)


def hotfix_mods(mods: Path) -> list:
    """The folders of `mods` with a hotfix manifest, an older release's too."""
    return [path.parent for path in sorted(mods.glob(f'*/{HOTFIX_MANIFEST}'))]


def read_manifest(mod: Path) -> dict:
    """The hotfix mod's manifest (HOTFIX_MANIFEST); empty without one."""
    path = mod / HOTFIX_MANIFEST
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def owners(mod: Path) -> dict:
    """{file: the last shipped entry listing it, so whose it is} of hotfix mod `mod`."""
    entries = sorted(read_manifest(mod).items(), key=lambda kv: kv[1].get('shipped', 0))
    return {rel: name for name, entry in entries for rel in entry['files'] if (mod / rel).is_file()}


def _write_manifest(mod: Path, manifest: dict) -> None:
    """Write the hotfix mod's `manifest`."""
    (mod / HOTFIX_MANIFEST).write_text(json.dumps(manifest, indent=1) + '\n', encoding='utf-8')


def _forget(mod: Path, manifest: dict, plugin: str) -> int:
    """Delete `plugin`'s hotfix files, but one an entry shipped later wrote over, and its manifest entry; how many
    files it had."""
    entry = manifest.pop(plugin, {'files': []})
    later = {rel.lower() for other in manifest.values() for rel in other['files']
             if other.get('shipped', 0) > entry.get('shipped', 0)}
    for rel in entry['files']:
        if rel.lower() not in later:
            (mod / rel).unlink(missing_ok=True)
    return len(entry['files'])


def install_hotfix(mod: Path, plugin: str, pex: list, shipped: float) -> int:
    """`plugin`'s hotfix: its earlier files deleted, compiled scripts `pex` copied into `mod`/Scripts and listed,
    dated `shipped` (when the hotfix began); how many."""
    manifest = read_manifest(mod)
    _forget(mod, manifest, plugin)
    (mod / 'Scripts').mkdir(parents=True, exist_ok=True)
    for path in pex:
        shutil.copyfile(path, mod / 'Scripts' / path.name)
    manifest[plugin] = {'shipped': shipped, 'files': sorted(f'Scripts/{p.name}' for p in pex)}
    _write_manifest(mod, manifest)
    return len(pex)


def replace_hotfix(mods: Path, plugin: Path, pex: list, shipped: float) -> Path:
    """install_hotfix into `plugin`'s hotfix mod in `mods`, then settle() every mod; the hotfix mod. First the plugin's
    earlier hotfix goes from every one, and those the installed builds already hold."""
    ends = {**{p.name: build_started(p) for p in installed(mods)}, plugin.name: math.inf}
    for mod in hotfix_mods(mods):
        for name, started in ends.items():
            clear_hotfix(mod, name, started)
    mod = hotfix_mod(mods, plugin)
    install_hotfix(mod, plugin.name, pex, shipped)
    settle(mods, {p.name for p in installed(mods)})
    return mod


def build_started(plugin: Path) -> float:
    """When `plugin`'s build began (its stamp); 0 when it did not finish."""
    stamp = json.loads(stamp_path(plugin).read_text(encoding='utf-8'))
    return time.mktime(time.strptime(stamp['started'], '%Y-%m-%d %H:%M:%S')) if stamp.get('status') == 'finished' else 0


def clear_hotfix(mod: Path, plugin: str, started: float) -> int:
    """Delete `plugin`'s hotfix files when its build, `started` then, began after the hotfix (so holds it); how
    many. A hotfix newer than the build stays, as the build lacks it.
    See: docs/fork/fo4_hotfix.md#clearing
    """
    manifest = read_manifest(mod)
    entry = manifest.get(plugin)
    if not entry or entry['shipped'] > started:
        return 0
    gone = _forget(mod, manifest, plugin)
    _write_manifest(mod, manifest)
    return gone


def clear_built(mods: Path, plugin: Path, started: float) -> None:
    """clear_hotfix for built `plugin`, now in a mod of MO2 folder `mods`, in every hotfix mod there, saying how many
    went; then settle() it. Nothing for a build outside MO2, which has no hotfix mod beside it.
    See: docs/fork/fo4_hotfix.md#clearing
    """
    folders = hotfix_mods(mods)
    for mod in folders:
        gone = clear_hotfix(mod, plugin.name, started)
        if gone:
            print(f'{gone} hotfix scripts of {plugin.name} cleared from {mod.name}: the build holds them')
    if folders:
        settle(mods, {plugin.name})


def loose_scripts(mods: Path) -> dict:
    """{hotfix mod in `mods`: {script: the manifest entry whose it is (owners)}}."""
    return {mod: {Path(rel).stem: name for rel, name in owners(mod).items()} for mod in hotfix_mods(mods)}


def settle(mods: Path, built: set) -> None:
    """Make each converted mod's KEPT scripts what the hotfixes in `mods` hide: read from the build for the plugins
    named in `built`; for the rest, whose archives another build may be writing, only those no longer shipped go.
    See: docs/fork/fo4_hotfix.md#own-versions
    """
    plugins, folders, loose = installed(mods), loose_scripts(mods), defaultdict(set)
    paths = {p.name: p for p in plugins}
    for script, name in (pair for scripts in folders.values() for pair in scripts.items() if pair[1] != KEPT):
        loose[paths.get(name, mods / name)].add(script)
    shipped = {script.lower() for scripts in loose.values() for script in scripts}
    homes = {p: hotfix_mod(mods, p) for p in plugins if not game_of(p.name)}
    kept = {p: {script for script, name in folders.get(home, {}).items() if name == KEPT and script.lower() in shipped}
            for p, home in homes.items() if p.name not in built}
    for p, scripts in kept.items():
        _keep(homes[p], p, scripts, homes[p])
        loose[p] |= scripts
    fresh = [p for p in homes if p.name in built]
    found = hidden(loose, fresh)
    for p in fresh:
        _keep(homes[p], p, found.get(p, set()), p.parent)


def _keep(folder: Path, mod: Path, names: set, source: Path) -> None:
    """Make scripts `names`, read from data folder `source`, plugin `mod`'s KEPT ones in its hotfix mod `folder`."""
    manifest = read_manifest(folder)
    if not names and KEPT not in manifest:
        return
    pex = {f'Scripts/{name}.pex': data_file(source, f'Scripts/{name}.pex') for name in sorted(names)}
    _forget(folder, manifest, KEPT)
    (folder / 'Scripts').mkdir(parents=True, exist_ok=True)
    for rel, raw in pex.items():
        (folder / rel).write_bytes(raw)
    if pex:
        manifest[KEPT] = {'plugin': mod.name, 'files': list(pex)}
    _write_manifest(folder, manifest)
