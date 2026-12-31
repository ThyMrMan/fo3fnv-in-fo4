"""Clips played one after another, each as often as asked: ours as Fallout 4 loops a clip (the whole clip again), FNV's as
FNV loops it (its StartLoop-EndLoop section again), and the seams where one play meets the next.

See: docs/fork/fo4_furniture_viewer.md#sequence
"""

import numpy as np

from fo4_import.app.furniture.measure import LIMBS
from fo4_import.app.furniture.spots import HELD, IDLE
from fo4_import.havok.human_clip import loop_section
from fo4_import.spike.stand_ins import FOREVER, loops_of

#: (our bone, FNV's) whose places a seam compares.
BONES = (('COM', 'Bip01 Pelvis'), ('Head', 'Bip01 Head'), *LIMBS)
#: Units our body may jump at a seam beyond FNV's jump there.
SEAM = 6.0


def parse(text: str) -> list:
    """[(name, times)] of `text`: names apart by spaces, each with an optional *N."""
    out = []
    for word in text.split():
        name, _, times = word.partition('*')
        out.append((name, max(1, int(times)) if times.isdigit() else 1))
    return out


def fnv_passes(clip, source, times: int) -> list:
    """FNV's frame lists of `times` plays of `clip` (session.MarkerClip of PoseClip `source`): the start once, the loop
    section each time (a looped clip's last), the end once; a cut clip is played whole each time."""
    if source.piece:
        return [list(range(clip.count))] * times
    at = lambda time: round(time / max(clip.duration, 1e-6) * (clip.count - 1))
    first, last = (at(t) for t in loop_section(clip.keys, clip.duration))
    if times == 1 or last <= first:
        return [list(range(clip.count))] * times
    passes = [list(range(last))] + [list(range(first, last)) for _ in range(times - 2)]
    return passes + [list(range(first, clip.count))]


class Sequence:
    """A session's clips in turn: per side, its steps [(clip, frame)] and the seams [(label, our steps, FNV's)], a
    seam's steps the (last, next) indices, None for a missing side."""

    def __init__(self, session, items: list):
        """Play `items` [(name, times)] of `session`'s spot; a name not among its clips is borrowed (Session.borrow)."""
        self.session, self.ours, self.theirs, self.seams = session, [], [], []
        for i, (name, times) in enumerate(items):
            clip = session.borrow(name)
            mine, own = session.clip(clip)
            our_passes = [list(range(mine.count))] * times if mine else []
            their_passes = fnv_passes(own, session.spot.fnv_clip(clip), times) if own else []
            again = f'{clip} again' + (f' after {mine.duration:.0f} s' if mine else '')
            for r in range(times):
                label = again if r else f'into {clip}' if i else ''
                self._add(label, clip, our_passes[r] if mine else [], their_passes[r] if own else [])

    def _add(self, label: str, clip: str, mine: list, own: list) -> None:
        """Append one play of `clip` (our frames `mine`, FNV's `own`), its seam with the play before named `label`."""
        ends = [(len(steps) - 1, len(steps)) if steps and frames else None
                for steps, frames in ((self.ours, mine), (self.theirs, own))]
        if label:
            self.seams.append((label, *ends))
        self.ours += [(clip, f) for f in mine]
        self.theirs += [(clip, f) for f in own]

    def count(self) -> int:
        """How many steps are shown."""
        return max(len(self.ours), len(self.theirs), 1)

    def at(self, step: int) -> tuple:
        """(our (clip, frame), FNV's) at `step`, a side held at its last."""
        return tuple(steps[min(step, len(steps) - 1)] if steps else None for steps in (self.ours, self.theirs))

    def show(self, step: int, sides: str) -> list:
        """Pose both at `step` and place them `sides`; the Parts to draw."""
        return self.session.place(self.session.posed(*self.at(step)), sides)

    def where(self, step: int) -> str:
        """Which clip and frame each side is on at `step`, in words."""
        said = lambda at: f'{at[0]} frame {at[1]}' if at else 'none'
        mine, own = self.at(step)
        return f'Step {step}: ours {said(mine)}, FNV\'s {said(own)}'

    def jumps(self) -> list:
        """[(label, our jump, FNV's)] at each seam in units; None for a missing side."""
        out = []
        for label, mine, own in self.seams:
            sizes = [jump(*(self.session.local(*steps[i], side) for i in ends)) if ends else None
                     for side, (steps, ends) in enumerate(((self.ours, mine), (self.theirs, own)))]
            out.append((label, *sizes))
        return out

    def warnings(self) -> list:
        """('seam', size, words) where our body jumps over SEAM more than FNV's does at the same seam."""
        out = []
        for label, mine, own in self.jumps():
            if mine is not None and mine - (own or 0.0) > SEAM:
                fnv = '-' if own is None else f'{own:.1f}'
                out.append(('seam', mine, f'{label}: ours jumps {mine:.1f}, FNV\'s {fnv}'))
        return out


def jump(before: dict, after: dict) -> float:
    """How far the farthest of BONES moves from `before` to `after`."""
    return max((float(np.linalg.norm(before[n][3, :3] - after[n][3, :3])) for pair in BONES for n in pair
                if n in before and n in after), default=0.0)


def loops(session, name: str) -> bool:
    """Whether Fallout 4 plays clip `name` of the session's spot again and again: a pose's held clip, an idle FNV
    loops forever."""
    spot = session.spot
    if spot.kind == IDLE:
        return loops_of(session.shop.idles.records.get(spot.base, {})) == FOREVER
    return name.lower() == HELD.lower()


def check(session, name: str, order: str = '') -> list:
    """Seam warnings of `order` (parse()), else of a looping `name` twice."""
    if order:
        return Sequence(session, parse(order)).warnings()
    return Sequence(session, [(name, 2)]).warnings() if name and loops(session, name) else []
