"""FNV human .kf clips as Fallout 4 .hkx animations on FO4's human skeleton.

A clip is decoded (kf_decode), retargeted from FNV's Bip01 skeleton onto FO4's
skeleton.hkx (clip_retarget: each mapped FO4 bone repeats its FNV bone's world
rotation change from a pose of FNV's skeleton matching FO4's rest pose; COM
takes the pelvis's translation change) and written as a Havok 2014
spline-compressed clip with one track per FO4 bone (anim_fo4). The matching
pose turns each FNV limb, spine and finger part onto the direction of the FO4
part it maps to (PART_ENDS); a bone without a part takes its leader's turn.
`seated` says whether a clip starts seated, which no FO4 route plays yet.

See: docs/fork/fo4_idles.md#clips
"""

import math
import pickle
from dataclasses import replace
from pathlib import Path

import numpy as np

from asset_convert.havok.clip_retarget import (Skeleton, compose, quat_wxyz_to_mat, retarget_clip, world_positions)
from asset_convert.havok.hkx_anim import clip_to_animation_data
from asset_convert.havok.kf_decode import ACCUM_ROOT_BONES
from asset_convert.havok.pose_arrays import across, turns_between
from external.pynifly_hkx.anim_fo4 import parse_fo4_skeleton, write_fo4_animation
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok.anim_props import DRAW, DRAW_DELAY, LOAD, UNEQUIP
from fo4_import.havok.kf_cache import HOLD, decoded, over
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.work_cache import cached
from fo4_import.rig.assets import patch_motion

FO4_SKELETON = 'meshes\\actors\\character\\characterassets\\skeleton.hkx'
FNV_SKELETON = 'characters\\_male\\skeleton.nif'
#: FO4 bone carrying the body's height and facing, which takes the FNV pelvis's translation.
COM = 'COM'
#: Engine events vanilla's dynamic idles carry at their start and end (Hancock_PlayingKnife.hkx).
HEAD_TRACKING = ('HeadTrackingOff', 'HeadTrackingOn')
#: Every track's scale: vanilla clips carry none (skeleton.hkx's are off 1 by up to 4e-5, which would write a channel).
UNIT_SCALE = 1.0
#: The kinds of FNV text key (lower case) that play a sound (`Sound: <EditorID>`) and end a clip's (`Enum: StopSounds`).
SOUND_KEY, STOP_KEY = 'sound', ('enum', 'stopsounds')
#: The annotations that play and end a sound descriptor, by its EditorID.
PLAY, STOP = 'SoundPlay.', 'SoundStop.'
#: Every annotation track's name: vanilla leaves them blank (all 1,500 clips surveyed in fo4_idles.md#encoder-test).
TRACK_NAME = ''
#: FNV text keys (lower case) bounding the section an idle's loop count repeats.
LOOP_KEYS = ('startloop', 'endloop')
#: HumanClips.write's `loops` for an idle FNV loops forever: its loop section fills the clip to HOLD_SECONDS (filled).
FOREVER_LOOPS = -1
#: Seconds a forever idle's clip lasts, as Fallout 4 loops a clip whole (fo4_idles.md#forever-hold).
HOLD_SECONDS = 60.0
#: The pieces of a held idle's clip: up to its loop section, the section, and from its end.
ENTER, HELD, EXIT = 'enter', 'held', 'exit'
#: FNV arms bent in a furniture pose so the hands keep FNV's place on the furniture (retarget_clip's ik_chains).
ARMS = tuple(tuple(f'Bip01 {side} {bone}' for bone in ('UpperArm', 'Forearm', 'Hand')) for side in 'LR')
#: FNV legs bent below the knee in a kneeling pose so the toes keep FNV's place on the ground.
LEGS = tuple(tuple(f'Bip01 {side} {bone}' for bone in ('Calf', 'Foot', 'Toe0')) for side in 'LR')
#: The bone an FNV clip that moves its actor turns it by.
TURNED = 'Bip01 NonAccum'
#: A seated first frame: each thigh's drop over its length below [0], the pelvis below [1] of its rest height.
SEATED = (0.5, 0.75)
#: FNV finger chain (Bip01 <side> ...) -> FO4 finger number, thumb first.
FINGERS = {'Thumb1': 1, 'Finger1': 2, 'Finger2': 3, 'Finger3': 4, 'Finger4': 5}


