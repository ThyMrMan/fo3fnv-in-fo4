"""Sounds heard in both ears keep their two channels, and the game folder's loose audio reaches the export.

See: docs/fork/fo4_pipeline.md#sounds-all-around
See: docs/fork/fo4_radio.md#stereo-songs
"""

import struct
import wave
from collections import Counter
from types import SimpleNamespace

import pytest

from asset_convert.audio.mp3_length import mp3_channels, mp3_duration
from asset_convert.sources import bsa_extract as BE
from fo4_import.spike import build_finish as BF
from fo4_import.spike import stereo_files as SF

#: An MPEG-1 layer III header at 128 kbps and 44.1 kHz with its channel mode left out, and that frame's bytes.
MP3_HEADER, MP3_FRAME = b'\xff\xfb\x90', 417


def write_recording(path, count):
    """A recording of `count` channels at `path`, of the kind its suffix names."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == '.wav':
        with wave.open(str(path), 'wb') as out:
            out.setparams((count, 2, 44100, 0, 'NONE', ''))
            out.writeframes(bytes(8))
    elif path.suffix == '.ogg':
        path.write_bytes(b'OggS' + bytes(SF.OGG_CHANNELS_AT - 4) + bytes([count]) + struct.pack('<I', 44100))
    else:
        mode = {1: 3, 2: 1}[count] << 6
        path.write_bytes((MP3_HEADER + bytes([mode])).ljust(MP3_FRAME, b'\0') * 2)


@pytest.mark.parametrize('kind', ['.wav', '.ogg', '.mp3'])
@pytest.mark.parametrize('count', [1, 2])
def test_a_recordings_channels_are_read_from_its_header(tmp_path, kind, count):
    """Each kind of recording the games ship tells its channels."""
    write_recording(tmp_path / f'a{kind}', count)
    assert SF.channels(tmp_path / f'a{kind}') == count


def test_an_mp3s_channels_need_a_frame(tmp_path):
    """A file with no frame has 0 channels and no length; one frame's length is 1,152 samples."""
    (tmp_path / 'none.mp3').write_bytes(b'nothing here')
    write_recording(tmp_path / 'two.mp3', 2)
    assert mp3_channels(str(tmp_path / 'none.mp3')) == 0 == mp3_duration(str(tmp_path / 'gone.mp3'))
    assert mp3_duration(str(tmp_path / 'two.mp3')) == pytest.approx(2 * 1152 / 44100)


def test_only_a_two_channel_recording_of_a_stereo_sound_is_made_in_stereo(tmp_path, monkeypatch):
    """The rest goes through the voice step: one channel recorded, or played from a spot."""
    made = {}
    monkeypatch.setattr(BF, '_voice', lambda *_: None)
    monkeypatch.setattr(BF.master_copies, 'master_dirs', lambda _: [])
    monkeypatch.setattr(BF.master_copies, 'master_sound', lambda *_: False)
    monkeypatch.setattr(BF, 'music_of', lambda _: SimpleNamespace(jobs=[]))
    monkeypatch.setattr(BF.voice, 'convert', lambda jobs, _: made.setdefault('voice', [j[1].stem for j in jobs]))
    monkeypatch.setattr(BF, 'convert_stereo', lambda jobs: made.setdefault('stereo', [j.dest.stem for j in jobs]))
    jobs = []
    for name, count in (('song', 2), ('click', 1), ('door', 2)):
        write_recording(tmp_path / f'{name}.wav', count)
        jobs.append((tmp_path / f'{name}.wav', tmp_path / f'{name}.xwm', ''))
    write_recording(tmp_path / 'hum.wav', 1)
    (tmp_path / 'made').mkdir()
    (tmp_path / 'made/hum.xwm').write_bytes(b'older')
    jobs.append((tmp_path / 'hum.wav', tmp_path / 'made/hum.wav', None))
    sounds = SimpleNamespace(jobs=jobs, stereo={jobs[0][1], jobs[1][1]})
    BF._sounds(SimpleNamespace(sounds=sounds, counts=Counter()), tmp_path, tmp_path, 'A.esm')
    assert made == {'stereo': ['song'], 'voice': ['click', 'door']}
    assert [p.name for p in (tmp_path / 'made').iterdir()] == ['hum.wav']


def test_the_game_folders_loose_songs_reach_the_export(tmp_path, monkeypatch):
    """Songs, effects and music are taken once, beside the archive's files; voices and other plugins' runs take none."""
    data, export = tmp_path / 'Data', tmp_path / 'export'
    for name in ('Music/Base/a.mp3', 'Sound/songs/radionv/B.mp3', 'Sound/songs/list.txt', 'Sound/fx/c.wav',
                 'Sound/Voice/Mod.esp/d.ogg'):
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        (data / name).write_bytes(b'loose')
    packed = export / 'Game.esm/sound/fx/c.wav'
    packed.parent.mkdir(parents=True)
    packed.write_bytes(b'archive')
    monkeypatch.setattr(BE, '_is_masterless', lambda _, plugin: plugin == 'Game.esm')
    assert not BE.extract_loose_audio('Mod.esp', data, export, 'Mod.esp')['copied']
    for copied, cached in ((2, 1), (0, 3)):
        stats = BE.extract_loose_audio('Game.esm', data, export, 'Game.esm')
        assert (stats['copied'], stats['cached']) == (copied, cached)
    found = sorted(p.relative_to(export).as_posix().lower() for p in export.rglob('*') if p.is_file())
    assert found == ['game.esm/music/base/a.mp3', 'game.esm/sound/fx/c.wav', 'game.esm/sound/songs/radionv/b.mp3']
    assert packed.read_bytes() == b'archive'
