"""The Convert screen's stages as the command lines they run, from the app's settings. No Qt here.

Each stage is an existing command (docs/fork/fo4_pipeline.md): a mod folder's import and the export with its
archives (fo3fnv_export), the helper plugin, the build (fo4_import.pipeline.run, converting the scripts first), the
reference check and, optional, FO4Edit's full check. They convert the chosen target (fo4_import.app.addons): the
game, or a DLC or imported mod into its own output folder with its masters' outputs as plugin folders and its
scope from its export, computed when the build starts. found() says what earlier runs left; a stage that cannot
run here says why.

See: docs/fork/fo4_gui.md#app-shape
"""

import json
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from core.mod_sources import data_dirs
from fo4_import.app import addons, light_plugins
from fo4_import.app import settings as S
from fo4_import.base import release, source as export_source
from asset_convert.sources import source_registry
from fo4_import.classic_look import plugin_name
from script_convert.constants import FALLOUT4_HELPER_PLUGIN
from fo4_import.pipeline import build_plan, eta, eta_inputs, player_body, texture_packs
from fo4_import.pipeline.build_steps import stamp_path
from fo4_import.pipeline.export_record import outdated
from fo4_import.pipeline.lod_bake import LOD_PLUGIN
from fo4_import.spike.facegen import faces_stale, faces_stamp, stale_in
from tools.validate.fo4_install_check import PLUGINS, RUNTIME_DLL

REPO = Path(__file__).resolve().parents[2]
#: Per source game: name, note, master, plugin, start cell, worldspace, test block center, Classic Look made for it.
GAMES = {
    'falloutnv': {'label': 'Fallout: New Vegas', 'note': '', 'master': 'FalloutNV.esm', 'plugin': 'FalloutNV.esm',
                  'cell': 'GSDocMitchellHouse', 'world': 'WastelandNV', 'test_center': (-18, 0), 'classic': True},
    'fallout3': {'label': 'Fallout 3', 'note': 'experimental; keep it in its own Mod Organizer profile',
                 'master': 'Fallout3.esm', 'plugin': 'Fallout3.esm', 'cell': 'Vault101d', 'world': 'Wasteland',
                 'test_center': (-4, -4), 'classic': False},
}
#: Stage keys in run order, with their labels.
ORDER = (('import', 'Import the mod folder'), ('export', 'Export the plugin and its archives'),
         ('helpers', 'Helper plugin'), ('build', 'Build the plugin and assets (whole build)'),
         ('update', 'Rebuild what changed (code-only changes replayed; the mods built on it follow)'),
         ('faces', 'Faces (our own FaceGen)'),
         ('lod', 'Distant LOD (terrain and objects for the built load order)'),
         ('runtime', 'Install the F4SE plugin (F3NV.dll)'),
         ('packs', 'Texture packs (those chosen on the Texture packs screen)'),
         ('classic', 'Classic Look plugin (flat FNV lights and tone)'),
         ('check', 'Check references (fast)'), ('fo4edit', "FO4Edit's full check (slow; may wait for a click)"))
#: Stages left unticked unless the user ticks them: the Classic Look is a choice; FO4Edit waits.
OPTIONAL = frozenset({'classic', 'fo4edit'})
#: Stages that build, the first of them preceded by BENCHMARK when this machine has none (plan).
BUILDS = frozenset({'build', 'update'})
#: The key and label of the machine benchmark plan() runs once.
BENCHMARK = ('benchmark', 'Measure this machine for the time estimate (once, about a minute)')
#: Stages that need a Windows-only tool.
WINDOWS_TOOLS = {'fo4edit': 'FO4Edit'}


@dataclass(frozen=True)
class Scope:
    """What the build covers: `kind` test (the documented 3x3 block), region (grid corners) or world (whole)."""
    kind: str = 'test'
    region: tuple = (0, 0, 0, 0)
    workers: int = 0


#: Stages only the game itself runs: the helper plugin, the Classic Look and the F4SE plugin go with the game's.
GAME_ONLY = frozenset({'helpers', 'classic', 'runtime'})


