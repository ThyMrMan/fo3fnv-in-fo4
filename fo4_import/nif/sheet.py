"""A Fallout 4 mesh of one still shape made from points: a tree card, a loading screen's picture."""

import numpy as np

from fo4_import.nif.blocks import NONE
from fo4_import.nif.convert_static import IDENTITY, NODE_FLAGS, Converted, ShapeMaterial, emit
from fo4_import.nif.file import NifFile


def sheet(name: str, points: tuple, tris: np.ndarray, material: ShapeMaterial) -> Converted:
    """The mesh `name` of triangles `tris` over `points` (positions, UVs, normals) with `material`."""
    nif = NifFile()
    out = Converted(nif)
    root = {'name': nif.string(name), 'extra': [], 'controller': NONE, 'flags': NODE_FLAGS,
            'translation': (0.0, 0.0, 0.0), 'rotation': IDENTITY, 'scale': 1.0, 'collision': NONE, 'children': [1]}
    nif.blocks.append(('NiNode', root))
    emit(nif, f'{name}:0', (*points, None, None), tris, material, out)
    return out
