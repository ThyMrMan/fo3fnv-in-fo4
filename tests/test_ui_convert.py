"""Tests for the UI conversion (asset_convert/ui/swf.py + ui_menus.py).

Hermetic: every fixture is synthesised here, so nothing needs Oblivion or
Skyrim installed. The synthetic movie mirrors the SHAPE of vanilla
messagebox.swf -- the same character ids, exports, scaling grid and AS2
initialiser pattern -- because that shape is the contract `patch_message_box`
is written against, and a test that used a simpler movie would not catch a
patch that only works by accident.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from asset_convert.ui import swf


# ---------------------------------------------------------------------------
# container
# ---------------------------------------------------------------------------


def test_parse_rejects_non_swf():
    with pytest.raises(ValueError):
        swf.Swf.parse(b'NOPE' + b'\x00' * 32)


# ---------------------------------------------------------------------------
# helpers: read back what the builders wrote
# ---------------------------------------------------------------------------


def _read_solid_fills(shape_data):
    """[(r, g, b, a)] of a DefineShape3's solid fill styles."""
    bits = _Bits(shape_data, 2)
    n = bits.u(5)
    for _ in range(4):
        bits.s(n)
    bits.align()
    count = shape_data[bits.offset]
    at = bits.offset + 1
    out = []
    for _ in range(count):
        kind = shape_data[at]
        at += 1
        assert kind == 0x00, f'fill style {hex(kind)} is not solid'
        out.append(tuple(shape_data[at:at + 4]))
        at += 4
    return out


# ---------------------------------------------------------------------------
# bit readers
# ---------------------------------------------------------------------------

class _Bits:
    def __init__(self, data, offset=0):
        self.data = data
        self.offset = offset
        self.bit = 0

    def u(self, n):
        value = 0
        for _ in range(n):
            value = (value << 1) | ((self.data[self.offset] >> (7 - self.bit)) & 1)
            self.bit += 1
            if self.bit == 8:
                self.bit = 0
                self.offset += 1
        return value

    def s(self, n):
        value = self.u(n)
        return value - (1 << n) if n and value & (1 << (n - 1)) else value

    def align(self):
        if self.bit:
            self.bit = 0
            self.offset += 1