def target(settings: dict, source: str) -> addons.Target:
    """What `source`'s run converts (fo4_import.app.addons)."""
    return addons.target(settings, source, GAMES[source]['master'])


def export_dir(settings: dict, source: str) -> Path:
    """Where the target's export lives (fo3fnv_export's folder; an imported mod's by the registry)."""
    chosen = target(settings, source)
    if chosen.mod and source_registry.get(S.export_root(settings), chosen.plugin):
        return Path(source_registry.record_dir(S.export_root(settings), chosen.plugin))
    return S.export_root(settings) / (Path(chosen.mod).name if chosen.mod else chosen.plugin)


@dataclass(frozen=True)
class Found:
    """What an earlier run (the app's or the command line's) left for a stage; `done`: no need to run it again."""
    text: str
    done: bool = False


def ticked_by_default(stage: str, earlier: 'Found | None') -> bool:
    """Not OPTIONAL, and not done by an earlier run (`earlier`)."""
    return stage not in OPTIONAL and not (earlier and earlier.done)


def default_stages(settings: dict, source: str) -> tuple:
    """The stages ticked for the target before any change."""
    return tuple(key for key, _label in ORDER if ticked_by_default(key, found(settings, source, key)))


def found(settings: dict, source: str, stage: str) -> 'Found | None':
    """What `stage` already has: the export, the helper plugin or the built plugin in the output; None when nothing
    (the checks leave nothing)."""
    chosen, header = target(settings, source), export_dir(settings, source) / '_HEADER.txt'
    exported = header.stat().st_mtime if header.is_file() else 0
    if stage == 'import':
        return Found('imported', True) if chosen.mod and source_registry.get(S.export_root(settings), chosen.plugin) else None
    if stage == 'export':
        old = outdated(header.parent)
        return Found(f'export from {_when(exported)}{f", out of date: {old} changed" if old else ""}',
                     not old) if exported else None
    if stage in ('build', 'faces'):
        return _built(plugin_path(settings, source), stage, full_build(settings, source))
    if stage == 'lod':
        return _lod_found(lod_dir(settings, source) / LOD_PLUGIN)
    made = {'packs': packs_plugin(settings, source),
            'helpers': S.output_dir(settings, source) / FALLOUT4_HELPER_PLUGIN,
            'classic': S.output_dir(settings, source) / plugin_name(GAMES[source]['plugin']),
            'runtime': chosen.output / PLUGINS / RUNTIME_DLL}.get(stage)
    return Found(f'{made.name} built {_when(made.stat().st_mtime)}') if made and made.is_file() else None


