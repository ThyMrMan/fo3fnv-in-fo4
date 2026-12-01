"""An FNV fist weapon (power fist, gauntlet, knuckles, glove) as Fallout 4's own are: a rigid mesh on the Weapon bone.

FNV shows one as a right-hand armor addon (the WEAP's BIPL list), skinned to the hand, and for some a rigid part around
the fist as well (MODL, on the Weapon bone). The addon is fitted to FO4's body as an outfit is (nif.outfit.worn),
posed as FO4's fist graph holds the hand, and left rigid in the Weapon bone's frame, less what lies on the left hand; the
rigid part is put where it sits on FNV's hand (hand_turn).

See: docs/fork/fo4_spikes.md#spike-4-fists
"""

import itertools
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from asset_convert.havok.clip_retarget import compose
from external.pynifly_hkx.anim_fo4 import parse_fo4_animation
from fo4_import.havok.gun_clips import THIRD_SKELETON, WEAPON, fo4_skeleton
from fo4_import.havok.human_clip import BONES
from fo4_import.havok.gun_third import vanilla_worlds
from fo4_import.havok.gun_view import with_helpers
from fo4_import.nif import file as nif_file
from fo4_import.nif.blocks import NONE, SHADER_SKINNED, Reader, read_tri_shape
from fo4_import.nif.collision import convex_collision
from fo4_import.nif.convert_static import BSX_ARTICULATED, BSX_DYNAMIC, BSX_HAVOK, DESC_PLAIN, IDENTITY, vertices
from fo4_import.nif.elric import without_havok
from fo4_import.nif.gun import node_worlds
from fo4_import.nif.headgear import shape_arrays
from fo4_import.nif.outfit import bone_data, copy_material, shape_bones
from fo4_import.nif.terminal import placed_bounds
from fo4_import.nif.weapon import FIST, hold_world

#: The FO4 clip a fist is posed in, and the skeleton NIF its skins also need bones of.
CLIP = 'meshes\\actors\\character\\animations\\boxingglove\\powerfistrighthandblend.hkx'
SKELETON = 'meshes\\actors\\character\\characterassets\\skeleton.nif'
#: The FNV bones the rigid part's place on the hand is read from.
PALM = tuple(f'Bip01 R {part}' for part in ('Hand', 'Thumb1', 'Finger1', 'Finger2', 'Finger3', 'Finger4'))
#: How FO4's left hand and arm bones begin.
LEFT = 'LArm'
#: A dropped item's BSXFlags, until it is dressed (nif.weapon).
BSX = BSX_HAVOK | BSX_DYNAMIC | BSX_ARTICULATED


def grip_frames(read) -> dict:
    """{FO4 bone: its frame in the Weapon bone's} in CLIP, game files read by `read`(path)."""
    skeleton = fo4_skeleton(read(THIRD_SKELETON))[0]
    world = vanilla_worlds(parse_fo4_animation(read(CLIP)), skeleton, 0)
    named = with_helpers({n: world[i] for i, n in enumerate(skeleton.names)}, read(SKELETON))
    inverse = np.linalg.inv(named[WEAPON])
    return {name: frame @ inverse for name, frame in named.items()}


def hand_turn(export_dir: Path, frames: dict) -> np.ndarray:
    """The row-vector 4x4 from FNV's Weapon frame, in its fist hold, to FO4's (`frames`: grip_frames), the two right hands
    best aligned."""
    world, skeleton = hold_world(export_dir, FIST)
    inverse = np.linalg.inv(world[skeleton.index[WEAPON]])
    fnv = np.array([(world[skeleton.index[b]] @ inverse)[3, :3] for b in PALM])
    fo4 = np.array([frames[BONES[b]][3, :3] for b in PALM])
    out = np.eye(4)
    out[:3, :3] = Rotation.align_vectors(fo4 - fo4.mean(0), fnv - fnv.mean(0))[0].as_matrix().T
    out[3, :3] = fo4.mean(0) - fnv.mean(0) @ out[:3, :3]
    return out


def posed(shape: dict, skin: tuple, frames: dict) -> tuple:
    """(positions, unit normals, each vertex's share on the left arm) of skinned `shape`, its `skin` (bone names,
    BSSkin::BoneData), at bone `frames`."""
    names, data = skin
    mats = np.array([compose(t, rot.T) @ frames[n] for n, (_, rot, t) in zip(names, data)])
    bones = np.array([(list(v['bones']) + [0] * 4)[:4] for v in shape['vertices']])
    weights = np.array([(list(v['weights']) + [0.0] * 4)[:4] for v in shape['vertices']], float)
    pos, _, nrm, _ = shape_arrays(shape)
    placed = np.einsum('nk,nkij->nij', weights, mats[bones])
    points = np.einsum('ni,nij->nj', np.c_[pos, np.ones(len(pos))], placed)[:, :3]
    normals = np.einsum('ni,nij->nj', nrm, placed[:, :3, :3])
    left = (weights * np.array([n.startswith(LEFT) for n in names])[bones]).sum(1)
    return points, normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9), left


