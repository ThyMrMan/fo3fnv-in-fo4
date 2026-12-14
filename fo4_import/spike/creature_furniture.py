"""FNV creature furniture (slot 22 markers a creature's idle names) and that creature's other idles, played by a
vanilla creature standing in for it.

FO3's Liberty Prime walks out of its own furniture markers (the cliff it climbs down). Fallout 4's Prime does the same
with single-play furniture: a keyword, the SingleAnimFurniture graph and one clip, Activate. FNV's clip is retargeted
onto the stand-in's skeleton (CREATURES' bones, feet kept where FNV's are), and an additive race on the stand-in's race
maps the furniture's own keyword to it. Idles its script plays are dynamic idles on the stand-in's graph
(idles.py), converted the same way.

See: docs/fork/fo4_pipeline.md#creature-furniture
"""

import pickle
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from asset_convert.havok.clip_retarget import (Skeleton, compose, mat_to_quat_wxyz, quat_wxyz_to_mat, retarget_clip,
                                               rotation_between)
from asset_convert.havok.hkx_anim import clip_to_animation_data
from asset_convert.havok.kf_decode import BoneTrack
from external.pynifly_hkx.anim_fo4 import parse_fo4_skeleton, write_fo4_animation
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.anim_props import DRAW, DRAW_DELAY, LOAD, UNEQUIP
from fo4_import.havok.anim_text import entry_files_listed
from fo4_import.havok.gun_anim_text import ANIM_TEXT, entry_id
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS
from fo4_import.havok.human_clip import SOUND_KEY, TRACK_NAME, UNIT_SCALE, matching_pose, rooted
from fo4_import.havok.kf_cache import decoded
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.export_index import asset_root, export_file, export_records
from fo4_import.pipeline.work_cache import cached
from fo4_import.rig.assets import patch_motion
from fo4_import.spike import records as R
from fo4_import.spike.furniture import furniture_idles
from fo4_import.spike.mutant_subgraphs import additive_race
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: The graph vanilla's single-play furniture names (LibertyPrimeStepUp), its one clip, and its entries' SRAF.
GRAPH, CLIP = 'Actors\\Character\\Behaviors\\SingleAnimFurniture.hkx', 'Activate.hkx'
ENTRY = b'\x02\x00\x00\x00'
#: derive_formid site (keys: EditorIDs); the race's EditorID; the poses' folder under the stand-in's animations.
SITE, RACE_EDID, FOLDER = 'FNV creature furniture', 'FNV_CreatureFurnitureSubGraphDataAdditive', 'Furniture'
ANIMATIONS = 'Fallout4 - Animations.ba2'


@dataclass(frozen=True)
class StandIn:
    """A vanilla creature FNV's plays as: its race, animation folder and skeleton (under Meshes), {FNV bone: its bone},
    {FNV bone: the FNV bone its part runs to}, {its bone: the mapped bone whose turn it takes}, the bone that carries
    the body, [(its bone, the bone it points at)], both ways, and its behavior graph, (once, looped) idle events and
    {FNV ANIO model: its own ANIO}."""
    race: int
    folder: str
    skeleton: str
    bones: dict
    ends: dict
    twins: dict
    com: str
    rods: tuple
    graph: str
    events: tuple
    props: dict


def _prime_side(side: str) -> tuple:
    """(bones, part ends, twins) of one side of Liberty Prime."""
    fnv, arm, leg = f'Bip01 {side} ', f'{side}Arm_', f'{side}Leg_'
    bones = {fnv + 'Thigh': leg + 'Thigh', fnv + 'Calf': leg + 'Knee', fnv + 'Foot': leg + 'Ankle',
             fnv + 'UpperArm': arm + ('Shoulder' if side == 'R' else 'ShoulderTwist'), fnv + 'Forearm': arm + 'Elbow',
             fnv + 'Hand': arm + 'Wrist', fnv + 'Finger0': arm + 'Thumb1', fnv + 'Finger01': arm + 'Thumb2'}
    for n, finger in ((1, 'Index'), (2, 'Mid'), (3, 'Pinky')):
        bones |= {f'{fnv}Finger{n}{joint or ""}': f'{arm}{finger}{joint + 1}' for joint in range(3)}
    ends = {fnv + a: fnv + b for a, b in (('Thigh', 'Calf'), ('Calf', 'Foot'), ('UpperArm', 'Forearm'), ('Forearm', 'Hand'))}
    twins = {leg + 'ShinComp': leg + 'Knee', leg + 'HipPlate': leg + 'Thigh'}
    return bones, ends, twins | ({arm + 'Shoulder': arm + 'ShoulderTwist'} if side == 'L' else {})


