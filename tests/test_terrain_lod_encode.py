"""Regression tests for the vectorised terrain-LOD block encoders and fills.

encode_dxt1_quality, encode_bc4_channel and fill_missing were rewritten from
per-block / per-cell Python loops into whole-array NumPy (5-13x faster; the DXT1
encoder alone was ~33% of all terrain-LOD tile time).  The rewrites are meant to
be BIT-EXACT, not merely "close enough" — terrain LOD .dds files are compared
byte-for-byte when checking conversion determinism, so any drift here shows up
as spurious diffs across the whole worldspace.

Each test keeps the original scalar algorithm inline as the oracle and asserts
the fast path reproduces it exactly.
"""

import struct

import numpy as np
import pytest

from asset_convert.texture.dds_codec import encode_bc4_channel


def _bc4_block_reference(vals16: np.ndarray) -> bytes:
    """The original single-block BC4 encoder (pre-vectorisation)."""
    v = vals16.astype(np.int32)
    r0 = int(v.max())
    r1 = int(v.min())
    if r0 == r1:
        return struct.pack('BB', r0, r1) + b'\x00' * 6
    palette = [r0, r1] + [((7 - i) * r0 + i * r1) // 7 for i in range(1, 7)]
    palette = np.array(palette, dtype=np.int32)
    idx = np.abs(v[:, None] - palette[None, :]).argmin(axis=1)
    bits = 0
    for i, code in enumerate(idx):
        bits |= (int(code) & 7) << (3 * i)
    return struct.pack('BB', r0, r1) + bits.to_bytes(6, 'little')


class TestBC4Encoder:
    @pytest.mark.parametrize('size', [4, 16, 64, 128])
    def test_matches_per_block_reference(self, size):
        rng = np.random.default_rng(size + 1)
        chan = rng.integers(0, 256, (size, size), dtype=np.uint8)
        expected = bytearray()
        for by in range(0, size, 4):
            for bx in range(0, size, 4):
                expected += _bc4_block_reference(chan[by:by + 4, bx:bx + 4].reshape(16))
        assert encode_bc4_channel(chan).tobytes() == bytes(expected)

    def test_flat_channel_uses_zero_indices(self):
        """All-equal blocks take the r0 == r1 path: indices must be all zero."""
        chan = np.full((8, 8), 200, dtype=np.uint8)
        out = encode_bc4_channel(chan)
        assert out.shape == (4, 8)
        for blk in out:
            assert blk[0] == 200 and blk[1] == 200
            assert bytes(blk[2:]) == b'\x00' * 6
