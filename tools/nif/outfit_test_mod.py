"""Remake the worn outfits of built F3NV mods with the current outfit code, as loose meshes in one MO2 test mod that
overrides their BA2s, so an outfit change is tried in game without rebuilding a plugin.

    py -3.14 -m tools.nif.outfit_test_mod D:/Modlists/fo3fnv-in-fo4 --profiles FNV FO3 [--only wastelandclothing]

Close MO2 first: it rewrites a profile's modlist.txt on exit. Untick (or delete) the test mod once the real build
has the change.
See: docs/fork/fo4_pipeline.md#outfit-test-mod
"""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from fo4_import.base.ba2 import Archives
from fo4_import.nif import outfit
from fo4_import.pipeline.elric_cache import mesh_bytes
from fo4_import.pipeline.export_index import export_file
from fo4_import.spike.statics import write_assets
from tools.nif.outfit_pose_check import worn_outfits

SEXES = ('male', 'female')
#: The folder every converted FNV/FO3 mesh is written under, and the test mod's MO2 name.
PREFIX, TEST_MOD = 'meshes\\fnv\\', 'F3NV - Outfit Test'


def export_of(mod_dir: Path) -> 'Path | None':
    """The export folder a built mod was made from (its build stamp's --export); None when it has no stamp."""
    for stamp in sorted((mod_dir / 'F3NV_Build.mohidden').glob('*.build.json')):
        argv = json.loads(stamp.read_text(encoding='utf-8'))['argv']
        return Path(argv[argv.index('--export') + 1])
    return None


def remake(mod_dir: Path, out: Path, only: str, scratch: Path) -> int:
    """Write each worn outfit of built mod `mod_dir` (names containing `only`) remade under `out`; how many."""
    export, mod = export_of(mod_dir), Archives(mod_dir, '* - Main.ba2')
    count = 0
    for sex in SEXES if export else ():
        names = [n for n in worn_outfits(mod, sex) if only in n.lower()]
        fit = outfit.body_fit(export, sex) if names else None
        for name in names:
            model = name[len(PREFIX):].replace('_female.nif', '.nif')
            fnv_path = export_file(export, 'meshes', model.replace('\\', '/').lower())
            if not fnv_path.is_file():
                continue
            path, _ = write_assets(export, model, scratch, animated=False)
            target = out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(outfit.worn(mesh_bytes(scratch / 'Meshes' / path), fnv_path, fit))
            count += 1
            print(f'  {sex:6} {name}', flush=True)
    return count


def enable(profile: Path) -> None:
    """Tick TEST_MOD in MO2 profile `profile`'s modlist.txt, at the top (highest priority)."""
    modlist = profile / 'modlist.txt'
    lines = [line for line in modlist.read_text(encoding='utf-8').splitlines() if line[1:] != TEST_MOD]
    head = 1 if lines and lines[0].startswith('#') else 0
    modlist.write_text('\n'.join(lines[:head] + [f'+{TEST_MOD}'] + lines[head:]) + '\n', encoding='utf-8')


def main(argv: list = None) -> int:
    """Remake every built F3NV mod's worn outfits into TEST_MOD (cleared first); tick it in each --profiles."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('modlist', type=Path, help='the MO2 instance folder (holds mods/ and profiles/)')
    parser.add_argument('--profiles', nargs='*', default=[], help='MO2 profiles to tick the test mod in')
    parser.add_argument('--only', default='', help='remake only outfits whose mesh path contains this')
    args = parser.parse_args(argv)
    out = args.modlist / 'mods' / TEST_MOD
    shutil.rmtree(out / 'meshes', ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    with tempfile.TemporaryDirectory() as scratch:
        for mod_dir in sorted((args.modlist / 'mods').glob('F3NV - *')):
            if mod_dir.name != TEST_MOD and list(mod_dir.glob('* - Main.ba2')):
                print(mod_dir.name, flush=True)
                total += remake(mod_dir, out, args.only.lower(), Path(scratch))
    for name in args.profiles:
        enable(args.modlist / 'profiles' / name)
    print(f'{total} worn outfits written to {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
