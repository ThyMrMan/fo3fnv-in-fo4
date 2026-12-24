"""A master's statics taken as its build made them, and the cells a music marker reaches."""

import random
from pathlib import Path

import pytest

from fo4_import.spike import master_bases as B
from fo4_import.spike import music as M

GAME, DLC, MOD = 'game', 'dlc', 'mod'


@pytest.fixture
def exports(tmp_path, monkeypatch):
    """Export folders of a game, a DLC and a mod on both: rock 000001 in the game, 000002 in game and DLC, 000003 in
    game and mod. A file is a folder's own, else the last master's; returns a function writing one."""
    chain = {GAME: [], DLC: [GAME], MOD: [GAME, DLC]}
    held = {GAME: ('00000001', '00000002', '00000003', '00000004'), DLC: ('00000002',), MOD: ('00000003',)}

    def found(folder, *parts):
        """`parts`' file in `folder`, else in the last of its masters with one."""
        name = Path(folder).name
        paths = [tmp_path / d / Path(*parts) for d in (name, *reversed(chain[name]))]
        return next((p for p in paths if p.is_file()), paths[0])

    def write(folder: str, rel: str, raw: bytes = b'') -> None:
        """Write file `rel` of `folder`."""
        path = tmp_path / folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

    monkeypatch.setattr(B, 'export_file', found)
    monkeypatch.setattr(B, 'export_masters', lambda here: [str(tmp_path / d) for d in chain[Path(here).name]])
    monkeypatch.setattr(B, 'master_records', lambda here, d, sig: [{'FormID': f} for f in held[Path(d).name]])
    monkeypatch.setattr(B, 'own_records', lambda d, sig: [{'FormID': f} for f in held[Path(d).name]])
    monkeypatch.setattr(B, 'overlays', lambda: ())
    monkeypatch.setattr(B, 'looping_sounds', lambda: {4: 9})
    B.textures.cache_clear()
    write(GAME, 'meshes/rock.nif', b'\x00textures\\rocks\\rock.dds\x00')
    write(GAME, 'textures/rocks/rock.dds')
    return tmp_path, write


def _taken(root: Path, fid: int, flags: int = 0, sig: str = 'STAT', folder: str = MOD) -> bool:
    """Whether a build of `folder` takes the rock static `fid` from a master."""
    rec = {'FormID': f'{fid:08X}', 'RecordFlags': str(flags), 'Model.MODL': 'rock.nif'}
    return B.MasterBases(root / folder).takes(sig, rec)


def test_a_masters_static_is_taken_and_the_plugins_own_is_not(exports):
    """Not one the mod or no master holds, nor a looping or tree LOD one."""
    root, _ = exports
    assert [_taken(root, fid) for fid in (1, 2, 3, 4, 5)] == [True, True, False, False, False]
    assert not _taken(root, 1, B.HAS_TREE_LOD) and not _taken(root, 1, sig='ACTI') and not _taken(root, 1, folder=GAME)


@pytest.mark.parametrize('folder, rel, want', [
    (MOD, 'meshes/rock.nif', [False, False]),
    (MOD, 'meshes/rock_lod.nif', [False, False]),
    (MOD, 'textures/rocks/rock.dds', [False, False]),
    (MOD, 'textures/rocks/other.dds', [True, True]),
    (DLC, 'textures/rocks/rock.dds', [False, True]),
])
def test_a_static_is_made_when_a_file_of_it_comes_from_elsewhere(exports, folder, rel, want):
    """A file its last master did not read makes it again; an unrelated one does not."""
    root, write = exports
    write(folder, rel, b'textures\\rocks\\rock.dds')
    assert [_taken(root, fid) for fid in (1, 2)] == want


def test_music_reaches_the_cells_a_check_of_every_cell_finds():
    """The square of grids misses none, cell edges included, and keeps the cells' order."""
    rnd = random.Random(267)
    cells = {(x, y): None for x in range(-9, 10) for y in range(-9, 10)}
    cells = dict.fromkeys(rnd.sample(list(cells), len(cells)))
    for _ in range(400):
        x, y = (rnd.choice((rnd.uniform(-40000, 40000), rnd.randint(-9, 9) * 4096.0)) for _ in 'xy')
        radius = rnd.choice((0.0, 4096.0, 8192.0, rnd.uniform(1, 30000)))
        assert M.reached(cells, x, y, radius) == [g for g in cells if M.reaches(g, x, y, radius)]
