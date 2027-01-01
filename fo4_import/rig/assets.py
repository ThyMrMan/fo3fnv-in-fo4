"""An FNV creature's own rig as FO4 files: skeleton.hkx (the animation skeleton only), clips with root motion,
skeleton.nif (FNV's ragdoll and a character controller through hknp_ragdoll) and the skinned body.

Bone names are FNV's except the accumulation root `Bip01`, which is `Root` (vanilla FO4's bone 0) everywhere.
The ragdoll lives only in skeleton.nif: a ragdoll and mappers in skeleton.hkx beside it freeze plain deaths.

See: docs/fork/fo4_spikes.md#own-rig-ragdoll
"""

import math
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from asset_convert.havok.hkx_anim import clip_to_animation_data
from asset_convert.havok.hkx_skeleton import BONE_RENAMES, Bone, load_skeleton_bones, mat33_to_quat_xyzw
from external.pynifly_hkx.anim_fo4 import (BonePose, Skeleton, fo4_animation_header, write_fo4_animation,
                                          write_fo4_skeleton)
from fo4_import.havok import packfile
from fo4_import.havok.anim_offsets import motion as root_motion
from fo4_import.havok.kf_cache import HOLD, REPEAT, RUN, layered
from fo4_import.nif import convert_static as CS
from fo4_import.nif import file as F
from fo4_import.nif import hknp_ragdoll
from fo4_import.nif.animation import add_nodes
from fo4_import.nif.ragdoll_order import in_node_order
from fo4_import.nif.blocks import NONE, SHADER_SKINNED, pack_tri_shape
from fo4_import.nif.collision import character_controller
from fo4_import.nif.convert_static import NifFormat
from fo4_import.nif.headgear import shape_arrays
from fo4_import.rig.table import WEAPON, weapon_node
from fo4_import.nif.outfit import BODY_CAP, CAP_USERS, LIMB_CAP, bone_skin, cap_segments, copy_material, fnv_nif, fnv_skin, is_cap, originals, paired, prn_bone, segments, skinned_shape
from fo4_import.nif.clip_shaders import clip_channels
from fo4_import.nif.shader_anim import add_running, emit_multi, free_controllers, free_running, shape_entry

FNV_ROOT, ROOT = 'Bip01', 'Root'
#: A bone pose (translation, rotation w x y z, scale) unmoved: FNV plays a clip's accumulation root so.
UNMOVED = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0), 1.0)
#: The node FO4 fires a gun's shots from, under the node the gun hangs on.
FIRE_NODE = 'ProjectileNode'
#: The name load_skeleton_bones (written for Skyrim) gives FNV's accumulation root.
SKYRIM_ROOT = 'NPC Root [Root]'
#: Bones whose translation animates (vanilla unlocks Root and its body root only).
UNLOCKED = {ROOT, 'Bip01 NonAccum'}
#: The clip roles the graph plays round and round; every other plays once, in combat.
LOOPED = ('Idle', 'TurnLeft', 'TurnRight', 'WalkForward', 'RunForward', 'WalkBackward', 'CombatIdle', 'Talk')
#: Decimals FNV vertices are welded at when a converted triangle is looked up among its partitions'.
WELD_DECIMALS = 3
#: Bone weights kept per vertex (FO4's skinned shapes take four).
WEIGHTS = 4
#: Vanilla creature skeleton.nif BSXFlags (Havok, Ragdoll, Dynamic, Articulated): 28 of 33 actor skeletons.
SKELETON_BSX = 0xC6
#: The shape FNV's SetSecuritronExpression retextures, and its texture by (face, expression) (FalloutNV.exe's).
SCREEN_SHAPE, SCREEN_TEXTURE = 'Screen01:0', 'textures\\creatures\\securitron\\{}_{}.dds'


def fo4_name(name: str) -> str:
    return ROOT if name in (FNV_ROOT, SKYRIM_ROOT) else name


def skeleton_bones(fnv_skeleton: Path, fire: tuple = ()) -> list:
    """The FNV skeleton's bones (load_skeleton_bones), parents first, the accumulation root as Root; WEAPON moved
    onto FNV node fire[0] turned fire[1] when given (move_weapon)."""
    bones = load_skeleton_bones(str(fnv_skeleton))
    for b in bones:
        b.name = fo4_name(b.name)
    return move_weapon(bones, *fire) if fire else bones


