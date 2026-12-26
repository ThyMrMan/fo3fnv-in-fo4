"""The old games' height maps in the alpha of FO4's shine maps, for shader mods that read depth there.

See: docs/fork/fo4_shader_mods.md#height
"""

import argparse
import io
import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from asset_convert.texture.image_transcode import encode_dds
from fo4_import.base import ba2_pack, bc7
from fo4_import.base.ba2 import Archive
from fo4_import.base.ba2_write import write_general
from fo4_import.nif import bgsm, height
from fo4_import.nif import convert_static as C
from fo4_import.nif.file import NifFile
from fo4_import.pipeline import mesh_cache, overlay as OV, work_cache
from fo4_import.pipeline.stale_files import list_path
from fo4_import.spike import statics

SIZE = 64


def _waves(size: int = SIZE, step: int = 5) -> np.ndarray:
    """A smooth uneven gray picture, 0 to 255."""
    y, x = np.mgrid[0:size, 0:size]
    return (127.5 + 127.5 * np.sin(x / step) * np.cos(y / (step + 2))).astype(np.uint8)


def _dds(rgb: np.ndarray, alpha: np.ndarray = None) -> bytes:
    """A DDS of gray or RGB `rgb`; without `alpha`, solid."""
    rgb = np.dstack([rgb] * 3) if rgb.ndim == 2 else rgb
    alpha = np.full(rgb.shape[:2], 255, np.uint8) if alpha is None else alpha
    return encode_dds(Image.fromarray(np.dstack([rgb, alpha]), 'RGBA'))


def _format(dds: bytes) -> tuple:
    """(four-CC, DXGI format or None, mip count) of `dds`."""
    four = dds[84:88]
    return four, struct.unpack_from('<I', dds, 128)[0] if four == b'DX10' else None, struct.unpack_from('<I', dds, 28)[0]


def _pixels(dds: bytes) -> np.ndarray:
    """The largest level of `dds`, RGBA integers."""
    return np.asarray(Image.open(io.BytesIO(dds)).convert('RGBA')).astype(int)


