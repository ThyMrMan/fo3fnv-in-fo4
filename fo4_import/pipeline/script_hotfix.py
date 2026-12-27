"""The MO2 mods fo4_hotfix ships changed scripts into between builds: which one a plugin's go to, installing them,
and clearing them once a build holds them.

See: docs/fork/fo4_hotfix.md#clearing
"""

import json
import shutil
from pathlib import Path

from fo4_import.pipeline.build_steps import ROOT, stamp_flag
from fo4_import.pipeline.export_index import source_game

#: Per source game, the MO2 mod fo4_hotfix ships changed scripts into; it sits last in MO2's order.
HOTFIX_MODS = {'fnv': 'F3NV - Hotfix', 'fo3': 'F3NV - Fallout 3 Hotfix'}
#: The hotfix mod's record of its files: {plugin: {'shipped': epoch seconds, 'files': [relative paths]}}.
HOTFIX_MANIFEST = 'F3NV_Hotfix.json'


def hotfix_mod(mods: Path, plugin: Path) -> Path:
    """The hotfix mod in `mods` for `plugin`'s source game.
    See: docs/fork/fo4_hotfix.md#per-game
    """
    export = stamp_flag(plugin, '--export')
    return mods / HOTFIX_MODS[source_game(ROOT / export[0]) if export else 'fnv']


def read_manifest(mod: Path) -> dict:
    """The hotfix mod's manifest (HOTFIX_MANIFEST); empty without one."""
    path = mod / HOTFIX_MANIFEST
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def _write_manifest(mod: Path, manifest: dict) -> None:
    """Write the hotfix mod's `manifest`."""
    (mod / HOTFIX_MANIFEST).write_text(json.dumps(manifest, indent=1) + '\n', encoding='utf-8')


def _forget(mod: Path, manifest: dict, plugin: str) -> int:
    """Delete `plugin`'s hotfix files and its manifest entry; how many files."""
    files = manifest.pop(plugin, {}).get('files', [])
    for rel in files:
        (mod / rel).unlink(missing_ok=True)
    return len(files)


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


def clear_hotfix(mod: Path, plugin: str, build_started: float) -> int:
    """Delete `plugin`'s hotfix files when its build began after the hotfix (the build holds those scripts); how
    many. A hotfix newer than the build stays, as the build lacks it.
    See: docs/fork/fo4_hotfix.md#clearing
    """
    manifest = read_manifest(mod)
    entry = manifest.get(plugin)
    if not entry or entry['shipped'] > build_started:
        return 0
    gone = _forget(mod, manifest, plugin)
    _write_manifest(mod, manifest)
    return gone


def clear_built(mods: Path, plugin: Path, build_started: float) -> None:
    """clear_hotfix for built `plugin`, now in a mod of MO2 folder `mods`, from its game's hotfix mod there; says
    how many went. Nothing for a build outside MO2, which has no hotfix mod beside it."""
    mod = hotfix_mod(mods, plugin)
    gone = clear_hotfix(mod, plugin.name, build_started)
    if gone:
        print(f'{gone} hotfix scripts of {plugin.name} cleared from {mod.name}: the build holds them')
