"""Cell and worldspace water: FNV's own water types on FO4's CELL (XCWT) and WRLD (NAM2, NAM3)."""
import struct
from types import SimpleNamespace

from fo4_import.spike import exterior as EX
from fo4_import.spike import placeable_water as PW
from fo4_import.spike import records as R
from fo4_import.spike import weather_imagespace as WI
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord


def water(monkeypatch, held: dict) -> PW.PlaceableWater:
    """A copier over FNV waters `held` and one blue and one green vanilla type, its records kept."""
    made = object.__new__(PW.PlaceableWater)
    look = {name: bytes(4) + bytes([*shallow, 0, *deep, 0]) + (name.encode() * 48)[:189] for name, shallow, deep in
            (('blue', (0, 0, 200), (0, 0, 90)), ('green', (0, 200, 0), (0, 90, 0)))}
    made.fo4 = {0x11: vanilla(look['blue']), 0x12: vanilla(look['green'])}
    made.open = {0x12: made.fo4[0x12], PW.DEFAULT_TYPE: vanilla(bytes([255]) * 201)}
    ids = {}
    writer = SimpleNamespace(records=[], derive_formid=lambda site, key: ids.setdefault((site, key), 0x900 + len(ids)))
    writer.add_record = lambda sig, rec: writer.records.append((sig, list(subrecords(rec[24:]))))
    made.builder, made.types, made.fnv = SimpleNamespace(writer=writer), {}, held
    spells = SimpleNamespace(drink=lambda fnv: 0x700 + fnv, contact=lambda fnv: 0x800 + fnv if fnv == 2 else 0)
    monkeypatch.setattr(PW, 'water_spells_of', lambda builder: spells)
    return made


def vanilla(dnam: bytes) -> bytes:
    """A vanilla WATR body with both spells."""
    return (pack_subrecord('EDID', b'V\0') + pack_subrecord('DNAM', dnam) + pack_subrecord('XNAM', bytes(4))
            + pack_subrecord('YNAM', bytes(4)))


def fnv_water(edid: str, spell: int, blue: bool) -> dict:
    """An FNV WATR of `spell`, blue or green."""
    color = bytes([0, 0, 200, 0, 0, 0, 90, 0]) if blue else bytes([0, 200, 0, 0, 0, 90, 0, 0])
    return {b'EDID': edid.encode() + b'\0', b'DNAM': bytes(PW.FNV_COLORS) + color + bytes(148), b'XNAM': struct.pack('<I', spell)}


def test_a_cell_names_its_own_water_once_and_a_missing_one_stays_the_worldspaces(monkeypatch):
    """One WATR however many cells name it; clean water (no contact spell) drops vanilla's; 0 for none held."""
    made = water(monkeypatch, {0x50: fnv_water('NVCleanWater', 1, True), 0x51: fnv_water('Bad', 2, False)})
    assert made.of(0x50) == made.of(0x50) and made.of(0x99) == 0 and made.of(0) == 0
    made.of(0x51)
    clean, bad = (dict(subs) for _, subs in made.builder.writer.records)
    assert clean[b'XNAM'] == struct.pack('<I', 0x701) and b'YNAM' not in clean
    assert bad[b'YNAM'] == struct.pack('<I', 0x802)


def test_outdoor_water_looks_only_like_vanillas_outdoor_water(monkeypatch):
    """A blue water outdoors takes the only open look, its own record; the pool's record keeps the nearest; the
    default water takes FO4's default. Each keeps its template's other fields under FNV's own colors."""
    made = water(monkeypatch, {0x50: fnv_water('Blue', 1, True), PW.DEFAULT_TYPE: fnv_water('DefaultWater', 2, True)})
    assert made.of(0x50) != made.water_type(0x50)
    made.of(PW.DEFAULT_TYPE)
    looks = [dict(subs)[b'DNAM'] for _, subs in made.builder.writer.records]
    templates = (made.open[0x12], made.fo4[0x11], made.open[PW.DEFAULT_TYPE])
    assert [look[0x64:0xBC] for look in looks] == [dict(subrecords(b))[b'DNAM'][0x64:0xBC] for b in templates]
    assert {look[4:12] for look in looks} == {bytes([0, 0, 200, 0, 0, 0, 90, 0])}
    assert len({dict(subs)[b'EDID'] for _, subs in made.builder.writer.records}) == 3


def test_outdoor_types_are_those_of_exterior_cells_and_worldspaces(monkeypatch):
    """An interior cell's water is not one."""
    def record(*subs):
        """A walked record of `subs`."""
        return SimpleNamespace(body=b''.join(pack_subrecord(t, d) for t, d in subs)), ()

    rows = {b'CELL': [record(('DATA', b'\2\0'), ('XCWT', struct.pack('<I', 1))),
                      record(('DATA', b'\3\0'), ('XCWT', struct.pack('<I', 2))), record(('DATA', b'\2\0'))],
            b'WRLD': [record(('NAM2', struct.pack('<I', 3)))]}
    monkeypatch.setattr(PW, 'walk', lambda fo4, sig: rows[sig])
    assert PW.outdoor_types(b'') == {1, 3}


def test_a_flooded_interior_without_a_type_takes_fnvs_default(monkeypatch):
    """The cell's own type first, then DefaultWater."""
    made = water(monkeypatch, {0x50: fnv_water('A', 1, True), PW.DEFAULT_TYPE: fnv_water('DefaultWater', 2, False)})
    assert made.interior({'XCWT.Water': '00000050'}) == made.water_type(0x50)
    assert made.interior({}) == made.water_type(PW.DEFAULT_TYPE) != made.water_type(0x50)


def test_a_worldspace_takes_fnvs_near_and_distant_water(monkeypatch):
    """NAM2 from the export, NAM3 from the plugin; a world naming none keeps the template's."""
    made = water(monkeypatch, {0x50: fnv_water('A', 1, True), 0x51: fnv_water('B', 2, False)})
    monkeypatch.setattr(WI, '_fnv', lambda sig: {0x3C: {b'NAM3': struct.pack('<I', 0x51)}})
    assert made.world({'FormID': '0000003C', 'NAM2.Water': '00000050'}) == {
        b'NAM2': struct.pack('<I', made.of(0x50)), b'NAM3': struct.pack('<I', made.of(0x51))}
    assert made.world({'FormID': '0000003D'}) == {}


def test_cell_water_sits_between_the_location_and_the_owner_or_zone():
    """xEdit's FO4 CELL order: XCLW, (XCLR,) XLCN, XCWT, XOWN, XEZN; no XCWT without a type."""
    inside = R.pack_cell(1, 'E', 'N', 3, b'', 0, 5, (2.0, 0x77), 9, (7, 8))
    assert [t for t, _ in subrecords(inside[24:])][5:] == [b'XCLW', b'XLCN', b'XCWT', b'XOWN', b'XEZN', b'XCIM']
    assert b'XCWT' not in dict(subrecords(R.pack_cell(1, 'E', 'N', 3, b'', 0, 5)[24:]))
    outside = EX._cell(1, 0, (0, 0), b'', b'', (7, 8), (2.0, 0x77), pack_subrecord('XCLR', bytes(4)))
    assert [t for t, _ in subrecords(outside[24:])] == [b'DATA', b'XCLC', b'LTMP', b'XCLW', b'XCLR', b'XLCN', b'XCWT',
                                                        b'XEZN']
    assert b'XCWT' not in dict(subrecords(EX._cell(1, 0, (0, 0), b'', b'')[24:]))
