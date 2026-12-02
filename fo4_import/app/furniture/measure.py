"""Where a spot's two bodies touch: how far hands, feet and seat are off what is under them, ours against FNV's.

A warning is (kind, size, words); sizes are in units unless the words say otherwise.

See: docs/fork/fo4_furniture_viewer.md#measures
"""

import re

import numpy as np

from fo4_import.app.furniture.spots import FURNITURE, IDLE

#: The kinds of warnings.
KINDS = ('nothing', 'hand', 'foot', 'seat', 'place', 'limb', 'seam')
#: {region: (our bones, FNV's) its points follow}, by full name.
REGIONS = {'left hand': (r'LArm_(Hand|Finger\d+)(_skin)?', r'Bip01 L (Hand|Finger\d+|Thumb\d+)'),
           'right hand': (r'RArm_(Hand|Finger\d+)(_skin)?', r'Bip01 R (Hand|Finger\d+|Thumb\d+)'),
           'feet': (r'[LR]Leg_(Foot|Toe1)(_skin)?', r'Bip01 [LR] (Foot|Toe0)'),
           'seat': (r'(Pelvis|[LR]Leg_Thigh|[LR]Butt\w*|Pelvis_\w+)(_skin)?', r'Bip01 (Pelvis|[LR] Thigh)')}
#: Which kind a region's warnings are.
KIND_OF = {'left hand': 'hand', 'right hand': 'hand', 'feet': 'foot', 'seat': 'seat'}
#: FNV's region counts as touching within TOUCH of a surface; ours is flagged OFF further from it than FNV's.
TOUCH, OFF = 4.0, 2.5
#: Units an idle's hands and feet may be from FNV's, and a standing furniture's COM from FNV's pelvis, level.
LIMB, PLACE = 6.0, 12.0
#: Points of a region felt at most, and how often a moving clip is compared, in frames.
POINTS, STRIDE = 160, 10
#: (our bone, FNV's) compared in an idle.
LIMBS = (('LArm_Hand', 'Bip01 L Hand'), ('RArm_Hand', 'Bip01 R Hand'), ('LLeg_Foot', 'Bip01 L Foot'),
         ('RLeg_Foot', 'Bip01 R Foot'))


def our_points(session, frames: dict, pattern: str) -> np.ndarray:
    """Our body's vertices following mostly the bones `pattern` names, at `frames`."""
    out = []
    for skin in session.ours.skins:
        hit = np.array([bool(re.fullmatch(pattern, n)) for n in skin.names])
        share = (skin.weights * hit[skin.bones]).sum(1)
        out.append(skin.placed(frames)[share > 0.5])
    return np.vstack(out)


def fnv_points(session, frames: dict, pattern: str) -> np.ndarray:
    """FNV's body's vertices following mostly the nodes `pattern` names, at `frames`."""
    out = [np.zeros((0, 3))]
    for skin in session.theirs.skins:
        share = sum((w for n, w in skin.weights.items() if re.fullmatch(pattern, n)), np.zeros(len(skin.points)))
        out.append(skin.placed(frames)[share > 0.5])
    return np.vstack(out)


def gap(around, points: np.ndarray, floor: float) -> float:
    """How far the nearest of `points` is over what is under it (`floor` the ground); negative when it sinks in."""
    if not len(points):
        return float('inf')
    points = points[np.argsort(points[:, 2])]
    points = np.vstack([points[:POINTS], points[POINTS::max(1, len(points) // POINTS)]])
    return float((points[:, 2] - np.maximum(around.under(points), floor)).min())


def contacts(session, name: str, frame: int) -> dict:
    """{region: (our gap, FNV's)} at `frame` of clip `name`, None for a missing side."""
    mine, own = session.frames(name, frame)
    floors, out = (session.spot.ours[2], session.spot.theirs[2]), {}
    for region, (ours, theirs) in REGIONS.items():
        out[region] = (gap(session.around, our_points(session, mine, ours), floors[0]) if mine else None,
                       gap(session.around, fnv_points(session, own, theirs), floors[1]) if own else None)
    return out


def warnings(session, name: str) -> list:
    """What is wrong with clip `name` of the session's spot."""
    spot = session.spot
    if not spot.clips:
        return [('nothing', 1.0, 'no Fallout 4 animation plays here')] if spot.held else []
    mine, own = session.clip(name)
    if mine is None:
        return [('nothing', 1.0, f'{name} has no file')]
    if own is None:
        return []
    return limbs(session, name) if spot.kind == IDLE else touches(session, name)


def touches(session, name: str) -> list:
    """Regions FNV's actor rests on something that ours stands off (hands only of one standing: a seated one's are the
    pose's), and a body standing elsewhere."""
    frame, out = session.count(name) // 2, []
    found = contacts(session, name, frame)
    seated = abs(found['seat'][1]) < TOUCH
    for region, (ours, theirs) in found.items():
        if abs(theirs) < TOUCH and ours > max(0.0, theirs + OFF) and not (seated and KIND_OF[region] == 'hand'):
            out.append((KIND_OF[region], ours - theirs, f'{region} {ours:.1f} over the surface, FNV\'s {theirs:.1f}'))
    mine, own = session.frames(name, frame)
    apart = float(np.linalg.norm((mine['COM'] - own['Bip01 Pelvis'])[3, :2]))
    if session.spot.kind == FURNITURE and apart > PLACE:
        out.append(('place', apart, f'body {apart:.0f} from FNV\'s'))
    return out


def limbs(session, name: str) -> list:
    """The hand or foot of an idle farthest from FNV's over the frames both play, when past LIMB."""
    worst = (0.0, '', 0)
    for frame in range(0, min(c.count for c in session.clip(name)), STRIDE):
        mine, own = session.frames(name, frame)
        worst = max(worst, *((float(np.linalg.norm(mine[a][3, :3] - own[b][3, :3])), a, frame) for a, b in LIMBS
                             if a in mine and b in own))
    return [('limb', worst[0], f'{worst[1]} {worst[0]:.1f} from FNV\'s at frame {worst[2]}')] if worst[0] > LIMB else []


def words(session, name: str, frame: int) -> str:
    """The contacts of both bodies at `frame`, in words."""
    show = lambda v: '-' if v is None or not np.isfinite(v) else f'{v:.1f}'
    return 'Over the surface, ours / FNV\'s: ' + ', '.join(
        f'{region} {show(a)} / {show(b)}' for region, (a, b) in contacts(session, name, frame).items())
