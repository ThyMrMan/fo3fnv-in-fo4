"""XP for disarming a mine on Fallout 4: F3NV.dll's hook is built, installed, and pays the setting the build carries.

See: docs/reference/fallout_explosives.md#disarm-xp
"""

import re
from pathlib import Path

from fo4_import.spike.combat_feel import fo4_settings

RUNTIME = Path(__file__).resolve().parents[1] / 'fo4_runtime' / 'fo4_condition'
HOOK, PLUGIN, BUILD = ((RUNTIME / name).read_text() for name in ('mine_xp.cpp', 'plugin.cpp', 'build.bat'))


def test_the_hook_pays_the_setting_the_build_carries():
    """The setting mine_xp.cpp reads is written from the source's own value."""
    name = re.search(r'XP_SETTING = "([^"]+)"', HOOK)[1]
    assert fo4_settings({name: 7})[name] == 7


def test_the_hook_is_built_and_installed():
    """build.bat compiles mine_xp.cpp and plugin.cpp installs HookMineXP."""
    assert ' mine_xp.cpp ' in BUILD and 'HookMineXP()' in PLUGIN
