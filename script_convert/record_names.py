"""The converted script's name for a record without a script of its own name: a line, package, terminal, patrol point
or perk, named by FormID.

A FormID's first byte counts the plugin's own masters, so every add-on's own records start 01 and two add-ons can hold
the same FormID. Fallout 4 finds a script by name alone, so a Fallout 4 build names an add-on's records by their
object id and the add-on. The base game's records keep their FormID, and so does every record of a Skyrim build,
where no plugins are set.

See: docs/fork/fo4_fo3_plan.md#record-script-names
"""

import os

from core.plugin_masters import masters_from_export_header
from script_convert.constants import papyrus_script_name

#: Carries set_plugins() into spawned workers.
PLUGINS_ENV = 'F3NV_SCRIPT_PLUGINS'


def plugins_of(export_dir) -> tuple:
    """The plugin files `export_dir`'s FormIDs count: its masters in order, then itself."""
    folder = os.path.normpath(str(export_dir))
    return (*masters_from_export_header(folder), os.path.basename(folder))


def set_plugins(plugins: tuple) -> None:
    """Name records by `plugins` (plugins_of) here and in every process spawned from here on."""
    os.environ[PLUGINS_ENV] = '|'.join(plugins)


def active_plugins() -> tuple:
    """What set_plugins() set; () when nothing did."""
    return tuple(filter(None, os.environ.get(PLUGINS_ENV, '').split('|')))


def record_script(head: str, formid: str, plugins: 'tuple | None' = None) -> str:
    """The script name of the record `formid` (hex) in the numbering of `plugins` (None: active_plugins()), after
    `head`, the game's prefix and the kind (`FALLOUT3_TIF__`): its FormID, or an add-on's object id and name."""
    plugins, fid = active_plugins() if plugins is None else plugins, formid.upper()
    index = int(fid, 16) >> 24
    owner = plugins[min(index, len(plugins) - 1)].rsplit('.', 1)[0] if plugins else ''
    if not index or not owner:
        return head + fid
    if ''.join(c for c in owner if c.isalnum()).lower() == head.split('_', 1)[0].lower():
        return f'{head}00{fid[2:]}'
    return papyrus_script_name(f'{fid[2:]}_{owner}', head)