def _side_bones(side: str) -> dict:
    """FNV -> FO4 bones of one side's leg, arm and fingers."""
    fnv, fo4 = f'Bip01 {side} ', side
    out = {fnv + 'Thigh': fo4 + 'Leg_Thigh', fnv + 'Calf': fo4 + 'Leg_Calf', fnv + 'Foot': fo4 + 'Leg_Foot',
           fnv + 'Toe0': fo4 + 'Leg_Toe1', fnv + 'Clavicle': fo4 + 'Arm_Collarbone',
           fnv + 'UpperArm': fo4 + 'Arm_UpperArm', fnv + 'Forearm': fo4 + 'Arm_ForeArm1', fnv + 'Hand': fo4 + 'Arm_Hand'}
    for chain, n in FINGERS.items():
        for joint in range(3):
            out[fnv + chain + ('', '1', '2')[joint]] = f'{fo4}Arm_Finger{n}{joint + 1}'
    return out


def _side_parts(side: str) -> tuple:
    """({FNV bone: the FNV bone its part runs to}, {FNV bone: the bone whose turn it takes}) of one side."""
    fnv = f'Bip01 {side} '
    chain = ['Thigh', 'Calf', 'Foot', 'Toe0']
    arm = ['Clavicle', 'UpperArm', 'Forearm', 'Hand', 'Finger2']
    ends = {fnv + a: fnv + b for limb in (chain, arm) for a, b in zip(limb, limb[1:])}
    follow = {fnv + 'Toe0': fnv + 'Foot'}
    for finger in FINGERS:
        ends.update({fnv + finger: fnv + finger + '1', fnv + finger + '1': fnv + finger + '2'})
        follow[fnv + finger + '2'] = fnv + finger + '1'
    return ends, follow


#: FNV bone -> FO4 skeleton.hkx bone. FNV's pelvis turns the whole body, as FO4's COM does.
BONES = {'Bip01 Pelvis': COM, 'Bip01 Spine': 'Spine1', 'Bip01 Spine1': 'Spine2', 'Bip01 Spine2': 'Chest',
         'Bip01 Neck': 'Neck', 'Bip01 Head': 'Head', **_side_bones('L'), **_side_bones('R')}
#: FNV bone -> the FNV bone its part runs to; FNV bone -> the bone whose turn it takes.
PART_ENDS = {'Bip01 Spine': 'Bip01 Spine1', 'Bip01 Spine1': 'Bip01 Spine2', 'Bip01 Spine2': 'Bip01 Neck',
             'Bip01 Neck': 'Bip01 Head', **_side_parts('L')[0], **_side_parts('R')[0]}
FOLLOW = {'Bip01 Head': 'Bip01 Neck', **_side_parts('L')[1], **_side_parts('R')[1]}


