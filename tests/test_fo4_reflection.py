"""FNV environment maps as FO4's: the specular map holds FNV's mask, the scale makes FO4's weight FNV's mask x scale.

See: docs/fork/fo4_pipeline.md#reflections
"""
import io
import math
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from fo4_import.base import source_fault
from fo4_import.nif import bgsm
from fo4_import.nif import convert_static as C
from fo4_import.nif import file as F
from fo4_import.nif import reflection as R
from fo4_import.nif.blocks import SHADER_ENVMAP
from fo4_import.pipeline import overlay, work_cache
from fo4_import.spike import statics

FNV = ['textures\\metal\\car.dds', 'textures\\metal\\car_n.dds', '', '', 'textures\\effects\\Chrome_E.dds',
       'textures\\metal\\car_m.dds']


def _write(root, rel: str, rgba: np.ndarray, pixels: str = 'DXT5') -> None:
    """An RGBA array as a DDS file of format `pixels` under `root`."""
    path = root / rel.replace('\\', '/')
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba.astype(np.uint8), 'RGBA').save(path, 'DDS', pixel_format=pixels)


def _export(root, mask: bool = True, alpha: bool = True):
    """An export folder with FNV's three textures: a mask red of 128, a normal alpha ramp of 40 to 100."""
    normal = np.full((16, 16, 4), 128)
    normal[..., 3] = np.linspace(40, 100, 16)[:, None] if alpha else 255
    _write(root, FNV[0], np.full((16, 16, 4), 255))
    _write(root, FNV[1], normal, 'DXT5' if alpha else 'DXT1')
    if mask:
        _write(root, FNV[5], np.stack([np.full((16, 32), v) for v in (128, 10, 10, 255)], axis=-1))
    return root


def _props(scale: float = 1.0, glossiness: float = 60.0, on: bool = True) -> dict:
    """An FNV lit shape's properties: environment mapping `on` at `scale`."""
    flags = SimpleNamespace(sf_environment_mapping=int(on), sf_specular=1)
    return {'BSShaderPPLightingProperty': SimpleNamespace(shader_flags=flags, environment_map_scale=scale),
            'NiMaterialProperty': SimpleNamespace(glossiness=glossiness, specular_color=None, emissive_color=None)}


def _material(root, fnv=FNV, **props) -> C.ShapeMaterial:
    """lit_material of `fnv` under _props."""
    return C.lit_material(list(fnv), _props(**props), None, False, False, root)


def _weight(mat: dict, red: float) -> float:
    """FO4's reflection weight of BGSM `mat` where its FNV mask is `red` (0-1)."""
    smooth = C.smoothness(C.spec_glossiness(mat['textures']['smooth_spec']))
    return 3 * red * mat['specular_mult'] * C.specular_scale(smooth) * math.sqrt(smooth - 0.3) * mat['env_mask_scale']


@pytest.mark.parametrize('glossiness', [10.0, 30.0, 80.0])
@pytest.mark.parametrize('scale', [0.5, 1.0, 1.2])
def test_the_weight_is_fnvs_mask_times_scale(tmp_path, glossiness, scale):
    """At any glossiness FO4's shader gives a half-bright mask FNV's 0.5 x scale."""
    mat = _material(_export(tmp_path), glossiness=glossiness, scale=scale).data
    assert mat['env_mapping'] and mat['textures']['envmap'] == 'shared/cubemaps/chrome_e.dds'
    assert _weight(mat, 0.5) == pytest.approx(0.5 * scale, rel=0.02)


@pytest.mark.parametrize('alpha, expected', [(0.1, 0.2), (0.4, 0.8), (0.9, 1.0), (None, 0.0)])
def test_the_highlight_is_the_normal_maps(alpha, expected):
    """Of a half-bright mask: the factor taking it to the normal map's alpha, never over 1; none without a map."""
    def dds(value: int, slot: int) -> bytes:
        """A DXT5 of `value` in channel `slot`."""
        pixels, out = np.zeros((16, 16, 4), np.uint8), io.BytesIO()
        pixels[..., slot] = value
        Image.fromarray(pixels, 'RGBA').save(out, 'DDS', pixel_format='DXT5')
        return out.getvalue()
    assert R.highlight(None if alpha is None else dds(round(alpha * 255), 3), dds(128, 0)) == pytest.approx(expected, abs=0.04)


