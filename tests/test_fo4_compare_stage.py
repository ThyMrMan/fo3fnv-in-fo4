"""The picks as a pack: whose textures get names of their own, and what comes from the base pack.

See: docs/fork/fo4_model_compare.md#stage
"""

from types import SimpleNamespace

import pytest

from fo4_import.app.compare.library import Version
from fo4_import.app.compare.stage import own_name, stage

MESH = b'\x17\0\0\0textures\\\\junk\\plate.dds\x17\0\0\0textures\\junk\\plate_n.dds\0textures\\junk\\wood.dds\0'


def put(path, data):
    """Write `data` at `path`, its folders made."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def staged(tmp_path, pick):
    """(counts, folder) of version `pick` of a plate among the game's, the base's and mod A's."""
    mod, base = tmp_path / 'A', tmp_path / 'base'
    put(mod / 'meshes/junk/plate.nif', MESH)
    for name, root in (('plate', mod), ('plate_n', mod), ('plate_p', mod), ('plate', base), ('wood', base)):
        put(root / f'textures/junk/{name}.dds', f'{root.name} {name}'.encode())
    versions = [Version('Original', (), 'junk/plate.nif', 'Original'), Version('base', (base,), 'junk/plate.nif', 'Base'),
                Version('A', (mod, base), 'junk/plate.nif', 'A')]
    library = SimpleNamespace(bases=(base,), versions=lambda model: versions)
    return stage(library, {'junk/plate.nif': pick}, tmp_path / 'out'), tmp_path / 'out'


def test_mods_textures_get_their_own_names(tmp_path):
    """The mesh names the mod's copies, as long as before; the base's texture keeps its path."""
    counts, out = staged(tmp_path, 'A')
    plate, normal, high = (own_name(f'junk/plate{end}.dds', 'A').removeprefix('junk/') for end in ('', '_n', '_p'))
    made = (out / 'meshes/junk/plate.nif').read_bytes()
    assert len(made) == len(MESH)
    assert plate.encode() in made and normal.encode() in made and b'\\plate' not in made
    assert {p.name: p.read_bytes() for p in (out / 'textures/junk').iterdir()} == {
        plate: b'A plate', normal: b'A plate_n', high: b'A plate_p', 'wood.dds': b'base wood'}
    assert counts == {'picks staged': 1, 'textures staged': 4}


def test_normal_and_height_stay_beside():
    """A normal map and its height map keep one name; each mod has its own."""
    normal, high = own_name('a/wall_n.dds', 'A'), own_name('a/wall_p.dds', 'A')
    assert normal[:-5] == high[:-5] and normal != own_name('a/wall_n.dds', 'B')


@pytest.mark.parametrize('pick', ['Original', 'base', 'gone'])
def test_other_picks_bring_nothing(tmp_path, pick):
    """A pick that is the game's, the base's or no longer there stages no mesh."""
    _, out = staged(tmp_path, pick)
    assert not (out / 'meshes').exists()


def test_folder_must_be_empty(tmp_path):
    """A folder that holds something is refused."""
    put(tmp_path / 'out/mine.txt', b'x')
    with pytest.raises(ValueError, match='not empty'):
        staged(tmp_path, 'A')