class HumanClips:
    """Converts FNV human clips under an export's meshes; FO4's skeleton is read once."""

    def __init__(self, export_meshes: Path):
        """Clips read from `export_meshes` (the export's meshes folder)."""
        self.meshes = export_meshes
        raw = Archives(FALLOUT4_DIR / 'Data', 'Fallout4 - Animations.ba2').read(FO4_SKELETON)
        self.skeletons = (raw, (export_meshes / FNV_SKELETON).read_bytes())
        fo4 = parse_fo4_skeleton(raw)
        self.pose = {b: (tuple(p.translation), (p.rotation[3], *p.rotation[:3]), UNIT_SCALE)
                     for b, p in zip(fo4.bones, fo4.reference_pose)}
        self.fo4 = Skeleton(fo4.bones, fo4.parents, [compose(t, quat_wxyz_to_mat(q), s) for t, q, s in self.pose.values()])
        self.fnv = Skeleton.from_nif(str(export_meshes / FNV_SKELETON))
        self.deltas = matching_pose(self.fnv, self.fo4)

    def heard(self, kf: str, sound, running=()) -> list:
        """sound_events() of FNV clip `kf`."""
        return sound_events(decoded(str(self.meshes / kf))[0].text_keys, sound, running)

    def write(self, kf: str, out: Path, props=(), loops: int = 0, travels: bool = False, sounds=()) -> None:
        """_converted() of FNV clip `kf` written to `out`; work-cached.
        See: docs/fork/fo4_idles.md#clip-cache
        """
        played = (tuple(props), loops, travels, tuple(sounds))
        inputs = ((self.meshes / kf).read_bytes(), pickle.dumps(played, protocol=5), *self.skeletons)
        write_new(out, cached('human_clip', __name__, inputs, lambda: self._converted(kf, out, *played)))

    def _converted(self, kf: str, out: Path, props: tuple, loops: int, travels: bool, sounds: tuple) -> bytes:
        """The FO4 clip of FNV clip `kf` (under meshes) showing `props` and playing `sounds` (heard), its loop section
        (loop_section) played `loops` times when over 1, its travel moving the actor when it `travels`, written to
        `out`; its bytes.
        See: docs/fork/fo4_idles.md#travel
        """
        clip = decoded(str(self.meshes / kf))[0]
        clip, motion = rooted(clip, False) if travels else (leaning(clip), None)
        moved = retarget_clip(clip, self.fnv, self.fo4, BONES, self.deltas, translated=(COM,))
        events = [(0.0, HEAD_TRACKING[0]), (float(clip.duration), HEAD_TRACKING[1])]
        for prop in props:
            events += prop.events(clip.text_keys, float(clip.duration))
            moved.tracks.append(prop.track(clip, self.fnv))
        repeat = looped(clip, filled(clip) if loops == FOREVER_LOOPS else loops)
        self._save(moved, spread(events, repeat) + each_time(sounds, repeat), out, repeat, motion)
        return out.read_bytes()

    def write_pose(self, source, out: Path, sound, props=(), held=()) -> None:
        """Convert furniture pose clip `source` (furniture_poses.PoseClip) to `out`: its piece, over the clip below it,
        showing `props` (its pose holding props `held`), its loops played, no head tracking (vanilla's furniture clips
        carry no such events), its sounds played (sound_events by `sound`); work-cached.
        See: docs/fork/fo4_pipeline.md#crucifix
        See: docs/fork/fo4_idles.md#clip-cache
        """
        read = [(self.meshes / kf).read_bytes() for kf in (source.kf, source.under) if kf]
        clip = self.full(source)
        clip = pose_clip(clip if source.moves else leaning(clip), source.piece)
        events = sound_events(clip.text_keys, sound)
        inputs = (*read, pickle.dumps((events, source, tuple(props), tuple(held)), protocol=5), *self.skeletons)
        write_new(out, cached('human_pose', __name__, inputs,
                              lambda: self._posed(clip, events, out, (props, held), source)))

    def full(self, source):
        """PoseClip `source`'s FNV clip, decoded, the bones it leaves alone as its `under` starts."""
        clip = decoded(str(self.meshes / source.kf))[0]
        if source.under:
            over(clip, decoded(str(self.meshes / source.under))[0], HOLD)
        return clip

    def _posed(self, clip, events: list, out: Path, props: tuple, source) -> bytes:
        """Decoded FNV `clip` of pose clip `source` retargeted, the hands where FNV's are (ARMS), and written to `out`
        with `events` and `props` (its, its pose's: piece_events, among), its loops played, the travel of one that
        moves its actor as root motion (rooted); its bytes."""
        clip, motion = rooted(clip) if source.moves else (clip, None)
        shown, held = props
        moved = retarget_clip(clip, self.fnv, self.fo4, BONES, self.deltas, translated=(COM,),
                              ik_chains=ARMS + (LEGS if source.kneels else ()))
        own, repeat = [], looped(clip, source.loops)
        for prop in shown:
            own += piece_events(prop.events(clip.text_keys, float(clip.duration)), source.piece)
            moved.tracks.append(prop.track(clip, self.fnv))
        own = spread(own, repeat)
        if held and {p.name for p in held} == {p.name for p in shown}:
            own = [e for e in own if not is_prop(e[1])]
        elif held:
            own = among(own, held, spread([(float(clip.duration), '')], repeat)[0][0])
        self._save(moved, each_time(events, repeat) + own, out, repeat, motion)
        return out.read_bytes()

    def _save(self, moved, events: list, out: Path, repeat: tuple = None, motion: list = None) -> None:
        """save_clip() of retargeted clip `moved` on the human skeleton."""
        save_clip(moved, (self.fo4.names, self.pose), events, out, repeat, motion)

    def seated(self, kf: str) -> bool:
        """Whether the FNV clip at `kf` starts seated: both thighs near level and the pelvis low (SEATED).

        See: docs/fork/fo4_idles.md#furniture
        """
        world, rest = world_positions(decoded(str(self.meshes / kf))[0], self.fnv, 0), self.fnv.world
        pelvis = self.fnv.index['Bip01 Pelvis']
        drops = []
        for side in 'LR':
            hip, knee = (world[self.fnv.index[f'Bip01 {side} {b}']][3, :3] for b in ('Thigh', 'Calf'))
            drops.append((hip[2] - knee[2]) / np.linalg.norm(knee - hip))
        return max(drops) < SEATED[0] and world[pelvis][3, 2] < SEATED[1] * rest[pelvis][3, 2]


