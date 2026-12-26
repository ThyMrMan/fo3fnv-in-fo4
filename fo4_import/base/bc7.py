"""BC7 blocks and DDS bytes of a shine map with a height map in its alpha: the converter's own encoder.

It is made for these maps, not for pictures: red (shine) and alpha (height) vary, green (smoothness) hardly does and
blue is 0. Mode 5 with red in the separate channel keeps red's own 8-bit endpoints and indices, apart from the height's;
mode 6 has 16 steps but one index for all four. Each block takes the closer, red and green counting RED_GREEN times.

See: docs/fork/fo4_shader_mods.md#height
"""

import struct

import numpy as np
from PIL import Image

from asset_convert.texture.dds_codec import blocks_4x4, dds_header

#: DXGI_FORMAT_BC7_UNORM.
BC7 = 98
#: The interpolation weights (of 64) of 2-bit and 4-bit indices.
WEIGHTS = {2: np.array([0, 21, 43, 64]),
           4: np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64])}
#: How much more an error in red or green counts than one in the height, squared errors.
RED_GREEN = 32.0
#: Blocks encoded at once, so a large map does not need all its candidates in memory together.
CHUNK = 65536


# ---------------------------------------------------------------------------
# Fitting endpoints
# ---------------------------------------------------------------------------

def _widened(ends: np.ndarray, bits: int) -> np.ndarray:
    """Stored endpoints of `bits` bits as the 8-bit values a decoder gives them."""
    return ends if bits == 8 else (ends << 1) | (ends >> 6)


def _nearest(blocks: np.ndarray, ends: np.ndarray, bits: int, index_bits: int, counts: tuple, even: bool) -> tuple:
    """(indices, decoded values) of `blocks` (N, 16, C) between stored endpoints `ends` (N, 2, C), the channels
    counting `counts`; `even`: 7-bit endpoints whose lowest decoded bit is 0 (mode 6, its shared bits clear)."""
    wide = (ends << 1 if even else _widened(ends, bits))[:, :, None, :]
    weights = WEIGHTS[index_bits][None, :, None]
    palette = ((64 - weights) * wide[:, 0] + weights * wide[:, 1] + 32) >> 6
    errors = ((blocks[:, :, None, :] - palette[:, None, :, :]) ** 2) @ np.array(counts)
    picked = errors.argmin(2)
    return picked, np.take_along_axis(palette, picked[:, :, None], 1)


def _stored(values: np.ndarray, bits: int) -> np.ndarray:
    """Endpoint `values` (0 to 255, float) rounded to `bits` stored bits."""
    top = (1 << bits) - 1
    return np.clip(np.rint(values * top / 255), 0, top).astype(np.int64)


def _refit(blocks: np.ndarray, picked: np.ndarray, index_bits: int) -> np.ndarray:
    """The least squares endpoints (N, 2, C), float, of `blocks` for indices `picked`; the mean where all are one."""
    share = WEIGHTS[index_bits][picked] / 64.0
    a, b, c = ((1 - share) ** 2).sum(1), ((1 - share) * share).sum(1), (share ** 2).sum(1)
    left, right = (((s[:, :, None]) * blocks).sum(1) for s in (1 - share, share))
    det = a * c - b * b
    flat = det < 1e-6
    det = np.where(flat, 1.0, det)[:, None]
    ends = np.stack([(c[:, None] * left - b[:, None] * right) / det, (a[:, None] * right - b[:, None] * left) / det], 1)
    return np.where(flat[:, None, None], blocks.mean(1)[:, None, :], ends)


def _fit(blocks: np.ndarray, ends: np.ndarray, bits: int, index_bits: int, counts: tuple, even: bool = False) -> tuple:
    """(stored endpoints, indices, squared errors) of `blocks` (N, 16, C), the channels counting `counts`: from float
    `ends`, refitted twice, the closest kept."""
    best = None
    for _ in range(3):
        stored = _stored(ends, bits)
        picked, decoded = _nearest(blocks, stored, bits, index_bits, counts, even)
        errors = (((blocks - decoded) ** 2) @ np.array(counts)).sum(1)
        if best is None:
            best = stored, picked, errors
        else:
            closer = errors < best[2]
            best = tuple(np.where(closer.reshape(-1, *[1] * (new.ndim - 1)), new, old)
                         for new, old in zip((stored, picked, errors), best))
        ends = _refit(blocks, picked, index_bits)
    return best


def _anchored(ends: np.ndarray, picked: np.ndarray, index_bits: int) -> tuple:
    """`ends` and `picked` turned so the first index fits without its top bit."""
    last = (1 << index_bits) - 1
    turned = picked[:, 0] > last // 2
    return (np.where(turned[:, None, None], ends[:, ::-1], ends), np.where(turned[:, None], last - picked, picked))


