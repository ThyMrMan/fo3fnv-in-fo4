"""FNV .kf clips decoded once (kf_decode.decode_kf): kept in the work cache by the file's bytes, and in memory for
the clips decoded most recently this run, since one gun's clips read the same aim clip several times. Each call
gets fresh copies, as callers change the clips they are given (split_root_motion works in place).

See: docs/fork/fo4_pipeline.md#clip-cache
"""

import functools
import pickle
from pathlib import Path

import numpy as np

from asset_convert.havok import kf_decode
from asset_convert.havok.kf_decode import ACCUM_ROOT_BONES, DEFAULT_FPS, BoneTrack, decode_kf, split_root_motion
from fo4_import.pipeline.work_cache import cached

#: Decoded .kf files kept in memory (pickled), most recently used first.
IN_MEMORY = 256
#: The bone FNV's gun hangs on, the prefix of a sneaking clip's name and the length of a clip class's (2hh).
WEAPON_BONE, SNEAKING, CLASS = 'Weapon', 'sneak', 3
#: How over() plays the clip below: its first frame, its frames as they come, or the upper clip repeated over it.
HOLD, RUN, REPEAT = range(3)


@functools.lru_cache(maxsize=IN_MEMORY)
def _pickled(path: str, fps: float) -> bytes:
    """decode_kf(`path`, `fps`) pickled, through the work cache."""
    clips = cached('kf', kf_decode.__name__, (Path(path).read_bytes(), fps), lambda: decode_kf(path, fps))
    return pickle.dumps(clips)


def decoded(path, fps: float = DEFAULT_FPS) -> list:
    """decode_kf(`path`, `fps`): fresh copies of the .kf's clips."""
    return pickle.loads(_pickled(str(path), float(fps)))


def decoded_clip(path, fps: float = DEFAULT_FPS, extract_motion: bool = True) -> tuple:
    """hkx_anim.decode_clip(`path`, `fps`, `extract_motion`) through decoded(): (first clip, its root motion or
    None)."""
    clips = decoded(path, fps)
    if not clips:
        raise ValueError(f'no NiControllerSequence in {path}')
    return clips[0], split_root_motion(clips[0]) if extract_motion else None


def gun_clip(kf: Path):
    """FNV gun clip `kf`'s first clip, the gun in the hand where its class's equip clip leaves it when `kf` moves no
    WEAPON_BONE (2hhaim, third person's 1hpaim): in FNV the bone keeps what the last clip gave it.
    See: docs/fork/fo4_gun_animation.md#no-weapon-track
    """
    clip = decoded_clip(str(kf))[0]
    equip = kf.with_name(kf.stem.lower().removeprefix(SNEAKING)[:CLASS] + 'equip.kf')
    if any(t.bone == WEAPON_BONE for t in clip.tracks) or not equip.is_file():
        return clip
    last = np.full(len(clip.times), -1)
    clip.tracks += [at_frames(t, last) for t in decoded_clip(str(equip))[0].tracks if t.bone == WEAPON_BONE]
    return clip


def at_frames(track: BoneTrack, frames: np.ndarray) -> BoneTrack:
    """`track`'s keys at frame indices `frames`."""
    keys = {k: getattr(track, k) for k in ('translations', 'rotations', 'scales')}
    return BoneTrack(bone=track.bone, **{k: v[frames] for k, v in keys.items() if v is not None})


def layered(kf, under=()) -> tuple:
    """(FNV clip `kf` played over clips `under` [(.kf, how)], the nearest first (over()), its root motion)."""
    clip, motion = decoded_clip(str(kf))
    for base, how in under:
        over(clip, decoded_clip(str(base))[0], HOLD if how == REPEAT and motion is not None else how)
    return clip, motion


def over(clip, base, how: int) -> None:
    """Give `clip` the tracks of `base` it lacks, as FNV shows them, `how` (HOLD, RUN, REPEAT); the accumulation roots
    stay out. A clip that plays sounds holds instead of repeating (its keys would play once).
    See: docs/fork/fo4_own_rig.md#untracked
    """
    own = {t.bone.lower() for t in clip.tracks} | {b.lower() for b in ACCUM_ROOT_BONES}
    added = [t for t in base.tracks if t.bone.lower() not in own]
    if not added or not clip.duration or not base.duration:
        return
    if how == REPEAT and not any(':' in key for _, key in clip.text_keys):
        repeat(clip, max(1, round(base.duration / clip.duration)))
        played = np.linspace(0.0, 1.0, len(clip.times))
    else:
        played = np.linspace(0.0, clip.duration if how == RUN else 0.0, len(clip.times)) % base.duration / base.duration
    frames = np.rint(played * (len(base.times) - 1)).astype(int)
    clip.tracks += [at_frames(t, frames) for t in added]


def repeat(clip, times: int) -> None:
    """Make `clip` play `times` times, each first frame the last one's end."""
    last = len(clip.times) - 1
    frames = np.append(np.arange(last * times) % last, last)
    clip.tracks = [at_frames(t, frames) for t in clip.tracks]
    clip.duration *= times
    clip.times = np.linspace(0.0, clip.duration, len(frames))
