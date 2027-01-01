"""What the Convert screen converts besides the game: its DLC (found in the game's Data folder) and imported mods
(a mod folder, `fo3fnv_export --import-mod`). No Qt here.

Each source game keeps its add-ons in its settings block (`addons`: plugin, mod folder, output folder) and the one
chosen (`target`, '' for the game). An add-on builds into its own output folder, its masters' built plugins found
in theirs. The build works out its outdoor cells from its export (run.addon_worlds); with none, its own first
interior is the start cell (start_cell).

See: docs/fork/fo4_gui.md#addons
"""

import copy
import struct
from dataclasses import dataclass
from pathlib import Path

from asset_convert.sources import mod_ingest, script_mods, source_registry
from fo4_import.app import settings as S
from fo4_import.base.install import masters_of
from fo4_import.pipeline.build_steps import stamp_path
from fo4_import.pipeline.export_index import export_masters, own_records
from fo4_import.pipeline.run import addon_worlds

#: Plugin file suffixes an add-on can have.
PLUGIN_SUFFIXES = ('.esm', '.esp')
#: FNV CELL DATA flag of an interior cell.
INTERIOR = 0x1
#: A record header's size, and the bytes a plugin header is read from.
HEADER = 24


@dataclass(frozen=True)
class Target:
    """What a run converts: the source `plugin`, its imported `mod` folder ('' for the game and DLC), the output
    folder, and whether it is the game itself."""
    plugin: str
    mod: str
    output: Path
    game: bool


def entries(settings: dict, source: str) -> list:
    """`source`'s add-on entries ({plugin, mod, output})."""
    return settings['per_source'][source].setdefault('addons', [])


def entry(settings: dict, source: str, plugin: str) -> 'dict | None':
    """The add-on entry for `plugin` (any case), or None."""
    return next((e for e in entries(settings, source) if e['plugin'].lower() == plugin.lower()), None)


def add(settings: dict, source: str, plugin: str, mod: str = '') -> dict:
    """`plugin` added to `source`'s add-ons (kept when already there); its entry."""
    found = entry(settings, source, plugin)
    if found is None:
        found = {'plugin': plugin, 'mod': mod, 'output': ''}
        entries(settings, source).append(found)
    return found


def output(settings: dict, source: str, plugin: str, master: str) -> Path:
    """Where `plugin` builds: the game's output for `master`, else its entry's folder, else default_output."""
    if plugin.lower() == master.lower():
        return S.output_dir(settings, source)
    chosen = (entry(settings, source, plugin) or {}).get('output')
    return Path(chosen) if chosen else default_output(settings, source, plugin)


def default_output(settings: dict, source: str, plugin: str) -> Path:
    """An add-on's output when none is chosen: the folder beside the game's output holding its build stamp
    (an earlier build's, whatever its name), else the game's mod folder name for its stem there
    (S.mod_folder_name: `F3NV FNV - DeadMoney`).
    See: docs/fork/fo4_gui.md#addons
    """
    parent = S.output_dir(settings, source).parent
    built = [d for d in (parent.iterdir() if parent.is_dir() else ()) if stamp_path(d / plugin).is_file()]
    return built[0] if built else parent / S.mod_folder_name(source, Path(plugin).stem)


def target(settings: dict, source: str, master: str) -> Target:
    """The chosen target of `source` (the game, master `master`, when none or an unknown one is chosen)."""
    name = settings['per_source'][source].get('target', '')
    chosen = entry(settings, source, name) if name else None
    if chosen is None:
        return Target(master, '', S.output_dir(settings, source), True)
    return Target(chosen['plugin'], chosen['mod'], output(settings, source, chosen['plugin'], master), False)


def retarget(settings: dict, source: str, plugin: str) -> dict:
    """A copy of `settings` converting `plugin` ('' the game) of game `source`."""
    out = copy.deepcopy(settings)
    out['source'] = source
    out['per_source'][source]['target'] = plugin
    return out


def dlc(data: Path, master: str) -> list:
    """The plugins in game Data folder `data` built on `master` (the DLC and packs), sorted."""
    if not data.is_dir():
        return []
    found = [p.name for p in data.iterdir() if p.suffix.lower() in PLUGIN_SUFFIXES and p.name.lower() != master.lower()
             and master.lower() in (m.lower() for m in plugin_masters(p))]
    return sorted(found, key=str.lower)


def plugin_masters(path: Path) -> list:
    """The master file names in plugin `path`'s header ([] when unreadable)."""
    try:
        with open(path, 'rb') as handle:
            head = handle.read(HEADER)
            return masters_of(head + handle.read(struct.unpack_from('<I', head, 4)[0])) if len(head) == HEADER else []
    except OSError:
        return []


def mod_plugins(folder: Path) -> list:
    """The plugin files in mod folder `folder` (its root or its Data folder), sorted."""
    roots = [folder, *(p for p in folder.iterdir() if p.is_dir() and p.name.lower() == 'data')] if folder.is_dir() \
        else []
    return sorted((p for root in roots for p in root.iterdir() if p.suffix.lower() in PLUGIN_SUFFIXES),
                  key=lambda p: p.name.lower())


def convertible(folder: Path, master: str, export_root: Path) -> list:
    """The names of the plugins mod folder `folder` converts as: those it holds, else the one the import makes for a
    New Vegas mod of only script files (`master`: the chosen game's plugin); [] when it has neither."""
    names = [p.name for p in mod_plugins(folder)]
    if names or master != script_mods.GAME:
        return names
    try:
        man = mod_ingest.inspect(folder)
    except mod_ingest.IngestError:
        return []
    made = mod_ingest.labeled(man, mod_ingest.own_label(man, export_root)).script_plugin
    return [made] if made else []


def source_file(settings: dict, source: str, chosen: Target, export_root: Path) -> 'Path | None':
    """The plugin file `chosen` converts: the imported copy, else the mod folder's, else the game Data's."""
    if chosen.mod:
        kept = source_registry.plugin_binary(export_root, chosen.plugin)
        if kept:
            return Path(kept)
        return next((p for p in mod_plugins(Path(chosen.mod)) if p.name.lower() == chosen.plugin.lower()), None)
    game = S.game_dir(settings, source)
    return game / 'Data' / chosen.plugin if game else None


def start_cell(export_dir: Path) -> list:
    """[the EditorID of an add-on's first own interior], its new ones first; [] with none or with outdoor cells.
    See: docs/fork/fo4_gui.md#addons
    """
    folder = str(export_dir)
    if addon_worlds(export_dir):
        return []
    own = len(export_masters(folder))
    inside = [c for c in own_records(folder, 'CELL') if int(c.get('DATA.Flags', 0)) & INTERIOR and c.get('EditorID')]
    inside.sort(key=lambda c: int(c['FormID'], 16) >> 24 != own)
    return [inside[0]['EditorID']] if inside else []
