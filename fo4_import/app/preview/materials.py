"""What a part looks like: its diffuse, normal and specular maps and alpha, from its material file or texture set.

A lit part's BGSM (fo4_import.nif.bgsm) names its maps (diffuse, normal, smooth_spec) and its alpha test, blend
and two-sidedness; without one, the NIF's texture set is used (slot 0 diffuse, 1 normal, 7 specular). An effect
part's BGEM (fo4_import.nif.bgem) names a base and a normal map. Files come through fo4_import.app.files; maps
are decoded by Pillow (BC1-BC7) and scaled down to MAX_SIZE for the preview,
palettes kept whole: each of their rows is a color.

See: docs/fork/fo4_gui.md#preview
"""

import io
import struct
from dataclasses import dataclass, replace

import numpy as np
from PIL import Image

from fo4_import.app.files import key
from fo4_import.face.skin_tint import tinted
from fo4_import.nif import bgem, bgsm

#: Longest side of a preview texture.
MAX_SIZE = 1024
#: Texture set slots of the diffuse, normal, glow (a hair's flow), palette and specular (smoothness) maps.
SET_DIFFUSE, SET_NORMAL, SET_GLOW, SET_PALETTE, SET_SPECULAR = 0, 1, 2, 3, 7
MATERIAL_SUFFIXES = ('.bgsm', '.bgem')


@dataclass
class Texture:
    """A decoded map: width, height and RGBA bytes."""
    width: int
    height: int
    rgba: bytes


@dataclass
class Surface:
    """A part's maps (None where missing), alpha (test threshold, -1 off; blending; two-sided), for a
    greyscale-to-palette material its palette and the palette row (the material's greyscale scale), whether it is
    blended in linear light, as Fallout 4 does, not in the colors as stored, as FNV does, and a hair material's flow map."""
    diffuse: 'Texture | None'
    normal: 'Texture | None'
    specular: 'Texture | None'
    alpha_test: int
    blend: bool
    two_sided: bool
    palette: 'Texture | None' = None
    palette_row: float = 0.0
    linear: bool = False
    flow: 'Texture | None' = None


class Materials:
    """Surfaces of parts, each file read and each texture decoded once, through `files`."""

    def __init__(self, files, largest: int = MAX_SIZE):
        """Read through `files` (app.files.Files), no texture side over `largest`."""
        self.files, self.largest, self.images, self.materials = files, largest, {}, {}

    def diffuse_path(self, part) -> str:
        """The Data path of a scene Part's color texture, '' for none."""
        named = self._sources(part)[0][0]
        return named and texture_path(named)

    def surface(self, part) -> Surface:
        """The Surface of a scene Part."""
        paths, alpha_test, blend, two_sided = self._sources(part)
        made = Surface(*(self.texture(p) for p in paths), alpha_test, blend, two_sided, linear=blend)
        material = self._material(part.material)
        if material and material.get('grayscale_to_palette') and material['textures'].get('greyscale'):
            made.palette = self.texture(material['textures']['greyscale'], whole=True)
            made.palette_row = float(material.get('grayscale_scale', 0.0))
        if material and material.get('hair') and material.get('glowmap'):
            made.flow = self.texture(material['textures']['glow'])
        return made if material else self._shaded(part, made)

    def _shaded(self, part, made: Surface) -> Surface:
        """`made` with what a part of no material file (a FaceGen head's) has in its shader: palette, hair flow, skin tint."""
        if part.palette_row is not None and len(part.textures) > SET_PALETTE:
            made.palette, made.palette_row = self.texture(part.textures[SET_PALETTE], whole=True), part.palette_row
        if part.flow:
            made.flow = self.texture(part.textures[SET_GLOW])
        if part.tint and made.diffuse:
            made.diffuse = skin(made.diffuse, part.tint)
        return made

    def _sources(self, part) -> tuple:
        """((diffuse, normal, specular) texture paths, alpha test, blend, two-sided) of `part`."""
        material = self._material(part.material)
        if material is None:
            slots = part.textures + [''] * (SET_SPECULAR + 1)
            maps = (slots[0], slots[1], '') if part.effect else (slots[SET_DIFFUSE], slots[SET_NORMAL],
                                                                 slots[SET_SPECULAR])
            return maps, part.alpha_test, part.blend, part.two_sided
        textures = material['textures']
        maps = (textures['base'], textures['normal'], '') if 'base' in textures else (
            textures['diffuse'], textures['normal'], textures['smooth_spec'] if material['specular'] else '')
        test = material['alpha_test_ref'] if material['alpha_test'] else -1
        return maps, test, bool(material['alpha_blend']), bool(material['two_sided'])

    def _material(self, name: str) -> 'dict | None':
        """The BGSM or BGEM a shader names, read once; None for none or one not found or not parsed."""
        if not name.lower().endswith(MATERIAL_SUFFIXES):
            return None
        path = key(name)
        path = path if path.startswith('materials\\') else f'materials\\{path}'
        if path not in self.materials:
            self.materials[path] = _parsed(name, self.files.read(path))
        return self.materials[path]

    def texture(self, path: str, whole: bool = False) -> 'Texture | None':
        """The map at `path` (with or without `textures\\`), decoded and, unless `whole`, scaled once; None if
        missing or unreadable."""
        if not path:
            return None
        wanted = texture_path(path)
        if wanted not in self.images:
            self.images[wanted] = decode(self.files.read(wanted), whole, self.largest)
        return self.images[wanted]


def texture_path(path: str) -> str:
    """The Data path of texture `path`, given with or without `textures\\`."""
    return key(path) if key(path).startswith('textures\\') else f'textures\\{key(path)}'


def skin(texture: Texture, tint: tuple) -> Texture:
    """`texture` as the game draws it under skin tint `tint` (skin_tint.tinted)."""
    rgba = np.frombuffer(texture.rgba, np.uint8).reshape(-1, 4).copy()
    rgba[:, :3] = np.clip(np.rint(tinted(rgba[:, :3], tint[:3])), 0, 255)
    return replace(texture, rgba=rgba.tobytes())


def _parsed(name: str, raw: 'bytes | None') -> 'dict | None':
    """Material file bytes read as a BGEM or BGSM; None when missing or unreadable (reported)."""
    if raw is None:
        return None
    try:
        return (bgem if raw[:4] == bgem.MAGIC else bgsm).read(raw)
    except (ValueError, KeyError, IndexError, UnicodeDecodeError, struct.error) as error:
        print(f'preview: material {name} not read ({error})')
        return None


def decode(raw: 'bytes | None', whole: bool = False, largest: int = MAX_SIZE) -> 'Texture | None':
    """A DDS (or any image Pillow reads) as an RGBA Texture, no side over `largest` unless `whole`; None if it does
    not decode."""
    if not raw:
        return None
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
    except (OSError, ValueError, NotImplementedError):
        return None
    image = image.convert('RGBA')
    if not whole:
        image.thumbnail((largest, largest))
    return Texture(image.width, image.height, image.tobytes())
