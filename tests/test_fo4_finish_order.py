"""The end of a build writes its meshes' and sounds' files after the last record that may ask for one.

See: docs/fork/fo4_plugin_layout.md#files-after-records
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from fo4_import.spike import build_finish

#: The steps that make records, in order, then the ones that write what records asked for.
RECORDS = ('_closing_records', '_compile', '_lists')
FILES = ('_collision', '_assets')


class Written(Exception):
    """The build reached the plugin's writing."""


def test_files_are_written_after_every_record_step(monkeypatch):
    """A sound an idle clip or a ScriptRunner script names came after the sound files and stayed silent."""
    ran = []

    def step(name: str):
        """A stand-in for stage `name` that notes it ran."""
        return lambda *_args, **_kwargs: ran.append(name)

    for name in (*RECORDS, *FILES):
        monkeypatch.setattr(build_finish, name, step(name))
    monkeypatch.setattr(build_finish.weathers, 'write_queued', step('weathers'))
    monkeypatch.setattr(build_finish.script_runner, 'make_named', lambda _builder: 0)
    monkeypatch.setattr(build_finish, '_write_plugin', MagicMock(side_effect=Written))
    builder = MagicMock(counts={})
    builder.scripts.links.write.side_effect = step('links')
    with pytest.raises(Written):
        build_finish.finish(builder, Path('export'), Path('data'), Path('data/A.esm'), None, 1)
    assert ran == ['_closing_records', 'links', 'weathers', '_compile', '_lists', *FILES]
