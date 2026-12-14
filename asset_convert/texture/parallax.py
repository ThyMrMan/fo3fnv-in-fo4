"""Reading a texture's alpha channel: whether it holds a height field, a cutout, a flat value or nothing.

Also drops an unused alpha by rewriting DXT5 or DXT3 as BC1, block by block,
with no loss of color.
"""

import struct

import numpy as np


_DDS_MAGIC = b'DDS '
_DDPF_FOURCC = 0x4
_FOURCC_DXT1 = b'DXT1'
_FOURCC_DXT3 = b'DXT3'
_FOURCC_DXT5 = b'DXT5'
_FOURCC_DX10 = b'DX10'
_DXGI_BC1 = (70, 71, 72)
_DXGI_BC2 = (73, 74, 75)
_DXGI_BC3 = (76, 77, 78)

# Classification thresholds.  Taken from TES4AutoParallaxer, where they were
# calibrated on Oblivion and Nehrim textures — the same content this converts.
_MIN_RANGE = 30        # max-min alpha below this is a flat channel
_MIN_MID_RATIO = 0.15  # share of texels in 16..239; low means a cutout mask
_MAX_EDGE_RATIO = 0.70 # share at the extremes; high means a soft-edged mask

# Distinct alpha values below which the channel is a staircase, not a surface.
#
# This is a STORAGE limit, not a tuning knob.  DXT3 keeps 4-bit explicit alpha,
# so it can hold at most 16 values however the artist authored them; DXT5
# interpolates and reaches 256.  Measured over the 44 textures this converter
# first accepted: every DXT3 one landed between 7 and 16 levels, every DXT5 one
# between 147 and 256 — two clusters with nothing in between, so the threshold
# is not fitted to the data.
#
# It matters because a parallax shader OFFSETS by the height.  RockBeach04 has
# 7 levels across a range of 102, i.e. ~15 units per step: the surface renders
# as visible terracing rather than depth, which is exactly what it looked like
# in game.  Counting levels rather than testing the FourCC keeps it honest — a
# DXT5 alpha that happens to be a 5-step staircase is just as unusable.
_MIN_LEVELS = 64


class AlphaInfo:
    """What a diffuse's alpha channel turned out to be.

    `kind` is one of: ``height``, ``quantised``, ``binary``, ``bimodal``,
    ``empty``, ``no_alpha``, ``unreadable``.  A category rather than a bool,
    because the build log has to be able to say WHY a shape was skipped —
    "skipped" alone sends the next person back to the texture with no lead.
    """

    __slots__ = ('kind', 'fmt', 'rng', 'mid_ratio', 'edge_ratio', 'mean',
                 'levels')

    def __init__(self, kind, fmt='unknown', rng=0, mid_ratio=0.0,
                 edge_ratio=0.0, mean=0.0, levels=0):
        self.kind = kind
        self.fmt = fmt
        self.rng = rng
        self.mid_ratio = mid_ratio
        self.edge_ratio = edge_ratio
        self.mean = mean
        self.levels = levels

    @property
    def usable(self) -> bool:
        return self.kind == 'height'

    def __repr__(self):
        return (f'<AlphaInfo {self.kind} {self.fmt} range={self.rng} '
                f'levels={self.levels} mid={self.mid_ratio:.2f} '
                f'edge={self.edge_ratio:.2f}>')


