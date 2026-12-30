"""Ship changed scripts to the game without a rebuild: compiled into a hotfix MO2 mod, which wins over the built
mods' archives and files once it sits last in MO2's order. The game and its DLC share one, each converted mod has its
own beside it, on in the profiles the mod is on in.

    py -3.14 -m tools.release.fo4_hotfix [--plugin <mod folder>/X.esm] [--mods DIR] [--dry-run]

Converts the plugin's FNV scripts as its build does (its stamp names the folders), compares each with the copy its
last build compiled (the script stage), and compiles those that differ, and helper scripts that build never had,
into the hotfix mod, replacing that plugin's earlier hotfix. A script another mod has its own version of goes with
that version, in that mod's hotfix mod; one a DLC has its own version of does not ship. The next build that started
later clears them once it is in MO2 (script_hotfix.clear_built). It ends with the hotfix mods to turn on or move in
each MO2 profile. Only scripts: a fix that also needs records waits for a build, and a script that
gains a property a record would fill is refused (exit 2) for one.

See: docs/fork/fo4_hotfix.md#how-it-works
"""

import argparse
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from core.heavy_lock import hold_heavy_lock
from fo4_import.base.install import file_masters
from fo4_import.base.papyrus import header_dirs
from fo4_import.pipeline import replay_manifest
from fo4_import.pipeline.build_plan import stamp_options
from fo4_import.pipeline.build_steps import convert_scripts, stamp_path
from fo4_import.pipeline.script_hotfix import hotfix_mod, replace_hotfix
from fo4_import.pipeline.script_versions import CONVERTED, hidden, installed, outranked
from core.build_resources import profile_cores
from fo4_import.spike.script import converted_prefix, stage_dir
from fo4_import.spike.script_links import relink
from tools.release.fo4_deploy import MOD, ROOT, game_running
from tools.release.hotfix_profiles import profile_faults
from tools.script.compile_papyrus import compile_fallout4

#: The default plugin: New Vegas, as built in its MO2 mod.
BASE = MOD / 'FalloutNV.esm'
#: Where the scratch folder goes: on the project's drive, so a master's scripts are linked, not copied.
SCRATCH = ROOT / 'temp'
#: The build options a hotfix reads from the stamp's command.
OPTIONS = ('--export', '--data', '--scripts', '--plugin-dirs')
#: Value types whose property a record fills only when it is Const (else a converted script's variable).
VALUE_TYPES = frozenset({'int', 'float', 'bool', 'string', 'var'})
#: `<type> Property <name>`, then whether an `=` default follows on the line.
PROPERTY = re.compile(r'^\s*([\w:\[\]]+)\s+Property\s+(\w+)([^\n;]*)', re.IGNORECASE | re.MULTILINE)

#: The plain types plain_refs gives a link whose type named a converted script.
PLAIN = frozenset({'actor', 'objectreference'})


def build_options(plugin: Path) -> dict:
    """{option: [values]} of OPTIONS in `plugin`'s build stamp command."""
    return {flag: values for flag, values in stamp_options(plugin).items() if flag in OPTIONS}


def master_script_dirs(plugin: Path, options: dict) -> list:
    """The converted-script folders of `plugin`'s masters built in its --plugin-dirs (each from its stamp), the
    last loaded first: its copy of a script is the one the game runs."""
    dirs = []
    for name in reversed(file_masters(plugin)):
        built = [ROOT / folder / name for folder in options.get('--plugin-dirs', [])]
        dirs += [ROOT / d for p in built if stamp_path(p).is_file() for d in build_options(p).get('--scripts', [])][:1]
    return dirs


def changed_sources(scripts_dir: Path, stage: Path, prefix: str) -> list:
    """The .psc files of `scripts_dir` differing from their copy in `stage` (the last build's compile), and the
    helpers `stage` lacks; a converted script (`prefix`) the build never compiled is attached to nothing, so not."""
    out = []
    for path in sorted(scripts_dir.glob('*.psc')):
        staged = stage / path.name
        if staged.is_file():
            if staged.read_bytes() != path.read_bytes():
                out.append(path)
        elif not path.stem.upper().startswith(prefix):
            out.append(path)
    return out


def filled_properties(text: str) -> dict:
    """{name: type} (lower) of the object and Const properties with no default.
    See: docs/fork/fo4_hotfix.md#needs-a-build
    """
    return {name.lower(): kind.lower() for kind, name, rest in PROPERTY.findall(text)
            if (kind.lower().rstrip('[]') not in VALUE_TYPES or 'const' in rest.lower().split()) and '=' not in rest}


def same_fill(old: str, new: str) -> bool:
    """Whether a form filled for type `old` fits `new`: a script type made plain does."""
    return old == new or bool(CONVERTED.fullmatch(old) and new in PLAIN)


