"""An FNV outfit (a skinned body mesh) as a Fallout 4 worn one, on FO4's body.

FNV skins an outfit to its Bip01 skeleton, in that skeleton's bind pose;
Fallout 4 skins one to its own bones (and the body's helper `_skin` bones),
its vertices in the body's frame: the skeleton's world shifted so the neck
sits near the origin (vanilla MaleBody.nif, SweaterVest\\MOutfit.nif). The
outfit is carried across in three steps:

- **Retarget.** Each FNV bone maps to an FO4 one (BONES). A bone that spans
  a limb or spine part (ENDS) is turned so its direction matches FO4's and
  stretched along itself to FO4's length; the rest move with the bone they
  follow (FOLLOW: twist bones, hands, feet, the head) or, unmapped, their
  nearest mapped ancestor. FNV's body moves by its FNV weights.
- **Conform.** FNV's retargeted body is compared with FO4's; each FNV body
  vertex's move is its retarget plus its smoothed offset onto FO4's body.
  Each outfit vertex takes the moves of the FNV body vertices nearest it,
  so stacked layers move alike and the outfit meets FO4's head, hands and
  feet where FNV's met FNV's. An outfit edge lying on FNV's body edge (where hands and head
  join: within SEAM_REACH) is moved onto FO4's matching body edge, the move
  fading out over SEAM_BLEND, so bare skin meets FO4's hands; a skin
  shape's open loop wholly within LOOP_REACH of it moves whole (female
  necks cut off FNV's edge), so its neck meets FO4's head. FNV's male body
  has no neck edge: there a skin shape's open-edge vertices within
  LOOP_REACH of FO4's neck edge itself move onto it.
- **Skin.** Each vertex takes the weights of FO4's body at its nearest
  surface point (four largest), on the body's bones and their bind data;
  the body's skeleton nodes come along. Each triangle goes to the body-part
  segment of its strongest bone (arms, legs, torso), as vanilla's body
  orders them; dismemberment cut data is left out.

FNV's dismemberment caps (partitions 100-999) are left out. Of FNV's two
left forearms, the third-person model keeps the sleeve shown without a
Pip-Boy (`pipboyoff`: FO4's NPCs wear none) and the first-person one the
wrist shown past it (`pipboyon`: the player always wears one).
Skin shapes (FNV's FaceGen shader flag) are drawn with FO4's body shader,
material and textures, each vertex on the body texture at its nearest body
point, so skin matches FO4's hands and head. A triangle stretched on the
texture past the body's own most stretched one, or past STRETCH_CAP (its
corners on distant parts of the texture), takes the UV mapping of the body triangle nearest
its centre instead. (FO4's own body in their place, as vanilla outfits draw
bare skin, was tried and dropped: FNV's clothes are cut for FNV's body.)
The first-person model is the arm
segments alone; FO4's first-person body shares the third-person bind data.

See: docs/fork/fo4_spikes.md#spike-4-outfits
"""

import collections
import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from fo4_import.base.ba2 import Archives
from fo4_import.base.install import game_archives
from fo4_import.face.bake import surface
from fo4_import.face.fnv_head import head_file
from fo4_import.face.hair import SHAPES
from fo4_import.nif import file as nif_file
from fo4_import.nif import fnv_file
from fo4_import.nif.blocks import DESC_SKINNED, NONE, SHADER_SKINNED, Reader, pack_tri_shape, read_tri_shape
from fo4_import.nif.convert_static import IDENTITY, NifFormat, vertices
from fo4_import.nif.elric import without_havok
from fo4_import.nif.headgear import (BONE as HEAD_BONE, FNV_HEADS, FO4_HEADS, FO4_REARS, NO_PARENT, HeadFit, head_fit,
                                     head_frame, shape_arrays)
from fo4_import.nif.retarget import Rig, bone_moves, bone_targets, own_dense, retargeted
from fo4_import.pipeline.export_index import asset_root, export_file

#: The work cache site of worn outfits and its hand-bumped version: raise it whenever worn() makes other bytes.
WORN_SITE, OUTFIT_VERSION = 'versioned_outfit_worn', 16
#: FNV's hand and finger bone name prefixes; an outfit's bare skin on them is left to FO4's own hands.
FNV_HAND_BONES = tuple(f'Bip01 {_side} {_part}' for _side in 'LR' for _part in ('Hand', 'Finger', 'Thumb'))
#: FNV's fingers, by their first joint's name (the next two add 1 and 2), in the order of FO4's (Finger11, 21...).
FNV_FINGERS = ('Thumb1', 'Finger1', 'Finger2', 'Finger3', 'Finger4')
#: How far (game units) gear is kept outside FO4 skin drawn beneath it, and the passes that settle it.
PUSH_MARGIN, PUSH_PASSES = 0.5, 3
#: Per sex: FO4's body (in Fallout 4 - Meshes.ba2) and FNV's body (under the export's meshes).
FO4_BODIES = {'male': 'meshes\\actors\\character\\characterassets\\malebody.nif',
              'female': 'meshes\\actors\\character\\characterassets\\femalebody.nif'}
FNV_BODIES = {'male': 'characters\\_male\\upperbody.nif', 'female': 'characters\\_male\\femaleupperbody.nif'}
#: Per sex: FNV's bare hands (under the export's meshes), fitted onto FO4_HANDS as the body onto FO4's body.
FNV_HANDS = {'male': ('characters\\_male\\lefthand.nif', 'characters\\_male\\righthand.nif'),
             'female': ('characters\\_male\\femalelefthand.nif', 'characters\\_male\\femalerighthand.nif')}
#: Per sex: FO4's bare hands, drawn apart from the body (slots 34, 35), in the body's frame.
FO4_HANDS = {'male': 'meshes\\actors\\character\\characterassets\\malehands.nif',
             'female': 'meshes\\actors\\character\\characterassets\\femalehands.nif'}
FO4_SKELETON = 'meshes\\actors\\character\\characterassets\\skeleton.nif'
FNV_SKELETON = 'characters\\_male\\skeleton.nif'
SIDES = (('L', 'L'), ('R', 'R'))
#: FNV bone -> FO4 bone.
BONES = {'Bip01 Pelvis': 'Pelvis', 'Bip01 Spine': 'SPINE1', 'Bip01 Spine1': 'SPINE2', 'Bip01 Spine2': 'Chest',
         'Bip01 Neck': 'Neck', 'Bip01 Neck1': 'Neck', 'Bip01 Head': 'HEAD'}
for _fnv, _fo4 in SIDES:
    BONES.update({f'Bip01 {_fnv} Thigh': f'{_fo4}Leg_Thigh', f'Bip01 {_fnv} Calf': f'{_fo4}Leg_Calf',
                  f'Bip01 {_fnv} Foot': f'{_fo4}Leg_Foot', f'Bip01 {_fnv} Toe0': f'{_fo4}Leg_Toe1',
                  f'Bip01 {_fnv} Clavicle': f'{_fo4}Arm_Collarbone', f'Bip01 {_fnv} UpperArm': f'{_fo4}Arm_UpperArm',
                  f'Bip01 {_fnv} Forearm': f'{_fo4}Arm_ForeArm1', f'Bip01 {_fnv} Hand': f'{_fo4}Arm_Hand'})
#: FNV bone -> the FNV bone its part runs to (the matching FO4 bones span the same part).
ENDS = {'Bip01 Spine': 'Bip01 Spine1', 'Bip01 Spine1': 'Bip01 Spine2', 'Bip01 Spine2': 'Bip01 Neck1',
        'Bip01 Neck1': 'Bip01 Head'}
