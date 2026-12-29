"""The EditorID tables F3NV.dll finds records by name with (names.cpp), as Fallout 4 forgets EditorIDs at run time.

Every mod writes the table of its own records. One whose scripts look a name up as they run also writes those of its
masters and of both games' plugins, as far as they are exported, so no game has to be built again for them.

See: docs/fork/nvse_script_language.md#name-tables
"""

import functools
import re
from pathlib import Path

from core.plugin_masters import master_chain
from fo4_import.base.source import GAME_PLUGINS, plugin_name, record_dir
from script_convert.named_records import FIRST_OWN_ID, names_in
from script_convert.script_runner import is_vanilla_plugin

#: The tables' folder in a mod (names.cpp FOLDER).
FOLDER = Path('F4SE') / 'Plugins' / 'F3NV' / 'Names'
#: A converted script's call of a native that reads the tables.
_ASKS = re.compile(rb'F3NV_Extender\.(?:FormNamed|EditorIDOf)\(')


@functools.cache
def _own_ids(folder: str, plugin: str) -> frozenset:
    """The object ids of the records `plugin`'s export names in its own range."""
    return frozenset(oid for _name, owner, oid in names_in(folder, plugin) if owner == plugin)


def _rows(folder: Path, plugin: str) -> list:
    """(object id, table text) of the records `plugin` adds, those in a master's id range (which that master's own
    export lacks) with the master's name; no record it only changes."""
    out = set()
    for name, owner, oid in names_in(str(folder), plugin):
        home = None if owner == plugin else record_dir(folder, owner)
        added = home and Path(home).is_dir() and oid not in _own_ids(str(home), owner)
        if oid >= FIRST_OWN_ID and (owner == plugin or added):
            out.add((oid, name if owner == plugin else f'{name}\t{owner}'))
    return sorted(out)


def write_table(data_dir: Path, plugin: str, folder: Path, masters: list) -> int:
    """Write `plugin`'s table from its export at `folder`: its `masters`, then its records by id; how many."""
    rows = _rows(folder, plugin)
    path = Path(data_dir) / FOLDER / f'{plugin}.txt'
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ['\t'.join(masters)] + [f'{oid:06X} {text}' for oid, text in rows]
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    return len(rows)


def asks(scripts_dir) -> bool:
    """Whether a script in `scripts_dir` reads the tables."""
    return any(_ASKS.search(path.read_bytes()) for path in sorted(Path(scripts_dir).glob('*.psc')))


def write(builder, data_dir: Path) -> int:
    """Write the tables the mod being built needs into `data_dir`; how many. A game's own build writes none."""
    export_dir = Path(builder.export_dir)
    try:
        plugin = plugin_name(export_dir)
    except SystemExit:
        return 0
    if is_vanilla_plugin(plugin):
        return 0
    masters = master_chain(str(export_dir))
    write_table(data_dir, plugin, export_dir, masters)
    if not builder.scripts.dir or not asks(builder.scripts.dir):
        return 1
    others = dict.fromkeys([*masters, *(name for names in GAME_PLUGINS.values() for name in names)])
    found = [(name, Path(folder)) for name in others if name != plugin and (folder := record_dir(export_dir, name))]
    found = [(name, folder) for name, folder in found if folder.is_dir()]
    for name, folder in found:
        write_table(data_dir, name, folder, master_chain(str(folder)))
    return 1 + len(found)