def test_a_weaker_highlight_leaves_the_reflection_alone():
    """The env scale takes back what the specular multiplier gives up, as far as the largest scale allows."""
    specular, smooth = C.specular_scale(0.4), 0.4
    full = R.strength(1.0, specular, smooth)
    assert R.shared_strength(1.0, specular, smooth, 1.0) == (1.0, pytest.approx(full))
    assert R.shared_strength(1.0, specular, smooth, 0.5) == (0.5, pytest.approx(2 * full))
    assert R.shared_strength(1.0, specular, smooth, 0.0) == (pytest.approx(full / 10), pytest.approx(10.0))


def test_a_glowing_shape_keeps_its_glow_and_does_not_reflect(tmp_path):
    """FO4 makes an env-mapped material without its glow map, so its emission would cover the whole shape."""
    root, glowing = _export(tmp_path), [*FNV[:2], 'textures\\metal\\car_g.dds', *FNV[3:]]
    props = _props()
    props['BSShaderPPLightingProperty'].shader_flags.sf_external_emittance = 1
    props['NiMaterialProperty'].emissive_color = SimpleNamespace(r=1.0, g=1.0, b=1.0)
    lit = C.lit_material(glowing, props, None, False, False, root).data
    assert lit['glowmap'] and not lit['env_mapping'] and not lit['textures']['envmap'] and lit['specular_mult'] == 1.0


def test_the_mask_texture_wins_over_the_normal_maps_alpha(tmp_path):
    """Slot 5's red makes the specular map; without that file, the normal map's alpha."""
    made = _material(_export(tmp_path / 'a'))
    assert made.spec[1][0] == FNV[5] and '_m_env_s' in made.spec[0] and C.spec_channel(made.spec[0]) == 0
    made = _material(_export(tmp_path / 'b', mask=False))
    assert made.spec[1][0] == FNV[1] and '_env' not in made.spec[0] and C.spec_channel(made.spec[0]) == 3


def test_no_mask_reflects_evenly(tmp_path):
    """Without a mask file or a normal map alpha, FNV reflects at full: no map, the material's own values."""
    made = _material(_export(tmp_path, mask=False, alpha=False))
    mat = made.data
    assert made.spec is None and mat['specular'] and not mat['textures']['smooth_spec']
    assert mat['smoothness'] == pytest.approx(C.smoothness(60.0))
    weight = 3 * mat['specular_mult'] * math.sqrt(mat['smoothness'] - 0.3) * mat['env_mask_scale']
    assert weight == pytest.approx(1.0, rel=0.02)


def test_specular_off_is_matte_and_a_specular_map_undoes_it(tmp_path):
    """No mask in the normal map: specular off at MATTE; a reflection's own map brings back 1.0, as the map holds it."""
    plain = _material(_export(tmp_path / 'a', mask=False, alpha=False), on=False)
    assert plain.spec is None and not plain.data['specular'] and plain.data['smoothness'] == C.MATTE
    masked = _material(_export(tmp_path / 'b', alpha=False)).data
    assert masked['specular'] and masked['textures']['smooth_spec'] and masked['smoothness'] == 1.0
    assert _material(_export(tmp_path / 'c'), on=False).data['smoothness'] == 1.0


def test_no_files_no_reflection(tmp_path):
    """A normal map the export lacks says nothing of the strength: no reflection."""
    root = _export(tmp_path, mask=False)
    (root / 'textures/metal/car_n.dds').unlink()
    assert not _material(root).data['env_mapping']


def test_a_shape_without_the_flag_is_untouched(tmp_path):
    """An environment map listed but switched off changes nothing."""
    made = _material(_export(tmp_path), on=False)
    assert not made.data['env_mapping'] and not made.data['textures']['envmap'] and '_e' not in made.path[-13:]


def test_unknown_cubemaps_and_strong_scales_stay_in_vanillas_range():
    """A cubemap FO4 lacks takes the default; a scale stops at vanilla's largest."""
    assert R.cubemap('textures\\effects\\offrefl01.dds') == f'shared/cubemaps/{R.DEFAULT_CUBEMAP}.dds'
    assert R.strength(10.0, C.specular_scale(0.6), 0.6) == R.MAX_SCALE


def test_materials_that_reflect_differently_have_their_own_paths(tmp_path):
    """The scale and cubemap name the material, and the name survives the file's 32-bit floats."""
    root = _export(tmp_path)
    one, two = _material(root), _material(root, scale=1.2)
    other = _material(root, fnv=[*FNV[:4], 'textures\\effects\\bronze_e.dds', FNV[5]])
    assert len({one.path, two.path, other.path}) == 3
    assert C.lit_tags(bgsm.read(bgsm.write(two.data))) == C.lit_tags(two.data)


