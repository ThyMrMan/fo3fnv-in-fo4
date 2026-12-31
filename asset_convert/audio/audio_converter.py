"""Voice audio: decoding with ffmpeg, encoding to xWMA, and packing a line's audio and lip data into a .fuz.

An encode takes many lines in one launch. The encoder is our own
(native/src/xwma); LipGenerator.exe ships with the Creation Kit and must sit
next to its FonixData.cdf.
"""
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS, windows_cmd, to_wine_path


from asset_convert import paths


#: Sample rate voice is decoded at for xWMAEncode and LipGenerator, and ffmpeg's output options for it.
WAV_RATE = 44100
WAV_FORMAT = ('-ac', '1', '-ar', str(WAV_RATE), '-c:a', 'pcm_s16le')

# ---------------------------------------------------------------------------
# Tool detection + single-file conversion
# ---------------------------------------------------------------------------

def find_ffmpeg(ffmpeg_path: str = 'ffmpeg',
                need_decoder: str = '') -> 'str | None':
    """Return the ffmpeg executable path if found, else None.

    An explicit `ffmpeg_path` is used alone; otherwise the bundled build
    is preferred over PATH. `need_decoder` skips a candidate that cannot
    decode that codec.

    See: docs/commentary/asset_convert_audio.md#which-ffmpeg-a-run-uses
    """
    if ffmpeg_path and ffmpeg_path != 'ffmpeg':
        candidates = [ffmpeg_path]
    else:
        candidates = []
        bundled = paths.EXTERNAL / 'ffmpeg' / 'ffmpeg.exe'
        if bundled.is_file():
            candidates.append(str(bundled))
        candidates.append('ffmpeg')

    for cand in candidates:
        try:
            r = subprocess.run(
                [cand, '-version'],
                capture_output=True,
                timeout=10,
                **POPEN_FLAGS,
            )
            if b'ffmpeg version' not in r.stdout                     and b'ffmpeg version' not in r.stderr:
                continue
            if need_decoder and not _ffmpeg_has_decoder(cand, need_decoder):
                continue
            return cand
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            continue
    return None


def _ffmpeg_has_decoder(ffmpeg: str, decoder: str) -> bool:
    """True when this ffmpeg build can decode *decoder*."""
    try:
        r = subprocess.run([ffmpeg, '-hide_banner', '-decoders'],
                           capture_output=True, timeout=10, **POPEN_FLAGS)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False
    out = (r.stdout or b'') + (r.stderr or b'')
    return any(line.split()[1:2] == [decoder.encode()]
               for line in out.splitlines() if line.strip())


def generate_lip(lipgenerator: str, wav_path, text: str,
                 timeout: int = 120) -> 'bytes | None':
    """Run LipGenerator on a WAV + transcript; return the .lip bytes or None.

    LipGenerator resamples internally (writes tmp16khz.wav into its CWD), so
    the process cwd is set to the WAV's own directory — callers must give
    each parallel job a private directory. Output is <wav basename>.lip
    next to the input.
    """
    wav_path = Path(wav_path)
    # The transcript is a single command-line argument; newlines/tabs never
    # help phoneme alignment and double quotes break list2cmdline round-trip.
    clean = ' '.join(text.replace('"', "'").split())
    if not clean:
        return None
    try:
        r = subprocess.run(
            windows_cmd([lipgenerator, wav_path.name, clean]),
            cwd=str(wav_path.parent),
            capture_output=True, timeout=timeout,
            **POPEN_FLAGS,
        )
        if r.returncode != 0:
            return None
        lip_path = wav_path.with_suffix('.lip')
        if lip_path.is_file() and lip_path.stat().st_size > 0:
            return lip_path.read_bytes()
    except (subprocess.TimeoutExpired, OSError):
        pass
    return None


def pack_fuz(lip_bytes: bytes, audio_bytes: bytes) -> bytes:
    """Pack lip-sync data + xWMA audio into a Skyrim .fuz container.

    Layout: 'FUZE' magic, u32 version (1), u32 lip size, lip data, audio.
    """
    return (b'FUZE' + struct.pack('<II', 1, len(lip_bytes))
            + lip_bytes + audio_bytes)


class SilentSource(Exception):
    """A voice source that decodes to no audio at all.

    See: docs/commentary/asset_convert_audio.md#silent-voice-sources
    """


