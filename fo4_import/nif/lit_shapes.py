"""Which part of an FNV mesh is lit: a lamp's bulb, a sign's face, not the shadow card behind it.

A surface FNV lights glows when its emissive colour does (metlight01b's bulb; metlight01, the same lamp switched
off, has none) or when it takes its glow from the reference (external emittance). An unlit surface glows unless it
only darkens: a multiplied card, or one whose brightest vertex is near black.

See: docs/fork/fo4_look.md#fixture-lights
"""

import numpy as np

from fo4_import.nif.convert_static import NifFormat, multiplies
from fo4_import.nif.fnv_file import read

#: The least emissive (or vertex) colour that shows as lit: shadow cards stay at or under 0.1, lit signs start at 0.26.
GLOW_MIN = 0.2
#: The largest middle dimension of a fixture's body: half of a 256 room kit tile, so a wall with a lamp is none.
BODY_MAX = 128.0


def _properties(geom) -> dict:
    """Shape `geom`'s properties by type name."""
    return {type(p).__name__: p for p in geom.get_properties()}


def _blended(props: dict) -> bool:
    """Whether a shape's NiAlphaProperty blends."""
    alpha = props.get('NiAlphaProperty')
    return alpha is not None and bool(alpha.flags & 1)


def _brightest(geom) -> float:
    """The largest vertex colour channel of `geom`; 1 without vertex colours."""
    colors = geom.data.vertex_colors if geom.data.has_vertex_colors else ()
    return max((max(c.r, c.g, c.b) for c in colors), default=1.0)


def glows(geom, props: dict) -> bool:
    """Whether FNV shape `geom` (its `props` by type name) shows as lit."""
    if 'BSShaderNoLightingProperty' in props:
        return not multiplies(props.get('NiAlphaProperty')) and _brightest(geom) >= GLOW_MIN
    shader, material = props.get('BSShaderPPLightingProperty'), props.get('NiMaterialProperty')
    if shader is None:
        return False
    color = max((material.emissive_color.r, material.emissive_color.g, material.emissive_color.b)) if material else 0.0
    return bool(shader.shader_flags.sf_external_emittance) or color * float(getattr(material, 'emit_multi', 1.0)) >= GLOW_MIN


def _corners(geom, root) -> np.ndarray:
    """The (low, high) corners of shape `geom` in `root`'s space."""
    points = np.array([(v.x, v.y, v.z, 1.0) for v in geom.data.vertices]) @ np.array(geom.get_transform(root).as_list())
    return np.array([points[:, :3].min(0), points[:, :3].max(0)])


def _bounds(boxes: list) -> tuple:
    """(low, high) corners around `boxes`."""
    return np.min([b[0] for b in boxes], 0), np.max([b[1] for b in boxes], 0)


def lit_box(path) -> 'tuple | None':
    """(low, high) corners of the lit shapes of the FNV mesh at `path`; None when it is no lit fixture: nothing
    glows, it has no solid body (a light ray, a flame), or its body is a room piece's size (BODY_MAX)."""
    body, lit = [], []
    for root in (r for r in read(path).roots if isinstance(r, NifFormat.NiAVObject)):
        for geom in root.tree():
            if not isinstance(geom, NifFormat.NiTriBasedGeom) or geom.flags & 1 or geom.data is None \
                    or not geom.data.num_vertices or geom.name.lower().startswith(b'editormarker'):
                continue
            props, box = _properties(geom), _corners(geom, root)
            solid = 'BSShaderPPLightingProperty' in props and not _blended(props)
            body += [box] * solid
            lit += [box] * glows(geom, props)
    if not body or not lit or sorted(np.subtract(*_bounds(body)[::-1]))[1] > BODY_MAX:
        return None
    return _bounds(lit)
