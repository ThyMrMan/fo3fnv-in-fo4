"""Third person for converted FNV guns: where a gun's third-person copies go, vanilla poses on the human skeleton,
the gun's own WPNAssemblyPose (its grip, fingers, parts and left-hand target), and FNV's held aim on vanilla's legs.

See: docs/fork/fo4_gun_animation.md#third-person-clips
"""

import itertools
from dataclasses import dataclass

import numpy as np

from asset_convert.havok.clip_retarget import Skeleton, compose, mat_to_quat_wxyz, quat_wxyz_to_mat, world_positions
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from fo4_import.havok.gun_blend import carry_weight, toward

#: The human third-person skeleton, and the folder a gun's own third-person clips and copies go in.
THIRD_SKELETON = 'meshes\\actors\\character\\characterassets\\skeleton.hkx'
THIRD_FOLDER = 'Actors\\FNV\\Character\\Animations'
#: The per-gun pose the graph takes the Weapon bone, the gun's parts, the fingers and the left-hand target from.
ASSEMBLY = 'WPNAssemblyPose'
#: The other clips it takes them from (WeaponSlave_StateMachine), lower case: throws, then those only for the gun.
THROWS = ('wpngrenadethrow', 'wpnminethrow')
SLAVES = ('wpnfiresinglereadyslave', 'wpnfireautoreadyslave', 'wpnchargeup', 'wpnchargedown')
WEAPON, LEFT_HAND, IK_LEFT = 'Weapon', 'LArm_Hand', 'WeaponIKTargetL'
#: The human skeleton's last bone, which about a fifth of vanilla's third-person clips have no track for.
CAM_TARGET = 'CamTarget'
#: A folder of vanilla clips for an injured arm: FNV's two-handed hold does not stand in for them.
INJURED = '\\injured\\'
#: The vanilla third-person root its folders lie under, and the folder holding paired clips.
THIRD_ROOT, PAIRED = 'actors\\character\\animations', 'paired'
#: The human skeleton's root (root motion), its centre of mass (the upper body's parent) and the legs' parent.
ROOT, COM, PELVIS = 'Root', 'COM', 'Pelvis'
#: Samples per second of a held stride (FNV's and vanilla's rate).
STRIDE_RATE = 30.0


def mirror(ours: str, folder: str) -> str:
    """The folder under `ours` mirroring vanilla third-person `folder`."""
    parts = folder.split('\\')
    tail = parts[3:] if folder.lower().startswith(THIRD_ROOT) else parts[-2:]
    return '\\'.join((ours, *tail))


def gun_folder(edid: str, folder: str) -> str:
    """FNV gun `edid`'s own third-person folder mirroring vanilla `folder`."""
    return mirror(f'{THIRD_FOLDER}\\{edid}', folder)


def vanilla_worlds(anim, dst: Skeleton, f: int) -> list:
    """Row-vector world frames of skeleton `dst` posed by vanilla clip `anim` at frame `f` (rest where untracked)."""
    out = []
    for i, p in enumerate(dst.parents):
        track = anim.tracks[i] if i < len(anim.tracks) and anim.tracks[i].rotations else None
        if track is None:
            local = dst.local[i]
        else:
            x, y, z, w = track.rotations[f]
            local = compose(np.asarray(track.translations[f], float), quat_wxyz_to_mat((w, x, y, z)))
        out.append(local if p < 0 else local @ out[p])
    return out


def full_tracks(anim, names: list) -> bool:
    """Whether `anim` tracks every bone of `names` (CAM_TARGET optional)."""
    short = len(names) - len(anim.tracks)
    return short == 0 or (short == 1 and names[-1] == CAM_TARGET)


def _local(track, f: int) -> np.ndarray:
    """Vanilla `track`'s row-vector frame at `f`."""
    x, y, z, w = track.rotations[f]
    return compose(np.asarray(track.translations[f], float), quat_wxyz_to_mat((w, x, y, z)))


