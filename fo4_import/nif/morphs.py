"""FNV's morphed shapes as shapes skinned to sliding bones, made on the source mesh before it converts.

A NiGeomMorpherController shows a shape at its first morph plus each other
one times its weight. Fallout 4 has no such controller. So a few bones that
only slide follow the paths of a few of the shape's vertices through the
blend, and every other vertex is weighted to some of those bones and one at
rest. The bones' tracks take the weights' place in each sequence, or run by
themselves as the morph did.

See: docs/fork/fo4_pipeline.md#morphs
"""

import copy
from itertools import combinations
from typing import NamedTuple

import numpy as np
from pyffi.formats.nif import NifFormat

from fo4_import.nif.animation import VERTEX_BONES, manager_of, multi_target
from fo4_import.nif.fnv_file import parent_map
from fo4_import.nif.fnv_schema import klass
from fo4_import.nif.own_motion import animated, runs_alone
from fo4_import.nif.shader_anim import LINEAR, MANAGED, UNSET, curve

#: The sliding bones a shape may have; how far a vertex may be from its path: of the longest path, and in units.
MOST_BONES, CLOSE, CLOSEST = 40, 0.005, 0.05
#: Samples per second of a blend between its keys.
FPS = 30


# ---------------------------------------------------------------------------
# Values, as the source mesh's own hold them
# ---------------------------------------------------------------------------

class Run(NamedTuple):
    """What drives a morph: its sample times, every morph's weight at each, and the sequence it is (None: the
    morph's own controller)."""
    times: np.ndarray
    weights: np.ndarray
    sequence: object


class Key(NamedTuple):
    """A translation key."""
    time: float
    value: object


class Point(NamedTuple):
    """A key's value."""
    x: float
    y: float
    z: float


class Weight(NamedTuple):
    """A vertex's weight on a bone."""
    index: int
    weight: float


# ---------------------------------------------------------------------------
# A mesh
# ---------------------------------------------------------------------------

def as_bones(root) -> None:
    """Skin each shape under FNV `root` that morphs, and has no skin of its own, to sliding bones under its parent,
    driven as the morph was."""
    parents, manager, alone = parent_map(root), manager_of(root), animated(root)
    for geom in [g for g in root.tree() if isinstance(g, NifFormat.NiTriBasedGeom) and g.skin_instance is None]:
        controller = _morpher(geom)
        runs = _runs(controller, manager, alone) if controller is not None else []
        paths = vertex_paths(geom, controller.data, runs) if runs else np.zeros((1, 1, 3))
        longest = float(np.linalg.norm(paths, axis=2).max())
        if longest < CLOSEST:
            continue
        close = max(CLOSEST, CLOSE * longest)
        chosen, weights = followed(paths, close)
        bones = _skinned(geom, parents.get(id(geom), root), root, weights)
        turned = paths[chosen] @ np.array(geom.get_transform().as_list())[:3, :3]
        for run, tracks in zip(runs, np.split(turned, np.cumsum([len(r.times) for r in runs])[:-1], axis=1)):
            _drive(bones, [slide(run.times, track, close) for track in tracks], run.sequence, controller)
        if any(run.sequence is not None for run in runs):
            _announced(manager, bones)


def _morpher(geom):
    """FNV `geom`'s NiGeomMorpherController with morphs, or None."""
    controller = geom.controller
    while controller is not None and type(controller).__name__ != 'NiGeomMorpherController':
        controller = controller.next_controller
    return controller if controller is not None and controller.data is not None and len(controller.data.morphs) > 1 \
        else None


def _runs(controller, manager, alone: bool) -> list:
    """The Runs of morph `controller`: each of `manager`'s sequences that drives it, or itself when it runs (`alone`:
    in a mesh whose controllers do)."""
    if not controller.flags & MANAGED:
        if not (alone and runs_alone(controller)):
            return []
        own = [getattr(w, 'interpolator', w) for w in controller.interpolator_weights or controller.interpolators]
        return [_run(dict(enumerate(own)), controller, None)]
    names = [morph.frame_name for morph in controller.data.morphs]
    driven = [(seq, {names.index(cb.variable_2): cb.interpolator for cb in _links(seq, controller)
                     if cb.variable_2 in names}) for seq in (manager.controller_sequences if manager else [])]
    return [_run(weights, seq, seq, len(names)) for seq, weights in driven if weights]


