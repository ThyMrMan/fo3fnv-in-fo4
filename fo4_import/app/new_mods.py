"""The first builds of exported mods for a round (build_plan --new): each the command Convert's build stage gives it
(stages.command, whole), from the saved settings with the folders of its game's last build: that game's output, export
folder and converted scripts. No Qt here.

See: docs/fork/fo4_plugin_layout.md#new-mods
"""

import functools
from dataclasses import dataclass
from pathlib import Path

from asset_convert.sources import source_registry
from fo4_import.app import addons, stages
from fo4_import.app import settings as S
from fo4_import.pipeline import build_plan
from fo4_import.pipeline.build_steps import stamp_flag
from fo4_import.pipeline.export_index import master_names
from fo4_import.pipeline.first_build import FirstBuild

#: The name S.export_root gives every export folder.
EXPORT = 'export'


@dataclass(frozen=True)
class Mod:
    """A mod to convert first: its game, the settings converting it, their file, its export and the plugin it builds."""
    source: str
    settings: dict
    file: Path
    export: Path
    plugin: Path


def planned(names: list, plugins: list, roots: dict) -> dict:
    """{the plugin each mod of `names` builds: its FirstBuild, or None when a finished build of it is recorded}. A name
    is a plugin's, its mod's folder in the export folder, or that folder's path; a mod with several plugins gives all
    of them. `plugins`: the round's built ones; `roots`: build_plan.rooted's. ValueError for a name with no export."""
    games = {source: game_settings(source, plugins, roots) for source in stages.GAMES}
    mods = [mod_of(root, plugin, games) for name in names for root, plugin in exported(name, games)]
    made = {mod.plugin.resolve() for mod in mods}
    return {mod.plugin: None if build_plan.record(mod.plugin) is not None else first_build(mod, made) for mod in mods}


def game_settings(source: str, plugins: list, roots: dict) -> tuple:
    """(settings, their file) of `source`'s game: its output the folder of its plugin among `plugins` (else the saved
    one), its settings file, work folder and scripts those its last build names, moved into `roots`."""
    master, scripts = stages.GAMES[source]['master'], roots.get('--scripts')
    game = next((Path(p) for p in plugins if Path(p).name.lower() == master.lower()),
                None) or stages.game_plugin(S.load(), source)
    kept = {flag: next(iter(stamp_flag(game, flag)), '') for flag in ('--mod-sources', '--export', '--scripts')}
    file = Path(kept['--mod-sources'] or S.settings_path())
    settings = S.load(file)
    block, export = settings['per_source'][source], roots.get('--export') or kept['--export']
    block['output']['path'] = str(game.absolute().parent)
    block['scripts'] = str(Path(scripts) / master) if scripts else kept['--scripts'] or block['scripts']
    if export:
        root = Path(export) if roots.get('--export') else (stages.REPO / export).parent
        settings['work_dir'] = str(work_folder(root))
    return settings, file


def work_folder(root: Path) -> Path:
    """The work folder whose export folder is `root`; ValueError for another."""
    if root.name.lower() != EXPORT:
        raise ValueError(f'{root} is not an export folder: its name must be "{EXPORT}"')
    return root.absolute().parent


def exported(name: str, games: dict) -> list:
    """[(export folder, plugin)] of the mod `name` (planned); ValueError when no export folder holds it."""
    folder = Path(name)
    roots = [S.export_root(settings) for settings, _file in games.values()]
    if source_registry.registry_path(folder.parent).is_file():
        roots, name = [folder.absolute().parent], folder.name
    for root in dict.fromkeys(roots):
        entry = source_registry.get(root, name)
        plugins = [entry['plugin']] if entry else source_registry.mod_plugins(root, name)
        if not plugins and (root / name / '_HEADER.txt').is_file():
            plugins = [name]
        if plugins:
            return [(root, plugin) for plugin in plugins]
    raise ValueError(f'no export named {name} in {" or ".join(map(str, dict.fromkeys(roots)))}: import and export it '
                     'first')


def mod_of(root: Path, plugin: str, games: dict) -> Mod:
    """`plugin`, exported in `root`, as an add-on of the game it masters (one mastering neither: the game the app
    shows); ValueError for a game itself, which the app converts with what goes with it."""
    export = source_registry.record_dir(root, plugin)
    masters = [name.lower() for name in master_names(str(export))]
    if any(plugin.lower() == game['master'].lower() for game in stages.GAMES.values()):
        raise ValueError(f'{plugin} is a game: convert it in the app first')
    shown = next(iter(games.values()))[0]['source']
    source = next((s for s, game in stages.GAMES.items() if game['master'].lower() in masters), shown)
    settings, file = games[source]
    settings = addons.retarget({**settings, 'work_dir': str(work_folder(root))}, source, plugin)
    folder = (source_registry.get(root, plugin) or {}).get('group_dir', '')
    addons.add(settings, source, plugin, str(root / folder) if folder else '')
    return Mod(source, settings, file, export, stages.plugin_path(settings, source))


def first_build(mod: Mod, made: set) -> FirstBuild:
    """`mod`'s first build, its masters built already or among `made` (resolved plugins of the same round)."""
    masters = tuple(path for _name, path in stages.masters(mod.settings, mod.source))
    problem, command = in_the_way(mod, masters, made), ()
    if not problem:
        try:
            command = tuple(stages.command(mod.settings, mod.source, 'build', stages.Scope('world'), mod.file)())
        except SystemExit as missing:
            problem = str(missing)
    return FirstBuild(command, mod.export, masters, problem)


def in_the_way(mod: Mod, masters: tuple, made: set) -> str:
    """Why `mod` cannot be built over `masters` (first_build); '' when it can."""
    if not (mod.export / '_HEADER.txt').is_file():
        return f'it is imported but not exported in {mod.export}'
    if len(masters) != len(master_names(str(mod.export))):
        return 'its source plugin is gone, or lists other masters than its export: import and export it again'
    lost = next((path for path in masters if not path.is_file() and path.resolve() not in made), None)
    if lost:
        return f'its master {lost.name} is neither converted ({lost.parent} has none) nor in this round'
    return _body_problem(mod.source, mod.file)


@functools.cache
def _body_problem(source: str, file: Path) -> str:
    """stages.body_problem() of settings `file`, asked once a game."""
    return stages.body_problem(S.load(file), source)
