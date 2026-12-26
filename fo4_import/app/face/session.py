"""One converted face's heads, ours in each look and FNV's own, as the window and the pictures draw them.

See: docs/fork/fo4_face_viewer.md#sides
"""

from pathlib import Path

import numpy as np

from fo4_import.app.face.figure import Theirs
from fo4_import.app.face.trial import LOOKS, UNSHAPED, Trial
from fo4_import.app.hold.figure import Trials
from fo4_import.app.preview import scene
from fo4_import.app.preview.materials import Materials, Surface
from fo4_import.face.bake import face_shape

#: What FNV's own head is called, and every head shown, in order.
FNV = "FNV's"
HEADS = (FNV, *(name for name, _ in LOOKS))
#: How far the view reaches round the face, in the face's own radius.
ROOM = 1.25


class Session:
    """One Trial's heads: `heads` {HEADS name: (parts, surfaces)}, the same `about` (center, radius) for all."""

    def __init__(self, export: Path, out: Path, trial: Trial, dirs: tuple = ()):
        """Read `trial` under `out`, FNV's side from `export`, other files from built mods `dirs` and Fallout 4."""
        self.trial, self.nifs = trial, {name: trial.nif(out, under) for name, under in LOOKS}
        self.nifs[UNSHAPED] = (out / trial.edid / UNSHAPED).read_bytes()
        points = face_shape(self.nifs[UNSHAPED])[0]
        self.theirs = Theirs(export, trial.edid, points)
        self.heads = {FNV: (self.theirs.parts, self.theirs.surfaces)}
        for name, under in LOOKS:
            materials = Materials(Trials(out / trial.edid / under, (out / trial.edid, *dirs)))
            parts = [p for p in scene.load(self.nifs[name]) if drawn(p) and p.name not in trial.cuts]
            self.heads[name] = parts, [materials.surface(p) for p in parts]
        low, high = points.min(0), points.max(0)
        self.about = (low + high) / 2, float(np.linalg.norm(high - low)) / 2 * ROOM

    def show(self, name: str, hair: bool = True, colors: bool = True) -> tuple:
        """Head `name`'s (parts, surfaces), as asked without hair or colors."""
        hairs = self.theirs.hairs if name == FNV else set(self.trial.hairs)
        kept = [(p, s) for p, s in zip(*self.heads[name]) if hair or p.name not in hairs]
        return [p for p, _ in kept], [s if colors else gray(s) for _, s in kept]


def drawn(part: scene.Part) -> bool:
    """Whether the preview can show `part`: no shadow or shine laid over the head."""
    return not part.effect and not part.mirror


def gray(surface: Surface) -> Surface:
    """`surface` untextured; as it is where its alpha cuts or blends it."""
    solid = surface.alpha_test < 0 and not surface.blend
    return Surface(None, None, None, -1, False, surface.two_sided) if solid else surface
