"""FNV's loading screens as Fallout 4's: the picture sheet, each screen's places and conditions, the places' locations.

See: docs/fork/fo4_pipeline.md#loading-screens
"""
import struct
from collections import Counter
from types import SimpleNamespace

import pytest

pytest.importorskip('pyffi')

from fo3fnv_export.record_types.dialog_misc import export_LSCR
from fo4_import.nif import file as F
from fo4_import.spike import conditions as C
from fo4_import.spike import load_screens as LS
from fo4_import.spike import locations as LO
from record_convert.base.plugin_reader import subrecords

WORLD, CASINO, VAULT, YARD, GONE = 0xDA726, 0x500, 0x501, 0x502, 0x503
KEYWORD, HERE, HAS = 0x0A000900, C.FO4.index('GetInCurrentLocation'), C.FO4.index('LocationHasKeyword')
GLOBAL, HIDDEN, STAND_BY = C.FO4.index('GetGlobalValue'), 0x01000A03, b'FNV_LoadScreenStandBy\0'
CELLS = [{'FormID': f'{CASINO:08X}', 'EditorID': 'Casino'}, {'FormID': f'{VAULT:08X}', 'EditorID': 'Vault'},
         {'FormID': f'{YARD:08X}', 'ParentWRLD': f'{WORLD:08X}', 'XCLC.X': '12', 'XCLC.Y': '5'}]


def screen(fid: int, *places, flags: int = 0) -> dict:
    """A loading screen's export record bound to `places` (direct, world, x, y)."""
    out = {'FormID': f'{fid:08X}', 'EditorID': f'Screen{fid}', 'DESC': 'War.', 'RecordFlags': str(flags),
           'ICON': 'Interface\\Loading\\loading_a.dds'}
    for i, (direct, world, x, y) in enumerate(places):
        out |= {f'Location[{i}].Direct': f'{direct:08X}', f'Location[{i}].Indirect': f'{world:08X}',
                f'Location[{i}].GridX': str(x), f'Location[{i}].GridY': str(y)}
    return out | ({'LocationCount': str(len(places))} if places else {})


class Writer:
    """A ledger stand-in: ids by site and key, records kept, a master's ids in `theirs`."""

    def __init__(self, theirs=()):
        """No records; `theirs` {(site, key): FormID}."""
        self.theirs, self.ids, self.records = dict(theirs), {}, []

    def derive_formid(self, site, key):
        """A new id per site and key; KEYWORD for the keyword."""
        return KEYWORD if site == LS.KEYWORD_SITE else self.ids.setdefault((site, key), 0x0A000100 + len(self.ids))

    def from_master(self, site, key):
        """The id a master has."""
        return self.theirs.get((site, key))

    def add_record(self, sig, body):
        """Keep (signature, flags, subrecords, bytes)."""
        self.records.append((sig, struct.unpack_from('<I', body, 8)[0], dict(subrecords(body[24:])), body))


def made(monkeypatch, screens: list, theirs=(), places=None) -> tuple:
    """(builder, LoadScreens) for `screens` in a build of CASINO, YARD and WORLD."""
    records = {'CELL': CELLS, 'LSCR': screens}
    monkeypatch.setattr(LS, 'export_records', lambda _, sig: records[sig])
    monkeypatch.setattr(LS, 'own_records', lambda _, sig: records[sig])
    builder = SimpleNamespace(writer=Writer(theirs), counts=Counter(), place_keywords={}, places=places or {},
                              cell_ids={CASINO: 1, YARD: 2, WORLD: 3}, fnv_types={WORLD: 'WRLD'}, in_masters=None,
                              fnv_id=lambda fid: 0x0A000000 | int(fid, 16))
    out = LS.LoadScreens(builder, None)
    monkeypatch.setattr(out, '_picture', lambda icon, data_dir: 0x0A000777)
    return builder, out


def conditions_of(builder) -> dict:
    """{screen EditorID: [(operator, value, function, parameter)]} as written."""
    return {subs[b'EDID']: [struct.unpack_from('<B3xfHxxI', d) for t, d in subrecords(body[24:]) if t == b'CTDA']
            for sig, _, subs, body in builder.writer.records if sig == 'LSCR'}


def test_the_picture_fills_the_menus_view_before_its_backdrop():
    """One unlit quad facing the camera, the texture upright, its edges on the backdrop's lines of sight."""
    mesh = LS.picture_sheet('textures\\interface\\loading\\loading_a.dds')
    kinds = dict(F.read(F.write(mesh.nif)).blocks)
    corners = {v['uv']: v['position'] for v in kinds['BSTriShape']['vertices']}
    (left, y, top), (right, _, low) = corners[0.0, 0.0], corners[1.0, 1.0]
    assert left < 0 < right and low < 0 < top and y < 1475
    assert top / y == pytest.approx(313.75 / 1475, abs=1e-3) and right / y == pytest.approx(557.5 / 1475, abs=1e-3)
    assert kinds['BSEffectShaderProperty']['source_texture'] == 'textures\\fnv\\interface\\loading\\loading_a.dds'
    assert kinds['BSEffectShaderProperty']['flags2'] & 1 and mesh.textures == {'textures\\interface\\loading\\loading_a.dds'}