def _prime_rods() -> tuple:
    """Liberty Prime's pistons, each with its other half."""
    out = [(f'{s}{limb}_{{}}_Piston', 'Up', 'Low') for s in 'RL' for limb in ('Thigh_R', 'Thigh_F', 'Tricep', 'Bicep')]
    out += [(f'{s}Chest_{side}_{{}}_Pivot', 'Up', 'Low') for s in 'RL' for side in ('F_Out', 'F_In', 'R_Out', 'R_In')]
    out += [(f'{s}{{}}_{side}_Piston', 'Shin', 'Ankle') for s in 'RL' for side in ('In', 'Out')]
    return tuple((name.format(a), name.format(b)) for name, a, b in out)


def _prime() -> StandIn:
    """Fallout 4's Liberty Prime (LibertyPrimeRace)."""
    (lb, le, lt), (rb, re, rt) = _prime_side('L'), _prime_side('R')
    trunk = {'Bip01 Pelvis': 'COM', 'Bip01 Spine': 'Spine1', 'Bip01 Spine3': 'Chest', 'Bip01 Neck': 'Neck',
             'Bip01 Head': 'Head'}
    up = {'Bip01 Spine': 'Bip01 Spine3', 'Bip01 Spine3': 'Bip01 Neck', 'Bip01 Neck': 'Bip01 Head'}
    return StandIn(0x108019, 'Actors\\LibertyPrime\\Animations',
                   'meshes\\actors\\libertyprime\\characterassets\\skeleton.hkx', {**trunk, **lb, **rb},
                   {**up, **le, **re}, {**lt, **rt}, 'COM', _prime_rods(),
                   'Actors\\LibertyPrime\\Behaviors\\LibertyPrimeRootBehavior.hkx', ('dyn_Activation',) * 2,
                   {'dlc03\\animobjects\\dlc03primescaneffectsanimobject.nif': 'LibertyPrimeAnimObject'})


#: FNV skeleton folder (lower case, under meshes) -> the vanilla creature that plays its furniture.
CREATURES = {'creatures\\libertyprime': _prime()}
#: FNV legs, solved so each foot stays where FNV's is.
LEGS = tuple(tuple(f'Bip01 {side} {bone}' for bone in ('Thigh', 'Calf', 'Foot')) for side in 'LR')


class CreatureFurniture:
    """The build's creature furniture: `keyword` hands one out, `write` converts its clip and writes its records."""

    def __init__(self, builder, export_dir: Path):
        """Furniture of `export_dir`'s creature idles for `builder`."""
        self.builder, self.export_dir, self.meshes = builder, export_dir, asset_root(export_dir, 'meshes')
        self.plugin, self.used, self.groups = plugin_stem(export_dir), {}, None

    def keyword(self, furniture: int) -> 'str | None':
        """The keyword EditorID of FNV `furniture` (FormID) a CREATURES creature plays an idle on; None for others."""
        found = self._idle(furniture)
        if found is None:
            return None
        name = found['EditorID'] + (f'_{self.plugin}' if self.builder.built else '')
        edid = f'FNV_AnimFurn{name}'
        self.builder.keywords[edid] = self.builder.writer.derive_formid(SITE, edid)
        self.used[edid] = found
        return edid

    def _idle(self, furniture: int) -> 'dict | None':
        """The idle a CREATURES creature plays on `furniture`."""
        idles = self.builder.idles
        if idles is None:
            return None
        self.groups = self.groups if self.groups is not None else furniture_idles(list(idles.records.values()))
        named = [idles.records[idles.names[g.lower()]] for g in self.groups.get(f'{furniture:08X}', ()) if g]
        return next((r for r in named if stand_in(r) and self._clip(r).is_file()), None)

    def _clip(self, rec: dict) -> Path:
        """FNV IDLE `rec`'s clip."""
        return export_file(self.export_dir, 'meshes', rec['Model.MODL'].lower())

    def write(self, data_dir: Path) -> None:
        """Convert each handed-out furniture's clip into `data_dir`, and write its keyword, its entry's list of files
        and, per stand-in, the race mapping them."""
        builder, entries = self.builder, {}
        for edid, rec in sorted(self.used.items()):
            actor = stand_in(rec)
            folder = f'{actor.folder}\\{FOLDER}\\{edid}'
            convert(builder, self.export_dir, rec, data_dir / 'Meshes' / folder / CLIP)
            keyword = builder.keywords[edid]
            builder.writer.add_record('KYWD', R.pack_kywd(keyword, edid, 0))
            entries.setdefault(actor.race, []).append(
                {'actor': [], 'graph': GRAPH, 'paths': [folder], 'target': [keyword], 'flags': ENTRY})
            entry = entry_id([folder], GRAPH)
            write_new(data_dir / ANIM_TEXT / 'AnimationFileData' / f'{entry}.txt',
                      entry_files_listed(entry, [f'{folder}\\{CLIP}']))
            builder.counts['creature furniture (own clip)'] += 1
        human = next(list(subrecords(r.body)) for r, _ in walk(builder.fo4, b'RACE')
                     if r.form_id == HUMAN_SUBGRAPHS) if entries else []
        for race, added in sorted(entries.items()):
            edid = f'{RACE_EDID}_{race:06X}' + (f'_{self.plugin}' if builder.built else '')
            subs = additive_race(edid, human, added, race)
            builder.writer.add_record('RACE', pack_fo4_record(
                'RACE', builder.writer.derive_formid(SITE, edid), 0,
                b''.join(pack_subrecord(s.decode(), b) for s, b in subs)))