def move_weapon(bones: list, fire: str, turn: tuple) -> list:
    """`bones` with WEAPON (childless) last, under bone `fire`, turned `turn` (aim_turn), as the eyebot's WEAPON
    sits on its Laser bone in line with its ProjectileNode: FO4 fires a gun from the model it hangs there.
    See: docs/fork/fo4_own_rig.md#ranged
    """
    bones = lift_children(bones, WEAPON)
    names = [b.name for b in bones]
    kept = [b for b in bones if b.name != WEAPON]
    index = {b.name: i for i, b in enumerate(kept)}
    out = [Bone(b.name, index[names[b.parent]] if b.parent >= 0 else -1, b.translation, b.quat_xyzw, b.scale)
           for b in kept]
    m = NifFormat.Matrix33()
    (m.m_11, m.m_12, m.m_13, m.m_21, m.m_22, m.m_23, m.m_31, m.m_32, m.m_33) = turn
    return out + [Bone(WEAPON, index[fire], (0.0, 0.0, 0.0), mat33_to_quat_xyzw(m), 1.0)]


def lift_children(bones: list, name: str) -> list:
    """`bones` with bone `name`'s children moved, in place, onto its parent.
    See: docs/fork/fo4_own_rig.md#think-tank
    """
    at = next((i for i, b in enumerate(bones) if b.name == name), None)
    return bones if at is None else [lifted(bones[at], b) if b.parent == at else b for b in bones]


def lifted(parent, child):
    """Bone `child` (under Bone `parent`) on `parent`'s parent, in the same place."""
    r, t = skeleton_frames([Bone(parent.name, -1, parent.translation, parent.quat_xyzw, parent.scale),
                            Bone(child.name, 0, child.translation, child.quat_xyzw, child.scale)])[child.name]
    scale = parent.scale * child.scale
    m = NifFormat.Matrix33()
    (m.m_11, m.m_12, m.m_13, m.m_21, m.m_22, m.m_23, m.m_31, m.m_32, m.m_33) = (r / scale).T.flatten()
    return Bone(child.name, parent.parent, tuple(float(v) for v in t), mat33_to_quat_xyzw(m), scale)


def aim_turn(bones: list, clip, node: str, at: float) -> tuple:
    """The rotation (row-major) under bone `node` that faces a gun level ahead (+Y forward, +Z up, model space) in
    decoded FNV clip `clip`'s pose at `at` seconds, the root unmoved: FO4 fires along the gun's node, FNV toward its target.
    See: docs/fork/fo4_own_rig.md#ranged
    """
    frame = int(np.argmin(np.abs(np.asarray(clip.times) - at)))
    pose = {b.name: b.quat_xyzw for b in bones}
    pose.update({fo4_name(BONE_RENAMES.get(t.bone, t.bone)): (*t.rotations[frame][1:], t.rotations[frame][0])
                 for t in clip.tracks if t.rotations is not None})
    pose.update({b.name: (0.0, 0.0, 0.0, 1.0) for b in bones if b.parent < 0})
    world = skeleton_frames([Bone(b.name, b.parent, b.translation, pose[b.name], b.scale) for b in bones])[node][0]
    return tuple(float(v) for v in (world / np.linalg.norm(world, axis=0)).T.flatten())


def write_skeleton(path: Path, bones: list) -> None:
    """skeleton.hkx: the animation skeleton alone, in vanilla's layout."""
    skel = Skeleton(name=ROOT, bones=[b.name for b in bones], parents=[b.parent for b in bones],
                    reference_pose=[BonePose(list(b.translation), list(b.quat_xyzw), [b.scale] * 3) for b in bones],
                    lock_translation=[b.name not in UNLOCKED for b in bones])
    path.parent.mkdir(parents=True, exist_ok=True)
    write_fo4_skeleton(str(path), skel)