def save_clip(moved, skeleton: tuple, events: list, out: Path, repeat: 'tuple | None', motion: 'list | None') -> None:
    """Write retargeted clip `moved` on `skeleton` (bone names, {bone: rest pose}) with `events` [(time, text)] and root
    `motion` to `out`, its tracks unnamed, a section `repeat` (start, end, times) played that many times (repeated,
    travelled_on)."""
    anim = clip_to_animation_data(moved, *skeleton, events)
    if repeat:
        motion = motion and travelled_on(motion, *repeated_frames(anim, *repeat[:2]), repeat[2])
        anim = repeated(anim, *repeat)
    anim.bone_names = [TRACK_NAME] * anim.num_tracks
    out.parent.mkdir(parents=True, exist_ok=True)
    write_fo4_animation(str(out), anim)
    if motion is not None:
        patch_motion(out, motion)


def loop_section(text_keys, duration: float) -> tuple:
    """(start, end) seconds of a clip's `StartLoop`/`EndLoop` text keys (any case); the whole clip without them.
    See: docs/fork/fo4_idles.md#loop-counts
    """
    keys = {text.strip().lower(): float(t) for t, text in text_keys}
    start, end = keys.get(LOOP_KEYS[0], 0.0), keys.get(LOOP_KEYS[1], duration)
    return (start, end) if end > start else (0.0, duration)


def loops_within(clip) -> bool:
    """Whether a part of `clip` loops, its loop_section()."""
    return loop_section(clip.text_keys, float(clip.duration)) != (0.0, float(clip.duration))


def filled(clip, seconds: float = HOLD_SECONDS) -> int:
    """How often `clip`'s loop section plays so the clip lasts at least `seconds`; once without a section.
    See: docs/fork/fo4_idles.md#forever-hold
    """
    if not loops_within(clip):
        return 1
    start, end = loop_section(clip.text_keys, float(clip.duration))
    return max(1, math.ceil((seconds - float(clip.duration)) / (end - start)) + 1)


def looped(clip, loops: int) -> 'tuple | None':
    """`clip`'s loop section and `loops`, as repeated() takes them; None for one."""
    return (*loop_section(clip.text_keys, float(clip.duration)), loops) if loops > 1 else None


def spread(events: list, repeat: 'tuple | None') -> list:
    """`events` [(time, text)], those after section `repeat` moved past its repeats."""
    start, end, times = repeat or (0.0, float('inf'), 1)
    extra = (times - 1) * (end - start) if repeat else 0.0
    return list(dict.fromkeys((t + extra if t >= end else t, text) for t, text in events))


def each_time(events: list, repeat: 'tuple | None') -> list:
    """`events` [(time, text)], those in `repeat` (start, end, times) every time."""
    start, end, times = repeat or (0.0, 0.0, 1)
    again = [(t + k * (end - start), text) for k in range(1, times) for t, text in events if start <= t < end]
    return sorted(spread(events, repeat) + again) if repeat else list(events)


def sounds_of(text_keys) -> list:
    """[(seconds, SOUN EditorID)] of a clip's sound keys, one key line each; None for the EditorID of a StopSounds."""
    lines = [(float(t), line.partition(':')) for t, text in text_keys for line in text.splitlines()]
    keys = [(t, kind.strip().lower(), name.strip()) for t, (kind, _, name) in lines]
    return [(t, name if kind == SOUND_KEY else None) for t, kind, name in keys
            if name and (kind == SOUND_KEY or (kind, name.split()[0].lower()) == STOP_KEY)]


