"""An FNV headgear mesh (hat, glasses, mask) as a Fallout 4 worn one, skinned to the head.

FNV draws headgear as a rigid mesh in its head's frame: the race head mesh's
(characters\\head\\headhuman.nif), which an NPC's .egm then moves with the
face; or skinned, in its skeleton's space, which the Bip01 Head skin
transforms of its shapes and of the head mesh carry into that frame
(head_frame; every bone's part then moves with the head). Fallout 4 draws
worn meshes skinned: a BSSubIndexTriShape on a stub of
skeleton nodes, its vertices in model space shifted to the HEAD bone
(vanilla BaseMaleHead.nif, Raider02MaskM.nif). The converted mesh is carried
across by the fit of FO4's base head onto FNV's mean head (face.bake.align),
one per sex, then shifted by how FO4's whole head (face and head rear)
differs from FNV's near it. A hat that hides hair is tipped back about its
front brim until its back brim is no higher than vanilla's highest (FO4
cuts the hair under a hat just below that), and every vertex is kept at
least as far outside FO4's head as it was outside FNV's. It is weighted
as FO4's head skin nearest it, so it grows with the skull (HeadFit.weights).
Its segments are vanilla head items': an empty one,
then one with every triangle under the item's first FO4 slot.

See: docs/fork/fo4_spikes.md#spike-4-headgear
"""

import functools
import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fo4_import.base.ba2 import Archives
from fo4_import.base.install import game_archives
from fo4_import.nif import fnv_file
from scipy.spatial import cKDTree

from fo4_import.face.bake import align, interpolate, positions, surface, triangles
from fo4_import.face.fnv_head import head
from fo4_import.nif import file as nif_file
from fo4_import.nif.blocks import NONE, SHADER_SKINNED, Reader, pack_tri_shape, read_tri_shape
from fo4_import.nif.convert_static import NifFormat
from fo4_import.nif.elric import without_havok, without_shapes
from fo4_import.nif.skin_tight import Skin, over_skin
from fo4_import.pipeline.export_index import asset_root

#: A child of either sex, a third wearer beside the sexes. See: docs/fork/fo4_pipeline.md#child-bodies
CHILD = 'child'
#: Per sex: FO4's base head (in Fallout 4 - Meshes.ba2) and FNV's human head (under the export's meshes).
FO4_HEADS = {'male': 'meshes\\actors\\character\\characterassets\\basemalehead.nif',
             'female': 'meshes\\actors\\character\\characterassets\\basefemalehead.nif',
             CHILD: 'meshes\\actors\\character\\characterassets\\childmalehead.nif'}
FNV_HEADS = {'male': 'characters\\head\\headhuman.nif', 'female': 'characters\\head\\headfemale.nif',
             CHILD: 'characters\\head\\headchild.nif'}