def _lod_found(plugin: Path) -> 'Found | None':
    """found() of the lod stage: last build time plus, from its build stamp, the quality preset and terrain shadow maps."""
    if not plugin.is_file():
        return None
    try:
        stamp = json.loads(stamp_path(plugin).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        stamp = {}
    made = [stamp.get('quality', ''), 'terrain shadow maps' if stamp.get('terrain shadows') else '']
    tag = f' ({", ".join(filter(None, made))})' if any(made) else ''
    return Found(f'{plugin.name}{tag} built {_when(plugin.stat().st_mtime)}')


def lod_status(settings: dict, source: str) -> str:
    """Short status line for the Convert screen's Distant LOD group."""
    folder = lod_dir(settings, source)
    earlier = _lod_found(folder / LOD_PLUGIN)
    if earlier:
        return f'{folder.name}: {earlier.text}'
    return f'Not baked yet (writes {folder.name} after Convert or via Bake LOD)'


def packs_plugin(settings: dict, source: str) -> Path:
    """The plugin of `source`'s converted texture packs, in its own mod folder."""
    name = S.mod_folder_name(source, 'Texture Packs')
    return S.output_dir(settings, source).parent / name / f'{name}.esl'


def packs_problem(settings: dict, source: str) -> str:
    """Why `source`'s texture packs cannot be converted: none chosen, or one that is no pack; '' when they can."""
    packs = S.texture_packs(settings, source)
    bad = [(pack, why) for pack in packs if (why := texture_packs.problem(pack))]
    if bad:
        return f'texture pack {bad[0][0]}: {bad[0][1]}'
    return '' if packs else f"no texture pack is chosen for {GAMES[source]['label']} (Texture packs screen)"


def packs_status(settings: dict, source: str) -> str:
    """The Texture packs screen's line on `source`: what was made of its packs, or why nothing can be."""
    earlier, why = found(settings, source, 'packs'), packs_problem(settings, source)
    left = '; turn the mod off to stop using it' if earlier and not S.texture_packs(settings, source) else ''
    said = f'{earlier.text}{left}' if earlier else 'nothing converted yet'
    return f"{GAMES[source]['label']}: {said}{f' ({why})' if why else ''}"


def packs_command(settings: dict, source: str) -> list:
    """The argv converting `source`'s texture packs for its built game and DLC; when the last run had the same packs
    and plugins, build_plan's, which converts again only what a changed pack or game asks for.
    See: docs/fork/fo4_gui.md#texture-packs
    """
    plugin, built = packs_plugin(settings, source), {}
    for path in (game_plugin(settings, source), *built_plugins(settings, source)):
        built.setdefault(path.name.lower(), path)
    game = export_source.GAME_PLUGINS['fo3' if source == 'fallout3' else 'fnv']
    argv = ['--out', str(plugin.parent), '--name', plugin.stem,
            '--built', *(str(built[name.lower()]) for name in game if name.lower() in built),
            '--mods', *map(str, S.texture_packs(settings, source)), '--export-root', str(S.export_root(settings))]
    resources, module = ['--resources', settings['resources']], build_plan.OVERLAY
    if build_plan.record(plugin) is not None and _without(build_plan.build_argv(plugin, []), '--resources') == argv:
        module, argv = 'fo4_import.pipeline.build_plan', ['--run', '--only', str(plugin)]
    return [sys.executable, '-m', module, *argv, *resources]


def _without(argv: list, flag: str) -> list:
    """`argv` without `flag` and its one value."""
    at = argv.index(flag) if flag in argv else len(argv)
    return argv[:at] + argv[at + 2:]


def game_plugin(settings: dict, source: str) -> Path:
    """The game's own plugin in `source`'s output."""
    return S.output_dir(settings, source) / GAMES[source]['plugin']


def _built(plugin: Path, stage: str, full: str) -> 'Found | None':
    """found() of the build or faces stage of `plugin`: done once a finished build (or faces run) is recorded, as
    Rebuild what changed then rebuilds it, and runs its faces again, when needed; never while `full` says why it
    converts in full (full_build). Faces from an earlier build of it are not done.
    See: docs/fork/fo4_gui.md#rebuild
    """
    if stage == 'faces':
        stamp = faces_stamp(plugin)
        finished = stamp is not None and stamp.get('status') == 'finished'
        stale = finished and faces_stale(plugin)
        return Found(f'faces made {stamp["ended"]}{", on an earlier build" if stale else ""}',
                     not full and not stale) if finished else None
    if not plugin.is_file():
        return None
    built = f'{plugin.name} built {_when(plugin.stat().st_mtime)}'
    return Found(f'{built}, {full}: convert it in full' if full else built,
                 not full and build_plan.record(plugin) is not None)


def _when(stamp: float) -> str:
    """A file time as local 'YYYY-MM-DD HH:MM'."""
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(stamp))


def full_build(settings: dict, source: str) -> str:
    """Why the target must convert in full, not rebuild; '' if not (or not built)."""
    plugin = plugin_path(settings, source)
    stuck = build_plan.unrepeatable(plugin, build_roots(settings, source)) if build_plan.record(plugin) else ''
    return stuck or other_copy(settings, source)


def build_roots(settings: dict, source: str) -> dict:
    """The export and script folders of a rebuild (build_plan.rooted)."""
    return {'--export': str(S.export_root(settings)), '--scripts': str(S.scripts_dir(settings, source).parent)}


