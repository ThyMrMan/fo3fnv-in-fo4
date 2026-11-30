"""FNV gun clips under a vanilla Fallout 4 gun's clip names, so that gun's behaviour graph plays FNV's motion.

FO4 picks a gun's animations by keyword: each subgraph entry of a race
(Fallout4.esm's HumanRaceSubGraphData) names target keywords, a behaviour
graph (`WeaponBehavior.hkx`; first person `GunBehavior.hkx`) and clip
folders searched in order. A converted FNV gun keeps a vanilla gun's graph
unchanged: its record takes a keyword of its own in place of the template's
`Anims` keyword, and an additive race (SADD on HumanRaceSubGraphData, as
DLC01 adds its lightning gun) copies the template's keyword-only entry of
each view with the gun's own folder searched first. That folder holds FNV's
clips under the vanilla names they replace; a state FNV has no clip for
(sprint, power armor, bash, pitch) still finds the vanilla clip further down.

- Clips (PLAN): FNV's class clips (aim, iron-sight aim, the attack and
  reload letter DNAM names, equip, unequip) per view, retargeted onto FO4's
  human or first-person skeleton (human_clip's bone map and matching pose)
  with two-bone arm IK putting each hand where FNV's is; in first person
  everything is placed relative to the camera bone (FNV's Camera1st drives
  FO4's Camera). A bolt-action attack is cut where the bolt starts to move:
  the shot plays as WPNFireSingle*, the rest as WPNBoltCharge*.
- The gun: FNV's mesh turned to FO4's axes at FNV's size, its trigger on
  the receiver's (nif.gun.placement), so FO4's hand grips it as it
  grips the template. Each clip keeps the Weapon bone at the template's
  grip in the hand (HELD_FROM) and bends the right arm so the gun lands where
  FNV's is (hold): FNV's aim with FO4's hand on the grip; with the gun placed
  in the world instead, FO4's hand (only moved to FNV's wrist) closed beside
  the grip (played). The idle and shot variants and the moving clips take
  FNV's too, so no vanilla hold blends in. The parts FNV's clips move
  (`##VRClip`, `##VRBolt`, `##VRTrigger`) move the receiver's bones
  (nif.gun.PART_BONES), and WeaponIKTargetL holds FNV's left hand, which is
  where third person's IK puts it.
- Off screen: when FNV's aim leaves all of the gun outside FO4's view (the
  minigun pose FNV's flamer borrows), each clip instead starts where the
  template's matching vanilla clip holds its gun (off_screen, anchor_for).
- Left hand: a pistol's takes vanilla's grip and finger curl; any other
  keeps FNV's, moved onto our mesh where FNV's misses it (left_reach);
  reloads keep FNV's hand. A class without iron-sight clips aims with its
  aim clip (fnv_stem), as FNV does.
- Fall-through: each other whole-pose clip of the template's (sprint, landing, bash, throws) is copied with
  its left hand carried from vanilla's grip onto ours (carried_left), first person having no hand IK.
- Third person (gun_third) writes FNV's characters\\_male clips the same way, held at the grip of the template's
  WPNAssemblyPose: the graph takes the Weapon bone, parts, fingers and left-hand target from that pose, so each
  gun has its own (GunPose). A clip holding the gun ready (walks, steps, sneaks) is a stride, FNV's aim on
  vanilla's legs, one per vanilla clip it stands in for. Each human third-person entry searches the gun's folder
  first and, before each vanilla folder, the gun's mirror of it (gun_folder) holding its strides and poses.
- Events: each clip takes the annotations of the vanilla clip it replaces
  (weaponFire, reloadComplete...) but its sounds, each timed from FNV's
  matching text key (KEYED), the rest scaled to the clip's length; FNV's
  own `Sound:` keys play its SOUNs (heard). Sighted clips put the gun's eye
  point on the camera's axis (centered; a mesh naming none gets its top),
  and a `##` part no PART_BONES word maps rides a spare receiver bone,
  hidden where FNV's clip hides it (shown).
- AnimTextData: the game reads an entry's resolved clip paths from
  `AnimTextData\\AnimationFileData\\<id>.txt`, id = CRC-32 of the folder list
  joined by `|` (high half) and of the behaviour graph's path (low half), lower case,
  zero start, no final inversion. Each of the template's files for its
  folder list is copied under the new list's id, the replaced clips pointed
  at the gun's folder.

See: docs/fork/fo4_spikes.md#spike-4-gun-clips
"""

import collections
import hashlib
import json
import math
import pickle
import struct
import zlib
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from asset_convert.havok.clip_retarget import (Skeleton, compose, mat_to_quat_wxyz, quat_wxyz_to_mat, retarget_clip,
                                               two_bone, world_positions)
from asset_convert.havok.gun_vocabulary_falloutnv import (ANIM_TYPE_CLASS, ATTACK_ACTIONS, ATTACK_ANIMS,
                                                       FIRST_PERSON_ARMS, FNV_AUTOMATIC, RELOAD_LETTERS)
from asset_convert.havok.hkx_anim import clip_to_animation_data, held_to, loop_clip, slice_clip
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from fo4_import.havok.kf_cache import decoded_clip
from fo4_import.nif import fnv_file
from external.pynifly_hkx.anim_fo4 import (fo4_animation_header, parse_fo4_animation, parse_fo4_skeleton,
                                           write_fo4_animation)
from fo4_import.base.ba2 import Archives
from fo4_import.base.ba2_pack import staging_root
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok.gun_blend import carry_weight, slerp, toward
from fo4_import.havok.gun_layers import SCOPE_WOBBLE, SWAY_CLIP, neutral_clip, sway_clip
from fo4_import.havok.gun_third import (ASSEMBLY, IK_LEFT, INJURED, LEFT_HAND, PAIRED, SLAVES, SNEAKS, STEPS,
                                        THIRD_FOLDER, THIRD_SKELETON, THROWS, WEAPON, GunPose, full_tracks, gun_folder,
                                        moves, stride, vanilla_worlds, walk_legs)
from fo4_import.havok.human_clip import BONES, COM, matching_pose
from fo4_import.nif.convert_static import NifFormat
from fo4_import.nif.gun import SIGHTING, part_bone, spare_bones
from fo4_import.pipeline.elric_cache import write_new, write_stored
from fo4_import.pipeline.work_cache import lookup_versioned, store_bytes, store_versioned, stored_bytes
from tes5_import.base.tes5_reader import first_sub, subrecords, walk

ANIMATIONS = 'Fallout4 - Animations.ba2'
ANIM_TEXT = 'meshes\\animtextdata\\animationfiledata\\'
#: Fallout4.esm's human subgraph race, which the gun entries are added to (SADD).
HUMAN_SUBGRAPHS = 0x166729
HAND = 'RArm_Hand'
FNV_WEAPON = 'Weapon'
#: SRAF role of a weapon subgraph entry; the actor keyword of the player's entries.
ROLE_WEAPON, PLAYER = 1, 'AnimArchetypePlayer'
#: How far (game units) a part moves from its first frame before it counts as moving.
MOVED = 0.05
#: How far (radians) a part turns from its first frame before it counts as moving (a lever).
TURNED = 0.01
#: Seconds within which a text key and a frame are one moment (keys and frames round differently).
SAME_TIME = 1e-4
#: Vanilla annotation (lower case) -> the FNV text key (lower-case prefix) it is timed from.
KEYED = {'weaponfire': 'hit', 'ejectshellcasing': 'eject'}
SOUND_EVENT, FNV_SOUND, PLAY = 'soundplay.', 'sound:', 'SoundPlay.'
#: The DLC06 additive race's subrecords before SADD, each filled from HumanRaceSubGraphData's same-named one.
HEAD = ('EDID', 'DESC', 'BOD2', 'PRPS', 'DATA', 'MNAM', 'FNAM', *['MTNM'] * 5, 'VTCK', 'PNAM', 'UNAM', 'NAM1',
        'MNAM', 'INDX', 'FNAM', 'INDX', 'GNAM', 'NAM3', 'MNAM', 'FNAM', *['NAME'] * 32, 'RBPC', 'VNAM')
ENTRY = (b'SAKD', b'SGNM', b'SAPT', b'STKD')
#: The work cache site of a gun's converted clips (new name with its version), and the FNV WEAP fields it reads.
CLIP_SITE = 'versioned_gun_clips'
REC_FIELDS = ('EditorID', 'DNAM.FalloutAnimType', 'DNAM.AttackAnim', 'DNAM.ReloadAnim', 'DNAM.Flags1')
#: The work cache site of each file a gun's clips write, kept once by its SHA-1 (keep).
CLIP_FILES = 'gun_clip_files'
#: The file under a data folder's archive staging keeping its clip files' stamps (write_stored) between builds.
STAMPS = 'gun_clip_stamps.json'
#: The gun clips' hand-bumped version: raise it whenever _convert makes other files or values for the same key.
GUN_CLIPS_VERSION = 8


@dataclass(frozen=True)
class View:
    """One perspective: FNV's clip folder, FO4's skeleton, the gun folders' root, SRAF perspective, and the
    camera bones placed together (FNV, FO4; None in third person)."""
    fnv: str
    skeleton: str
    folder: str
    perspective: int
    camera: 'tuple | None'


#: The views converted: first person, then third (FNV's _male clips on the human skeleton, no camera placement).
VIEWS = (View('characters\\_1stperson', 'meshes\\actors\\character\\_1stperson\\characterassets\\skeleton.hkx',
              'Actors\\FNV\\Character\\_1stPerson\\Animations', 1, ('Camera1st', 'Camera')),
         View('characters\\_male', THIRD_SKELETON, THIRD_FOLDER, 0, None))