def _first_mip_bytes(data: bytes, block_size: int = 16) -> int:
    if len(data) < 20:
        return 0
    height = struct.unpack_from('<I', data, 12)[0]
    width = struct.unpack_from('<I', data, 16)[0]
    return ((max(1, width) + 3) // 4) * ((max(1, height) + 3) // 4) * block_size


def _stats(seen, amin, amax, mid, edge, total, ssum):
    return {
        'rng': amax - amin if total else 0,
        'mid_ratio': mid / total if total else 0.0,
        'edge_ratio': edge / total if total else 0.0,
        'mean': ssum / total if total else 0.0,
        'levels': sum(seen) if total else 0,
    }


def _scan_dxt5_alpha(data: bytes, offset: int, nbytes: int):
    """Decode DXT5 alpha blocks through the INTERPOLATED palette.

    Sampling only the two endpoints (a0/a1) misreads every smooth height field
    as binary, because the endpoints of a gentle gradient block sit far apart
    while everything between them is mid-tone.
    """
    # Vectorized: the per-texel Python loop this replaces was 76% of the whole
    # texture stage (6.06s of 7.99s over 300 normal maps, 2.68M int.from_bytes
    # calls) and made `normalize_specular_alpha` take MINUTES on Oblivion's
    # 3,940 normal maps.  Threading it bought exactly 1.0x -- the work is
    # CPU-bound Python holding the GIL, not I/O.  numpy does the same
    # arithmetic on whole arrays; results are bit-identical.
    end = min(len(data), offset + nbytes)
    n = (end - offset) // 16
    if n <= 0:
        return _stats(bytearray(256), 255, 0, 0, 0, 0, 0)
    blocks = np.frombuffer(data, dtype=np.uint8, count=n * 16,
                           offset=offset).reshape(n, 16)

    a0 = blocks[:, 0].astype(np.int32)
    a1 = blocks[:, 1].astype(np.int32)
    pal = np.empty((n, 8), dtype=np.int32)
    pal[:, 0] = a0
    pal[:, 1] = a1
    eight = a0 > a1                      # 8-alpha vs 6-alpha block mode
    # 8-alpha mode: six interpolated steps in sevenths.
    for k in range(2, 8):
        num = (8 - k) * a0 + (k - 1) * a1
        pal[:, k] = num // 7
    # 6-alpha mode: four interpolated steps in fifths, then 0 and 255.
    six = ~eight
    if six.any():
        b0, b1 = a0[six], a1[six]
        sub = pal[six]
        for k in range(2, 6):
            sub[:, k] = ((6 - k) * b0 + (k - 1) * b1) // 5
        sub[:, 6] = 0
        sub[:, 7] = 255
        pal[six] = sub

    # The 48 index bits (6 bytes) hold 16 three-bit selectors.
    idx_bytes = blocks[:, 2:8].astype(np.uint64)
    bits = np.zeros(n, dtype=np.uint64)
    for i in range(6):
        bits |= idx_bytes[:, i] << np.uint64(8 * i)
    shifts = (np.arange(16, dtype=np.uint64) * np.uint64(3))
    sel = ((bits[:, None] >> shifts[None, :])
           & np.uint64(0x7)).astype(np.intp)
    vals = np.take_along_axis(pal, sel, axis=1).ravel()

    total = vals.size
    counts = np.bincount(vals, minlength=256)
    seen = (counts > 0)
    amin = int(vals.min())
    amax = int(vals.max())
    ssum = int(vals.sum())
    # Disjoint bands: a texel counts as mid OR edge, never both, so the two
    # ratios can be tuned independently.
    mid = int(counts[16:240].sum())
    edge = total - mid
    return _stats(seen, amin, amax, mid, edge, total, ssum)


def _scan_dxt3_alpha(data: bytes, offset: int, nbytes: int):
    """DXT3 stores 4-bit explicit alpha — 16 nibbles per block.

    At most 16 distinct values exist in this format, which is why the level
    count below rejects every DXT3 source: see `_MIN_LEVELS`.
    """
    # Vectorized for the same reason as _scan_dxt5_alpha above.
    end = min(len(data), offset + nbytes)
    n = (end - offset) // 16
    if n <= 0:
        return _stats(bytearray(256), 255, 0, 0, 0, 0, 0)
    blocks = np.frombuffer(data, dtype=np.uint8, count=n * 16,
                           offset=offset).reshape(n, 16)
    alpha_bytes = blocks[:, :8].astype(np.int32)
    # Low nibble first, then high -- the same order the serial loop walked.
    nibbles = np.empty((n, 8, 2), dtype=np.int32)
    nibbles[:, :, 0] = alpha_bytes & 0x0F
    nibbles[:, :, 1] = alpha_bytes >> 4
    vals = (nibbles * 17).ravel()          # 4-bit -> 8-bit

    total = vals.size
    counts = np.bincount(vals, minlength=256)
    seen = (counts > 0)
    amin = int(vals.min())
    amax = int(vals.max())
    ssum = int(vals.sum())
    mid = int(counts[16:240].sum())
    edge = total - mid
    return _stats(seen, amin, amax, mid, edge, total, ssum)


def classify_alpha(data: bytes) -> AlphaInfo:
    """Decide what a diffuse's alpha channel is.

    Returns an :class:`AlphaInfo`; only ``kind == 'height'`` may be converted.
    """
    if len(data) < 128 or data[:4] != _DDS_MAGIC:
        return AlphaInfo('unreadable')

    pf_flags = struct.unpack_from('<I', data, 80)[0]
    fourcc = data[84:88]
    if not (pf_flags & _DDPF_FOURCC):
        return AlphaInfo('no_alpha', 'uncompressed')

    payload = 128
    if fourcc == _FOURCC_DX10:
        if len(data) < 148:
            return AlphaInfo('unreadable')
        dxgi = struct.unpack_from('<I', data, 128)[0]
        payload = 148
        if dxgi in _DXGI_BC1:
            return AlphaInfo('no_alpha', 'bc1')
        if dxgi in _DXGI_BC2:
            fourcc = _FOURCC_DXT3
        elif dxgi in _DXGI_BC3:
            fourcc = _FOURCC_DXT5
        else:
            return AlphaInfo('no_alpha', f'dxgi{dxgi}')

    if fourcc == _FOURCC_DXT1:
        # 1-bit punch-through at most — never a height field.
        return AlphaInfo('no_alpha', 'dxt1')
    if fourcc == _FOURCC_DXT3:
        s = _scan_dxt3_alpha(data, payload, _first_mip_bytes(data))
        fmt = 'dxt3'
    elif fourcc == _FOURCC_DXT5:
        s = _scan_dxt5_alpha(data, payload, _first_mip_bytes(data))
        fmt = 'dxt5'
    else:
        return AlphaInfo('no_alpha', fourcc.decode('latin-1', 'replace'))

    if s['rng'] < _MIN_RANGE:
        # Flat channel.  Measured on Nehrim: every flat one was fully WHITE
        # (mean 255), not black — do not assume an empty alpha reads as 0.
        return AlphaInfo('empty', fmt, **s)
    if s['mid_ratio'] < _MIN_MID_RATIO:
        return AlphaInfo('binary', fmt, **s)
    if s['edge_ratio'] >= _MAX_EDGE_RATIO:
        # Soft-edged cutout (vegetation, splatter): mostly extremes with a thin
        # transition. Enough mid-tones to pass the previous test, still a mask.
        return AlphaInfo('bimodal', fmt, **s)
    if s['levels'] < _MIN_LEVELS:
        # Right shape, not enough resolution to be a surface.  Checked LAST so
        # a coarse mask is still reported as the mask it is.
        return AlphaInfo('quantised', fmt, **s)
    return AlphaInfo('height', fmt, **s)


# --------------------------------------------------------------------------
# Output conditioning: half size, then blur, then the tone curve.
# --------------------------------------------------------------------------


def _mip_chain(w, h, count):
    dims = []
    for _ in range(max(1, count)):
        dims.append((w, h))
        if w == 1 and h == 1:
            break
        w, h = max(1, w // 2), max(1, h // 2)
    return dims


def _bc1_repair_modes(color):
    """Make DXT3/DXT5 color blocks legal as DXT1.  `color` is (n, 8) uint8.

    DXT1 reads a block with ``c0 <= c1`` as three colors plus TRANSPARENT
    black; DXT3/DXT5 color blocks are always four opaque colors.  Both
    repairs below are exact -- no texel changes color:

      c0 <  c1  swap the endpoints and flip the low bit of every 2-bit index
                (0<->1, 2<->3).  The swapped palette names the same four
                colors in a different order, so the flip restores each texel.
      c0 == c1  every palette entry already equals c0, whatever the indices
                say, so zeroing them reproduces the block and steps around the
                transparent slot.
    """
    n = color.shape[0]
    u16 = color.view('<u2').reshape(n, 4)
    c0, c1 = u16[:, 0], u16[:, 1]
    idx = np.ascontiguousarray(color[:, 4:8]).view('<u4').reshape(n)

    less = c0 < c1
    equal = c0 == c1
    nc0 = np.where(less, c1, c0).astype('<u2')
    nc1 = np.where(less, c0, c1).astype('<u2')
    nidx = np.where(less, idx ^ np.uint32(0x55555555), idx).astype('<u4')
    nidx = np.where(equal, np.uint32(0), nidx).astype('<u4')

    out = np.empty((n, 8), dtype=np.uint8)
    out[:, 0:2] = nc0.view(np.uint8).reshape(n, 2)
    out[:, 2:4] = nc1.view(np.uint8).reshape(n, 2)
    out[:, 4:8] = nidx.view(np.uint8).reshape(n, 4)
    return out.tobytes()


def strip_alpha_to_bc1(data: bytes):
    """Re-container a DXT3/DXT5 diffuse as DXT1, dropping the alpha channel.

    This is NOT a recompression.  A DXT3/DXT5 block is 8 bytes of alpha
    followed by 8 bytes of color in exactly BC1's color-block layout, so the
    color half is copied verbatim and the endpoints keep the values the
    original encoder chose.  Dithering and perceptual error metrics have
    nothing to act on: nothing is being quantised, and decoding to RGB just to
    re-quantise would LOSE quality rather than gain it.

    Called only where the alpha is known not to be transparency: a diffuse
    whose alpha was classified ``height`` and carried out to a `_p` map, or a
    LOD tier's copy of an APPLY_HILIGHT2 overlay, whose alpha is a blend
    weight (`lod_far_gen.redirect_overlay_diffuses`).

    Returns DDS bytes, or None if `data` is not DXT3/DXT5 (a DXT1 input is
    already stripped, which makes a re-run a no-op).
    """
    if len(data) < 128 or data[:4] != _DDS_MAGIC:
        return None
    if not (struct.unpack_from('<I', data, 80)[0] & _DDPF_FOURCC):
        return None
    fourcc = data[84:88]
    payload = 128
    if fourcc == _FOURCC_DX10:
        if len(data) < 148:
            return None
        dxgi = struct.unpack_from('<I', data, 128)[0]
        payload = 148
        if dxgi in _DXGI_BC2:
            fourcc = _FOURCC_DXT3
        elif dxgi in _DXGI_BC3:
            fourcc = _FOURCC_DXT5
        else:
            return None
    if fourcc not in (_FOURCC_DXT3, _FOURCC_DXT5):
        return None

    h = struct.unpack_from('<I', data, 12)[0]
    w = struct.unpack_from('<I', data, 16)[0]
    if not w or not h:
        return None

    levels = []
    off = payload
    for mw, mh in _mip_chain(w, h, struct.unpack_from('<I', data, 28)[0]):
        n = ((mw + 3) // 4) * ((mh + 3) // 4)
        end = off + n * 16
        if end > len(data):
            break
        blocks = np.frombuffer(data[off:end], dtype=np.uint8).reshape(n, 16)
        levels.append(_bc1_repair_modes(np.ascontiguousarray(blocks[:, 8:16])))
        off = end
    if not levels:
        return None

    hdr = bytearray(data[:128])
    flags = struct.unpack_from('<I', hdr, 8)[0] | 0x80000    # LINEARSIZE
    flags &= ~0x8                                            # not PITCH
    flags = (flags | 0x20000) if len(levels) > 1 else (flags & ~0x20000)
    struct.pack_into('<I', hdr, 8, flags)
    struct.pack_into('<I', hdr, 20, len(levels[0]))          # linear size
    struct.pack_into('<I', hdr, 28, len(levels))             # mip count
    struct.pack_into('<I', hdr, 76, 32)                      # pf size
    struct.pack_into('<I', hdr, 80, _DDPF_FOURCC)            # no alpha flags
    hdr[84:88] = _FOURCC_DXT1
    struct.pack_into('<I', hdr, 108, 0x1000 |
                     (0x400000 | 0x8 if len(levels) > 1 else 0))
    return bytes(hdr) + b''.join(levels)
