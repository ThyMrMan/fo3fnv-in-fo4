"""One body of a converted creature and FNV's own, posed by any of its clips: what the window draws and the checks read.

See: docs/fork/fo4_creature_viewer.md#sides
"""

from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from fo4_import.app.creature.figure import FnvClip, OurClip, Ours, Theirs, renamed
from fo4_import.app.preview.materials import Surface, Texture
from fo4_import.app.preview.render import PLAIN
from fo4_import.app.preview.scene import Part
from fo4_import.nif import file as nif_file
from fo4_import.nif.convert_static import NifFormat
from fo4_import.nif.outfit import fnv_nif, fo4_frames
from fo4_import.pipeline.export_index import asset_root
from fo4_import.rig.assets import below, fo4_name, screen_part
from fo4_import.rig.build import body_parts
from fo4_import.rig.records import model_file

#: How much a UV step counts against a distance when pairing our vertices with FNV's.
UV_WEIGHT = 5.0
#: How far apart the two bodies are drawn, in their widths.
APART = 1.3
#: The ground's half side, in the body's longest sides.
GROUND = 1.0
#: The ground's look: dark, untextured.
DARK = Surface(Texture(1, 1, bytes((62, 66, 72, 255))), None, None, -1, False, False)
#: What the window shows: both side by side, both in one place, or one.
SIDES = ('Side by side', 'One over the other', 'Ours', "FNV's")