#: First-person moving clips: the aim pose held for the vanilla clip's length (piece 'still'), as vanilla's hold.
MOVES = ('WalkForward', 'RunForward', 'RunLeft', 'RunRight')
#: (FO4 clip, FNV clip, piece) per view, with every variant the graph picks among (idles A-D, shots A-B).
PLAN = {1: (('WPNIdleReady', '{cls}aim', None), *((f'WPNIdleReady{v}', '{cls}aim', None) for v in 'ABCD'),
          ('WPNIdleSighted', '{cls}aimis', None), ('WPNFireSingleReady', '{cls}{attack}', 'shot'),
          *((f'WPNFireSingleReady{v}', '{cls}{attack}', 'shot') for v in 'AB'),
          ('WPNBoltChargeReady', '{cls}{attack}', 'bolt'), ('WPNFireSingleSighted', '{cls}{attack}is', 'shot'),
          ('WPNReload', '{cls}reload{letter}', None), ('WPNEquip', '{cls}equip', None),
          ('WPNUnequip', '{cls}unequip', None), ('WPNBoltChargeSighted', '{cls}{attack}is', 'bolt'),
          *((f'WPN{move}Ready', '{cls}aim', 'still') for move in MOVES), ('WPNWalkForwardSighted', '{cls}aimis', 'still'),
          *((f'WPNFireAuto{c}', '{cls}attackloop' + s, 'loop') for c, s in (('ReadyForward', ''), ('ReadyBack', ''),
                                                                                ('Sighted', 'is'))))}
#: Third person's clips holding the gun ready or sighted on the move: FNV's aim on vanilla's legs (piece 'stride').
STRIDES = tuple((clip.lower(), stem, 'stride') for clip, stem, piece in PLAN[1] if piece == 'still')
READY = tuple((name, '{cls}aim', 'stride') for name in (*moves(), *STEPS) if name not in {s[0] for s in STRIDES}) + \
    tuple((name, 'sneak{cls}aim', 'stride') for name in (*moves('sneak'), *SNEAKS))
PLAN[0] = (*(p for p in PLAN[1] if p[2] != 'still'), *STRIDES, *READY,
           ('sneakWPNFireSingleReady', 'sneak{cls}{attack}', 'shot'), ('sneakWPNFireAutoReady', 'sneak{cls}attackloop', 'loop'),
           ('WPNFireSingleReadySlave', '{cls}{attack}', 'shot'), ('WPNFireAutoReadySlave', '{cls}attackloop', 'loop'))
#: The third-person clips standing on vanilla's legs whatever their piece.
ON_LEGS = 'sneak'
#: Clips keeping FNV's left hand (it works the magazine); elsewhere a one-handed gun's holds vanilla's grip.
OWN_LEFT = ('WPNReload',)
#: The FNV class held in one hand: only its left hand takes vanilla's grip (FNV holds the others two-handed).
ONE_HANDED = '1hp'
#: Clips FNV's left hand reaches vanilla's grip over (1: by the end, -1: leaving it from the start); FNV is one-handed.
REACH = {'WPNEquip': 1, 'WPNUnequip': -1}
LEFT_ARM = ('LArm_UpperArm', 'LArm_ForeArm1', LEFT_HAND)
#: The left hand's finger bones' name prefix (thumb included): they take vanilla's curl round the grip.
LEFT_FINGER = 'LArm_Finger'
#: The left middle finger's base in each skeleton: where a left grip's distance to the gun is measured.
GRIP_FINGER, FNV_GRIP_FINGER = 'LArm_Finger21', 'Bip01 L Finger21'
RIGHT_FINGER, FNV_RIGHT_FINGER = 'RArm_Finger21', 'Bip01 R Finger21'
#: FO4's first-person field of view (Fallout4.ini fDefault1stPersonFOV, horizontal) and the screen's height over width.
FO4_VIEW_FOV, VIEW_ASPECT = 80.0, 9 / 16
#: Havok's blend hint ADDITIVE (a clip of bone deltas) and what a converted gun writes in such a layer's place.
ADDITIVE, NEUTRAL = 2, '(neutral additive)'
#: FNV WEAP DNAM.Flags1's Don't Use 1st Person IS Anims: it aims with its unsighted clips (a scope's view).
FNV_NO_SIGHTS = 0x40
#: The clip whose first frame gives a view's hold: first person's left hand, third person's GunPose.
HELD_POSE = 'WPNIdleReady'
#: Two handles are held the same way when their long directions lie within 45 degrees (cosine).
SAME_WAY = math.cos(math.radians(45))
#: The suffix of FNV's iron-sight clips (2haaimis, 2haattack3is).
SIGHTED = 'is'
#: The vanilla clips per view (lower case, first that reads) whose Weapon bone gives the hand's grip on the gun.
HELD_FROM = {1: ('wpnfiresingleready', 'wpnreload', 'wpnequip'), 0: (ASSEMBLY.lower(), 'wpnreload')}
#: The right arm (upper arm, forearm, hand) the grip bends.
RIGHT_ARM = ('RArm_UpperArm', 'RArm_ForeArm1', HAND)
#: The clip a bolt-action cut is made for in each perspective (the template must have it).
BOLT_CLIP = 'WPNBoltChargeReady'
#: Havok's blend hint NORMAL (a whole pose); what a vanilla clip with its left hand carried onto our gun is noted as.
NORMAL, CARRIED = 0, '(vanilla, left hand carried)'
#: Units a carried hand may end from its target: beyond it the arm could not reach, and the clip stays vanilla.
REACHED = 1.0
#: The share of the left arm's length a third-person gun is brought within reach at (Gun.in_reach).
REACH_SHARE = 0.97
#: Our left hand is vanilla's (no clip carried) within this many units and degrees of it, in the Weapon frame.
SAME_HOLD, SAME_TURN = 0.5, 5.0


def crc(text: str) -> int:
    """AnimTextData's CRC-32: lower case, zero start, no final inversion."""
    return zlib.crc32(text.lower().encode('cp1252'), 0xFFFFFFFF) ^ 0xFFFFFFFF


def file_id(folders, graph: str) -> int:
    """The AnimTextData id of a subgraph entry's folders and behaviour graph."""
    return crc('|'.join(folders)) << 32 | crc(graph)


def with_folder(folders: list, ours: str) -> list:
    """`folders` with `ours` before the first folder that is not a paired one."""
    at = next((i for i, f in enumerate(folders) if not f.lower().endswith('\\paired')), len(folders))
    return folders[:at] + [ours] + folders[at:]


def annotations(vanilla: list, vanilla_length: float, keys: list, length: float) -> list:
    """[(time, text)]: each vanilla annotation (time, text) but its sounds, timed from its FNV text key (KEYED), else
    scaled from the vanilla clip's length to `length`; and each FNV `Sound:` key playing its own SOUN (heard).
    See: docs/fork/fo4_spikes.md#gun-sounds
    """
    out = [(round(min(float(t), length), 4), PLAY + heard(k)) for t, k in keys if heard(k)]
    for t, text in sorted(vanilla):
        if text.lower().startswith(SOUND_EVENT):
            continue
        prefix = KEYED.get(text.lower())
        at = next((float(kt) for kt, k in keys if prefix and k.lower().startswith(prefix)), None)
        if at is None:
            at = t * length / vanilla_length if vanilla_length else 0.0
        out.append((round(min(at, length), 4), text))
    return sorted(out)


def heard(key: str) -> 'str | None':
    """The SNDR EditorID of FNV text key `key`'s SOUN (`Sound: <EditorID>`), else None."""
    kind, _, name = key.partition(':')
    return f'FNV_{name.strip()}' if kind.strip().lower() + ':' == FNV_SOUND and name.strip() else None


def subgraph_entries(subs: list) -> list:
    """A race's subgraph entries: [{'actor': [FormID], 'graph', 'paths', 'target': [FormID], 'flags': SRAF}]."""
    out, cur = [], None
    for sig, body in subs:
        if sig in ENTRY and (cur is None or 'flags' in cur):
            cur = {'actor': [], 'paths': [], 'target': []}
            out.append(cur)
        if cur is not None:
            _entry_field(cur, sig, body)
    return out


def _entry_field(entry: dict, sig: bytes, body: bytes) -> None:
    """Put one subgraph subrecord into its entry."""
    if sig in (b'SAKD', b'STKD'):
        entry['actor' if sig == b'SAKD' else 'target'].append(struct.unpack('<I', body)[0])
    elif sig == b'SGNM':
        entry['graph'] = body.rstrip(b'\0').decode('cp1252')
    elif sig == b'SAPT':
        entry['paths'].append(body.rstrip(b'\0').decode('cp1252'))
    elif sig == b'SRAF':
        entry['flags'] = body


def entry_subrecords(entry: dict) -> list:
    """An entry's subrecords."""
    zstr = lambda s: s.encode('cp1252') + b'\0'
    return ([(b'SAKD', struct.pack('<I', k)) for k in entry['actor']] + [(b'SGNM', zstr(entry['graph']))]
            + [(b'SAPT', zstr(p)) for p in entry['paths']] + [(b'STKD', struct.pack('<I', k)) for k in entry['target']]
            + [(b'SRAF', entry['flags'])])


def aimed(entry: dict, trades: dict) -> dict:
    """`entry` with every target keyword in `trades` traded for the gun's own.
    See: docs/fork/fo4_gun_animation.md#view-keywords
    """
    return dict(entry, target=[trades.get(k, k) for k in entry['target']])


def perspective(entry: dict) -> int:
    """An entry's view (SRAF's second half: 0 third person, 1 first)."""
    return struct.unpack_from('<H', entry['flags'], 2)[0]


def bolt_start(clip, part: 'str | None') -> 'float | None':
    """When FNV's bolt part (track `part`) first leaves its first frame's place or turn (a lever only turns), not
    before the shot (the `Hit` key); None without it or if it stays.
    See: docs/fork/fo4_spikes.md#lever-cut
    """
    track = next((t for t in clip.tracks if t.bone == part), None)
    if track is None:
        return None
    shot = next((float(t) for t, k in clip.text_keys if k.lower().startswith(KEYED['weaponfire'])), 0.0)
    off = np.zeros(len(clip.times), bool)
    if track.translations is not None:
        off |= np.linalg.norm(track.translations - track.translations[0], axis=1) > MOVED
    if track.rotations is not None:
        off |= 2 * np.arccos(np.clip(np.abs(track.rotations @ track.rotations[0]), 0.0, 1.0)) > TURNED
    moved = np.flatnonzero(off & (clip.times > shot + SAME_TIME))
    return float(clip.times[moved[0] - 1]) if len(moved) and moved[0] > 0 else None


def _matrix(rotation_wxyz, translation) -> np.ndarray:
    """A row-vector 4x4 of a (w, x, y, z) rotation and a translation."""
    return compose(translation, quat_wxyz_to_mat(rotation_wxyz))


