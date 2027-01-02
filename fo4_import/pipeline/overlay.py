"""Build an asset overlay: a replacer's textures and meshes, loose or in its .bsa (no plugin), converted for the files built plugins
already ship, into a folder of its own with an empty ESL that loads its archives after theirs.

    py -3.14 -m fo4_import.pipeline.overlay --out "<mods>/F3NV - NVTUP" --name "F3NV - NVTUP"
        --built "<mods>/F3NV - Fallout New Vegas/FalloutNV.esm" --mods "<mods>/FNV Texture Upscale Project (NVTUP) 2.0"

See: docs/fork/fo4_plugin_layout.md#asset-overlays
"""

import argparse
import collections
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from core import build_resources
from core.heavy_lock import hold_heavy_lock
from core.process_job import create_pool_job
from core.subprocess_flags import configure_multiprocessing
from fo4_import.base.ba2 import Archives
from fo4_import.base.ba2_pack import pack_main, pack_record, pack_textures, write_later
from fo4_import.base.source_fault import FAULTS, report as fault_report, stamp as fault_stamp, without_fault
from fo4_import.base.writer import FO4PluginWriter
from fo4_import.nif import bgsm, height
from fo4_import.nif.convert_static import (HEIGHT_SUFFIX, MASK_SUFFIX, PREFIX, height_file, height_map_path,
                                           texture_source)
from fo4_import.pipeline import build_inputs, overlay_worn
from fo4_import.pipeline.build_steps import write_stamp
from fo4_import.pipeline.elric_cache import finish, write_new
from fo4_import.pipeline.export_index import OVERLAY_ENV, asset_chain, export_file, source_game
from fo4_import.pipeline.mesh_cache import warm
from fo4_import.pipeline.stale_files import list_path, made as files_made, prune
from fo4_import.pipeline.texture_packs import OTHER, open_pack, other_exports, other_pictures
from fo4_import.spike.exterior import ground_specs
from fo4_import.spike.statics import UNSHADOWED, copy_texture, ground_red, stage_spec, write_assets
from asset_convert import paths as data_paths

#: A shipped specular map derived from an FNV normal map (spec_map_path) or mask (mask_map_path): its path before `_s`.
SPEC = re.compile(r'^textures/fnv/(.+)_s(_g[^/]*)?\.dds$')
#: The mesh names a build ships a model under that the overlay converts: {suffix: write_assets arguments}.
VARIANTS = {'': {}, 'load': {'load': True}, UNSHADOWED: {'shadows': False}}


def shipped(plugin: Path) -> set:
    """Lowercase '/'-separated paths `plugin`'s folder ships: its files list and its Textures archive record."""
    folder = plugin.parent
    listed = list_path(plugin).read_text(encoding='utf-8').lower().replace('\\', '/')
    record = pack_record(folder / f'{plugin.stem} - Textures.ba2')
    packed = json.loads(record.read_text(encoding='utf-8'))['manifest'] if record.is_file() else {}
    loose = folder / 'Textures'
    names = [p.relative_to(loose).as_posix().lower() for p in loose.rglob('*.dds')] if loose.is_dir() else []
    return set(listed.splitlines()) | {f'textures/{name}' for name in (*packed, *names)}


def derived(ships: set) -> dict:
    """{texture an overlay may replace (under textures/): [(specular map `ships` holds that is made from it, the normal
    map or mask it is named for)]}: a mask, a normal map, or the height map beside one."""
    specs = {}
    for match in filter(None, map(SPEC.match, ships)):
        mask, bare = match[1].removesuffix(MASK_SUFFIX), match[1].removesuffix(HEIGHT_SUFFIX)
        named = f'{mask}.dds' if mask != match[1] else f'{bare}{height.NORMAL}'
        made_from = {named, height.beside(named)} - {'', named if bare != match[1] else ''}
        for texture in made_from:
            specs.setdefault(texture, []).append((match[0], named))
    return specs