def sound_events(text_keys, sound, running=()) -> list:
    """[(seconds, annotation)] of a clip's sound keys: each `Sound:` played by `sound(EditorID)` (a PLAY annotation, None
    for no such sound), each StopSounds ending what the clip has started and `running` (PLAY annotations).
    See: docs/fork/fo4_idles.md#sounds
    """
    out, started = [], list(running)
    for t, name in sounds_of(text_keys):
        event = sound(name) if name else None
        if event:
            out.append((t, event))
            started.append(event)
        elif name is None:
            out += [(t, STOP + e.removeprefix(PLAY)) for e in dict.fromkeys(started)]
            started = []
    return out


def piece_ends(text_keys, duration: float, piece: str) -> tuple:
    """(start, end) seconds of a clip's ENTER, HELD or EXIT piece."""
    start, end = loop_section(text_keys, duration)
    return {ENTER: (0.0, start), HELD: (start, end), EXIT: (end, duration)}[piece]


def piece_events(events: list, piece: 'str | None') -> list:
    """A prop's `events` in `piece`: it comes with the enter, leaves with the exit."""
    shown = (LOAD, DRAW) if piece in (HELD, EXIT) else ()
    return [e for e in events if not e[1].startswith(shown) and (e[1] != UNEQUIP or piece not in (ENTER, HELD))]


def is_prop(event: str) -> bool:
    """Whether annotation `event` loads, draws or puts away a prop."""
    return event.startswith((LOAD, DRAW)) or event == UNEQUIP


def among(events: list, held: tuple, duration: float) -> list:
    """Prop `events` of a clip `duration` long whose pose holds props `held`: they are put away before its own come
    out, and come back when its own are put away."""
    step = DRAW_DELAY
    own = [(t + step if is_prop(e) and t <= step else t, e) for t, e in events if e != UNEQUIP]
    back = [(duration - 2 * step + t, e) for prop in held for t, e in prop.events([], 0.0) if e != UNEQUIP]
    return [(0.0, UNEQUIP), *own, (duration - 3 * step, UNEQUIP), *back]


def pose_clip(clip, piece: 'str | None'):
    """Decoded `clip`'s ENTER, HELD or EXIT piece, by its loop section; the clip itself for None."""
    if piece is None:
        return clip
    ends = piece_ends(clip.text_keys, float(clip.duration), piece)
    first, last = (int(np.abs(clip.times - t).argmin()) for t in ends)
    if first == last:
        first, last = (first, last + 1) if first == 0 else (first - 1, last)
    cut = slice(first, last + 1)
    tracks = [replace(t, **{k: v[cut] for k in ('translations', 'rotations', 'scales')
                            if (v := getattr(t, k)) is not None}) for t in clip.tracks]
    times = clip.times[cut] - clip.times[first]
    keys = [(t - ends[0], text) for t, text in clip.text_keys if ends[0] <= t < ends[1]]
    return replace(clip, duration=float(times[-1]), times=times, tracks=tracks, text_keys=keys)


def rooted(clip, turns: bool = True) -> tuple:
    """(decoded FNV `clip` with its accumulation root unmoved, root motion samples (x, y, z, yaw) since the first
    frame or None): the actor travels as Bip01 and, when it `turns`, turns as NonAccum, to the nearest quarter turn at
    the end. A clip that leaves Bip01 where it starts moves no actor.
    See: docs/fork/fo4_pipeline.md#stools
    """
    tracks = {t.bone: t for t in clip.tracks}
    root, turned = tracks.pop(ACCUM_ROOT_BONES[0], None), tracks.get(TURNED)
    if root is None or root.translations is None or not np.ptp(root.translations, axis=0).any():
        return replace(clip, tracks=list(tracks.values())), None
    travel, yaw = root.translations - root.translations[0], np.zeros(len(clip.times))
    if turns and turned is not None and turned.rotations is not None:
        yaw = quarter_turned(turned.rotations)
        tracks[TURNED] = unturned(turned, yaw)
    samples = [(*map(float, p), float(a)) for p, a in zip(travel, yaw)]
    return replace(clip, tracks=list(tracks.values())), samples


def leaning(clip):
    """Decoded FNV `clip` with its accumulation root only travelling, from its first frame."""
    root = next((t for t in clip.tracks if t.bone == ACCUM_ROOT_BONES[0] and t.translations is not None), None)
    tracks = [t for t in clip.tracks if t.bone != ACCUM_ROOT_BONES[0]]
    if root is not None:
        tracks.append(replace(root, translations=root.translations - root.translations[0],
                              rotations=np.tile([1.0, 0.0, 0.0, 0.0], (len(clip.times), 1))))
    return replace(clip, tracks=tracks)


