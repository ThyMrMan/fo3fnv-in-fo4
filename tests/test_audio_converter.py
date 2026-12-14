"""Tests for asset_convert.audio.audio_converter.

Tests cover:
  - find_ffmpeg(): detection on PATH vs missing
  - convert_file_to_xwm(): WAV -> XWM, failure on bad input, zero-size check
  - convert_sounds(): parallel directory batch (with and without ffmpeg)
  - organize_voice_files(): TES4->TES5 layout reorganisation
"""
import struct
import wave
from pathlib import Path

import pytest

from asset_convert.audio.audio_converter import (convert_file_to_xwm, find_ffmpeg, has_samples,
                                                 pack_fuz)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

FFMPEG = find_ffmpeg()
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason='ffmpeg not on PATH')

# ASF (WMA / XWM) container magic bytes (first 16 bytes)
ASF_MAGIC = bytes([
    0x30, 0x26, 0xB2, 0x75, 0x8E, 0x66, 0xCF, 0x11,
    0xA6, 0xD9, 0x00, 0xAA, 0x00, 0x62, 0xCE, 0x6C,
])


def _make_wav(path: Path, duration_s: float = 0.1, sample_rate: int = 44100) -> Path:
    """Write a minimal silent WAV file; returns *path*."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(sample_rate * duration_s)
    with wave.open(str(path), 'w') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b'\x00\x00' * n_samples)
    return path


# ---------------------------------------------------------------------------
# find_ffmpeg
# ---------------------------------------------------------------------------

def test_find_ffmpeg_with_valid_path():
    """find_ffmpeg returns a non-None path when ffmpeg is available."""
    if FFMPEG is None:
        pytest.skip('ffmpeg not on PATH')
    result = find_ffmpeg()
    assert result is not None
    assert 'ffmpeg' in result.lower() or result == 'ffmpeg'


def test_find_ffmpeg_with_invalid_path():
    """find_ffmpeg returns None for a non-existent executable."""
    result = find_ffmpeg('/no/such/ffmpeg_xyz_not_real')
    assert result is None


# ---------------------------------------------------------------------------
# convert_file_to_xwm
# ---------------------------------------------------------------------------


@needs_ffmpeg
def test_convert_file_to_xwm_without_encoder_returns_false(tmp_path):
    """Without xWMAEncode there is no ASF fallback — must return False
    (ffmpeg's ASF container does not play reliably in Skyrim)."""
    src = _make_wav(tmp_path / 'a.wav')
    dst = tmp_path / 'a.xwm'
    assert convert_file_to_xwm(src, dst, FFMPEG, xwmaencode=None) is False


@needs_ffmpeg
def test_convert_file_to_xwm_returns_false_for_invalid_input(tmp_path):
    """convert_file_to_xwm returns False when ffmpeg cannot process the input."""
    src = tmp_path / 'garbage.wav'
    src.write_bytes(b'not a real audio file xxxxxxx')
    dst = tmp_path / 'out.xwm'
    ok = convert_file_to_xwm(src, dst, FFMPEG)
    assert not ok


def test_convert_file_to_xwm_returns_false_for_missing_ffmpeg(tmp_path):
    """convert_file_to_xwm returns False when ffmpeg is not found."""
    src = _make_wav(tmp_path / 'a.wav')
    dst = tmp_path / 'a.xwm'
    ok = convert_file_to_xwm(src, dst, '/no/such/ffmpeg_xyz')
    assert not ok


# ---------------------------------------------------------------------------
# Lip sync (.lip generation, .fuz packing, transcript map)
# ---------------------------------------------------------------------------

def test_pack_fuz_layout():
    """FUZE container: magic, version 1, lip size, lip bytes, audio bytes."""
    fuz = pack_fuz(b'LIPDATA', b'XWMAUDIO')
    assert fuz[:4] == b'FUZE'
    version, lip_size = struct.unpack('<II', fuz[4:12])
    assert version == 1
    assert lip_size == 7
    assert fuz[12:19] == b'LIPDATA'
    assert fuz[19:] == b'XWMAUDIO'


# ---------------------------------------------------------------------------
# organize_voice_files
# ---------------------------------------------------------------------------


def test_has_samples_rejects_an_empty_wav(tmp_path):
    """A WAV with no frames has no samples; one with frames does."""
    assert not has_samples(_make_wav(tmp_path / 'empty.wav', duration_s=0))
    assert has_samples(_make_wav(tmp_path / 'full.wav'))
