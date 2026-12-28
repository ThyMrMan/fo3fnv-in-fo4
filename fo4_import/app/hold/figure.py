"""FO4's body posed by a third-person clip, holding a gun: the skeleton's frames, the left-hand IK as an estimate, the
skinned body and the gun as preview Parts, the gun's own bones from its WPNAssemblyPose as the game's graph blends them.

Frames are row vectors (4x4), as vanilla_worlds gives them.

See: docs/fork/fo4_gun_hold_viewer.md#limits
"""

import functools
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from asset_convert.havok.clip_retarget import Skeleton, compose, two_bone
from fo4_import.app.files import Files, mesh_path
from fo4_import.app.hold.first import boundary
from fo4_import.app.hold.ik import GRAPH, Graph
from fo4_import.app.preview.assembly import assemble
from fo4_import.app.preview.scene import SHAPES, face_normals, parts_of
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok import packfile
from fo4_import.havok.gun_clips import IK_LEFT, LEFT_ARM, THIRD_SKELETON, VIEWS, WEAPON, fo4_skeleton, vanilla_worlds
from fo4_import.havok.gun_view import homogeneous, with_helpers
from fo4_import.nif import file as nif_file
from fo4_import.nif.weapon import BLOOD_MATERIAL
from fo4_import.nif.blocks import Reader, read_tri_shape
from fo4_import.nif.outfit import bone_data, caps_wound, shape_bones

ASSETS = 'meshes\\actors\\character\\characterassets\\'
#: The human character (HumanRace's) and its property of the fist graph's bones.
HUMAN, FIST_PROPERTY = 'meshes\\actors\\character\\characters\\raidercharacter.hkx', 'PowerFistCharacterProperty'
#: A body's meshes: torso, hands, head.
BODIES = {'Male': ('malebody.nif', 'malehands.nif', 'basemalehead.nif'),
          'Female': ('femalebody.nif', 'femalehands.nif', 'basefemalehead.nif')}
#: A first-person body's meshes: arms, hands.
ARMS = {'Male': ('1stpersonmalebody.nif', '1stpersonmalehands.nif'),
        'Female': ('1stpersonfemalebody.nif', '1stpersonfemalehands.nif')}


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------

def under(dst: Skeleton, root: int) -> set:
    """The indices of `dst`'s bone `root` and every bone under it."""
    out = {root}
    for i, p in enumerate(dst.parents):
        if p in out:
            out.add(i)
    return out


def from_assembly(bone: str) -> bool:
    """Whether the graph takes `bone` from WPNAssemblyPose, not the clip."""
    return bone.startswith(WEAPON) or bone[1:].startswith('Arm_Finger')


def assembled(anim, pose, names: list, taken=from_assembly):
    """Clip `anim` with the bones `taken`(name) picks held at clip `pose`'s first frame.
    See: docs/fork/fo4_gun_animation.md#assembly
    """
    count = max((len(t.rotations) for t in anim.tracks if t.rotations), default=1)
    tracks = list(anim.tracks)
    for i, bone in enumerate(names[:len(tracks)]):
        if taken(bone) and i < len(pose.tracks) and pose.tracks[i].rotations:
            t = pose.tracks[i]
            tracks[i] = SimpleNamespace(rotations=t.rotations[:1] * count, translations=t.translations[:1] * count)
    return SimpleNamespace(tracks=tracks, duration=anim.duration)


def with_left_ik(world: list, dst: Skeleton) -> list:
    """`world` (a frame per bone of `dst`) with the left arm bent so the hand takes WeaponIKTargetL's frame."""
    chain = [dst.index[b] for b in LEFT_ARM]
    target = world[dst.index[IK_LEFT]]
    posed = np.asarray(world)[:, None]
    elbow = posed[chain[1]][:, 3, :3] - posed[chain[0]][:, 3, :3]
    turns = [turn[0] for turn in two_bone(posed, chain, target[None, 3, :3], elbow)]
    arm, fore, hand = (under(dst, i) for i in chain)
    out = list(world)
    for i, p in enumerate(dst.parents):
        if i not in arm:
            continue
        posed = world[i] @ np.linalg.inv(world[p]) @ out[p]
        if i == chain[2]:
            posed = compose(posed[3, :3], target[:3, :3])
        elif i not in hand:
            posed = compose(posed[3, :3], world[i][:3, :3] @ turns[1 if i in fore else 0])
        out[i] = posed
    return out


