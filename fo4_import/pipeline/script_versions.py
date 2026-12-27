"""Which converted plugins in a folder of mods ship their own version of a script: the ones a loose copy of another
plugin's would hide.

See: docs/fork/fo4_hotfix.md#own-versions
"""

import filecmp
import re
from pathlib import Path

from fo4_import.base.build_files import all_moved_in
from fo4_import.base.install import file_masters
from fo4_import.base.source import GAME_PLUGINS
from fo4_import.pipeline.build_steps import ROOT, STAMP_SUFFIX, stamp_flag
from fo4_import.pipeline.master_files import compiled
from fo4_import.spike.script import stage_dir

#: A converted script's name (lower case); every other script is a helper, the same in every build of a release.
CONVERTED = re.compile(r'fallout(?:nv|3)_\w+')


def game_of(name: str) -> 'str | None':
    """The game (GAME_PLUGINS) whose own plugin or DLC file `name` is; None for a mod."""
    return next((game for game, names in GAME_PLUGINS.items() if name.lower() in map(str.lower, names)), None)


def installed(mods: Path) -> list:
    """The converted plugins in the folders of `mods`: those with a build stamp."""
    folders = [path for path in sorted(Path(mods).iterdir()) if path.is_dir()] if Path(mods).is_dir() else []
    found = [folder / stamp.name.removesuffix(STAMP_SUFFIX) for folder in folders
             for stamp in all_moved_in(folder, '*' + STAMP_SUFFIX)]
    return [plugin for plugin in found if plugin.is_file()]


def loads_on(plugin: Path, name: str) -> bool:
    """Whether built `plugin` has plugin `name` as a master."""
    return Path(plugin).is_file() and name.lower() in map(str.lower, file_masters(plugin))


def _stage(plugin: Path) -> Path:
    """The folder of the sources `plugin`'s last build compiled (stage_dir)."""
    data = stamp_flag(plugin, '--data') or [str(Path(plugin).parent)]
    return stage_dir(ROOT / data[0])


def own_versions(plugin: Path, other: Path, names: list) -> list:
    """Those of scripts `names`, converted ones, that `plugin` ships compiled from another source than `other` did,
    or from one this machine does not have.
    See: docs/fork/fo4_hotfix.md#own-versions
    """
    held = compiled([n for n in names if CONVERTED.fullmatch(n.lower())], [Path(plugin).parent])
    mine, theirs = _stage(plugin), _stage(other)
    pairs = {n: (mine / f'{n}.psc', theirs / f'{n}.psc') for n, has in held.items() if has}
    return [n for n, (a, b) in pairs.items() if not (a.is_file() and b.is_file() and filecmp.cmp(a, b, shallow=False))]


def outranked(mods: Path, plugin: Path, names: list) -> dict:
    """{script: DLC} of `names` a DLC on `plugin` in `mods` has its own version of.
    See: docs/fork/fo4_hotfix.md#own-versions
    """
    return {name: dlc.name for dlc in installed(mods) if game_of(dlc.name) and loads_on(dlc, plugin.name)
            for name in own_versions(dlc, plugin, names)}


def hides(plugin: Path, names: list, mod: Path) -> list:
    """Those of `plugin`'s loose scripts `names` hiding mod `mod`'s own versions.
    See: docs/fork/fo4_hotfix.md#own-versions
    """
    before = game_of(mod.name) or mod.name == plugin.name or loads_on(plugin, mod.name)
    return [] if before else own_versions(mod, plugin, names)


def hidden(loose: dict, mods: list) -> dict:
    """{mod of `mods`: its own versions that loose copies hide, but those it has loose itself}, from `loose` ({plugin:
    its loose scripts}); a version found is loose from then on, and may hide another mod's.
    See: docs/fork/fo4_hotfix.md#own-versions
    """
    found = {mod: set() for mod in mods}
    todo = {plugin: set(names) for plugin, names in loose.items()}
    while todo:
        plugin, names = todo.popitem()
        for mod in mods:
            have = {n.lower() for n in {*loose.get(mod, ()), *found[mod]}}
            new = {n for n in hides(plugin, sorted(names), mod) if n.lower() not in have}
            if new:
                found[mod] |= new
                todo[mod] = todo.get(mod, set()) | new
    return {mod: names for mod, names in found.items() if names}
