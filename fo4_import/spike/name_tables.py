"""The EditorID tables of placed references, which F3NV.dll finds by name with (names.cpp).

Every other converted record has its EditorID in the built plugin, where F3NV.dll reads it. A mod writes the table of
its own references. One whose scripts look a name up as they run also writes those of both games' plugins, as far as
they are exported, so no game has to be built again for them.

See: docs/fork/nvse_script_language.md#name-tables
"""

import re
from pathlib import Path

from core.plugin_masters import master_chain, masters_from_export_header
from fo4_import.base.source import GAME_PLUGINS, plugin_name, record_dir
from script_convert.named_records import ACTORS, FIRST_OWN_ID, PLACED, names_in
from script_convert.script_runner import is_vanilla_plugin

#: The tables' folder in a mod (names.cpp FOLDER).
FOLDER = Path('F4SE') / 'Plugins' / 'F3NV' / 'Names'
#: A converted script's call of a native that looks up a name the converter did not know, and of either such native.
_LOOKS_UP = re.compile(rb'F3NV_Extender\.FormNamed\(')
_ASKS = re.compile(rb'F3NV_Extender\.(?:FormNamed|EditorIDOf)\(')


def write_table(data_dir: Path, plugin: str, folder: Path, built_id) -> int:
    """Write the table of `plugin`'s own references from its export at `folder`: its masters, then each object id
    `built_id`(object id, record type) gives (None: not built) and its name; how many."""
    own = {(built_id(oid, sig), name) for name, owner, oid, sig in names_in(str(folder), plugin)
           if sig in PLACED and owner == plugin and oid >= FIRST_OWN_ID}
    rows = sorted((fid & 0xFFFFFF, name) for fid, name in own if fid is not None)
    path = Path(data_dir) / FOLDER / f'{plugin}.txt'
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ['\t'.join(master_chain(str(folder)))] + [f'{oid:06X} {name}' for oid, name in rows]
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    return len(rows)


def lookups(text: str) -> list:
    """Which of the calls a build looks for script `text` has; [] for most."""
    return [i for i, pattern in enumerate((_LOOKS_UP, _ASKS)) if pattern.search(text.encode())]


def _calls(scripts_dir, pattern) -> bool:
    """Whether a script in `scripts_dir` has a call `pattern` matches."""
    return bool(scripts_dir) and any(pattern.search(p.read_bytes()) for p in sorted(Path(scripts_dir).glob('*.psc')))


def looks_up(scripts_dir) -> bool:
    """Whether a script finds a record by a name the converter did not know."""
    return _calls(scripts_dir, _LOOKS_UP)


def _built_id(builder, place: 'int | None'):
    """write_table's `built_id` for the plugin at `place` in the mod's own FormID numbering; None for one that is no
    master of it, whose people and creatures, all numbered again, are unknown here."""
    theirs = {rec['FormID']: fid for rec, fid in builder.master_held or () if rec['Signature'] in ACTORS}
    actors = {**theirs, **builder.actor_ids}

    def built_id(oid: int, sig: str) -> 'int | None':
        """The built FormID of the reference with source object id `oid`."""
        if sig in ACTORS:
            return None if place is None else actors.get(f'{place:02X}{oid:06X}')
        return oid if place is None else builder.ids.held(place << 24 | oid)
    return built_id


def write(builder, data_dir: Path) -> int:
    """Write the tables the mod being built needs into `data_dir`; how many. A game's own build writes none."""
    export_dir = Path(builder.export_dir)
    try:
        plugin = plugin_name(export_dir)
    except SystemExit:
        return 0
    if is_vanilla_plugin(plugin):
        return 0
    places = {name.lower(): i for i, name in enumerate((*masters_from_export_header(str(export_dir)), plugin))}
    write_table(data_dir, plugin, export_dir, _built_id(builder, places[plugin.lower()]))
    if not _calls(builder.scripts.dir, _ASKS):
        return 1
    games = [(name, record_dir(export_dir, name)) for names in GAME_PLUGINS.values() for name in names]
    found = [(name, Path(folder)) for name, folder in games if folder and Path(folder).is_dir()]
    for name, folder in found:
        write_table(data_dir, name, folder, _built_id(builder, places.get(name.lower())))
    return 1 + len(found)
