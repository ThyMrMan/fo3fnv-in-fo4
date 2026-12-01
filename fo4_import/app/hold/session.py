"""A trial weapon in a body's hands: its clips read and posed, ours or FO4's on FO4's gun, each measured and checked.

See: docs/fork/fo4_gun_hold_viewer.md#measures
"""

import numpy as np

from fo4_import.app.hold import first, ik as left_ik, measure, melee
from fo4_import.app.hold.figure import Figure, Held, Rig, assembled, from_assembly, gun_models
from fo4_import.app.hold.trial import Trial
from fo4_import.app.preview.render import Camera
from fo4_import.havok.gun_clips import ASSEMBLY, WEAPON
from fo4_import.havok.lossless import animation

#: The ready idle, which a moving clip's gun is compared with.
READY = 'wpnidleready'
#: The clips the graph's weapon bones play themselves (WeaponSlave_StateMachine), in WPNAssemblyPose's place.
SLAVES = ('wpnassemblypose', 'wpnreload', 'wpngrenadethrow', 'wpnminethrow', 'wpnboltchargeready', 'wpnchargeup', 'wpnchargedown', 'slave')


def frame_count(anim) -> int:
    """How many frames a parsed clip has."""
    return max((len(t.rotations) for t in anim.tracks if t.rotations), default=1)


