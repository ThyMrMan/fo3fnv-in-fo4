"""Companions' share of kill XP on Fallout 4: F3NV.dll's hooks agree with the records the build writes.

See: docs/reference/fallout_leveling.md#companion-kills
"""

import re
from pathlib import Path

from fo4_import.spike.leveling import CAP_RAISES, KILL_XP

RUNTIME = Path(__file__).resolve().parents[1] / 'tes_runtime' / 'fo4_condition'
HOOK, ORIGIN, PLUGIN, BUILD = ((RUNTIME / name).read_text()
                               for name in ('kill_xp.cpp', 'converted.cpp', 'plugin.cpp', 'build.bat'))


def test_the_hook_runs_the_entry_the_gates_perk_writes():
    """kill_xp.cpp runs the perk entry leveling.py puts the kill tiers on."""
    assert int(re.search(r'MOD_KILL_XP = (\w+);', HOOK)[1], 0) == KILL_XP


def test_the_hook_names_new_vegas_as_the_build_does():
    """Its New Vegas plugin is the one leveling.py keys."""
    assert re.search(r'NEW_VEGAS = "([^"]+)"', ORIGIN)[1] in CAP_RAISES


def test_the_hook_is_built_and_installed():
    """build.bat compiles kill_xp.cpp and plugin.cpp installs HookKillXP."""
    assert ' kill_xp.cpp ' in BUILD and 'HookKillXP()' in PLUGIN
