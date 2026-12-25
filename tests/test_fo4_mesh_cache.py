"""fo4_import.pipeline.mesh_cache: a mesh two games ship is kept once for each game's textures.

See: docs/fork/fo4_build_speed.md#shared-meshes
"""

from types import SimpleNamespace

import pytest

from fo4_import.pipeline import mesh_cache as MC
from fo4_import.pipeline import work_cache as WC


class Made(SimpleNamespace):
    """A Converted stand-in: the textures it used and the game that made it."""


def _files(converted: Made) -> MC.MeshFiles:
    """The files of `converted`, its bytes naming the game."""
    return MC.MeshFiles(converted.game.encode(), (), None, converted.textures, {}, {}, False)


@pytest.fixture
def games(tmp_path, monkeypatch):
    """(mesh, {game: export folder}, [game of each conversion]): one mesh, whose texture each of two games has."""
    monkeypatch.setattr(MC, 'CACHE', tmp_path / 'cache' / 'meshes')
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'cache' / 'work')
    monkeypatch.setattr(MC, 'addon_map', lambda root: {})
    monkeypatch.setattr(MC, 'texture_file', lambda root, rel: root / rel.replace('\\', '/'))
    monkeypatch.setattr(MC, 'mesh_files', _files)
    runs, folders = [], {}

    def convert(path, root, *_args):
        """A conversion, noted in `runs`."""
        runs.append(root.name)
        return Made(textures=['a.dds'], spec_maps={}, game=root.name)
    monkeypatch.setattr(MC, '_convert', convert)
    for name in ('fnv', 'fo3'):
        folders[name] = tmp_path / name
        (folders[name] / 'textures').mkdir(parents=True)
        (folders[name] / 'textures' / 'a.dds').write_bytes(b'x' * len(folders))
    mesh = tmp_path / 'rock.nif'
    mesh.write_bytes(b'NIF')
    return mesh, folders, runs


def test_each_games_build_finds_its_own_conversion(games):
    """Built in turns, a mesh converts once a game, and each gets its own; a changed texture converts it again."""
    mesh, folders, runs = games
    for game in ('fnv', 'fo3', 'fnv', 'fo3'):
        assert MC.cached_convert(mesh, folders[game]).game == game
        assert MC.files_of(mesh, folders[game]).nif == game.encode()
    assert runs == ['fnv', 'fo3']
    (folders['fnv'] / 'textures' / 'a.dds').write_bytes(b'a changed texture')
    assert MC.files_of(mesh, folders['fnv']).nif == b'fnv' and runs == ['fnv', 'fo3', 'fnv']
    assert MC.files_of(mesh, folders['fo3']).nif == b'fo3' and len(runs) == 3


def test_a_worker_makes_the_files_the_build_writes(games, monkeypatch):
    """After a worker's turn the build finds the written files; a mesh whose files are gone goes to a worker again."""
    mesh, folders, runs = games
    _, noted = MC._warm((str(mesh), folders['fnv'], None, True, {}))
    memo = {'key': MC._key(mesh.read_bytes(), None, True, {}), **noted}
    monkeypatch.setattr(MC, 'mesh_files', lambda converted: pytest.fail('made again'))
    assert MC._kept(memo, folders['fnv']) and MC.files_of(mesh, folders['fnv']).nif == b'fnv' and runs == ['fnv']
    for entry in WC.CACHE.glob(f'{MC.FILES_SITE}/*/*'):
        entry.unlink()
    assert not MC._kept(memo, folders['fnv'])


def test_the_check_before_a_build_knows_which_conversion_is_its_own(games):
    """A memo is kept while the entry it names stands; with that entry gone the mesh goes to a worker again."""
    mesh, folders, _ = games
    memos = {}
    for game, folder in folders.items():
        _, noted = MC._warm((str(mesh), folder, None, True, {}))
        memos[game] = {'key': MC._key(mesh.read_bytes(), None, True, {}), **noted}
    assert memos['fnv']['held'] != memos['fo3']['held']
    assert all(MC._kept(memos[game], folder) for game, folder in folders.items())
    assert not MC._kept(memos['fnv'], folders['fo3'])
    entry = MC.CACHE / memos['fo3']['key'][:2] / f'{memos["fo3"]["held"]}.pkl'
    entry.unlink()
    assert not MC._kept(memos['fo3'], folders['fo3']) and MC._kept(memos['fnv'], folders['fnv'])
