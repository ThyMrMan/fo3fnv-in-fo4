"""The INI file Fallout 4 reads for FalloutHelpers.esl (fo4_import/base/plugin_ini.py)."""

import configparser
from pathlib import Path

from fo4_import.base import plugin_ini
from script_convert.constants import FALLOUT4_HELPER_PLUGIN


def test_the_file_is_named_after_the_helper_plugin():
    """Fallout 4 reads Data/<plugin>.ini of active plugins only."""
    assert Path(plugin_ini.FILE).stem == Path(FALLOUT4_HELPER_PLUGIN).stem


def test_scripts_attach_as_records_load(tmp_path):
    """The written file turns off the background thread that attaches scripts."""
    assert plugin_ini.install(tmp_path / 'Data') == 1
    ini = configparser.ConfigParser()
    ini.read(tmp_path / 'Data' / plugin_ini.FILE, encoding='ascii')
    assert ini['General']['bBackgroundLoadVMData'] == '0'
