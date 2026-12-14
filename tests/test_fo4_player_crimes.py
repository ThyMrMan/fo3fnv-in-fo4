"""Only the player's assaults are crimes on Fallout 4: F3NV.dll's hook knows converted people by their plugin's author.

See: docs/fork/fo4_pipeline.md#player-crimes
"""

import re
from pathlib import Path

from fo4_import.base.writer import FO4PluginWriter

RUNTIME = Path(__file__).resolve().parents[1] / 'fo4_runtime' / 'fo4_condition'
CONVERTED, PLUGIN, BUILD = ((RUNTIME / name).read_text() for name in ('converted.cpp', 'plugin.cpp', 'build.bat'))


def test_the_hook_looks_for_the_author_the_converter_writes():
    """converted.cpp's CONVERTER is the author FO4PluginWriter puts in every header."""
    assert re.search(r'CONVERTER = "([^"]+)"', CONVERTED)[1] == FO4PluginWriter().author


def test_the_hook_is_built_and_installed():
    """build.bat compiles crime.cpp and plugin.cpp installs HookAssault."""
    assert ' crime.cpp converted.cpp ' in BUILD and 'HookAssault()' in PLUGIN