def _track(name: str, mats: list, scales: 'np.ndarray | None' = None) -> BoneTrack:
    """A BoneTrack of per-frame row-vector local matrices, its quaternions kept on one hemisphere, `scales` its own."""
    q = np.array([mat_to_quat_wxyz(m[:3, :3] / np.linalg.norm(m[0, :3])) for m in mats])
    for k in range(1, len(q)):
        if np.dot(q[k], q[k - 1]) < 0:
            q[k] = -q[k]
    return BoneTrack(bone=name, rotations=q, translations=np.array([m[3, :3] for m in mats]), scales=scales)


def shown(clip, part: str) -> 'np.ndarray | None':
    """`clip`'s per-frame visibility of part `part` (0 hidden: as scale), else None."""
    stem = part.split(':')[0]
    return next((np.asarray(vis, float) for bone, vis in clip.vis_tracks
                 if bone.split(':')[0] == stem and len(vis) == len(clip.times)), None)


def fo4_skeleton(raw: bytes) -> tuple:
    """(Skeleton, {bone: (translation, rotation wxyz, scale)}, the first of a repeated name) of a FO4 skeleton.hkx."""
    fo4 = parse_fo4_skeleton(raw)
    poses = [(tuple(p.translation), (p.rotation[3], *p.rotation[:3]), p.scale[0]) for p in fo4.reference_pose]
    pose = dict(reversed(list(zip(fo4.bones, poses))))
    return Skeleton(fo4.bones, fo4.parents, [compose(t, quat_wxyz_to_mat(q), s) for t, q, s in poses]), pose


def fnv_frames(path: Path) -> dict:
    """{node name: 4x4 row-vector frame} of an FNV gun's nodes, in the gun's frame."""
    data = fnv_file.read(path)
    root = data.roots[0]
    return {n.name.decode('cp1252'): np.array(n.get_transform(root).as_list())
            for n in root.tree() if isinstance(n, NifFormat.NiNode)}


@dataclass
class Rig:
    """One view's FNV and FO4 skeletons, FO4's rest pose, the matching pose and the bones retargeted."""
    view: View
    src: Skeleton
    dst: Skeleton
    pose: dict
    deltas: dict
    bones: dict
    shift: np.ndarray

    @classmethod
    def load(cls, view: View, export_meshes: Path, archives: Archives) -> 'Rig':
        """The rig of `view`, its FNV skeleton from the export's meshes."""
        dst, pose = fo4_skeleton(archives.read(view.skeleton))
        src = Skeleton.from_nif(str(export_meshes / view.fnv / 'skeleton.nif'))
        shift = np.zeros(3)
        bones = dict(BONES)
        if view.camera:
            bones[view.camera[0]] = view.camera[1]
            shift = dst.world[dst.index[view.camera[1]]][3, :3] - src.world[src.index[view.camera[0]]][3, :3]
        return cls(view, src, dst, pose, matching_pose(src, dst), bones, shift)

    def retarget(self, clip):
        """FNV `clip` on FO4's skeleton, the arms' hands where FNV's are."""
        return retarget_clip(clip, self.src, self.dst, self.bones, self.deltas,
                             translated=(COM,) + ((self.view.camera[1],) if self.view.camera else ()),
                             anchor=self.view.camera, ik_chains=FIRST_PERSON_ARMS)

    def camera(self, moved, frame: int) -> np.ndarray:
        """FO4's camera bone in the world at `frame` of retargeted clip `moved`."""
        return world_positions(moved, self.dst, frame)[self.dst.index[self.view.camera[1]]]

    def fnv_gun(self, clip, frame: int) -> np.ndarray:
        """FNV's gun in the world at `frame` of `clip`, camera shift added."""
        out = world_positions(clip, self.src, frame)[self.src.index[FNV_WEAPON]].copy()
        out[3, :3] += self.shift
        return out


def hold(rig: Rig, moved, f: int, hand: np.ndarray, arm: tuple = RIGHT_ARM) -> np.ndarray:
    """Frame `f` of retargeted clip `moved` (tracks changed in place) with `arm` (upper arm, forearm, hand) bent so
    its hand is at world frame `hand` (row-vector 4x4), the elbow kept on its side; the posed worlds."""
    dst = rig.dst
    world = world_positions(moved, dst, f)
    chain = [dst.index[n] for n in arm]
    fixes = two_bone(world, chain, hand[3, :3], world[chain[1]][3, :3] - world[chain[0]][3, :3])
    tracks = {t.bone: t for t in moved.tracks}
    new = world.copy()
    for di, p in enumerate(dst.parents):
        local = world[di] if p < 0 else world[di] @ np.linalg.inv(world[p])
        posed = local if p < 0 else local @ new[p]
        owner = _arm_segment(dst, chain, di)
        if dst.names[di] in tracks and owner is not None:
            rot = hand[:3, :3] if di == chain[2] else world[di][:3, :3] @ fixes[owner]
            posed = compose(posed[3, :3], rot)
            local_rot = rot @ np.linalg.inv(new[p][:3, :3])
            tracks[dst.names[di]].rotations[f] = mat_to_quat_wxyz(local_rot)
        new[di] = posed
    return new


def _roll(local: np.ndarray, rest: np.ndarray) -> float:
    """Radians `local` rolls its bone about the parent's +X from `rest`."""
    cur, ref = local[1, 1:], rest[1, 1:]
    return math.atan2(ref[0] * cur[1] - ref[1] * cur[0], float(np.dot(ref, cur)))


def share_twist(rig: Rig, moved) -> None:
    """Each hand's roll from rest shared in thirds with its forearm's two twist bones (`moved` changed in place), as
    vanilla's clips share it, the hand's world rotation unchanged; FNV's skeleton has no twist bones.
    See: docs/fork/fo4_spikes.md#spike-4-gun-clips
    """
    dst, tracks = rig.dst, {t.bone: t for t in moved.tracks}
    for side in 'RL':
        hand, twists = f'{side}Arm_Hand', (f'{side}Arm_ForeArm2', f'{side}Arm_ForeArm3')
        if hand not in tracks or not all(b in dst.index for b in twists) or twists[0] in tracks:
            continue
        rest = {b: dst.local[dst.index[b]][:3, :3] for b in (hand, *twists)}
        under = rest[twists[1]] @ rest[twists[0]]
        out = {b: np.empty((len(moved.times), 4)) for b in twists}
        for f, q in enumerate(tracks[hand].rotations):
            local = quat_wxyz_to_mat(q)
            half = _roll(local, rest[hand]) / 6
            turn = quat_wxyz_to_mat((math.cos(half), math.sin(half), 0.0, 0.0))
            turned = {b: turn @ rest[b] for b in twists}
            tracks[hand].rotations[f] = mat_to_quat_wxyz(local @ under @ np.linalg.inv(turned[twists[1]] @ turned[twists[0]]))
            for b in twists:
                out[b][f] = mat_to_quat_wxyz(turned[b])
        moved.tracks += [BoneTrack(bone=b, rotations=out[b], translations=None) for b in twists]


def fill_from(moved, anim, rig: Rig) -> None:
    """Every skeleton bone `moved` has no track for (FNV has no such bone: the camera target, upper-arm twists,
    rib helpers, the gun's other bones) held at its pose in vanilla clip `anim`'s first frame, in place; vanilla's
    third-person clips place the over-the-shoulder camera so.
    See: docs/fork/fo4_spikes.md#spike-4-gun-clips
    """
    if anim is None:
        return
    have, n = {t.bone for t in moved.tracks}, len(moved.times)
    for i, bone in enumerate(rig.dst.names):
        if bone in have or i >= len(anim.tracks) or not anim.tracks[i].rotations:
            continue
        x, y, z, w = anim.tracks[i].rotations[0]
        moved.tracks.append(BoneTrack(bone=bone, rotations=np.tile((w, x, y, z), (n, 1)),
                                      translations=np.tile(np.asarray(anim.tracks[i].translations[0], float), (n, 1))))


def cut_piece(clip, piece: 'str | None', length: float, cut: 'float | None'):
    """FNV `clip` cut to PLAN's `piece`: 'still' its first pose held ('stride': at every frame) and 'loop' it
    repeated for `length` (the vanilla clip's; a loop keeps vanilla's event times), 'shot' up to the bolt's `cut`
    and held to at least `length` (the graph leaves a shot by triggers timed back from its end), 'bolt' from the
    cut; None for a bolt piece without one.
    See: docs/fork/fo4_spikes.md#spike-4-gun-clips
    """
    if piece == 'still':
        return slice_clip(clip, 0.0, length, hold=True)
    if piece == 'stride':
        return stride(clip, length)
    if piece == 'loop':
        return loop_clip(clip, length)
    if piece == 'shot':
        return held_to(slice_clip(clip, 0.0, cut) if cut else clip, length)
    if piece == 'bolt':
        return slice_clip(clip, cut, float(clip.times[-1])) if cut is not None else None
    return clip


def grip_weights(clip_name: str, frames: int) -> 'np.ndarray | None':
    """Per frame, how far FO4 clip `clip_name`'s left hand is on vanilla's grip: eased in or out over REACH's
    clips, fully elsewhere; None where FNV's own left hand plays (OWN_LEFT)."""
    if clip_name in OWN_LEFT:
        return None
    t = np.linspace(0.0, 1.0, frames)
    ease = t * t * (3.0 - 2.0 * t)
    return {1: ease, -1: ease[::-1]}.get(REACH.get(clip_name), np.ones(frames))


def curl_left(moved, curl: dict, weights: np.ndarray) -> None:
    """Left fingers turned `weights` (per frame) to `curl` ({bone: wxyz})."""
    for t in moved.tracks:
        if t.bone in curl and t.rotations is not None:
            t.rotations = np.array([slerp(np.asarray(q, float), curl[t.bone], w) for q, w in zip(t.rotations, weights)])


def finish(rig: Rig, gun: 'Gun', clip, moved, held: np.ndarray, vanilla, grip: tuple) -> None:
    """Retargeted `moved` (of FNV `clip`) with the gun held and the left hand on the grip (`grip`: its frame,
    grip_weights and finger curl; Gun.tracks, curl_left), the forearm twist shared, the bones FNV lacks from
    `vanilla` and every rotation track continuous, in place."""
    frame, weights, curl = grip
    moved.tracks += gun.tracks(rig, clip, moved, held, frame, weights)
    if weights is not None and frame is not None:
        curl_left(moved, curl, weights)
    share_twist(rig, moved)
    fill_from(moved, vanilla, rig)
    continuous(moved)


