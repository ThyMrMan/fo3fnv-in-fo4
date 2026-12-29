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
from script_convert.constants import papyrus_quoted
from script_convert.record_names import active_plugins

#: Export files without EditorIDs.
_UNNAMED = frozenset(('LAND', 'NAVM', 'NAVI', 'INFO'))
#: A record's FormID and EditorID lines.
_NAMED = re.compile(rb'^FormID=([0-9A-F]{8})\r?\nEditorID=([^\r\n]+)', re.M)
#: Lowest object id a plugin can own; Fallout 4 has other records of its own below it.
_FIRST_OWN_ID = 0x800
#: The function a script finds a record by name with, when only the running script knows the name.
FORM_NAMED = 'TES4_FormNamed'
#: A text an EditorID can start with, and how many may.
_NAME_START, MOST_NAMES = re.compile(r'(\w{4,})(?:%.*)?'), 200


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


@functools.cache
def _plugin_file(name: str, export_dir: str) -> str:
    """The plugin file `name` is, or the one an imported mod's folder `name` holds; '' when neither."""
    if name.lower().endswith(PLUGIN_SUFFIXES):
        return name
    held = source_registry.mod_plugins(str(export_root(export_dir)), name) if export_dir else []
    return held[0] if len(held) == 1 else ''


def _own(low: str, xref) -> 'tuple | None':
    """(plugin, object id) of the record `low` of the script's own plugin or a master."""
    plugins, fid = active_plugins(), int(xref.edid_to_formid.get(low) or '0', 16)
    slot = plugins[fid >> 24] if fid >> 24 < len(plugins) else ''
    owner = _plugin_file(slot, str(getattr(xref, 'export_dir', '') or '')) if fid else ''
    return (owner, fid & 0xFFFFFF) if owner else None


def _elsewhere(low: str, xref) -> 'tuple | None':
    """(plugin, object id) of the record `low` in the first export on hand that has it."""
    if not getattr(xref, 'export_dir', ''):
        return None
    exports = _exported(str(export_root(xref.export_dir)), next(iter(active_plugins()), ''))
    return next((got for got in (_records(*one).get(low) for one in exports) if got), None)


def find_named(name: str, xref) -> 'tuple | None':
    """(plugin, object id) of the record `name`: a master's, else the first found."""
    found = _own(name.lower(), xref) or _elsewhere(name.lower(), xref)
    return found if found and found[1] >= _FIRST_OWN_ID else None


def names_built(literals, xref) -> dict:
    """{EditorID, lower: (plugin, object id)} a name put together from a script's own `literals` can be: the records
    of its plugin and masters whose EditorID starts with one. A text more than MOST_NAMES start with says nothing.
    See: docs/fork/nvse_script_language.md#editor-ids
    """
    out = {}
    for start in {found[1].lower() for found in map(_NAME_START.fullmatch, literals) if found}:
        names = [name for name in xref.edid_to_formid if name.startswith(start)]
        rows = {name: _own(name, xref) for name in names if len(names) <= MOST_NAMES}
        out.update({name: row for name, row in rows.items() if row and row[1] >= _FIRST_OWN_ID})
    return out


def form_named(rows: dict) -> list:
    """The TES4_FormNamed of a script: the record of `rows` whose EditorID it is given, else None."""
    if not rows:
        return []
    out = ['', f'Form Function {FORM_NAMED}(String asName) Global']
    for name, (plugin, oid) in sorted(rows.items()):
        out += [f'  If asName == "{name}"', f'    Return Game.GetFormFromFile(0x{oid:06X}, {papyrus_quoted(plugin)})',
                '  EndIf']
    return out + ['  Return None', 'EndFunction', '']