def replaceable(ships: set) -> set:
    """The source files (texture_packs.Pack.files) that would change one `ships` holds: its textures, what its
    specular maps are made from, the height maps beside its normal maps, and its meshes (VARIANTS, worn_pieces)."""
    out = {f'textures/{rel}' for rel in derived(ships)}
    out |= {height.beside(path.replace('/fnv/', '/', 1)) for path in ships if path.startswith('textures/fnv/')} - {''}
    out |= {path.replace('/fnv/', '/', 1) for path in ships if path.startswith(('textures/fnv/', 'meshes/fnv/'))}
    out |= {f'meshes/{rel}' for rel in overlay_worn.worn_pieces(ships)}
    return out | {f'{path[:-len(suffix) - 4]}.nif' for path in out for suffix in VARIANTS
                  if suffix and path.endswith(f'{suffix}.nif')}


def textures(export_dir: Path, data_dir: Path, ships: set, rels: set, workers: int) -> collections.Counter:
    """Copy each of texture paths `rels` that `ships` holds (premultiplied ones mended, over `workers` processes),
    and derive again the shipped specular maps of each normal map, mask or height map among them, ground's
    (ground_specs) as dim as a build makes them (ground_red); counts.
    See: docs/fork/fo4_plugin_layout.md#premultiplied-replacers
    """
    specs, again, counts, later = derived(ships), {}, collections.Counter(), []
    ground = ground_specs(export_dir)
    for rel in sorted(rels):
        source = texture_source(rel)
        if f'textures/fnv/{rel}' in ships:
            counts['textures copied'] += copy_texture(export_dir, data_dir, source, later)
        again.update(specs.get(rel, ()))
    for spec, named in again.items():
        source = export_file(export_dir, 'textures', named)
        if source.is_file():
            rel = spec[len('textures/'):]
            counts['specular maps derived'] += stage_spec(
                export_dir, data_dir, rel.replace('/', '\\'), texture_source(named),
                ground_red(source) if rel in ground else None)
    if later:
        write_later(later, workers)
    return counts


def height_materials(export_dir: Path, data_dir: Path, plugin: Path, rels: set) -> int:
    """Write into `data_dir` every material built `plugin` ships that has no shine map and whose normal map has its
    height map among texture paths `rels`, now naming that height map's map (height_map_path), staged; how many.
    See: docs/fork/fo4_shader_mods.md#height
    """
    wanted, made = {rel for rel in rels if rel.endswith(height.HEIGHT)}, 0
    shipped_in = Archives(plugin.parent, f'{plugin.stem} - Main.ba2', ('materials',)) if wanted else None
    for path in shipped_in.names(f'materials\\{PREFIX}\\') if wanted else ():
        if not path.endswith('.bgsm'):
            continue
        mat = bgsm.read(shipped_in.read(path))
        normal = mat['textures']['normal'].lower().replace('\\', '/').removeprefix(f'{PREFIX}/')
        if mat['specular'] or mat['textures']['smooth_spec'] or height.beside(normal) not in wanted \
                or not height_file(export_dir, texture_source(normal)):
            continue
        target = height_map_path(normal)
        mat['textures']['smooth_spec'] = target.replace('\\', '/')
        write_new(data_dir / 'Materials' / path.split('\\', 1)[1].replace('\\', '/'), bgsm.write(mat))
        stage_spec(export_dir, data_dir, target, texture_source(normal))
        made += 1
    return made


