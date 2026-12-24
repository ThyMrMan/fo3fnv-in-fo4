"""NaN and +/-FLT_MAX placement floats never reach LODGen, whose parser drops the worldspace."""

import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from record_convert.base.text_reader import get_float

NEG_FLT_MAX_BITS = 0xFF7FFFFF


def _f(bits):
    return struct.unpack('<f', struct.pack('<I', bits))[0]


class TestGetFloatClamp:
    """Import side: the export text is a pure dump, so poison arrives verbatim."""

    @pytest.mark.parametrize('text', [
        'nan',
        '-3.4028234663852886e+38',
        '3.4028234663852886e+38',
        'inf',
        '-inf',
    ])
    def test_poison_falls_back_to_default(self, text):
        assert get_float({'RotZ': text}, 'RotZ') == 0.0

    def test_poison_respects_explicit_default(self):
        assert get_float({'XSCL': 'nan'}, 'XSCL', 1.0) == 1.0

    @pytest.mark.parametrize('text, expected', [
        ('1.5708', 1.5708),
        ('0.0', 0.0),
        ('-227696.0', -227696.0),   # a real Tamriel-scale coordinate
        ('-309294.5312', -309294.5312),
    ])
    def test_real_values_pass_through(self, text, expected):
        assert get_float({'PosX': text}, 'PosX') == pytest.approx(expected)


class TestFormattedOutput:
    """The written line is what LODGen actually parses -- assert on that."""

    def test_unclamped_flt_max_would_have_broken_the_parser(self):
        # Guards the reason the magnitude bound exists: this value is finite,
        # so isfinite() alone lets it through, and "%.4f" then expands it to a
        # 40-digit literal outside Single's range.
        raw = _f(NEG_FLT_MAX_BITS)
        import math
        assert math.isfinite(raw)
        assert len(f'{raw:.4f}') > 40