class Rig:
    """FO4's human third-person skeleton, the skeleton NIF its skins also need bones of, and where the weapon graph
    plays each clip (Graph.places); its first-person rig is `first`."""

    def __init__(self, files):
        """Read both through `files` (Trials)."""
        self.bodies = BODIES
        self.files, self.skeleton = files, fo4_skeleton(files.read(THIRD_SKELETON))[0]
        self.nif, self.places = files.read(ASSETS + 'skeleton.nif'), Graph(files.read(GRAPH)).places()

    @functools.cached_property
    def first(self) -> 'FirstRig':
        """The first-person rig."""
        return FirstRig(self.files)

    @functools.cached_property
    def fist_bones(self) -> set:
        """The bones FO4's fist graph takes from its blend clip (FIST_PROPERTY of the human character).
        See: docs/fork/fo4_gun_hold_viewer.md#fist-graph
        """
        objects = {o['#']: o for o in packfile.read(self.files.read(HUMAN)).objects}
        data = next(o['fields'] for o in objects.values() if o['class'] == 'hkbCharacterData')
        at = objects[data['stringData']]['fields']['characterPropertyNames'].index(FIST_PROPERTY)
        values = objects[data['characterPropertyValues']]['fields']
        weights = objects[values['variantVariableValues'][values['wordVariableValues'][at]['value']]]['fields']
        return {self.skeleton.names[i] for i, w in enumerate(weights['boneWeights']) if w}

    def frames(self, anim, frame: int, ik: bool = False) -> list:
        """The bones' frames at `frame` of clip `anim`; `ik`: the left-hand IK run."""
        world = vanilla_worlds(anim, self.skeleton, frame)
        return with_left_ik(world, self.skeleton) if ik else world

    def named(self, world: list) -> dict:
        """{bone: frame} of `world`, the skeleton NIF's other nodes added."""
        return with_helpers({n: world[i] for i, n in enumerate(self.skeleton.names)}, self.nif)


class FirstRig(Rig):
    """FO4's first-person skeleton and its NIF; its graphs run no left-hand IK."""

    def __init__(self, files):
        """Read both through `files` (Trials)."""
        skeleton = VIEWS[0].skeleton
        self.files, self.bodies, self.places = files, ARMS, {}
        self.skeleton = fo4_skeleton(files.read(skeleton))[0]
        self.nif = files.read(skeleton[:-len('.hkx')] + '.nif')


# ---------------------------------------------------------------------------
# Meshes
# ---------------------------------------------------------------------------

class Skin:
    """A skinned shape: its preview Part, moved in place by pose()."""

    def __init__(self, part, nif, shape: dict):
        """`part` drawn from skinned BSTriShape `shape` of `nif`."""
        refs, data = shape_bones(nif, shape)
        self.part, self.names = part, [nif.strings[nif.blocks[r][1]['name']] for r in refs]
        self.binds = [compose(t, rot.T) for _, rot, t in bone_data(nif.blocks[data][1])]
        verts = shape['vertices']
        self.points = homogeneous(np.array([v['position'] for v in verts], float))
        self.bones = np.array([(list(v['bones']) + [0] * 4)[:4] for v in verts])
        self.weights = np.array([(list(v['weights']) + [0.0] * 4)[:4] for v in verts], float)

    def placed(self, named: dict) -> np.ndarray:
        """The points at bone frames `named`; a bone it lacks gives its weight to the vertex's others."""
        mats = np.array([bind @ named[n] if n in named else np.zeros((4, 4)) for bind, n in zip(self.binds, self.names)])
        known = np.array([n in named for n in self.names])
        weights = self.weights * known[self.bones]
        moved = np.einsum('nk,ni,nkij->nj', weights, self.points, mats[self.bones], optimize=True)[:, :3]
        return moved / np.maximum(weights.sum(1, keepdims=True), 1e-6)

    def pose(self, named: dict) -> None:
        """Move the part to bone frames `named` (placed)."""
        self.part.positions = self.placed(named).astype(np.float32)
        normals = face_normals(self.part.positions, self.part.triangles)
        self.part.normals = (normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)).astype(np.float32)


