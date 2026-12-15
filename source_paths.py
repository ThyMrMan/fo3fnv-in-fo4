"""Where a plugin's files come from: the installed games' Data folders, and one plugin's path.

See: docs/reference/pipeline.md#plugin-source-resolution
"""

import os
from asset_convert import paths as data_paths

#: Game -> registry subkeys holding its install path, most specific first.
_REGISTRY_KEYS = {
    "fallout4": (
        r"SOFTWARE\WOW6432Node\Bethesda Softworks\Fallout4",
        r"SOFTWARE\Bethesda Softworks\Fallout4",
    ),
    "falloutnv": (
        r"SOFTWARE\WOW6432Node\Bethesda Softworks\FalloutNV",
        r"SOFTWARE\Bethesda Softworks\FalloutNV",
    ),
    "fallout3": (
        r"SOFTWARE\WOW6432Node\Bethesda Softworks\Fallout3",
        r"SOFTWARE\Bethesda Softworks\Fallout3",
    ),
}


def find_game_path(game: str) -> str:
    """The Data folder Windows records for `game`; "" off Windows or when absent.

    See: docs/reference/pipeline.md#game-data-path-detection
    """
    try:
        import winreg
    except ImportError:
        return ""
    for subkey in _REGISTRY_KEYS.get(game, ()):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as key:
                path, _ = winreg.QueryValueEx(key, "Installed Path")
        except (FileNotFoundError, OSError):
            continue
        data = os.path.join(path, "Data")
        if os.path.isdir(data):
            return data
    return ""


def _registered_source(export_dir: str, file_name: str,
                       search_directories: bool) -> str:
    """The plugin's own retained binary or owning game directory, else "".

    A missing or broken registry returns "" so a default-directory conversion
    still works -- that is the additive guarantee.
    """
    try:
        from asset_convert.sources import source_registry
        imported = source_registry.plugin_binary(export_dir, file_name)
        if imported:
            return str(imported)
        owner = (source_registry.directory_for(export_dir, file_name)
                 if search_directories else None)
    except Exception:
        return ""
    return os.path.join(owner, file_name) if owner else ""


def resolve_plugin_path(file_name: str, data_dir: str,
                        export_dir: str = None) -> str:
    """Absolute path to a source plugin.

    Tries an imported mod's retained binary, then the selected Data folder
    `data_dir`, then the first registered folder holding the plugin.
    See: docs/reference/pipeline.md#plugin-source-resolution
    """
    export_dir = export_dir or str(data_paths.EXPORT)
    selected = os.path.join(data_dir or "", file_name)
    in_selected = bool(data_dir) and os.path.isfile(selected)
    return (_registered_source(export_dir, file_name, not in_selected)
            or selected)


def is_asset_only(file_name: str, export_dir: str) -> bool:
    """True when this source ships assets but no plugin binary.

    See: docs/reference/pipeline.md#asset-only-mods-are-pseudo-plugins--they-still-take--f
    """
    try:
        from asset_convert.sources import source_registry
        entry = source_registry.get(export_dir, file_name)
    except Exception:
        return False
    if not entry:
        return False
    caps = entry.get('capabilities')
    if isinstance(caps, dict) and 'plugin' in caps:
        return not caps['plugin']
    return not entry.get('plugin')