def motion_samples(motion, frames: int) -> list:
    """Per frame (x, y, z, yaw) since the first: FNV's accumulation-root motion as FO4's reference frame."""
    trans = motion['translations'] if motion and motion['translations'] is not None else np.zeros((frames, 3))
    yaw = np.zeros(frames)
    if motion and motion['rotations'] is not None:
        q = motion['rotations']
        yaw = np.unwrap(2.0 * np.arctan2(q[:, 3], q[:, 0]))
    return [(float(x), float(y), float(z), float(a)) for (x, y, z), a in zip(trans, yaw)]


def with_motion(clip: bytes, samples: list) -> bytes:
    """Our `clip` with its zero hkaDefaultAnimatedReferenceFrame samples filled with `samples`."""
    data, pf = bytearray(clip), packfile.read(clip, only=frozenset())
    rel = next(s for s, c in pf.virtual if c == 'hkaDefaultAnimatedReferenceFrame')
    member = next(m for m in pf.cl.members('hkaDefaultAnimatedReferenceFrame') if m.name == 'referenceFrameSamples')
    at = pf.local[rel + member.offset]
    count = struct.unpack_from('<i', data, pf.base + rel + member.offset + 8)[0]
    if count != len(samples):
        raise ValueError(f'{count} samples, {len(samples)} frames')
    for i, s in enumerate(samples):
        struct.pack_into('<4f', data, pf.base + at + 16 * i, *s)
    return bytes(data)


def patch_motion(path: Path, samples: list) -> None:
    """with_motion() of the clip at `path`, in place."""
    path.write_bytes(with_motion(path.read_bytes(), samples))


def traveling(clip: bytes, vanilla: bytes) -> bytes:
    """Our `clip`, made over vanilla clip `vanilla`, with that clip's root motion, by share of its length.
    See: docs/fork/fo4_combat_feel.md#travel
    """
    theirs = np.array(root_motion(vanilla).samples, float)
    if len(theirs) < 2:
        return clip
    at = np.linspace(0.0, len(theirs) - 1, fo4_animation_header(clip).num_frames)
    return with_motion(clip, np.stack([np.interp(at, range(len(theirs)), way) for way in theirs.T], axis=1).tolist())


def travel_as(path: Path, vanilla: bytes) -> None:
    """traveling() of the clip at `path`, in place."""
    path.write_bytes(traveling(path.read_bytes(), vanilla))


def base_of(role: str, clips) -> str:
    """The idle among roles `clips` that `role` plays over; '' for Idle."""
    return '' if role == 'Idle' else 'CombatIdle' if role not in LOOPED and 'CombatIdle' in clips else 'Idle'


def below(role: str, clips: dict, folder) -> list:
    """[(.kf in `folder`, how)] `role` of `clips` plays over (layered()), the nearest first.
    See: docs/fork/fo4_own_rig.md#untracked
    """
    base, out = base_of(role, clips), []
    while base:
        out.append((folder / clips[base], REPEAT if role == 'Talk' else HOLD if role in LOOPED else RUN))
        role, base = base, base_of(base, clips)
    return out


def write_clip(kf: Path, path: Path, bones: list, held: tuple = (), under: tuple = ()) -> dict:
    """FNV clip `kf` as an FO4 animation on `bones`, root motion in its reference frame, the root unmoved where
    the clip has no track for it (FNV plays the accumulation root so, whatever the skeleton's rest); a summary.
    Bones `held` keep their skeleton pose (FNV's keys for them dropped). `under`: layered()'s clips.
    See: docs/fork/fo4_own_rig.md#ranged
    See: docs/commentary/asset_convert_falloutnv.md#accum-root-identity
    """
    clip, motion = layered(kf, under)
    for track in clip.tracks:
        track.bone = fo4_name(BONE_RENAMES.get(track.bone, track.bone))
    clip.tracks = [t for t in clip.tracks if t.bone not in held]
    pose = {b.name: (tuple(b.translation), (b.quat_xyzw[3], *b.quat_xyzw[:3]), b.scale) for b in bones}
    pose[ROOT] = UNMOVED
    anim = clip_to_animation_data(clip, [b.name for b in bones], pose)
    anim.bone_names = [''] * anim.num_tracks
    path.parent.mkdir(parents=True, exist_ok=True)
    write_fo4_animation(str(path), anim)
    samples = motion_samples(motion, anim.num_frames)
    patch_motion(path, samples)
    end = samples[-1]
    return {'frames': anim.num_frames, 'duration': round(anim.duration, 3),
            'travel': round(math.hypot(end[0], end[1]), 1), 'yaw': round(math.degrees(end[3]), 1)}


