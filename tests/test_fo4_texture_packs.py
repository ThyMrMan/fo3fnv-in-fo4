"""Texture packs in an asset overlay: which of a pack's textures are converted, from loose files and archives.

See: docs/fork/fo4_plugin_layout.md#asset-overlays
"""

import argparse
import io
import os
import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from asset_convert.texture.image_transcode import encode_dds
from fo4_import.base import ba2_pack
from fo4_import.pipeline import overlay as OV
from fo4_import.pipeline import texture_packs as TP
from fo4_import.pipeline import work_cache
from fo4_import.pipeline.stale_files import list_path

SIZE = 64


def _picture(kind: int) -> np.ndarray:
    """A lit RGB picture, another one per `kind`."""
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    bands = (y, x, x + y)[kind] // (8 * (kind + 1)) % 2
    return (np.stack([bands] * 3, axis=2) * 90 + 60).astype(np.float32) + np.eye(3)[kind] * 60


def _dds(rgb: np.ndarray, alpha=255.0) -> bytes:
    """DDS bytes of float `rgb` with `alpha`."""
    alpha = np.broadcast_to(np.asarray(alpha, np.float32), (SIZE, SIZE))
    return encode_dds(Image.fromarray(np.dstack([rgb, alpha]).clip(0, 255).astype(np.uint8), 'RGBA'))


def _clear_left() -> np.ndarray:
    """An alpha clear in its left half, solid in its right."""
    return np.where(np.arange(SIZE) < SIZE // 2, 0.0, 255.0)


def _bsa(path: Path, files: dict) -> None:
    """Write `files` ({'textures/a/b.dds': bytes}) as an uncompressed Fallout 3 archive at `path`."""
    folders = {}
    for name in sorted(files):
        folder, _, leaf = name.replace('/', '\\').rpartition('\\')
        folders.setdefault(folder, []).append((leaf, files[name]))
    leaves = b''.join(leaf.encode() + b'\0' for rows in folders.values() for leaf, _ in rows)
    blocks = sum(2 + len(folder) + 16 * len(rows) for folder, rows in folders.items())
    offset = 36 + 16 * len(folders) + blocks + len(leaves)
    head = struct.pack('<4s8I', b'BSA\0', 104, 36, 3, len(folders), len(files), 0, len(leaves), 0)
    table = b''.join(struct.pack('<8xII', len(rows), 0) for rows in folders.values())
    body, data = b'', b''
    for folder, rows in folders.items():
        body += bytes([len(folder) + 1]) + folder.encode() + b'\0'
        for _, content in rows:
            body += struct.pack('<8xII', len(content), offset + len(data))
            data += content
    path.write_bytes(head + table + body + leaves + data)


def _put(root: Path, files: dict) -> Path:
    """Write `files` ({relative path: bytes}) under `root`."""
    for rel, content in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(content)
    return root


@pytest.fixture
def built(tmp_path, monkeypatch):
    """A built FalloutNV.esm shipping six textures and a specular map, both games' exports, and the overlay's caches
    in `tmp_path`: the overlay's arguments, no pack chosen."""
    monkeypatch.setattr(ba2_pack, 'STAGING_CACHE', tmp_path / 'cache')
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path / 'work')
    monkeypatch.setenv(OV.OVERLAY_ENV, '')
    names = ('good', 'pre', 'other', 'archived', 'both', 'plain')
    export, originals = tmp_path / 'export', {f'textures/a/{n}.dds': _dds(_picture(0)) for n in names}
    originals['textures/a/pre.dds'] = _dds(_picture(0), _clear_left())
    originals['textures/a/rock_n.dds'] = _dds(_picture(2))
    _put(export / 'FalloutNV.esm', originals)
    _put(export / 'Fallout3.esm', {**originals, 'textures/a/other.dds': _dds(_picture(1))})
    plugin = tmp_path / 'mods' / 'F3NV - New Vegas' / 'FalloutNV.esm'
    _put(plugin.parent, {plugin.name: b'x'})
    list_path(plugin).parent.mkdir(parents=True, exist_ok=True)
    list_path(plugin).write_text('\n'.join(f'Textures/fnv/a/{n}.dds' for n in (*names, 'rock_s')), encoding='utf-8')
    return argparse.Namespace(out=tmp_path / 'mods' / 'packs', name='packs', built=[plugin], mods=[], workers=1,
                              export_root=export, resources=None, height_maps=False)


def _run(args: argparse.Namespace, tmp_path: Path) -> tuple:
    """Overlay `args` run: (counts, {texture key: bytes} it staged for its archive, the paths it unpacked)."""
    unpacked = tmp_path / f'unpacked {len(list(tmp_path.iterdir()))}'
    counts = OV.overlay(args, unpacked)
    staged = ba2_pack.staging_root(args.out) / 'Textures'
    return (counts, {p.relative_to(staged).as_posix(): p.read_bytes() for p in staged.rglob('*.dds')},
            {p.name for p in unpacked.rglob('*.dds')})