def vanilla_finger(anim, rig: Rig, finger: str = GRIP_FINGER) -> np.ndarray:
    """Vanilla clip `anim`'s bone `finger` in its Weapon frame, first frame."""
    world = vanilla_worlds(anim, rig.dst, 0)
    return (world[rig.dst.index[finger]] @ np.linalg.inv(world[rig.dst.index[WEAPON]]))[3, :3]


def fnv_finger(rig: Rig, gun: 'Gun', clip, finger: str = FNV_GRIP_FINGER) -> np.ndarray:
    """FNV `clip`'s middle-finger base on our gun (Weapon frame), frame 0."""
    world = world_positions(clip, rig.src, 0)
    on_gun = np.linalg.inv(world[rig.src.index[FNV_WEAPON]]) @ gun.matrix
    return (world[rig.src.index[finger]] @ on_gun)[3, :3]


def grip_gap(anim, rig: Rig, theirs: np.ndarray) -> 'float | None':
    """How far vanilla_finger sits from vertices `theirs`; None without both."""
    if anim is None or not len(theirs):
        return None
    return float(np.linalg.norm(theirs - vanilla_finger(anim, rig), axis=1).min())


def handle_frame(points: np.ndarray) -> 'np.ndarray | None':
    """A handle's frame (row-vector 4x4): its centre, its main directions longest first, each turned toward the
    gun axis it most follows (+X right, +Y ahead, +Z up), right-handed; None for under three points."""
    if len(points) < 3:
        return None
    centre = points.mean(0)
    axes = np.linalg.svd(points - centre, full_matrices=False)[2]
    axes = np.array([a if a[np.argmax(np.abs(a))] > 0 else -a for a in axes[:2]])
    out = np.eye(4)
    out[:3, :3] = np.vstack([axes, np.cross(axes[0], axes[1])])
    out[3, :3] = centre
    return out


def nearest_piece(pieces, point: np.ndarray) -> np.ndarray:
    """The one of vertex groups `pieces` nearest `point`."""
    return min(pieces, key=lambda p: float(np.linalg.norm(p - point, axis=1).min()))


def handle_grip(rig: Rig, gun: 'Gun', template, grip: np.ndarray, aim: Path) -> 'np.ndarray | None':
    """Vanilla's left grip `grip` (on the template's gun) carried onto our gun's handle: from the template piece
    (Gun.surfaces) nearest vanilla's left finger to ours nearest FNV's in aim clip `aim`, kept in each one's
    handle_frame; None without both or for handles held differently (long directions beyond SAME_WAY). FNV's
    `2hh` left fist grips the minigun's top handle, above every other heavy gun's (the Incinerator's post).
    See: docs/fork/fo4_spikes.md#spike-4-gun-clips
    """
    ours, theirs = gun.surfaces
    if not len(ours) or not len(theirs) or not aim.is_file():
        return None
    held = handle_frame(nearest_piece(theirs, vanilla_finger(template, rig)))
    ours_frame = handle_frame(nearest_piece(ours, fnv_finger(rig, gun, decoded_clip(str(aim))[0])))
    if held is None or ours_frame is None or abs(float(held[0, :3] @ ours_frame[0, :3])) < SAME_WAY:
        return None
    return grip @ np.linalg.inv(held) @ ours_frame


def left_reach(rig: Rig, gun: 'Gun', clip, gap: 'float | None') -> 'np.ndarray | None':
    """onto() for FNV's left hand in FNV `clip` (first frame) on our gun."""
    return onto(gun.points(0), fnv_finger(rig, gun, clip), gap)


def onto(ours: np.ndarray, finger: np.ndarray, gap: 'float | None') -> 'np.ndarray | None':
    """The Weapon-frame move of a hand whose middle finger's base is `finger` straight toward the nearest of our
    gun's vertices `ours`, until `gap` from it (as vanilla holds its own gun); None when that close or without either.
    See: docs/fork/fo4_spikes.md#spike-4-gun-clips
    """
    if gap is None or not len(ours):
        return None
    gaps = np.linalg.norm(ours - finger, axis=1)
    near = int(np.argmin(gaps))
    return (ours[near] - finger) * (1.0 - gap / gaps[near]) if gaps[near] > gap else None


def moved_by(frame: np.ndarray, move: 'np.ndarray | None') -> np.ndarray:
    """A copy of row-vector `frame` moved by `move` (None: not)."""
    out = frame.copy()
    out[3, :3] += 0.0 if move is None else move
    return out


def heavy_pose(rig: Rig, gun: 'Gun', template, held: np.ndarray, aim: Path) -> GunPose:
    """The GunPose of a gun whose FNV hold leaves the screen (Gun.moved): FO4's pose `template`, the gun's handle FNV's
    right hand holds in aim clip `aim` in its right hand, the left hand moved onto the nearest of the gun no farther
    from its shoulder (onto), the parts at rest.
    See: docs/fork/fo4_gun_animation.md#assembly
    """
    right = fnv_finger(rig, gun, decoded_clip(str(aim))[0], FNV_RIGHT_FINGER) - vanilla_finger(template, rig, RIGHT_FINGER)
    held = held.copy()
    held[3, :3] -= right @ held[:3, :3]
    hand = moved_by(left_grip(template, rig)[0], right)
    finger, shoulder = (vanilla_finger(template, rig, bone) + right for bone in (GRIP_FINGER, LEFT_ARM[0]))
    near = np.linalg.norm(gun.points(0) - shoulder, axis=1) <= np.linalg.norm(finger - shoulder)
    move = onto(gun.points(0)[near] if near.any() else gun.points(0), finger, grip_gap(template, rig, gun.points(1)))
    parts = {bone: (rest, None) for bone, (rest, _, _) in gun.parts.items()}
    return GunPose({WEAPON: (held, None), **parts}, moved_by(hand, move))


def on_screen(points: np.ndarray) -> bool:
    """Whether any camera-space point (FO4's camera: looking down -Z, +Y up) is inside FO4's first-person view."""
    ahead = -points[:, 2]
    across = math.tan(math.radians(FO4_VIEW_FOV / 2))
    return bool(np.any((ahead > 0) & (np.abs(points[:, 0]) < ahead * across)
                       & (np.abs(points[:, 1]) < ahead * across * VIEW_ASPECT)))


def _in_camera(rig: Rig, gun: 'Gun', clip, moved) -> np.ndarray:
    """Our gun's camera-space frame at FNV `clip`'s start (`moved`: retargeted)."""
    return gun.inverse @ rig.fnv_gun(clip, 0) @ np.linalg.inv(rig.camera(moved, 0))


def off_screen(rig: Rig, gun: 'Gun', aim: Path) -> bool:
    """Whether FNV's aim clip `aim` holds all of the gun (Gun.surfaces) off FO4's screen (False without either)."""
    if not aim.is_file() or not len(gun.points(0)):
        return False
    clip = decoded_clip(str(aim))[0]
    held = _in_camera(rig, gun, clip, rig.retarget(clip))
    return not on_screen(np.hstack([gun.points(0), np.ones((len(gun.points(0)), 1))]) @ held)


def anchor_for(rig: Rig, gun: 'Gun', clip, moved, vanilla) -> np.ndarray:
    """Gun.anchor for FNV `clip` (`moved`: it retargeted): the camera-space move putting the gun where and as
    vanilla clip `vanilla` holds the template's in its first frame, FNV's motion from there kept.
    See: docs/fork/fo4_spikes.md#spike-4-gun-clips
    """
    world = vanilla_worlds(vanilla, rig.dst, 0)
    theirs = world[rig.dst.index[WEAPON]] @ np.linalg.inv(world[rig.dst.index[rig.view.camera[1]]])
    return np.linalg.inv(_in_camera(rig, gun, clip, moved)) @ theirs


def centered(rig: Rig, gun: 'Gun', clip, moved) -> 'np.ndarray | None':
    """Gun.anchor for sighted FNV `clip` (`moved`: it retargeted): the camera-space move across putting the gun's eye
    point (##SightingNode) on the camera's forward axis in its first frame; None in third person.
    See: docs/fork/fo4_spikes.md#centered-sights
    """
    if rig.view.camera is None or SIGHTING not in gun.frames:
        return None
    eye = gun.frames[SIGHTING] @ rig.fnv_gun(clip, 0) @ np.linalg.inv(rig.camera(moved, 0))
    out = np.eye(4)
    out[3, 0] = -eye[3, 0]
    return out


def kf_file(kf_dir: Path, stem: str) -> Path:
    """FNV clip `stem`'s .kf under `kf_dir` (layered when `kf_dir` is)."""
    return kf_dir / f'{stem.replace(chr(92), "/")}.kf'


def fnv_stem(kf_dir: Path, stem: str, sights: bool = True) -> str:
    """FNV clip `stem`, a sighted one unsighted when missing or not `sights`."""
    if stem.endswith(SIGHTED) and (not sights or not kf_file(kf_dir, stem).is_file()):
        return stem[:-len(SIGHTED)]
    return stem


def clip_names(rec: dict) -> 'tuple | None':
    """(FNV clip class, {attack, letter, auto, sights}) of FNV gun `rec`; None for a class without clips."""
    cls = ANIM_TYPE_CLASS.get(int(rec.get('DNAM.FalloutAnimType', -1)))
    if cls is None:
        return None
    flags = int(rec.get('DNAM.Flags1', 0))
    return cls, {'attack': ATTACK_ANIMS.get(int(rec.get('DNAM.AttackAnim', 255))) or ATTACK_ACTIONS[0],
                 'letter': RELOAD_LETTERS[int(rec.get('DNAM.ReloadAnim', 0))], 'auto': bool(flags & FNV_AUTOMATIC),
                 'sights': not flags & FNV_NO_SIGHTS}


def planned(kf_dir: Path, cls: str, names: dict, perspective: int) -> list:
    """[(FO4 clip, fnv_stem's FNV stem, piece)] of PLAN[perspective] for `cls`."""
    return [(clip, fnv_stem(kf_dir, action.format(cls=cls, **names), names['sights']), piece)
            for clip, action, piece in PLAN[perspective]]