def convert(builder, export_dir: Path, rec: dict, out: Path, travels: bool = False) -> None:
    """FNV IDLE `rec`'s clip of `export_dir` on its stand-in's skeleton, its `Sound:` keys and props as `builder`'s
    events, written to `out`, with root motion when it `travels`; work-cached."""
    actor, kf = stand_in(rec), export_file(export_dir, 'meshes', rec['Model.MODL'].lower())
    skeleton = Archives(FALLOUT4_DIR / 'Data', ANIMATIONS).read(actor.skeleton)
    fnv = export_file(export_dir, 'meshes', folder_of(rec), 'skeleton.nif')
    clip = decoded(str(kf))[0]
    clip, motion = rooted(clip) if travels else (clip, None)
    events = [(t, event) for t, edid in sounds_of(clip.text_keys) if (event := builder.creatures.sounds.named(edid))]
    events += prop_events(rec, export_records(export_dir, 'ANIO'), actor, float(clip.duration))
    inputs = (kf.read_bytes(), skeleton, fnv.read_bytes(), pickle.dumps((actor, events, motion), protocol=5))
    write_new(out, cached('creature_pose', __name__, inputs,
                          lambda: _converted(clip, actor, skeleton, fnv, events, motion, out)))


def folder_of(rec: dict) -> str:
    """The FNV skeleton folder of IDLE `rec`'s clip (lower case, under meshes)."""
    return '\\'.join(rec.get('Model.MODL', '').lower().replace('/', '\\').split('\\')[:2])


def stand_in(rec: dict) -> 'StandIn | None':
    """The CREATURES stand-in playing IDLE `rec`'s clip; None for no clip of one."""
    return CREATURES.get(folder_of(rec)) if rec.get('Model.MODL', '').lower().endswith('.kf') else None


def sounds_of(text_keys) -> list:
    """[(seconds, SOUN EditorID)] of a clip's `Sound:` keys, one key line each."""
    lines = [(float(t), line.partition(':')) for t, text in text_keys for line in text.splitlines()]
    return [(t, name.strip()) for t, (kind, _, name) in lines if kind.strip().lower() == SOUND_KEY]


def prop_events(rec: dict, anios, actor: StandIn, duration: float) -> list:
    """[(seconds, event)] showing `actor`'s own prop for IDLE `rec`'s one of `anios`."""
    models = [a.get('Model.MODL', '').lower() for a in anios if a.get('DATA.Idle') == rec['FormID']]
    names = [actor.props[model] for model in models if model in actor.props]
    return [e for n in names for e in ((0.0, LOAD + n), (DRAW_DELAY, DRAW + n), (duration, UNEQUIP))]


def fo4_skeleton(raw: bytes) -> tuple:
    """(Skeleton, {bone: rest translation, rotation wxyz, scale}) of skeleton.hkx bytes `raw`."""
    found = parse_fo4_skeleton(raw)
    pose = {b: (tuple(p.translation), (p.rotation[3], *p.rotation[:3]), UNIT_SCALE)
            for b, p in zip(found.bones, found.reference_pose)}
    local = [compose(t, quat_wxyz_to_mat(q), s) for t, q, s in pose.values()]
    return Skeleton(found.bones, found.parents, local), pose


