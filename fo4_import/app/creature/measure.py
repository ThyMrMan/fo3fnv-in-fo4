"""What is wrong with a converted creature: each clip of a Session against FNV's, and the body and rig themselves.

A warning is (kind, size, words); sizes of one kind compare, in units unless the words say otherwise.

See: docs/fork/fo4_creature_viewer.md#measures
"""

import numpy as np

from asset_convert.havok.kf_decode import ACCUM_ROOT_BONES
from fo4_import.app.creature.trial import LOOPED
from fo4_import.rig.assets import fo4_name
from fo4_import.rig.behavior import shot_times

#: A clip's warnings, then the rig's.
KINDS = ('unwritten', 'body', 'bone', 'motion', 'floor', 'slide', 'loop', 'jump', 'held', 'speed', 'hit', 'sound')
RIG_KINDS = ('shape', 'texture', 'rest', 'skeleton', 'ragdoll')
#: Units a vertex, a bone, the root's travel and the lowest point may differ from FNV's.
VERTEX, BONE, TRAVEL, FLOOR = 1.5, 0.25, 0.5, 1.0
#: Degrees a bone may turn and the root may face apart from FNV's.
TURN = 2.0
#: Degrees, and units, an untracked bone's rest may be from the idle's before the clip shows it.
HELD_TURN, HELD_PLACE = 5.0, 1.0
#: The clips the graph plays out of combat; the rest blend with the combat idle.
CALM = ('Idle', 'TurnLeft', 'TurnRight', 'WalkForward', 'RunForward', 'WalkBackward', 'Talk')
#: A loop's seam: units, and how many times the clip's usual step between frames, it may jump.
SEAM, SEAM_STEPS = 2.0, 3.0
#: The share of the body's longest side a clip may start or end from the idle it blends with.
JUMP = 0.35
#: Units above the lowest point that count as on the ground, and the share of the speed feet may slide past FNV's.
GROUND, SLIDE = 2.0, 0.1
#: Run over walk speed below which the graph's speed blend has nothing to choose by.
FASTER = 1.05
#: Frames skipped between two whole-body comparisons, and seconds before its end an attack's state ends.
STRIDE, ATTACK_END = 4, 0.1
WALKS = ('WalkForward', 'RunForward', 'WalkBackward')


# ---------------------------------------------------------------------------
# Poses
# ---------------------------------------------------------------------------

def turned(a: np.ndarray, b: np.ndarray) -> float:
    """Degrees between the rotations of frames `a` and `b`."""
    ra, rb = (m[:3, :3] / np.linalg.norm(m[:3, :3], axis=1, keepdims=True) for m in (a, b))
    return float(np.degrees(np.arccos(np.clip((np.trace(ra @ rb.T) - 1) / 2, -1.0, 1.0))))


def bones(session, role: str) -> list:
    """The bone farthest from FNV's over `role`, as a warning: by place, else by turn."""
    place, turn = (0.0, '', 0), (0.0, '', 0)
    for f in range(session.clip(role)[0].count):
        mine, own = session.frames(role, f)
        for name in mine.keys() & own.keys():
            place = max(place, (float(np.linalg.norm(mine[name][3, :3] - own[name][3, :3])), name, f))
            turn = max(turn, (turned(mine[name], own[name]), name, f))
    if place[0] > BONE:
        return [('bone', place[0], f'{place[1]} {place[0]:.1f} units from FNV\'s at frame {place[2]}')]
    return [('bone', turn[0], f'{turn[1]} turned {turn[0]:.0f} degrees from FNV\'s at frame {turn[2]}')] \
        if turn[0] > TURN else []


def body(session, role: str) -> list:
    """Warnings of `role`'s whole body against FNV's: the farthest vertex and the lowest point."""
    out, low = (0.0, 0), (0.0, 0.0, 0.0)
    last = session.clip(role)[0].count - 1
    for f in sorted({*range(0, last + 1, STRIDE), last}):
        mine, own = session.points(role, f)
        if len(mine):
            out = max(out, (float(np.linalg.norm(mine - own, axis=1).max()), f))
            low = max(low, (float(own[:, 2].min() - mine[:, 2].min()), mine[:, 2].min(), own[:, 2].min()))
    return ([('body', out[0], f'a vertex {out[0]:.1f} units from FNV\'s at frame {out[1]}')] if out[0] > VERTEX else []) \
        + ([('floor', low[0], f'lowest point {low[1]:.1f}, FNV {low[2]:.1f}')] if low[0] > FLOOR else [])