#: Per sex: FO4's head rear, the back and top of the skull its base head leaves out.
FO4_REARS = {sex: f'meshes\\actors\\character\\characterassets\\faceparts\\{sex}headrear.nif' for sex in FO4_HEADS}
#: FNV head vertices whose shifts a headgear vertex averages (inverse distance), and smoothing passes over them.
NEIGHBOURS, SMOOTH_PASSES = 8, 3
#: Vanilla's highest back brim (degrees off straight back round HEAD) among hats hiding hair: postwomanfhat.nif.
HAIR_SLOT, HAIR_LINE, BRIM_SECTOR = 30, 4.55, 15.0
#: The most a hat is tipped back (radians) and the bisection steps that find the angle.
MAX_TIP, TIP_STEPS = np.radians(20.0), 40
BONE = 'HEAD'
#: FO4's bones that turn as HEAD does, a head's own first: headgear is weighted to these alone (a child's has no HEAD).
SKULL_BONES = (BONE, 'Head_skin')
#: FNV's head bone, which skinned headgear and the race head mesh are skinned to.
FNV_BONE = b'Bip01 Head'
#: Bones a piece of headgear hangs on beside FNV_BONE (the Legion helmets' Spine2): on any other it is clothing.
NECK_BONES = {b'Bip01 Neck', b'Bip01 Neck1', b'Bip01 Spine2'}
#: Vanilla head items' last segment's bone ID (Raider02MaskM.nif, FCaptainsHat.nif).
HEAD_BONE_ID = 0x86B72980
NO_PARENT = 0xFFFFFFFF
#: FNV biped bit (hair, headband, hat, eyeglasses, mask, mouth object) -> FO4 slots (30, HairTop, hides the hair top).
SLOTS = {0: (30, 31, 32), 1: (30,), 9: (46,), 10: (46,), 11: (47,), 14: (48, 49), 16: (49,)}
#: FNV neck, face-jewelry and Body AddOn bits a headgear piece may cover too -> FO4 slots (ACCESSORY_SLOTS).
BESIDE = {8: (50,), 12: (59,), 13: (59,), 15: (50,), 17: (56,), 18: (57,), 19: (58,)}
#: FO4's face slot: hidden, as under FNV's Head bit. See: docs/fork/fo4_replacements.md#full-helmets
FACE_SLOT = 32
#: FNV's hat and mask bits: a hat that is no mask also covers 30, as vanilla's hats do (slots()).
HAT, MASK = 10, 14
#: FNV biped flags of the head and both hands (an outfit covering all three is a whole person), and FO4's hand slots.
HEAD_AND_HANDS, HAND_SLOTS = 0x1 | 0x8 | 0x10, (34, 35)


def whole_person(biped_flags: int) -> bool:
    """Whether an outfit of FNV `biped_flags` brings its own head and hands."""
    return biped_flags & HEAD_AND_HANDS == HEAD_AND_HANDS


def outfit_slots(biped_flags: int) -> tuple:
    """The FO4 slots off the body an FNV outfit covers: its head bits' (SLOTS; any hat's hood also 30), and the
    hands of a whole_person().
    See: docs/fork/fo4_replacements.md#whole-person
    """
    found = {slot for bit, own in SLOTS.items() if biped_flags >> bit & 1 for slot in own}
    found.update((HAIR_SLOT,) if biped_flags >> HAT & 1 else ())
    return tuple(sorted(found.union(HAND_SLOTS if whole_person(biped_flags) else ())))


def slots(biped_flags: int) -> 'tuple | None':
    """The FO4 slots of FNV biped flags that are headgear (SLOTS), beside BESIDE's or not, sorted, a hat that is no
    mask also on 30; None otherwise.
    See: docs/fork/fo4_spikes.md#spike-4-headgear
    """
    bits, known = [i for i in range(32) if biped_flags >> i & 1], {**BESIDE, **SLOTS}
    if not any(b in SLOTS for b in bits) or any(b not in known for b in bits):
        return None
    hair_top = (30,) if HAT in bits and MASK not in bits else ()
    return tuple(sorted({slot for b in bits for slot in known[b]} | set(hair_top)))


def rigid(path: Path) -> bool:
    """Whether the FNV mesh at `path` has no skinned shape (drawn in the head's frame)."""
    data = fnv_file.read(path)
    return not any(isinstance(b, NifFormat.NiGeometry) and b.skin_instance for b in data.blocks)


def head_only(path: Path) -> bool:
    """Whether the FNV mesh at `path` is skinned to FNV_BONE and at most NECK_BONES."""
    skins = [b.skin_instance for b in fnv_file.read(path).blocks if isinstance(b, NifFormat.NiGeometry)]
    bones = {bone.name for skin in skins if skin for bone in skin.bones if bone}
    return FNV_BONE in bones and bones <= {FNV_BONE} | NECK_BONES