def clip_reads(kf_dir: Path, cls: str, names: dict, perspective: int) -> tuple:
    """((name, SHA-1 or None), ...) of every FNV file one view's clips read: the skeleton, the aim clip and each
    planned stem (a sighted one's presence decides its stem), each found in its own export layer.
    See: docs/fork/fo4_build_speed.md#keys
    """
    files = {'skeleton.nif': kf_dir / 'skeleton.nif', f'{cls}aim': kf_file(kf_dir, f'{cls}aim')}
    files.update((stem, kf_file(kf_dir, stem)) for _, stem, _ in planned(kf_dir, cls, names, perspective))
    return tuple((name, hashlib.sha1(path.read_bytes()).hexdigest() if path.is_file() else None)
                 for name, path in sorted(files.items()))


def placeholder(keyword: int) -> int:
    """A kept value's stand-in for the gun's own keyword replacing `keyword`."""
    return -1 - keyword


def owned(entry: dict, own: dict) -> dict:
    """Subgraph `entry`, each placeholder target the gun's own keyword (`own`)."""
    return dict(entry, target=[own[placeholder(k)] if k < 0 else k for k in entry['target']])


def keep(inputs: tuple, recorded: tuple) -> None:
    """Keep `recorded` (GunClips.recorded) under key `inputs`, each file once."""
    made, added, files = recorded
    store_versioned(CLIP_SITE, GUN_CLIPS_VERSION, inputs,
                    (made, added, {rel: store_bytes(CLIP_FILES, data) for rel, data in files.items()}))


def placed(inputs: tuple, data_dir: Path, stamps: 'dict | None' = None) -> 'tuple | None':
    """keep()'s (made, added) for `inputs`, its files written under `data_dir` (write_stored, `stamps`); None if it
    or a file is gone."""
    entry = lookup_versioned(CLIP_SITE, GUN_CLIPS_VERSION, inputs)
    if entry is None or not all(write_stored(data_dir / rel, CLIP_FILES, d, stamps) for rel, d in entry[2].items()):
        return None
    return entry[0], entry[1]


def stamps_path(data_dir: Path) -> Path:
    """`data_dir`'s clip file stamps (write_stored) between builds."""
    return staging_root(data_dir) / STAMPS


def read_stamps(data_dir: Path) -> dict:
    """The clip file stamps the last build of `data_dir` kept; {} when none or unreadable."""
    try:
        return json.loads(stamps_path(data_dir).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def kept_clip(inputs: tuple, name: str) -> 'tuple | None':
    """(keep()'s Converted or None for `inputs`, the bytes of its first-person clip `name` or None); None when
    nothing is kept. Writes nothing.
    See: docs/fork/fo4_weapon_routes_plan.md#checks
    """
    entry = lookup_versioned(CLIP_SITE, GUN_CLIPS_VERSION, inputs)
    if entry is None:
        return None
    wanted = f'{VIEWS[0].folder}\\'.replace('\\', '/').lower()
    rel = next((r for r in entry[2] if wanted in r.lower() and r.lower().endswith(f'/{name.lower()}.hkx')), None)
    return entry[0], stored_bytes(CLIP_FILES, entry[2][rel]) if rel else None


def is_kept(inputs: tuple) -> bool:
    """Whether keep() holds a current entry for `inputs` (files: placed()).
    See: docs/fork/fo4_build_speed.md#clip-files
    """
    return lookup_versioned(CLIP_SITE, GUN_CLIPS_VERSION, inputs) is not None


def left_grip(anim, rig: Rig) -> 'tuple | None':
    """Vanilla's left hand in clip `anim`'s first frame: (its frame relative to the Weapon bone, {left finger:
    local wxyz}); None without `anim`."""
    if anim is None:
        return None
    world = vanilla_worlds(anim, rig.dst, 0)
    curl = {}
    for i, bone in enumerate(rig.dst.names):
        if bone.startswith(LEFT_FINGER) and i < len(anim.tracks) and anim.tracks[i].rotations:
            x, y, z, w = anim.tracks[i].rotations[0]
            curl[bone] = np.array((w, x, y, z), float)
    return world[rig.dst.index[LEFT_HAND]] @ np.linalg.inv(world[rig.dst.index[WEAPON]]), curl


def left_targets(rig: Rig, moved, vanilla: 'tuple | None') -> 'tuple | None':
    """(vanilla's left hand in the Weapon frame from left_grip `vanilla`, ours as finished clip `moved` poses it
    in its first frame); None without `vanilla` or when ours is vanilla's (a pistol on vanilla's grip): nothing to
    carry. Read from the pose, not the WeaponIKTargetL track: a hand on vanilla's grip writes none, and fill_from
    left vanilla's there (the 9mm's at the gun's origin, the Flamer's 90 units off).
    See: docs/fork/fo4_gun_animation.md#measured
    """
    if vanilla is None:
        return None
    world = world_positions(moved, rig.dst, 0)
    ours = world[rig.dst.index[LEFT_HAND]] @ np.linalg.inv(world[rig.dst.index[WEAPON]])
    move = np.linalg.inv(vanilla[0]) @ ours
    turn = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(move[:3, :3]) - 1.0) / 2.0))))
    return None if np.linalg.norm(move[3, :3]) < SAME_HOLD and turn < SAME_TURN else (vanilla[0], ours)


def as_decoded(anim, names: list) -> 'DecodedClip | None':
    """Vanilla clip `anim` (anim_fo4: a track per bone of `names`, x y z w) as a DecodedClip; None unless every
    animated track has the same frame count and full_tracks."""
    if anim is None or not full_tracks(anim, names):
        return None
    lengths = {len(t.rotations) for t in anim.tracks if t.rotations} | \
        {len(t.translations) for t in anim.tracks if t.rotations}
    if len(lengths) != 1:
        return None
    tracks = [BoneTrack(bone=b, rotations=np.array([(w, x, y, z) for x, y, z, w in t.rotations], float),
                        translations=np.asarray(t.translations, float))
              for b, t in zip(names, anim.tracks) if t.rotations]
    return DecodedClip(name='vanilla', duration=float(anim.duration), cycle_type=0, frequency=1.0,
                       times=np.linspace(0.0, float(anim.duration), lengths.pop()), tracks=tracks)


def carried_left(rig: Rig, clip, left: tuple) -> bool:
    """First-person vanilla `clip` (as_decoded) with its left arm bent so the hand keeps, on our gun, the
    hand-local offset it has from vanilla's grip on the template's (`left`: Gun.left), carry_weight of the way, in
    place; whether any frame moved and the arm reached every target (False: discard `clip`).
    See: docs/fork/fo4_gun_animation.md#fall-through
    """
    vanilla, ours = left
    move = np.linalg.inv(vanilla) @ ours
    weapon, hand = rig.dst.index[WEAPON], rig.dst.index[LEFT_HAND]
    moved = False
    for f in range(len(clip.times)):
        world = world_positions(clip, rig.dst, f)
        held = world[hand] @ np.linalg.inv(world[weapon])
        w = carry_weight(float(np.linalg.norm(held[3, :3] - vanilla[3, :3])))
        if w > 0.0:
            target = toward(held, held @ move, w) @ world[weapon]
            if np.linalg.norm(hold(rig, clip, f, target, LEFT_ARM)[hand][3, :3] - target[3, :3]) > REACHED:
                return False
            moved = True
    if moved:
        continuous(clip)
    return moved


def continuous(clip) -> None:
    """Each of `clip`'s rotation tracks kept on one quaternion hemisphere, frame to frame, in place."""
    for t in clip.tracks:
        if t.rotations is not None:
            for k in range(1, len(t.rotations)):
                if np.dot(t.rotations[k], t.rotations[k - 1]) < 0:
                    t.rotations[k] = -t.rotations[k]


def _arm_segment(dst: Skeleton, chain: list, di: int) -> 'int | None':
    """0 or 1 for a bone the upper arm or forearm turns (its nearest chain ancestor), 2 for the hand itself."""
    if di == chain[2]:
        return 2
    a = di
    while a >= 0 and a not in chain:
        a = dst.parents[a]
    return chain.index(a) if a in chain[:2] else None


