"""Battle music by place: whose battle sets play where, the looping tracks, the plugin's list and the music files.

See: docs/fork/fo4_pipeline.md#battle-music
"""

import struct
import wave
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.pipeline.master_copies import master_music
from fo4_import.spike import battle_music as BM
from fo4_import.spike import music as MU
from fo4_import.spike import stereo_files as MF
from record_convert.base.plugin_reader import subrecords


class Writer:
    """Records by FormID as (signature, [(tag, data)]); ids counted up, one per (site, key)."""

    def __init__(self):
        """Nothing written."""
        self.records, self.ids = {}, {}

    def derive_formid(self, site, key):
        """A stable id for (site, key)."""
        return self.ids.setdefault((site, key), 0x800 + len(self.ids))

    own_formid = derive_formid

    def add_record(self, sig, data):
        """Keep the record."""
        self.records[struct.unpack_from('<I', data, 12)[0]] = (sig, list(subrecords(data[24:])))


def ref(value):
    """A FormID subrecord's data."""
    return struct.pack('<I', value)


#: Two battle sets (1, 2: with an intro and outro), a dungeon set with a battle loop (3) and a location set (4).
SETS = {1: [(b'NAM1', struct.pack('<i', 0)), (b'NAM2', b'bttl\\one.mp3\0'), (b'NAM8', struct.pack('<f', -10.0))],
        2: [(b'NAM1', struct.pack('<i', 0)), (b'NAM2', b'bttl\\two.mp3\0'), (b'NAM8', struct.pack('<f', -10.0)),
            (b'HNAM', ref(0x51)), (b'INAM', ref(0x52))],
        3: [(b'NAM1', struct.pack('<i', MU.DUNGEON)), (b'NAM2', b'dngn\\high.mp3\0'), (b'NAM3', b'dngn\\low.mp3\0')],
        4: [(b'NAM1', struct.pack('<i', MU.LOCATION))]}


@pytest.fixture
def music(monkeypatch):
    """A Music of SETS and controllers: 0x10 of a dungeon set and battle sets, 0x11 of a location set and battle sets,
    0x12 of a location set alone; region 0x70 has battle set 1, cell 0xCE hears it. A second a file."""
    monkeypatch.setattr(BM, 'seconds', lambda path: 10.0 if 'intro' in str(path) else 40.5)
    monkeypatch.setattr(BM, 'export_file', lambda root, *parts: Path(root, *parts))
    monkeypatch.setattr(BM, 'plugin_stem', lambda export_dir: 'Mod')
    monkeypatch.setattr(BM, 'acoustics_of', lambda builder: SimpleNamespace(regions_at=lambda cell: (0x99, 0x70) if cell == 0xCE else (0,)))
    out = object.__new__(MU.Music)
    records = {0x51: {'FNAM.Filename': 'intro', 'SNDD.StaticAttenuation': '900'}, 0x52: {'FNAM.Filename': 'outro'}}
    sounds = SimpleNamespace(records=records, export_dir='e', files=lambda rec: [f'{rec["FNAM.Filename"]}/{n}.ogg' for n in 'abc'])
    out.builder = SimpleNamespace(writer=Writer(), counts=Counter(), factions={}, sounds=sounds, export_dir=Path('e'), data_dir=Path('d'))
    out.made, out.tracks, out.lists, out.jobs, out.defaults = {}, {}, {}, [], b''
    out.musc = {7: {'EditorID': 'DefaultBattle', 'FNAM.FileName': 'battle\\'}}
    dungeon, place = [(b'LNAM', ref(3)), (b'GNAM', ref(1))], [(b'LNAM', ref(4))]
    out.fnv = {**SETS, 0x10: dungeon, 0x11: [*place, (b'GNAM', ref(1)), (b'GNAM', ref(2))], 0x12: place}
    out.files = lambda name: [name] if name.endswith('.mp3') and 'gone' not in name else []
    out.battles = object.__new__(BM.BattleMusic)
    out.battles.__dict__.update(music=out, made={}, places={}, heard={}, regions={0x70: [1]})
    return out


def plays(music, battle):
    """The file names a battle type's tracks play."""
    tracks = [dict(music.builder.writer.records[t][1]) for t in music.lists[battle]]
    return [t.get(b'ANAM', b'\0').rstrip(b'\0').decode().rsplit('\\', 1)[-1] for t in tracks]


def test_a_place_plays_its_dungeon_sets_loop_else_its_controllers_else_its_regions(music):
    """A controller of dungeon sets alone keeps to theirs; one without battle sets takes the first region's heard at
    its cell that has any, and the default elsewhere."""
    battles = music.battles
    assert plays(music, battles.of(0x10)) == ['high.wav']
    assert plays(music, battles.of(0x11)) == ['one.wav', 'two_c.wav']
    assert battles.of(0x12) == 0 and battles.of(0x99) == 0
    assert [battles.owner(0x10, 0xCE), battles.owner(0x12, 0xCE), battles.owner(0x12, 0xAA)] == [0x10, 0x70, 0]
    subs = dict(music.builder.writer.records[battles.of(0x11)][1])
    assert (subs[b'FNAM'], subs[b'PNAM'], subs[b'WNAM']) == (ref(0x24), struct.pack('<HH', 8, 10000), struct.pack('<f', 3.0))