def _head_skin(path: Path) -> 'tuple | None':
    """(world transform, Bip01 Head skin transform) as 4x4 row-vector matrices of the first shape of the FNV mesh at
    `path` skinned to Bip01 Head; None without one."""
    data = fnv_file.read(path)
    for geom in (b for b in data.blocks if isinstance(b, NifFormat.NiGeometry) and b.skin_instance):
        skin = geom.skin_instance
        for bone, bone_data in zip(skin.bones, skin.data.bone_list):
            if bone and bone.name == FNV_BONE:
                return (np.array(geom.get_transform(data.roots[0]).as_list()),
                        np.array(bone_data.skin_transform.get_transform().as_list()))
    return None


def head_frame(path: Path, head_path: Path) -> 'np.ndarray | None':
    """The 4x4 row-vector matrix moving converted skinned FNV headgear (`path`; convert_static places it in its
    skeleton's space) into the frame of FNV's head mesh at `head_path`, through Bip01 Head's skin transform in each;
    None when no shape of it is skinned to Bip01 Head."""
    ours, head = _head_skin(path), _head_skin(head_path)
    if ours is None or head is None:
        return None
    return np.linalg.inv(ours[0]) @ ours[1] @ np.linalg.inv(head[1])


def bone_frame(head_path: Path) -> np.ndarray:
    """head_frame() of a mesh hung from Bip01 Head, by the head at `head_path`.
    See: docs/fork/fo4_spikes.md#hung-headgear
    """
    return np.linalg.inv(_head_skin(head_path)[1])


@dataclass
class HeadFit:
    """FO4 head coordinates x map onto FNV's head frame as s * R x + t; FO4's HEAD node's
    rotation; FNV's head vertices in FO4's frame (`anchors`) and how far FO4's head surface is from each;
    points over each head's surface (FNV's in its own frame), for clearances; FO4's head and rear head
    (positions, triangles, surface samples), which body gear is kept out of (outfit._anchors); FNV's head the same;
    the bones of FO4's (skin_rig) and each of its vertices' weights on them."""
    s: float
    r: np.ndarray
    t: np.ndarray
    rotation: tuple
    anchors: np.ndarray
    offsets: np.ndarray
    fnv_surface: np.ndarray
    fo4_surface: np.ndarray
    fo4_mesh: tuple = None
    fnv_mesh: tuple = None
    bones: dict = None
    rows: np.ndarray = None

    @functools.cached_property
    def skins(self) -> tuple:
        """(FNV's, FO4's) head as skin_tight.Skin."""
        return Skin.of(self.fnv_mesh), Skin.of(self.fo4_mesh)

    @functools.cached_property
    def digest(self) -> str:
        """A SHA-1 of what placed() and worn() read of the fit."""
        binds = [a for _, rot, t in self.bones.values() for a in (rot, t)]
        arrays = (self.r, self.t, self.anchors, self.offsets, self.fnv_surface, self.fo4_surface, self.rows, *binds)
        numbers = repr((float(self.s), tuple(self.rotation), tuple(self.bones))).encode()
        return hashlib.sha1(numbers + b''.join(np.asarray(a, float).tobytes() for a in arrays)).hexdigest()

    def placed(self, points: np.ndarray) -> np.ndarray:
        """FNV head-frame `points` in FO4's frame: the fit's inverse, then the nearest anchors' offsets."""
        points = (points - self.t) @ self.r / self.s
        dist, near = cKDTree(self.anchors).query(points, k=NEIGHBOURS)
        weights = 1.0 / np.maximum(dist, 1e-6)
        return points + (self.offsets[near] * weights[:, :, None]).sum(1) / weights.sum(1)[:, None]

    def cleared(self, fnv_points: np.ndarray, points: np.ndarray) -> np.ndarray:
        """`points` moved out to their FNV originals' clearance (`fnv_points`)."""
        short = _clearance(fnv_points, self.fnv_surface) - _clearance(points, self.fo4_surface)
        out = points - self.fo4_surface.mean(0)
        return points + np.maximum(short, 0.0)[:, None] * out / np.linalg.norm(out, axis=1, keepdims=True)


    def weights(self, points: np.ndarray, neck: bool) -> np.ndarray:
        """The weights on `bones` of FO4's head skin nearest each of `points`; not `neck`: those off SKULL_BONES on
        the first of them it has instead.
        See: docs/fork/fo4_facegen_plan.md#hair-weights
        """
        _, tris, samples = self.fo4_mesh
        rows = interpolate(self.rows, tris, samples, self.skins[1].tree.query(points)[1])
        if not neck:
            off = [i for i, name in enumerate(self.bones) if name not in SKULL_BONES]
            skull = next(name for name in SKULL_BONES if name in self.bones)
            rows[:, list(self.bones).index(skull)] += rows[:, off].sum(1)
            rows[:, off] = 0.0
        return rows