def lod_dir(settings: dict, source: str) -> Path:
    """Output folder for `source`'s standalone LOD mod, beside the game's output."""
    return S.output_dir(settings, source).parent / S.mod_folder_name(source, 'LOD')


def plugin_path(settings: dict, source: str) -> Path:
    """The plugin the build writes, in the target's output folder."""
    chosen = target(settings, source)
    return chosen.output / (GAMES[source]['plugin'] if chosen.game else chosen.plugin)


def masters(settings: dict, source: str) -> list:
    """(name, built plugin path) of each of the target's masters, in its master order; [] for the game."""
    chosen, master = target(settings, source), GAMES[source]['master']
    plugin = None if chosen.game else addons.source_file(settings, source, chosen, S.export_root(settings))
    return [(name, addons.output(settings, source, name, master)
             / (GAMES[source]['plugin'] if name.lower() == master.lower() else name))
            for name in (addons.plugin_masters(plugin) if plugin else [])]


def master_dirs(settings: dict, source: str) -> list:
    """The output folders of the target's masters, in its master order."""
    return [path.parent for _, path in masters(settings, source)]


def other_copy(settings: dict, source: str) -> str:
    """'built against <plugin>' when the target's last build read a master that is not that master's built plugin
    now (another copy of the game, in a folder the app no longer uses); else ''.
    See: docs/fork/fo4_gui.md#rebuild
    """
    now = {path.name.lower(): path.resolve() for _, path in masters(settings, source)}
    old = [m for m in build_plan.masters_of(plugin_path(settings, source))
           if now.get(m.name.lower(), m.resolve()) != m.resolve()]
    return f'built against {old[0]}' if old else ''


def built_plugins(settings: dict, source: str) -> list:
    """Every plugin of `source` with a finished build recorded (build_plan.record): the game's, each add-on's, then
    any other in a folder beside the game's output (built there from the command line)."""
    master = GAMES[source]['master']
    paths = [game_plugin(settings, source)]
    paths += [addons.output(settings, source, e['plugin'], master) / e['plugin'] for e in addons.entries(settings, source)]
    found = [p for p in paths if build_plan.record(p) is not None] + build_plan.beside(paths[:1])
    return list({p.resolve(): p for p in found}.values())


def rebuilt(settings: dict, source: str) -> list:
    """What Rebuild what changed hands build_plan --run: the target's built plugin, the built plugins it reads as
    masters, and the built add-ons reading it, directly or through another.
    See: docs/fork/fo4_gui.md#rebuild
    """
    built, own = built_plugins(settings, source), plugin_path(settings, source).resolve()
    return [p for p in built if (p.resolve() in build_plan.dependents(own, built)
                                 or own in build_plan.dependents(p, built)) and not build_plan.packs_gone(p)]


def missing_master(settings: dict, source: str) -> str:
    """The first master lacking its built plugin or its export here; '' when none."""
    root = S.export_root(settings)
    return next((name for name, path in masters(settings, source)
                 if not path.is_file() or not Path(build_plan.in_root(root, name)).is_dir()), '')


def update_problem(settings: dict, source: str) -> str:
    """Why the target's last build cannot be rebuilt where it changed; '' when it can."""
    if build_plan.record(plugin_path(settings, source)) is None:
        return 'no finished build of it yet: build it once first'
    full = full_build(settings, source)
    return f'{full}: convert it in full' if full else ''


def master_problem(settings: dict, source: str, stage: str) -> str:
    """What an add-on's `stage` (build or update) waits for in its masters: one not converted, or, for a build,
    faces from an earlier build; '' when nothing.
    See: docs/fork/fo4_plugin_layout.md#masters-faces
    """
    missing = missing_master(settings, source)
    if missing:
        return f'convert its master {missing} first, with this work folder'
    stale = stale_in(master_dirs(settings, source)) if stage == 'build' else []
    return (f'the faces of its master {stale[0][0].name} are out of date: convert {stale[0][0].name} first '
            '(Rebuild what changed runs them)') if stale else ''