def bound(fnv_skeleton: Path) -> tuple:
    """(centre, half sizes) of the FNV skeleton's BSBound, game units."""
    root = fnv_nif(fnv_skeleton)
    for e in root.get_extra_datas():
        if isinstance(e, NifFormat.BSBound):
            return (e.center.x, e.center.y, e.center.z), (e.dimensions.x, e.dimensions.y, e.dimensions.z)
    raise ValueError(f'{fnv_skeleton}: no BSBound')


def write_skeleton_nif(fnv_skeleton: Path, path: Path, fires: dict = None) -> dict:
    """skeleton.nif: every FNV bone (Bip01 as Root), FNV's ragdoll and a CharacterController/Bumper (hknp_ragdoll); BSXFlags 0xC6 and FNV's BSBound; each equip slot's gun node on its FNV fire node, turned (`fires`
    {slot: (node, turn)}, add_fire_node), its ragdoll in node order (ragdoll_order). {bone name: ragdoll bone
    index}, which the graph takes its ragdoll indices from."""
    pre = CS.convert(str(fnv_skeleton), animated=False, every_bone=True).nif
    pre.strings = [ROOT if s == FNV_ROOT else s for s in pre.strings]
    for slot, (under, turn) in (fires or {}).items():
        add_fire_node(pre, under, weapon_node(slot), turn)
    center, half = bound(fnv_skeleton)
    character_controller(pre, center, half, CS.NODE_FLAGS)
    ours = hknp_ragdoll.finish(F.read(F.write(pre)))
    if not ours:
        raise RuntimeError(f'our ragdoll writer does not cover {fnv_skeleton}')
    nif = finish_skeleton(in_node_order(ours), center, half)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(F.write(nif))
    return ragdoll_bones(nif)


def add_fire_node(nif, under: str, name: str, turn: tuple) -> None:
    """Put node `name` (FNV's WEAPON moved, else a new node) under the node named `under` (an FNV gun's fire node),
    turned `turn` (aim_turn), and hang FIRE_NODE on it unturned, as the standing turret's skeleton has it."""
    nodes = {BONE_RENAMES.get(nif.strings[b['name']], nif.strings[b['name']]): i
             for i, (kind, b) in enumerate(nif.blocks) if kind == 'NiNode'}
    if name not in nodes:
        nif.blocks.append(('NiNode', {**nif.blocks[nodes[under]][1], 'name': nif.string(name), 'extra': [],
                                      'controller': NONE, 'collision': NONE, 'children': []}))
        nodes[name] = len(nif.blocks) - 1
    weapon = nodes[name]
    for kind, block in nif.blocks:
        if kind == 'NiNode' and weapon in block['children']:
            block['children'].remove(weapon)
            block['children'] += lift_nif_children(nif, weapon)
    nif.blocks[nodes[under]][1]['children'].append(weapon)
    nif.blocks[weapon][1].update(translation=(0.0, 0.0, 0.0), rotation=turn, scale=1.0)
    nif.blocks.append(('NiNode', {**nif.blocks[weapon][1], 'name': nif.string(FIRE_NODE), 'extra': [],
                                  'controller': NONE, 'rotation': CS.IDENTITY,
                                  'collision': NONE, 'children': []}))
    nif.blocks[weapon][1]['children'].append(len(nif.blocks) - 1)


#: The one class ragdoll_bones decodes, so a ragdoll's shapes need no layout (the centaur's spheres).
RAGDOLL_DATA = frozenset({'hknpRagdollData'})


def lift_nif_children(nif, node: int) -> list:
    """Block `node`'s children, each put in its parent's frame where it is (its transform composed with the node's,
    rotations row-vector); the indices, which the node no longer holds.
    See: docs/fork/fo4_own_rig.md#think-tank
    """
    w = nif.blocks[node][1]
    sw = np.array(w['rotation']).reshape(3, 3)
    for child in w['children']:
        b = nif.blocks[child][1]
        t = np.array(w['translation']) + w['scale'] * sw.T @ np.array(b['translation'])
        b.update(translation=tuple(float(v) for v in t), scale=w['scale'] * b['scale'],
                 rotation=tuple(float(v) for v in (np.array(b['rotation']).reshape(3, 3) @ sw).flatten()))
    lifted_ids, w['children'] = w['children'], []
    return lifted_ids