def _hold_at(track, frames: list, scale=None) -> None:
    """Vanilla `track` given local `frames` (one per frame) and a constant `scale`, in place."""
    turns = [mat_to_quat_wxyz(m[:3, :3]) for m in frames]
    track.rotations = [[x, y, z, w] for w, x, y, z in turns]
    track.translations = [list(map(float, m[3, :3])) for m in frames]
    if scale is not None:
        track.scales = [list(map(float, scale))] * len(frames)


@dataclass
class GunPose:
    """How a body holds our gun in third person: {bone: (local 4x4, scale or None)} of the Weapon bone, the gun's
    parts and the left fingers, and the left hand in the Weapon frame."""
    bones: dict
    hand: np.ndarray

    @classmethod
    def of(cls, moved, bones: list, dst: Skeleton) -> 'GunPose':
        """The pose of finished clip `moved`'s first frame, `bones` those of the gun and the left fingers."""
        tracks, out = {t.bone: t for t in moved.tracks}, {}
        for bone in bones:
            t, rest = tracks.get(bone), dst.local[dst.index[bone]]
            if t is not None:
                at = rest[3, :3] if t.translations is None else t.translations[0]
                turn = rest[:3, :3] if t.rotations is None else quat_wxyz_to_mat(t.rotations[0])
                out[bone] = compose(at, turn), None if t.scales is None else (t.scales[0],) * 3
        world = world_positions(moved, dst, 0)
        return cls(out, world[dst.index[LEFT_HAND]] @ np.linalg.inv(world[dst.index[WEAPON]]))

    def target(self, anim, dst: Skeleton) -> np.ndarray:
        """Our left-hand target: as far from our hand, in it, as vanilla's WPNAssemblyPose `anim` has its own from
        its hand."""
        world = vanilla_worlds(anim, dst, 0)
        left = _local(anim.tracks[dst.index[IK_LEFT]], 0)
        held = world[dst.index[LEFT_HAND]] @ np.linalg.inv(world[dst.index[WEAPON]])
        return left @ np.linalg.inv(held) @ self.hand

    def put_on(self, anim, target: np.ndarray, dst: Skeleton) -> None:
        """Vanilla WPNAssemblyPose or SLAVES clip `anim` holding our gun at left-hand `target`, in place."""
        count = max(len(t.rotations) for t in anim.tracks if t.rotations)
        for bone, (local, scale) in self.bones.items():
            _hold_at(anim.tracks[dst.index[bone]], [local] * count, scale)
        _hold_at(anim.tracks[dst.index[IK_LEFT]], [target] * count)

    def put_on_throw(self, anim, target: np.ndarray, dst: Skeleton) -> None:
        """Vanilla throw `anim` holding our gun, in place: the left target where vanilla's is in the right hand, on
        ours (`target`) as far as vanilla's is on its own (its first frame's)."""
        weapon, left = anim.tracks[dst.index[WEAPON]], anim.tracks[dst.index[IK_LEFT]]
        grip, held = _local(left, 0)[3, :3], self.bones[WEAPON][0]
        ours = []
        for f in range(len(left.rotations)):
            was = _local(left, f)
            w = carry_weight(float(np.linalg.norm(was[3, :3] - grip)))
            ours.append(toward(was @ _local(weapon, min(f, len(weapon.rotations) - 1)) @ np.linalg.inv(held), target, w))
        for bone, (local, scale) in self.bones.items():
            if not bone.startswith('LArm'):
                track = anim.tracks[dst.index[bone]]
                _hold_at(track, [local] * max(1, len(track.rotations)), scale)
        _hold_at(left, ours)


def moves(prefix: str = '') -> tuple:
    """The vanilla third-person clips, lower case, a body holds its gun ready through: walks and runs in eight
    directions (`prefix` 'sneak': those sneaking)."""
    ahead = [a + b for a, b in itertools.product(('forward', 'backward'), ('', 'left', 'right'))] + ['left', 'right']
    walks = [f'wpnwalk{d}ready' for d in ahead]
    runs = [f'wpnrun{d}ready' for d in ahead + ['backpedal', 'backpedalleft', 'backpedalright']]
    return tuple(prefix + m + turn for m in walks + runs for turn in ('', '_back', '_forward'))