def body_state(settings: dict, source: str) -> tuple:
    """(CBBE's reference body among the mods or None, why `source`'s women's outfits do not fit the game's body: CBBE
    chosen but not found, player_body.warning(), mods that cannot be read; '')."""
    try:
        found = player_body.installed(settings)
        lost = player_body.answer(settings, source) == player_body.MISSING
        return found, ("the women's body is set to CBBE (Setup screen), but none of your mods holds it" if lost
                       else player_body.warning(settings, source))
    except OSError as e:
        return None, f'your mods cannot be read: {e}'


def body_problem(settings: dict, source: str) -> str:
    """Why no build of `source` can start: CBBE is chosen but not found, or ''."""
    found, why = body_state(settings, source)
    return why if S.female_body(settings, source) != 'vanilla' and found is None else ''


def build_problem(settings: dict, source: str, stage: str) -> str:
    """Why `stage` (BUILDS) cannot run: body_problem(), master_problem() of an add-on, update_problem()."""
    lost = body_problem(settings, source)
    if lost:
        return lost
    waits = '' if target(settings, source).game else master_problem(settings, source, stage)
    return waits or (update_problem(settings, source) if stage == 'update' else '')


def unavailable(settings: dict, source: str, stage: str, platform: str = sys.platform) -> str:
    """Why `stage` cannot run for `source` here, or '' when it can."""
    chosen = target(settings, source)
    if stage == 'classic' and not GAMES[source]['classic']:
        return f"made for {GAMES['falloutnv']['label']} only so far"
    if stage == 'import' and not chosen.mod:
        return 'only a mod folder is imported'
    if stage in GAME_ONLY and not chosen.game:
        return 'made with the game itself'
    if stage == 'packs' and packs_problem(settings, source):
        return packs_problem(settings, source)
    if stage in WINDOWS_TOOLS and platform != 'win32':
        return f'needs {WINDOWS_TOOLS[stage]}, which runs only on Windows'
    if stage == 'export' and not chosen.mod and not _has_data(settings, source):
        return f"{GAMES[source]['master']}'s game folder is not set, or has no Data folder"
    if stage in BUILDS and build_problem(settings, source, stage):
        return build_problem(settings, source, stage)
    if stage in ('helpers', 'build', 'update', 'lod', 'packs', 'check', 'fo4edit') and not _has_data(settings, 'fallout4'):
        return "Fallout 4's game folder is not set, or has no Data folder"
    return ''


def game_problem(settings: dict, source: str) -> str:
    """Why game `source` cannot be picked ('' when its Data holds its master)."""
    folder = S.game_dir(settings, source)
    return '' if folder and (folder / 'Data' / GAMES[source]['master']).is_file() else 'folder not set (Setup screen)'


def row_state(settings: dict, source: str, plugin: str) -> str:
    """The note beside `plugin` ('' the game) in the target list: when it was built and by which release, else
    what it waits on."""
    master, game = GAMES[source]['master'], game_plugin(settings, source)
    path = addons.output(settings, source, plugin, master) / plugin if plugin else game
    if build_plan.record(path) is not None:
        return f'built {_when(path.stat().st_mtime)}{release.made_with(build_plan.built_release(path))}'
    return f'convert {master} first' if plugin and build_plan.record(game) is None else 'not built yet'


def next_step(settings: dict, source: str) -> str:
    """What the user does next for the target, and any body mismatch (body_state).
    See: docs/fork/fo4_gui.md#convert-screen
    """
    said, warned = _next_step(settings, source), body_state(settings, source)[1]
    return f'{said}\nWarning: {warned}' if warned else said


def _next_step(settings: dict, source: str) -> str:
    """What the user does next for the chosen target, in one sentence or two."""
    chosen, master = target(settings, source), GAMES[source]['master']
    name, missing = (master, '') if chosen.game else (chosen.plugin, missing_master(settings, source))
    if not _has_data(settings, 'fallout4'):
        return 'Set your Fallout 4 folder on the Setup screen first.'
    if chosen.game and game_problem(settings, source):
        return f"Set your {GAMES[source]['label']} folder on the Setup screen first."
    if missing:
        return f'Convert {missing} first: pick it in the list above.'
    built = plugin_path(settings, source)
    if build_plan.record(built) is None or full_build(settings, source):
        return f'Click Convert to build {name}; the line under the button says about how long it takes.'
    return (f'{name} is built. Click Convert to rebuild only what changed since, or open Finished to set it up in '
            'Mod Organizer and play.')