def _export(root: Path) -> Path:
    """An export of three textures with normal maps: shiny (masked, with heights), dull (no mask, with heights) and
    plain (masked, without)."""
    folder = root / 'export' / 'FalloutNV.esm' / 'textures' / 'a'
    folder.mkdir(parents=True)
    even = np.full((SIZE, SIZE, 3), 128, np.uint8)
    for name, mask in (('shiny', _waves()), ('dull', None), ('plain', _waves(step=9))):
        (folder / f'{name}.dds').write_bytes(_dds(even))
        (folder / f'{name}_n.dds').write_bytes(_dds(even, mask))
    for name in ('shiny', 'dull'):
        (folder / f'{name}_p.dds').write_bytes(_dds(_waves(SIZE // 2, 7)))
    return folder.parents[1]


@pytest.fixture
def export(tmp_path, monkeypatch) -> Path:
    """_export() with the converter's caches in `tmp_path` too."""
    monkeypatch.setattr(ba2_pack, 'STAGING_CACHE', tmp_path / 'cache')
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path / 'work')
    monkeypatch.setenv(OV.OVERLAY_ENV, '')
    return _export(tmp_path)


def _staged(data: Path, spec_path: str) -> bytes:
    """The texture `spec_path` written for `data`, packed or not."""
    files = (root / 'Textures' / spec_path.replace('\\', '/') for root in (data, ba2_pack.staging_root(data)))
    return next(path for path in files if path.is_file()).read_bytes()


def _material(export: Path, name: str) -> C.ShapeMaterial:
    """The material of a lit shape with texture `name`."""
    fnv = [f'textures\\a\\{name}.dds', f'textures\\a\\{name}_n.dds', '', '', '', '']
    return C.lit_material(fnv, {}, None, False, False, export)


def test_bc7_keeps_shine_closely_and_blue_at_zero():
    """Shine close beside an unrelated steep height, smoothness within 1, blue 0, every mip, format 98."""
    rgba = np.dstack([_waves(), np.full((SIZE, SIZE), 90, np.uint8), np.zeros((SIZE, SIZE), np.uint8), _waves(step=3)])
    dds = bc7.bc7_dds(rgba)
    assert _format(dds) == (b'DX10', bc7.BC7, 7) and len(dds) == 148 + 16 * (256 + 64 + 16 + 4 + 1 + 1 + 1)
    apart = np.abs(_pixels(dds) - rgba.astype(int))
    assert apart[..., 0].mean() < 1.5 and apart[..., 0].max() <= 12 and apart[..., 1].max() <= 1 and not apart[..., 2].any()
    assert apart[..., 3].mean() < 9


def test_bc7_of_an_even_picture_is_exact_where_it_can_be():
    """One color: every texel the same, blue 0."""
    made = _pixels(bc7.bc7_dds(np.full((8, 8, 4), (200, 90, 0, 40), np.uint8)))
    assert (made == made[0, 0]).all() and np.abs(made[0, 0] - (200, 90, 0, 40)).max() <= 1 and made[0, 0, 2] == 0


def test_a_masked_normal_maps_heights_join_its_shine_map(export, tmp_path):
    """The same path, the old map's red and green, blue 0, the height scaled up to the shine map's size."""
    spec = C.spec_map_path('textures\\a\\shiny_n.dds', 40.0)
    assert statics.stage_spec(export, tmp_path / 'data', spec, 'textures\\a\\shiny_n.dds')
    made, source = _staged(tmp_path / 'data', spec), export / 'textures' / 'a'
    old = work_cache._spec_dds((source / 'shiny_n.dds').read_bytes(), C.smoothness(40.0), None)
    heights = height.pixels((source / 'shiny_p.dds').read_bytes(), (SIZE, SIZE)).astype(int)
    assert _format(old)[0] == b'ATI2' and _format(made)[1] == bc7.BC7
    apart = np.abs(_pixels(made)[..., :2] - _pixels(old)[..., :2])
    assert apart.max() <= 6 and not _pixels(made)[..., 2].any()
    assert np.abs(_pixels(made)[..., 3] - heights).mean() < 6


def test_a_texture_without_heights_keeps_its_bytes(export, tmp_path):
    """No height map, or a flat one: the BC5 map made before."""
    source = export / 'textures' / 'a'
    old = work_cache._spec_dds((source / 'plain_n.dds').read_bytes(), C.smoothness(40.0), None)
    spec = C.spec_map_path('textures\\a\\plain_n.dds', 40.0)
    for data in (tmp_path / 'none', tmp_path / 'flat'):
        assert statics.stage_spec(export, data, spec, 'textures\\a\\plain_n.dds') and _staged(data, spec) == old
        (source / 'plain_p.dds').write_bytes(_dds(np.full((SIZE, SIZE), 128, np.uint8)))


def test_a_surface_without_shine_names_a_map_of_heights_only(export, tmp_path):
    """Shine stays off and matte; the map reads 255, 255, 0 in every mip, as the engine's white default does there."""
    made = _material(export, 'dull')
    mat, (spec, _) = made.data, made.spec
    assert spec == 'fnv\\a\\dull_p_s.dds' and C.height_only(spec)
    assert mat['textures']['smooth_spec'] == 'fnv/a/dull_p_s.dds'
    assert not mat['specular'] and mat['smoothness'] == C.MATTE
    assert statics.stage_spec(export, tmp_path / 'data', spec, 'textures\\a\\dull_n.dds')
    made = _staged(tmp_path / 'data', spec)
    assert _format(made) == (b'DXT5', None, 6)
    colors = {made[at + 8:at + 12] for at in range(128, len(made), 16)}
    assert len(colors) == 1 and (_pixels(made)[..., :3] == (255, 255, 0)).all() and np.ptp(_pixels(made)[..., 3]) > 200


def test_the_mesh_does_not_name_a_map_of_heights_only(export):
    """The .nif's texture set keeps its empty slot, so the mesh is the one built before; a shine map is named."""
    for name, named in (('dull', ''), ('shiny', 'textures\\fnv\\a\\shiny_s')):
        blocks = dict(C._lit_blocks(NifFile(), _material(export, name), 0))
        slot = blocks['BSShaderTextureSet']['textures'][C.SLOT_SPECULAR]
        assert slot.startswith(named) and bool(slot) == bool(named)


def test_a_cached_mesh_notices_a_height_map(export):
    """A height map beside a used texture counts among its files; an absent one not."""
    files = argparse.Namespace(textures=[], spec_maps={'a': ('textures\\a\\shiny_n.dds', 10.0),
                                                       'b': ('textures\\a\\plain_n.dds', 10.0)})
    assert set(mesh_cache._stamps(files, export)) == {f'textures\\a\\{n}.dds' for n in ('shiny_n', 'shiny_p', 'plain_n')}


def _built(export: Path, root: Path) -> argparse.Namespace:
    """The overlay arguments for a FalloutNV.esm built before builds kept heights: no material names a map of
    heights only."""
    plugin, ships, files = root / 'mods' / 'FNV' / 'FalloutNV.esm', [], {}
    for name in ('shiny', 'dull', 'plain'):
        shape = _material(export, name)
        mat = shape.data
        ships += [f'textures/fnv/a/{name}{end}.dds' for end in ('', '_n')]
        if mat['specular']:
            ships.append('textures/' + shape.spec[0].replace('\\', '/'))
        else:
            mat['textures']['smooth_spec'] = ''
        file = root / 'loose' / f'{name}.bgsm'
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(bgsm.write(mat))
        files[f'Materials\\fnv\\a\\{name}.bgsm'] = file
    list_path(plugin).parent.mkdir(parents=True)
    plugin.write_bytes(b'x')
    list_path(plugin).write_text('\n'.join(ships), encoding='utf-8')
    write_general(files, plugin.parent / 'FalloutNV - Main.ba2')
    return argparse.Namespace(out=root / 'mods' / 'heights', name='heights', built=[plugin], mods=[], workers=1,
                              export_root=export.parent, resources=None, height_maps=True)


def test_the_height_maps_of_a_built_game_are_an_overlay(export, tmp_path):
    """--height-maps packs the one shine map and the one new map with its material, and nothing else."""
    args = _built(export, tmp_path)
    OV.overlay(args, tmp_path / 'unpacked')
    shine = C.spec_map_path('textures\\a\\shiny_n.dds', 0.0)
    assert set(Archive(args.out / 'heights - Textures.ba2').entries) == {
        f'textures\\{shine}', 'textures\\fnv\\a\\dull_p_s.dds'}
    main = Archive(args.out / 'heights - Main.ba2')
    assert [n for n in main.entries if n.endswith('.bgsm')] == ['materials\\fnv\\a\\dull.bgsm']
    mat = bgsm.read(main.read('materials\\fnv\\a\\dull.bgsm'))
    assert mat['textures']['smooth_spec'] == 'fnv/a/dull_p_s.dds' and not mat['specular']


def test_a_packs_height_map_reaches_the_shine_map(export, tmp_path):
    """A pack with only a height map for a masked texture remakes that texture's shine map, with the pack's heights."""
    args = _built(export, tmp_path)
    args.height_maps, args.mods = False, [tmp_path / 'pack']
    (tmp_path / 'pack' / 'textures' / 'a').mkdir(parents=True)
    heights = _waves(SIZE, 11)
    (tmp_path / 'pack' / 'textures' / 'a' / 'plain_p.dds').write_bytes(_dds(heights))
    OV.overlay(args, tmp_path / 'unpacked')
    spec = C.spec_map_path('textures\\a\\plain_n.dds', 0.0)
    assert set(Archive(args.out / 'heights - Textures.ba2').entries) == {f'textures\\{spec}'}
    assert np.abs(_pixels(_staged(args.out, spec))[..., 3] - heights.astype(int)).mean() < 6


def _ground(export: Path, args: argparse.Namespace, *names: str) -> list:
    """Textures `names` made ground of the built game (an LTEX each); their shine maps, which it ships."""
    records = [f'---RECORD_BEGIN---\nSignature=LTEX\nFormID=0000010{i}\nICON=a\\\\{name}.dds\nSNAM.Specular=30\n'
               '---RECORD_END---\n' for i, name in enumerate(names)]
    (export / 'LTEX.txt').write_text('\n'.join(records), encoding='utf-8')
    specs = [C.spec_map_path(f'textures\\a\\{name}_n.dds', 30.0) for name in names]
    with list_path(args.built[0]).open('a', encoding='utf-8') as f:
        f.write(''.join('\ntextures/' + spec.replace('\\', '/') for spec in specs))
    return specs


def test_remade_ground_stays_dim(export, tmp_path):
    """Ground shares a texture with a DXT1 normal map: its remade shine map keeps the dim red the build gave it."""
    args, source = _built(export, tmp_path), export / 'textures' / 'a' / 'dull_n.dds'
    assert source.read_bytes()[84:88] == b'DXT1'
    ground, = _ground(export, args, 'dull')
    OV.overlay(args, tmp_path / 'unpacked')
    assert np.abs(_pixels(_staged(args.out, ground))[..., 0] - statics.ground_red(source)).max() <= 1


def test_a_packs_plain_normal_map_leaves_ground_dim(export, tmp_path):
    """A pack's DXT1 normal map gives ground the build's dim red, whether the game's own had a mask or not; the shine
    map a mesh has of the same texture is made as before."""
    args = _built(export, tmp_path)
    args.height_maps, args.mods = False, [tmp_path / 'pack']
    dull, plain = _ground(export, args, 'dull', 'plain')
    folder = tmp_path / 'pack' / 'textures' / 'a'
    folder.mkdir(parents=True)
    for name in ('dull', 'plain'):
        (folder / f'{name}_n.dds').write_bytes(_dds(np.full((SIZE, SIZE, 3), 120, np.uint8)))
    OV.overlay(args, tmp_path / 'unpacked')
    red = statics.ground_red(folder / 'dull_n.dds')
    for spec in (dull, plain):
        assert np.abs(_pixels(_staged(args.out, spec))[..., 0] - red).max() <= 1
    mesh = C.spec_map_path('textures\\a\\plain_n.dds', 0.0)
    assert _pixels(_staged(args.out, mesh))[..., 0].min() > 200