#: FNV bone -> the bone whose move it takes.
FOLLOW = {'Bip01 Neck': 'Bip01 Neck1', 'Bip01 Head': 'Bip01 Neck1'}
for _fnv, _fo4 in SIDES:
    ENDS.update({f'Bip01 {_fnv} Thigh': f'Bip01 {_fnv} Calf', f'Bip01 {_fnv} Calf': f'Bip01 {_fnv} Foot',
                 f'Bip01 {_fnv} Foot': f'Bip01 {_fnv} Toe0', f'Bip01 {_fnv} Clavicle': f'Bip01 {_fnv} UpperArm',
                 f'Bip01 {_fnv} UpperArm': f'Bip01 {_fnv} Forearm', f'Bip01 {_fnv} Forearm': f'Bip01 {_fnv} Hand'})
    ENDS[f'Bip01 {_fnv} Hand'] = f'Bip01 {_fnv} Finger2'
    for _n, _finger in enumerate(FNV_FINGERS, 1):
        _joints = [f'Bip01 {_fnv} {_finger}{_end}' for _end in ('', '1', '2')]
        BONES.update({_joint: f'{_fo4}Arm_Finger{_n}{_k}' for _k, _joint in enumerate(_joints, 1)})
        ENDS.update(zip(_joints, _joints[1:]))
        FOLLOW[_joints[2]] = _joints[1]
    FOLLOW.update({f'Bip01 {_fnv} Toe0': f'Bip01 {_fnv} Foot',
                   f'Bip01 {_fnv}UpArmTwistBone': f'Bip01 {_fnv} UpperArm',
                   f'Bip01 {_fnv} ForeTwist': f'Bip01 {_fnv} Forearm'})
ROOT_BONE = 'Bip01 Pelvis'
#: FNV's head bone: an outfit's share on it is placed by the head fit and skinned to FO4's HEAD.
FNV_HEAD = 'Bip01 Head'
#: FNV's neck bones, and FO4's: a shape FNV weights to these alone (a collar) is skinned fully to FO4's.
FNV_NECK, NECK_BONE = frozenset({'Bip01 Neck', 'Bip01 Neck1'}), 'Neck'
HUMAN = Rig(BONES, ENDS, FOLLOW, ROOT_BONE)
#: FNV dismemberment partitions that are caps (section, torso and limb caps): shown only once a limb is cut.
CAP_PARTS = range(100, 1000)
#: FNV's cap partitions: 100 + a part type on the severed limb, 200 + it on the body.
LIMB_CAP, BODY_CAP = 100, 200
#: The sub-segment user indices FO4 shows once a limb is cut: the cap on the limb, the cap on the body.
CAP_USERS = {LIMB_CAP: 100, BODY_CAP: 101}
#: FNV's left forearm per Pip-Boy: the sleeve shown without one (NPCs), the wrist shown past one (the player).
PIPBOY_OFF, PIPBOY_ON = b'pipboyoff', b'pipboyon'
#: FNV body vertices whose offsets an outfit vertex averages (inverse distance), and smoothing passes over them.
NEIGHBOURS, SMOOTH_PASSES = 8, 3
#: FO4 units off FO4's body where outfit weights start and finish turning to FNV's own (vanilla's band, measured).
LOOSE_NEAR, LOOSE_FAR = 1.0, 4.0
#: UV and normal weights against position when a converted vertex finds its FNV original (shared positions).
MATCH_UV, MATCH_NORMAL = 100.0, 10.0
WEIGHTS_PER_VERTEX = 4
#: FNV units: an outfit edge this close to FNV's body edge is a seam (FNV's skin edges sit 0.27-0.28 from it).
SEAM_REACH = 0.5
#: FNV units: a skin shape's open loop wholly this close to FNV's body edge is that edge (female necks: up to 1.56).
LOOP_REACH = 2.0
#: FO4 units over which a seam's move fades out inward (face.bake's neck blend).
SEAM_BLEND = 3.0
#: Most UV stretch taken as a body's own, over its median: vanilla's most stretched triangle is 2.23, CBBE's tiniest 7.6.
STRETCH_CAP = 2.5
#: Decimals positions are welded at when finding open edges (vertices split along UV seams).
WELD_DECIMALS = 3
#: Vanilla body segments (MaleBody.nif): left arm, torso, right arm, left leg, right leg; first person has five.
SEG_LARM, SEG_TORSO, SEG_RARM, SEG_LLEG, SEG_RLEG = 2, 3, 4, 5, 6
SEGMENTS, FIRST_PERSON_SEGMENTS = 7, 5
ARMS = (SEG_LARM, SEG_RARM)
#: FO4 bone name prefix -> segment; other bones (spine, collarbones, neck, pelvis) are the torso's.
SEGMENT_OF = (('LArm_Collarbone', SEG_TORSO), ('RArm_Collarbone', SEG_TORSO), ('LArm_ShoulderFat', SEG_TORSO),
              ('RArm_ShoulderFat', SEG_TORSO), ('LArm', SEG_LARM), ('RArm', SEG_RARM), ('LLeg', SEG_LLEG),
              ('RLeg', SEG_RLEG))
BONE_DATA_SIZE = 68


def segment_of(bone: str) -> int:
    """The body-part segment of FO4 bone `bone`."""
    return next((seg for prefix, seg in SEGMENT_OF if bone.startswith(prefix)), SEG_TORSO)


def fnv_nif(path: Path):
    """An FNV NIF's root (pyffi)."""
    data = fnv_file.read(path)
    return data.roots[0]


def prn_bone(root) -> 'str | None':
    """The bone FNV body part `root` attaches to (`Prn` extra data), or None."""
    return next((e.string_data.decode('cp1252') for e in root.get_extra_datas()
                 if isinstance(e, NifFormat.NiStringExtraData) and e.name == b'Prn'), None)


def is_cap(geom) -> bool:
    """Whether an FNV skinned shape is all dismemberment caps."""
    parts = [p.body_part for p in getattr(geom.skin_instance, 'partitions', [])]
    return bool(parts) and all(p in CAP_PARTS for p in parts)


def is_skin(geom) -> bool:
    """Whether an FNV shape shows the wearer's skin (its shader's FaceGen flag)."""
    shader = next((p for p in geom.get_properties() if isinstance(p, NifFormat.BSShaderPPLightingProperty)), None)
    return bool(shader and shader.shader_flags.sf_face_gen)


def fnv_skin(geom, root, rigid: str = '') -> tuple:
    """(root-space positions, unit normals, [{bone: weight}], UVs per vertex) of a skinned FNV shape; a shape
    with no skin is weighted fully to bone `rigid`."""
    m = np.array(geom.get_transform(root).as_list())
    pos = (np.array([(v.x, v.y, v.z, 1.0) for v in geom.data.vertices]) @ m)[:, :3]
    nrm = np.array([(n.x, n.y, n.z) for n in geom.data.normals]) @ m[:3, :3] if geom.data.has_normals else \
        np.zeros_like(pos)
    weights = [{rigid: 1.0} if rigid else {} for _ in pos]
    skin = geom.skin_instance
    for bone, data in zip(skin.bones if skin else (), skin.data.bone_list if skin else ()):
        name = bone.name.decode('cp1252')
        for vw in data.vertex_weights:
            weights[vw.index][name] = weights[vw.index].get(name, 0.0) + vw.weight
    uv = (np.array([(t.u, t.v) for t in geom.data.uv_sets[0]]) if geom.data.num_uv_sets and len(geom.data.uv_sets)
          else np.zeros((len(pos), 2)))
    return pos, nrm, weights, uv