#: The other clips a standing body holds its gun ready through; the sneaking ones.
STEPS = tuple(f'wpnstep{d}ready{v}' for v in ('', '_var1') for d in (
    'forward', 'forwardleft', 'forwardright', 'backward', 'backwardleft', 'backwardright', 'left', 'right')) + tuple(
    f'wpndodge{d}{v}' for v in ('', '_var1') for d in ('left', 'right', 'avoidleft', 'avoidright')) + tuple(
    f'turninplace{d}{n}_loop' for d in ('left', 'right') for n in (60, 180)) + (
    'wpnjumpinplace', 'wpnjumpinplacefall', 'wpnjumpinplaceland', 'wpnjumprun', 'wpnjumprunfall', 'wpnjumprunland')
SNEAKS = ('sneakwpnidleready',)
#: The clips a body holds its gun relaxed through: FNV's heavy guns have handles FO4's relaxed left arm can't reach.
RELAXED = tuple(m.replace('ready', 'relaxed') for m in moves()) + tuple(
    f'relaxedturninplace{d}{n}_loop' for d in ('left', 'right') for n in (60, 180)) + (
    'posea_idle1', 'posea_idleflavor2', 'wpnidleready_to_relaxed', 'wpnidlerelaxed_to_ready')


def stride(clip, length: float) -> DecodedClip:
    """FNV `clip`'s first pose held for `length` seconds at STRIDE_RATE: a moving clip's upper body, walk_legs
    giving it vanilla's legs frame by frame."""
    count = max(int(round(length * STRIDE_RATE)) + 1, 2)
    tracks = [BoneTrack(bone=t.bone, **{k: None if getattr(t, k) is None else np.repeat(getattr(t, k)[:1], count, 0)
                                        for k in ('translations', 'rotations', 'scales')}) for t in clip.tracks]
    return DecodedClip(name=clip.name, duration=length, cycle_type=clip.cycle_type, frequency=clip.frequency,
                       times=np.linspace(0.0, length, count), tracks=tracks, text_keys=[])


def leg_bones(dst: Skeleton) -> list:
    """The indices of `dst`'s Pelvis and every bone under it."""
    out = [dst.index[PELVIS]]
    for i, p in enumerate(dst.parents):
        if p in out:
            out.append(i)
    return out


def walk_legs(moved, anim, dst: Skeleton) -> None:
    """Retargeted moving clip `moved` (on human skeleton `dst`) given vanilla clip `anim`'s Root, COM position,
    Pelvis and legs per frame, in place: the legs where vanilla's are in the world, the root motion vanilla's, the
    upper body (COM's turn and above) FNV's.
    See: docs/fork/fo4_gun_animation.md#third-person-clips
    """
    root, com, legs = dst.index[ROOT], dst.index[COM], leg_bones(dst)
    frames = max(len(t.rotations) for t in anim.tracks if t.rotations)
    tracks = {t.bone: t for t in moved.tracks}
    out = {dst.names[i]: [] for i in (root, com, *legs)}
    for f, t in enumerate(moved.times):
        k = min(frames - 1, int(round(float(t) / float(anim.duration) * (frames - 1)))) if anim.duration else 0
        world = vanilla_worlds(anim, dst, k)
        turn = quat_wxyz_to_mat(tracks[COM].rotations[f]) if COM in tracks else world[com][:3, :3]
        ours = compose((world[com] @ np.linalg.inv(world[root]))[3, :3], turn) @ world[root]
        out[ROOT].append(world[root])
        out[COM].append(ours @ np.linalg.inv(world[root]))
        out[PELVIS].append(world[legs[0]] @ np.linalg.inv(ours))
        for i in legs[1:]:
            out[dst.names[i]].append(world[i] @ np.linalg.inv(world[dst.parents[i]]))
    kept = [t for t in moved.tracks if t.bone not in out]
    moved.tracks = kept + [BoneTrack(bone=b, rotations=np.array([mat_to_quat_wxyz(m[:3, :3]) for m in mats]),
                                     translations=np.array([m[3, :3] for m in mats])) for b, mats in out.items()]
