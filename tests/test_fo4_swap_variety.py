"""The variety add-on: which swaps are taken, how a record is copied, and the list Fallout 4's swapper reads."""
import struct

from fo4_import.swap_variety import COMPRESSED, Base, built_bases, chosen, copied, drop_shipped, swap_line, swap_lists
from fo4_import.base.writer import FO4PluginWriter, pack_fo4_record
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord


def _body(name: str) -> bytes:
    """A bed-like body: a name, bounds, a model with its texture hashes, and a marker."""
    return (pack_subrecord('EDID', name.encode() + b'\0') + pack_subrecord('OBND', struct.pack('<6h', *range(6)))
            + pack_subrecord('MODL', b'fnv\\old.nif\0') + pack_subrecord('MODT', b'1234')
            + pack_subrecord('SNAM', b'bed'))


def _bases(*names: str) -> dict:
    """built_bases() by hand."""
    return {name: Base('FURN', 0x02000000 + i, 0, _body(f'FNV_{name}')) for i, name in enumerate(names, 0x801)}


def _written(writer: FO4PluginWriter, folder) -> bytes:
    """The bytes of the plugin `writer` writes."""
    writer.write(str(folder / 'x.esl'))
    return (folder / 'x.esl').read_bytes()


def test_a_swap_is_taken_by_name_and_keeps_the_chance_to_stay():
    """The object in its own list is the chance to stay; patterns choose bases and leave looks out."""
    lists = [('Bed', ['Bed', 'RedBed', 'NukaBed', 'RedBed']), ('Crate', ['CrateA']), ('Chair', ['ChairA']), ('Gone', ['X'])]
    bed, crate = chosen(lists, _bases('bed', 'crate', 'chair'), ['bed', 'cr*'], ['nuka*'])
    assert (bed.others, bed.stays) == (('RedBed',), True)
    assert (crate.others, crate.stays) == (('CrateA',), False)
    assert chosen([('Bed', ['Bed', 'NukaBed'])], _bases('bed'), [], ['Nuka*']) == []


def test_a_copy_changes_only_the_name_and_the_model(tmp_path):
    """A bed's markers and its flags stay; the old model's texture hashes go."""
    base = Base('FURN', 0x02000801, 0x10000000, _body('FNV_Bed'))
    writer = FO4PluginWriter(masters=['Fallout4.esm'], is_esm=False)
    writer.add_record('FURN', copied(base, 0x01000802, 'RedBed', 'fnv\\red.nif', (1, 2, 3, 4, 5, 6)))
    (rec, _), = walk(_written(writer, tmp_path), b'FURN')
    subs = dict(subrecords(rec.body))
    assert (rec.form_id, rec.flags) == (0x01000802, 0x10000000)
    assert subs == {b'EDID': b'FNV_RedBed\0', b'OBND': struct.pack('<6h', 1, 2, 3, 4, 5, 6), b'MODL': b'fnv\\red.nif\0',
                    b'SNAM': b'bed'}


def test_bases_are_read_by_their_source_names(tmp_path):
    """The build's prefix goes, and so does the flag for a compressed body."""
    writer = FO4PluginWriter(masters=['Fallout4.esm'], is_esm=False)
    writer.add_record('FURN', pack_fo4_record('FURN', 0x01000801, 0, _body('FNV_Bed')))
    found = built_bases(_written(writer, tmp_path))
    assert list(found) == ['bed'] and found['bed'].sig == 'FURN' and not found['bed'].flags & COMPRESSED


def test_the_line_is_the_fo4_swappers():
    """Ten looks and the own one: 91 in 100 change; without the own one all do."""
    others = [f'0x{i:X}~V.esl' for i in range(1, 11)]
    assert swap_line('0x1347C9~FalloutNV.esm', others, True) == f'0x1347C9~FalloutNV.esm|{",".join(others)}|NONE|chanceS(91)'
    assert swap_line('0x1~A.esm', ['0x2~V.esl'], False) == '0x1~A.esm|0x2~V.esl'


def test_only_swap_lists_are_read(tmp_path):
    """An .ini elsewhere in the mod (an installer's) is no swap list."""
    for folder in ('BaseObjectSwapper', 'fomod'):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / 'a.ini').write_text('[Forms]\nBed|RedBed\n')
    assert swap_lists([tmp_path]) == [('Bed', ['RedBed'])]


def test_what_the_game_ships_is_left_to_it(tmp_path):
    """A texture at a path the game ships goes, one of the mod's own stays."""
    for name in ('shared.DDS', 'own.dds'):
        (tmp_path / 'Textures' / 'FNV').mkdir(parents=True, exist_ok=True)
        (tmp_path / 'Textures' / 'FNV' / name).write_bytes(b'x')
    assert drop_shipped(tmp_path, {'textures/fnv/shared.dds'}) == 1
    assert [p.name for p in tmp_path.rglob('*.*') if p.is_file()] == ['own.dds']
