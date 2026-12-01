"""How a posed body holds a gun, in game units: the hands and the left-hand target against the gun, the arm's reach, the
gun against the torso and the chest, whether the IK runs, and the warnings where ours is worse than FO4's clip on FO4's own gun.

See: docs/fork/fo4_gun_hold_viewer.md#measures
"""

import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from asset_convert.havok.clip_retarget import Skeleton
from fo4_import.app.hold import first
from fo4_import.app.hold.melee import TURNED as ROLL
from fo4_import.havok.gun_clips import GRIP_FINGER, IK_LEFT, LEFT_ARM, RIGHT_FINGER, WEAPON

#: The bone the gun's place is compared in.
CHEST = 'Chest'
#: A FO4 hand this near its own gun is on it; ours is off when this much farther than FO4's.
ON_GUN, LOOSE = 4.0, 2.0
#: A left-hand target this far from the hand pulls the arm; a reach this share of the arm's length stretches it.
PULLED, STRETCHED = 4.0, 1.0
#: How much deeper in the torso than FO4's, and how much farther from our idle's place than FO4's is from its own.
DEEPER, JUMPED, TURNED = 3.0, 10.0, 15.0
#: Clips whose hands work something other than the hold.
WORKING = ('reload', 'equip', 'grenade', 'minethrow', 'melee', 'hit', 'stagger', 'essential', 'getup', 'fall', 'crit',
           'pickup', 'swim', 'teleport', 'vault', 'paired', 'stumble', 'boltcharge')
#: Warning kinds: hands off it, left arm pulled, target out of reach, in the torso, jumping, melee roll, first person's.
KINDS = ('left', 'right', 'pull', 'reach', 'torso', 'jump', ROLL, *first.KINDS)
#: Torso vertices this near the gun tell inside from outside; at most this many gun vertices are tested.
NEAR, SAMPLES = 8.0, 400


# ---------------------------------------------------------------------------
# Distances
# ---------------------------------------------------------------------------

def surface_gap(points: np.ndarray, tris: np.ndarray, at: np.ndarray) -> float:
    """The distance from `at` to the triangles (`points`, `tris`); inf for none."""
    if not len(tris):
        return math.inf
    a, b, c = (points[tris[:, k]] - at for k in range(3))
    best = np.minimum.reduce([_edge(a, b), _edge(b, c), _edge(c, a)])
    n = np.cross(b - a, c - a)
    area = np.einsum('ij,ij->i', n, n)
    ok = area > 1e-12
    n, area = n[ok], area[ok]
    inside = np.ones(len(n), bool)
    for p, q in ((a, b), (b, c), (c, a)):
        inside &= np.einsum('ij,ij->i', np.cross(p[ok], q[ok]), n) >= 0.0
    plane = np.abs(np.einsum('ij,ij->i', a[ok], n)) / np.sqrt(area)
    return float(min(best.min(), plane[inside].min() if inside.any() else math.inf))


def _edge(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    """The origin's distance to each segment p-q."""
    d = q - p
    t = np.clip(-np.einsum('ij,ij->i', p, d) / np.maximum(np.einsum('ij,ij->i', d, d), 1e-12), 0.0, 1.0)
    return np.linalg.norm(p + t[:, None] * d, axis=1)


def depth_in(body, points: np.ndarray) -> float:
    """How deep the deepest of `points` is in the Parts of `body` (by the nearest vertex's normal); 0 for outside."""
    deepest = 0.0
    points = points[::max(1, len(points) // SAMPLES)]
    for part in body:
        verts, normals = part.positions.astype(float), part.normals.astype(float)
        far, at = cKDTree(verts).query(points)
        out = np.einsum('ij,ij->i', points - verts[at], normals[at])[far <= NEAR]
        if len(out):
            deepest = max(deepest, float(-out.min()))
    return deepest


def turn_between(a: np.ndarray, b: np.ndarray) -> float:
    """Degrees between two frames' rotations."""
    return math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(a[:3, :3].T @ b[:3, :3]) - 1.0) / 2.0))))


# ---------------------------------------------------------------------------
# The hold
# ---------------------------------------------------------------------------

@dataclass
class Hold:
    """One frame's hold: each hand's gap to the gun, the left-hand target's gap to the gun and to the hand, the reach
    to it over the arm's length, the gun's depth in the torso, its frame in the chest's (first person: the camera's),
    the left-hand IK on, the player's Look in first person."""
    left: float
    right: float
    target: float
    pull: float
    reach: float
    depth: float
    weapon: np.ndarray
    ik: bool = True
    look: 'first.Look | None' = None

    def lines(self) -> list:
        """The hold in words."""
        hands = f'Left hand to gun {self.left:.1f}, right hand {self.right:.1f}'
        if self.look:
            return [hands, *self.look.lines()]
        return [hands,
                f'Left target to gun {self.target:.1f}, to hand {self.pull:.1f}, reach {self.reach:.0%} of the arm'
                if self.ik else 'Left-hand IK off in the game here',
                f'Gun in torso {self.depth:.1f}']