def bind_shape(geom, root) -> tuple:
    """(root-space positions, unit normals) of skinned FNV `geom` in bind pose: each vertex through its bones'
    bind offsets and bones, by weight. The shape's own and overall skin transforms take no part.

    See: docs/fork/fo4_outfit_rework_plan.md#skinned-shape-placement"""
    v = np.array([(p.x, p.y, p.z, 1.0) for p in geom.data.vertices])
    n = np.array([(p.x, p.y, p.z, 0.0) for p in geom.data.normals]) if geom.data.has_normals else np.zeros_like(v)
    pos, nrm, total = np.zeros_like(v), np.zeros_like(v), np.zeros(len(v))
    skin = geom.skin_instance
    for bone, data in zip(skin.bones, skin.data.bone_list):
        m = np.array(data.get_transform().as_list()) @ np.array(bone.get_transform(root).as_list())
        idx = np.array([vw.index for vw in data.vertex_weights], int)
        w = np.array([vw.weight for vw in data.vertex_weights])[:, None]
        np.add.at(pos, idx, w * (v[idx] @ m))
        np.add.at(nrm, idx, w * (n[idx] @ m))
        np.add.at(total, idx, w[:, 0])
    nrm = nrm[:, :3] / np.maximum(np.linalg.norm(nrm[:, :3], axis=1, keepdims=True), 1e-9)
    return pos[:, :3] / np.maximum(total, 1e-9)[:, None], nrm


def fo4_frames(skeleton) -> dict:
    """{name: (world rotation, position)} of an FO4 skeleton NIF's nodes (nif rotations act on column vectors)."""
    parent = {c: i for i, (_, b) in enumerate(skeleton.blocks) if isinstance(b, dict) and 'children' in b
              for c in b['children']}
    world = {}

    def place(i):
        """(world rotation, position) of node `i`."""
        if i not in world:
            b = skeleton.blocks[i][1]
            rot, pos = np.array(b['rotation']).reshape(3, 3) * b['scale'], np.array(b['translation'])
            if i in parent:
                up_rot, up_pos = place(parent[i])
                rot, pos = up_rot @ rot, up_rot @ pos + up_pos
            world[i] = rot, pos
        return world[i]

    return {skeleton.strings[b['name']]: place(i) for i, (_, b) in enumerate(skeleton.blocks)
            if isinstance(b, dict) and 'children' in b}


def bone_data(raw: bytes) -> list:
    """[(sphere 4f, rotation 3x3, translation)] per bone of a BSSkin::BoneData; bone space is rot @ p + t."""
    n = struct.unpack_from('<I', raw)[0]
    out = []
    for i in range(n):
        vals = struct.unpack_from('<4f9f3ff', raw, 4 + i * BONE_DATA_SIZE)
        out.append((vals[:4], np.array(vals[4:13]).reshape(3, 3), np.array(vals[13:16])))
    return out


def shape_bones(nif, shape: dict) -> tuple:
    """(bone node indices, BoneData block index) of a skinned FO4 shape."""
    r = Reader(nif.blocks[shape['skin']][1])
    r.take('i')
    data = r.take('i')
    return r.refs(), data


@dataclass
class HeadPart:
    """FO4's HEAD on a body fit: its head fit (headgear.head_fit), position in the body's frame, index among the
    fit's bones, and FNV's head mesh (whose frame head_frame moves an outfit's points into)."""
    fit: HeadFit
    at: np.ndarray
    index: int
    fnv_head: Path

    def placed(self, points: np.ndarray, normals: np.ndarray, frame: np.ndarray) -> tuple:
        """FNV root-space (points, normals) placed as headgear, via `frame`."""
        local = points @ frame[:3, :3] + frame[3, :3]
        return self.fit.cleared(local, self.fit.placed(local)) + self.at, normals @ frame[:3, :3] @ self.fit.r


@dataclass
class BodyFit:
    """FNV bone moves onto FO4's skeleton; FNV body vertices moved (`anchors`) and their offsets onto FO4's
    body; FO4's body (its NIF, bones, bind data, per-vertex weights, positions and UVs, surface samples, most
    UV stretch of a triangle, its edges where hands and head join with FNV's), its skin shader block index, and
    for a creature weighted by FNV's own skin or an outfit's loose cloth, {FNV bone: FO4 body bone index}
    (`targets`) and, worn over FO4's
    head, that head's [min, max] corners (`head_box`, nif.creature); FO4's NECK_BONE (rotation, position); the
    surfaces an outfit is skinned from when not the body alone (`skin_surface`, with_parts: body and hands as one,
    head, rear head)."""
    moves: dict
    anchors: np.ndarray
    offsets: np.ndarray
    body: object
    bones: list
    nodes: list
    bind: list
    weights: np.ndarray
    samples: tuple
    tris: np.ndarray
    skin_shader: int
    uv: np.ndarray = None
    points: np.ndarray = None
    stretch: float = 0.0
    seams: list = None
    head: HeadPart = None
    targets: dict = None
    head_box: np.ndarray = None
    neck: tuple = None
    skin_surface: tuple = None
    hands: tuple = None
    rest: np.ndarray = None

    def off_hands(self, points: np.ndarray, weights: list) -> np.ndarray:
        """`points` with those mostly on FNV's hand bones (`weights`, hand_held) pushed out of FO4's hands."""
        held = hand_held(weights)
        points = points.copy()
        if self.hands is not None and held.any():
            points[held] = pushed(points[held], self.hands)
        return points

    def retargeted(self, points: np.ndarray, normals: np.ndarray, weights: list) -> tuple:
        """retarget.retargeted() of FNV root-space points by the fit's moves."""
        return retargeted(self.moves, ROOT_BONE, points, normals, weights)

    def placed(self, points: np.ndarray, normals: np.ndarray, weights: list) -> tuple:
        """FNV `points` moved as FNV's body under them moves (retarget and conform: the inverse-square mean of their
        NEIGHBOURS nearest body vertices' moves), normals turned by retargeted().
        See: docs/fork/fo4_spikes.md#outfit-body-field
        """
        _, normals = self.retargeted(points, normals, weights)
        dist, near = cKDTree(self.rest).query(points, k=NEIGHBOURS)
        share = 1.0 / np.maximum(dist, 1e-6) ** 2
        moves = self.anchors + self.offsets - self.rest
        return points + (moves[near] * share[:, :, None]).sum(1) / share.sum(1)[:, None], normals

    def seamed(self, points: np.ndarray, fnv_points: np.ndarray, tris: np.ndarray, skin: bool = False) -> np.ndarray:
        """Placed `points` (FNV originals `fnv_points`) with their open edges that lie on one of FNV's body edges
        moved onto FO4's matching edge, the move fading out over SEAM_BLEND; a `skin` shape's open loop lying
        wholly within LOOP_REACH of the edge moves whole.
        See: docs/fork/fo4_spikes.md#spike-4-outfits
        """
        open_pairs = open_edges(points, tris)
        edge, loops = np.unique(open_pairs), [np.unique(loop) for loop in _loops(open_pairs)] if skin else []
        moves, at = [], []
        for fnv_edge, fo4_segments in self.seams or ():
            on = _on_seam((fnv_edge, fo4_segments), points, fnv_points, edge, loops)
            moves += [_nearest_on_segments(points[v], *fo4_segments) - points[v] for v in on]
            at += list(on)
        if not at:
            return points
        dist, near = cKDTree(points[at]).query(points)
        return points + np.array(moves)[near] * np.clip(1.0 - dist / SEAM_BLEND, 0.0, 1.0)[:, None]

    def on_body_texture(self, points: np.ndarray, tris: np.ndarray) -> tuple:
        """(source vertex per new vertex, triangles, UVs) of `points`' triangles on FO4's body texture: each
        vertex at its nearest body point; a triangle stretched past `stretch` on its own vertices, mapped as the
        body triangle nearest its centre."""
        samples, owner, bary = self.samples
        tree = cKDTree(samples)
        near = tree.query(points)[1]
        uv = (bary[near][:, :, None] * self.uv[self.tris[owner[near]]]).sum(1)
        source, new_tris = list(range(len(points))), tris.copy()
        extra = []
        for t in np.flatnonzero(uv_stretch(points, uv, tris) > self.stretch):
            body_tri = self.tris[owner[tree.query(points[tris[t]].mean(0))[1]]]
            for k, v in enumerate(tris[t]):
                new_tris[t, k] = len(source)
                source.append(v)
                extra.append(_affine_uv(points[v], self.points[body_tri], self.uv[body_tri]))
        return np.array(source), new_tris, np.vstack([uv] + extra) if extra else uv

    def dense(self, points: np.ndarray) -> np.ndarray:
        """Per bone, the weights at each point's nearest point on each skin surface (body and hands, head, rear
        head), blended by inverse distance squared.
        See: docs/fork/fo4_outfit_rework_plan.md#step-head
        """
        nearest = []
        for (points_s, owner, bary), weights, tris in self.skin_surface or [(self.samples, self.weights, self.tris)]:
            dist, idx = cKDTree(points_s).query(points)
            nearest.append((1.0 / np.maximum(dist, 1e-6) ** 2, (bary[idx][:, :, None] * weights[tris[owner[idx]]]).sum(1)))
        if len(nearest) == 1:
            return nearest[0][1]
        return sum(share[:, None] * w for share, w in nearest) / sum(share for share, _ in nearest)[:, None]

    def loose(self, parts: list) -> list:
        """Per part (one outfit's shapes' points), per point, how far it takes FNV's own weights: 0 within
        LOOSE_NEAR of FO4's body, 1 past LOOSE_FAR, smoothed over the part's NEIGHBOURS for SMOOTH_PASSES so one
        piece crosses the band whole; points of any parts at one spot share their mean, so pieces that meet there
        move together.
        See: docs/fork/fo4_outfit_rework_plan.md#step-weights-measured
        """
        amounts = []
        for points in parts:
            dist = cKDTree(self.samples[0]).query(points)[0]
            amount = np.clip((dist - LOOSE_NEAR) / (LOOSE_FAR - LOOSE_NEAR), 0.0, 1.0)
            if len(points) > NEIGHBOURS:
                near = cKDTree(points).query(points, k=NEIGHBOURS)[1]
                for _ in range(SMOOTH_PASSES):
                    amount = amount[near].mean(1)
            amounts.append(amount)
        if not parts:
            return []
        spot = np.unique(np.vstack(parts).round(3), axis=0, return_inverse=True)[1].ravel()
        shared = np.bincount(spot, np.concatenate(amounts)) / np.bincount(spot)
        return np.split(shared[spot], np.cumsum([len(p) for p in parts])[:-1])

    def skin(self, points: np.ndarray, on_head: np.ndarray = None, own: tuple = None) -> tuple:
        """(weights, body bone indices), WEIGHTS_PER_VERTEX each: FO4's skin surfaces' (dense) near FO4's body,
        blended toward FNV's own weights by `own` ([{FNV bone: share}] on their FO4 bones, `targets`; per point
        amount: loose); each point's `on_head` share goes to HEAD instead."""
        dense = self.dense(points)
        if own is not None and self.targets:
            shares, amount = own
            amount = amount[:, None]
            dense = (1.0 - amount) * dense + amount * own_dense(self.targets, ROOT_BONE, shares, len(self.bones))
        if on_head is not None:
            dense *= (1.0 - on_head)[:, None]
            dense[:, self.head.index] += on_head
        return strongest(dense)


