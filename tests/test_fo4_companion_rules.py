"""New Vegas companions' hiding and Charisma bonus on Fallout 4: F3NV.dll's side agrees with the records.

See: docs/reference/fallout_followers.md#companion-rules
"""

import re
from pathlib import Path

from fo4_import.spike.creatures import STATS

RUNTIME = Path(__file__).resolve().parents[1] / 'fo4_runtime' / 'fo4_condition'
RULES, DAMAGE, PLUGIN, BUILD = ((RUNTIME / name).read_text()
                                for name in ('companion.cpp', 'damage.cpp', 'plugin.cpp', 'build.bat'))


def test_the_bonus_reads_the_charisma_the_build_writes():
    """companion.cpp's actor value is the one converted Charisma goes to."""
    assert int(re.search(r'CHARISMA = (\w+);', RULES)[1], 0) == STATS['DATA.Charisma']


def test_the_damage_hook_applies_the_bonus_to_both_sides():
    """The attacker's damage and the target's DR and DT all take the companion factor."""
    assert 'damage * AttackerBonus(hit, target)' in DAMAGE and 'taken = CompanionBonus(target)' in DAMAGE


def test_attached_scripts_are_read_under_the_spin_lock():
    """No file takes the script lock as a reader lock.

    See: docs/fork/fo4_condition.md#script-lock
    """
    takes = [line for file in RUNTIME.glob('*.cpp') for line in file.read_text().splitlines() if 'scriptsLock' in line]
    assert takes and all('SimpleLocker' in line for line in takes)


def test_the_rules_are_built_and_installed():
    """build.bat compiles companion.cpp and plugin.cpp installs HookCompanionHiding."""
    assert ' companion.cpp ' in BUILD and 'HookCompanionHiding()' in PLUGIN
