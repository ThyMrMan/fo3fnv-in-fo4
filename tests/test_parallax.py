"""Texture alpha: a height field told from a cutout mask, and color blocks kept when alpha is stripped."""

import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from asset_convert.texture import parallax
from asset_convert.texture.parallax import classify_alpha


# ---------------------------------------------------------------------------
# Synthetic DDS builders — the classifier reads real block data, so the tests
# ---------------------------------------------------------------------------

def _dds_header(w, h, fourcc, mips=1):
    hdr = bytearray(128)
    hdr[0:4] = b'DDS '
    struct.pack_into('<I', hdr, 4, 124)
    struct.pack_into('<I', hdr, 8, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000)
    struct.pack_into('<I', hdr, 12, h)
    struct.pack_into('<I', hdr, 16, w)
    struct.pack_into('<I', hdr, 28, mips)
    struct.pack_into('<I', hdr, 76, 32)
    struct.pack_into('<I', hdr, 80, 0x4)          # DDPF_FOURCC
    hdr[84:88] = fourcc
    return bytes(hdr)


def _dxt5(w, h, a0, a1, indices):
    """A DXT5 image whose every block uses the same alpha endpoints/indices."""
    bits = 0
    for i, idx in enumerate(indices):
        bits |= (idx & 0x7) << (i * 3)
    block = bytes((a0, a1)) + bits.to_bytes(6, 'little') + b'\x00' * 8
    nblocks = ((w + 3) // 4) * ((h + 3) // 4)
    return _dds_header(w, h, b'DXT5') + block * nblocks


def _dxt5_varied(w, h, endpoints):
    """DXT5 where each block gets its own endpoint pair, cycling `endpoints`.

    One block can express at most 8 values, so a texture with a genuinely wide
    range of heights needs blocks that differ — which is what a real gradient
    looks like and what the level count has to see.
    """
    nblocks = ((w + 3) // 4) * ((h + 3) // 4)
    bits = 0
    for i in range(16):
        bits |= (i % 8) << (i * 3)
    out = bytearray(_dds_header(w, h, b'DXT5'))
    for b in range(nblocks):
        a0, a1 = endpoints[b % len(endpoints)]
        out += bytes((a0, a1)) + bits.to_bytes(6, 'little') + b'\x00' * 8
    return bytes(out)


def _dxt3(w, h, nibbles):
    """DXT3: 4-bit explicit alpha, 16 nibbles per block — 16 values at most."""
    alpha = bytearray()
    for i in range(0, 16, 2):
        alpha.append((nibbles[i] & 0xF) | ((nibbles[i + 1] & 0xF) << 4))
    block = bytes(alpha) + b'\x00' * 8
    nblocks = ((w + 3) // 4) * ((h + 3) // 4)
    return _dds_header(w, h, b'DXT3') + block * nblocks


# A real height field: 64 blocks with differing endpoints, so the decoded
# plane carries hundreds of distinct values between 50 and 200.
HEIGHT_DDS = _dxt5_varied(32, 32, [(200 - i, 50 + i) for i in range(64)])
EMPTY_DDS = _dxt5(8, 8, 255, 255, [0] * 16)
BINARY_DDS = _dxt5(8, 8, 255, 0, [0, 1] * 8)
# Mostly extremes with a thin transition: passes the mid-tone test but is still
# a cutout mask (vegetation, splatter), so it must NOT convert.
BIMODAL_DDS = _dxt5(8, 8, 255, 0, [0] * 7 + [1] * 6 + [2, 3, 4])
DXT1_DDS = _dds_header(8, 8, b'DXT1') + b'\x00' * (4 * 8)
# Height-SHAPED but 4-bit: smooth mid-tone spread, only ten distinct values.
# This is what Oblivion's beach rocks are, and under a parallax shader it
# renders as terracing rather than depth.
DXT3_COARSE_DDS = _dxt3(8, 8, [3, 4, 5, 6, 7, 8, 9, 10, 11, 12,
                               3, 5, 7, 9, 11, 4])
# The same failure in DXT5, to prove the test is about RESOLUTION and not
# about the FourCC: one endpoint pair everywhere means eight values total.
DXT5_COARSE_DDS = _dxt5(8, 8, 200, 50, list(range(8)) * 2)


class TestAlphaClassification:
    """Only kind == 'height' may be converted, and the CATEGORY is the point:
    the build log has to be able to say why a shape was skipped."""

    def test_smooth_gradient_is_a_height_field(self):
        assert classify_alpha(HEIGHT_DDS).kind == 'height'

    def test_flat_alpha_is_empty(self):
        info = classify_alpha(EMPTY_DDS)
        assert info.kind == 'empty'
        # Measured on Nehrim: flat alpha reads WHITE, not black.  Anything that
        # assumes an unused channel is 0 gets these backwards.
        assert info.mean == 255

    def test_two_level_alpha_is_a_cutout_mask(self):
        assert classify_alpha(BINARY_DDS).kind == 'binary'

    def test_soft_edged_mask_is_bimodal(self):
        assert classify_alpha(BIMODAL_DDS).kind == 'bimodal'

    def test_dxt1_has_no_alpha_to_read(self):
        # 67 of the 130 flagged textures are this: vanilla Oblivion sets the
        # flag and ships no data, so Oblivion renders no parallax there either.
        assert classify_alpha(DXT1_DDS).kind == 'no_alpha'

    def test_garbage_is_unreadable_not_height(self):
        assert classify_alpha(b'not a dds').kind == 'unreadable'

    def test_only_height_is_usable(self):
        assert classify_alpha(HEIGHT_DDS).usable
        for blob in (EMPTY_DDS, BINARY_DDS, BIMODAL_DDS, DXT1_DDS,
                     DXT3_COARSE_DDS, DXT5_COARSE_DDS):
            assert not classify_alpha(blob).usable

    def test_four_bit_alpha_is_too_coarse_to_be_a_surface(self):
        """The beach-rock defect, found in game.

        DXT3 keeps 4-bit explicit alpha: at most 16 values however it was
        authored. RockBeach04 measured SEVEN levels across a range of 102 --
        ~15 units per step -- and a parallax shader offsets by that, so the
        surface terraced instead of gaining depth. Range and distribution all
        looked healthy, which is why the first classifier accepted it.
        """
        info = classify_alpha(DXT3_COARSE_DDS)
        assert info.kind == 'quantised'
        assert info.fmt == 'dxt3'
        assert info.levels <= 16
        # It got that far: it is not flat, not a mask.
        assert info.rng >= 30 and info.mid_ratio >= 0.15

    def test_coarse_dxt5_is_rejected_too(self):
        """Counting LEVELS, not testing the FourCC. A DXT5 alpha that happens
        to be an eight-step staircase is just as unusable as a DXT3 one."""
        info = classify_alpha(DXT5_COARSE_DDS)
        assert info.kind == 'quantised'
        assert info.fmt == 'dxt5'
        assert info.levels == 8

    def test_a_real_height_field_has_many_levels(self):
        # Measured on Nehrim: every usable texture had 147-256 distinct
        # values, every rejected one 7-16. Two clusters, nothing between.
        info = classify_alpha(HEIGHT_DDS)
        assert info.kind == 'height'
        assert info.levels >= 64

    def test_dxt5_palette_is_interpolated_not_sampled(self):
        """Reading only the two endpoints misreads every smooth gradient as
        binary, because a gentle block's endpoints sit far apart while all six
        interpolated values between them are mid-tone."""
        info = classify_alpha(HEIGHT_DDS)
        assert info.mid_ratio == 1.0
        assert info.edge_ratio == 0.0


# ---------------------------------------------------------------------------
# The converter side
# ---------------------------------------------------------------------------

@pytest.fixture
def nif():
    import time
    if not hasattr(time, 'clock'):
        time.clock = time.perf_counter
    from pyffi.formats.nif import NifFormat
    return NifFormat


class TestLodMeshesNeverCarryParallax:
    """Two independent routes produce a `_far.nif`, and BOTH must come out
    without parallax — skipping it at conversion covers only the first."""

    def test_a_plain_lod_mesh_is_left_alone(self, nif):
        from asset_convert.lod.lod_far_gen import strip_parallax

        texset = nif.BSShaderTextureSet()
        texset.num_textures = 9
        texset.textures.update_size()
        texset.textures[0] = b'textures\\tes4\\rocks\\stone.dds'
        shader = nif.BSLightingShaderProperty()
        shader.texture_set = texset

        class _Doc:
            blocks = [shader]

        assert strip_parallax(_Doc()) == 0
        assert bytes(texset.textures[0]) == b'textures\\tes4\\rocks\\stone.dds'


# ---------------------------------------------------------------------------
# Output conditioning: Mitchell halve -> Gaussian blur -> tone curve -> BC4.
# ---------------------------------------------------------------------------

def _bc1_palette(c0, c1, four_color):
    """The four RGB triples a BC1 block names, in index order."""
    def rgb(c):
        return (((c >> 11) & 0x1F) * 255 // 31,
                ((c >> 5) & 0x3F) * 255 // 63,
                (c & 0x1F) * 255 // 31)
    a, b = rgb(c0), rgb(c1)
    if four_color:
        return [a, b,
                tuple((2 * a[i] + b[i]) // 3 for i in range(3)),
                tuple((a[i] + 2 * b[i]) // 3 for i in range(3))]
    return [a, b, tuple((a[i] + b[i]) // 2 for i in range(3)), None]


def _decode_color_block(blk, always_four_color):
    """The 16 texels of one 8-byte BC1 / DXT5-color block."""
    c0, c1, idx = struct.unpack('<HHI', blk)
    pal = _bc1_palette(c0, c1, always_four_color or c0 > c1)
    return [pal[(idx >> (2 * i)) & 3] for i in range(16)]


def _dxt5_with_color_blocks(w, h, color_blocks):
    """DXT5 whose color halves are given verbatim; alpha is a real gradient."""
    abits = 0
    for i in range(16):
        abits |= (i % 8) << (i * 3)
    alpha = bytes((250, 10)) + abits.to_bytes(6, 'little')
    n = ((w + 3) // 4) * ((h + 3) // 4)
    out = bytearray(_dds_header(w, h, b'DXT5'))
    for i in range(n):
        out += alpha + color_blocks[i % len(color_blocks)]
    return bytes(out)


class TestDiffuseAlphaStrip:

    #: c0 > c1 already, so DXT1 reads the block exactly as DXT5 did
    FOUR_COLOR = struct.pack('<HHI', 0xF800, 0x001F, 0x1B1B1B1B)

    def test_four_color_blocks_survive_texel_for_texel(self):
        dds = _dxt5_with_color_blocks(4, 4, [self.FOUR_COLOR])
        out = parallax.strip_alpha_to_bc1(dds)
        assert out[84:88] == b'DXT1'
        assert (_decode_color_block(out[128:136], False)
                == _decode_color_block(self.FOUR_COLOR, True))

    def test_a_swapped_block_decodes_to_the_same_texels(self):
        # c0 < c1 would mean 3-color + TRANSPARENT in DXT1; the repair swaps
        # the endpoints and flips every index, and must be exact
        blk = struct.pack('<HHI', 0x001F, 0xF800, 0x0000E41B)
        dds = _dxt5_with_color_blocks(4, 4, [blk])
        out = parallax.strip_alpha_to_bc1(dds)
        c0, c1, _ = struct.unpack('<HHI', out[128:136])
        assert c0 > c1, 'left in DXT1 3-color mode'
        assert (_decode_color_block(out[128:136], False)
                == _decode_color_block(blk, True))

    def test_a_solid_block_never_becomes_transparent(self):
        # c0 == c1: every palette entry is that color, but DXT1 index 3 would
        # be transparent black, so the indices must be zeroed
        blk = struct.pack('<HHI', 0x07E0, 0x07E0, 0xFFFFFFFF)
        dds = _dxt5_with_color_blocks(4, 4, [blk])
        out = parallax.strip_alpha_to_bc1(dds)
        assert struct.unpack_from('<I', out, 132)[0] == 0
        assert (_decode_color_block(out[128:136], False)
                == _decode_color_block(blk, True))

    def test_the_payload_halves(self):
        dds = _dxt5_with_color_blocks(16, 16, [self.FOUR_COLOR])
        out = parallax.strip_alpha_to_bc1(dds)
        assert len(out) - 128 == (len(dds) - 128) // 2

    def test_the_whole_mip_chain_comes_across(self):
        # 8x8 -> 4x4 -> 2x2 -> 1x1 is one block each below the top's four
        dds = bytearray(_dds_header(8, 8, b'DXT5', mips=4))
        for _ in range(4 + 1 + 1 + 1):
            dds += b'\x00' * 8 + self.FOUR_COLOR
        out = parallax.strip_alpha_to_bc1(bytes(dds))
        assert struct.unpack_from('<I', out, 28)[0] == 4
        assert len(out) == 128 + (4 + 1 + 1 + 1) * 8

    def test_a_dxt1_input_is_left_alone(self):
        dds = _dds_header(4, 4, b'DXT1') + b'\x00' * 8
        assert parallax.strip_alpha_to_bc1(dds) is None
