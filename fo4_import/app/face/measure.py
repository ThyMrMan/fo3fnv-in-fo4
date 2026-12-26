"""How near each of our heads is to FNV's: the share of its shape held, and how far off its surface.

See: docs/fork/fo4_face_viewer.md#measures
"""

from dataclasses import dataclass

import numpy as np

from fo4_import.app.face.trial import UNSHAPED
from fo4_import.face.bake import point_tree, positions, surface
from fo4_import.face.reshape import face_part

#: The look with all of FNV's shape Fallout 4's mesh can carry.
WHOLE = 'Reshaped'


@dataclass
class Measured:
    """One look's face: `held`, the share of WHOLE's shape it has (1 all, 0 none); `off`, its mean distance from FNV's
    surface."""
    held: float
    off: float


def measured(session, look: str) -> Measured:
    """`look`'s face against FNV's, over the front of the face (session.Session)."""
    rest, own, whole = (positions(face_part(session.nifs[n])) for n in (UNSHAPED, look, WHOLE))
    front = rest[:, 1] > 0
    want, got = (whole - rest)[front], (own - rest)[front]
    held = 1 - np.linalg.norm(want - got) / max(np.linalg.norm(want), 1e-9)
    off = point_tree(surface(*session.theirs.face)[0]).query(own[front])[0].mean()
    return Measured(float(held), float(off))


def words(session, look: str) -> str:
    """measured() of `look` in a line."""
    m = measured(session, look)
    return f'{look}: {m.held:.0%} of the way to the reshaped face, {m.off:.2f} off FNV\'s surface'
