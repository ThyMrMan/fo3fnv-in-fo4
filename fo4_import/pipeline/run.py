"""Build an FNV interior cell (and a rectangle of a worldspace's cells) for Fallout 4: the scope's meshes converted in
worker processes into the mesh cache, then the spike's records and assets (spike.cell.build).

    py -3.14 -m fo4_import.pipeline.run --export export/FalloutNV.esm --out <Data>/FalloutNV.esm
        --data <Data> --scripts temp/fo4_scripts/FalloutNV.esm --world WastelandNV --region -19 -1 -17 1
        GSDocMitchellHouse

See: docs/fork/fo4_pipeline.md#skeleton
"""

import argparse
import collections
import os
import sys
import time
from pathlib import Path

from core import build_resources
from core.heavy_lock import hold_heavy_lock
from core.process_job import create_pool_job
from core.subprocess_flags import configure_multiprocessing, utf8_output
from fo4_import.base.ba2_pack import drop_packed, restore_packed, restore_sounds, stashed
from fo4_import.base.install import use_source
from fo4_import.base.source_fault import report as fault_report, stamp as fault_stamp
from fo4_import.pipeline import build_inputs, eta, eta_inputs, player_body
from fo4_import.pipeline.build_args import parser
from fo4_import.pipeline.build_steps import convert_scripts, remake_lights, source_state, stamp_path, write_stamp
from fo4_import.pipeline.converters import placed_types
from fo4_import.pipeline.export_index import (DELETED, export_file, export_masters, export_records, own_records,
                                              plugin_sources)
from fo4_import.pipeline.light_choice import STAMP_KEY, choose
from fo4_import.pipeline.master_space import UNCLASSIFIED
from fo4_import.pipeline.mesh_cache import warm
from fo4_import.pipeline.mod_dirs import plugin_dirs
from fo4_import.pipeline.ran_code import SCRIPTS
from fo4_import.pipeline.script_hotfix import clear_built
from fo4_import.pipeline.stage_timer import LISTENERS, charged, clocked, records, report, sample
from fo4_import.spike import facegen, replacements
from script_convert.constants import PLACED_REF_SIGS
from tools.script.compile_papyrus import TALLY
from fo4_import.spike.cell import build, find_cell, placed_bases, world_model
from fo4_import.spike.exterior import PERSISTENT, Exterior, grid_of
from fo4_import.spike.interiors import scope
from fo4_import.spike.master_bases import master_bases
from fo4_import.spike.object_lod import lod_sources

#: Record types whose scripts name forms (SCRO): scripts, and quests' stage result scripts.
SCRIPTED = ('SCPT', 'QUST')


#: The exit code of a build not started because a master's faces are out of date (stale_master_faces).
MASTER_FACES = 8


def stale_master_faces(args: argparse.Namespace) -> None:
    """Exit MASTER_FACES when a plugin in --plugin-dirs has faces from an earlier build of it: running them changes
    NPC_ records this build reads, so it would build twice.
    See: docs/fork/fo4_plugin_layout.md#masters-faces
    """
    found = [(p, why) for p, why in facegen.stale_in(args.plugin_dirs) if p.resolve() != args.out.resolve()]
    for plugin, why in found:
        print(f'not started: {plugin.name}: {why}. Run them first, or this plugin builds twice: '
              f'py -3.14 -m fo4_import.pipeline.build_plan --run --only "{plugin}"', flush=True)
    if found:
        sys.exit(MASTER_FACES)


def scope_models(export_dir: Path, cell_edid: 'str | None', exteriors: tuple) -> list:
    """The FNV mesh files of the bases placed in cell `cell_edid` (None: no named cell), the `exteriors`
    (build()'s) and the interiors their doors reach, and their LOD meshes, as build() makes them first; not those
    build() takes from a master (spike.master_bases)."""
    all_refs = export_records(export_dir, 'REFR')
    outside = [r for spec in exteriors for r in Exterior(export_dir, all_refs, *spec).refs]
    start = find_cell(export_dir, cell_edid) if cell_edid else None
    used = {int(r['NAME'], 16) for r in scope(export_dir, all_refs, start, outside)[1] + outside}
    recs = [rec for sig, rec in placed_bases(export_dir, used).values()
            if sig in placed_types('record', 'pickup', 'readable') and not master_bases(str(export_dir)).takes(sig, rec)]
    recs += [r for sig in placed_types('item') for r in export_records(export_dir, sig) if int(r['FormID'], 16) in used]
    paths = {export_file(export_dir, 'meshes', world_model(r).replace('/', '\\').lower()) for r in recs if world_model(r)}
    return sorted(p for p in paths | lod_sources(export_dir, recs) if p.exists())


