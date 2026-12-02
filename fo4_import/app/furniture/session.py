"""One spot's two bodies: FO4's in the clip the game would play at our marker, FNV's in its own at FNV's marker, among what
stands around.

Frames are row vectors (4x4) in the furniture's frame.

See: docs/fork/fo4_furniture_viewer.md#sides
"""

import math
from dataclasses import replace

import numpy as np

from asset_convert.havok.clip_retarget import compose, quat_wxyz_to_mat
from asset_convert.havok.kf_decode import ACCUM_ROOT_BONES
from external.pynifly_hkx.anim_fo4 import parse_fo4_animation
from fo4_import.app.creature.figure import FnvClip, Theirs, hkx_motion
from fo4_import.app.creature.session import DARK, SIDES, ground
from fo4_import.app.furniture.around import Scenery, at_marker
from fo4_import.app.furniture.spots import IDLE
from fo4_import.app.hold.figure import Figure, Rig
from fo4_import.app.preview.materials import Surface, Texture
from fo4_import.havok.human_clip import FOREVER_LOOPS, LOOP_KEYS, filled, looped, piece_ends, rooted
from fo4_import.havok.kf_cache import at_frames, decoded

#: FNV's naked bodies: skeleton folder files per sex (its hands and head are parts of their own).
FNV_BODIES = {'Male': ('upperbody.nif', 'lefthand.nif', 'righthand.nif'),
              'Female': ('femaleupperbody.nif', 'femalelefthand.nif', 'femalerighthand.nif')}
FNV_MALE, FNV_HEAD = 'characters\\_male\\', 'characters\\head\\headhuman.nif'
#: How far apart the two are drawn side by side, in units, and the ground's half side.
APART, HALF = 90.0, 160.0
#: The looks of FNV's body and of what stands around.
FNV_SKIN = Surface(Texture(1, 1, bytes((205, 150, 110, 255))), None, None, -1, False, False)
WOOD = Surface(Texture(1, 1, bytes((120, 112, 100, 255))), None, None, -1, False, False)


class Played:
    """One of our clips: parsed, its root motion, its frame count."""

    def __init__(self, raw: bytes):
        """Parse hkx bytes `raw`."""
        self.anim, self.motion = parse_fo4_animation(raw), hkx_motion(raw)
        self.count, self.duration = max(self.anim.num_frames, 1), self.anim.duration


