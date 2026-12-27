"""Remake the worn outfits of built F3NV mods, as loose files in an MO2 mod that overrides their BA2s, without
rebuilding a plugin: every third-person outfit with the current outfit code (one test mod), or with --cbbe the
women's outfits, in both views, and race skins fitted to CBBE (one mod per source game, as both games ship outfits
of the same names).

    py -3.14 -m tools.nif.outfit_test_mod D:/Modlists/fo3fnv-in-fo4 --profiles FNV FO3 [--only wastelandclothing]
    py -3.14 -m tools.nif.outfit_test_mod D:/Modlists/fo3fnv-in-fo4 --cbbe [--game fnv] [--only lingerie]

Close MO2 first: it rewrites a profile's modlist.txt on exit. Untick (or delete) the mod once the real build
has the change.
See: docs/fork/fo4_pipeline.md#outfit-test-mod
See: docs/fork/fo4_bodies_cbbe.md#cbbe-patch
"""
import argparse
import collections
import shutil
import tempfile
import types
from pathlib import Path

from core.heavy_lock import hold_heavy_lock
from core.process_job import create_pool_job
from core.subprocess_flags import configure_multiprocessing
from fo4_import.app.files import loose_file
from fo4_import.base.ba2 import Archives
from fo4_import.base.build_files import BOOKS
from fo4_import.base.install import fallout4_esm
from fo4_import.nif import outfit
from fo4_import.pipeline.build_steps import STAMP_SUFFIX, stamp_flag
from fo4_import.pipeline.export_index import export_file, export_masters, export_records, source_game
from fo4_import.pipeline.player_body import REFERENCE, BodyFiles
from fo4_import.pipeline.work_pool import fill
from fo4_import.spike import replacements
from fo4_import.spike.item_meshes import OUTFIT, SEXES, WHOLE, ItemMeshes, runner
from fo4_import.spike.npcs import bodies
from fo4_import.spike.race_skins import FOLDER, KINDS, RaceSkins, copy_path, race_textures
from tools.nif.outfit_pose_check import FIRST_PERSON, OUTFITS, worn_outfits

#: The test mod's MO2 name.
TEST_MOD = 'F3NV - Outfit Test'
#: Per source game, the MO2 mod --cbbe writes.
CBBE_MODS = {'fnv': 'F3NV - CBBE Outfits', 'fo3': 'F3NV - Fallout 3 CBBE Outfits'}


def export_of(mod_dir: Path) -> 'Path | None':
    """The export a built mod was made from (its build stamp); None without one."""
    stamps = sorted((mod_dir / BOOKS).glob(f'*{STAMP_SUFFIX}'))
    named = [stamp_flag(mod_dir / stamp.name.removesuffix(STAMP_SUFFIX), '--export') for stamp in stamps]
    return next((Path(values[0]) for values in named if values), None)


def built_mods(mods: Path) -> list:
    """[(mod folder, its export)] of the built mods in `mods`, masters first."""
    found = [(d, export_of(d)) for d in sorted(mods.glob('F3NV - *')) if list(d.glob('* - Main.ba2'))]
    return sorted(((d, e) for d, e in found if e), key=lambda made: len(export_masters(str(made[1]))))


def outfit_models(mod_dir: Path, export: Path, sex: str, only: str) -> dict:
    """{worn mesh path: FNV model} of `sex`'s worn outfits in built mod `mod_dir` (names containing `only`); one
    whose model the export lacks is printed and left out."""
    out = {}
    for name in worn_outfits(Archives(mod_dir, '* - Main.ba2'), sex):
        model = name[len(OUTFITS):-len('.nif')].removesuffix('_female').removesuffix(WHOLE) + '.nif'
        if only not in name.lower():
            continue
        if export_file(export, 'meshes', model.replace('\\', '/').lower()).is_file():
            out[name] = model
        else:
            print(f'  left out, not in the export: {name}', flush=True)
    return out


def _own_hands(name: str) -> bool:
    """Whether worn mesh `name` is an outfit's with its own hands."""
    return name[:-len('.nif')].removesuffix('_female').endswith(WHOLE)


def remake(mod_dir: Path, export: Path, out: Path, only: str) -> int:
    """Write each worn outfit of built mod `mod_dir`, made now with the current code, under `out`; how many."""
    meshes, count = ItemMeshes(export), 0
    for sex in SEXES:
        for name, model in outfit_models(mod_dir, export, sex, only).items():
            write(out / name, outfit.worn(meshes.static(model).nif, meshes.path(model), meshes.body_fit(sex),
                                          own_hands=_own_hands(name)))
            count += 1
            print(f'  {sex:6} {name}', flush=True)
    return count


def cbbe_patch(mod_dir: Path, export: Path, out: Path, only: str, files: BodyFiles) -> int:
    """Write built mod `mod_dir`'s women's worn outfits, both views, and race skins on the body in `files` under
    `out`, as a build with that body makes them (its caches, a worker pool); how many files."""
    meshes = ItemMeshes(export, files)
    models = outfit_models(mod_dir, export, 'female', only)
    fill([(OUTFIT, model, 'female', _own_hands(name)) for name, model in models.items()], meshes.prepare, (runner, (export, files)), 'outfit')
    for name, model in models.items():
        for first, path in ((False, name), (True, name[:-len('.nif')] + FIRST_PERSON)):
            write(out / path, meshes.worn_body(meshes.static(model).nif, meshes.path(model), 'female', first,
                                               _own_hands(name)))
    skins = 0 if only else race_skins(mod_dir, export, out, meshes)
    print(f'  {len(models)} outfits (two views each), {skins} race skin textures', flush=True)
    return 2 * len(models) + skins