# ---------------------------------------------------------------------------
# Writing blocks
# ---------------------------------------------------------------------------

def _packed(fields: list, count: int) -> np.ndarray:
    """`count` blocks as (count, 2) uint64 of `fields`, (values, bits) from the lowest bit up."""
    out, at = np.zeros((count, 2), np.uint64), 0
    for values, bits in fields:
        values = np.broadcast_to(np.asarray(values, np.uint64), (count,))
        out[:, at // 64] |= values << np.uint64(at % 64)
        if at // 64 != (at + bits - 1) // 64:
            out[:, 1] |= values >> np.uint64(64 - at)
        at += bits
    return out


def _indices(picked: np.ndarray, bits: int) -> list:
    """The index fields of `picked` (N, 16), the first a bit short."""
    return [(picked[:, i], bits - (i == 0)) for i in range(16)]


def _mode5(blocks: np.ndarray) -> tuple:
    """(blocks, weighted errors) of RGBA `blocks` in mode 5, rotated: red in the separate 8-bit channel, the height in
    red's place."""
    color, red = blocks[:, :, [3, 1, 2]], blocks[:, :, :1]
    fits = []
    for part, bits, counts in ((color, 7, (1.0, RED_GREEN, 1.0)), (red, 8, (RED_GREEN,))):
        spread = np.stack([part.min(1), part.max(1)], 1).astype(np.float64)
        fits.append(_fit(part, spread, bits, 2, counts))
    (c_ends, c_picked, c_err), (r_ends, r_picked, r_err) = fits
    (c_ends, c_picked), (r_ends, r_picked) = _anchored(c_ends, c_picked, 2), _anchored(r_ends, r_picked, 2)
    fields = [(32, 6), (1, 2)] + [(c_ends[:, e, c], 7) for c in range(3) for e in range(2)]
    fields += [(r_ends[:, e, 0], 8) for e in range(2)] + _indices(c_picked, 2) + _indices(r_picked, 2)
    return _packed(fields, len(blocks)), c_err + r_err


def _mode6(blocks: np.ndarray) -> tuple:
    """(blocks, weighted errors) of RGBA `blocks` in mode 6, its shared bits 0 so that a blue of 0 stays 0."""
    counts = (RED_GREEN, RED_GREEN, 1.0, 1.0)
    middle, scale = blocks.mean(1, keepdims=True), np.sqrt(counts)
    apart = (blocks - middle) * scale
    axis = np.linalg.eigh(np.einsum('nij,nik->njk', apart, apart))[1][:, :, -1]
    along = np.einsum('nij,nj->ni', apart, axis)
    reach = np.stack([along.min(1), along.max(1)], 1)
    ends, picked, errors = _fit(blocks, middle + reach[:, :, None] * axis[:, None, :] / scale, 7, 4, counts, even=True)
    ends, picked = _anchored(ends, picked, 4)
    fields = [(64, 7)] + [(ends[:, e, c], 7) for c in range(4) for e in range(2)] + [(0, 2)] + _indices(picked, 4)
    return _packed(fields, len(blocks)), errors


def bc7_blocks(rgba: np.ndarray) -> bytes:
    """BC7 blocks of `rgba` (h, w, 4 uint8), h and w multiples of 4, in row-major block order."""
    blocks, out = blocks_4x4(rgba).astype(np.int64), []
    for start in range(0, len(blocks), CHUNK):
        (five, five_error), (six, six_error) = (mode(blocks[start:start + CHUNK]) for mode in (_mode5, _mode6))
        out.append(np.where((six_error < five_error)[:, None], six, five).astype('<u8').tobytes())
    return b''.join(out)


# ---------------------------------------------------------------------------
# DDS
# ---------------------------------------------------------------------------

def _halved(level: np.ndarray) -> np.ndarray:
    """The next mip of `level`, filtered as dds_codec.normal_dds does."""
    size = (max(1, level.shape[1] // 2), max(1, level.shape[0] // 2))
    return np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(level[..., c])).resize(size, Image.LANCZOS))
                     for c in range(4)], 2)


def bc7_dds(rgba: np.ndarray) -> bytes:
    """`rgba` (h, w, 4 uint8) as a BC7 DDS with every mip down to 1 by 1, its format in a DX10 header."""
    level, data = np.asarray(rgba, np.uint8), []
    height, width = level.shape[:2]
    while True:
        padding = ((0, -level.shape[0] % 4), (0, -level.shape[1] % 4), (0, 0))
        data.append(bc7_blocks(np.pad(level, padding, mode='edge')))
        if level.shape[:2] == (1, 1):
            break
        level = _halved(level)
    header = dds_header(height, len(data[0]), b'DX10', len(data), width) + struct.pack('<5I', BC7, 3, 0, 1, 0)
    return header + b''.join(data)