def strongest(dense: np.ndarray) -> tuple:
    """(weights, bone indices) of each row's WEIGHTS_PER_VERTEX largest shares."""
    top = np.argsort(-dense, axis=1)[:, :WEIGHTS_PER_VERTEX]
    w = np.take_along_axis(dense, top, axis=1)
    return w / np.maximum(w.sum(1, keepdims=True), 1e-9), top


def body_fit(export_dir: Path, sex: str, archives: Archives = None) -> BodyFit:
    """The fit of FNV's skeleton and body of `sex` onto FO4's body as `archives` give it (default the game's; a body
    mod's shape, UVs, edges and hands: player_body.BodyFiles).
    See: docs/fork/fo4_bodies_cbbe.md#bare-skin
    """
    archives = archives or game_archives()
    body = nif_file.read(archives.read(FO4_BODIES[sex]))
    raw = next(b for kind, b in body.blocks if kind == 'BSSubIndexTriShape')
    shape = read_tri_shape(Reader(raw))
    nodes, data = shape_bones(body, shape)
    bones = [body.strings[body.blocks[i][1]['name']] for i in nodes]
    bind = bone_data(body.blocks[data][1])
    skeleton_nif = nif_file.read(archives.read(FO4_SKELETON))
    frames = fo4_frames(skeleton_nif)
    skeleton = {name: pos for name, (_, pos) in frames.items()}
    shift = skin_shift(bones, bind, skeleton)
    joints, parents = fnv_skeleton(export_file(export_dir, 'meshes', FNV_SKELETON))
    moves = bone_moves(HUMAN, joints, parents, {name: pos + shift for name, pos in skeleton.items()})
    head = HeadPart(head_fit(export_dir, sex, archives), skeleton[HEAD_BONE] + shift, len(bones),
                    export_file(export_dir, 'meshes', FNV_HEADS[sex]))
    _add_head(head, body, (bones, nodes, bind))
    hands, *heads = [_add_part(body, (bones, nodes, bind), nif_file.read(archives.read(part)))
                     for part in (FO4_HANDS[sex], FO4_HEADS[sex], FO4_REARS[sex])]
    points = np.array([v['position'] for v in shape['vertices']], float)
    tris = np.array(shape['triangles'])
    weights = weight_rows([(v['bones'], v['weights']) for v in shape['vertices']], len(bones))
    samples = surface(points, tris)
    fit = BodyFit(moves, np.zeros((0, 3)), np.zeros((0, 3)), body, bones, nodes, bind, weights, samples, tris,
                  shape['shader'], np.array([v['uv'] for v in shape['vertices']], float), points)
    stretch = uv_stretch(points, fit.uv, tris)
    fit.stretch = min(float(stretch.max()), STRETCH_CAP * float(np.median(stretch)))
    fit.targets = bone_targets(HUMAN, parents, bones)
    fit.skin_surface = [with_parts(points, tris, weights, hands)] + [
        _neck_surface(part, bones, below(skeleton_nif, HEAD_BONE)) for part in heads]
    fit.hands = (hands[0], hands[1], surface(hands[0], hands[1]))
    fit.anchors, fit.offsets, fit.rest, fnv_body = _anchors(
        fit, [export_file(export_dir, 'meshes', m) for m in (FNV_BODIES[sex], *FNV_HANDS[sex])], head.fit.fo4_mesh)
    fit.seams = _seams(points, tris, fnv_body, fit.anchors)
    fit.head, fit.neck = head, (frames[NECK_BONE][0], frames[NECK_BONE][1] + shift)
    return fit


def weight_rows(skin: list, bones: int) -> np.ndarray:
    """Per vertex of `skin` [(bone indices, weights)], its weight on each of `bones` bones."""
    rows = np.zeros((len(skin), bones))
    for i, (indices, weights) in enumerate(skin):
        for b, w in zip(indices, weights):
            rows[i, b] += w
    return rows


def _add_part(body, rig: tuple, part) -> tuple:
    """Add the bones of an FO4 part NIF `part` drawn beside the body (hands, head) that body NIF `body` lacks to
    its nodes and to `rig` (bones, nodes, bind data, as _add_head); (positions, triangles, [(bone indices into the
    rig, weights)] per vertex) of the part's skinned shapes.
    See: docs/fork/fo4_spikes.md#outfit-hands
    """
    points, tris, skin = [], [], []
    for kind, raw in part.blocks:
        shape = read_tri_shape(Reader(raw)) if kind in SHAPES and isinstance(raw, bytes) else None
        if shape is None or shape['skin'] < 0:
            continue
        refs, data = shape_bones(part, shape)
        index = [_rig_bone(body, rig, (part.strings[part.blocks[ref][1]['name']], part.blocks[ref][1]), bound)
                 for ref, bound in zip(refs, bone_data(part.blocks[data][1]))]
        tris.append(np.array(shape['triangles']) + sum(map(len, points)))
        points.append(np.array([v['position'] for v in shape['vertices']], float))
        skin += [([index[b] for b in v['bones']], v['weights']) for v in shape['vertices']]
    return np.vstack(points), np.vstack(tris), skin