def skin_rig(nifs: list) -> tuple:
    """({bone name: (its NiNode, bind rotation, bind translation)}, per vertex the weights on them) of the first
    skinned shapes of FO4 head NIFs `nifs`, their vertices in that order. Imports outfit here: it imports this."""
    from fo4_import.nif.outfit import bone_data, shape_bones, weight_rows
    bones, skin = {}, []
    for nif in nifs:
        shape = read_tri_shape(Reader(next(b for kind, b in nif.blocks if kind == 'BSSubIndexTriShape')))
        refs, data = shape_bones(nif, shape)
        names = [nif.strings[nif.blocks[ref][1]['name']] for ref in refs]
        for name, ref, (_, rot, t) in zip(names, refs, bone_data(nif.blocks[data][1])):
            bones.setdefault(name, (nif.blocks[ref][1], rot, t))
        index = [list(bones).index(name) for name in names]
        skin += [([index[b] for b in v['bones']], v['weights']) for v in shape['vertices']]
    rows = weight_rows(skin, len(bones))
    return bones, rows / rows.sum(1, keepdims=True)


def _clearance(points: np.ndarray, samples: np.ndarray) -> np.ndarray:
    """Each point's distance from the head's centre less its nearest head sample's."""
    center = samples.mean(0)
    nearest = samples[cKDTree(samples).query(points)[1]]
    return np.linalg.norm(points - center, axis=1) - np.linalg.norm(nearest - center, axis=1)


def head_fit(export_dir: Path, sex: str, archives: Archives = None, model: str = None) -> HeadFit:
    """The fit of FO4's base head of `sex` onto FNV's mean head (of head mesh `model`, else FNV_HEADS'), with FO4's
    head node."""
    archives = archives or game_archives()
    nif = nif_file.read(archives.read(FO4_HEADS[sex]))
    face = next(b for kind, b in nif.blocks if kind == 'BSSubIndexTriShape')
    rear_nif = nif_file.read(archives.read(FO4_REARS[sex]))
    rear = next(b for kind, b in rear_nif.blocks if kind == 'BSSubIndexTriShape')
    fnv = head(asset_root(export_dir, 'meshes'), model or FNV_HEADS[sex], '', '')
    fnv_surface = surface(fnv.mean, fnv.triangles)
    s, r, t = align(positions(face), fnv.mean, fnv_surface)
    anchors = (fnv.mean - t) @ r / s
    whole = np.vstack([positions(face), positions(rear)])
    tris = np.vstack([triangles(face), triangles(rear) + len(positions(face))])
    mesh = (whole, tris, surface(whole, tris))
    samples = mesh[2][0]
    offsets = samples[cKDTree(samples).query(anchors)[1]] - anchors
    _, near = cKDTree(anchors).query(anchors, k=NEIGHBOURS)
    for _ in range(SMOOTH_PASSES):
        offsets = offsets[near].mean(1)
    nodes = {nif.strings[b['name']]: b for kind, b in nif.blocks if kind == 'NiNode'}
    node = next(nodes[name] for name in SKULL_BONES if name in nodes)
    return HeadFit(s, r, t, node['rotation'], anchors, offsets, fnv_surface[0], samples, mesh,
                   (fnv.mean, fnv.triangles, fnv_surface), *skin_rig([nif, rear_nif]))


