"""Which hotfix mods each MO2 profile must turn on, move or turn off, so that each hotfixed script runs from the last
loaded plugin that has a version of it, as without a hotfix.

See: docs/fork/fo4_hotfix.md#profiles
"""

from collections import Counter
from pathlib import Path

from core.mod_sources import enabled_mods
from fo4_import.pipeline.script_hotfix import hotfix_mods, owners, read_manifest


def loose_owners(mod: Path) -> dict:
    """{script: the plugin whose version hotfix mod `mod` holds}, lower case."""
    manifest = read_manifest(mod)
    return {Path(rel).stem.lower(): manifest[name].get('plugin', name).lower() for rel, name in owners(mod).items()}


def active_plugins(profile: Path) -> list:
    """The plugins MO2 `profile` loads (lower case), in load order."""
    path = profile / 'plugins.txt'
    lines = path.read_text(encoding='utf-8', errors='replace').splitlines() if path.is_file() else []
    return [line[1:].strip().lower() for line in lines if line.startswith('*')]


def _faults(held: dict, order: list, enabled: list) -> list:
    """[(hotfix mod that should win, the one that does or None, its plugin)] of each script another version of which runs
    in one profile: `held` {hotfix mod: loose_owners}, its plugins `order` and `enabled` mods, the winning one first.
    The first is None when the winner's plugin is not loaded."""
    found = []
    for script in set().union(*held.values()):
        holders = {scripts[script]: mod for mod, scripts in held.items() if script in scripts}
        wanted = next((holders[plugin] for plugin in reversed(order) if plugin in holders), None)
        winner = next((mod for mod in enabled if script in held.get(mod, ())), None)
        plugin = winner and held[winner][script]
        if winner != wanted:
            found.append((wanted if plugin is None or plugin in order else None, winner, plugin))
    return found


def _lines(faults: list, enabled: list) -> list:
    """What to do about _faults, a line per hotfix mod to turn on, move or turn off."""
    out = []
    for wanted in sorted({mod for mod, _, _ in faults if mod}):
        winners = [winner for mod, winner, _ in faults if mod == wanted]
        over = ', '.join(f'"{mod}"' for mod in sorted(set(filter(None, winners))))
        out.append(f'{"move" if wanted in enabled else "turn on"} "{wanted}"{over and f" above {over}"} '
                   f'({len(winners)} scripts)')
    unloaded = Counter((winner, plugin) for mod, winner, plugin in faults if not mod)
    return out + [f'"{winner}" runs the version of {plugin}, which is not loaded: turn it off ({count} scripts)'
                  for (winner, plugin), count in sorted(unloaded.items())]


def profile_faults(mods: Path) -> list:
    """A line for each hotfix mod in `mods` that an MO2 profile beside it must turn on, move or turn off.
    See: docs/fork/fo4_hotfix.md#profiles
    """
    held, lines = {mod.name: loose_owners(mod) for mod in hotfix_mods(mods)}, []
    for modlist in sorted(mods.parent.glob('profiles/*/modlist.txt')):
        enabled = enabled_mods(modlist)
        faults = _faults(held, active_plugins(modlist.parent), enabled)
        lines += [f'MO2 profile {modlist.parent.name}: {line}' for line in _lines(faults, enabled)]
    return lines