def base_of(session, role: str) -> str:
    """The idle `role` blends with."""
    return 'CombatIdle' if role not in CALM and 'CombatIdle' in session.trial.clips else 'Idle'


def held(session, role: str) -> list:
    """A warning of a drawn bone `role` has no track for, shown at the skeleton's rest: FNV keeps the pose the clip
    before gave it, here the idle's.
    See: docs/fork/fo4_creature_viewer.md#held
    """
    base, own = session.clip(base_of(session, role)), session.clip(role)[1]
    if base is None or base[1] is own:
        return []
    out = []
    for name in session.theirs.drawn() - own.tracks.keys() - set(ACCUM_ROOT_BONES):
        rest = session.theirs.nodes[name][1]
        idle = base[1].local(name, 0, rest)
        turn, place = turned(rest, idle), float(np.linalg.norm(rest[3, :3] - idle[3, :3]))
        if turn > HELD_TURN or place > HELD_PLACE:
            out.append((turn, f'{name} {turn:.0f} degrees {place:.1f} units'))
    return [('held', max(out)[0], f'no track for {", ".join(w for _, w in sorted(out, reverse=True)[:6])} off '
                                  f'{base_of(session, role)}')] if out else []


def jump(session, role: str) -> list:
    """A warning when a played-once clip starts or ends far from the idle it blends with."""
    base = base_of(session, role)
    if role in LOOPED or session.clip(base) is None:
        return []
    idle, _ = session.frames(base, 0)
    shown, apart = {fo4_name(b) for b in session.theirs.drawn()} & idle.keys(), []
    for word, f in (('starts', 0), ('ends', session.clip(role)[0].count - 1)):
        mine, _ = session.frames(role, f)
        size, bone = max(((float(np.linalg.norm(mine[b][3, :3] - idle[b][3, :3])), b) for b in shown), default=(0.0, ''))
        apart.append((size, f'{word} with {bone} {size:.0f} units from {base}'))
    size, words = max(apart)
    return [('jump', size, words)] if size > JUMP * float(session.sides.max()) else []


def loop(session, role: str) -> list:
    """A warning when looping clip `role` jumps from its last frame to its first."""
    if role not in LOOPED:
        return []
    clip = session.clip(role)[0]
    names = list(session.rest[0])
    at = [np.array([m[3, :3] for m in session.ours.frames(clip, f).values()]) for f in range(clip.count)]
    steps = [float(np.linalg.norm(b - a, axis=1).max()) for a, b in zip(at, at[1:])] or [0.0]
    seam, bone = max(zip(np.linalg.norm(at[0] - at[-1], axis=1).tolist(), names))
    return [('loop', seam, f'{bone} jumps {seam:.1f} units where it loops (a usual frame {np.median(steps):.1f})')] \
        if seam > max(SEAM, SEAM_STEPS * float(np.median(steps))) else []


# ---------------------------------------------------------------------------
# Movement
# ---------------------------------------------------------------------------

def motion(session, role: str) -> list:
    """Warnings of `role`'s root motion against FNV's."""
    mine, own = session.clip(role)
    if len(mine.motion) != len(own.motion):
        return [('motion', abs(len(mine.motion) - len(own.motion)), f'{len(mine.motion)} samples, FNV {len(own.motion)}')]
    apart = float(np.linalg.norm(mine.motion[:, :3] - own.motion[:, :3], axis=1).max())
    facing = float(np.degrees(np.abs(mine.motion[:, 3] - own.motion[:, 3]).max()))
    return [('motion', apart, f'root {apart:.1f} units, {facing:.0f} degrees from FNV\'s')] \
        if apart > TRAVEL or facing > TURN else []


def speed(clip) -> float:
    """Units a second `clip`'s root travels."""
    return float(np.linalg.norm(clip.motion[-1][:3] - clip.motion[0][:3])) / max(clip.duration, 1e-6)


def slides(session, role: str) -> tuple:
    """(our, FNV's) share of its speed that the points of `role` on the ground slide; zeros for no travel."""
    clips = session.clip(role)
    if speed(clips[1]) < 1.0:
        return 0.0, 0.0
    sums = np.zeros((2, 2))
    before = session.points(role, 0)
    for f in range(1, clips[0].count):
        now = session.points(role, f)
        for k, clip in enumerate(clips):
            down = (before[k][:, 2] < before[k][:, 2].min() + GROUND) & (now[k][:, 2] < now[k][:, 2].min() + GROUND)
            step = session.travel(clip, f) - session.travel(clip, f - 1)
            if down.any():
                sums[k] += float(np.median(np.linalg.norm((now[k] - before[k] + step)[down][:, :2], axis=1))), 1
        before = now
    frame = [speed(c) * c.duration / max(c.count - 1, 1) for c in clips]
    return tuple(float(total / max(count, 1) / max(step, 1e-6)) for (total, count), step in zip(sums, frame))


