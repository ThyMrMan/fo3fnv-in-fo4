"""Export a Fallout 3 / New Vegas plugin's records and archives to export/<plugin>/, or manage imported mods.

    py -3.14 -m fo3fnv_export -f FalloutNV.esm [DeadMoney.esm ...] [--data-dir <game>/Data]
    py -3.14 -m fo3fnv_export -f FalloutNV.esm --records-only
    py -3.14 -m fo3fnv_export --import-mod <archive|folder> [its patches, in install order ...]
    py -3.14 -m fo3fnv_export --list-mods

A plugin is read from its imported mod, else --data-dir, else a Data folder the registry knows, else the installed
games. `-f` takes the plugin, never the mod's name; an asset-only mod goes by its mod name.

See: docs/reference/pipeline.md#export
"""

import argparse
import os
import sys
from pathlib import Path

from asset_convert import paths as data_paths
from asset_convert.sources import bsa_extract, mod_ingest, source_registry
from core import game_dirs
from core.heavy_lock import hold_heavy_lock
from core.plugin_masters import get_masters_from_binary, topological_order
from core.process_job import create_pool_job
from core.subprocess_flags import configure_multiprocessing, utf8_output
from fo3fnv_export import mods
from fo3fnv_export.export import export_plugin
from fo4_import.pipeline import export_record
from output_layout import record_dir
from source_paths import is_asset_only, resolve_plugin_path

#: The games whose installed Data folder a plugin is looked for in last.
GAMES = ('falloutnv', 'fallout3')


# ---------------------------------------------------------------------------
#  Finding the plugins
# ---------------------------------------------------------------------------

def plugin_path(name: str, data_dir: str) -> str:
    """The binary of plugin `name`, '' when no source has it."""
    found = resolve_plugin_path(name, data_dir, str(data_paths.EXPORT))
    installed = (game_dirs.find(game) for game in GAMES)
    candidates = [Path(found), *(folder / 'Data' / name for folder in installed if folder)]
    return next((str(path) for path in candidates if path.is_file()), '')


def in_order(names: list, data_dir: str) -> list:
    """`names`, masters first; SystemExit for a mod's name when the mod ships plugins.

    See: docs/reference/pipeline.md#-f-takes-the-plugin
    """
    for name in names:
        shipped = source_registry.mod_plugins(str(data_paths.EXPORT), name)
        if shipped:
            raise SystemExit(f'ERROR: "{name}" is a mod, not a plugin. Export its plugin(s) instead: '
                             f'-f {" ".join(shipped)}')
    return topological_order(names, lambda name: plugin_path(name, data_dir))


# ---------------------------------------------------------------------------
#  Exporting one plugin
# ---------------------------------------------------------------------------

def master_files(name: str, source: str, data_dir: str) -> dict:
    """{master file name: its path} of plugin `name`'s binary `source`; a master no source has is named and left out."""
    paths = {master: plugin_path(master, data_dir) for master in get_masters_from_binary(source)}
    missing = [master for master, path in paths.items() if not path]
    if missing:
        print(f'[{name}] WARNING: not found: {", ".join(missing)}; the magic effects and landscape textures '
              f'{name} takes from there export without a name')
    return {master: path for master, path in paths.items() if path}


def export_records(name: str, source: str, data_dir: str) -> bool:
    """Dump every record of `name`'s binary `source` to its export folder, with what it was made from (export_record);
    False when there is no binary."""
    if not source:
        print(f'[{name}] ERROR: not found in any Data folder; name its folder with --data-dir')
        return False
    print(f'[{name}] Exporting {source}')
    folder, masters = record_dir(str(data_paths.EXPORT), name), master_files(name, source, data_dir)
    export_record.forget(folder)
    export_plugin(source, str(folder), masters)
    export_record.write(folder, [source, *masters.values()])
    return True


def extract_archives(name: str, source: str, data_dir: str) -> bool:
    """Unpack `name`'s archives into export/<name>/: an imported mod's own again, else the BSAs beside `source`."""
    export_dir = str(data_paths.EXPORT)
    if source_registry.get(export_dir, name):
        print(f'[{name}] Re-importing mod archive...')
        try:
            mod_ingest.reingest(name, export_dir)
        except mod_ingest.IngestError as exc:
            print(f'[{name}] ERROR: {exc}')
            return False
        return True
    print(f'[{name}] Extracting archives...')
    bsa_extract.extract_assets_for_file(name, os.path.dirname(source) or data_dir, export_dir)
    return True


def export_all(args: argparse.Namespace) -> int:
    """Export each of `args.files`, masters first; 1 when one failed."""
    failed = []
    for name in in_order(args.files, args.data_dir):
        source_registry.claim_home(str(data_paths.EXPORT), name)
        source = plugin_path(name, args.data_dir)
        records = not args.archives_only and not is_asset_only(name, str(data_paths.EXPORT))
        if records and not export_records(name, source, args.data_dir):
            failed.append(name)
        elif not args.records_only and not extract_archives(name, source, args.data_dir):
            failed.append(name)
    print(f'Export FAILED: {", ".join(failed)}' if failed else 'Export finished.')
    return 1 if failed else 0


# ---------------------------------------------------------------------------
#  The command line
# ---------------------------------------------------------------------------

def arguments(argv=None) -> argparse.Namespace:
    """The parsed command line: plugins to export, or one mod command."""
    ap = argparse.ArgumentParser(prog='python -m fo3fnv_export', description=__doc__.split('\n')[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument('-f', '--files', nargs='+', metavar='PLUGIN', help='Plugins to export')
    what.add_argument('--import-mod', metavar='SOURCE', nargs='+',
                      help='Import a mod archive (.zip/.7z/.rar) or mod folder; several: one mod in several downloads, '
                           'in install order')
    what.add_argument('--list-mods', action='store_true', help='List the known Data folders and imported mods')
    what.add_argument('--remove-mod', metavar='PLUGIN', help="Delete an imported mod's export and registry entry")
    part = ap.add_mutually_exclusive_group()
    part.add_argument('--records-only', action='store_true', help='Dump the records, leave the archives')
    part.add_argument('--archives-only', action='store_true', help='Extract the archives, leave the records')
    ap.add_argument('--data-dir', default='', help='Data folder to read the plugins from')
    ap.add_argument('--plugin-member', nargs='+', metavar='PATH',
                    help='With --import-mod: the plugins inside the source to register (default: all)')
    ap.add_argument('--no-keep-archive', action='store_true',
                    help='With --import-mod: keep no copy of the archive (importing again needs the original)')
    return ap.parse_args(argv)


def main(argv=None) -> int:
    """Run the command line; an export waits for any other heavy job on this machine."""
    utf8_output()
    args = arguments(argv)
    source_registry.select_directory(args.data_dir)
    data_paths.EXPORT.mkdir(parents=True, exist_ok=True)
    if args.list_mods:
        return mods.list_sources(str(data_paths.EXPORT))
    if args.remove_mod:
        return mods.remove(args.remove_mod, str(data_paths.EXPORT))
    if args.import_mod:
        return mods.import_source(args.import_mod, str(data_paths.EXPORT), args.plugin_member,
                                  not args.no_keep_archive)
    configure_multiprocessing()
    create_pool_job()
    hold_heavy_lock(' '.join(['fo3fnv_export'] + sys.argv[1:]))
    return export_all(args)


if __name__ == '__main__':
    sys.exit(main())
