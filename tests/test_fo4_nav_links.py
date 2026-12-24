"""Navmesh links into the masters' navmeshes, and island outlines in NAVI.

See: docs/fork/fo4_pipeline.md#navmesh-master-links
See: docs/fork/fo4_pipeline.md#navmesh-islands
"""

import struct

from fo4_import.spike import nav_islands
from fo4_import.spike import navmesh as NM
from record_convert.base.plugin_reader import subrecords

VERTS = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 10.0, 0.0)]
OUTLINE = struct.pack('<6f', 0, 0, 0, 10, 10, 1)


def _nvmi(fid: int, flags: int) -> bytes:
    """An FNV NVMI; an island's outline is one triangle."""
    head = nav_islands.FNV_INFO.pack(flags, fid, 0xDA726, 4, -2, 1.0, 2.0, 3.0)
    island = OUTLINE + struct.pack('<2H9f3H', 3, 1, *sum(VERTS, ()), 2, 1, 0)
    return head + (island if flags & nav_islands.IS_ISLAND else b'') + struct.pack('<f', 0)


def _navm(fid: str, link: 'str | None' = None) -> dict:
    """An exported NAVM of one triangle, linked to navmesh `link`."""
    tri = NM.FNV_TRIANGLE.pack(0, 1, 2, -1, 0 if link else -1, -1, 2 if link else 0, 0)
    rec = {'FormID': fid, 'DATA.Cell': 'C1', 'NVVX': struct.pack('<9f', *sum(VERTS, ())).hex(), 'NVTR': tri.hex()}
    return {**rec, 'NVEX': NM.FNV_EDGE.pack(0, int(link, 16), 0).hex()} if link else rec


def _infos(recs: list, beyond: list, outlines: dict) -> dict:
    """{navmesh: NVMI body} of navmeshes()."""
    raw = NM.navmeshes(recs, beyond, {'C1': (0, 5)}, {}, lambda fid: int(fid, 16), outlines)[1]
    return {struct.unpack_from('<I', data)[0]: data for _, data in subrecords(raw)}


def test_a_link_to_a_masters_navmesh_beside_the_build_is_kept():
    """Broken Steel lost 4,932; only a link to a navmesh neither holds is opened."""
    infos = _infos([_navm('01000001', '00000002'), _navm('01000003', '00000009')], [_navm('00000002')], {})
    assert sorted(infos) == [0x1000001, 0x1000003]
    assert struct.unpack_from('<2I', infos[0x1000001], 24) == (1, 2)
    assert struct.unpack_from('<I', infos[0x1000003], 24) == (0,)


def test_an_island_entry_holds_its_flag_and_outline_before_the_pathing_cell():
    """As vanilla's: a main navmesh has neither."""
    outlines = {'00000001': nav_islands.outline(_nvmi(1, 0x20)), '00000002': nav_islands.outline(_nvmi(2, 0))}
    infos = _infos([_navm('00000001'), _navm('00000002')], [], outlines)
    tail = struct.pack('<3I', NM.PATHING_CELL_CRC, 0, 5)
    island = OUTLINE + struct.pack('<I3HI9f', 1, 2, 1, 0, 3, *sum(VERTS, ()))
    assert infos[1][4:8] == struct.pack('<I', 0x20) and infos[1].endswith(b'\1' + island + tail)
    assert infos[2][4:8] == bytes(4) and infos[2][24:] == bytes(12) + b'\0' + tail


def test_the_newest_plugins_entry_decides_an_island(monkeypatch):
    """An add-on's NAVI lists its own and changed navmeshes; a master's fills the rest, in the add-on's numbering."""
    held = {'mod': [_nvmi(0x10, 0)], 'dlc': [_nvmi(0x01000020, 0x20)], 'game': [_nvmi(0x10, 0x20), _nvmi(0x11, 0x20)]}
    monkeypatch.setattr(nav_islands, 'export_masters', lambda _: ('game', 'dlc'))
    monkeypatch.setattr(nav_islands, 'master_map', lambda _, m: {'game': (0,), 'dlc': (0, 2)}[m])
    monkeypatch.setattr(nav_islands, 'own_records', lambda folder, _: (
        {f'NVMI[{i}]': info.hex() for i, info in enumerate(held[folder])},))
    found = nav_islands.islands('mod')
    assert {fid: bool(body) for fid, body in found.items()} == {'00000010': False, '02000020': True, '00000011': True}
