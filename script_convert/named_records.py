"""The call that finds a record a script asks for by its EditorID or FormID, looked up in the exports on hand.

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
from script_convert.constants import NAMED_CALL, papyrus_quoted
from script_convert.record_names import active_plugins

#: Export files without EditorIDs.
_UNNAMED = frozenset(('LAND', 'NAVM', 'NAVI', 'INFO'))
#: A record's FormID and EditorID lines.
_NAMED = re.compile(rb'^FormID=([0-9A-F]{8})\r?\nEditorID=([^\r\n]+)', re.M)
#: Lowest object id a plugin can own; Fallout 4 has other records of its own below it.
FIRST_OWN_ID = 0x800
#: Record types the games' own builds give a new object id, wholly (weapons) or in part (spells).
_RENUMBERED = frozenset((
    'ALCH', 'AMMO', 'ARMO', 'CDCK', 'CHAL', 'CREA', 'CSNO', 'CSTY', 'DEBR', 'DIAL', 'ENCH', 'EXPL', 'GMST', 'GRAS',
    'IMGS', 'IPCT', 'IPDS', 'MGEF', 'NPC_', 'PROJ', 'REGN', 'SOUN', 'SPEL', 'TREE', 'WATR', 'WEAP'))
#: Placed people and creatures: built without a name, with a new object id.
ACTORS = frozenset(('ACHR', 'ACRE'))
#: Placed references: built without a name; all but ACTORS keep their object id.
PLACED = ACTORS | {'PGRE', 'PMIS', 'REFR'}
#: The games' plugins, lower case.
_GAMES = frozenset(name.lower() for names in GAME_PLUGINS.values() for name in names)


def names_in(folder: str, plugin: str):
    """(EditorID, owning plugin, object id, record type) of each named record in the export of `plugin` at `folder`."""
    owners = (*masters_from_export_header(folder), plugin)
    for path in sorted(Path(folder).glob('*.txt')):
        for fid, name in () if path.stem in _UNNAMED else _NAMED.findall(path.read_bytes()):
            slot = int(fid[:2], 16)
            if slot < len(owners):
                yield name.decode('utf-8', 'replace'), owners[slot], int(fid[2:], 16), path.stem


@functools.cache
def _records(folder: str, plugin: str) -> dict:
    """{EditorID, lower: (owning plugin, object id, record type)} of names_in."""
    return {name.lower(): tuple(rest) for name, *rest in names_in(folder, plugin)}


@functools.cache
def _own_records(folder: str, plugin: str) -> dict:
    """{object id: (EditorID, record type)} of the records `plugin` owns."""
    return {oid: (name, sig) for name, owner, oid, sig in names_in(folder, plugin) if owner.lower() == plugin.lower()}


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


def own_plugin(xref) -> str:
    """The plugin file of the export being converted, else its folder's name."""
    export_dir = str(getattr(xref, 'export_dir', '') or '')
    name = Path(export_dir).name
    return _plugin_file(name, export_dir) or name


def _keeps_id(plugin: str, sig: str) -> bool:
    """Whether the build of `plugin` keeps the object ids of its `sig` records."""
    return sig in PLACED - ACTORS or plugin.lower() in _GAMES and sig not in _RENUMBERED | ACTORS


def _call(name: str, plugin: str, oid: int, sig: str) -> str:
    """The call finding record `name` of `plugin`: by name if it has a new id."""
    if not name or _keeps_id(plugin, sig):
        return f'Game.GetFormFromFile(0x{oid:06X}, {papyrus_quoted(plugin)})'
    return f'F3NV_Extender.FormNamedIn({papyrus_quoted(name)}, {papyrus_quoted(plugin)})'


def _own(name: str, xref) -> str:
    """named_call() of a record of the script's own plugin or a master; '' for none."""
    plugins, fid = active_plugins(), xref.edid_to_formid.get(name.lower()) or '0'
    oid, slot = int(fid, 16) & 0xFFFFFF, int(fid, 16) >> 24
    owner = _plugin_file(plugins[slot], str(getattr(xref, 'export_dir', '') or '')) if slot < len(plugins) else ''
    if not owner or oid < FIRST_OWN_ID:
        return ''
    sig = xref.record_type.get(fid, '')
    if _keeps_id(owner, sig):
        return _call(name, owner, oid, sig)
    return f'{NAMED_CALL}{papyrus_quoted(name)}, {papyrus_quoted(own_plugin(xref))})'


def _elsewhere(name: str, xref) -> str:
    """named_call() of the record in the first export on hand that has it; '' for none. One an add-on puts in a
    master's id range, which that master's export lacks, is the add-on's in Fallout 4."""
    if not getattr(xref, 'export_dir', ''):
        return ''
    root = str(export_root(xref.export_dir))
    exports = _exported(root, next(iter(active_plugins()), ''))
    found = next(((one[1], *got) for one in exports if (got := _records(*one).get(name.lower()))), None)
    if not found or found[2] < FIRST_OWN_ID:
        return ''
    holder, owner, oid, sig = found
    home = next((one for one in exports if one[1].lower() == owner.lower()), None)
    if holder != owner and home and oid not in _own_records(*home) and sig not in PLACED:
        return f'F3NV_Extender.FormNamedIn({papyrus_quoted(name)}, {papyrus_quoted(holder)})'
    return _call(name, owner, oid, sig)


def named_call(name: str, xref) -> str:
    """The Papyrus call finding record `name`; '' when no export has it.
    See: docs/fork/nvse_script_language.md#editor-ids
    """
    return _own(name, xref) or _elsewhere(name, xref)


def placed_actor(plugin: str, oid: int, xref) -> str:
    """The FormID of the placed person or creature with object id `oid` in `plugin`, the script's own or a master; ''
    for any other record. The build fills the property it names (ScriptConverter.ref_property)."""
    folder = str(getattr(xref, 'export_dir', '') or '')
    files = [_plugin_file(name, folder).lower() for name in active_plugins()]
    fid = f'{files.index(plugin.lower()):02X}{oid:06X}' if plugin.lower() in files else ''
    return fid if xref.record_type.get(fid) in ACTORS else ''


def numbered_call(plugin: str, oid: int, xref) -> str:
    """The Papyrus call finding the record with FO3/FNV object id `oid` in `plugin`, as an export on hand names it."""
    export_dir = getattr(xref, 'export_dir', '')
    folder = record_dir(export_dir, plugin) if export_dir else None
    found = _own_records(str(folder), plugin).get(oid) if folder and folder.is_dir() else None
    return _call(found[0] if found else '', plugin, oid, found[1] if found else 'REFR')
