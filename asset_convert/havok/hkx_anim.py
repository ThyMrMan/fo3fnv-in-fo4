"""A decoded .kf clip as animation tracks, one per bone of the target skeleton.

Root motion is split off, duplicate tracks are merged, and a clip can be cut,
held or looped. The vendored PyNifly writer (external/pynifly_hkx) takes the
exact per-frame tracks.
"""

import numpy as np


from external.pynifly_hkx.anim_fo4 import (Annotation,
                                           AnimationData, TrackData)

from asset_convert.havok.hkx_skeleton import BONE_RENAMES, ROOT_BONE_NAME
from asset_convert.havok.kf_decode import (BoneTrack, DecodedClip, decode_kf,
                                           split_root_motion)


def _drop_unanimated_root(reference_pose, track_map):
    """The reference pose minus an unanimated accum root: bone 0 plays identity."""
    if not reference_pose or ROOT_BONE_NAME in track_map:
        return reference_pose
    return {b: v for b, v in reference_pose.items() if b != ROOT_BONE_NAME}


def _bone_track(tr, n_frames, ref) -> TrackData:
    """One TrackData, using `ref` (trans, quat_wxyz, scale) where tr is silent.

    Rotations arrive as w,x,y,z and are emitted as pynifly's x,y,z,w.
    """
    ref_t, ref_q_wxyz, ref_s = ref
    td = TrackData()
    for f in range(n_frames):
        t = tr.translations[f] if tr is not None and \
            tr.translations is not None else ref_t
        td.translations.append([float(t[0]), float(t[1]), float(t[2])])

        if tr is not None and tr.rotations is not None:
            w, x, y, z = tr.rotations[f]
        else:
            w, x, y, z = ref_q_wxyz
        td.rotations.append([float(x), float(y), float(z), float(w)])

        s = float(tr.scales[f]) if tr is not None and \
            tr.scales is not None else float(ref_s)
        td.scales.append([s, s, s])
    return td


def _merged_tracks(clip: DecodedClip, bone_names: list) -> dict:
    """{skeleton bone: merged BoneTrack copy} for the clip's tracks.

    A track already named for a skeleton bone keeps its name; any other is
    an Oblivion name and goes through BONE_RENAMES. Tracks targeting one
    bone merge channel-wise (a NiVisController scale beside a transform),
    into copies, so the caller's clip is untouched.
    See: docs/commentary/asset_convert_falloutnv.md#weapon-track-rename
    """
    known = set(bone_names)
    track_map = {}
    for t in clip.tracks:
        name = t.bone if t.bone in known else BONE_RENAMES.get(t.bone, t.bone)
        prev = track_map.get(name)
        if prev is None:
            track_map[name] = BoneTrack(
                bone=t.bone, translations=t.translations,
                rotations=t.rotations, scales=t.scales)
            continue
        for chan in ('translations', 'rotations', 'scales'):
            if getattr(prev, chan) is None and getattr(t, chan) is not None:
                setattr(prev, chan, getattr(t, chan))
    return track_map


def clip_to_animation_data(clip: DecodedClip, bone_names: list,
                           reference_pose=None,
                           annotations=None) -> AnimationData:
    """Build a pynifly AnimationData with one track per skeleton bone.

    bone_names: skeleton bone order (hkx_skeleton.load_skeleton_bones).
    reference_pose: {bone: (trans(3), quat_wxyz(4), scale)} for bones the
    clip omits, else identity. An omitted accum root is ALWAYS identity:
    NonAccum already carries the bind pose the NIF stores on `Bip01`.
    annotations: [(time, text)] engine events (parse_kf_events first).
    See: docs/commentary/asset_convert_falloutnv.md#accum-root-identity
    """
    n_frames = len(clip.times)
    track_map = _merged_tracks(clip, bone_names)
    anim = AnimationData()
    anim.duration = float(clip.duration)
    anim.num_frames = n_frames
    anim.num_tracks = len(bone_names)
    anim.frame_duration = (clip.duration / (n_frames - 1)
                           if n_frames > 1 else 1.0 / 30.0)
    anim.bone_names = list(bone_names)
    anim.track_to_bone_indices = list(range(len(bone_names)))
    anim.original_skeleton_name = bone_names[0] if bone_names else ''

    pose = _drop_unanimated_root(reference_pose, track_map)
    identity = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0), 1.0)
    for bone in bone_names:
        ref = pose[bone] if pose and bone in pose else identity
        anim.tracks.append(_bone_track(track_map.get(bone), n_frames, ref))

    for t, text in sorted(annotations or []):
        anim.annotations.append(Annotation(time=float(t), text=text))
    return anim