def _rig_bone(body, rig: tuple, bone: tuple, bound: tuple) -> int:
    """Index of `bone` (name, its NiNode in skeleton space) in `rig` (bones, nodes, bind data), added with a copy
    of its node under body NIF `body`'s root and its bind data `bound`, when missing."""
    bones, nodes, bind = rig
    name, node = bone
    if name in bones:
        return bones.index(name)
    body.blocks.append(('NiNode', dict(node, name=body.string(name), extra=[], controller=NONE, collision=NONE,
                                       children=[])))
    body.blocks[0][1]['children'].append(len(body.blocks) - 1)
    nodes.append(len(body.blocks) - 1)
    bind.append(bound)
    bones.append(name)
    return len(bones) - 1


def below(nif, name: str) -> set:
    """The names of node `name` and every node under it in NIF `nif`."""
    named = {i: nif.strings[b['name']] for i, (_, b) in enumerate(nif.blocks) if isinstance(b, dict) and 'children' in b}
    out, todo = set(), [i for i, n in named.items() if n == name]
    while todo:
        i = todo.pop()
        out.add(named[i])
        todo += [c for c in nif.blocks[i][1]['children'] if c in named]
    return out


def _neck_surface(part: tuple, bones: list, head_bones: set) -> tuple:
    """with_parts() of FO4 head part `part` (_add_part) with its weight on `head_bones` dropped: body cloth follows
    the neck there, and FNV's own head weight alone puts cloth on the head (BodyFit.skin's `on_head`).
    See: docs/fork/fo4_outfit_rework_plan.md#step-head
    """
    points, tris, skin = part
    rows = weight_rows(skin, len(bones))
    rows[:, [i for i, b in enumerate(bones) if b in head_bones]] = 0.0
    return with_parts(points, tris, rows / np.maximum(rows.sum(1, keepdims=True), 1e-9))


def with_parts(points: np.ndarray, tris: np.ndarray, weights: np.ndarray, *parts: tuple) -> tuple:
    """(surface samples, weights per vertex, triangles) of a mesh (`points`, `tris`, `weights`: one column per
    rig bone) and `parts` (_add_part) as one skin surface."""
    every, joined, rows = [points], [tris], [weights]
    for part_points, part_tris, part_skin in parts:
        joined.append(part_tris + sum(map(len, every)))
        every.append(part_points)
        rows.append(weight_rows(part_skin, weights.shape[1]))
    every, joined = np.vstack(every), np.vstack(joined)
    return surface(every, joined), np.vstack(rows), joined


def body_reads(export_dir: Path, sex: str) -> tuple:
    """((FNV path, SHA-1 or None), ...) of the export files body_fit reads for `sex`, each found as it finds it:
    skeleton and body (export_file), head and its .egm (head_file).
    See: docs/fork/fo4_build_speed.md#keys
    """
    meshes = asset_root(export_dir, 'meshes')
    found = {model: export_file(export_dir, 'meshes', model) for model in (FNV_SKELETON, FNV_BODIES[sex],
                                                                            *FNV_HANDS[sex])}
    found.update({FNV_HEADS[sex][:-len('.nif')] + suffix: head_file(meshes, FNV_HEADS[sex], suffix)
                  for suffix in ('.nif', '.egm')})
    return tuple((model, hashlib.sha1(path.read_bytes()).hexdigest() if path.is_file() else None)
                 for model, path in found.items())


def worn_key(static: bytes, fnv_path: Path, sex: str, first_person: bool, reads: tuple, own_hands: bool = False) -> tuple:
    """worn()'s WORN_SITE work-cache inputs (`reads`: body_reads)."""
    return static, Path(fnv_path).read_bytes(), sex, first_person, reads, *(('own hands',) if own_hands else ())


def skin_shift(bones: list, bind: list, skeleton: dict) -> np.ndarray:
    """An FO4 body's vertex space less its skeleton's, by its bones' bind data."""
    return np.mean([-rot.T @ t - skeleton[b] for b, (_, rot, t) in zip(bones, bind) if b in skeleton], axis=0)


def _add_head(head: HeadPart, body, rig: tuple) -> None:
    """Add FO4's HEAD, turned as its base head's HEAD node, to body NIF `body`'s nodes and to `rig` (its bones,
    their nodes and bind data)."""
    bones, nodes, bind = rig
    rot = np.array(head.fit.rotation).reshape(3, 3)
    body.blocks.append(('NiNode', {'name': body.string(HEAD_BONE), 'extra': [], 'controller': NONE, 'flags': 0xE,
                                   'translation': tuple(map(float, head.at)), 'rotation': head.fit.rotation,
                                   'scale': 1.0, 'collision': NONE, 'children': []}))
    body.blocks[0][1]['children'].append(len(body.blocks) - 1)
    nodes.append(len(body.blocks) - 1)
    bind.append(((0.0,) * 4, rot.T, -rot.T @ head.at))
    bones.append(HEAD_BONE)