class Session:
    """Spots posed with one sex's bodies; scenery, clips and bodies are read once."""

    def __init__(self, shop, files, sex: str = 'Female'):
        """Spots of `shop` (spots.Shop), FO4's files and own clips through `files` (hold.figure.Trials)."""
        self.shop, self.files, self.scenery = shop, files, Scenery(shop)
        self.ground, self.spot, self.around, self.kept = ground(HALF), None, None, {}
        self.rig = Rig(files)
        self.dress(sex)

    def dress(self, sex: str) -> None:
        """Use `sex`'s bodies."""
        meshes = self.shop.meshes
        parts = [str(meshes / FNV_MALE / name) for name in FNV_BODIES[sex]] + [str(meshes / FNV_HEAD)]
        self.sex, self.ours = sex, Figure(self.files, self.rig, sex)
        self.theirs = Theirs(str(meshes / FNV_MALE / 'skeleton.nif'), parts)

    def pick(self, spot, place: 'tuple | None' = None) -> None:
        """Show `spot` (its own clips converted first) at `place` (Places.of; None: the furniture alone)."""
        self.spot, self.kept = self.shop.made(spot), {}
        self.around = self.scenery.around(spot, place)
        self.ground = ground(HALF)
        self.ground.positions[:, :2] += np.array(spot.theirs[:2], np.float32)

    def clip(self, name: str) -> tuple:
        """(our Played clip or None, FNV's FnvClip or None) of clip `name` of the spot."""
        if name not in self.kept:
            raw = self.files.read(self.spot.clips[name]) if name in self.spot.clips else None
            source = self.spot.fnv_clip(name)
            self.kept[name] = (Played(raw) if raw else None, fnv_clip(self.shop.idles.clips, source) if source else None)
        return self.kept[name]

    def count(self, name: str) -> int:
        """How many frames clip `name` is shown for."""
        return max((c.count for c in self.clip(name) if c), default=1)

    def frames(self, name: str, frame: int) -> tuple:
        """(our bones' frames, FNV nodes') at `frame` of clip `name`; None: no clip."""
        return self.posed((name, frame), (name, frame))

    def posed(self, mine_at: 'tuple | None', own_at: 'tuple | None') -> tuple:
        """frames() with each side at its own (clip, frame); None: none."""
        mine, own = self.clip(mine_at[0])[0] if mine_at else None, self.clip(own_at[0])[1] if own_at else None
        return (self._mine(mine, *mine_at) if mine else None), (self._own(own, *own_at) if own else None)

    def local(self, name: str, frame: int, side: int) -> dict:
        """Our (`side` 0) bones' or FNV's nodes' frames at `frame` of clip `name`, without marker or root travel."""
        clip = self.clip(name)[side]
        if side == 0:
            return self.rig.named(self.rig.frames(clip.anim, min(frame, clip.count - 1)))
        return self.theirs.frames(clip, min(frame, clip.count - 1) if name in self.spot.fnv else held_frame(clip))

    def borrow(self, name: str) -> str:
        """The clip of the spot named `name` (any case); else an idle spot's (EditorID, else part of it) added."""
        clip = next((c for c in self.spot.clips if c.lower() == name.lower()), None)
        if clip:
            return clip
        idles = [k for k, s in self.shop.spots.items() if s.kind == IDLE]
        key = next((k for k in idles if k.lower() == f'{IDLE}: {name}'.lower()), None)
        key = key or next((k for k in idles if name.lower() in k.lower()), None)
        if key is None:
            raise KeyError(f'no clip or idle {name}')
        other = self.shop.made(self.shop.spots[key])
        self.spot = replace(self.spot, clips={**self.spot.clips, **other.clips}, fnv={**self.spot.fnv, **other.fnv})
        return next(iter(other.clips))

    def _mine(self, clip: Played, name: str, frame: int) -> dict:
        """Our bones at our marker (travelled)."""
        root = travelled(clip.motion, name, frame) @ at_marker(self.spot.ours)
        world = [w @ root for w in self.rig.frames(clip.anim, min(frame, clip.count - 1))]
        return self.rig.named(world)

    def _own(self, clip: FnvClip, name: str, frame: int) -> dict:
        """FNV's nodes at FNV's marker: its pose clip's frame (travelled), else held_frame()."""
        own = name in self.spot.fnv
        at = min(frame, clip.count - 1) if own else held_frame(clip)
        lands = own and (self.spot.kind == IDLE or self.spot.fnv[name].moves)
        root = travelled(clip.motion, name if lands else '', at) @ at_marker(self.spot.theirs)
        return {n: f @ root for n, f in self.theirs.frames(clip, at).items()}

    def show(self, name: str, frame: int, sides: str = SIDES[0]) -> list:
        """Pose both at `frame` of clip `name` and place them `sides`; the Parts to draw."""
        return self.place(self.frames(name, frame), sides)

    def place(self, frames: tuple, sides: str = SIDES[0]) -> list:
        """Pose both bodies at `frames` (posed()) and place them `sides`; the Parts to draw."""
        gap = np.array([APART if sides == SIDES[0] else 0.0, 0.0, 0.0])
        mine, own = frames
        out = [self.ground]
        if mine is not None and sides != SIDES[3]:
            placed = shifted(mine, gap)
            for skin in self.ours.skins:
                skin.pose(placed)
            out += self.ours.parts()
        if own is not None and sides != SIDES[2]:
            self.theirs.pose(shifted(own, -gap), np.zeros(3))
            out += self.theirs.parts()
        shifts = (gap, -gap) if sides == SIDES[0] else (gap,)
        return out + [moved_part(p, s) for s in shifts for p in self.around.parts]

    def surfaces(self, parts: list, materials) -> list:
        """Each Part's surface: ours its own, the rest one color each."""
        mine, own = ({id(p) for p in body.parts()} for body in (self.ours, self.theirs))
        return [DARK if p is self.ground else materials.surface(p) if id(p) in mine else FNV_SKIN if id(p) in own
                else WOOD for p in parts]


