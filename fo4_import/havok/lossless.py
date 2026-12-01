"""FO4's lossless-compressed clips (most idles and additive layers), which the spline parser does not read.

See: docs/fork/fo4_gun_hold_viewer.md#lossless
"""

import struct

import numpy as np

from external.pynifly_hkx.anim_fo4 import AnimationData, TrackData, fo4_animation_header, parse_fo4_animation
from fo4_import.havok import packfile

CLASS = 'hkaLosslessCompressedAnimation'
#: Where the class keeps its frame count, and each channel's (moving values, still values, types and offsets) arrays.
FRAMES, CHANNELS = 0xd8, {'translations': (0x38, 0x48, 0x58), 'rotations': (0x68, 0x78, 0x88)}
#: A value's kind (the low two bits of its type and offset): still, moving; any other is the identity's.
STILL, MOVING = 1, 2
#: uint16s a track has in the translations' type array (x, y, z, unused).
PER_TRACK = 4


def animation(raw: bytes) -> 'AnimationData | None':
    """A FO4 clip, spline or lossless (scales left out); None for another."""
    return parse_fo4_animation(raw) or _lossless(raw)


def _lossless(raw: bytes) -> 'AnimationData | None':
    """animation() of a lossless-compressed clip."""
    file = packfile.read(raw, only=frozenset())
    at = next((at for at, kind in file.virtual if kind == CLASS), None)
    if at is None:
        return None
    out = fo4_animation_header(raw)
    out.num_frames = struct.unpack_from('<I', raw, file.base + at + FRAMES)[0]
    moves = _translations(file, at, out.num_tracks, out.num_frames)
    turns = _rotations(file, at, out.num_frames)
    out.tracks = [TrackData(moves[:, i].tolist(), turns[:, i].tolist(), []) for i in range(out.num_tracks)]
    return out


def _array(file, at: int, kind: str, per: int) -> np.ndarray:
    """The hkArray at object offset `at` as rows of `per` values of numpy `kind`."""
    count, start = struct.unpack_from('<i', file.data, file.base + at + 8)[0], file.local.get(at)
    if not count or start is None:
        return np.zeros((0, per), kind)
    return np.frombuffer(file.data, kind, count * per, file.base + start).reshape(count, per)


def _values(still: np.ndarray, moving: np.ndarray, kinds: np.ndarray, frames: int, rest: tuple) -> np.ndarray:
    """(frames, len(kinds), width) values: each of `kinds` from `still`, `moving` (frame by frame) or `rest`."""
    out = np.tile(np.array(rest, float), (frames, len(kinds), 1))
    each = moving.reshape(frames, -1, len(rest)) if len(moving) else moving
    for i, kind in enumerate(kinds):
        if kind & 3 == STILL:
            out[:, i] = still[kind >> 2]
        elif kind & 3 == MOVING:
            out[:, i] = each[:, kind >> 2]
    return out


def _translations(file, at: int, tracks: int, frames: int) -> np.ndarray:
    """(frames, tracks, 3) translations of the clip object at `at`."""
    moving, still, kinds = (at + offset for offset in CHANNELS['translations'])
    flat = _array(file, kinds, '<u2', PER_TRACK)[:, :3].reshape(-1)
    out = _values(_array(file, still, '<f4', 1), _array(file, moving, '<f4', 1), flat, frames, (0.0,))
    return out.reshape(frames, tracks, 3)


def _rotations(file, at: int, frames: int) -> np.ndarray:
    """(frames, tracks, 4) rotations (x, y, z, w) of the clip object at `at`."""
    moving, still, kinds = (at + offset for offset in CHANNELS['rotations'])
    flat = _array(file, kinds, '<u2', 1).reshape(-1)
    return _values(_array(file, still, '<f4', 4), _array(file, moving, '<f4', 4), flat, frames, (0.0, 0.0, 0.0, 1.0))
