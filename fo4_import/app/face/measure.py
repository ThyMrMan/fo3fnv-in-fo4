"""How near each of our heads is to FNV's: the share of its shape held, how far off its surface, how far the light is off.

See: docs/fork/fo4_face_viewer.md#measures
"""

from dataclasses import dataclass

import numpy as np

from fo4_import.app.face.trial import UNSHAPED
from fo4_import.face.bake import point_tree, positions, surface
from fo4_import.face.reshape import face_part, vectors

#: The look the build's fit aims at, and what a look whose light follows its shape ends in.
WHOLE, RELIT = 'Reshaped', ', relit'


@dataclass
class Measured:
    """One look's face: `held`, the share of WHOLE's shape it has (1 all, 0 none); `off`, its mean distance from FNV's
    surface; `light`, the median and 90th percentile angle (degrees) its stored normals are off its shape."""
    held: float
    off: float
    light: tuple


def measured(session, look: str) -> Measured:
    """`look`'s face against FNV's, over the front of the face (session.Session)."""
    rest, own, whole = (positions(face_part(session.nifs[n])) for n in (UNSHAPED, look, WHOLE))
    front = rest[:, 1] > 0
    want, got = (whole - rest)[front], (own - rest)[front]
    held = 1 - np.linalg.norm(want - got) / max(np.linalg.norm(want), 1e-9)
    off = point_tree(surface(*session.theirs.face)[0]).query(own[front])[0].mean()
    return Measured(float(held), float(off), light(session, look, front))


def light(session, look: str, front: np.ndarray) -> tuple:
    """(median, 90th percentile) degrees between `look`'s normals and its relit twin's over `front`."""
    mine, right = (vectors(face_part(session.nifs[n]))[0][front] for n in (look, look.removesuffix(RELIT) + RELIT))
    unit = [v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9) for v in (mine, right)]
    angles = np.degrees(np.arccos(np.clip((unit[0] * unit[1]).sum(1), -1, 1)))
    return float(np.median(angles)), float(np.percentile(angles, 90))


def words(session, look: str) -> str:
    """measured() of `look` in a line."""
    m = measured(session, look)
    return (f'{look}: {m.held:.0%} of the way to the reshaped face, {m.off:.2f} off FNV\'s surface; '
            f'light off by {m.light[0]:.0f} degrees (worst tenth {m.light[1]:.0f})')
