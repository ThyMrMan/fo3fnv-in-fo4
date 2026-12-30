"""A crippled head's Perception on Fallout 4: F3NV.dll's patch is built and installed, and jumps just past the damage.

See: docs/reference/fallout_injury.md#head-perception
"""

import re
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[1] / 'fo4_runtime' / 'fo4_condition'
PATCH, PLUGIN, BUILD = ((RUNTIME / name).read_text() for name in ('head.cpp', 'plugin.cpp', 'build.bat'))


def test_the_patch_is_built_and_installed():
    """build.bat compiles head.cpp and plugin.cpp installs HookHead."""
    assert ' head.cpp ' in BUILD and 'HookHead()' in PLUGIN


def test_the_jump_lands_on_the_blur_test():
    """The damage's last call is at 0xCCB2DA, the player's blur test at 0xCCB2DD."""
    start = int(re.search(r'HEAD_DAMAGE\((0x[0-9A-F]+)\)', PATCH)[1], 16)
    last_call = start + int(re.search(r'END_AT = (0x[0-9A-F]+)', PATCH)[1], 16)
    assert (last_call, last_call + 3) == (0xCCB2DA, 0xCCB2DD)