def _has_data(settings: dict, game: str) -> bool:
    """Whether `game`'s folder is known and holds a Data folder."""
    folder = S.game_dir(settings, game)
    return bool(folder) and (folder / 'Data').is_dir()


def command(settings: dict, source: str, stage: str, scope: Scope, settings_file: Path) -> list:
    """The argv of `stage` for `source`'s target (`settings_file`: the saved settings, read by the build for mod
    sources); an add-on's build, update, lod and packs return a function giving it when the stage starts."""
    py, chosen, out = sys.executable, target(settings, source), target(settings, source).output
    makers = {
        'import': lambda: [py, '-m', 'fo3fnv_export', '--import-mod', chosen.mod],
        'export': lambda: [py, '-m', 'fo3fnv_export',
                           *(['--records-only'] if chosen.mod else ['--data-dir', str(S.game_dir(settings, source) / 'Data')]),
                           '-f', chosen.plugin],
        'helpers': lambda: [py, '-m', 'fo4_import.helpers_plugin', '--out', str(out / FALLOUT4_HELPER_PLUGIN)],
        'faces': lambda: [py, '-m', 'fo4_import.spike.facegen', '--export', str(export_dir(settings, source)),
                          '--data', str(out), plugin_path(settings, source).name],
        'lod': lambda: (lambda: [py, '-m', 'fo4_import.pipeline.lod_bake', '--out', str(lod_dir(settings, source)),
                                 '--quality', settings.get('lod_quality', S.DEFAULT_LOD_QUALITY),
                                 *([] if settings.get('lod_objects', True) else ['--no-objects']),
                                 *(['--terrain-shadows'] if S.lod_shadows(settings) else []),
                                 '--plugins', *map(str, built_plugins(settings, source) or [plugin_path(settings, source)])]),
        'update': lambda: (lambda: [py, '-m', 'fo4_import.pipeline.build_plan', '--run', '--export-root',
                                    build_roots(settings, source)['--export'], '--scripts-root',
                                    build_roots(settings, source)['--scripts'], '--resources', settings['resources'],
                                    *map(str, rebuilt(settings, source))]),
        'runtime': lambda: [py, '-m', 'fo4_import.app.runtime_dll', '--out', str(out)],
        'packs': lambda: (lambda: packs_command(settings, source)),
        'classic': lambda: [py, '-m', 'fo4_import.classic_look', '--plugin', str(plugin_path(settings, source)),
                            '--out', str(out)],
        'build': lambda: ((lambda: [py, '-m', 'fo4_import.pipeline.run',
                                    *addon_arguments(settings, source, scope, settings_file)])
                          if not chosen.game else
                          [py, '-m', 'fo4_import.pipeline.run', *build_arguments(settings, source, scope, settings_file)]),
    }
    if stage in makers:
        return makers[stage]()
    dirs = [str(d) for d in (*master_dirs(settings, source), *data_dirs(S.mod_sources(settings)))]
    tool = 'tools.validate.fo4_ref_check' if stage == 'check' else 'tools.validate.fo4_check'
    return [py, '-m', tool, str(plugin_path(settings, source)), '--plugin-dirs', str(out), *dirs]


def build_arguments(settings: dict, source: str, scope: Scope, settings_file: Path) -> list:
    """fo4_import.pipeline.run's arguments for `scope`, with the source's profile and replacement file."""
    game, out = GAMES[source], S.output_dir(settings, source)
    args = ['--export', str(export_dir(settings, source)), '--out', str(plugin_path(settings, source)), '--data',
            str(out), '--scripts', str(S.scripts_dir(settings, source)), '--mod-sources', str(settings_file),
            '--world', game['world']]
    if scope.kind == 'test':
        args += ['--around', *map(str, game['test_center']), '--radius', '1']
    elif scope.kind == 'region':
        args += ['--region', *map(str, scope.region)]
    else:
        args += ['reached', '--whole', '--no-test-cell']
    return args + _shared_arguments(settings, source, scope) + [game['cell']]