def rigid(shape: dict, skin: tuple, frames: dict) -> 'dict | None':
    """Skinned `shape`'s BSTriShape fields as posed(), its left half left out; None when nothing is left."""
    points, normals, left = posed(shape, skin, frames)
    tris = np.array(shape['triangles'], int).reshape(-1, 3)
    tris = tris[(left[tris] < 0.5).all(1)]
    if not len(tris):
        return None
    used, flat = np.unique(tris, return_inverse=True)
    uv = np.array([shape['vertices'][i]['uv'] for i in used], float)
    return placed(shape, (points[used], uv, normals[used]), flat.reshape(-1, 3))


def placed(shape: dict, arrays: tuple, tris: np.ndarray) -> dict:
    """BSTriShape fields `shape` with `arrays` (positions, UVs, unit normals) and `tris`, unskinned, at the root."""
    points, uv, normals = arrays
    center = (points.min(0) + points.max(0)) / 2
    radius = float(np.linalg.norm(points - center, axis=1).max())
    return dict(shape, vertices=vertices(points, uv, normals, None, tris), triangles=[tuple(map(int, t)) for t in tris],
                vertex_desc=DESC_PLAIN, skin=NONE, bound=(*map(float, center), radius), translation=(0.0, 0.0, 0.0),
                rotation=IDENTITY, scale=1.0, collision=NONE, extra=[], controller=NONE)


def worn_shapes(source, frames: dict):
    """(its fields, rigid()) of each shape of worn NIF `source` something is left of."""
    for kind, block in source.blocks:
        if kind == 'BSSubIndexTriShape':
            shape = read_tri_shape(Reader(block))
            refs, data = shape_bones(source, shape)
            names = [source.strings[source.blocks[r][1]['name']] for r in refs]
            made = rigid(shape, (names, bone_data(source.blocks[data][1])), frames)
            if made is not None:
                yield shape, made


def rigid_shapes(source, turn: np.ndarray):
    """(its fields, placed()) of each lit shape of converted static NIF `source`, moved by `turn`."""
    for index, world in node_worlds(source).items():
        kind, shape = source.blocks[index]
        if kind == 'BSTriShape' and source.blocks[shape['shader']][0] == 'BSLightingShaderProperty':
            pos, uv, nrm, tris = shape_arrays(shape)
            move = world @ turn
            normals = nrm @ move[:3, :3]
            normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
            yield shape, placed(shape, ((np.c_[pos, np.ones(len(pos))] @ move)[:, :3], uv, normals), tris)


def fist(worn: bytes, part: 'bytes | None', frames: dict, turn: np.ndarray, template) -> 'tuple | None':
    """(NIF bytes, OBND) of worn mesh `worn` (outfit.worn) made rigid at `frames` (grip_frames), with converted rigid
    `part` moved by `turn` (hand_turn), its collision a box on FNV collision object `template`'s body; None for
    nothing left."""
    source, nif = nif_file.read(worn), nif_file.NifFile()
    root = dict(source.blocks[0][1], name=nif.string(source.strings[source.blocks[0][1]['name']]), extra=[], children=[])
    nif.blocks.append(('NiNode', root))
    sources = [(source, worn_shapes(source, frames))]
    if part is not None:
        static = without_havok(nif_file.read(part))
        sources.append((static, rigid_shapes(static, turn)))
    for source, shapes in sources:
        for shape, made in shapes:
            shader, alpha = copy_material(nif, source, shape)
            nif.blocks[shader][1]['flags1'] &= ~SHADER_SKINNED
            root['children'].append(len(nif.blocks))
            nif.blocks.append(('BSTriShape', dict(made, name=nif.string(source.strings[shape['name']]), shader=shader,
                                                  alpha_property=alpha)))
    box = placed_bounds(nif)
    if box is None:
        return None
    nif.blocks.append(('BSXFlags', {'name': nif.string('BSX'), 'value': BSX}))
    root['extra'].append(len(nif.blocks) - 1)
    corners = np.array(list(itertools.product(*zip(box[:3], box[3:]))), float)
    root['collision'] = convex_collision(nif, 0, corners, template)
    return nif_file.write(nif), box