def test_a_screen_names_its_cells_worlds_and_grid_cells():
    """0 stands for a grid cell there is none of; an unbound screen has none."""
    grid = {(WORLD, 12, 5): YARD}
    bound = screen(1, (CASINO, 0, 0, 0), (0, WORLD, 12, 5), (0, WORLD, 5, 12))
    assert LS.bound_places(bound, grid) == [CASINO, YARD, 0] and LS.bound_places(screen(2), grid) == []


def test_the_exporter_reads_the_grid_y_first():
    """LNAM is the form, the worldspace, then the cell's Y and X (Boulder City: 12, 5)."""
    lnam = SimpleNamespace(data=struct.pack('<IIhh', 0, WORLD, 5, 12))
    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(export_LSCR.__globals__, 'get_subrecord', lambda rec, sig: None)
        mp.setitem(export_LSCR.__globals__, 'get_all_subrecords', lambda rec, sig: [lnam])
        mp.setitem(export_LSCR.__globals__, 'emit_icon', lambda *more: None)
        lines = export_LSCR(SimpleNamespace())
    assert {'Location[0].GridX=12', 'Location[0].GridY=5'} <= set(lines)


def test_a_bound_screen_tests_its_places_and_an_unbound_one_stays_out_of_them(monkeypatch):
    """Bound: an OR of its places' locations; unbound: neither the Commonwealth nor a place with its own screens."""
    builder, screens = made(monkeypatch, [screen(1, (CASINO, 0, 0, 0), (0, WORLD, 12, 5), (WORLD, 0, 0, 0)),
                                          screen(2, flags=0x400)], places={f'{CASINO:08X}': 0x0A000050})
    assert builder.place_keywords == {CASINO: [KEYWORD], YARD: [KEYWORD], WORLD: [KEYWORD]}
    screens.write(None, 1)
    yard, world = (builder.writer.ids[site, fid] for site, fid in ((LO.FAMILY_SITE, YARD), (LO.SITE, WORLD)))
    tests = conditions_of(builder)
    assert [t[3] for t in tests[b'FNV_Screen1\0']] == sorted((0x0A000050, yard, world))
    assert [t[0] for t in tests[b'FNV_Screen1\0']] == [C.OR_NEXT, C.OR_NEXT, 0]
    anywhere = [(0, 0.0, HERE, LS.COMMONWEALTH), (0, 0.0, HAS, KEYWORD)]
    assert tests[b'FNV_Screen2\0'] == [*anywhere, (0, 0.0, GLOBAL, HIDDEN)]
    assert tests[STAND_BY] == [*anywhere, (0, 1.0, GLOBAL, HIDDEN)]
    assert [flags for sig, flags, *_ in builder.writer.records if sig == 'LSCR'] == [0x8000, 0x8400, 0x8000]


def test_a_place_no_build_has_is_dropped_and_a_masters_is_its_own(monkeypatch):
    """A screen bound only to a dummy cell is left out; a master's cell tests the location the master gave it."""
    builder, screens = made(monkeypatch, [screen(1, (GONE, 0, 0, 0)), screen(2, (VAULT, 0, 0, 0), (GONE, 0, 0, 0))],
                            theirs={(LO.FAMILY_SITE, VAULT): 0x01000321, (LS.STAND_BY_SITE, LS.STAND_BY): 0x01000322})
    screens.write(None, 1)
    assert conditions_of(builder) == {b'FNV_Screen2\0': [(0, 1.0, HERE, 0x01000321)]}
    assert builder.counts['loading screen left out (bound to no built place)'] == 1


def test_a_bound_interior_gets_a_location_under_the_one_it_had(monkeypatch):
    """Its parent's name and marker and the keyword; none before: its own name; a master's interior keeps its own."""
    builder, _ = made(monkeypatch, [screen(1, (CASINO, 0, 0, 0), (VAULT, 0, 0, 0))], places={f'{CASINO:08X}': 0x0A000050})
    builder.in_masters = {0x0A000000 | VAULT}
    LO.own_interiors(builder, CELLS[:2], {0x0A000050: ('Freeside', 0x0A000060)})
    (_, _, subs, _), = (r for r in builder.writer.records if r[0] == 'LCTN')
    assert subs[b'FULL'] == b'Freeside\0' and subs[b'PNAM'] == struct.pack('<I', 0x0A000050)
    assert subs[b'MNAM'] == struct.pack('<I', 0x0A000060) and subs[b'KWDA'] == struct.pack('<I', KEYWORD)
    assert builder.places == {f'{CASINO:08X}': builder.writer.ids[LO.FAMILY_SITE, CASINO]}
    builder.in_masters, builder.places = None, {}
    LO.own_interiors(builder, CELLS[1:2], {})
    assert builder.writer.records[-1][2][b'FULL'] == b'Vault\0' and b'PNAM' not in builder.writer.records[-1][2]


def test_a_bound_worldspaces_locations_all_carry_the_keyword(monkeypatch):
    """The root and each region, so an unbound screen shows in none of them."""
    builder, _ = made(monkeypatch, [screen(1, (WORLD, 0, 0, 0))])
    monkeypatch.setattr(LO, 'map_regions', lambda world: [(0x77, 'MapBog', 'The Bog', [])])
    LO.Locations(builder, {'FormID': f'{WORLD:08X}', 'EditorID': 'Bog'}, {})
    found = [subs for sig, _, subs, _ in builder.writer.records if sig == 'LCTN']
    assert len(found) == 2 and all(subs[b'KWDA'] == struct.pack('<I', KEYWORD) for subs in found)