def test_a_pack_converts_only_what_the_game_ships_and_shows(built, tmp_path, capsys):
    """Good and archived textures are copied, a premultiplied one mended, the loose copy wins over the archive's; the
    other game's picture and what the game doesn't ship are left out, and the latter never unpacked."""
    premultiplied = _dds(_picture(0) * _clear_left()[None, :, None] / 255, _clear_left())
    good, archived, loose = (_dds(_picture(0) * f) for f in (1.1, 0.9, 1.05))
    pack = _put(tmp_path / 'pack' / 'Data', {
        'Textures/a/good.dds': good, 'textures/a/pre.dds': premultiplied, 'textures/a/both.dds': loose,
        'textures/a/other.dds': _dds(_picture(1) * 1.01), 'textures/a/unshipped.dds': good})
    _bsa(pack / 'Pack.bsa', {'textures/a/archived.dds': archived, 'textures/a/both.dds': good,
                             'textures/a/rock_n.dds': _dds(_picture(2) * 0.9), 'textures/a/never.dds': good})
    built.mods = [tmp_path / 'pack']
    counts, made, unpacked = _run(built, tmp_path)
    assert set(made) == {f'fnv/a/{n}.dds' for n in ('good', 'pre', 'both', 'archived', 'rock_s')}
    assert made['fnv/a/good.dds'] == good and made['fnv/a/archived.dds'] == archived and made['fnv/a/both.dds'] == loose
    mended = np.asarray(Image.open(io.BytesIO(made['fnv/a/pre.dds'])).convert('RGB'), np.float32)
    assert abs(mended[:, :SIZE // 2].mean() - _picture(0)[:, :SIZE // 2].mean()) < 6
    assert unpacked == {'archived.dds', 'rock_n.dds'}
    assert counts['textures left out, another picture (FalloutNV.esm)'] == 1
    assert 'the picture Fallout 3 has there: textures/a/other.dds' in capsys.readouterr().out
    assert (built.out / 'packs - Textures.ba2').is_file() and (built.out / 'packs.esl').is_file()


def test_a_later_pack_wins_and_a_removed_one_leaves_nothing(built, tmp_path):
    """The later pack's texture is used, a premultiplied one mended against the game's, not against the pack below;
    where it holds the other game's picture the earlier pack's is used; without the pack its textures go."""
    premultiplied = _dds(_picture(0) * _clear_left()[None, :, None] / 255, _clear_left())
    first, second = _dds(_picture(0) * 1.1), _dds(_picture(0) * 0.9)
    one = _put(tmp_path / 'one', {f'textures/a/{n}.dds': first for n in ('good', 'other', 'plain')})
    _put(one, {'textures/a/pre.dds': premultiplied})
    two = _put(tmp_path / 'two', {'textures/a/good.dds': second, 'textures/a/other.dds': _dds(_picture(1)),
                                  'textures/a/pre.dds': premultiplied})
    built.mods = [one, two]
    _, made, _ = _run(built, tmp_path)
    assert made['fnv/a/good.dds'] == second and made['fnv/a/other.dds'] == first and made['fnv/a/plain.dds'] == first
    assert np.asarray(Image.open(io.BytesIO(made['fnv/a/pre.dds'])).convert('RGB'))[:, :SIZE // 2].mean() > 60
    built.mods = [two]
    _, made, _ = _run(built, tmp_path)
    assert set(made) == {'fnv/a/good.dds', 'fnv/a/pre.dds'}


def test_without_the_other_games_export_every_texture_is_kept(built, tmp_path, capsys):
    """Nothing to compare with: the other game's picture is converted, and the log says no check was made."""
    built.mods = [_put(tmp_path / 'pack', {'textures/a/other.dds': _dds(_picture(1))})]
    os.rename(built.export_root / 'Fallout3.esm', built.export_root / 'gone')
    _, made, _ = _run(built, tmp_path)
    assert set(made) == {'fnv/a/other.dds'} and 'Fallout 3 is not exported here' in capsys.readouterr().out


def test_only_the_other_games_own_picture_is_left_out(built, tmp_path):
    """Where the originals differ, repaints of ours and a new picture stay; where only color under clear alpha
    differs the originals are one picture."""
    others = TP.other_exports(built.export_root, built.export_root / 'FalloutNV.esm')
    ours, theirs = (f / 'textures' / 'a' / 'other.dds' for f in (built.export_root / 'FalloutNV.esm', others[0]))
    assert TP.different(ours, theirs)
    for name, rgb in (('dark', _picture(0) * 0.6), ('gray', _picture(0).mean(axis=2, keepdims=True) * np.ones(3)),
                      ('new', _picture(2)), ('red', _picture(0) * [1.4, 1, 1])):
        path = _put(tmp_path / name, {'x.dds': _dds(rgb)}) / 'x.dds'
        assert not TP.follows(path, theirs, ours), name
    hidden = _picture(0) * _clear_left()[None, :, None] / 255 + 200 * (1 - _clear_left()[None, :, None] / 255)
    clear = _put(tmp_path / 'clear', {'x.dds': _dds(hidden, _clear_left())}) / 'x.dds'
    assert not TP.different(clear, built.export_root / 'FalloutNV.esm' / 'textures' / 'a' / 'pre.dds')


def test_a_mesh_in_an_archive_brings_the_textures_it_names(tmp_path):
    """A shipped mesh is unpacked with the textures it names from the same archive, whatever the game ships."""
    pack = tmp_path / 'pack'
    pack.mkdir()
    _bsa(pack / 'P.bsa', {'meshes/a/x.nif': b'\x12\0\0\0Textures\\a\\New.dds\0', 'textures/a/new.dds': b'dds',
                          'textures/a/not named.dds': b'dds', 'meshes/a/y.nif': b''})
    opened = TP.open_pack(pack, tmp_path / 'into', {'meshes/a/x.nif'})
    assert {p.name for p in (tmp_path / 'into').rglob('*.*') if p.is_file()} == {'x.nif', 'new.dds'}
    assert opened.held('meshes') == {'a/x.nif', 'a/y.nif'} and opened.file('textures/a/new.dds').is_file()


def test_a_folder_that_is_no_pack_says_why(tmp_path):
    """A gone or empty folder is refused; one with textures in Data is not."""
    assert 'gone' in TP.problem(tmp_path / 'none') and 'no "textures" folder' in TP.problem(tmp_path)
    (tmp_path / 'Data' / 'Textures').mkdir(parents=True)
    assert TP.problem(tmp_path) == ''
