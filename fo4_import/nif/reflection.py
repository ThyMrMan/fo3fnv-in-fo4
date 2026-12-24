"""FNV environment maps as Fallout 4's: which cubemap, and how strongly it shows.

FNV adds cubemap x mask x scale (the mask its own texture, else the normal
map's alpha). FO4 masks a reflection by the specular map: its weight is
3 x specular x sqrt(smoothness - 0.3) x scale. The same specular lights the
sun's highlight, which FNV masks by the normal map's alpha alone.

See: docs/fork/fo4_pipeline.md#reflections
"""

import io
import math
from pathlib import Path

import numpy as np
from PIL import Image
from pyffi.formats.nif import NifFormat

#: The environment map's and its mask's slots in an FNV texture set; FO4's own env map slot is the same.
ENV_SLOT, MASK_SLOT = 4, 5
#: Lighting shader flags1 Environment_Mapping, as every vanilla env-mapped shape carries it.
ENV_FLAG = 0x80
#: Fallout 4's cubemaps, under textures, and the ones it ships by FNV's own names.
CUBEMAPS, SHARED_NAMES = 'shared/cubemaps', frozenset({'bronze_e', 'chrome_e', 'shinybright_e', 'shinydull_e'})
#: The cubemap of an FNV one FO4 does not ship: vanilla's commonest (1,309 of 2,763 materials naming one).
DEFAULT_CUBEMAP = 'mipblur_defaultoutside1'
#: FO4's composite shader: the gain on specular, and the smoothness a reflection starts at.
SHADER_GAIN, SMOOTH_START = 3.0, 0.3
#: The largest scale in Fallout4.esm's materials.
MAX_SCALE = 10.0
#: The side two masks are compared at (highlight).
COMPARED = 64


def cubemap(fnv_env: str) -> str:
    """The FO4 cubemap of FNV's `fnv_env`: the same name, else the default."""
    name = fnv_env.replace('/', '\\').rsplit('\\', 1)[-1].lower().removesuffix('.dds')
    return f'{CUBEMAPS}/{name if name in SHARED_NAMES else DEFAULT_CUBEMAP}.dds'


def strength(fnv_scale: float, specular: float, smooth: float) -> float:
    """The env scale giving a mask x `specular` map FNV's mask x `fnv_scale`."""
    return min(MAX_SCALE, fnv_scale / (SHADER_GAIN * specular * math.sqrt(smooth - SMOOTH_START)))


def _channel(dds: bytes, channel: int) -> np.ndarray:
    """A DDS's `channel` (0-1) at COMPARED square."""
    image = Image.open(io.BytesIO(dds)).convert('RGBA').getchannel(channel)
    return np.asarray(image.resize((COMPARED, COMPARED)), np.float64) / 255


def highlight(normal_dds: 'bytes | None', mask_dds: bytes) -> float:
    """The factor (0-1) taking an environment mask's red nearest FNV's own highlight mask, the normal map's alpha
    (least squares); 0 without `normal_dds`, a map FNV draws no highlight from."""
    if normal_dds is None:
        return 0.0
    alpha, mask = _channel(normal_dds, 3), _channel(mask_dds, 0)
    return min(1.0, float((alpha * mask).sum() / max((mask * mask).sum(), 1e-6)))


def shared_strength(fnv_scale: float, specular: float, smooth: float, wanted: float) -> tuple:
    """(specular_mult, env scale) for a highlight of `wanted` (highlight) times mask.
    See: docs/fork/fo4_pipeline.md#reflections
    """
    full = fnv_scale / (SHADER_GAIN * specular * math.sqrt(smooth - SMOOTH_START))
    share = min(1.0, max(wanted, full / MAX_SCALE))
    return share, strength(fnv_scale, specular * share, smooth)


def without_distant(data, path) -> None:
    """Turn environment mapping off on the opaque shapes of FNV mesh `data` when `path` is a distant (`_lod`) one,
    as no vanilla LOD material has it."""
    if not Path(path).stem.lower().endswith('_lod'):
        return
    for geom in (b for b in data.blocks if isinstance(b, NifFormat.NiTriBasedGeom)):
        props = geom.get_properties()
        if not any(isinstance(p, NifFormat.NiAlphaProperty) and p.flags & 1 for p in props):
            for shader in (p for p in props if isinstance(p, NifFormat.BSShaderPPLightingProperty)):
                shader.shader_flags.sf_environment_mapping = 0
