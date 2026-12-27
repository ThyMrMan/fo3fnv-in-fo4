"""A world's bounds cover all its cells, not the block a dependent plugin builds.
See: docs/fork/fo4_plugin_layout.md#world-bounds
"""

import struct

from fo4_import.spike import exterior

WORLD = {'FormID': '0000003C', 'EditorID': 'Wasteland'}


def _cell(fid: int, x: int, y: int, flags: int = 0) -> dict:
    """One exported exterior cell."""
    return {'FormID': f'{fid:08X}', 'ParentWRLD': '0000003C', 'RecordFlags': str(flags), 'XCLC.X': str(x), 'XCLC.Y': str(y)}


def _world(monkeypatch, *block, **kwargs):
    """The Exterior of a three-cell world built for `block`."""
    records = {'WRLD': [WORLD], 'CELL': [_cell(1, 0, 0, exterior.PERSISTENT), _cell(2, -30, -20), _cell(3, 3, 22),
                                         _cell(4, 20, 30)]}
    monkeypatch.setattr(exterior, 'export_records', lambda _dir, sig: records[sig])
    monkeypatch.setattr(exterior, 'kept_imposters', lambda _dir: set())
    monkeypatch.setattr(exterior, 'imposters', dict)
    monkeypatch.setattr(exterior, 'Grasses', lambda _dir: None)
    return exterior.Exterior(None, [], 'Wasteland', *block, **kwargs)


def _corners(world) -> list:
    """The bounds in cells."""
    return [v / exterior.CELL_UNITS for half in world.bounds for v in struct.unpack('<2f', half)]


def test_a_block_of_one_cell_keeps_the_whole_worlds_bounds(monkeypatch):
    """A mod touching one cell writes the bounds the full world has."""
    block = _world(monkeypatch, (3, 22), (3, 22))
    assert list(block.cells) == [(3, 22)]
    assert _corners(block) == _corners(_world(monkeypatch)) == [-30, -20, 21, 31]


def test_a_world_without_grid_cells_has_empty_bounds():
    """No cells: nothing to fail on."""
    assert exterior._bounds({}) == (struct.pack('<2f', 0, 0),) * 2