def _brim(points: np.ndarray, toward: float) -> float:
    """Lowest z within BRIM_SECTOR of direction `toward` (degrees); inf if none."""
    angle = np.degrees(np.arctan2(points[:, 1], points[:, 0]))
    near = points[np.abs((angle - toward + 180) % 360 - 180) < BRIM_SECTOR]
    return float(near[:, 2].min()) if len(near) else np.inf


def _tip(points: np.ndarray, theta: float) -> tuple:
    """(`points` turned by `theta` about the X axis through the front brim's lowest point, the turn as a matrix)."""
    angle = np.degrees(np.arctan2(points[:, 1], points[:, 0]))
    front = points[np.abs(angle - 90) < BRIM_SECTOR]
    pivot = front[front[:, 2].argmin()]
    c, s = np.cos(theta), np.sin(theta)
    turn = np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])
    return pivot + (points - pivot) @ turn, turn


def tipped(points: np.ndarray) -> tuple:
    """(a hat's FO4-frame `points` tipped back about its front brim until its back brim is no higher than
    HAIR_LINE, the turn as a matrix); unchanged when it already is, or has no front brim."""
    if _brim(points, -90) <= HAIR_LINE or _brim(points, 90) == np.inf:
        return points, np.eye(3)
    low, high = -MAX_TIP, 0.0
    for _ in range(TIP_STEPS):
        mid = (low + high) / 2
        low, high = (mid, high) if _brim(_tip(points, mid)[0], -90) <= HAIR_LINE else (low, mid)
    return _tip(points, low)


def shape_arrays(shape: dict) -> tuple:
    """(positions, UVs, unit normals, triangles) of a converted shape's vertices."""
    pos = np.array([v['position'] for v in shape['vertices']], float)
    uv = np.array([v['uv'] for v in shape['vertices']], float)
    nrm = np.array([v['normal'] for v in shape['vertices']], float) / 127.5 - 1.0
    return pos, uv, nrm, np.array(shape['triangles'])


def segments(parts: list) -> bytes:
    """A head item's segment trailer: an empty segment, then one with every triangle, its sub-segments holding
    `parts` [(slot, triangles)] in order (vanilla hairs: slot 30, then 31)."""
    n_tris, total = sum(n for _, n in parts), 2 + len(parts)
    out = struct.pack('<3I', n_tris, 2, total) + struct.pack('<4I', 0, 0, NO_PARENT, 0)
    out += struct.pack('<4I', 0, n_tris, NO_PARENT, len(parts))
    starts = np.cumsum([0] + [n for _, n in parts])
    out += b''.join(struct.pack('<4I', int(start) * 3, n, 1, 0) for start, (_, n) in zip(starts, parts))
    out += struct.pack('<2I2I', 2, total, 0, 1)
    out += struct.pack('<3I', 0, NO_PARENT, 0) + struct.pack('<3I', 1, NO_PARENT, 0)
    return out + b''.join(struct.pack('<3I', slot, HEAD_BONE_ID, 0) for slot, _ in parts) + struct.pack('<H', 0)