def skins(raw: 'bytes | None') -> list:
    """The Skins of a FO4 NIF, shapes of one name in order, without its dismemberment caps; [] for none."""
    if raw is None:
        return []
    nif = nif_file.read(raw)
    parts, out = {}, []
    for part in parts_of(nif):
        parts.setdefault(part.name, []).append(part)
    for kind, block in nif.blocks:
        if kind not in SHAPES:
            continue
        shape, tail = block, b''
        if not isinstance(block, dict):
            reader = Reader(block)
            shape = read_tri_shape(reader)
            tail = block[reader.pos:] if kind == 'BSSubIndexTriShape' else b''
        if shape.get('skin', -1) >= 0 and shape['vertices'] and parts.get(nif.strings[shape['name']]):
            part = parts[nif.strings[shape['name']]].pop(0)
            out += [] if caps_wound(tail) else [Skin(part, nif, shape)]
    return out


def joined(points: list, triangles: list) -> tuple:
    """Several meshes' (vertices, triangles) as one's."""
    if not points:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    starts = np.cumsum([0, *(len(p) for p in points[:-1])])
    tris = [t.astype(np.int64) + start for t, start in zip(triangles, starts)]
    return np.vstack(points).astype(float), np.vstack(tris)


class Held:
    """A gun's parts, moved to the Weapon bone's frame in place."""

    def __init__(self, files, models: list):
        """The parts of `models` (paths under Meshes), placed on their connect points."""
        parts, _ = assemble(files, models, held=True)
        self.parts = [p for p in parts if p.material.lower() != BLOOD_MATERIAL.lower()]
        self.rest = [(p.positions.copy(), p.normals.copy()) for p in self.parts]

    def mesh(self) -> tuple:
        """(vertices, triangles) of the whole gun in the Weapon bone's frame."""
        return joined([points for points, _ in self.rest], [part.triangles for part in self.parts])

    def pose(self, weapon: np.ndarray) -> None:
        """Move the parts to Weapon frame `weapon`."""
        for part, (points, normals) in zip(self.parts, self.rest):
            part.positions = (points @ weapon[:3, :3] + weapon[3, :3]).astype(np.float32)
            part.normals = (normals @ weapon[:3, :3]).astype(np.float32)


class Figure:
    """A posed body holding a gun: every Part to draw."""

    def __init__(self, files, rig: Rig, sex: str):
        """FO4's `sex` body through `files` on `rig`, holding nothing."""
        self.rig, self.held = rig, None
        meshes = [skins(files.read(ASSETS + name)) for name in rig.bodies[sex]]
        self.torso, self.skins = meshes[0], sum(meshes, [])

    def parts(self) -> list:
        """The Parts drawn, the body first."""
        return [s.part for s in self.skins] + (self.held.parts if self.held else [])

    def mesh(self) -> tuple:
        """(vertices, triangles) of the body's parts as posed."""
        return joined([s.part.positions for s in self.skins], [s.part.triangles for s in self.skins])

    @functools.cached_property
    def cut(self) -> np.ndarray:
        """The vertices of mesh() on the body's open edges (where first-person arms end)."""
        rest = joined([s.points[:, :3] for s in self.skins], [s.part.triangles for s in self.skins])
        return boundary(*rest)

    def pose(self, world: list) -> None:
        """Move body and gun to `world` (Rig.frames)."""
        named = self.rig.named(world)
        for skin in self.skins:
            skin.pose(named)
        if self.held:
            self.held.pose(named[WEAPON])


class Trials:
    """What a hold is drawn from: the trial folder as it is now, then built mods and Fallout 4."""

    def __init__(self, out: Path, dirs: tuple):
        """Trials under `out`; `dirs`: built mods' folders."""
        self.out, self.files = out, Files([*dirs, FALLOUT4_DIR / 'Data'])

    def read(self, path: str) -> 'bytes | None':
        """The bytes of Data path `path`, None when nothing has it."""
        mine = self.out / path.replace(chr(92), '/')
        return mine.read_bytes() if mine.is_file() else self.files.read(path)


def gun_models(trial) -> tuple:
    """(our gun's models, FO4's own gun's) of a Trial, as Held takes them."""
    theirs = list(trial.template_models)
    return [mesh_path(trial.mesh)] if trial.mesh else theirs, theirs