def ragdoll_bones(nif) -> dict:
    """{bone name: ragdoll bone index} of a skeleton.nif's bhkRagdollSystem: each node's collision object names
    its body, and the ragdoll's boneToBodyMap gives the body's bone."""
    system = next(i for i, (k, _) in enumerate(nif.blocks) if k == 'bhkRagdollSystem')
    data = next(o['fields'] for o in packfile.read(nif.blocks[system][1][4:], only=RAGDOLL_DATA).objects
                if o['class'] == 'hknpRagdollData')
    bone_of_body = {body: bone for bone, body in enumerate(data['boneToBodyMap'])}
    out = {}
    for kind, block in nif.blocks:
        if kind == 'bhkNPCollisionObject':
            target, _flags, owner, body = struct.unpack_from('<iHiI', block)
            if owner == system:
                out[nif.strings[nif.blocks[target][1]['name']]] = bone_of_body[body]
    return out


def finish_skeleton(nif, center: tuple, half: tuple):
    """Vanilla creature skeleton extras on our ragdoll writer's output: BSXFlags 0xC6 and a BSBound on the root."""
    root = nif.blocks[0][1]
    for i in root['extra']:
        if nif.blocks[i][0] == 'BSXFlags':
            nif.blocks[i][1]['value'] = SKELETON_BSX
    if not any(nif.blocks[i][0] == 'BSBound' for i in root['extra']):
        nif.blocks.append(('BSBound', struct.pack('<i6f', nif.string('BBX'), *center, *half)))
        root['extra'].append(len(nif.blocks) - 1)
    return nif


def skeleton_frames(bones: list) -> dict:
    """{bone: (rotation, translation)} of each bone's world rest transform (column vectors), from the hkx pose."""
    world = {}
    for b in bones:
        x, y, z, w = b.quat_xyzw
        r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * b.scale
        t = np.array(b.translation)
        if b.parent >= 0:
            pr, pt = world[bones[b.parent].name]
            r, t = pr @ r, pr @ t + pt
        world[b.name] = (r, t)
    return world


def skin_arrays(weights: list, index: dict) -> tuple:
    """(weights, bone indices) per vertex: its WEIGHTS strongest FNV bones (renamed), normalized."""
    w, b = np.zeros((len(weights), WEIGHTS)), np.zeros((len(weights), WEIGHTS), int)
    for i, vw in enumerate(weights):
        top = sorted(((v, fo4_name(k)) for k, v in vw.items() if v > 0), reverse=True)[:WEIGHTS]
        total = sum(v for v, _ in top) or 1.0
        for k, (v, name) in enumerate(top):
            w[i, k], b[i, k] = v / total, index[name]
    return w, b


def body_skeleton(nif, fnv_skeleton: Path, bones: list) -> tuple:
    """The body's bone nodes (FNV's skeleton nodes, Bip01 as Root) under a new root in `nif`: (skin fit, {bone
    index: node block})."""
    skel_root = fnv_nif(fnv_skeleton)
    for node in skel_root.tree():
        if isinstance(node, NifFormat.NiNode) and node.name.decode('cp1252') == FNV_ROOT:
            node.name = ROOT.encode()
    order = [n for n in skel_root.tree() if isinstance(n, NifFormat.NiNode) and n is not skel_root]
    made = add_nodes(nif, order, skel_root, CS.NODE_FLAGS)
    by_name = {n.name.decode('cp1252'): made[id(n)] for n in order}
    frames = skeleton_frames(bones)
    fit = SimpleNamespace(bind={b.name: (frames[b.name][0].T, -frames[b.name][0].T @ frames[b.name][1]) for b in bones},
                          names=[b.name for b in bones], frames=frames)
    return fit, {i: by_name[b.name] for i, b in enumerate(bones) if b.name in by_name}