def _skin(nif, index: int, fit: HeadFit, slot: int, placed: tuple, neck: bool) -> None:
    """Make shape `index` a skinned BSSubIndexTriShape at `placed` (FO4-frame positions, normals), weighted as
    HeadFit.weights, its skin blocks appended and its bones' nodes added under the root. Imports outfit here: it
    imports this."""
    from fo4_import.nif.outfit import bone_skin, skinned_shape, strongest
    shape, root = nif.blocks[index][1], nif.blocks[0][1]
    points, normals = placed
    normals = normals / np.linalg.norm(normals, axis=1, keepdims=True)
    _, uv, _, tris = shape_arrays(shape)
    made = skinned_shape((points, normals, uv), tris, strongest(fit.weights(points, neck)), [])
    nodes = {nif.strings[b['name']]: i for i, (kind, b) in enumerate(nif.blocks) if i and kind == 'NiNode'}
    rig = []
    for name, (node, rot, t) in (list(fit.bones.items())[b] for b in made.used):
        if name not in nodes:
            nodes[name] = len(nif.blocks)
            root['children'] = [len(nif.blocks), *root['children']]
            nif.blocks.append(('NiNode', {**node, 'name': nif.string(name), 'extra': [], 'controller': NONE,
                                          'collision': NONE, 'children': []}))
        rig.append((nodes[name], rot, t))
    shape.update({**made.fields, 'extra': shape['extra'], 'controller': shape['controller']},
                 skin=bone_skin(nif, rig, made.points, made.local, made.weights))
    nif.blocks[shape['shader']][1]['flags1'] |= SHADER_SKINNED
    nif.blocks[index] = ('BSSubIndexTriShape', pack_tri_shape(shape) + segments([(slot, len(shape['triangles']))]))


def _shapes(nif, frame: 'np.ndarray | None', caps: frozenset) -> tuple:
    """(the root's BSTriShape indices, their shape_arrays, moved by `frame` into the head's frame when skinned), the
    shapes named in `caps` taken off the root."""
    without_shapes(nif, caps)
    shapes = [i for i in nif.blocks[0][1]['children'] if nif.blocks[i][0] == 'BSTriShape']
    arrays = [shape_arrays(nif.blocks[i][1]) for i in shapes]
    if frame is not None:
        arrays = [(pos @ frame[:3, :3] + frame[3, :3], uv, nrm @ frame[:3, :3], tris) for pos, uv, nrm, tris in arrays]
    return shapes, arrays


def placed(static_bytes: bytes, fit: HeadFit, frame: 'np.ndarray | None' = None,
           caps: frozenset = frozenset()) -> np.ndarray:
    """A headgear NIF's vertices in FO4's frame, untipped (worn)."""
    _, arrays = _shapes(without_havok(nif_file.read(static_bytes)), frame, caps)
    return fit.placed(np.vstack([a[0] for a in arrays]))


def above_hair_line(points: np.ndarray) -> bool:
    """Whether a hat's back brim stays above HAIR_LINE even tipped."""
    return _brim(tipped(points)[0], -90) > HAIR_LINE


def worn(static_bytes: bytes, fit: HeadFit, slots: tuple, frame: 'np.ndarray | None' = None,
         caps: frozenset = frozenset(), tight: bool = False) -> bytes:
    """A converted FNV headgear NIF (convert_static's, its collision and its shapes named in `caps` dropped) as
    FO4's worn mesh in `slots`: moved by `frame` into the head's frame when skinned (head_frame), placed by `fit`,
    tipped to the hair line when it hides hair (slot 30) but not the face, kept clear of FO4's head; `tight`: hair,
    kept over its skin (skin_tight) and weighted to its neck too."""
    nif = without_havok(nif_file.read(static_bytes))
    shapes, arrays = _shapes(nif, frame, caps)
    tip = HAIR_SLOT in slots and FACE_SLOT not in slots
    fnv_points = np.vstack([a[0] for a in arrays])
    points, turn = tipped(fit.placed(fnv_points)) if tip else (fit.placed(fnv_points), np.eye(3))
    points = np.split(fit.cleared(fnv_points, points), np.cumsum([len(a[0]) for a in arrays])[:-1])
    if tight:
        points = [over_skin((a[0], surface(a[0], a[3]), a[3]), p, fit.skins, fit.s) for a, p in zip(arrays, points)]
    for index, (_, _, nrm, _), placed in zip(shapes, arrays, points):
        _skin(nif, index, fit, slots[0], (placed, nrm @ fit.r @ turn), tight)
    return nif_file.write(nif)