def needs_build(sources: list, stage: Path) -> list:
    """Why changed `sources` need a build instead: each property a record could fill, added or retyped against
    the staged copy (the built plugin fills none of them, so the script would see None), unless same_fill."""
    reasons = []
    for path in sources:
        staged = stage / path.name
        if not staged.is_file():
            continue
        old = filled_properties(staged.read_text(encoding='utf-8', errors='replace'))
        new = filled_properties(path.read_text(encoding='utf-8', errors='replace'))
        reasons += [f'{path.stem}: property {name} ({kind}) {"retyped" if name in old else "added"}'
                    for name, kind in sorted(new.items()) if not same_fill(old.get(name, ''), kind)]
    return reasons


def compile_changed(sources: list, imports: str) -> tuple:
    """({script: compiled .pex}, {script: errors}, the scratch folder) of `sources` compiled against `imports`;
    the caller copies the .pex, then removes the folder.
    See: docs/fork/fo4_hotfix.md#scratch-folder
    """
    SCRATCH.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='fo4_hotfix_', dir=SCRATCH))
    src, out = work / 'src', work / 'out'
    src.mkdir()
    out.mkdir()
    for path in sources:
        shutil.copyfile(path, src / path.name)
    compiled, own, names = compile_fallout4(SimpleNamespace(src=str(src), out=str(out), full=True, workers=profile_cores(),
                                                            headers=f'{src};{imports}'))
    pex = {n: out / f'{n}.pex' for n in names if n.lower() in compiled and (out / f'{n}.pex').is_file()}
    failed = {n: own.get(n, ['no error of its own (a script it uses failed)']) for n in names if n not in pex}
    return pex, failed, work


def parse(argv) -> argparse.Namespace:
    """The command line."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--plugin', type=Path, default=BASE, help='the built plugin (default New Vegas in its mod)')
    parser.add_argument('--mods', type=Path, default=MOD.parent, help="the folder of MO2 mods (default MO2's)")
    parser.add_argument('--dry-run', action='store_true', help='convert and list the changed scripts; ship nothing')
    return parser.parse_args(argv)


def ship(args: argparse.Namespace, sources: list, imports: str, lost: dict) -> int:
    """Compile `sources` and install all but the `lost` ones; 1 when one fails to compile."""
    pex, failed, work = compile_changed(sources, imports)
    for name, errors in sorted(failed.items()):
        print(f'  {name} does not compile: {"; ".join(errors)}')
    files = [path for name, path in pex.items() if name not in lost]
    mod = replace_hotfix(args.mods, args.plugin, files, args.started)
    shutil.rmtree(work, ignore_errors=True)
    print(f'{len(files)} scripts in {mod} for {args.plugin.name} ({len(failed)} failed)')
    return 1 if failed else 0


def report_versions(args: argparse.Namespace, names: list, lost: dict) -> None:
    """Print which of changed scripts `names` other plugins have versions of, and what becomes of those.
    See: docs/fork/fo4_hotfix.md#own-versions
    """
    for dlc in sorted(set(lost.values())):
        mine = sorted(name for name in lost if lost[name] == dlc)
        print(f'{len(mine)} not shipped, as {dlc} has its own version, which runs: {", ".join(mine)}')
    shipped = {args.plugin: [name for name in names if name not in lost]}
    for mod, own in hidden(shipped, installed(args.mods)).items():
        print(f'{len(own)} that {mod.name} has its own version of, which goes into '
              f'{hotfix_mod(args.mods, mod).name} (run a hotfix of it to update it too): {", ".join(sorted(own))}')


def main(argv=None) -> int:
    """Convert, compare, compile and install the plugin's changed scripts; 1 when one fails to compile."""
    args = parse(argv)
    if not args.plugin.is_file():
        sys.exit(f'no plugin {args.plugin}; name the built one with --plugin')
    if not stamp_path(args.plugin).is_file():
        sys.exit(f'{args.plugin} has no build stamp; build it once first')
    if not args.dry_run and game_running():
        sys.exit('Fallout 4 is running; close it first')
    hold_heavy_lock('tools.release.fo4_hotfix ' + str(args.plugin))
    args.started, options = time.time(), build_options(args.plugin)
    scripts_dir, stage = ROOT / options['--scripts'][0], stage_dir(ROOT / options['--data'][0])
    convert_scripts(ROOT / options['--export'][0], scripts_dir)
    relink(scripts_dir, ((replay_manifest.read(args.plugin) or {}).get('scripts') or {}).get('links', {}))
    sources = changed_sources(scripts_dir, stage, converted_prefix(scripts_dir))
    print(f'{len(sources)} scripts differ from the last build of {args.plugin.name}:')
    print(''.join(f'  {p.stem}\n' for p in sources), end='')
    lost = outranked(args.mods, args.plugin, [p.stem for p in sources])
    report_versions(args, [p.stem for p in sources], lost)
    blockers = needs_build([p for p in sources if p.stem not in lost], stage)
    if blockers:
        print('needs a full build, not a hotfix:\n' + ''.join(f'  {why}\n' for why in blockers), end='')
        return 2
    if args.dry_run or not sources:
        return 0
    imports = ';'.join([header_dirs(), str(stage), *map(str, master_script_dirs(args.plugin, options))])
    code = ship(args, sources, imports, lost)
    print(''.join(f'{line}\n' for line in profile_faults(args.mods)), end='')
    return code


if __name__ == '__main__':
    sys.exit(main())