def _links(seq, controller) -> list:
    """FNV sequence `seq`'s controlled blocks of `controller`."""
    return [cb for cb in seq.controlled_blocks if cb.controller is controller]


def _run(interps: dict, span, sequence, count: int = 0) -> Run:
    """The Run of weight interpolators `interps` ({morph: FNV interpolator}) over `span`'s start and stop, FPS
    samples a second and every key's time; the first morph is shown in full."""
    start, stop = float(span.start_time), float(span.stop_time)
    keys = [k.time for i in interps.values() if i is not None and i.data is not None for k in i.data.data.keys]
    times = np.unique([t for t in (*np.linspace(start, stop, max(2, round((stop - start) * FPS) + 1)), *keys)
                       if start <= t <= stop])
    weights = np.zeros((len(times), max(count, len(interps))))
    for morph, interp in interps.items():
        weights[:, morph] = curve(interp, times)
    weights[:, 0] = 1.0
    return Run(times, weights, sequence)


def vertex_paths(geom, morphs, runs: list) -> np.ndarray:
    """How far each vertex of FNV `geom` is from its stored place (vertices x samples x 3) at every sample of `runs`,
    one run after the other, as NiMorphData `morphs` move it."""
    shapes = np.array([[(v.x, v.y, v.z) for v in morph.vectors] for morph in morphs.morphs])
    shapes[0] -= [(v.x, v.y, v.z) for v in geom.data.vertices]
    weights = np.vstack([run.weights[:, :len(shapes)] for run in runs])
    return np.einsum('sm,mvc->vsc', weights, shapes)


# ---------------------------------------------------------------------------
# Which vertices lead
# ---------------------------------------------------------------------------

def followed(paths: np.ndarray, close: float) -> tuple:
    """(the rows of `paths` bones take, every row's weights on them) so that no row is farther than `close` from
    its blend, MOST_BONES allowing; what a row's weights leave of 1 is a resting bone's."""
    flat = paths.reshape(len(paths), -1)
    chosen, weights = [], np.zeros((len(flat), MOST_BONES))
    off, left = np.einsum('ij,ij->i', flat, flat), np.linalg.norm(paths, axis=2).max(axis=1)
    while len(chosen) < MOST_BONES and left.max() > close:
        chosen.append(int(left.argmax()))
        _take_in(flat, flat[chosen], weights, off)
        blend = (weights[:, :len(chosen)] @ flat[chosen]).reshape(paths.shape)
        left = np.linalg.norm(paths - blend, axis=2).max(axis=1)
    return chosen, weights[:, :len(chosen)]


def _take_in(flat: np.ndarray, bones: np.ndarray, weights: np.ndarray, off: np.ndarray) -> None:
    """Move the rows of `flat` that the newest of `bones`, with up to VERTEX_BONES - 2 others, follows better: their
    `weights` and squared distances `off` change in place."""
    newest, gram, toward = len(bones) - 1, bones @ bones.T, bones @ flat.T
    energy, rows = np.einsum('ij,ij->i', flat, flat), np.arange(len(flat))
    for others in range(VERTEX_BONES - 1):
        sets = np.array([(*c, newest) for c in combinations(range(newest), others)])
        if not len(sets):
            continue
        solve = gram[sets[:, :, None], sets[:, None, :]] + 1e-9 * gram.trace() * np.eye(others + 1)
        share = np.linalg.solve(solve, toward[sets])
        gain = np.einsum('qrn,qrn->qn', share, toward[sets])
        gain[(share < -1e-6).any(axis=1) | (share.sum(axis=1) > 1 + 1e-6)] = -np.inf
        best = gain.argmax(axis=0)
        mine = np.flatnonzero(energy - gain[best, rows] < off - 1e-9 * energy)
        off[mine] = (energy - gain[best, rows])[mine]
        weights[mine] = 0.0
        weights[mine[:, None], sets[best[mine]]] = np.clip(share[best[mine], :, mine], 0.0, 1.0)