def scope_cells(args: argparse.Namespace) -> tuple:
    """(low (x, y), high (x, y)) grid corners of the first worldspace's cells to build: --region, else --around
    and --radius; (None, None) with --whole."""
    if args.whole:
        return None, None
    if args.region:
        x0, y0, x1, y1 = args.region
        return (min(x0, x1), min(y0, y1)), (max(x0, x1), max(y0, y1))
    (x, y), r = args.around, args.radius
    return (x - r, y - r), (x + r, y + r)


def world_names(export_dir: Path, names: list) -> list:
    """`names` with `all` standing for every FNV worldspace that has grid cells and `reached` for those of them
    reached_worlds() finds, each in the export's order; every name once."""
    if not {'all', 'reached'} & set(names):
        return list(names)
    cells = export_records(export_dir, 'CELL')
    grids = {c.get('ParentWRLD') for c in cells if 'XCLC.X' in c}
    reached = reached_worlds(export_dir, cells) if 'reached' in names else set()
    worlds = [w for w in export_records(export_dir, 'WRLD') if w['FormID'] in grids and w.get('EditorID')]
    out = []
    for name in names:
        add = [w['EditorID'] for w in worlds if name == 'all' or name == 'reached' and w['FormID'] in reached]
        out += [n for n in (add if name in ('all', 'reached') else [name]) if n not in out]
    return out


def reached_worlds(export_dir: Path, cells: list) -> set:
    """FNV worldspace FormIDs a load door leads into or a script (SCRO: scripts, quest stages) names a reference
    in: FFEncounterWorld is reached only by its scripts' MoveTo, TestMap01 by nothing.
    See: docs/fork/fo4_pipeline.md#reached-worlds
    """
    world_of = {c['FormID']: c.get('ParentWRLD') for c in cells}
    refs = {r['FormID']: r for sig in ('REFR', 'ACHR', 'ACRE') for r in export_records(export_dir, sig)}
    named = {v for sig in SCRIPTED for r in export_records(export_dir, sig) for k, v in r.items() if 'SCRO' in k}
    targets = {r['XTEL.Door'] for r in refs.values() if r.get('XTEL.Door')} | named
    return {world_of.get(refs[t].get('ParentCELL')) for t in targets if t in refs} - {None}


def exteriors(args: argparse.Namespace) -> tuple:
    """build()'s worlds: addon_worlds() of a source with masters, whatever --world says; else the first --world in
    scope_cells() and the rest whole."""
    if export_masters(str(args.export)):
        return addon_worlds(args.export)
    names = world_names(args.export, args.world)
    return tuple((name, *(scope_cells(args) if name == names[0] else (None, None))) for name in names)


def addon_worlds(export_dir: Path) -> tuple:
    """build()'s worlds for a source with masters: its own worldspaces that have grid cells and a door or script
    reaches, whole, and its masters' in the cells it edits alone (edited_grids); the largest of those first.
    See: docs/fork/fo4_plugin_layout.md#edited-cells
    """
    cells, own = export_records(export_dir, 'CELL'), len(export_masters(str(export_dir)))
    size = collections.Counter(c.get('ParentWRLD') for c in cells if 'XCLC.X' in c)
    names = {w['FormID']: w['EditorID'] for w in export_records(export_dir, 'WRLD') if w.get('EditorID')}
    mine = {world for world in names if int(world, 16) >> 24 == own}
    new = sorted(mine & reached_worlds(export_dir, cells) & size.keys(), key=list(names).index)
    edited = {world: grids for world, grids in edited_grids(export_dir).items() if world in names.keys() - mine}
    masters = [(names[world], min(edited[world]), min(edited[world]), frozenset(edited[world]))
               for world in sorted(edited, key=lambda world: -size[world])]
    return tuple(masters[:1] + [(names[world], None, None) for world in new] + masters[1:])