def screen_part(parts: list) -> 'Path | None':
    """The part among `parts` holding SCREEN_SHAPE, or None."""
    return next((p for p in parts if any(isinstance(g, NifFormat.NiTriBasedGeom) and g.name.decode('cp1252')
                                         == SCREEN_SHAPE for g in fnv_nif(p).tree())), None)


def retextured(static, name: str, texture: str) -> None:
    """Show FNV texture `texture` on converted mesh `static`'s unlit shape `name` (an effect shader's own texture)."""
    for kind, shape in static.nif.blocks:
        if kind == 'BSTriShape' and static.nif.strings[shape['name']] == name:
            static.nif.blocks[shape['shader']][1]['source_texture'] = f'textures\\{CS.fo4_texture(texture)}'
    static.textures = set(static.textures) | {texture}


def write_body(fnv_parts: list, fnv_skeleton: Path, bones: list, path: Path, export_dir: Path, looks: tuple = (),
               segments_of=None):
    """The FNV body parts `fnv_parts` as one body on their own bones (add_part), its triangles and dismemberment caps
    in segments by `segments_of` (limbs.Segments). `looks` is (idle clip, {shape name: FNV texture}): its shapes loop
    the idle's shader channels, and the named ones show those textures (retextured). The static conversions
    (convert_static: their materials and textures, for the caller to stage) and a per-shape summary."""
    idle, textures = (tuple(looks) + (None, None))[:2]
    looped = clip_channels(idle) if idle else None
    nif = F.NifFile()
    nif.blocks.append(('NiNode', {'name': nif.string(path.name), 'extra': [], 'controller': NONE,
                                  'flags': CS.NODE_FLAGS, 'translation': (0.0, 0.0, 0.0), 'rotation': CS.IDENTITY,
                                  'scale': 1.0, 'collision': NONE, 'children': []}))
    fit, nodes = body_skeleton(nif, fnv_skeleton, bones)
    rig = (fit, nodes, {b.name: i for i, b in enumerate(bones)}, (segments_of, sections(fnv_parts)))
    statics, summary = [], {}
    for part in fnv_parts:
        static = CS.convert(str(part), export_dir, animated=False)
        for name, texture in (textures or {}).items():
            retextured(static, name, texture)
        statics.append(static)
        summary.update(add_part(nif, static, fnv_nif(part), rig, (export_dir, looped)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(F.write(nif))
    return statics, summary


def add_part(nif, static, fnv_root, rig: tuple, looks: tuple) -> dict:
    """Append FNV body part `fnv_root`'s converted shapes (`static`) as BSSubIndexTriShapes on the body's bones
    (`rig`, add_skinned's): a skinned shape on its own bones, a rigid one weighted fully to the bone its part
    attaches to (`Prn`), each animated as animate() does with `looks` (texture root, idle clip channels). A
    summary per shape.

    See: docs/fork/fo4_own_rig.md#rigid-parts
    """
    prn = prn_bone(fnv_root)
    rigid = prn if prn and fo4_name(prn) in rig[2] else ''
    summary, made = {}, {}
    for shape, geom in paired(static.nif, fnv_root):
        name = static.nif.strings[shape['name']]
        if geom is not None and (geom.skin_instance or rigid):
            added = add_skinned(nif, static, shape, (geom, fnv_root, rigid), rig)
            if added:
                summary[name], made[name] = added
    animate(nif, fnv_root, made, looks)
    return summary


def animate(nif, fnv_root, made: dict, looks: tuple) -> None:
    """Give body shapes `made` (shape_entry by FNV name, from part `fnv_root`) the idle clip's shader channels as
    loops and their own free-running controllers on the other channels; `looks` is (texture root, clip_channels()
    of the idle or None).

    See: docs/fork/fo4_own_rig.md#screen-clips
    """
    texture_root, looped = looks
    when, clip = looped or (None, [])
    baked = [c for c in clip if c[0] in made]
    keys = {(c[0], c[1]) for c in baked}
    found = [f for f in free_controllers(fnv_root) if f[0] in made and (f[0], f[2]) not in keys]
    if not found and not baked:
        return
    at = {'shapes': made, 'peaks': CS.texel_peaks(fnv_root, texture_root)}
    free_running(nif, found, at['peaks'], made)
    materials = {g.name.decode('cp1252'): g for g in fnv_root.tree() if isinstance(g, NifFormat.NiTriBasedGeom)}
    for name, entry, source, fnv_type in baked:
        material = next((p for p in materials[name].get_properties() if isinstance(p, NifFormat.NiMaterialProperty)),
                        None)
        add_running(nif, at, (name, entry, source), (fnv_type, when, emit_multi(material)))


def add_skinned(nif, static, shape: dict, fnv: tuple, rig: tuple) -> 'tuple | None':
    """Append converted `shape` as a skinned BSSubIndexTriShape on the body's bones: FNV `fnv` (geometry, its
    root, the bone a rigid geometry is weighted to) gives rest positions and weights, `rig` is (skin fit, bone
    nodes, bone index, in_segments' `held`). (A summary, its shape_entry); None for caps no limb is cut at."""
    geom, fnv_root, rigid = fnv
    fit, nodes, index, held = rig
    pos, uv, nrm, tris = shape_arrays(shape)
    own = fnv_skin(geom, fnv_root, '' if geom.skin_instance else rigid)
    near = originals((pos, uv, nrm), (own[0], own[3], own[1]))
    rest, rest_nrm, bind = own_bind(geom, fit.frames) if geom.skin_instance else \
        (*attached(own[0], own[1], fit.frames[fo4_name(rigid)]), fit.bind)
    skin = skin_arrays([own[2][i] for i in near], index)
    tris, trailer = in_segments(np.asarray(tris), skin, (geom, near), held)
    if not len(tris):
        return None
    made = skinned_shape((rest[near], rest_nrm[near], uv), tris, skin, [])
    at = len(nif.blocks)
    nif.blocks.append(None)
    shader, alpha = copy_material(nif, static.nif, shape)
    nif.blocks[shader][1]['flags1'] |= SHADER_SKINNED
    skin = bone_skin(nif, [(nodes[b], *bind[fit.names[b]]) for b in made.used], made.points, made.local, made.weights)
    fields = dict(shape, **made.fields, name=nif.string(static.nif.strings[shape['name']]), shader=shader,
                  alpha_property=alpha, skin=skin)
    nif.blocks[at] = ('BSSubIndexTriShape', pack_tri_shape(fields) + trailer)
    nif.blocks[0][1]['children'].append(at)
    return ({'vertices': len(made.points), 'triangles': len(tris), 'bones': len(made.used)},
            shape_entry(nif, at, shader, alpha))


def dismembered(geom) -> list:
    """[(partition, its triangles as vertex indices)] of `geom`'s dismemberment partitions; [] without any."""
    skin = geom.skin_instance
    if not isinstance(skin, NifFormat.BSDismemberSkinInstance):
        return []
    blocks = (skin.skin_partition or skin.data.skin_partition).skin_partition_blocks
    return [(info.body_part, np.asarray(block.vertex_map)[np.array(list(block.get_triangles()), int).reshape(-1, 3)])
            for info, block in zip(skin.partitions, blocks) if block.num_triangles]


def sections(fnv_parts: list) -> set:
    """The FNV body part types body files `fnv_parts` have their own section for."""
    return {info.body_part for part in fnv_parts for geom in fnv_nif(part).tree()
            if isinstance(geom, NifFormat.NiTriBasedGeom) for info in getattr(geom.skin_instance, 'partitions', ())
            if info.body_part < LIMB_CAP}


def partitions_of(geom, corners: np.ndarray) -> np.ndarray:
    """The dismemberment partition of each triangle `corners` (FNV vertex indices), by its corners' places; -1 for one
    no partition holds."""
    places = np.round([(v.x, v.y, v.z) for v in geom.data.vertices], WELD_DECIMALS)
    weld = np.unique(places, axis=0, return_inverse=True)[1].reshape(-1)
    found = {tuple(sorted(tri)): kind for kind, tris in dismembered(geom) for tri in weld[tris].tolist()}
    return np.array([found.get(tuple(sorted(tri)), -1) for tri in weld[corners].tolist()], int)


def in_segments(tris: np.ndarray, skin: tuple, fnv: tuple, held: tuple) -> tuple:
    """(`tris` grouped by body mesh segment, their trailer): `skin` is its (weights, bone indices), `fnv` its (FNV
    geometry, FNV vertex per vertex), `held` (limbs.Segments or None, the body's sections). A triangle in a gory limb's
    section goes to that limb's segment, any other by weight (by_weight) but never to a limb with a section; caps go
    to their limb's sub-segments, those of no gory limb left out.
    See: docs/fork/fo4_own_rig.md#gore
    """
    (geom, near), (where, cut) = fnv, held
    if where is None:
        return tris, segments([0, len(tris)])
    kinds = partitions_of(geom, near[tris]) if dismembered(geom) else None
    if kinds is None:
        chosen = by_weight(tris, skin, where.of_bones)
    elif is_cap(geom):
        return in_caps(tris, kinds, where)
    else:
        chosen = by_weight(tris, skin, where.kept(cut))
        for kind, (segment, _, _) in where.cut.items():
            chosen[kinds == kind] = segment
    return tris[np.argsort(chosen, kind='stable')], segments(np.bincount(chosen, minlength=where.count).tolist())


def in_caps(tris: np.ndarray, kinds: np.ndarray, where) -> tuple:
    """(cap triangles `tris` in limbs.Segments `where`'s order, their trailer), by their partitions `kinds`."""
    groups, order = [[] for _ in range(where.count)], []
    for part, (segment, limb, body) in sorted(where.cut.items(), key=lambda c: c[1][0]):
        for base, bone in ((LIMB_CAP, limb), (BODY_CAP, body)):
            mine = tris[kinds == base + part]
            if len(mine):
                groups[segment].append((CAP_USERS[base], bone, len(mine)))
                order.append(mine)
    return np.concatenate(order) if order else tris[:0], cap_segments(groups)


def by_weight(tris: np.ndarray, skin: tuple, of_bones) -> np.ndarray:
    """The body mesh segment of each of `tris`: the one its corners' weights (`skin`) favor, by bone index
    (`of_bones`).
    See: docs/fork/fo4_own_rig.md#segments
    """
    weights, bones = skin
    per_vertex, count = np.asarray(of_bones)[bones], max(of_bones) + 1
    totals = np.zeros((len(tris), count))
    rows = np.arange(len(tris))[:, None]
    for corner in tris.T:
        np.add.at(totals, (rows, per_vertex[corner]), weights[corner])
    return totals.argmax(1)


def own_bind(geom, frames: dict) -> tuple:
    """(positions, unit normals, {bone: (rotation, translation) into its space}) of skinned FNV `geom` by its own
    skin's binds, set where its heaviest bone holds it at skeleton `frames`: the file's bones may be posed otherwise.
    See: docs/fork/fo4_own_rig.md#own-binds
    """
    binds, share = {}, {}
    for bone, held in zip(geom.skin_instance.bones, geom.skin_instance.data.bone_list):
        name = fo4_name(bone.name.decode('cp1252'))
        binds.setdefault(name, np.array(held.get_transform().as_list()))
        share[name] = share.get(name, 0.0) + sum(w.weight for w in held.vertex_weights)
    lead = max((n for n in share if n in frames), key=share.get)
    rest = np.eye(4)
    rest[:3, :3], rest[3, :3] = frames[lead][0].T, frames[lead][1]
    place = binds[lead] @ rest
    points = np.array([(p.x, p.y, p.z, 1.0) for p in geom.data.vertices]) @ place
    normals = (np.array([(n.x, n.y, n.z) for n in geom.data.normals]) if geom.data.has_normals
               else np.zeros((len(points), 3))) @ place[:3, :3]
    into = {name: np.linalg.inv(place) @ bind for name, bind in binds.items()}
    return (points[:, :3], normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9),
            {name: (m[:3, :3].T, m[3, :3]) for name, m in into.items()})


def attached(pos: np.ndarray, nrm: np.ndarray, frame: tuple) -> tuple:
    """Part-root `pos`, `nrm` in skeleton space, the root at bone `frame`."""
    rotation, translation = frame
    moved = nrm @ rotation.T
    return pos @ rotation.T + translation, moved / np.maximum(np.linalg.norm(moved, axis=1, keepdims=True), 1e-9)