def pack_textures_in(args: argparse.Namespace, packs: list, plugin: Path, ships: set) -> collections.Counter:
    """textures() of built `plugin` from each of `packs`, the last holding a path winning, each pack read over the
    game alone; one showing the other game's picture there is left out (other_pictures) and printed; then, for
    `args.height_maps`, what the game's own height maps change. Counts.
    See: docs/fork/fo4_plugin_layout.md#other-picture
    """
    export_dir, done, counts = args.export_root / plugin.name, set(), collections.Counter()
    others, name = other_exports(args.export_root, export_dir), OTHER[source_game(export_dir)][1]
    if not others:
        print(f'{plugin.name}: {name} is not exported here, so no texture was checked for showing its picture instead')
    can = {f[len('textures/'):] for f in replaceable(ships) if f.startswith('textures/')}
    for pack in reversed(packs):
        rels = {rel for rel in pack.held('textures') - done
                if rel in can or rel.endswith(height.HEIGHT) and pack.file(f'textures/{rel}')}
        wrong = other_pictures(pack, rels, export_dir, others)
        for rel in wrong:
            print(f'left out, it is the picture {name} has there: textures/{rel}')
        counts['textures left out, another picture'] += len(wrong)
        search([pack])
        counts += replaced(args, export_dir, plugin, ships, rels.difference(wrong))
        done |= rels.difference(wrong)
    if args.height_maps:
        search([])
        own = own_heights(export_dir) - done
        counts += replaced(args, export_dir, plugin, ships - {f'textures/{PREFIX}/{rel}' for rel in own}, own)
    search(packs)
    return counts


def replaced(args: argparse.Namespace, export_dir: Path, plugin: Path, ships: set, rels: set) -> collections.Counter:
    """textures() and height_materials() of texture paths `rels`; counts."""
    counts = textures(export_dir, args.out, ships, rels, args.workers)
    counts['materials given a height map'] += height_materials(export_dir, args.out, plugin, rels)
    return counts


def own_heights(export_dir: Path) -> set:
    """The height maps (under textures/) `export_dir`'s game and its masters ship."""
    roots = [Path(layer) / 'textures' for layer in asset_chain(export_dir)]
    return {path.relative_to(root).as_posix().lower() for root in roots for path in root.rglob(f'*{height.HEIGHT}')}


def search(packs: list) -> None:
    """Look files up in `packs`, the last first, before the exports."""
    os.environ[OVERLAY_ENV] = os.pathsep.join(str(layer) for pack in reversed(packs) for layer in pack.layers)


def meshes(export_dir: Path, data_dir: Path, plugin: Path, ships: set, rels: set, workers: int) -> tuple:
    """Convert each of mesh paths `rels` that `ships` of built `plugin` holds under a VARIANTS name or worn, with its
    materials and textures: (the VARIANTS meshes' paths, how many worn ones). One with a source fault is left out,
    counted; one that cannot be worn as it ships, printed.
    See: docs/fork/fo4_plugin_layout.md#worn-replacers
    """
    worn = {rel: made for rel, made in overlay_worn.worn_pieces(ships).items() if rel in rels}
    fitter = overlay_worn.fitter(export_dir, plugin) if worn else None
    worn, left = overlay_worn.split(fitter, worn)
    plain = ships - {f'meshes/{piece.name}' for made in worn.values() for piece in made}
    todo = [(rel, how) for rel in sorted(rels - left) for suffix, how in VARIANTS.items()
            if f'meshes/fnv/{rel[:-4]}{suffix}.nif' in plain]
    warm(sorted({export_file(export_dir, 'meshes', rel) for rel in {*worn, *(rel for rel, _ in todo)}}), export_dir,
         workers)
    made = (without_fault(write_assets, export_dir, rel, data_dir, **how) for rel, how in todo)
    statics = [data_dir / 'Meshes' / files[0] for files in made if files]
    return statics, sum(without_fault(overlay_worn.write_worn, fitter, data_dir, rel, pieces) or 0
                        for rel, pieces in worn.items())


