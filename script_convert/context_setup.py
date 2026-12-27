"""Per-plugin setup for script conversion: output directory, caches and plans.

The phases `pipeline.build_script_context` runs before it hands work to the
converter pool.  Each is a pure function of the export/output directories or
of the parsed record tables, so a subset rebuild and the full stage share them.

See: docs/commentary/script_convert.md#script-output-dir
"""

import os
import shutil

from asset_convert.collision.collision_extract import bounds_cache_is_current
from core.plugin_masters import masters_from_export_header
from fo4_import import cleanroom
from fo4_import.base.bink import source_movies
from output_layout import assets_for
from script_convert.constants import GAME_TOPICS
from script_convert.cross_ref import CrossRefGraph, export_dirs_with_masters
from script_convert.message_menus import build_chargen_menus
from script_convert.ownership import read_owned, sibling_owned
from script_convert.target import is_fallout4
from script_convert.helpers_fallout4 import fallout4_helper, is_unused
from record_convert.base.mesh_bounds import load_mesh_bounds
from record_convert.base.text_reader import parse_export_file
from record_convert.dialogue.converter import service_menu_kind
from record_convert.packages.scripts_falloutnv import find_talks

#: The export files of placed actors.
PLACED_ACTORS = ('ACHR', 'ACRE')
#: Static Papyrus sources deployed beside the generated scripts of a masterless plugin.
_STATIC_DIR = os.path.join(os.path.dirname(__file__), 'static_scripts')


def prepare_output_dir(output_dir: str, owner: str) -> set:
    """Clear `owner`'s previous scripts; returns the names other plugins here own.

    A folder no other plugin shares is wiped whole, .psc tree and sibling .pex.
    In a shared one only the .pex on `owner`'s own list go; its .psc stay for
    write_psc to compare, and the run's end deletes those it did not write.
    See: docs/commentary/script_convert.md#wipe-output-dir
    """
    shared = sibling_owned(output_dir, owner)
    pex_dir = os.path.dirname(output_dir)
    if not shared:
        if os.path.isdir(output_dir):
            shutil.rmtree(output_dir, onexc=_keep_held_dir)
        stale = [n[:-4] for n in (os.listdir(pex_dir) if os.path.isdir(pex_dir) else [])
                 if n.lower().endswith('.pex')]
    else:
        stale = read_owned(output_dir, owner) - shared
    for name in stale:
        _remove_quietly(os.path.join(pex_dir, name + '.pex'))
    os.makedirs(output_dir, exist_ok=True)
    return shared


def _keep_held_dir(func, path: str, exc: BaseException) -> None:
    """rmtree hook: keep an emptied dir another process holds; else raise.

    See: docs/commentary/script_convert.md#wipe-output-dir
    """
    if func is not os.rmdir or not isinstance(exc, PermissionError):
        raise exc


def _remove_quietly(path: str) -> None:
    """Remove a file, tolerating one that vanished or is locked."""
    try:
        os.remove(path)
    except OSError:
        pass


def load_bounds_cache(export_dir: str) -> str:
    """Load the mesh-bounds cache and return its path, warning when stale.

    See: docs/commentary/script_convert.md#bounds-cache-schema
    """
    cache = str(assets_for(export_dir) / 'mesh_bounds_cache.json')
    if not bounds_cache_is_current(cache):
        print("  WARNING: mesh bounds cache is missing or predates the current "
              "schema.\n"
              "           Breakaway/trap havok releases will NOT be emitted "
              "(planks and traps\n"
              "           will hang instead of falling).  Run the import or "
              "meshes step to\n"
              f"           rebuild it: {cache}")
    load_mesh_bounds(cache, quiet=True)
    return cache


def _static_scripts() -> dict:
    """{name: path} of static .psc for the target; on FO4, fallout4/ overrides and Cleanroom UI's scripts."""
    dirs = [_STATIC_DIR] + ([os.path.join(_STATIC_DIR, 'fallout4')] if is_fallout4() else [])
    found = {n: os.path.join(d, n) for d in dirs if os.path.isdir(d)
             for n in os.listdir(d) if n.endswith('.psc') and not (is_fallout4() and is_unused(n[:-4]))}
    return {**found, **({n: str(p) for n, p in cleanroom.scripts().items()} if is_fallout4() else {})}


def _deploy_static(path: str, dest: str) -> None:
    """Copy one static script; on Fallout 4 a shared one becomes its Fallout 4 version."""
    if not is_fallout4() or os.path.dirname(path) != _STATIC_DIR:
        shutil.copy2(path, dest)
        return
    with open(path, encoding='utf-8') as src:
        text = fallout4_helper(os.path.basename(path)[:-4], src.read())
    with open(dest, 'w', encoding='utf-8', newline='\n') as out:
        out.write(text)


def deploy_static_scripts(export_dir: str, output_dir: str,
                          shared: frozenset = frozenset()) -> list:
    """Copy the static scripts for a masterless plugin; purge them for a dependent.

    Returns the script names copied. A copy another plugin in this folder owns
    (`shared`) is never purged.
    See: docs/commentary/script_convert.md#static-scripts-ownership
    """
    sources = _static_scripts()
    names = list(sources)
    if not masters_from_export_header(export_dir):
        for name, path in sources.items():
            _deploy_static(path, os.path.join(output_dir, name))
        return [name[:-4] for name in names]
    print('  Static scripts: skipped (owned by this plugin\'s master)')
    for name in (n for n in names if n[:-4] not in shared):
        for stale in (os.path.join(output_dir, name),
                      os.path.join(os.path.dirname(output_dir),
                                   name[:-4] + '.pex')):
            if os.path.isfile(stale):
                os.remove(stale)
                print(f'    removed stale master-owned copy: {stale}')
    return []