def uv_stretch(points: np.ndarray, uv: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Per triangle: its longest UV edge over its longest edge."""
    edges = [(tris[:, i], tris[:, (i + 1) % 3]) for i in range(3)]
    span = np.max([np.linalg.norm(points[a] - points[b], axis=1) for a, b in edges], axis=0)
    return np.max([np.linalg.norm(uv[a] - uv[b], axis=1) for a, b in edges], axis=0) / np.maximum(span, 1e-9)


def _affine_uv(point: np.ndarray, corners: np.ndarray, uvs: np.ndarray) -> np.ndarray:
    """The UV of `point`, projected onto the plane of triangle `corners`, by that triangle's UV mapping."""
    a, b = corners[1] - corners[0], corners[2] - corners[0]
    gram = np.array([[a @ a, a @ b], [a @ b, b @ b]])
    v, w = np.linalg.solve(gram, np.array([a @ (point - corners[0]), b @ (point - corners[0])]))
    return uvs[0] + v * (uvs[1] - uvs[0]) + w * (uvs[2] - uvs[0])


def open_edges(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """(n, 2) vertex index pairs of the edges one triangle uses, positions welded (one index per position)."""
    _, weld = np.unique(np.round(points, WELD_DECIMALS), axis=0, return_inverse=True)
    weld = weld.ravel()
    first = np.full(weld.max() + 1, -1)
    first[weld[::-1]] = np.arange(len(weld))[::-1]
    t = weld[tris]
    edges = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    uniq, count = np.unique(edges, axis=0, return_counts=True)
    return first[uniq[count == 1]].reshape(-1, 2)


def _loops(edges: np.ndarray) -> list:
    """The connected runs of open edges, as edge arrays."""
    if not len(edges):
        return []
    ids, flat = np.unique(edges, return_inverse=True)
    flat = flat.reshape(-1, 2)
    parent = list(range(len(ids)))

    def root(i):
        """Union-find root."""
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in flat:
        parent[root(a)] = root(b)
    label = np.array([root(a) for a, _ in flat])
    return [edges[label == k] for k in np.unique(label)]


def _on_seam(seam: tuple, points: np.ndarray, fnv_points: np.ndarray, edge: np.ndarray, loops: list) -> np.ndarray:
    """The vertices that move onto `seam`'s FO4 edge: open-edge ones within SEAM_REACH of its FNV edge (FNV's
    frame) and skin `loops` wholly within LOOP_REACH of it; with no FNV edge (FNV's male neck), a skin shape's
    open-edge ones within LOOP_REACH of the FO4 edge itself, as placed."""
    fnv_edge, fo4_segments = seam
    if fnv_edge is None:
        rim = np.concatenate([np.zeros(0, int), *loops])
        return np.unique(rim[cKDTree(fo4_segments[0]).query(points[rim])[0] < LOOP_REACH]) if len(rim) else rim
    tree = cKDTree(fnv_edge)
    whole = [loop for loop in loops if tree.query(fnv_points[loop])[0].max() < LOOP_REACH]
    return np.unique(np.concatenate([edge[tree.query(fnv_points[edge])[0] < SEAM_REACH], *whole])).astype(int)


def _seams(points: np.ndarray, tris: np.ndarray, fnv_body: tuple, anchors: np.ndarray) -> list:
    """[(FNV edge points in FNV's frame or None, FO4 edge segments (a, b))]: FO4's body edges (wrists, neck) each
    with the FNV body edge whose retargeted centre is nearest it, when each is the other's nearest; an FO4 edge
    FNV's body lacks (FNV's male body has no neck edge) with None.
    See: docs/fork/fo4_spikes.md#spike-4-outfits
    """
    fnv_points, fnv_tris = fnv_body
    fnv_loops = _loops(open_edges(fnv_points, fnv_tris))
    fo4_loops = _loops(open_edges(points, tris))
    apart = np.linalg.norm(np.array([anchors[np.unique(loop)].mean(0) for loop in fnv_loops])[:, None]
                           - np.array([points[np.unique(loop)].mean(0) for loop in fo4_loops])[None], axis=2)
    paired = [int(apart[:, k].argmin()) for k in range(len(fo4_loops))]
    return [(fnv_points[np.unique(fnv_loops[f])] if apart[f].argmin() == k else None,
             (points[loop[:, 0]], points[loop[:, 1]])) for k, (loop, f) in enumerate(zip(fo4_loops, paired))]


def _nearest_on_segments(point: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The point on segments a[i]-b[i] nearest `point`."""
    ab = b - a
    t = np.clip(((point - a) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-12), 0.0, 1.0)
    candidates = a + t[:, None] * ab
    return candidates[np.argmin(np.linalg.norm(candidates - point, axis=1))]


def fnv_skeleton(path: Path) -> tuple:
    """({bone: world position}, {bone: parent}) of the FNV skeleton NIF at `path`."""
    skeleton = fnv_nif(path)
    joints, parents = {}, {}
    for node in skeleton.tree():
        if isinstance(node, NifFormat.NiNode):
            name = node.name.decode('cp1252')
            joints[name] = np.array(node.get_transform(skeleton).as_list())[3, :3]
            parents.update({c.name.decode('cp1252'): name for c in node.children if c})
    return joints, parents


def _anchors(fit: BodyFit, paths: list, head: tuple) -> tuple:
    """(the vertices of FNV's body and hands (NIFs at `paths`, body first) retargeted by `fit`, their smoothed
    offsets onto FO4's body-and-hands surface then out of FO4's `head` mesh (open at the neck), those vertices
    unmoved, FNV's body as (positions, triangles) in its own frame).
    See: docs/fork/fo4_spikes.md#outfit-conform
    """
    meshes = [fnv_mesh(path) for path in paths]
    rest = np.vstack([m[0] for m in meshes])
    anchors, _ = fit.retargeted(rest, np.vstack([m[1] for m in meshes]), [w for m in meshes for w in m[2]])
    samples = fit.skin_surface[0][0][0]
    offsets = samples[cKDTree(samples).query(anchors)[1]] - anchors
    _, near = cKDTree(anchors).query(anchors, k=NEIGHBOURS)
    for _ in range(SMOOTH_PASSES):
        offsets = offsets[near].mean(1)
    offsets += push_moves(anchors + offsets, head, True)
    return anchors, offsets, rest, (meshes[0][0], meshes[0][4])


def fnv_mesh(path: Path) -> tuple:
    """(positions, normals, weights, UVs, triangles) of the skinned, uncapped shapes of the FNV NIF at `path`."""
    root = fnv_nif(path)
    geoms = [g for g in root.tree() if isinstance(g, NifFormat.NiTriBasedGeom) and g.skin_instance and not is_cap(g)]
    parts = [fnv_skin(g, root) for g in geoms]
    starts = np.cumsum([0] + [len(p[0]) for p in parts])
    tris = np.vstack([np.array([t for t in g.data.get_triangles() if len(set(t)) == 3]) + start
                      for g, start in zip(geoms, starts)])
    return (np.vstack([p[0] for p in parts]), np.vstack([p[1] for p in parts]), [w for p in parts for w in p[2]],
            np.vstack([p[3] for p in parts]), tris)


def shape_materials(static_bytes: bytes, fnv_path: Path) -> dict:
    """{FNV shape index: material} of a converted FNV mesh (convert_static's); FNV's alternate textures count
    shapes in tree order."""
    static = nif_file.read(static_bytes)
    order = in_order(enumerate(g for g in fnv_nif(fnv_path).tree() if isinstance(g, NifFormat.NiTriBasedGeom)))
    out = {}
    for kind, b in static.blocks:
        found = order[static.strings[b['name']]] if kind == 'BSTriShape' else None
        index = found.popleft()[0] if found else None
        if index is not None and b['shader'] >= 0 and static.blocks[b['shader']][0] == 'BSLightingShaderProperty':
            out.setdefault(index, static.strings[static.blocks[b['shader']][1]['name']])
    return out


def in_order(geoms) -> dict:
    """{name: deque of (index, FNV geometry)} of `geoms` [(index, geometry)], in tree order. FNV names some
    shapes alike (a dress and its shoes both "arms"), and the converted shapes keep tree order, so each takes the
    next of its name."""
    out = collections.defaultdict(collections.deque)
    for index, geom in geoms:
        out[geom.name.decode('cp1252')].append((index, geom))
    return out


def paired(static, fnv_root) -> list:
    """[(BSTriShape, the FNV geometry of `fnv_root` it was converted from or None)] of converted mesh `static`."""
    fnv, out = in_order(enumerate(g for g in fnv_root.tree() if isinstance(g, NifFormat.NiTriBasedGeom))), []
    for shape in [static.blocks[i][1] for i in static.blocks[0][1]['children'] if static.blocks[i][0] == 'BSTriShape']:
        found = fnv[static.strings[shape['name']]]
        out.append((shape, found.popleft()[1] if found else None))
    return out


def segments(counts: list) -> bytes:
    """A BSSubIndexTriShape trailer of segments holding `counts` triangles each, in order, no sub-segments."""
    out, start = struct.pack('<3I', sum(counts), len(counts), len(counts)), 0
    for n in counts:
        out += struct.pack('<4I', start * 3, n, NO_PARENT, 0)
        start += n
    return out


def cap_segments(segs: list) -> bytes:
    """A BSSubIndexTriShape trailer whose segments hold dismemberment caps: per segment its [(user index, bone hash,
    triangles)] sub-segments, in order, as vanilla's radroach has them (no cut offsets, no .ssf name).
    See: docs/fork/fo4_own_rig.md#gore
    """
    total, at = len(segs) + sum(map(len, segs)), 0
    out = struct.pack('<3I', sum(n for subs in segs for _, _, n in subs), len(segs), total)
    starts, entries = [], b''
    for index, subs in enumerate(segs):
        starts.append(index + sum(map(len, segs[:index])))
        count = sum(n for _, _, n in subs)
        out += struct.pack('<4I', at * 3 if subs else 0, count, NO_PARENT, len(subs))
        entries += struct.pack('<3I', index, NO_PARENT, 0)
        for user, bone, n in subs:
            out += struct.pack('<4I', at * 3, n, starts[-1], 0)
            entries += struct.pack('<3I', user, bone, 0)
            at += n
    return out + struct.pack(f'<2I{len(starts)}I', len(segs), total, *starts) + entries + struct.pack('<H', 0)


def caps_wound(tail: bytes) -> bool:
    """Whether a shape with BSSubIndexTriShape trailer `tail` is a dismemberment cap, hidden until a limb is cut.
    See: docs/fork/fo4_own_rig.md#gore
    """
    _, count, total = struct.unpack_from('<3I', tail) if len(tail) >= 12 else (0, 0, 0)
    if total <= count:
        return False
    at, users = 12 + 16 * total + 8 + 4 * count, set()
    for _ in range(total):
        user, _, cuts = struct.unpack_from('<3I', tail, at)
        users.add(user)
        at += 12 + 4 * cuts
    return bool(users & set(CAP_USERS.values()))


def copy_skeleton(nif, fit: BodyFit) -> dict:
    """Append FO4's body's skeleton nodes under `nif`'s root; {body node index: new index}."""
    kept = [i for i, (kind, _) in enumerate(fit.body.blocks) if kind == 'NiNode' and i]
    new = {old: len(nif.blocks) + k for k, old in enumerate(kept)}
    for old in kept:
        b = dict(fit.body.blocks[old][1])
        b.update(name=nif.string(fit.body.strings[b['name']]), extra=[], controller=NONE, collision=NONE,
                 children=[new[c] for c in b['children'] if c in new])
        nif.blocks.append(('NiNode', b))
    nif.blocks[0][1]['children'] += [new[c] for c in fit.body.blocks[0][1]['children'] if c in new]
    return new


def skin_blocks(nif, fit: BodyFit, nodes: dict, used: list, points: np.ndarray, local: np.ndarray,
                 weights: np.ndarray) -> int:
    """bone_skin() on body bones `used` (their nodes, bind data)."""
    return bone_skin(nif, [(nodes[fit.nodes[b]], *fit.bind[b][1:]) for b in used], points, local, weights)


def bone_skin(nif, bones: list, points: np.ndarray, local: np.ndarray, weights: np.ndarray) -> int:
    """Append a BSSkin::Instance and BoneData on `bones` [(node index, bind rotation, translation)] for a shape's
    points (`local`: per vertex, indices into `bones`); the instance's index."""
    out = bytearray(struct.pack('<I', len(bones)))
    for k, (_, rot, t) in enumerate(bones):
        mine = points[((local == k) & (weights > 0)).any(1)]
        mine = (mine @ rot.T + t) if len(mine) else np.zeros((1, 3))
        center = (mine.min(0) + mine.max(0)) / 2
        out += struct.pack('<4f9f3ff', *center, float(np.linalg.norm(mine - center, axis=1).max()), *rot.ravel(),
                           *t, 1.0)
    index = len(nif.blocks)
    nif.blocks.append(('BSSkin::Instance', struct.pack(f'<iiI{len(bones)}iI', 0, index + 1, len(bones),
                                                       *(node for node, _, _ in bones), 0)))
    nif.blocks.append(('BSSkin::BoneData', bytes(out)))
    return index


def on_neck(weights: list) -> bool:
    """Whether FNV per-vertex `weights` are all on FNV_NECK (a collar)."""
    return bool(weights) and all(w and set(w) <= FNV_NECK for w in weights)


def hand_held(weights: list) -> np.ndarray:
    """Per FNV per-vertex `weights`: whether it lies mostly on hand or finger bones."""
    return np.array([sum(v for b, v in w.items() if b.startswith(FNV_HAND_BONES)) > 0.5 * (sum(w.values()) or 1)
                     for w in weights], bool)


def on_hands(weights: list) -> bool:
    """Whether most of FNV per-vertex `weights` lie mostly on hand or finger bones."""
    return hand_held(weights).sum() > len(weights) / 2


def push_moves(at: np.ndarray, mesh: tuple, open_rim: bool = False) -> np.ndarray:
    """Each of `at` moved out of `mesh` (positions, triangles wound outward, surface samples) to PUSH_MARGIN
    along its nearest triangle's normal, zero for one already there; with `open_rim`, only points no lower than
    the mesh whose nearest surface point lies along that normal (within PUSH_MARGIN)."""
    corners = mesh[0][mesh[1]]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    samples, owner, _ = mesh[2]
    dist, i = cKDTree(samples).query(at)
    n = normal[owner[i]]
    depth = PUSH_MARGIN - np.einsum('ij,ij->i', at - samples[i], n)
    if open_rim:
        depth = np.where((dist <= depth) & (at[:, 2] >= mesh[0][:, 2].min()), depth, 0.0)
    return np.maximum(depth, 0.0)[:, None] * n


def pushed(points: np.ndarray, mesh: tuple) -> np.ndarray:
    """`points` moved out of `mesh` (push_moves), each move first smoothed over the nearest points."""
    move = push_moves(points, mesh)
    if len(points) > NEIGHBOURS:
        _, near = cKDTree(points).query(points, k=NEIGHBOURS)
        for _ in range(SMOOTH_PASSES):
            move = move[near].mean(1)
    points = points + move
    for _ in range(PUSH_PASSES):
        points = points + push_moves(points, mesh)
    return points


def neck_skin(nif, fit: BodyFit, made: 'WornShape') -> int:
    """Weight `made` fully to FO4's NECK_BONE (`fit.neck`), its node found in `nif` or added under the root;
    its skin instance (bone_skin).
    See: docs/fork/fo4_pipeline.md#neck-items
    """
    rot, at = fit.neck
    node = next((i for i, block in enumerate(nif.blocks) if i and block and block[0] == 'NiNode'
                 and nif.strings[block[1]['name']] == NECK_BONE), None)
    if node is None:
        node = len(nif.blocks)
        nif.blocks.append(('NiNode', {'name': nif.string(NECK_BONE), 'extra': [], 'controller': NONE, 'flags': 0xE,
                                      'translation': tuple(map(float, at)), 'rotation': tuple(map(float, rot.ravel())),
                                      'scale': 1.0, 'collision': NONE, 'children': []}))
        nif.blocks[0][1]['children'].append(node)
    for v in made.fields['vertices']:
        v.update(weights=(1.0, 0.0, 0.0, 0.0), bones=(0, 0, 0, 0))
    ones = np.zeros_like(made.weights)
    ones[:, 0] = 1.0
    return bone_skin(nif, [(node, rot.T, -rot.T @ at)], made.points, np.zeros_like(made.local), ones)


def originals(converted: tuple, fnv: tuple) -> np.ndarray:
    """Per converted vertex (positions, UVs, unit normals), the index of its FNV original (the same three)."""
    def key(pos, uv, nrm):
        """A vertex as one point: position, scaled UV, scaled normal."""
        unit = nrm / np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
        return np.hstack([pos, MATCH_UV * uv, MATCH_NORMAL * unit])
    return cKDTree(key(*fnv)).query(key(*converted))[1]


@dataclass
class WornShape:
    """A shape skinned on FO4's body: its BSTriShape fields, triangles per segment, body bones `used` and per
    vertex positions, bone indices into `used` and weights."""
    fields: dict
    counts: list
    used: list
    points: np.ndarray
    local: np.ndarray
    weights: np.ndarray


def _segment_order(segment: np.ndarray, first_person: bool) -> tuple:
    """(triangle indices sorted by segment, triangles per segment): arm segments only in first person."""
    n = FIRST_PERSON_SEGMENTS if first_person else SEGMENTS
    order = [s for s in range(n) if not first_person or s in ARMS]
    kept = np.concatenate([np.flatnonzero(segment == s) for s in order])
    return kept, [int((segment[kept] == s).sum()) for s in range(n)]


def _fitted(shape: dict, fit: BodyFit, fnv: tuple, frame: 'np.ndarray | None', skin: bool = False) -> tuple:
    """(positions, normals, UVs, triangles, share on FNV's head per vertex, FNV weights per vertex) of static shape
    `shape` (of FNV shape `fnv`: fnv_skin, bind_shape) moved onto FO4's body, its edges on FNV's body edges onto
    FO4's and on FO4's body texture when `skin`; the head's share placed as headgear (HeadPart.placed through
    `frame`: head_frame) and blended in."""
    pos, uv, nrm, tris = shape_arrays(shape)
    (match_pos, match_nrm, fnv_weights, fnv_uv), (fnv_pos, fnv_nrm) = fnv
    near = originals((pos, uv, nrm), (match_pos, fnv_uv, match_nrm))
    weights = [fnv_weights[i] for i in near]
    points, normals = fit.placed(fnv_pos[near], fnv_nrm[near], weights)
    share = np.array([w.get(FNV_HEAD, 0.0) / (sum(w.values()) or 1.0) for w in weights]) if frame is not None \
        else np.zeros(len(near))
    if share.any():
        head, head_normals = fit.head.placed(fnv_pos[near], fnv_nrm[near], frame)
        points = points + share[:, None] * (head - points)
        normals = normals + share[:, None] * (head_normals - normals)
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    points = fit.seamed(points, fnv_pos[near], tris, skin)
    if not skin:
        return points, normals, uv, tris, share, weights
    source, tris, uv = fit.on_body_texture(points, tris)
    return points[source], normals[source], uv, tris, share[source], [weights[i] for i in source]


def _off_hands(fit: BodyFit, parts: list) -> list:
    """`parts` (shape, skin, source, _fitted) with cloth out of FO4's hands."""
    return [(shape, skin, source, fitted if skin else (fit.off_hands(fitted[0], fitted[5]), *fitted[1:]))
            for shape, skin, source, fitted in parts]


def worn_shape(fitted: tuple, fit: BodyFit, first_person: bool, amount: np.ndarray) -> 'WornShape | None':
    """A `fitted` shape (_fitted) skinned on FO4's body, `amount` of the way to its FNV weights (BodyFit.loose),
    its share on FNV's head on HEAD, its triangles in body-part segments (arms only in first person); None when
    nothing is left of it."""
    points, normals, uv, tris, share, own = fitted
    weights, bones = fit.skin(points, share if share.any() else None, (own, amount))
    strength = np.zeros((len(tris), len(fit.bones)))
    for k in range(3):
        np.add.at(strength, (np.repeat(np.arange(len(tris)), WEIGHTS_PER_VERTEX), bones[tris[:, k]].ravel()),
                  weights[tris[:, k]].ravel())
    kept, counts = _segment_order(np.array([segment_of(fit.bones[b]) for b in strength.argmax(1)]), first_person)
    return skinned_shape((points, normals, uv), tris[kept], (weights, bones), counts) if len(kept) else None


def skinned_shape(arrays: tuple, tris: np.ndarray, skin: tuple, counts: list) -> WornShape:
    """The skinned shape of `tris` over per-vertex (positions, normals, UVs) `arrays` and (weights, bone indices)
    `skin` (unused vertices dropped), its segments holding `counts` triangles."""
    used_verts, flat = np.unique(tris, return_inverse=True)
    tris = flat.reshape(-1, 3)
    points, normals, uv = (a[used_verts] for a in arrays)
    weights, bones = (a[used_verts] for a in skin)
    used = sorted(set(bones[weights > 0].tolist()))
    local = np.where(weights > 0, np.searchsorted(used, bones), 0)
    verts = vertices(points, uv, normals, None, tris)
    for v, w, b in zip(verts, weights, local):
        v.update(weights=tuple(map(float, w)), bones=tuple(map(int, b)))
    center = (points.min(0) + points.max(0)) / 2
    fields = dict(vertices=verts, triangles=[tuple(map(int, t)) for t in tris], vertex_desc=DESC_SKINNED,
                  translation=(0.0, 0.0, 0.0), rotation=IDENTITY, scale=1.0, collision=NONE, extra=[],
                  controller=NONE, bound=(*map(float, center), float(np.linalg.norm(points - center, axis=1).max())))
    return WornShape(fields, counts, used, points, local, weights)


def text(nif, index: int) -> str:
    """`nif`'s string `index`; '' for -1 (unset), not the last string."""
    return nif.strings[index] if index >= 0 else ''


def copy_material(nif, static, shape: dict) -> tuple:
    """Append copies of static shape `shape`'s shader (and texture set) and alpha property; (shader, alpha)."""
    kind, shader = static.blocks[shape['shader']]
    index = len(nif.blocks)
    shader = dict(shader, name=nif.string(text(static, shader['name'])), extra=[], controller=NONE)
    nif.blocks.append((kind, shader))
    if kind == 'BSLightingShaderProperty':
        shader.update(root_material=nif.empty_string(), texture_set=index + 1)
        nif.blocks.append(static.blocks[static.blocks[shape['shader']][1]['texture_set']])
    alpha = NONE
    if shape['alpha_property'] != NONE:
        alpha = len(nif.blocks)
        nif.blocks.append(static.blocks[shape['alpha_property']])
    return index, alpha


def _body_material(nif, fit: BodyFit) -> int:
    """Append copies of FO4's body skin shader and its texture set; the shader's index."""
    body = fit.body
    shader = body.blocks[fit.skin_shader][1]
    index = len(nif.blocks)
    root = text(body, shader['root_material'])
    nif.blocks.append(('BSLightingShaderProperty', dict(
        shader, name=nif.string(text(body, shader['name'])), extra=[], controller=NONE, texture_set=index + 1,
        root_material=nif.string(root) if root else nif.empty_string())))
    nif.blocks.append(body.blocks[shader['texture_set']])
    return index


def _wanted(geom, first_person: bool) -> bool:
    """Whether FO4 draws `geom`: skinned, no cap, its view's forearm (PIPBOY_ON)."""
    hidden = PIPBOY_OFF if first_person else PIPBOY_ON
    return bool(geom is not None and geom.skin_instance and not is_cap(geom)
                and not geom.name.lower().startswith(hidden))


def worn(static_bytes: bytes, fnv_path: Path, fit: BodyFit, first_person: bool = False, own_hands: bool = False) -> bytes:
    """The FO4 worn NIF of a converted FNV outfit (convert_static's, of the FNV NIF at `fnv_path`), on `fit`'s
    body; arms only when `first_person`; with `own_hands` its hands stay as they are, none being drawn beneath."""
    static = without_havok(nif_file.read(static_bytes))
    fnv_root = fnv_nif(fnv_path)
    root = static.blocks[0][1]
    nif = nif_file.NifFile()
    nif.blocks.append(('NiNode', dict(root, name=nif.string(static.strings[root['name']]), extra=[], children=[])))
    nodes = copy_skeleton(nif, fit)
    frame = head_frame(fnv_path, fit.head.fnv_head) if fit.head else None
    parts = []
    for shape, geom in paired(static, fnv_root):
        if not _wanted(geom, first_person):
            continue
        source = fnv_skin(geom, fnv_root)
        hands = on_hands(source[2])
        skin = is_skin(geom) and not (own_hands and hands)
        if not (skin and hands):
            parts.append((shape, skin, source, _fitted(shape, fit, (source, bind_shape(geom, fnv_root)), frame, skin)))
    parts = parts if own_hands else _off_hands(fit, parts)
    for (shape, skin, source, fitted), amount in zip(parts, fit.loose([part[3][0] for part in parts])):
        made = worn_shape(fitted, fit, first_person, amount)
        if made is None:
            continue
        index = len(nif.blocks)
        nif.blocks.append(None)
        if skin:
            shader, alpha = _body_material(nif, fit), NONE
        else:
            shader, alpha = copy_material(nif, static, shape)
            nif.blocks[shader][1]['flags1'] |= SHADER_SKINNED
        skin = (neck_skin(nif, fit, made) if on_neck(source[2])
                else skin_blocks(nif, fit, nodes, made.used, made.points, made.local, made.weights))
        out = dict(shape, **made.fields, name=nif.string(static.strings[shape['name']]), shader=shader,
                   alpha_property=alpha, skin=skin)
        nif.blocks[index] = ('BSSubIndexTriShape', pack_tri_shape(out) + segments(made.counts))
        nif.blocks[0][1]['children'].append(index)
    return nif_file.write(nif)
