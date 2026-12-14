"""The mod commands of `python -m tes4_export`: list, import and remove mods registered as conversion sources.

See: docs/commentary/asset_convert_mod_ingest.md
"""

import os

from asset_convert.sources import mod_ingest, source_registry
from core.plugin_masters import get_masters_from_binary
from output_layout import record_dir

#: What a user types to run the command these messages name.
COMMAND = 'python -m tes4_export'


# ---------------------------------------------------------------------------
#  Listing
# ---------------------------------------------------------------------------

def list_sources(export_dir: str) -> int:
    """Print the known Data folders, every plugin with several copies, then the imported mods; 0.

    See: docs/commentary/asset_convert_mod_ingest.md#same-named-plugins
    """
    _list_directories(export_dir)
    groups = source_registry.groups(export_dir)
    if not groups:
        print(f'No imported mods. Add one with:\n  {COMMAND} --import-mod <archive|folder>')
        return 0
    print(f'Imported mods ({len(groups)}):')
    for _gid, label, plugins in groups:
        first = source_registry.get(export_dir, plugins[0]) if plugins else {}
        total = sum((first or {}).get('counts', {}).values())
        print(f'  {label}' + (f'  ({total} files)' if total else ''))
        for name in plugins:
            print(f'    - {name}{_plugin_note(export_dir, name)}')
    return 0


def _list_directories(export_dir: str) -> None:
    """Print each registered Data folder, then each plugin found in more than one of them."""
    folders = source_registry.directories(export_dir)
    print(f'Data folders ({len(folders)}):')
    names = set()
    for row in folders:
        print(f"  {row['label']}: {row['path']}")
        if os.path.isdir(row['path']):
            names.update(n for n in os.listdir(row['path']) if n.lower().endswith(('.esm', '.esp')))
    copies = {name: source_registry.copies(export_dir, name) for name in sorted(names, key=str.lower)}
    shared = {name: rows for name, rows in copies.items() if len(rows) > 1}
    if shared:
        print('Plugins in more than one Data folder (pass --data-dir to export a copy):')
    for name, rows in shared.items():
        print(f'  {name}')
        for path, folder in rows:
            print(f'    {path} -> export/{folder}')
    print()


def _plugin_note(export_dir: str, name: str) -> str:
    """What the list adds after an imported plugin: an asset-only mod's kinds, or a missing binary."""
    entry = source_registry.get(export_dir, name) or {}
    if not entry.get('plugin'):
        held = entry.get('capabilities') or {}
        kinds = ', '.join(k for k in ('meshes', 'textures', 'sound', 'trees') if held.get(k))
        return '  (no plugin' + (f'; {kinds}' if kinds else '') + ')'
    return '' if source_registry.plugin_binary(export_dir, name) else '   [binary MISSING]'


# ---------------------------------------------------------------------------
#  Importing and removing
# ---------------------------------------------------------------------------

def import_source(source: str, export_dir: str, plugin_members: 'list | None', keep_archive: bool) -> int:
    """Register one mod archive or folder and unpack it into its export folder; 1 when it cannot be read."""
    if not os.path.exists(source):
        print(f'ERROR: not found: {source}')
        return 1
    try:
        manifest = mod_ingest.inspect(source)
        _print_manifest(manifest)
        results = mod_ingest.ingest(source, export_dir, plugin_members=plugin_members, keep_archive=keep_archive,
                                    manifest=manifest)
    except mod_ingest.IngestError as exc:
        print(f'ERROR: {exc}')
        return 1
    _warn_missing_masters(missing_masters(results, export_dir))
    first = sorted(results)[0]
    print(f'\nImported. Export it with:\n  {COMMAND} -f "{first}"')
    return 0


def remove(name: str, export_dir: str) -> int:
    """Delete an imported mod's export folder and registry entry; 1 when it is not one."""
    if mod_ingest.remove(name, export_dir):
        print(f'Removed {name}')
        return 0
    print(f'{name!r} is not an imported mod. See --list-mods.')
    return 1


def missing_masters(results: dict, export_dir: str) -> dict:
    """{master with no export: the imported plugins needing it}, resolved through the registry.

    See: docs/commentary/tes5_import_mod_merge.md#master-export-resolution
    """
    missing = {}
    for name in results:
        binary = source_registry.plugin_binary(export_dir, name)
        for master in get_masters_from_binary(str(binary)) if binary else ():
            if not os.path.isdir(record_dir(export_dir, master)):
                missing.setdefault(master, set()).add(name)
    return missing


def _print_manifest(manifest) -> None:
    """Print what an import found in the source before it is unpacked."""
    print(f'Archive : {manifest.path.name}')
    print(f'Layout  : {mod_ingest.layout_description(manifest.payload_root)}')
    print(f'Contents: {manifest.summary()}')
    if manifest.ambiguous_data:
        print(f"WARNING: several equally-shallow Data folders ({', '.join(manifest.ambiguous_data)}); using the first.")
    if manifest.bsas:
        print(f'BSAs    : {len(manifest.bsas)}')
    if manifest.nested:
        print(f'Nested  : {len(manifest.nested)} archive(s)')
    print(f"Plugins : {', '.join(manifest.plugins)}")


def _warn_missing_masters(missing: dict) -> None:
    """Name every master with no export yet: a build before them resolves their records to nothing."""
    if not missing:
        return
    print('\nWARNING: these masters have no export yet; export them first:')
    for master, users in sorted(missing.items()):
        print(f"  {master}  (needed by {', '.join(sorted(users))})")