def edited_grids(export_dir: Path) -> dict:
    """{FNV worldspace FormID: grid cells} a plugin with masters edits: the exterior cells it holds, and those its
    own persistent references (not deleted ones, which have no position) stand in; {} for a masterless plugin.
    See: docs/fork/fo4_plugin_layout.md#edited-cells
    """
    if not export_masters(str(export_dir)):
        return {}
    out, kept = collections.defaultdict(set), {}
    for cell in export_records(export_dir, 'CELL'):
        if int(cell.get('RecordFlags', 0)) & PERSISTENT and cell.get('ParentWRLD'):
            kept[cell['FormID']] = cell['ParentWRLD']
    for cell in own_records(export_dir, 'CELL'):
        if cell.get('ParentWRLD') and 'XCLC.X' in cell and cell['FormID'] not in kept:
            out[cell['ParentWRLD']].add((int(cell['XCLC.X']), int(cell['XCLC.Y'])))
    for ref in (r for sig in (*PLACED_REF_SIGS, 'PGRE') for r in own_records(export_dir, sig)):
        if ref.get('ParentCELL') in kept and not int(ref.get('RecordFlags', 0)) & DELETED:
            out[kept[ref['ParentCELL']]].add(grid_of(ref))
    return dict(out)


def arguments() -> argparse.Namespace:
    """The command line (the module notes)."""
    return parser().parse_args()


def main():
    """Build the plugin and assets once any other heavy job on the machine has finished, its stamp saying
    running, then finished or failed; the loose copies of its archives' files are back for the build and gone
    after it (but with --keep-loose); then settle_mods.
    See: docs/fork/fo4_pipeline.md#build-stamp
    See: docs/fork/fo4_pipeline.md#main-archive
    """
    utf8_output()
    args = arguments()
    stale_master_faces(args)
    if args.resources:
        os.environ[build_resources.ENV_VAR] = args.resources
    hold_heavy_lock(' '.join(['fo4_import.pipeline.run'] + sys.argv[1:]))
    configure_multiprocessing()
    create_pool_job()
    args.choice = choose(args.out, args.light, args.switch_plugin_type)
    stop_sampling = sample()
    print(resources_line())
    way = 'moved back from the stash' if stashed(args.data, args.out.name) else 'written from the archive'
    restored, took = clocked(restore_packed, args.data, args.out.name)
    print(f'loose files restored from the Main archive: {restored} in {took:.1f}s ({way})')
    sounds, took = clocked(restore_sounds, args.data, args.out.name)
    print(f'staged sounds restored from the archives (new staging folder): {sounds} in {took:.1f}s')
    LISTENERS.append(estimate(args))
    started = time.time()
    extra = {'command': ' '.join(['fo4_import.pipeline.run'] + sys.argv[1:]), 'argv': sys.argv[1:], **source_state(),
             STAMP_KEY: args.choice.light}
    write_stamp(args.out, 'running', started, extra)
    build_inputs.start(build_inputs.record_dir(args.out))
    counts = {}
    try:
        counts = build_all(args, started)
        print(f'inputs record written in {clocked(build_inputs.write, args.out, args.data, sys.argv[1:])[1]:.1f}s')
        if not args.keep_loose:
            dropped, took = clocked(drop_packed, args.data, args.out.name)
            print(f'loose files the archives hold, removed: {dropped} in {took:.1f}s')
    except BaseException:
        stop_sampling()
        write_stamp(args.out, 'failed', started, {**extra, **profile_stamp(counts)})
        raise
    stop_sampling()
    write_stamp(args.out, 'finished', started, {**extra, **fault_stamp(), **profile_stamp(counts)})
    settle_mods(args.out, started)