def hold_of(world: list, dst: Skeleton, gun: tuple, body=(), before: 'list | None' = None,
            ik: bool = True, place: str = CHEST) -> Hold:
    """The Hold of a body at `world` (Rig.frames) holding `gun` (Held.mesh), `body` its posed torso Parts; the arm's
    pull and reach from the frames `before` the left-hand IK, `ik` whether it runs, `place` the bone its place is in."""
    at = lambda bone: world[dst.index[bone]]
    points, tris = gun
    placed = points @ at(WEAPON)[:3, :3] + at(WEAPON)[3, :3]
    gap = lambda bone: surface_gap(placed, tris, at(bone)[3, :3])
    shoulder, elbow, hand = ((before or world)[dst.index[b]][3, :3] for b in LEFT_ARM)
    target = at(IK_LEFT)[3, :3]
    length = float(np.linalg.norm(elbow - shoulder) + np.linalg.norm(hand - elbow))
    return Hold(gap(GRIP_FINGER), gap(RIGHT_FINGER), gap(IK_LEFT), float(np.linalg.norm(target - hand)),
                float(np.linalg.norm(target - shoulder)) / length, depth_in(body, placed) if len(placed) else 0.0,
                at(WEAPON) @ np.linalg.inv(at(place)), ik)


def jump(hold: Hold, idle: 'Hold | None') -> tuple:
    """(units, degrees) from where `idle` holds the gun in the chest's frame."""
    if idle is None:
        return 0.0, 0.0
    return float(np.linalg.norm(hold.weapon[3, :3] - idle.weapon[3, :3])), turn_between(hold.weapon, idle.weapon)


def hands(ours: Hold, theirs: Hold) -> list:
    """warnings() of a hand off the weapon where FO4's is on its own."""
    out = []
    for side in ('left', 'right'):
        mine, own = getattr(ours, side), getattr(theirs, side)
        if own <= ON_GUN and mine > own + LOOSE:
            out.append((side, mine - own, f'{side} hand {mine:.1f} from the gun (FO4 {own:.1f})'))
    return out


def torso(ours: Hold, theirs: Hold) -> list:
    """warnings() of the weapon deeper in the torso than FO4's."""
    if ours.depth <= theirs.depth + DEEPER:
        return []
    return [('torso', ours.depth - theirs.depth, f'gun {ours.depth:.1f} into the torso (FO4 {theirs.depth:.1f})')]


def view(clip: str, ours: Hold, theirs: Hold) -> list:
    """warnings() of the player's view, none in third person."""
    return first.warnings(ours.look, theirs.look, first.SIGHTED in clip) if ours.look and theirs.look else []


def warnings(clip: str, ours: Hold, theirs: Hold, idles: tuple = (None, None)) -> list:
    """[(kind (KINDS), units beyond FO4's, text)] of what our hold in `clip` does worse than FO4's clip on its own gun
    (`idles`: (ours, theirs) in the ready idle); arms overstretched count per cent."""
    if any(word in clip for word in WORKING):
        return []
    out = hands(ours, theirs)
    if ours.ik and theirs.pull <= ON_GUN and ours.pull > max(PULLED, theirs.pull + LOOSE):
        out.append(('pull', ours.pull - theirs.pull, f'left arm pulled {ours.pull:.1f} to its target'))
    if ours.ik and theirs.pull <= ON_GUN and theirs.reach < STRETCHED <= ours.reach:
        out.append(('reach', 100.0 * (ours.reach - 1.0), f'left target out of reach ({ours.reach:.0%} of the arm)'))
    return out + torso(ours, theirs) + view(clip, ours, theirs) + _jumps(clip, jump(ours, idles[0]), jump(theirs, idles[1]))


def _jumps(clip: str, ours: tuple, theirs: tuple) -> list:
    """The warning when a ready clip jumps (jump()) beyond what FO4's own does."""
    if 'ready' not in clip or 'relaxed' in clip:
        return []
    if ours[0] - theirs[0] > JUMPED or ours[1] - theirs[1] > TURNED:
        return [('jump', max(ours[0] - theirs[0], 0.0), f'gun {ours[0]:.0f} units and {ours[1]:.0f} degrees from our '
                 f'ready idle (FO4 {theirs[0]:.0f} and {theirs[1]:.0f})')]
    return []