@dataclass
class Gun:
    """An FNV gun in FO4's Weapon frame: FNV frame -> FO4 frame (`matrix`), and per receiver bone an FNV part
    moves, (the bone's receiver rest, the part's rest frame inverted, the part's FNV name)."""
    matrix: np.ndarray
    parts: dict
    frames: dict
    inverse: np.ndarray = field(init=False)
    #: (our gun's pieces, the template gun's): nif.gun.pieces, Weapon frame (left_reach, handle_grip).
    surfaces: tuple = ((), ())
    #: The Weapon-frame move putting FNV's left hand on the gun (left_reach), else None.
    reach: 'np.ndarray | None' = None
    #: A camera-space move put after FNV's gun placement (anchor_for), else None: FNV's own placement.
    anchor: 'np.ndarray | None' = None
    #: Whether its hold is moved off FNV's for being off screen (off_screen).
    moved: bool = False
    #: The first-person left hand in the Weapon frame in WPNIdleReady: (vanilla's on the template, ours), else None.
    left: 'tuple | None' = None
    #: {third-person clip, lower case: the FNV .kf it stands in as a stride} and {.kf: that posed} (GunClips._stance).
    stances: dict = field(default_factory=dict)
    posed: dict = field(default_factory=dict)
    #: How third person holds it (gun_third.GunPose), and the rules its clips are made by.
    pose: 'GunPose | None' = None
    rules: tuple = ()
    #: Whether the eye point is ours (add_eye), FNV's mesh naming none.
    eye_made: bool = False

    def add_eye(self) -> None:
        """An eye point (##SightingNode) when FNV's mesh names none: the top of the mesh, on its middle.
        See: docs/fork/fo4_spikes.md#centered-sights
        """
        points = self.points(0)
        if SIGHTING in self.frames or not len(points):
            return
        fnv = np.hstack([points, np.ones((len(points), 1))]) @ self.inverse
        top = fnv[int(np.argmax(fnv[:, 1]))]
        self.frames[SIGHTING] = compose(np.array([top[0], top[1], 0.0]), np.eye(3))
        self.eye_made = True

    def points(self, which: int) -> np.ndarray:
        """Every vertex of our gun (0) or the template's (1), Weapon frame."""
        return np.vstack(self.surfaces[which]) if len(self.surfaces[which]) else np.zeros((0, 3))

    def __post_init__(self):
        self.inverse = np.linalg.inv(self.matrix)

    @classmethod
    def build(cls, matrix: np.ndarray, frames: dict, receiver: dict) -> 'Gun':
        """The gun of FNV node `frames` (fnv_frames) on a receiver of {bone: rest 4x4}."""
        parts, spares = {}, spare_bones(frames, receiver)
        for name, frame in frames.items():
            bone = part_bone(name, receiver, spares) if name.startswith('##') else None
            if bone and bone not in parts:
                parts[bone] = (receiver[bone], np.linalg.inv(frame), name)
        return cls(matrix, parts, frames)

    def part_local(self, clip, name: str, frame: int) -> np.ndarray:
        """FNV part `name`'s frame at `frame` of `clip` (its rest where the clip has no channel)."""
        rest = self.frames[name]
        track = next((t for t in clip.tracks if t.bone == name), None)
        if track is None:
            return rest
        rot = quat_wxyz_to_mat(track.rotations[frame]) if track.rotations is not None else rest[:3, :3]
        at = track.translations[frame] if track.translations is not None else rest[3, :3]
        return compose(at, rot)

    def tracks(self, rig: Rig, src_clip, moved, held: np.ndarray, grip: np.ndarray, weights) -> list:
        """The Weapon, part and left-hand target tracks of a retargeted clip: the gun where FNV's is (camera
        shift applied; an `anchor` moves it in camera space), held in FO4's right hand at `held` (the Weapon
        bone's local in vanilla's hand: hold() bends the arm to it), its parts where FNV's clip moves them; the
        left hand as left_hand() puts it (`weights`: grip_weights per frame), the left target on it (in first
        person only unless the hand is always on `grip`)."""
        left = rig.dst.index[LEFT_HAND]
        aimed = grip is None or weights is None or weights.min() < 1.0 or rig.view.camera is None
        out = {name: [] for name in (WEAPON, *([IK_LEFT] if aimed else []), *self.parts)}
        for f in range(len(src_clip.times)):
            placed = self.inverse @ rig.fnv_gun(src_clip, f)
            on_gun = None
            if self.anchor is not None:
                camera = rig.camera(moved, f)
                on_gun = world_positions(moved, rig.dst, f)[left] @ np.linalg.inv(placed)
                placed = placed @ np.linalg.inv(camera) @ self.anchor @ camera
            if rig.view.camera is None and grip is not None and weights is not None:
                placed = self.in_reach(rig, moved, f, placed, grip, weights[f])
            world = hold(rig, moved, f, np.linalg.inv(held) @ placed)
            out[WEAPON].append(held)
            world = self.left_hand(rig, moved, f, world, (placed, on_gun, grip, held), 0.0 if weights is None else weights[f])
            if aimed:
                out[IK_LEFT].append(world[left] @ np.linalg.inv(placed))
            for bone, (rest, rest_inv, name) in self.parts.items():
                out[bone].append(rest @ self.inverse @ rest_inv @ self.part_local(src_clip, name, f) @ self.matrix)
        return [_track(name, mats, shown(src_clip, self.parts[name][2]) if name in self.parts else None)
                for name, mats in out.items()]

    @staticmethod
    def in_reach(rig: Rig, moved, f: int, placed: np.ndarray, grip: np.ndarray, weight: float) -> np.ndarray:
        """Gun frame `placed` moved `weight` of the way toward the left shoulder until the arm reaches left grip
        `grip` (FNV holds a pistol in one hand, at arm's length)."""
        world = world_positions(moved, rig.dst, f)
        shoulder, elbow, hand = (world[rig.dst.index[b]][3, :3] for b in LEFT_ARM)
        length = REACH_SHARE * float(np.linalg.norm(elbow - shoulder) + np.linalg.norm(hand - elbow))
        off = shoulder - (grip @ placed)[3, :3]
        short = max(0.0, 1.0 - length / float(np.linalg.norm(off)))
        out = placed.copy()
        out[3, :3] += weight * short * off
        return out

    def left_hand(self, rig: Rig, moved, f: int, world: list, hold_at: tuple, weight: float) -> list:
        """Frame `f`'s worlds with the left arm bent to its target, `world` unchanged without one: `weight` of the
        way onto vanilla's grip (hold_at: gun frame, FNV's left hand on the unmoved gun or None, grip, held), else
        FNV's hand (on_gun, on the moved gun) moved `weight` of `reach`."""
        placed, on_gun, grip, held = hold_at
        left, hand = rig.dst.index[LEFT_HAND], rig.dst.index[HAND]
        if weight > 0.0 and grip is not None:
            return hold(rig, moved, f, toward(world[left], grip @ held @ world[hand], weight), LEFT_ARM)
        reach = weight > 0.0 and self.reach is not None
        if on_gun is None and not reach:
            return world
        target = (world[left] if on_gun is None else on_gun @ placed).copy()
        if reach:
            target[3, :3] += weight * (self.reach @ placed[:3, :3])
        return hold(rig, moved, f, target, LEFT_ARM)

    def sight_lift(self, rig: Rig, src_clip, moved) -> 'float | None':
        """How far above FO4's camera FNV's eye point (##SightingNode) sits in the clip's first frame, along
        the camera's up; None without one."""
        if SIGHTING not in self.frames or not rig.view.camera:
            return None
        eye = (self.frames[SIGHTING] @ rig.fnv_gun(src_clip, 0))[3, :3]
        camera = world_positions(moved, rig.dst, 0)[rig.dst.index[rig.view.camera[1]]]
        return float(np.dot(eye - camera[3, :3], camera[1, :3]))


@dataclass
class Converted:
    """What a gun's clip conversion gives its records: {template Anims keyword: the gun's own replacing it} (one
    per view), the sights' camera lift, the clips written, whether the hold was moved for being off screen, and the
    SNDR EditorIDs the clips play (heard)."""
    replaces: dict
    lift: 'float | None'
    clips: dict
    moved: bool = False
    sounds: tuple = ()