def settle_mods(plugin: Path, started: float) -> None:
    """In the mods beside built `plugin`: clear_built and remake_lights."""
    clear_built(plugin.parent.parent, plugin, started)
    remake_lights(plugin.parent.parent, plugin)


def resources_line() -> str:
    """'resources: <profile> (...)': the profile, the cores and memory it leaves the build's workers."""
    name, box = build_resources.profile_name(), build_resources.machine()
    budget = build_resources.memory_budget(box, name)
    memory = f', {budget / build_resources.GB:.1f} GB for workers now' if budget is not None else ''
    return f'resources: {name} ({build_resources.core_workers(box.cpus, name)} of {box.cpus} cores{memory})'


def estimate(args: argparse.Namespace) -> eta.Live:
    """Print this build's estimated time, cold and cached, from its last finished build's record, else from its
    export; the listener that prints the time left as it runs (from the cached plan when there is a record).
    See: docs/fork/fo4_build_resources.md#eta
    """
    model, bench, profile = eta.load(), eta.benchmark(), build_resources.profile_name()
    found = eta_inputs.record_build(stamp_path(args.out))
    if found:
        feats, source = eta_inputs.features(found[1], found[1].get(eta_inputs.MASTERS_COUNT, 1)), 'its last build'
    else:
        own = eta_inputs.export_counts(args.export, model['per_record'])
        feats = eta_inputs.export_features(own, bool(export_masters(str(args.export))), model)
        source = 'its export, as a whole-plugin build'
    print(f'estimate: {eta.summary(model, feats, bench, profile)} (from {source}; {eta.NOTE})')
    plan = eta.predict(model, feats, None if found else True, bench, profile)
    return eta.Live(plan, window=bool(os.environ.get(eta.PROGRESS_ENV))).start()


def profile_stamp(counts: dict) -> dict:
    """The stamp's machine-readable profile of this build: each stage's seconds and peak memory, the counts, the
    resource profile and the machine's cores and memory.
    See: docs/fork/fo4_build_resources.md#stage-memory
    """
    box = build_resources.machine()
    return {'stages': records(), 'counts': dict(sorted(counts.items())),
            'resources': {'profile': build_resources.profile_name(), 'cpus': box.cpus,
                          'memory_gb': round(box.total / build_resources.GB, 1)}}


def build_all(args: argparse.Namespace, started: float) -> dict:
    """The scripts converted (with --scripts), the plugin and assets built on the women's body chosen
    (player_body); the counts, each stage's time and every source fault (source_fault.report) printed; the counts.
    The source plugin is named first: the steps before `build` read it too.
    See: docs/fork/fo4_pipeline.md#source-first
    """
    sources = plugin_sources(args.export)
    use_source(sources[0][0], sources[1:])
    for line in player_body.choose(args.export, args.mod_sources):
        print(line)
    if args.scripts:
        charged('script conversion', convert_scripts, args.export, args.scripts, part=SCRIPTS)
    worlds = exteriors(args)
    models = scope_models(args.export, args.cell, worlds)
    converted = charged('mesh cache', warm, models, args.export, args.workers)
    print(f'mesh cache: {len(models)} meshes ready in {time.time() - started:.1f}s')
    dirs = plugin_dirs(args.plugin_dirs, args.mod_sources)
    table = replacements.load(args.replacements, args.profile, dirs)
    for warning in table.warnings:
        print(f'replacements: {warning}')
    counts = build(args.export, args.out, args.data, args.cell, args.scripts, worlds, table, dirs, args.test_cell,
                   args.choice)
    counts.update({f'master FormIDs not renumbered, left as is ({key})': n for key, n in UNCLASSIFIED.items()})
    counts.update({**TALLY, 'meshes in scope': len(models), 'meshes converted': converted,
                   eta_inputs.MASTERS_COUNT: int(bool(export_masters(str(args.export))))})
    for key, count in sorted(counts.items()):
        print(f'{key}: {count}')
    print('\n'.join(report()))
    print('\n'.join(fault_report()))
    print(f'built in {time.time() - started:.1f}s')
    return counts


if __name__ == '__main__':
    main()