class Session:
    """One Trial on one body: ours and FO4's guns, the clips parsed once."""

    def __init__(self, files, rig: Rig, trial: Trial, actor: str, sex: str):
        """`trial` as `actor` (trial.ACTORS) holds it, on FO4's `sex` body, everything read through `files`."""
        self.first = actor == first.FIRST
        rig = rig.first if self.first else rig
        self.files, self.rig, self.trial, self.clips = files, rig, trial, trial.actors.get(actor, {})
        self.graphs, self.melee = trial.graphs.get(actor, ('', '')), trial.cls in melee.CLASSES.values()
        self.ready = melee.READY if self.melee else READY
        self.figure = Figure(files, rig, sex)
        self.guns = [Held(files, models) for models in gun_models(trial)]
        self.meshes, self.parsed = [g.mesh() for g in self.guns], {}
        self.figure.held, self.world = self.guns[0], []

    def anim(self, clip: str, vanilla: bool = False):
        """`clip` parsed, FO4's own file when `vanilla`; None when it can't be read."""
        path = self.clips[clip][2 if vanilla else 0]
        if path not in self.parsed:
            raw = self.files.read('meshes\\' + path)
            self.parsed[path] = animation(raw) if raw else None
        return self.parsed[path]

    def posed(self, clip: str, vanilla: bool = False):
        """anim() as the game plays it: the gun's bones, its grip and the fingers from WPNAssemblyPose, a fist's hand
        from its graph's blend clip."""
        anim, pose, taken = self.anim(clip, vanilla), ASSEMBLY.lower(), from_assembly
        if self.graphs[int(vanilla)].lower().endswith(melee.FIST_GRAPH):
            pose, taken = melee.FIST_BLEND, self.rig.fist_bones.__contains__
        if anim is None or pose not in self.clips or any(word in clip for word in SLAVES):
            return anim
        held = self.anim(pose, vanilla)
        return anim if held is None else assembled(anim, held, self.rig.skeleton.names, taken)

    def ik_on(self, clip: str, frame: int, vanilla: bool = False) -> bool:
        """Whether the game's left-hand IK is on at `frame` of `clip`; never for a melee weapon or in first person.
        See: docs/fork/fo4_gun_hold_viewer.md#ik-off
        """
        if self.melee or self.first:
            return False
        relaxes = not any(word in clip for word in SLAVES)
        on = left_ik.starts_on(self.rig.places.get(clip, set()), self.graphs[int(vanilla)], relaxes)
        anim = self.anim(clip, vanilla)
        return left_ik.after_events(anim, frame * anim.duration / max(1, frame_count(anim) - 1), on)

    def show(self, clip: str, frame: int, ik: bool = True, vanilla: bool = False) -> 'measure.Hold | None':
        """Pose the figure at `frame` of `clip` (FO4's clip and gun when `vanilla`); its Hold, None when unread. `ik`: the
        left-hand IK run where the game runs it."""
        anim = self.posed(clip, vanilla)
        if anim is None:
            return None
        self.figure.held = self.guns[int(vanilla)]
        frame = min(frame, frame_count(anim) - 1)
        on = self.ik_on(clip, frame, vanilla)
        self.world = self.rig.frames(anim, frame, ik and on)
        self.figure.pose(self.world)
        if self.first:
            return self.looked(clip, vanilla)
        torso = [s.part for s in self.figure.torso]
        before = self.rig.frames(anim, frame)
        return measure.hold_of(self.world, self.rig.skeleton, self.meshes[int(vanilla)], torso, before, on)

    def camera(self, clip: str, vanilla: bool = False) -> np.ndarray:
        """The player's camera in the last shown pose, at the sights in a sighted `clip`."""
        at = self.world[self.rig.skeleton.index[first.CAMERA]]
        sighted = first.SIGHTED in clip and self.trial.lifts
        return first.raised(at, self.trial.lifts[int(vanilla)]) if sighted else at

    def eye(self, clip: str, vanilla: bool = False) -> 'Camera | None':
        """The player's view of the last shown pose, None in third person."""
        return Camera(eye=self.camera(clip, vanilla), upward=first.UPWARD) if self.first else None

    def looked(self, clip: str, vanilla: bool) -> 'measure.Hold':
        """The Hold of the last shown pose in first person, its Look in it."""
        gun, weapon = self.meshes[int(vanilla)], self.world[self.rig.skeleton.index[WEAPON]]
        place = lambda points: points @ weapon[:3, :3] + weapon[3, :3]
        eye = self.trial.eye if first.SIGHTED in clip and not vanilla else None
        out = measure.hold_of(self.world, self.rig.skeleton, gun, ik=False, place=first.CAMERA)
        out.look = first.look(self.camera(clip, vanilla), (place(gun[0]), gun[1]), self.figure.mesh(), self.figure.cut,
                              place(np.array(eye)) if eye else None)
        return out

    def gun_at(self) -> 'np.ndarray':
        """Where the gun is in the last shown pose."""
        return self.world[self.rig.skeleton.index[WEAPON]][3, :3]

    def both(self, clip: str, frame: int = 0) -> tuple:
        """(our Hold, FO4's) at `frame` of `clip`, None for one that can't be read."""
        return self.show(clip, frame), self.show(clip, frame, vanilla=True)

    def idles(self) -> tuple:
        """both() of the ready idle."""
        return self.both(self.ready) if self.ready in self.clips else (None, None)

    def warned(self, clip: str, ours, theirs, idles: tuple) -> list:
        """The warnings (measure's form) of Holds `ours` and `theirs` in `clip`, posed last."""
        if not self.melee:
            return measure.warnings(clip, ours, theirs, idles)
        found = measure.hands(ours, theirs) + measure.torso(ours, theirs) + measure.view(clip, ours, theirs)
        if clip == self.ready and self.trial.grip:
            grip = melee.grip_of(self.world, self.rig.skeleton.index)
            found += melee.roll_warning(grip, self.trial.grip, self.meshes[0][0])
        return found

    def check(self, clip: str, idles: tuple) -> list:
        """The warnings of `clip`'s first frame."""
        ours, theirs = self.both(clip)
        return self.warned(clip, ours, theirs, idles) if ours and theirs else []

    def worst_first(self) -> list:
        """[(clip, warnings)] of every clip with any, the farthest beyond FO4's first."""
        idles = self.idles()
        found = [(clip, self.check(clip, idles)) for clip in self.clips]
        return sorted((f for f in found if f[1]), key=lambda f: -sum(size for _, size, _ in f[1]))
