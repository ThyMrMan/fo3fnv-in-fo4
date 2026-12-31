"""Our xWMA encoder (native/src/xwma): the layout Microsoft's decoder plays, and only the measured setups."""

import struct
import subprocess
import wave

import numpy as np
import pytest

from asset_convert.audio.audio_converter import convert_file_to_xwm
from asset_convert.paths import XWMA_ENC

pytestmark = pytest.mark.skipif(not XWMA_ENC.is_file(), reason='native/dist xwma_enc not built')


def tone(path, rate: int = 44100, channels: int = 1) -> None:
    """Half a second of a 440 Hz tone as 16-bit PCM WAV."""
    t = np.arange(rate // 2) / rate
    samples = (np.sin(2 * np.pi * 440 * t) * 12000).astype('<i2')
    with wave.open(str(path), 'wb') as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(np.repeat(samples, channels).tobytes())


def chunks(data: bytes) -> dict:
    """{chunk id: body} of a RIFF file."""
    out, at = {}, 12
    while at + 8 <= len(data):
        cid, size = data[at:at + 4], struct.unpack_from('<I', data, at + 4)[0]
        out[cid] = data[at + 8:at + 8 + size]
        at += 8 + size + (size & 1)
    return out


@pytest.mark.parametrize('rate, channels, packet', [(44100, 1, 2230), (48000, 2, 1008)])
def test_the_voice_and_music_setups_write_xwma(tmp_path, rate, channels, packet):
    """Mono 44.1 kHz and stereo 48 kHz at 48 kbps: RIFF XWMA, format 0x161, one dpds entry per packet."""
    tone(tmp_path / 'in.wav', rate, channels)
    done = subprocess.run([str(XWMA_ENC), '-b', '48000', str(tmp_path / 'in.wav'), str(tmp_path / 'out.xwm')],
                          capture_output=True)
    assert done.returncode == 0, done.stderr
    data = (tmp_path / 'out.xwm').read_bytes()
    assert data[:4] == b'RIFF' and data[8:12] == b'XWMA'
    parts = chunks(data)
    assert struct.unpack_from('<HHIIH', parts[b'fmt ']) == (0x161, channels, rate, 6000, packet)
    dpds = struct.unpack(f'<{len(parts[b"dpds"]) // 4}I', parts[b'dpds'])
    assert len(parts[b'data']) % packet == 0 and len(dpds) == len(parts[b'data']) // packet
    assert list(dpds) == sorted(dpds) and dpds[-1] >= 2 * channels * rate // 2


@pytest.mark.parametrize('rate, channels, packet', [(44100, 1, 2230), (48000, 2, 1008)])
def test_every_packet_but_the_first_goes_on_with_a_frame(tmp_path, rate, channels, packet):
    """A frame ending exactly at a packet's edge makes Microsoft's decoder add a blank one, and quiet ones must not
    outnumber the 4-bit count: 80 s of noise and silence decode to as many frames as dpds and the packets count."""
    sound = np.random.default_rng(1).normal(0, 3000, (rate * 80, channels))
    sound[rate * 30:rate * 45] = 0
    with wave.open(str(tmp_path / 'in.wav'), 'wb') as out:
        out.setparams((channels, 2, rate, 0, 'NONE', ''))
        out.writeframes(sound.astype('<i2').tobytes())
    subprocess.run([str(XWMA_ENC), str(tmp_path / 'in.wav'), str(tmp_path / 'out.xwm')], check=True, capture_output=True)
    parts = chunks((tmp_path / 'out.xwm').read_bytes())
    heads = [struct.unpack_from('>I', parts[b'data'], at)[0] for at in range(0, len(parts[b'data']), packet)]
    assert all(head >> 12 & 0xFFF for head in heads[1:]) and not heads[0] >> 12 & 0xFFF
    frames = sum(head >> 24 & 15 for head in heads) - 1
    assert struct.unpack('<I', parts[b'dpds'][-4:])[0] == frames * 2048 * 2 * channels
    assert frames == -(-(rate * 80 + 2 * 2048) // 2048)


@pytest.mark.parametrize('rate, channels, bits', [(44100, 1, '64000'), (22050, 1, '48000'), (44100, 2, '48000')])
def test_unmeasured_setup_refused(tmp_path, rate, channels, bits):
    """A setup whose packet size xWMAEncode was never measured at fails with a message and writes nothing."""
    tone(tmp_path / 'in.wav', rate, channels)
    done = subprocess.run([str(XWMA_ENC), '-b', bits, str(tmp_path / 'in.wav'), str(tmp_path / 'out.xwm')],
                          capture_output=True)
    assert done.returncode == 1 and b'unsupported' in done.stderr
    assert not (tmp_path / 'out.xwm').exists()


def test_voice_conversion_runs_it(tmp_path):
    """convert_file_to_xwm drives it with xWMAEncode's arguments."""
    tone(tmp_path / 'in.wav')
    assert convert_file_to_xwm(tmp_path / 'in.wav', tmp_path / 'line.xwm', 'ffmpeg', str(XWMA_ENC))
    assert (tmp_path / 'line.xwm').read_bytes()[8:12] == b'XWMA'