def has_samples(wav_path) -> bool:
    """True when a PCM WAV holds at least one frame."""
    with wave.open(str(wav_path)) as w:
        return w.getnframes() > 0


def voice_wav(path) -> bool:
    """Whether `path` is a WAV already in WAV_FORMAT (mono, WAV_RATE, 16-bit PCM)."""
    try:
        with wave.open(str(path)) as w:
            return (w.getnchannels(), w.getframerate(), w.getsampwidth(), w.getcomptype()) == (1, WAV_RATE, 2, 'NONE')
    except (OSError, EOFError, wave.Error):
        return False


def decode_to_wav(src_path, wav_path, ffmpeg: str, form: tuple = WAV_FORMAT) -> bool:
    """Write `src_path` to `wav_path` by ffmpeg's output options `form`; one already in WAV_FORMAT (voice_wav) is
    copied when that is asked for."""
    if form == WAV_FORMAT and Path(src_path).suffix.lower() == '.wav' and voice_wav(src_path):
        shutil.copyfile(src_path, wav_path)
        return True
    done = subprocess.run([ffmpeg, '-y', '-i', str(src_path), *form, str(wav_path)], capture_output=True,
                          timeout=60, **POPEN_FLAGS)
    return done.returncode == 0 and Path(wav_path).is_file()


def encode_xwm(xwmaencode: str, pairs: list, bit_rate: int = 48000, timeout: float = 60) -> list:
    """Encode each (WAV, .xwm path) of `pairs` with `xwmaencode` in one launch, each path through to_wine_path (the
    encoder reads a leading '/' as a switch under Wine); the .xwm bytes of each, None where none was written (a
    run stops at its first failure).
    See: docs/fork/fo4_build_speed.md#voice-batches
    """
    cmd = [xwmaencode, '-b', str(bit_rate), *(to_wine_path(str(path)) for pair in pairs for path in pair)]
    try:
        subprocess.run(windows_cmd(cmd), capture_output=True, timeout=timeout * len(pairs), **POPEN_FLAGS)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return [_written(Path(out)) for _, out in pairs]


def _written(path: Path) -> 'bytes | None':
    """The bytes of the file at `path`, None when it is missing or empty."""
    data = path.read_bytes() if path.is_file() else b''
    return data or None


def convert_file_to_xwm(src_path, dst_path, ffmpeg: str, xwmaencode: 'str | None' = None,
                        lipgenerator: 'str | None' = None, lip_text: 'str | None' = None) -> bool:
    """Convert `src_path` to `dst_path`: an .xwm, or with a transcript `lip_text` a .fuz (LipGenerator's lip and
    the audio). Decoded to WAV_FORMAT in a private folder (LipGenerator writes into its working folder); raises
    SilentSource when it holds no audio. A .fuz whose lip fails is kept as an .xwm beside it. Whether a non-empty
    file was written."""
    dst_path = Path(dst_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if not xwmaencode:
        return False
    tmp_dir = Path(tempfile.mkdtemp(prefix='voice_'))
    wav_path = tmp_dir / 'voice.wav'
    try:
        if not decode_to_wav(src_path, wav_path, ffmpeg):
            return False
        if not has_samples(wav_path):
            raise SilentSource(Path(src_path).name)
        fuz = dst_path.suffix.lower() == '.fuz'
        lip_bytes = generate_lip(lipgenerator, wav_path, lip_text) if fuz and lipgenerator and lip_text else None
        audio = encode_xwm(xwmaencode, [(wav_path, tmp_dir / 'voice.xwm')])[0]
        return audio is not None and _place(dst_path, lip_bytes, audio)
    except (subprocess.TimeoutExpired, OSError):
        return False
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _place(dst_path: Path, lip_bytes: 'bytes | None', audio: bytes) -> bool:
    """Write `audio` to `dst_path`: a .fuz with `lip_bytes` (an .xwm beside it removed), else the .xwm alone (a
    .fuz without a lip becomes an .xwm beside it); True."""
    if dst_path.suffix.lower() == '.fuz' and lip_bytes:
        dst_path.write_bytes(pack_fuz(lip_bytes, audio))
        dst_path.with_suffix('.xwm').unlink(missing_ok=True)
    else:
        dst_path.with_suffix('.xwm').write_bytes(audio)
    return True