def test_a_battle_set_repeats_what_follows_its_intro_and_ends_in_its_outro(music):
    """The loop starts with the intro over it, both turned to the place music's level; the outro starts at any second."""
    track = dict(music.builder.writer.records[music.battles._track(2, (), 0)][1])
    assert track[b'LNAM'] == struct.pack('<ffI', 10.0, 50.5, BM.REPEATS)
    assert track[b'BNAM'] == b'data\\Music\\FNV\\battle\\c.wav\0'
    assert struct.unpack('<51f', track[b'FNAM']) == (*map(float, range(1, 51)), 50.5)
    mixed = next(job for job in music.jobs if job.intro)
    assert (mixed.gain, mixed.intro_gain, mixed.intro) == (-4.0, -3.0, Path('e/sound/intro/c.ogg'))
    assert mixed.dest == Path('d/Music/FNV/battle/two_c.xwm')


def test_the_default_battle_is_dobjs_folder_with_its_finales_else_silence(music):
    """FO3's files each end in the one of the same name in `finale`; FNV ships none and plays nothing."""
    assert plays(music, music.battles.of(0)) == ['']
    music.battles.made.clear()
    music.defaults = struct.pack('<11I', *[0] * 10, 7)
    music.files = lambda name: {'battle\\': ['battle\\a.mp3', 'battle\\b.mp3'],
                                'battle\\finale\\a.mp3': ['battle\\finale\\a.mp3']}.get(name, [])
    battle = music.battles.of(0)
    first, second = (dict(music.builder.writer.records[t][1]) for t in music.lists[battle])
    assert first[b'BNAM'] == b'data\\Music\\FNV\\battle\\finale\\a.wav\0' and b'LNAM' not in first
    assert len(first[b'FNAM']) == 4 * 41 and b'BNAM' not in second


def test_the_list_names_each_battle_type_before_its_places(music):
    """One list a plugin, a battle type (priority 8) then the places it plays over; none without a place."""
    music.battles.write()
    assert not [sig for sig, _ in music.builder.writer.records.values() if sig == 'FLST']
    music.battles.places = {0x21: 0x11, 0x20: 0x10, 0x22: 0x11, 0x23: 0}
    music.battles.write()
    subs = next(subs for sig, subs in music.builder.writer.records.values() if sig == 'FLST')
    of = music.battles.of
    groups = sorted([(of(0x10), 0x20), (of(0x11), 0x21, 0x22), (of(0), 0x23)])
    assert [struct.unpack('<I', v)[0] for t, v in subs if t == b'LNAM'] == [form for group in groups for form in group]


def write_wav(path, samples):
    """`samples` as a 48 kHz stereo WAV at `path`."""
    with wave.open(str(path), 'wb') as out:
        out.setparams((2, 2, MF.RATE, 0, 'NONE', ''))
        out.writeframes(samples.astype(np.int16).tobytes())


def test_a_mixed_file_repeats_from_the_intros_end_without_a_seam():
    """What plays at the loop's end plays at its beginning, the intro's end."""
    loop, intro = np.arange(2 * MF.RATE).reshape(-1, 2) * 1.0, np.ones((1000, 2))
    out = MF.mixed(loop, intro)
    assert len(out) == len(loop) + 1000 + MF.SPARE * MF.RATE
    assert (out[:1000] == loop[:1000] + 1).all() and (out[1000:1000 + 20000] == out[1000 + len(loop):][:20000]).all()


def test_music_is_turned_down_rather_than_clipped(tmp_path, monkeypatch):
    """A gain past full level scales the whole file to it; one in reach is applied as it is."""
    monkeypatch.setattr(MF, 'decode_to_wav', lambda source, wav, ffmpeg, form: bool(wav.write_bytes(source.read_bytes())))
    write_wav(tmp_path / 'in.wav', np.array([[20000, -10000], [0, 5000]]))
    for gain, top in ((6.0, MF.FULL), (-6.0, 10023)):
        made = MF._made(MF.StereoFile(tmp_path / 'in.wav', tmp_path / 'x.xwm', gain), tmp_path, 'ffmpeg')
        samples = MF._samples(made, 0.0)
        assert samples[0, 0] == top and abs(samples[0, 1] + top / 2) <= 1


def test_only_a_file_not_yet_in_stereo_is_made(tmp_path):
    """An older build's one-channel file is made again; a master's stereo one stands for this build's copy of it."""
    head = b'RIFF....XWMAfmt ' + struct.pack('<IHHI', 18, 0x161, 2, 48000) + bytes(40)
    one, two = tmp_path / 'one.xwm', tmp_path / 'master/Music/two.xwm'
    two.parent.mkdir(parents=True)
    one.write_bytes(head[:22] + b'\1\0' + head[24:])
    two.write_bytes(head)
    assert not MF.is_stereo(one) and MF.is_stereo(two) and not MF.is_stereo(tmp_path / 'gone.xwm')
    data, own = tmp_path / 'data', tmp_path / 'export'
    old = data / 'Music/two.xwm'
    old.parent.mkdir(parents=True)
    old.write_bytes(b'old')
    masters = [tmp_path / 'master']
    assert not master_music(MF.StereoFile(own / 'music/two.mp3', old), own, data, masters) and old.exists()
    assert master_music(MF.StereoFile(tmp_path / 'other/two.mp3', old), own, data, masters) and not old.exists()