def decode_clip(ob_kf_path: str, fps: float = 30.0,
                extract_motion: bool = True):
    """Decode an Oblivion .kf. Returns (DecodedClip, motion_or_None)."""
    clips = decode_kf(ob_kf_path, fps)
    if not clips:
        raise ValueError(f'no NiControllerSequence in {ob_kf_path}')
    clip = clips[0]
    motion = split_root_motion(clip) if extract_motion else None
    return clip, motion


def slice_clip(clip, t0: float, t1: float, name: str = None,
               hold: bool = False):
    """A new DecodedClip covering [t0, t1] of `clip`.

    Sampling is uniform, so the cut is an exact index slice — no resampling
    and no interpolation error. Text keys are carried across with their times
    rebased to the slice; keys outside it are dropped.

    hold=True produces a STATIC one-pose clip from the sample at t0 (used for
    the magic Loop, which must hold the charged pose while the engine decides
    whether to release). A held clip still needs >= 2 samples so the spline
    writer has a segment to encode, so the pose is duplicated.
    """
    import numpy as np
    from asset_convert.havok.kf_decode import BoneTrack, DecodedClip

    times = clip.times
    if times is None or len(times) == 0:
        raise ValueError('clip has no samples to slice')
    t0 = max(float(t0), float(times[0]))
    t1 = min(float(t1), float(times[-1]))
    if t1 <= t0:
        # degenerate window — fall back to a hold at t0
        hold = True
    i0 = int(np.searchsorted(times, t0, side='left'))
    i1 = int(np.searchsorted(times, t1, side='right'))
    i0 = min(max(i0, 0), len(times) - 1)
    i1 = max(min(i1, len(times)), i0 + 1)

    if hold:
        new_times = np.array([0.0, float(t1 - t0) or (1.0 / 30.0)],
                             dtype=times.dtype)
        sel = slice(i0, i0 + 1)
    else:
        new_times = np.array(times[i0:i1], dtype=times.dtype) - times[i0]
        sel = slice(i0, i1)

    tracks = []
    for tr in clip.tracks:
        def _cut(a):
            if a is None:
                return None
            part = a[sel]
            if hold:
                part = np.concatenate([part, part], axis=0)
            return np.array(part)
        tracks.append(BoneTrack(bone=tr.bone,
                                translations=_cut(tr.translations),
                                rotations=_cut(tr.rotations),
                                scales=_cut(tr.scales)))

    keys = [] if hold else [(float(t) - float(times[i0]), s)
                            for t, s in (clip.text_keys or [])
                            if t0 <= t <= t1]
    return DecodedClip(
        name=name or f'{clip.name}_slice',
        duration=float(new_times[-1] - new_times[0]),
        cycle_type=clip.cycle_type,
        frequency=clip.frequency,
        times=new_times,
        tracks=tracks,
        text_keys=keys,
        skipped_blocks=list(clip.skipped_blocks or []))


def held_to(clip, length: float):
    """`clip` (a new DecodedClip) lasting at least `length` seconds, its last pose held for the extra samples."""
    step = float(clip.times[1] - clip.times[0]) if len(clip.times) > 1 else 1.0 / 30.0
    extra = int(round((length - float(clip.times[-1])) / step))
    if extra <= 0:
        return clip
    pick = np.r_[np.arange(len(clip.times)), np.full(extra, len(clip.times) - 1)]
    tracks = [BoneTrack(bone=t.bone, **{k: None if getattr(t, k) is None else np.array(getattr(t, k)[pick])
                                        for k in ('translations', 'rotations', 'scales')}) for t in clip.tracks]
    times = np.r_[clip.times, clip.times[-1] + step * np.arange(1, extra + 1)]
    return DecodedClip(name=clip.name, duration=float(times[-1] - times[0]), cycle_type=clip.cycle_type,
                       frequency=clip.frequency, times=times, tracks=tracks, text_keys=list(clip.text_keys or []))


def loop_clip(clip, length: float):
    """A new DecodedClip playing looping `clip` (its last sample its first's repeat) over and over for `length`
    seconds, at its sample rate; no text keys."""
    period = max(len(clip.times) - 1, 1)
    step = float(clip.times[1] - clip.times[0]) if len(clip.times) > 1 else 1.0 / 30.0
    count = max(int(round(length / step)) + 1, 2)
    pick = np.arange(count) % period
    tracks = [BoneTrack(bone=t.bone, **{k: None if getattr(t, k) is None else np.array(getattr(t, k)[pick])
                                        for k in ('translations', 'rotations', 'scales')}) for t in clip.tracks]
    return DecodedClip(name=f'{clip.name}_loop', duration=step * (count - 1), cycle_type=clip.cycle_type,
                       frequency=clip.frequency, times=np.arange(count) * step, tracks=tracks, text_keys=[])