# ---------------------------------------------------------------------------
# The bones
# ---------------------------------------------------------------------------

def _skinned(geom, parent, root, weights: np.ndarray) -> list:
    """Skin FNV `geom` by `weights` to new nodes under its `parent`: [a resting one, one per column]."""
    rest = np.clip(1.0 - weights.sum(axis=1), 0.0, 1.0)
    skin, bones = klass('NiSkinInstance')(), []
    skin.skeleton_root, skin.data = root, klass('NiSkinData')()
    for k, column in enumerate(np.column_stack([rest, weights]).T):
        bone, entry = klass('NiNode')(), klass('SkinData')()
        bone.name, bone.scale = geom.name + b' Bend%02d' % k, 1.0
        bone.rotation.set_identity()
        entry.set_transform(geom.get_transform())
        entry.vertex_weights = [Weight(i, float(w)) for i, w in enumerate(column) if w > 0]
        skin.data.bone_list = [*skin.data.bone_list, entry]
        bones.append(bone)
    skin.bones, geom.skin_instance = bones, skin
    parent.children = [*parent.children, *bones]
    return bones


def slide(times: np.ndarray, track: np.ndarray, close: float):
    """An FNV NiTransformInterpolator sliding along `track` (a place at each of `times`), with the keys a straight
    line between two would miss by more than `close`."""
    kept, todo = {0, len(times) - 1}, [(0, len(times) - 1)]
    while todo:
        a, b = todo.pop()
        part = (times[a:b + 1] - times[a]) / max(times[b] - times[a], 1e-9)
        off = np.linalg.norm(track[a:b + 1] - track[a] - part[:, None] * (track[b] - track[a]), axis=1)
        worst = a + int(off.argmax())
        if off.max() > close:
            kept.add(worst)
            todo += [(a, worst), (worst, b)]
    interp, data = klass('NiTransformInterpolator')(), klass('NiTransformData')()
    interp.translation = Point(*map(float, track[0]))
    interp.rotation.w = interp.rotation.x = interp.rotation.y = interp.rotation.z = interp.scale = UNSET
    data.translations.keys = [Key(float(times[i]), Point(*map(float, track[i]))) for i in sorted(kept)]
    data.translations.num_keys, data.translations.interpolation = len(kept), LINEAR
    interp.data = data
    return interp


def _drive(bones: list, slides: list, sequence, controller) -> None:
    """Slide `bones` (the first rests) by interpolators `slides`: in FNV `sequence` beside morph `controller`'s own
    blocks, or with none by controllers of their own that run as it does."""
    links = []
    for bone, interp in zip(bones[1:], slides):
        if sequence is None:
            own = bone.controller = klass('NiTransformController')()
            _timed(own, controller)
            own.target, own.interpolator = bone, interp
            continue
        link = copy.copy(_links(sequence, controller)[0])
        link.node_name, link.controller, link.interpolator = bone.name, None, interp
        link.controller_type, link.property_type = b'NiTransformController', b''
        link.variable_1, link.variable_2 = b'', b''
        links.append(link)
    if sequence is not None:
        sequence.controlled_blocks = [*sequence.controlled_blocks, *links]


def _timed(controller, like) -> None:
    """Give FNV `controller` the flags and timing of `like`."""
    for name in ('flags', 'frequency', 'phase', 'start_time', 'stop_time'):
        setattr(controller, name, getattr(like, name))


def _announced(manager, bones: list) -> None:
    """Name `bones` in FNV `manager`'s object palette and among its multi-target controller's targets, which a mesh
    that only morphs lacks."""
    for bone in bones:
        entry = klass('AVObject')()
        entry.name, entry.av_object = bone.name, bone
        manager.object_palette.objs = [*manager.object_palette.objs, entry]
    multi = multi_target(manager)
    if multi is None:
        multi = klass('NiMultiTargetTransformController')()
        _timed(multi, manager)
        multi.target, multi.next_controller, manager.next_controller = manager.target, manager.next_controller, multi
    multi.extra_targets = [*multi.extra_targets, *bones]