def race_skins(mod_dir: Path, export: Path, out: Path, meshes: ItemMeshes) -> int:
    """Write the women's race skin textures (spike.race_skins) built mod `mod_dir` ships, on `meshes`' body, under
    `out`; how many."""
    prefix = f'textures\\{FOLDER}'.lower()
    shipped = {n[len('textures\\'):] for n in Archives(mod_dir, '* - Textures.ba2').names(prefix)}
    made = 0
    with tempfile.TemporaryDirectory() as scratch:
        for race, kind, skins in womens_looks(export, meshes, shipped, Path(scratch)):
            skins.skin(race, kind)
        for name in sorted(shipped):
            drawn = loose_file([Path(scratch)], f'textures\\{name}')
            if drawn:
                write(out / 'textures' / name, drawn.read_bytes())
                made += 1
    return made


def womens_looks(export: Path, meshes: ItemMeshes, shipped: set, scratch: Path) -> list:
    """[(race, body kind, RaceSkins drawing it into `scratch`)] of `export`'s races whose women wear a look texture
    in `shipped`, read without their men's textures; its records go nowhere."""
    races = [{k: v for k, v in race.items() if not k.startswith('MalePart')} for race in export_records(export, 'RACE')]
    looks = [(int(race['FormID'], 16), kind) for race in races for kind, of in KINDS.items()
             if shipped & {copy_path(t, '_d.dds').lower() for t in race_textures(race, of.stock) if t}]
    if not looks:
        return []
    writer = types.SimpleNamespace(derive_formid=lambda *_, **__: 0, add_record=lambda *_: None)
    builder = types.SimpleNamespace(fo4=fallout4_esm(), counts=collections.Counter(), data_dir=scratch, writer=writer,
                                    equipment=types.SimpleNamespace(meshes=meshes))
    skins = RaceSkins(builder, export, races, bodies(builder.fo4, replacements.load().rules.body))
    return [(race, kind, skins) for race, kind in looks]


def write(target: Path, data: bytes) -> None:
    """Write `data` at `target`, its folder made."""
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def enable(profile: Path) -> None:
    """Tick TEST_MOD in MO2 profile `profile`'s modlist.txt, at the top (highest priority)."""
    modlist = profile / 'modlist.txt'
    lines = [line for line in modlist.read_text(encoding='utf-8').splitlines() if line[1:] != TEST_MOD]
    head = 1 if lines and lines[0].startswith('#') else 0
    modlist.write_text('\n'.join(lines[:head] + [f'+{TEST_MOD}'] + lines[head:]) + '\n', encoding='utf-8')


def emptied(out: Path) -> Path:
    """Mod folder `out` without the files an earlier run wrote."""
    for folder in ('meshes', 'textures'):
        shutil.rmtree(out / folder, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    return out


def patch(mods: Path, games: list, only: str) -> None:
    """--cbbe: each of `games`' CBBE_MODS mod made anew from the built mods in `mods`, after any heavy job."""
    reference = loose_file(sorted(mods.iterdir()), REFERENCE)
    if reference is None:
        raise SystemExit(f'no mod in {mods} holds CBBE ({REFERENCE})')
    hold_heavy_lock('CBBE outfits')
    configure_multiprocessing()
    create_pool_job()
    built = [(d, e, source_game(e)) for d, e in built_mods(mods)]
    for game in games:
        ours = [(d, e) for d, e, of in built if of == game]
        if not ours:
            continue
        out, total = emptied(mods / CBBE_MODS[game]), 0
        for mod_dir, export in ours:
            print(mod_dir.name, flush=True)
            total += cbbe_patch(mod_dir, export, out, only, BodyFiles(reference))
        print(f'{total} files written to {out}: enable it below every other F3NV mod in that game\'s profile')


def main(argv: list = None) -> int:
    """Remake every built F3NV mod's worn outfits into TEST_MOD, ticked in each --profiles, or --cbbe's patch."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('modlist', type=Path, help='the MO2 instance folder (holds mods/ and profiles/)')
    parser.add_argument('--profiles', nargs='*', default=[], help='MO2 profiles to tick the test mod in')
    parser.add_argument('--only', default='', help='remake only outfits whose mesh path contains this')
    parser.add_argument('--cbbe', action='store_true', help="fit the women's outfits to the CBBE found in mods/")
    parser.add_argument('--game', choices=sorted(CBBE_MODS), help='with --cbbe: only this source game')
    args = parser.parse_args(argv)
    mods, only = args.modlist / 'mods', args.only.lower()
    if args.cbbe:
        patch(mods, [args.game] if args.game else list(CBBE_MODS), only)
        return 0
    out, total = emptied(mods / TEST_MOD), 0
    for mod_dir, export in built_mods(mods):
        print(mod_dir.name, flush=True)
        total += remake(mod_dir, export, out, only)
    for name in args.profiles:
        enable(args.modlist / 'profiles' / name)
    print(f'{total} worn outfits written to {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