def moved_clip(clip, actor: StandIn, fo4: Skeleton, fnv: Skeleton):
    """Decoded FNV `clip` on stand-in `actor`'s skeleton: its feet where FNV's are, lowered by how much higher FNV's
    ankle rests, its twins and rods (StandIn) following."""
    deltas = matching_pose(fnv, fo4, actor.bones, actor.ends, {})
    moved = retarget_clip(clip, fnv, fo4, actor.bones, deltas, translated=(actor.com,), ik_chains=LEGS)
    ankle = LEGS[0][-1]
    drop = fnv.world[fnv.index[ankle]][3, 2] - fo4.world[fo4.index[actor.bones[ankle]]][3, 2]
    com = next(t for t in moved.tracks if t.bone == actor.com)
    com.translations = com.translations - (0.0, 0.0, drop)
    turns = {b: np.empty((len(clip.times), 4)) for b in (*actor.twins, *(b for rod in actor.rods for b in rod))}
    for f in range(len(clip.times)):
        for bone, turn in _followers(actor, fo4, posed(moved, fo4, f)).items():
            turns[bone][f] = turn
    return replace(moved, tracks=moved.tracks + [BoneTrack(bone=b, rotations=_smooth(q)) for b, q in turns.items()])


def posed(clip, skeleton: Skeleton, frame: int) -> np.ndarray:
    """`skeleton`'s local matrices at `frame` of `clip`, rest where it has no track."""
    local = skeleton.local.copy()
    for track in clip.tracks:
        i = skeleton.index[track.bone]
        at = local[i][3, :3] if track.translations is None else track.translations[frame]
        local[i] = compose(at, quat_wxyz_to_mat(track.rotations[frame]), UNIT_SCALE)
    return local


def _followers(actor: StandIn, fo4: Skeleton, local: np.ndarray) -> dict:
    """{bone: local rotation wxyz} of `actor`'s twins, each turned from rest as its leader, and rods, each pointing
    at its partner as at rest, over the pose `local`."""
    world, out = fo4.fk(local), {}
    for bone, leader in actor.twins.items():
        i, k = fo4.index[bone], fo4.index[leader]
        turn = fo4.world[i][:3, :3] @ np.linalg.inv(fo4.world[k][:3, :3]) @ world[k][:3, :3]
        local[i][:3, :3] = turn @ np.linalg.inv(world[fo4.parents[i]][:3, :3])
        out[bone] = mat_to_quat_wxyz(local[i][:3, :3])
    world = fo4.fk(local)
    for bone, end in ((a, b) for rod in actor.rods for a, b in (rod, rod[::-1])):
        i, k = fo4.index[bone], fo4.index[end]
        rest = (fo4.world[k][3, :3] - fo4.world[i][3, :3]) @ np.linalg.inv(fo4.world[i][:3, :3])
        turn = rotation_between(rest @ world[i][:3, :3], world[k][3, :3] - world[i][3, :3], np.array([0.0, 0.0, 1.0]))
        out[bone] = mat_to_quat_wxyz(world[i][:3, :3] @ turn @ np.linalg.inv(world[fo4.parents[i]][:3, :3]))
    return out


def _smooth(turns: np.ndarray) -> np.ndarray:
    """Quaternions `turns` kept to one hemisphere frame by frame."""
    for k in range(1, len(turns)):
        if np.dot(turns[k], turns[k - 1]) < 0:
            turns[k] = -turns[k]
    return turns


def _converted(clip, actor: StandIn, skeleton: bytes, fnv: Path, events: list, motion, out: Path) -> bytes:
    """moved_clip() with `events` and root `motion` samples (None: none) written to `out`; its bytes."""
    fo4, pose = fo4_skeleton(skeleton)
    moved = moved_clip(clip, actor, fo4, Skeleton.from_nif(str(fnv)))
    anim = clip_to_animation_data(moved, fo4.names, pose, events)
    anim.bone_names = [TRACK_NAME] * anim.num_tracks
    out.parent.mkdir(parents=True, exist_ok=True)
    write_fo4_animation(str(out), anim)
    if motion:
        patch_motion(out, motion)
    return out.read_bytes()