def overlay(args: argparse.Namespace, unpacked: Path) -> dict:
    """Convert the `args.mods` files every `args.built` plugin ships into `args.out`, collision added, and pack
    them behind an empty ESL, dropping what the last run made and this one did not; archives are read out below
    `unpacked`. Counts."""
    started, ships = time.time(), {plugin: shipped(plugin) for plugin in args.built}
    wanted = set().union(*map(replaceable, ships.values()))
    packs = [open_pack(mod, unpacked / str(i), wanted) for i, mod in enumerate(args.mods)]
    meshes_in = set().union(*(pack.held('meshes') for pack in packs))
    counts, made = {'mod textures': len(set().union(*(pack.held('textures') for pack in packs))),
                    'mod meshes': len(meshes_in)}, []
    for plugin, held in ships.items():
        for key, n in pack_textures_in(args, packs, plugin, held).items():
            counts[f'{key} ({plugin.name})'] = n
        built, worn = meshes(args.export_root / plugin.name, args.out, plugin, held, meshes_in, args.workers)
        counts |= {f'meshes converted ({plugin.name})': len(built), f'worn meshes fitted ({plugin.name})': worn}
        made += built
    counts['meshes left without collision'] = len(finish(made))
    counts['source faults'] = len(FAULTS)
    esl = args.out / f'{args.name}.esl'
    prune(esl, args.out, files_made(args.out, '', started))
    FO4PluginWriter(masters=[p.name for p in args.built], is_esm=False, is_esl=True,
                    description=f'F3NV asset overlay: {args.name}').write(str(esl))
    counts['textures packed'] = pack_textures(args.out, esl.name)
    counts['files packed into the Main and voices archives'] = pack_main(args.out, esl.name)
    return counts


def arguments() -> argparse.Namespace:
    """The command line (the module notes)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', required=True, type=Path, help='The overlay mod folder to write')
    ap.add_argument('--name', required=True, help='The overlay ESL and archive name')
    ap.add_argument('--built', required=True, nargs='+', type=Path, help='Built FO4 plugins the overlay replaces in')
    ap.add_argument('--mods', nargs='+', type=Path, default=[],
                    help='Replacer mod folders, in load order (a later one wins)')
    ap.add_argument('--height-maps', action='store_true',
                    help="Put the game's own height maps into the shine maps, for games built before builds did")
    ap.add_argument('--export-root', type=Path, default=data_paths.EXPORT, help='Folder of the FNV exports')
    ap.add_argument('--workers', type=int, default=0, help='Texture and mesh processes (default: what --resources allows)')
    ap.add_argument('--resources', choices=sorted(build_resources.PROFILES),
                    help=f'How much of the machine it may use (default: ${build_resources.ENV_VAR}, else '
                         f'{build_resources.DEFAULT})')
    args = ap.parse_args()
    if not (args.mods or args.height_maps):
        ap.error('nothing to convert: give --mods, --height-maps or both')
    return args


def main():
    """Build the overlay once any other heavy job has finished, its stamp saying running, then finished or failed;
    its reads recorded as pipeline.run's are (build_inputs), its --built plugins as its masters.
    See: docs/fork/fo4_plugin_layout.md#replay
    """
    args = arguments()
    command = ' '.join(['fo4_import.pipeline.overlay'] + sys.argv[1:])
    hold_heavy_lock(command)
    configure_multiprocessing()
    create_pool_job()
    if args.resources:
        os.environ[build_resources.ENV_VAR] = args.resources
    started, stamp = time.time(), args.out / f'{args.name}.esl'
    extra = {'command': command, 'argv': sys.argv[1:]}
    write_stamp(stamp, 'running', started, extra)
    build_inputs.start(build_inputs.record_dir(stamp))
    for plugin in args.built:
        build_inputs.MASTERS.cover('plugin', plugin)
    try:
        data_paths.FO4_CACHE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='packs-', dir=data_paths.FO4_CACHE) as unpacked:
            counts = overlay(args, Path(unpacked))
        build_inputs.write(stamp, args.out, sys.argv[1:])
    except BaseException:
        write_stamp(stamp, 'failed', started, extra)
        raise
    write_stamp(stamp, 'finished', started, {**extra, **fault_stamp()})
    for key, n in sorted(counts.items()):
        print(f'{key}: {n}')
    print('\n'.join(fault_report()))
    print(f'built in {time.time() - started:.1f}s')


if __name__ == '__main__':
    main()