class MarkerClip(FnvClip):
    """An FNV clip played from a marker: Bip01's travel since its first frame moves the actor, the rest is the body's.
    See: docs/fork/fo4_furniture_viewer.md#sides
    """

    def __init__(self, path):
        """Decode `path` (or take a decoded clip)."""
        clip = path if not isinstance(path, str) else decoded(path)[0]
        self.source, self.count, self.duration, self.keys = clip, len(clip.times), clip.duration, clip.text_keys
        self.tracks, self.motion = {t.bone: t for t in clip.tracks}, np.zeros((self.count, 4))
        accum = self.tracks.pop(ACCUM_ROOT_BONES[0], None)
        if accum is not None and accum.translations is not None:
            self.motion[:, :3] = accum.translations - accum.translations[0]


def fnv_clip(clips, source) -> MarkerClip:
    """FNV PoseClip `source` over the clip below it (`clips`: HumanClips), cut to its piece (human_clip.piece_ends),
    its loop section as often as it plays (human_clip.looped)."""
    whole, motion = rooted(clips.full(source)) if source.moves else (clips.full(source), None)
    clip = MarkerClip(whole)
    clip.motion = clip.motion if motion is None else np.array(motion)
    at = lambda time: round(time / clip.duration * (clip.count - 1))
    if source.piece:
        ends = piece_ends(clip.keys, clip.duration, source.piece)
        clip.keys = [(t - ends[0], text) for t, text in clip.keys if ends[0] <= t < ends[1]]
        show(clip, np.arange(at(ends[0]), at(ends[1]) + 1))
    elif repeat := looped(clip.source, filled(clip.source) if source.loops == FOREVER_LOOPS else source.loops):
        first, last, times = at(repeat[0]), at(repeat[1]), repeat[2]
        show(clip, np.concatenate([np.arange(last), *[np.arange(first, last)] * (times - 1),
                                   np.arange(last, clip.count)]))
        end = last + (times - 1) * (last - first)
        clip.keys = [(t, text) for t, text in clip.keys if text.strip().lower() not in LOOP_KEYS]
        clip.keys += [(f * clip.duration / max(clip.count - 1, 1), key) for f, key in zip((end - last + first, end),
                                                                                          ('StartLoop', 'EndLoop'))]
    return clip


def show(clip: MarkerClip, frames: np.ndarray) -> None:
    """Make `clip` that of its frame indices `frames`."""
    rate = clip.duration / max(clip.count - 1, 1)
    clip.tracks, clip.motion = {b: at_frames(t, frames) for b, t in clip.tracks.items()}, clip.motion[frames]
    clip.count, clip.duration = len(frames), (len(frames) - 1) * rate


def held_frame(clip: FnvClip) -> int:
    """The frame an enter clip's actor ends in; the middle of a looped idle."""
    looped = any(text.strip().lower() == 'startloop' for _, text in clip.keys)
    return clip.count // 2 if looped else clip.count - 1


def travelled(motion, name: str, frame: int) -> np.ndarray:
    """Root `motion` at `frame` of clip `name`; an entering clip ends at its marker."""
    root = at_travel(motion[min(frame, len(motion) - 1)])
    return root @ np.linalg.inv(at_travel(motion[-1])) if 'enter' in name.lower() else root


def at_travel(motion) -> np.ndarray:
    """The frame of root motion (x, y, z, yaw)."""
    half = float(motion[3]) / 2
    return compose(np.array(motion[:3], float), quat_wxyz_to_mat((math.cos(half), 0.0, 0.0, math.sin(half))))


def shifted(frames: dict, shift: np.ndarray) -> dict:
    """`frames` moved by `shift`."""
    out = {n: f.copy() for n, f in frames.items()}
    for f in out.values():
        f[3, :3] += shift
    return out


def moved_part(part, shift: np.ndarray):
    """Part `part` drawn `shift` away."""
    return type(part)(part.name, (part.positions + shift).astype(np.float32), part.normals, part.uvs, part.triangles)
