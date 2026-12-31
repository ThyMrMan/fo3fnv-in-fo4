"""A ground model for an FNV armor that has none, from its worn mesh.

The worn mesh converted as a static (its bind pose), less the dismemberment
caps, bare skin and Pip-Boy wrist it carries, stands on the origin. Its
collision is a convex box around it on the body settings of an FNV armor
ground mesh both games ship (most of FNV's 177 share them: clutter layer, box
inertia, friction 0.5, restitution 0.4); its mass properties come from the box.

See: docs/fork/fo4_replacements.md#ground-models
"""

import itertools
from pathlib import Path

import numpy as np

from fo4_import.nif import file as nif_file
from fo4_import.nif import fnv_file
from fo4_import.nif.blocks import NONE
from fo4_import.nif.collision import convex_collision
from fo4_import.nif.convert_static import BSX_ARTICULATED, BSX_DYNAMIC, BSX_HAVOK, NifFormat
from fo4_import.nif.elric import without_havok, without_shapes
from fo4_import.nif.outfit import PIPBOY_ON, fnv_nif, fnv_skin, is_cap, is_skin
from fo4_import.nif.terminal import placed_bounds

#: The FNV and FO3 ground mesh whose body settings a made one takes.
BODY_TEMPLATE = Path('armor') / 'raiderarmor04' / 'hatgo.nif'
#: An FNV body's waist and chest heights and half its width: skin inside them is a bare torso.
WAIST, CHEST, HALF_WIDTH = 78.0, 92.0, 9.0
#: A dropped item's BSXFlags.
BSX = BSX_HAVOK | BSX_DYNAMIC | BSX_ARTICULATED


def body_template(path: Path):
    """The collision object of the FNV mesh at `path`."""
    return next(b for b in fnv_file.read(path).blocks if isinstance(b, NifFormat.bhkCollisionObject))


def not_worn(path: Path, skin: bool = True) -> frozenset:
    """Names of the shapes of the FNV worn mesh at `path` that are no part of the piece: caps, the Pip-Boy wrist and
    (`skin`) the wearer's skin, unless the whole piece is skin."""
    geoms = [g for g in fnv_nif(path).tree() if isinstance(g, NifFormat.NiTriBasedGeom)]
    caps = {g.name for g in geoms if g.skin_instance and is_cap(g) or g.name.lower().startswith(PIPBOY_ON)}
    bare = {g.name for g in geoms if skin and is_skin(g)}
    kept = {g.name for g in geoms} - caps - bare
    return frozenset(name.decode('cp1252') for name in (caps | bare if kept else caps))


def bares_torso(path: Path) -> bool:
    """Whether the FNV worn mesh at `path` shows skin between the waist and the chest (WAIST, CHEST, HALF_WIDTH)."""
    root = fnv_nif(path)
    skins = [fnv_skin(g, root)[0] for g in root.tree()
             if isinstance(g, NifFormat.NiTriBasedGeom) and is_skin(g) and not is_cap(g)]
    across, _, up = np.vstack([np.empty((0, 3)), *skins]).T
    return bool(((np.abs(across) < HALF_WIDTH) & (up > WAIST) & (up < CHEST)).any())


def ground(static_bytes: bytes, names: frozenset, template) -> 'tuple | None':
    """(NIF bytes, OBND) of converted worn mesh `static_bytes` as a ground model, its shapes in `names` left out and
    FNV collision object `template` its body's; None when nothing is left."""
    nif = without_havok(nif_file.read(static_bytes))
    without_shapes(nif, names)
    root, box = nif.blocks[0][1], placed_bounds(nif)
    if box is None:
        return None
    move = np.array([-(box[0] + box[3]) / 2, -(box[1] + box[4]) / 2, -box[2]])
    for child in root['children']:
        block = nif.blocks[child][1]
        block['translation'] = tuple(float(v) for v in np.array(block['translation']) + move)
    flags = [b for kind, b in nif.blocks if kind == 'BSXFlags']
    if not flags:
        flags = [{'name': nif.string('BSX'), 'value': 0}]
        nif.blocks.append(('BSXFlags', flags[0]))
        root['extra'].append(len(nif.blocks) - 1)
    flags[0]['value'] |= BSX
    box = placed_bounds(nif)
    corners = np.array(list(itertools.product(*zip(box[:3], box[3:]))), float)
    root['collision'] = convex_collision(nif, 0, corners, template)
    assert root['collision'] != NONE
    return nif_file.write(nif), box
