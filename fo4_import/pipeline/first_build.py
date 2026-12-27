"""A mod's first build as build_plan runs it (its --new): the command, the masters it waits for, and what is in the
way. The app makes them (fo4_import.app.new_mods), in a process of its own: its command reads the exports, which a
planner waiting beside builds must not keep.

See: docs/fork/fo4_plugin_layout.md#new-mods
"""

import concurrent.futures
import multiprocessing
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FirstBuild:
    """The whole build `command` of a mod exported in `export`, its built `masters` (paths) in its order, and why it
    cannot be built (`problem`, '' when it can)."""
    command: tuple
    export: Path
    masters: tuple
    problem: str = ''


def first_builds(names: list, plugins: list, roots: dict) -> dict:
    """new_mods.planned(), its reads left in its own process."""
    with concurrent.futures.ProcessPoolExecutor(1, multiprocessing.get_context('spawn')) as apart:
        return apart.submit(_planned, names, plugins, roots).result()


def _planned(names: list, plugins: list, roots: dict) -> dict:
    """new_mods.planned(); it imports build_plan, which imports this (a cycle)."""
    from fo4_import.app.new_mods import planned
    return planned(names, plugins, roots)