def test_the_shader_block_is_vanillas_environment_kind(tmp_path):
    """Type 1, flag 0x80, the cubemap in slot 4 and the scale."""
    made, nif = _material(_export(tmp_path)), F.NifFile()
    blocks = dict(C._lit_blocks(nif, made, 0))
    shader, slots = blocks['BSLightingShaderProperty'], blocks['BSShaderTextureSet']['textures']
    assert shader['shader_type'] == SHADER_ENVMAP and shader['flags1'] == 0x80400281
    assert slots[4].lower() == 'textures\\shared\\cubemaps\\chrome_e.dds'
    assert shader['envmap'][0] == made.data['env_mask_scale']


def test_a_masks_specular_map_reads_red_and_is_square(tmp_path):
    """A 32x16 mask's red (128), not its alpha, at the highlight's energy, on a square map."""
    source = (_export(tmp_path) / FNV[5].replace('\\', '/')).read_bytes()
    image = C.spec_image(source, 0.5, 0)
    assert image[0, 0, 0] == pytest.approx(128 * C.specular_scale(0.5), abs=1)
    assert Image.open(io.BytesIO(work_cache._spec_dds(source, 0.5, None, 0))).size == (32, 32)


def test_an_overlay_derives_a_masks_map_from_the_mask(tmp_path, monkeypatch):
    """A replacer's mask remakes the shipped `_env_s` map, its normal map the `_s` one."""
    made = []
    monkeypatch.setattr(overlay, 'copy_texture', lambda *a: 0)
    monkeypatch.setattr(overlay, 'write_later', lambda *a: None)
    monkeypatch.setattr(overlay, 'stage_spec', lambda _, data, target, source, red: made.append((target, source)) or 1)
    ships = {'textures/fnv/metal/car_m_env_s_g60.dds', 'textures/fnv/metal/car_s.dds'}
    overlay.textures(_export(tmp_path), tmp_path, ships, {'metal/car_m.dds', 'metal/car_n.dds'}, 1)
    assert sorted(made) == [('fnv\\metal\\car_m_env_s_g60.dds', 'textures\\metal\\car_m.dds'),
                            ('fnv\\metal\\car_s.dds', 'textures\\metal\\car_n.dds')]


def test_a_swap_without_a_mask_stops_reflecting(tmp_path):
    """An outfit swap whose normal map has no mask drops the reflection with the specular."""
    root, mat = _export(tmp_path), _material(_export(tmp_path)).data
    Image.fromarray(np.full((16, 16, 3), 128, np.uint8), 'RGB').save(root / 'textures/metal/plain_n.dds', 'DDS')
    statics._swapped_spec(root, tmp_path / 'data', mat, 'textures\\metal\\plain_n.dds')
    assert not mat['env_mapping'] and not mat['textures']['envmap'] and not mat['specular']
    assert mat['smoothness'] == C.MATTE and not mat['textures']['smooth_spec']


def test_a_swap_with_a_missing_normal_map_keeps_the_materials_own(tmp_path, monkeypatch):
    """The Long 15's dev shirt names a normal map it does not ship: the diffuse swaps, the fault counts."""
    monkeypatch.setattr(source_fault, 'FAULTS', {})
    root, data, mat = _export(tmp_path), tmp_path / 'data', _material(_export(tmp_path)).data
    own = data / 'Materials' / 'fnv' / 'own.bgsm'
    own.parent.mkdir(parents=True)
    own.write_bytes(bgsm.write(mat))
    Image.fromarray(np.full((16, 16, 3), 128, np.uint8), 'RGB').save(root / 'textures/metal/shirt.dds', 'DDS')
    made = statics.swapped_material(root, data, 'materials\\fnv\\own.bgsm',
                                    ('textures\\metal\\shirt.dds', 'textures\\metal\\gone_n.dds'))
    new = bgsm.read(statics._material_file(data, made).read_bytes())['textures']
    assert 'shirt' in new['diffuse'] and new['normal'] == mat['textures']['normal']
    assert new['smooth_spec'] == mat['textures']['smooth_spec'] and len(source_fault.FAULTS) == 1


def test_distant_meshes_do_not_reflect():
    """An opaque shape of a `_lod` mesh loses the flag; the same shape in a near mesh keeps it."""
    N = R.NifFormat
    data, shape, shader = N.Data(version=0x14020007, user_version=11), N.NiTriShape(), N.BSShaderPPLightingProperty()
    shader.shader_flags.sf_environment_mapping = 1
    shape.add_property(shader)
    data.blocks = [shape, shader]
    R.without_distant(data, 'meshes/lucky38.nif')
    assert shader.shader_flags.sf_environment_mapping
    R.without_distant(data, 'meshes/Lucky38_LOD.nif')
    assert not shader.shader_flags.sf_environment_mapping
