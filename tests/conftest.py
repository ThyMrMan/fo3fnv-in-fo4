"""Session-wide fixtures: undo the process state a real pipeline call sets."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_convert.game_paths import NAMESPACE_ENV, current_namespace, set_namespace
from asset_convert.sources.source_registry import SELECTED_DIR_ENV, select_directory
from fo4_import.base import ledger
from fo4_import.pipeline import elric_cache


@pytest.fixture(autouse=True)
def _own_pre_elric_store(tmp_path, monkeypatch):
    """Keep pre-Elric meshes a test finishes out of the real store."""
    monkeypatch.setattr(elric_cache, 'INPUT_STORE', tmp_path / 'pre_elric_store')


@pytest.fixture(autouse=True)
def _own_machine_ledgers(tmp_path, monkeypatch):
    """Keep the ledger copies a test's builds save out of this machine's."""
    monkeypatch.setattr(ledger, 'MACHINE_DIR', tmp_path / 'machine_ledgers')


@pytest.fixture(autouse=True)
def _restore_process_selection():
    """Put back the asset namespace and selected Data folder a pipeline call sets for the process."""
    before, env = current_namespace(), os.environ.get(NAMESPACE_ENV)
    selected = os.environ.get(SELECTED_DIR_ENV)
    yield
    set_namespace(before)
    if env is None:
        os.environ.pop(NAMESPACE_ENV, None)
    select_directory(selected)
