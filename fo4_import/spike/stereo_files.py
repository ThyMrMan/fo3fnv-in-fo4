"""Music, songs and sounds heard in both ears as Fallout 4's: stereo .xwm at 48 kHz.

The voice step makes one channel, which the lip generator needs. A battle loop has its intro mixed over its start.

See: docs/fork/fo4_pipeline.md#music-files
"""

import struct
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np

from asset_convert.audio.audio_converter import decode_to_wav, encode_xwm, find_ffmpeg
from asset_convert.audio.mp3_length import mp3_channels, mp3_duration
from asset_convert.paths import XWMA_ENC
from core.build_resources import profile_cores
from fo4_import.pipeline.stage_timer import counted
from fo4_import.spike.voice import ogg_seconds

#: A music file's sample rate and channels, and ffmpeg's output options for them.
RATE, CHANNELS = 48000, 2
MUSIC_FORMAT = ('-ac', str(CHANNELS), '-ar', str(RATE), '-c:a', 'pcm_s16le')
#: Seconds of a loop kept past its end, so the player reaches the end before the file does.
SPARE = 0.5
#: The largest 16-bit sample.
FULL = 32767
#: The bytes of a .wav or .ogg its form is read from, and an .ogg's channel count there (Vorbis identification header).
HEADER, OGG_CHANNELS_AT = 4096, 39


class StereoFile(NamedTuple):
    """One file to make: `source` at `gain` dB, with `intro` at `intro_gain` dB over its start when there is one."""

    #: The recording.
    source: Path
    #: The .xwm written.
    dest: Path
    #: The recording's change of level.
    gain: float = 0.0
    #: What plays over its start.
    intro: 'Path | None' = None
    #: The intro's change of level.
    intro_gain: float = 0.0


def seconds(path: Path) -> float:
    """How long recording `path` (.mp3, .ogg or .wav) plays."""
    kind = path.suffix.lower()
    if kind == '.wav':
        with wave.open(str(path)) as recording:
            return recording.getnframes() / recording.getframerate()
    return mp3_duration(str(path)) if kind == '.mp3' else ogg_seconds(path.read_bytes())


def channels(path: Path) -> int:
    """How many channels recording `path` (.mp3, .ogg or .wav) has; 0 for one that is none of those."""
    with open(path, 'rb') as handle:
        head = handle.read(HEADER)
    if head[:4] == b'RIFF':
        return struct.unpack_from('<H', head, head.find(b'fmt ') + 10)[0]
    return head[OGG_CHANNELS_AT] if head[:4] == b'OggS' else mp3_channels(str(path))


def is_stereo(path: Path) -> bool:
    """Whether `path` is an .xwm file of two channels."""
    head = b''
    if path.is_file():
        with open(path, 'rb') as handle:
            head = handle.read(64)
    at = head.find(b'fmt ')
    return at >= 0 and struct.unpack_from('<H', head, at + 10)[0] == CHANNELS


def mixed(loop: np.ndarray, intro: np.ndarray) -> np.ndarray:
    """`intro` over `loop` repeated to their lengths and SPARE."""
    out = loop[np.arange(len(loop) + len(intro) + round(SPARE * RATE)) % len(loop)]
    out[:len(intro)] += intro
    return out


def _samples(wav: Path, gain: float) -> np.ndarray:
    """The samples of 16-bit stereo `wav` changed by `gain` dB, a row each."""
    with wave.open(str(wav)) as recording:
        data = recording.readframes(recording.getnframes())
    return np.frombuffer(data, np.int16).reshape(-1, CHANNELS) * 10 ** (gain / 20)


def _made(job: StereoFile, folder: Path, ffmpeg: str) -> 'Path | None':
    """`job`'s sound as a WAV in `folder`, turned down as a whole when it would clip; None when a recording does not
    decode."""
    sources = [(job.source, job.gain), *([(job.intro, job.intro_gain)] if job.intro else [])]
    wavs = [folder / f'{i}.wav' for i in range(len(sources))]
    if not all(decode_to_wav(path, wav, ffmpeg, MUSIC_FORMAT) for (path, _), wav in zip(sources, wavs)):
        return None
    if not (job.intro or job.gain):
        return wavs[0]
    parts = [_samples(wav, gain) for (_, gain), wav in zip(sources, wavs)]
    out, sound = folder / 'made.wav', mixed(*parts) if job.intro else parts[0]
    sound *= min(1.0, FULL / max(np.abs(sound).max(initial=0), 1.0))
    with wave.open(str(out), 'wb') as recording:
        recording.setparams((CHANNELS, 2, RATE, 0, 'NONE', ''))
        recording.writeframes(sound.astype(np.int16).tobytes())
    return out


def _convert(job: StereoFile, ffmpeg: str) -> bool:
    """Write `job`'s file; whether it was."""
    with tempfile.TemporaryDirectory(prefix='music_') as folder:
        wav = _made(job, Path(folder), ffmpeg)
        audio = encode_xwm(str(XWMA_ENC), [(wav, Path(folder) / 'made.xwm')])[0] if wav else None
    if audio:
        job.dest.parent.mkdir(parents=True, exist_ok=True)
        job.dest.write_bytes(audio)
    return bool(audio)


def convert_stereo(jobs: list) -> int:
    """Make each file of `jobs` that is missing or has one channel; how many."""
    todo, ffmpeg = [job for job in jobs if not is_stereo(job.dest)], find_ffmpeg(need_decoder='vorbis')
    with ThreadPoolExecutor(profile_cores()) as pool:
        return sum(counted(pool.map(lambda job: _convert(job, ffmpeg), todo), len(todo), 'stereo files'))
