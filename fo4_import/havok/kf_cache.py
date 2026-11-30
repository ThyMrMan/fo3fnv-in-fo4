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
from asset_convert.havok.kf_decode import DEFAULT_FPS, BoneTrack, decode_kf, split_root_motion
from fo4_import.pipeline.work_cache import cached

#: Decoded .kf files kept in memory (pickled), most recently used first.
IN_MEMORY = 256
#: The bone FNV's gun hangs on, the prefix of a sneaking clip's name and the length of a clip class's (2hh).
WEAPON_BONE, SNEAKING, CLASS = 'Weapon', 'sneak', 3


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
    for t in decoded_clip(str(equip))[0].tracks:
        if t.bone == WEAPON_BONE:
            last = {k: np.repeat(v[-1:], len(clip.times), 0) for k in ('rotations', 'translations')
                    if (v := getattr(t, k)) is not None}
            clip.tracks.append(BoneTrack(bone=WEAPON_BONE, **last))
    return clip
