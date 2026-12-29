"""The plugin and object id of a record a script asks for by its EditorID, found in the exports on hand.

Fallout 4 keeps almost no EditorIDs while it runs, so the converter looks the name up. A name can be a record of a
plugin the script's own does not need: a DLC, the other game, or another mod.

See: docs/fork/nvse_script_language.md#editor-ids
"""

import functools
import re
from pathlib import Path

from asset_convert.sources import source_registry
from core.mod_sources import PLUGIN_SUFFIXES
from core.plugin_masters import masters_from_export_header
from fo4_import.base.source import GAME_PLUGINS, export_root, record_dir
from script_convert.record_names import active_plugins

#: Export files without EditorIDs.
_UNNAMED = frozenset(('LAND', 'NAVM', 'NAVI', 'INFO'))
#: A record's FormID and EditorID lines.
_NAMED = re.compile(rb'^FormID=([0-9A-F]{8})\r?\nEditorID=([^\r\n]+)', re.M)
#: Lowest object id a plugin can own; Fallout 4 has other records of its own below it.
_FIRST_OWN_ID = 0x800


@functools.cache
def _records(folder: str, plugin: str) -> dict:
    """{EditorID, lower: (owning plugin, object id)} of the records in the export of `plugin` at `folder`."""
    owners, out = (*masters_from_export_header(folder), plugin), {}
    for path in sorted(Path(folder).glob('*.txt')):
        for fid, name in () if path.stem in _UNNAMED else _NAMED.findall(path.read_bytes()):
            slot = int(fid[:2], 16)
            if slot < len(owners):
                out[name.decode('utf-8', 'replace').lower()] = owners[slot], int(fid[2:], 16)
    return out


@functools.cache
def _exported(root: str, near: str) -> tuple:
    """(record folder, plugin) of every plugin exported under `root`: the games', `near`'s own game first, then the
    imported mods' by name."""
    games = sorted(GAME_PLUGINS.values(), key=lambda names: near not in names)
    mods = sorted((name for _gid, _label, names in source_registry.groups(root) for name in names), key=str.lower)
    inside = Path(root) / near
    found = ((record_dir(inside, name), name) for name in (*(n for names in games for n in names), *mods))
    return tuple((str(folder), name) for folder, name in found if folder.is_dir())


def find_named(name: str, xref) -> 'tuple | None':
    """(plugin, object id) of the record `name`: of the masters in `xref`, else of the first export that has it."""
    low, plugins = name.lower(), active_plugins()
    fid = int(xref.edid_to_formid.get(low) or '0', 16)
    owner = plugins[fid >> 24] if fid >> 24 < len(plugins) else ''
    if fid and owner.lower().endswith(PLUGIN_SUFFIXES):
        found = owner, fid & 0xFFFFFF
    elif getattr(xref, 'export_dir', ''):
        exports = _exported(str(export_root(xref.export_dir)), plugins[0] if plugins else '')
        found = next((got for got in (_records(*one).get(low) for one in exports) if got), None)
    else:
        found = None
    return found if found and found[1] >= _FIRST_OWN_ID else None