def addon_arguments(settings: dict, source: str, scope: Scope, settings_file: Path) -> list:
    """fo4_import.pipeline.run's arguments for an add-on target: its own output, scripts beside the game's, its
    masters' outputs as plugin folders, its light opt-in (light_plugins), and its scope from its export
    (addons.build_scope; a region scope's corners on the largest master worldspace it changes)."""
    chosen, out = target(settings, source), plugin_path(settings, source)
    region = scope.region if scope.kind == 'region' else None
    args = ['--export', str(export_dir(settings, source)), '--out', str(out), '--data',
            str(chosen.output), '--scripts', str(S.scripts_dir(settings, source).parent / chosen.plugin),
            '--plugin-dirs', *map(str, master_dirs(settings, source)), '--mod-sources', str(settings_file),
            '--no-test-cell', *light_plugins.arguments(settings, source, chosen.plugin, out)]
    return args + _shared_arguments(settings, source, scope) + addons.build_scope(export_dir(settings, source),
                                                                                  region)


def _shared_arguments(settings: dict, source: str, scope: Scope) -> list:
    """The workers, resource profile, replacement profile and replacement file every build of `source` takes."""
    block, replacements = settings['per_source'][source], S.replacement_file(settings, source)
    args = ['--resources', settings['resources']] + (['--workers', str(scope.workers)] if scope.workers else [])
    args += ['--profile', block['profile']] if block['profile'] else []
    return args + (['--replacements', str(replacements)] if replacements.is_file() else [])


def estimate(settings: dict, source: str) -> str:
    """'Estimated build time: ...' of `source`'s target under the chosen resources, from its last finished build,
    else its export; '' when it has neither yet.
    See: docs/fork/fo4_build_resources.md#eta
    """
    model, stamp = eta.load(), stamp_path(plugin_path(settings, source))
    found = eta.target_features(stamp if eta_inputs.record_build(stamp) else export_dir(settings, source), model)
    if found is None:
        return ''
    source_text = 'from its last build' if found[1] else 'from its export, for a whole build'
    return (f'Estimated build time: {eta.summary(model, found[0], eta.benchmark(), settings["resources"])} '
            f'({source_text}; {eta.NOTE})')


def package(settings: dict, source: str) -> 'Path | None':
    """Zip `source`'s output folder beside it when the user chose zip output; the zip, or None."""
    if settings['per_source'][source]['output']['kind'] != 'zip':
        return None
    folder = target(settings, source).output
    return Path(shutil.make_archive(str(folder), 'zip', root_dir=folder))


def plan(settings: dict, source: str, chosen: list, scope: Scope, settings_file: Path) -> list:
    """[(stage key, label, argv)] of the `chosen` stages that can run, in run order; before the first build on a
    machine with no benchmark (eta.benchmark), the benchmark, so the build's estimate fits this machine. A whole
    build of a plugin whose faces ran before runs them again, chosen or not: the build writes it without them.
    See: docs/fork/fo4_build_resources.md#benchmark
    """
    if 'build' in chosen and faces_stamp(plugin_path(settings, source)):
        chosen = [*chosen, 'faces']
    out = [(key, label, command(settings, source, key, scope, settings_file)) for key, label in ORDER
           if key in chosen and not unavailable(settings, source, key)]
    builds = [i for i, (key, _label, _argv) in enumerate(out) if key in BUILDS]
    if builds and eta.benchmark() is None:
        where = eta.benchmark_path()
        argv = [sys.executable, str(REPO / 'tools' / 'release' / 'machine_benchmark.py'), '--out', str(where),
                '--dir', str(where.parent.parent)]
        out.insert(builds[0], (*BENCHMARK, argv))
    return out