def build_xref(export_dir: str) -> CrossRefGraph:
    """The cross-reference graph, with the cross-script ref-as-int analysis and, on Fallout 4, the shipped movies."""
    print('  Building cross-reference graph...')
    xref = CrossRefGraph()
    xref.load_from_export(export_dir)
    if is_fallout4():
        xref.movies, xref.export_dir = frozenset(source_movies(export_dir)), export_dir
    print(f'    {len(xref.formid_to_edid)} FormID->EditorID mappings')
    print(f'    {len(xref.script_formid_to_edid)} scripts, '
          f'{len(xref.quest_edids)} quests')
    scpt_path = os.path.join(export_dir, 'SCPT.txt')
    if os.path.exists(scpt_path):
        xref.build_ref_as_int_map(scpt_path)
        if xref.ref_as_int:
            print(f'    {len(xref.ref_as_int)} ref variables detected as '
                  f'integer-only (cross-script)')
    return xref


def load_records(export_dir: str, sigs: tuple) -> dict:
    """signature -> parsed records; a missing export file is an empty list."""
    out = {}
    for sig in sigs:
        path = os.path.join(export_dir, f'{sig}.txt')
        out[sig] = parse_export_file(path) if os.path.exists(path) else []
    return out


def script_records(export_dir: str, sigs: tuple) -> dict:
    """load_records, its PACK records read through talking_packs."""
    out = load_records(export_dir, sigs)
    out.update({'PACK': talking_packs(export_dir, out['PACK'])} if 'PACK' in out else {})
    return out


def talking_packs(export_dir: str, packs: list) -> list:
    """`packs` read through find_talks on Fallout 4, against the actors placed in the export and its masters; as
    they are otherwise.
    See: docs/fork/fo4_pipeline.md#find-talks
    """
    if not is_fallout4():
        return packs
    actors = set()
    for path in (os.path.join(d, f'{sig}.txt') for d in export_dirs_with_masters(export_dir) for sig in PLACED_ACTORS):
        if os.path.exists(path):
            with open(path, encoding='utf-8', errors='replace') as lines:
                actors.update(line[7:].strip().upper() for line in lines if line.startswith('FormID='))
    return [find_talks(rec, actors) for rec in packs]


def chain_records(export_dir: str, by_type: dict, sigs: tuple) -> dict:
    """`by_type`'s `sigs` records after every master's, deepest master first.

    See: docs/fork/fo4_pipeline.md#master-mirrors
    """
    masters = [load_records(d, sigs) for d in export_dirs_with_masters(export_dir)[:-1]]
    return {sig: [*(r for m in masters for r in m[sig]), *by_type.get(sig, ())] for sig in sigs}


def master_readers(own: list, chain: list, xref: CrossRefGraph) -> list:
    """The masters' SCPT records, among `chain`, that the plugin (its SCPT records: `own`) does not change but that
    read a variable of a record it gives another script; ids as the plugin numbers them.

    See: docs/commentary/script_convert.md#rescripted-readers
    """
    if not xref.rescripted:
        return []
    mine = {rec.get('EditorID', '').lower() for rec in own}
    latest = {rec.get('EditorID', '').lower(): rec for rec in chain}
    return [{**rec, 'FormID': xref.edid_to_formid.get(name, rec['FormID'])} for name, rec in latest.items()
            if name not in mine and xref.reads_rescripted(rec.get('SCTX', ''))]


def service_menu_topics(by_type: dict) -> dict:
    """DIAL FormID -> service menu name: the service-typed menu topics, and on Fallout 4 the GAME_TOPICS."""
    games = GAME_TOPICS if is_fallout4() else {}
    kinds = {rec.get('FormID', ''): service_menu_kind(rec) or games.get((rec.get('EditorID') or '').lower(), '')
             for rec in by_type.get('DIAL', [])}
    return {fid: kind for fid, kind in kinds.items() if kind}


def topic_unlock_globals(by_type: dict, unlock_plan: dict) -> dict:
    """DIAL EditorID (lower) -> unlock global, so a script `AddTopic X` opens the same gate."""
    out = {}
    for d in by_type.get('DIAL', []):
        edid = (d.get('EditorID') or '').lower()
        fid = d.get('FormID', '')
        if not edid or not fid:
            continue
        gname = unlock_plan['gated'].get(int(fid, 16) & 0xFFFFFF)
        if gname:
            out[edid] = gname
    return out


def quest_edids_by_fid(by_type: dict) -> dict:
    """QUST low-24 FormID -> EditorID."""
    return {int(r['FormID'], 16) & 0xFFFFFF: (r.get('EditorID') or '')
            for r in by_type.get('QUST', []) if r.get('FormID')}


def chargen_menu_plan(export_dir: str) -> dict:
    """The ShowBirthsignMenu / ShowClassMenu page plan, shared with the importer."""
    bsgn_p = os.path.join(export_dir, 'BSGN.txt')
    clas_p = os.path.join(export_dir, 'CLAS.txt')
    if not (os.path.exists(bsgn_p) or os.path.exists(clas_p)):
        return {}
    spel_map = {int(r['FormID'], 16) & 0xFFFFFF: r['EditorID']
                for r in load_records(export_dir, ('SPEL',))['SPEL']
                if r.get('FormID') and r.get('EditorID')}
    menus = build_chargen_menus(
        parse_export_file(bsgn_p) if os.path.exists(bsgn_p) else [],
        parse_export_file(clas_p) if os.path.exists(clas_p) else [],
        spel_map)
    if menus:
        print('    Chargen menus: ' + ', '.join(
            f"{k} ({len(v['actions'])} options, {len(v['pages'])} pages)"
            for k, v in sorted(menus.items())))
    return menus
