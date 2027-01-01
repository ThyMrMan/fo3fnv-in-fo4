"""An FNV mesh with other texture sets on its shapes, as a record's alternate textures show it.

A look is ((shape index, textures or None), ...): six FNV texture paths in a
mesh's slot order, or None for a shape the record hides.

See: docs/fork/fo4_pipeline.md#texture-looks
"""

import copy
import hashlib

from fo4_import.nif.fnv_schema import klass
from pyffi.formats.nif import NifFormat

#: The flag of a node or shape FNV does not draw.
HIDDEN = 0x1


def look_tag(look: tuple) -> str:
    """What a mesh's file name takes for `look`: '' for none."""
    return f'_look{hashlib.sha1(repr(look).encode()).hexdigest()[:8]}' if look else ''


def drawn_shapes(node):
    """The geometry under `node` in the engine's order, which shape indices count."""
    for child in node.children:
        if isinstance(child, NifFormat.NiNode):
            yield from drawn_shapes(child)
        elif isinstance(child, NifFormat.NiGeometry):
            yield child


def with_look(data, look: tuple):
    """Mesh `data` with `look` put on it: a lit shape draws the texture set alone, on its own copy of a shader other
    shapes may share; an unlit one keeps its texture, as in FNV. A mesh only pyffi reads keeps its own look."""
    shapes = list(drawn_shapes(data.roots[0])) if look and not isinstance(data, NifFormat.Data) else []
    for index, textures in look:
        geom = shapes[index] if index < len(shapes) else None
        if geom is not None and textures is None:
            geom.flags |= HIDDEN
        elif geom is not None:
            geom.properties = [_retextured(p, textures) if isinstance(p, NifFormat.BSShaderPPLightingProperty) else p
                               for p in geom.properties]
    return data


def _retextured(shader, textures: tuple):
    """A copy of lit FNV `shader` (fnv_schema's) with `textures`."""
    own, own_set = copy.copy(shader), klass('BSShaderTextureSet')()
    own_set.textures = [path.encode('cp1252') for path in textures]
    own.texture_set = own_set
    return own
