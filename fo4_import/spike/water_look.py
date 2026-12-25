"""A FO3 or FNV water type's own colors and fog, in a Fallout 4 WATR's visual data (DNAM).

Both games' water shaders fog what lies behind the surface by the length of
the look through the water, and turn the shallow color into the deep one by
the depth, each over one distance. The fields and formulas are in the doc.

See: docs/fork/fo4_pipeline.md#water-look
"""

import struct
from typing import NamedTuple

#: The source's visual data fields, by byte offset (FO3 and FNV, DNAM and the older DATA alike).
NEAR, SHALLOW, FALLOFF_END, AMOUNT, UNDER_NEAR = 32, 40, 128, 132, 144
#: FO4's fog, DNAM's first 52 bytes: depth, 2 colors, fog_fields' 6 shares, underwater color, amount, near, far.
FOG = struct.Struct('<f4s4s6f4s3f')
#: FO4's DNAM offsets of the reflection color and of the silt amount (absent from the older, shorter DNAM).
REFLECTION, SILT = 0x60, 0xBC
#: How far FO4's fog runs for one of the source's: its curve rises early, so this length keeps closest to a line.
RAMP = 1.5
#: Fallout4.esm's smallest depth amount, and about its narrowest shallow to deep range (a share of the depth).
MIN_DEPTH, MIN_RANGE = 18.0, 0.03


class Fog(NamedTuple):
    """A source water's fog above the surface: clear up to `near`, `amount` (0-1) at `far`, faded in over the first
    `edge` (0-1) of it."""

    near: float
    far: float
    amount: float
    edge: float


def _share(value: float) -> float:
    """`value` held to 0-1."""
    return min(max(value, 0.0), 1.0)


def fog_fields(fog: Fog) -> tuple:
    """FO4's (depth amount, color shallow range, color deep range, shallow alpha, deep alpha, alpha shallow range,
    alpha deep range) for `fog`. Ranges are shares of the depth amount left: 1 at the surface, 0 at that depth.
    See: docs/fork/fo4_pipeline.md#water-look
    """
    far, amount = max(fog.far, 1.0), _share(fog.amount)
    start = min(max(fog.near, 0.0), far)
    end = start + RAMP * (far - start)
    depth = max(end, start / (1 - MIN_RANGE), MIN_DEPTH)
    clear = 1 - start / depth
    at_surface = amount * max(-fog.near, 0.0) / (far - min(fog.near, 0.0)) * (1 - _share(fog.edge))
    return (depth, 1.0, min(1 - far / depth, 1 - MIN_RANGE), at_surface, amount, clear,
            max(min(1 - end / depth, clear - MIN_RANGE), 0.0))


def with_own_look(vanilla: bytes, source: bytes) -> bytes:
    """FO4 DNAM `vanilla` with the colors and fog of FO3/FNV visual data `source`, and no silt (it tints the bottom
    seen through the water; the source has none); its other fields stay."""
    near, far = struct.unpack_from('<2f', source, NEAR)
    edge, amount = struct.unpack_from('<2f', source, FALLOFF_END)
    under_near, under_far = struct.unpack_from('<2f', source, UNDER_NEAR)
    shallow, deep, reflection = (source[at:at + 3] + b'\0' for at in range(SHALLOW, SHALLOW + 12, 4))
    depth, *ranges = fog_fields(Fog(near, far, amount, edge))
    out = bytearray(vanilla)
    FOG.pack_into(out, 0, depth, shallow, deep, *ranges, shallow, 1.0, under_near, max(under_far, under_near + 1))
    out[REFLECTION:REFLECTION + 4] = reflection
    if len(out) > SILT:
        struct.pack_into('<f', out, SILT, 0.0)
    return bytes(out)