class Session:
    """One Trial's body: our files and FNV's, the clips parsed once."""

    def __init__(self, files, export: Path, trial, body: str):
        """`body` (a Trial.bodies name) of `trial`, our files read through `files`, FNV's from `export`."""
        self.files, self.trial, self.body, self.paired = files, trial, body, None
        self.fnv_dir = asset_root(export, 'meshes', trial.folder)
        parts = [self.fnv_dir / part for part in body_parts(body)]
        screen = screen_part(parts)
        made = [model_file(body)] + ([screen.path().name] if screen else [])
        self.ours = Ours(self.read('skeleton.hkx'), [self.read(name) for name in made])
        self.theirs = Theirs(str(self.fnv_dir / 'skeleton.nif'), [str(p) for p in parts])
        self.repeated = {name for name, count in Counter(self.ours.names).items() if count > 1}
        self.clips, self.rest = {}, (self.ours.frames(None, 0), self.theirs.frames(None, 0))
        points = np.vstack([s.placed(self.rest[1]) for s in self.theirs.skins] or [np.zeros((1, 3))])
        self.sides = np.ptp(points, axis=0)
        self.ground = ground(GROUND * float(self.sides.max()))

    def read(self, name: str) -> 'bytes | None':
        """Our file `name` in the project's CharacterAssets."""
        return self.files.read(self.trial.path('CharacterAssets', name))

    def clip(self, role: str) -> 'tuple | None':
        """(our clip, FNV's) of `role`; None when ours was not written."""
        if role not in self.clips:
            raw = self.files.read(self.trial.path('Animations', f'{role}.hkx'))
            under = below(role, self.trial.clips, self.fnv_dir)
            self.clips[role] = (OurClip(raw), FnvClip(self.fnv_dir / self.trial.clips[role], under)) if raw else None
        return self.clips[role]

    def frames(self, role: str, frame: int) -> tuple:
        """(our bone frames but repeated names, FNV's by our names) at `frame`."""
        mine, own = self.clip(role)
        ours = {n: f for n, f in self.ours.frames(mine, frame).items() if n not in self.repeated}
        return ours, renamed(self.theirs.frames(own, frame))

    def show(self, role: str, frame: int, sides: str = SIDES[0], moving: bool = False) -> list:
        """Pose both at `frame` of `role`, moved by its root motion when `moving`; the ground and `sides` (SIDES)."""
        clips = self.clip(role) or (None, None)
        at = [self.travel(c, frame) if moving and c else np.zeros(3) for c in clips]
        gap = np.array([self.sides[0] * APART / 2, 0.0, 0.0]) if sides == SIDES[0] else np.zeros(3)
        self.ours.pose(self.ours.frames(clips[0], frame), at[0] + gap)
        self.theirs.pose(self.theirs.frames(clips[1], frame), at[1] - gap)
        shown = (self.ours.parts() if sides != SIDES[3] else []) + (self.theirs.parts() if sides != SIDES[2] else [])
        return [self.ground, *shown]

    def surfaces(self, parts: list, materials) -> list:
        """Each surface: an FNV shape wears ours of its name."""
        ours = {p.name: materials.surface(p) for p in self.ours.parts()}
        own = {id(p) for p in self.theirs.parts()}
        worn = lambda p: ours.get(p.name, PLAIN) if id(p) in own else materials.surface(p)
        return [DARK if p is self.ground else worn(p) for p in parts]

    @staticmethod
    def travel(clip, frame: int) -> np.ndarray:
        """Where `clip`'s root motion has taken it at `frame`."""
        return clip.motion[min(frame, len(clip.motion) - 1)][:3]

    def pairs(self) -> list:
        """[(our Skin, FNV's, FNV's vertex for each of ours)] of shapes both have."""
        if self.paired is None:
            self.paired = [(skin, own, nearest(skin, own, self.rest)) for skin, own in self.matched()]
        return self.paired

    def matched(self) -> list:
        """[(our Skin, FNV's of the same name)], a repeated name paired in order."""
        left, out = list(self.theirs.skins), []
        for skin in self.ours.skins:
            own = next((s for s in left if s.name == skin.part.name), None)
            if own is not None:
                left.remove(own)
                out.append((skin, own))
        return out

    def lost(self) -> list:
        """The names of the shapes FNV draws that our body lacks."""
        have = Counter(s.part.name for s in self.ours.skins)
        drawn = Counter(s.name for s in self.theirs.skins) + Counter(self.theirs.dropped)
        return sorted((drawn - have).elements())

    def points(self, role: str, frame: int) -> tuple:
        """(our paired vertices, FNV's) at `frame` of `role` ('' the rest pose); empty for no paired shape."""
        clips = self.clip(role) if role else (None, None)
        pairs = self.pairs()
        mine, frames = self.ours.frames(clips[0], frame), self.theirs.frames(clips[1], frame)
        found = [(skin.placed(mine), own.placed(frames)[to]) for skin, own, to in pairs]
        empty = [np.zeros((0, 3))]
        return np.vstack([a for a, _ in found] or empty), np.vstack([b for _, b in found] or empty)

    def nif_rest(self) -> dict:
        """{node, lower case: position at rest} of our skeleton.nif."""
        return {name.lower(): pos for name, (_, pos) in fo4_frames(nif_file.read(self.read('skeleton.nif'))).items()}

    def fnv_bodies(self) -> set:
        """Our names of the FNV skeleton's nodes holding a rigid body."""
        out = set()
        for node in fnv_nif(str(self.fnv_dir / 'skeleton.nif')).tree():
            held = getattr(node, 'collision_object', None)
            if isinstance(getattr(held, 'body', None), NifFormat.bhkRigidBody):
                out.add(fo4_name(node.name.decode('cp1252')))
        return out


def ground(half: float) -> Part:
    """A flat square at height 0, `half` units to each side."""
    corners = np.array([(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)], np.float32)
    return Part('ground', corners, np.tile(np.array((0, 0, 1), np.float32), (4, 1)), np.zeros((4, 2), np.float32),
                np.array([(0, 1, 2), (0, 2, 3)], np.uint32))


def nearest(skin, own, rest: tuple) -> np.ndarray:
    """FNV `own`'s vertex nearest each of `skin`'s, both at `rest` or in FNV's file's pose, whichever pairs closer."""
    poses = [(own.placed(rest[1]), skin.placed(rest[0]))]
    if own.bound is not None:
        poses.append((own.bound, skin.points[:, :3]))
    found = [cKDTree(np.hstack([theirs, own.part.uvs * UV_WEIGHT])).query(np.hstack([ours, skin.part.uvs * UV_WEIGHT]))
             for theirs, ours in poses]
    return min(found, key=lambda pair: pair[0].mean())[1]