def quarter_turned(rotations: np.ndarray) -> np.ndarray:
    """The yaw of `rotations` (w, x, y, z) since the first, scaled to end at the nearest quarter turn."""
    w, x, y, z = rotations.T
    yaw = np.unwrap(np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
    yaw = yaw - yaw[0]
    end = round(yaw[-1] / (np.pi / 2)) * np.pi / 2
    return yaw * (end / yaw[-1]) if end else np.zeros(len(yaw))


def unturned(track, yaw: np.ndarray):
    """`track` turned back by `yaw` about the actor's upright."""
    (c, s), (w, x, y, z) = (np.cos(yaw / 2), -np.sin(yaw / 2)), track.rotations.T
    out = replace(track, rotations=np.stack([c * w - s * z, c * x - s * y, c * y + s * x, c * z + s * w], axis=1))
    if track.translations is not None:
        (c, s), (x, y, z) = (np.cos(yaw), -np.sin(yaw)), track.translations.T
        out.translations = np.stack([c * x - s * y, s * x + c * y, z], axis=1)
    return out


def repeated(anim, start: float, end: float, times: int):
    """`anim` (anim_fo4.AnimationData) with its frames from `start` to `end` seconds played `times` times, in place;
    its annotations are already timed for the result."""
    first, last = repeated_frames(anim, start, end)
    for track in anim.tracks:
        for name in ('translations', 'rotations', 'scales'):
            keys = getattr(track, name)
            if len(keys) == anim.num_frames:
                setattr(track, name, keys[:last] + keys[first:last] * (times - 1) + keys[last:])
    anim.num_frames += (times - 1) * (last - first)
    anim.duration = (anim.num_frames - 1) * anim.frame_duration
    return anim


def repeated_frames(anim, start: float, end: float) -> tuple:
    """The frames of `anim` at `start` and `end` seconds."""
    return tuple(round(t / anim.frame_duration) for t in (start, end))


def travelled_on(motion: list, first: int, last: int, times: int) -> list:
    """Root `motion` samples with those from `first` to `last` played `times` times (repeated), each going on from where
    the one before ends."""
    samples = np.array(motion)
    step = samples[last] - samples[first]
    parts = [samples[:last], *(samples[first:last] + k * step for k in range(1, times)), samples[last:] + (times - 1) * step]
    return [tuple(map(float, s)) for s in np.vstack(parts)]


def matching_pose(fnv: Skeleton, fo4: Skeleton, bones: dict = BONES, ends: dict = PART_ENDS,
                  follow: dict = FOLLOW, sides: 'dict | None' = None) -> dict:
    """{FNV bone: 4x4 world delta} turning each FNV part (`ends`) about its joint onto its FO4 part's (`bones`) rest
    direction, a bone of `follow` as its leader. A bone of `sides` is also rolled until the bone it names lies to the
    side FO4's does, and the parts below start from its turn.
    See: docs/fork/fo4_idles.md#creatures
    """
    turns, sides = {}, sides or {}
    span = lambda skeleton, a, b: skeleton.world[skeleton.index[b]][3, :3] - skeleton.world[skeleton.index[a]][3, :3]
    for bone, end in ends.items():
        start = turns.get(above(fnv, bone, sides), np.eye(3))
        want = span(fo4, bones[bone], bones[end])
        turns[bone] = start @ turns_between(span(fnv, bone, end) @ start, want, np.array([0.0, 0.0, 1.0]))[0]
        if bone in sides:
            side, fo4_side = span(fnv, bone, sides[bone]) @ turns[bone], span(fo4, bones[bone], bones[sides[bone]])
            turns[bone] = turns[bone] @ turns_between(across(side, want), across(fo4_side, want), want)[0]
    turns.update({bone: turns[leader] for bone, leader in follow.items()})
    deltas = {}
    for bone, turn in turns.items():
        at = fnv.world[fnv.index[bone]][3, :3]
        deltas[bone] = compose(at - at @ turn, turn)
    return deltas


def above(skeleton: Skeleton, bone: str, names) -> 'str | None':
    """The nearest bone above `bone` that is one of `names`."""
    at = skeleton.parents[skeleton.index[bone]]
    while at >= 0 and skeleton.names[at] not in names:
        at = skeleton.parents[at]
    return skeleton.names[at] if at >= 0 else None