def walking(session, role: str) -> list:
    """Warnings of a walk or run: feet sliding past FNV's, a run no faster than the walk."""
    out = []
    if role in WALKS:
        mine, own = slides(session, role)
        out += [('slide', mine - own, f'feet slide {mine:.0%} of its speed, FNV {own:.0%}')] if mine > own + SLIDE else []
    walk = session.clip('WalkForward') if 'WalkForward' in session.trial.clips else None
    if role == 'RunForward' and walk and 0 < speed(session.clip(role)[0]) < FASTER * speed(walk[0]):
        out.append(('speed', speed(walk[0]), f'runs {speed(session.clip(role)[0]):.0f} a second, walks {speed(walk[0]):.0f}'))
    return out


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

def hits(session, role: str) -> list:
    """Warnings of an attack that never lands, or lands after its state has ended; of a gun that never fires."""
    own = session.clip(role)[1]
    if role in session.trial.guns:
        return [] if shot_times(own.keys) else [('hit', 1.0, 'its gun never fires (no Hit or Fire key)')]
    if role not in session.trial.attacks:
        return []
    times = [t for t, key in own.keys if key.strip().lower() == 'hit']
    end = own.duration - ATTACK_END
    if not times:
        return [('hit', 1.0, 'never lands (no Hit key)')]
    return [('hit', max(times) - end, f'lands at {max(times):.2f} s, its state ends at {end:.2f}')] \
        if max(times) > end else []


def warnings(session, role: str) -> list:
    """Every warning of clip `role`."""
    if session.clip(role) is None:
        return [('unwritten', 1.0, 'not written: ' + session.trial.failed.get(role, 'no file'))]
    out = [w for check in (bones, body, motion, walking, loop, jump, held, hits) for w in check(session, role)]
    silent = session.trial.silent.get(role, [])
    return out + ([('sound', len(silent), 'no sound for ' + ', '.join(silent))] if silent else [])


# ---------------------------------------------------------------------------
# The body and the rig
# ---------------------------------------------------------------------------

def looks(session, materials) -> list:
    """Warnings of the body's look: shapes FNV draws that are gone, shapes with no texture."""
    plain = sorted({p.name for p in session.ours.parts() if materials.surface(p).diffuse is None})
    lost = session.lost()
    return ([('shape', len(lost), 'not in our body: ' + ', '.join(lost))] if lost else []) \
        + ([('texture', len(plain), 'no texture: ' + ', '.join(plain))] if plain else [])


def skeletons(session) -> list:
    """Warnings of skeleton.nif against skeleton.hkx at rest, and of the body at rest against FNV's."""
    nif = session.nif_rest()
    apart = [(float(np.linalg.norm(nif[n.lower()] - f[3, :3])), n) for n, f in session.rest[0].items()
             if n.lower() in nif and n not in session.repeated]
    gone = sorted(n for n in session.rest[0] if n.lower() not in nif)
    far, bone = max(apart, default=(0.0, ''))
    mine, own = session.points('', 0)
    rest = float(np.linalg.norm(mine - own, axis=1).max()) if len(mine) else 0.0
    return ([('skeleton', far, f'{bone} is {far:.1f} units apart in skeleton.nif and skeleton.hkx')] if far > BONE else []) \
        + ([('skeleton', len(gone), 'not in skeleton.nif: ' + ', '.join(gone))] if gone else []) \
        + ([('rest', rest, f'a vertex {rest:.1f} units from FNV\'s at rest')] if rest > VERTEX else [])


def ragdolls(session) -> list:
    """Warnings of FNV ragdoll bodies ours lacks, and of pose bones outside the ragdoll."""
    ragdoll = set(session.trial.ragdoll)
    gone, out = sorted(session.fnv_bodies() - ragdoll), sorted(set(session.trial.pose_bones) - ragdoll)
    return ([('ragdoll', len(gone), 'not in the ragdoll: ' + ', '.join(gone))] if gone else []) \
        + ([('ragdoll', len(out), 'pose bones outside the ragdoll: ' + ', '.join(out))] if out else [])


def rig_warnings(session, materials) -> list:
    """Every warning of the body and the rig."""
    return looks(session, materials) + skeletons(session) + ragdolls(session)