class GunClips:
    """Converts FNV guns' clips onto vanilla guns' behaviour graphs; every gun's entries go in one additive race."""

    def __init__(self, fo4: bytes, export_meshes: Path, data_dir: Path):
        """Index Fallout4.esm's human subgraph entries (`fo4` the plugin's bytes) and the archives' AnimTextData;
        clips read from `export_meshes`, files written under `data_dir`."""
        self.export_meshes, self.data_dir = export_meshes, data_dir
        self.archives = Archives(FALLOUT4_DIR / 'Data', ANIMATIONS)
        race = next(list(subrecords(r.body)) for r, _ in walk(fo4, b'RACE') if r.form_id == HUMAN_SUBGRAPHS)
        self.race_subs, self.entries = race, subgraph_entries(race)
        self.player = next(r.form_id for r, _ in walk(fo4, b'KYWD') if first_sub(r.body, b'EDID') == PLAYER.encode() + b'\0')
        self.anim_text = {int(n[len(ANIM_TEXT):-4]): n for n in self.archives.names(ANIM_TEXT)
                          if n[len(ANIM_TEXT):-4].isdigit()}
        self.rigs, self.added, self.headers, self.written = {}, [], {}, []
        self.third = fo4_skeleton(self.archives.read(THIRD_SKELETON))[0]
        #: The clip file stamps (read_stamps, write_stored), read on first use.
        self.stamps = None
        #: The SNDR EditorIDs the gun being converted plays (heard), for Converted.sounds.
        self.heard = set()

    def save_stamps(self) -> None:
        """Keep this build's clip file stamps for the next build of the data folder (when any were read)."""
        if self.stamps is not None:
            path = stamps_path(self.data_dir)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self.stamps, sort_keys=True), encoding='utf-8')

    def rig(self, view: View) -> Rig:
        """The rig of `view`, loaded once."""
        if view not in self.rigs:
            self.rigs[view] = Rig.load(view, self.export_meshes, self.archives)
        return self.rigs[view]

    def template_entries(self, keywords: list, carried: 'set | None' = None) -> dict:
        """{perspective: (keyword-only weapon entry, the player's entry else that one, the keyword it replaces)}
        of the template: per view the most specific entry whose targets it carries in full (`carried`, with
        `keywords`, those a gun's own may replace, in order). The replaced one is its target keying the fewest
        entries: a modular gun's receiver or grip keyword, not the shared AnimsGripPistol. The player's entry
        carries the events the player hears.
        See: docs/fork/fo4_spikes.md#spike-4-gun-clips
        """
        carried = set(keywords) | (carried or set())
        uses = collections.Counter(k for e in self.entries for k in e['target'])
        found = {}
        for e in self.entries:
            own = sorted((k for k in e['target'] if k in keywords), key=lambda k: (uses[k], keywords.index(k)))
            if own and set(e['target']) <= carried and e['actor'] in ([], [self.player]) and \
                    struct.unpack_from('<H', e['flags'])[0] == ROLE_WEAPON:
                found.setdefault((perspective(e), tuple(e['target'])), {})[bool(e['actor'])] = (e, own[0])
        out = {}
        ranked = sorted(found.items(), key=lambda item: (-len(item[0][1]),
                                                          keywords.index(next(iter(item[1].values()))[1])))
        for (view, targets), pair in ranked:
            if False in pair and view not in out:
                (entry, kw), heard = pair[False], pair.get(True, pair[False])[0]
                out[view] = (entry, heard, kw)
        return out

    @staticmethod
    def clip_paths(files: list) -> dict:
        """{clip name, lower case: resolved path} of AnimTextData files."""
        return {line.rsplit('\\', 1)[-1].lower()[:-4]: line for _, lines in files for line in lines[4:]}

    def _resolved(self, entry: dict) -> list:
        """The vanilla AnimTextData files (id, lines) of an entry's folder list."""
        high = crc('|'.join(entry['paths']))
        return [(fid, self.archives.read(name).decode('cp1252').splitlines())
                for fid, name in sorted(self.anim_text.items()) if fid >> 32 == high]

    def _template_anim(self, resolved: dict, view: int = 1):
        """The first of the template's HELD_FROM[view] clips that reads (`resolved`: its clip paths); None without one."""
        for name in HELD_FROM[view]:
            anim = parse_fo4_animation(self.archives.read('meshes\\' + resolved[name].lower())) \
                if name in resolved else None
            if anim:
                return anim
        return None

    @staticmethod
    def _held(anim, rig: Rig) -> np.ndarray:
        """The Weapon bone's local in the hand (row-vector 4x4) in vanilla clip `anim`, else the skeleton's rest."""
        i = rig.dst.index[WEAPON]
        if anim and i < len(anim.tracks) and anim.tracks[i].rotations:
            x, y, z, w = anim.tracks[i].rotations[0]
            return compose(np.asarray(anim.tracks[i].translations[0], float), quat_wxyz_to_mat((w, x, y, z)))
        return rig.dst.local[i]

    def header(self, path: str):
        """A vanilla clip's fo4_animation_header (length, events, blend hint)."""
        if path not in self.headers:
            self.headers[path] = fo4_animation_header(self.archives.read('meshes\\' + path.lower()))
        return self.headers[path]

    def _neutral_layers(self, rig: Rig, resolved: dict, folder: str, written: dict) -> dict:
        """Write a clip moving nothing (its length and events kept) in `folder` for each additive layer of the
        template's (`resolved`) not `written`, FNV's scope sway for SWAY_CLIP: vanilla's were authored on its own
        hold and pull a converted gun's arms about (the Varmint Rifle's into the camera); {clip name: NEUTRAL}.
        See: docs/fork/fo4_spikes.md#spike-4-gun-clips
        """
        mine, out = {name.lower() for name in written}, {}
        for name, path in resolved.items():
            header = None if name in mine else self.header(path)
            if header is None or header.blend_hint != ADDITIVE:
                continue
            sway = self._scope_wobble() if name == SWAY_CLIP else b''
            clip = sway_clip(sway, rig.dst) if sway else neutral_clip(rig.dst.names, header.duration)
            anim = clip_to_animation_data(clip, rig.dst.names, rig.pose, [(a.time, a.text) for a in header.annotations])
            anim.bone_names, anim.blend_hint = [''] * len(rig.dst.names), ADDITIVE
            target = self._write_clip(folder, path, anim)
            out[target.stem] = NEUTRAL
        return out

    def _scope_wobble(self) -> bytes:
        """The export's ScopeWobble NIF; empty without one."""
        path = self.export_meshes / SCOPE_WOBBLE
        return path.read_bytes() if path.is_file() else b''

    def _vanilla(self, path: str) -> tuple:
        """(annotations, length, clip) of a vanilla clip; ([], 0, None) if not spline."""
        anim = parse_fo4_animation(self.archives.read('meshes\\' + path.lower()))
        return ([(a.time, a.text) for a in anim.annotations], anim.duration, anim) if anim else ([], 0.0, None)

    def convert(self, rec: dict, keywords: tuple, own_keyword, gun_path: Path, receiver: dict,
                placement: np.ndarray, surfaces: tuple, inputs: 'tuple | None' = None) -> 'Converted | None':
        """_convert(), kept in the work cache under key() (`inputs` when already made) with the files it writes
        (keep): a replay writes them again (touched when unchanged) and adds the gun's entries. The kept value holds
        placeholders; the gun's own keywords (`own_keyword` of each template keyword, asked in order) go in here.
        See: docs/fork/fo4_build_speed.md#keys
        """
        own = {k: own_keyword(k) for k in keywords[0]}
        args = (rec, keywords, gun_path, receiver, placement, surfaces)
        inputs = inputs or self.key(*args)
        self.stamps = read_stamps(self.data_dir) if self.stamps is None else self.stamps
        found = placed(inputs, self.data_dir, self.stamps)
        if found is None:
            made, added, files = self.recorded(args)
            keep(inputs, (made, added, files))
            for rel, data in files.items():
                write_new(self.data_dir / rel, data)
            found = made, added
        made, added = found
        self.added += [owned(entry, own) for entry in added]
        return None if made is None else replace(made, replaces={kw: own[kw] for kw in made.replaces})

    def recorded(self, args: tuple) -> tuple:
        """(_convert(*args), the entries it adds, {data-folder path: bytes} of the files it writes); the entries
        are left for convert() to add."""
        start, self.written = len(self.added), []
        made = self._convert(*args)
        added, self.added = self.added[start:], self.added[:start]
        return made, added, {p.relative_to(self.data_dir).as_posix(): p.read_bytes() for p in dict.fromkeys(self.written)}

    def key(self, rec: dict, keywords: tuple, gun_path: Path, *shape) -> tuple:
        """What _convert reads beyond Fallout4.esm and the game's archives, no FormID among it: its cache key.
        See: docs/fork/fo4_build_speed.md#keys
        """
        names = clip_names(rec)
        reads = tuple(clip_reads(self.export_meshes / view.fnv, *names, view.perspective) for view in VIEWS) \
            if names else ()
        return (tuple(rec.get(k) for k in REC_FIELDS), tuple(keywords[0]), tuple(sorted(keywords[1] or ())),
                gun_path.read_bytes(), pickle.dumps(shape, protocol=5), reads, self._scope_wobble())

    def _convert(self, rec: dict, keywords: tuple, gun_path: Path, receiver: dict, placement: np.ndarray,
                 surfaces: tuple) -> 'Converted | None':
        """Write FNV gun `rec`'s clips (its NIF at `gun_path`, built on a receiver of {bone: rest 4x4}, put in its
        frame by `placement`: nif.gun.placement; `surfaces`: Gun.surfaces) under the template's clip names, given
        `keywords` (its KWDA list, every keyword its parts give it: template_entries), each gun's own keyword a
        placeholder; None when the template has no weapon entry it carries or FNV's class has no clips."""
        entries, named = self.template_entries(*keywords), clip_names(rec)
        if not entries or named is None:
            return None
        cls, names = named
        gun = Gun.build(placement, fnv_frames(gun_path), receiver)
        gun.surfaces = surfaces
        gun.add_eye()
        written, lift, ours, self.heard = {}, None, None, set()
        replaces = {kw: placeholder(kw) for _, _, kw in (entries[v.perspective] for v in VIEWS if v.perspective in entries)}
        for view in VIEWS:
            if view.perspective not in entries:
                continue
            entry, heard, _ = entries[view.perspective]
            folder = f'{view.folder}\\{rec["EditorID"]}'
            files = self._resolved(entry)
            events = {**self.clip_paths(files), **self.clip_paths(self._resolved(heard))}
            written[view.perspective], view_lift = self._view(view, cls, names, gun, folder, files, events)
            lift = view_lift if view_lift is not None else lift
            if view.camera is None:
                mine = {n.lower() for n in written[view.perspective] if n.lower() not in gun.stances}
                ours = (folder, mine) if mine else None
                continue
            paths = with_folder(entry['paths'], folder)
            self._anim_text(entry, paths, files, {name.lower(): folder for name in written[view.perspective]})
            self.added.append(aimed(dict(entry, paths=paths), replaces))
        made = {}
        self.added += [aimed(self._with_targets(gun, rec['EditorID'], e, made, ours), replaces) for e in self.entries
                       if replaces.keys() & set(e['target']) and (perspective(e) == 0 or perspective(e) not in written)]
        return Converted(replaces, lift, written, gun.moved, tuple(sorted(self.heard)))

    def _third_anim(self, path: str):
        """Vanilla third-person clip `path`, parsed, when it is a whole pose (or WPNAssemblyPose) on the human
        third-person skeleton with a left-hand target track, else None."""
        key = path.lower()
        header = self.header(path)
        anim = parse_fo4_animation(self.archives.read('meshes\\' + key)) \
            if header is not None and (header.blend_hint == NORMAL or key.endswith(ASSEMBLY.lower() + '.hkx')) \
            else None
        ok = anim is not None and full_tracks(anim, self.third.names) and anim.tracks[self.third.index[IK_LEFT]].rotations
        return anim if ok else None

    def _with_targets(self, gun: Gun, edid: str, entry: dict, made: dict, ours: 'tuple | None' = None) -> dict:
        """Third-person `entry` searching, first, the gun's own folder (`ours`: (folder, its clip names lower
        case) or None), and before each folder it plays a replaced clip from, FNV gun `edid`'s copy of it
        (gun_folder): its strides and poses (_stood_in, _posed); `entry` unchanged with none. `made`: {vanilla clip
        path, lower case: our folder or None}, shared by a gun's entries.
        See: docs/fork/fo4_gun_animation.md#third-person-ik
        """
        files = self._resolved(entry)
        resolved = self.clip_paths(files)
        mine = {name: ours[0] for name in ours[1] if name in resolved} if ours else {}
        pose = resolved.get(ASSEMBLY.lower())
        for name, path in resolved.items():
            key = path.lower()
            if name in mine or key in made or (INJURED in key and name in gun.stances):
                continue
            if name in gun.stances:
                made[key] = self._stood_in(gun, edid, name, path)
            elif pose and gun.pose and (name == ASSEMBLY.lower() or name in (*SLAVES, *THROWS)):
                made[key] = self._posed(gun, edid, name, path, pose)
        moved = {**{n: made[p.lower()] for n, p in resolved.items() if n not in mine and made.get(p.lower())}, **mine}
        if not moved:
            return entry
        carried, paths = {folder.lower() for folder in moved.values()}, []
        for folder in entry['paths']:
            copied = gun_folder(edid, folder)
            paths += [copied, folder] if copied.lower() in carried else [folder]
        paths = with_folder(paths, ours[0]) if mine else paths
        self._anim_text(entry, paths, files, moved)
        return dict(entry, paths=paths)

    def _posed(self, gun: Gun, edid: str, name: str, path: str, pose: str) -> 'str | None':
        """Write vanilla clip `path` (`name`: WPNAssemblyPose, or a clip the graph plays in its place) holding our
        gun (GunPose), its left target found from WPNAssemblyPose `pose`; its folder, None on another skeleton.
        See: docs/fork/fo4_gun_animation.md#assembly
        """
        anim, held = self._third_anim(path), self._third_anim(pose)
        if anim is None or held is None:
            return None
        put = gun.pose.put_on_throw if name in THROWS else gun.pose.put_on
        put(anim, gun.pose.target(held, self.third), self.third)
        folder = gun_folder(edid, path.rsplit('\\', 1)[0])
        self._write_clip(folder, path, anim)
        return folder

    def _stance(self, gun: Gun, kf: Path):
        """FNV aim clip `kf`'s first pose holding the gun on FO4's skeleton, posed once per gun."""
        if kf not in gun.posed:
            rig, (held, _, _, _, gap, grip, vanilla_left) = self.rig(VIEWS[1]), gun.rules
            clip = slice_clip(decoded_clip(str(kf))[0], 0.0, 1 / 30, hold=True)
            moved = rig.retarget(clip)
            gun.anchor, gun.reach = None, left_reach(rig, gun, clip, gap)
            weights = np.ones(len(clip.times)) if vanilla_left or gun.reach is not None else None
            finish(rig, gun, clip, moved, held, None, (grip[0] if vanilla_left else None, weights, grip[1]))
            gun.posed[kf] = moved
        return gun.posed[kf]

    def _stood_in(self, gun: Gun, edid: str, name: str, path: str) -> 'str | None':
        """Write FNV's aim (gun.stances) on the legs of vanilla clip `path`, for that clip; its folder, None when
        the clip is no whole pose on the human skeleton.
        See: docs/fork/fo4_gun_animation.md#third-person-clips
        """
        rig, anim = self.rig(VIEWS[1]), self._third_anim(path)
        if not gun.rules or anim is None or as_decoded(anim, rig.dst.names) is None:
            return None
        moved = stride(self._stance(gun, gun.stances[name]), float(anim.duration))
        fill_from(moved, anim, rig)
        walk_legs(moved, anim, rig.dst)
        continuous(moved)
        made = clip_to_animation_data(moved, rig.dst.names, rig.pose, [(a.time, a.text) for a in anim.annotations])
        made.bone_names = [''] * len(rig.dst.names)
        folder = gun_folder(edid, path.rsplit('\\', 1)[0])
        self._write_clip(folder, path, made)
        return folder

    @staticmethod
    def _hold_rules(rig: Rig, gun: Gun, aim: Path, template, grip: tuple, one_handed: bool) -> tuple:
        """(off_screen, first person only: clips start at vanilla's hold, kept on `gun`; left_reach's gap; the left
        grip, carried onto our handle for a moved gun (handle_grip), in third person onto a shorter gun (onto); whether
        the left hand takes it)."""
        vanilla_left = grip[0] is not None and one_handed
        moving = rig.view.camera is not None and not vanilla_left and template is not None and off_screen(rig, gun, aim)
        gun.moved |= moving
        if moving and grip[0] is not None:
            grip = (handle_grip(rig, gun, template, grip[0], aim), grip[1])
            vanilla_left = grip[0] is not None
        gap = grip_gap(template, rig, gun.points(1))
        if vanilla_left and rig.view.camera is None:
            grip = (moved_by(grip[0], onto(gun.points(0), vanilla_finger(template, rig), gap)), grip[1])
        gap = None if vanilla_left else gap
        return moving, gap, grip, vanilla_left

    def _view(self, view: View, cls: str, names: dict, gun: Gun, folder: str, files: list, events: dict) -> tuple:
        """Write one view's clips into `folder`, each with the events of the vanilla clip `events` resolves its
        name to; ({FO4 clip: FNV stem}, the iron sights' camera lift). First person also writes the carried and
        neutral clips; third person leaves vanilla's additive layers (NPCs aim with them)."""
        rig = self.rig(view)
        resolved = self.clip_paths(files)
        kf_dir = self.export_meshes / view.fnv
        bolt = next((p[2] for b, p in gun.parts.items() if b == 'WeaponBolt'), None)
        template = self._template_anim(resolved, view.perspective)
        out, lift, grip = {}, None, left_grip(template, rig) or (None, {})
        rules = (self._held(template, rig), template, bolt,
                 *self._hold_rules(rig, gun, kf_file(kf_dir, f'{cls}aim'), template, grip, cls == ONE_HANDED))
        if gun.moved and not view.camera and template is not None:
            gun.pose = heavy_pose(rig, gun, template, rules[0], kf_file(kf_dir, f'{cls}aim'))
            return {}, None
        for clip_name, stem, piece in planned(kf_dir, cls, names, view.perspective):
            if clip_name.lower() not in resolved or (piece == 'loop' and not names['auto']):
                continue
            kf = kf_file(kf_dir, stem)
            if piece == 'stride':
                gun.stances.update({clip_name: kf} if kf.is_file() else {})
                out.update({clip_name: f'{stem} (stride)'} if kf.is_file() else {})
                continue
            made = self._clip(rig, gun, kf, (clip_name, piece), rules, (folder, resolved, events))
            if made is None:
                continue
            out[clip_name] = stem + (f' ({piece})' if piece else '')
            if clip_name == 'WPNIdleSighted' and (stem.endswith(SIGHTED) or not gun.eye_made):
                lift = gun.sight_lift(rig, *made)
            if clip_name == HELD_POSE and view.camera:
                gun.left = left_targets(rig, made[1], left_grip(template, rig))
            if clip_name == HELD_POSE and not view.camera:
                fingers = [b for b in rig.dst.names if b.startswith(LEFT_FINGER)]
                gun.pose, gun.rules = GunPose.of(made[1], [WEAPON, *gun.parts, *fingers], rig.dst), rules
        if view.camera and gun.left is not None:
            out.update(self._carried(rig, resolved, folder, out, gun.left))
        if view.camera:
            out.update(self._neutral_layers(rig, resolved, folder, out))
        return out, lift

    def _clip(self, rig: Rig, gun: Gun, kf: Path, planned_as: tuple, rules: tuple, into: tuple) -> 'tuple | None':
        """Write FNV clip `kf` as FO4 clip `planned_as` (name, PLAN piece) into `into` (folder, the template's
        resolved clips, the event clips), held by `rules` (held, template, bolt, then _hold_rules'); (the cut FNV
        clip, it retargeted), None when there is nothing to write. One ON_LEGS stands on vanilla's (walk_legs)."""
        (clip_name, piece), (folder, resolved, events) = planned_as, into
        held, template, bolt, moving, gap, grip, vanilla_left = rules
        if not kf.is_file():
            return None
        clip = decoded_clip(str(kf))[0]
        vanilla, length, anim = self._vanilla(events[clip_name.lower()])
        clip = cut_piece(clip, piece, length, bolt_start(clip, bolt) if BOLT_CLIP.lower() in resolved else None)
        if clip is None:
            return None
        self.heard.update(filter(None, (heard(k) for _, k in clip.text_keys)))
        moved = rig.retarget(clip)
        gun.anchor = anchor_for(rig, gun, clip, moved, anim or template) if moving else \
            centered(rig, gun, clip, moved) if kf.stem.lower().endswith(SIGHTED) else None
        gun.reach = left_reach(rig, gun, clip, gap)
        weights = grip_weights(clip_name, len(clip.times)) if vanilla_left or gun.reach is not None else None
        finish(rig, gun, clip, moved, held, anim or template, (grip[0] if vanilla_left else None, weights, grip[1]))
        if clip_name.startswith(ON_LEGS) and as_decoded(anim, rig.dst.names) is not None:
            walk_legs(moved, anim, rig.dst)
            continuous(moved)
        keys = [] if clip_name.lower() in SLAVES else clip.text_keys
        made = clip_to_animation_data(moved, rig.dst.names, rig.pose, annotations(vanilla, length, keys, float(clip.duration)))
        made.bone_names = [''] * len(rig.dst.names)
        self._write_clip(folder, resolved[clip_name.lower()], made)
        return clip, moved

    def _carried(self, rig: Rig, resolved: dict, folder: str, written: dict, left: tuple) -> dict:
        """Write in `folder` a copy of each whole-pose clip of the template's (`resolved`) not `written` and not
        paired whose left hand holds vanilla's grip at some frame (sprint, jump landing, bash, grenade throw), the
        hand carried onto our gun (carried_left, `left`: Gun.left), events kept: first person has no hand IK, so
        these held FO4's grip on the template's gun beside ours; {clip name: CARRIED}.
        See: docs/fork/fo4_gun_animation.md#fall-through
        """
        mine, out = {name.lower() for name in written}, {}
        for name, path in resolved.items():
            if name in mine or path.lower().rsplit('\\', 2)[-2] == PAIRED:
                continue
            header = self.header(path)
            if header is None or header.blend_hint != NORMAL:
                continue
            events, _, anim = self._vanilla(path)
            clip = as_decoded(anim, rig.dst.names)
            if clip is None or not carried_left(rig, clip, left):
                continue
            made = clip_to_animation_data(clip, rig.dst.names, rig.pose, events)
            made.bone_names = [''] * len(rig.dst.names)
            out[self._write_clip(folder, path, made).stem] = CARRIED
        return out

    def _anim_text(self, entry: dict, paths: list, files: list, moved: dict) -> None:
        """Each of the template entry's AnimTextData files again under the id of its new folder list `paths`, each
        clip in `moved` ({clip name, lower case: folder}) pointed at its folder."""
        high = crc('|'.join(paths))
        out_dir = self.data_dir / 'Meshes' / 'AnimTextData' / 'AnimationFileData'
        out_dir.mkdir(parents=True, exist_ok=True)
        for fid, lines in files:
            new_id = high << 32 | fid & 0xFFFFFFFF
            body = lines[:2] + [str(new_id)] + lines[3:4] + [
                f'{moved[line.rsplit(chr(92), 1)[-1].lower()[:-4]]}\\{line.rsplit(chr(92), 1)[-1]}'
                if line.rsplit('\\', 1)[-1].lower()[:-4] in moved else line for line in lines[4:]]
            (out_dir / f'{new_id}.txt').write_bytes(('\r\n'.join(body) + '\r\n').encode('cp1252'))
            self.written.append(out_dir / f'{new_id}.txt')

    def _write_clip(self, folder: str, vanilla: str, anim) -> Path:
        """Write `anim` into `folder` under vanilla clip path `vanilla`'s file name, recorded (_recorded); the path."""
        path = self.data_dir / 'Meshes' / folder / vanilla.rsplit('\\', 1)[-1]
        path.parent.mkdir(parents=True, exist_ok=True)
        write_fo4_animation(str(path), anim)
        self.written.append(path)
        return path

    def race(self, edid: str, own=None) -> 'list | None':
        """The additive race's subrecords holding every converted gun's entries, or only those targeting a keyword
        `own` accepts (None without any): DLC06's additive head filled from HumanRaceSubGraphData, SADD on it, then
        the entries."""
        added = [e for e in self.added if own is None or any(own(k) for k in e['target'])]
        if not added:
            return None
        seen, head = {}, []
        for sig in HEAD:
            k = seen[sig] = seen.get(sig, -1) + 1
            body = [b for s, b in self.race_subs if s == sig.encode()][k] if sig != 'EDID' else (edid + '\0').encode()
            head.append((sig.encode(), body))
        out = head + [(b'SADD', struct.pack('<I', HUMAN_SUBGRAPHS))]
        for entry in added:
            out += entry_subrecords(entry)
        return out
