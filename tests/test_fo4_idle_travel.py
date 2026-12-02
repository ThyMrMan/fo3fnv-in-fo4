"""A dynamic idle starts at its actor, and its travel is root motion.

See: docs/fork/fo4_idles.md#travel
"""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from external.pynifly_hkx.anim_fo4 import parse_fo4_animation
from fo4_import.app.creature.figure import hkx_motion
from fo4_import.havok import human_clip as H
from fo4_import.pipeline import work_cache
from fo4_import.spike.idles import Idles, clip_loops, played_as

EXPORT = Path(__file__).resolve().parents[1] / 'export' / 'FalloutNV.esm'
IDLES = 'characters\\_male\\idleanims\\'
WALK, STAND = IDLES + 'specialidle_nvdrunkwalk.kf', IDLES + 'chair_forwardexit.kf'
needs_export = pytest.mark.skipif(not (EXPORT / 'meshes' / WALK).exists(), reason='needs the FalloutNV.esm export')


def _loops(low: int, high: int) -> dict:
    """An idle looping `low` to `high` times."""
    return {'DATA.LoopMin': str(low), 'DATA.LoopMax': str(high), 'Model.MODL': WALK}


def test_a_repeated_section_goes_on_from_where_it_ends():
    """Three plays of a section that moves two add its travel each time; the tail follows the last."""
    motion = [(float(y), 0.0, 0.0, 0.0) for y in (0, 1, 2, 3, 4)]
    found = [s[0] for s in H.travelled_on(motion, 1, 3, 3)]
    assert found == [0, 1, 2, 3, 4, 5, 6, 7, 8]
    frames = SimpleNamespace(frame_duration=0.5)
    assert H.repeated_frames(frames, 0.5, 1.5) == (1, 3)


def test_the_turn_can_stay_in_the_body():
    """Bip01's travel is root motion; NonAccum keeps its turn when the clip turns no actor."""
    half = np.linspace(0.0, np.pi, 3) / 2
    turn = np.stack([np.cos(half), 0 * half, 0 * half, np.sin(half)], axis=1)
    travel = np.array([(5.0, 0, 0), (5, 10, 0), (5, 20, 0)])
    clip = DecodedClip('c', 1.0, 0, 1.0, np.arange(3), [BoneTrack('Bip01', travel), BoneTrack('Bip01 NonAccum', None, turn)])
    kept, motion = H.rooted(clip, False)
    assert motion == [(0.0, 0.0, 0.0, 0.0), (0.0, 10.0, 0.0, 0.0), (0.0, 20.0, 0.0, 0.0)]
    assert [t.bone for t in kept.tracks] == ['Bip01 NonAccum'] and np.array_equal(kept.tracks[0].rotations, turn)


def test_seated_and_endless_idles_move_no_actor_and_each_loop_count_has_its_file():
    """Root motion under a chair's flavor or an endless loop would carry the actor off."""
    idles = Idles.__new__(Idles)
    for seated in (False, True):
        idles.clips = SimpleNamespace(seated=lambda _, s=seated: s)
        assert [idles.travels(_loops(*n)) for n in ((0, 0), (4, 4), (255, 255))] == [not seated, not seated, False]
    assert [played_as(_loops(*n)) for n in ((0, 0), (1, 1), (4, 4), (255, 255))] == ['', '', '_x4', '_loop']


def test_an_endless_idle_plays_its_start_once_then_its_section_for_a_minute():
    """FO4 loops a clip whole, so an endless one repeats its loop section after its start until HOLD_SECONDS."""
    assert [clip_loops(_loops(*n)) for n in ((0, 0), (4, 4), (255, 255))] == [0, 4, H.FOREVER_LOOPS]
    clip = SimpleNamespace(duration=3.0, text_keys=[(1.0, 'StartLoop'), (3.0, 'EndLoop')])
    times = H.filled(clip)
    assert 1.0 + 2.0 * times >= H.HOLD_SECONDS > 1.0 + 2.0 * (times - 1)
    assert H.filled(SimpleNamespace(duration=3.0, text_keys=[])) == 1


@needs_export
def test_fnvs_drunk_walks_on_and_a_stander_starts_at_its_actor(tmp_path, monkeypatch):
    """Two loops of the walk travel as far as FNV's, all of it as root motion; a clip in place starts at the actor."""
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path / 'work')
    clips = H.HumanClips(EXPORT / 'meshes')
    made = {}
    for name, args in (('once', (WALK, 0, True)), ('twice', (WALK, 2, True)), ('stand', (STAND, 0, False))):
        clips.write(args[0], tmp_path / name, (), *args[1:])
        made[name] = (tmp_path / name).read_bytes()
    once, twice = hkx_motion(made['once']), hkx_motion(made['twice'])
    assert once[-1][1] == pytest.approx(267, abs=1) and twice[-1][1] == pytest.approx(267 + 247, abs=2)
    assert np.abs(np.diff(twice[:, 1])).max() < 10 and len(twice) == parse_fo4_animation(made['twice']).num_frames
    com = lambda raw: np.array(parse_fo4_animation(raw).tracks[clips.fo4.index[H.COM]].translations, float)
    assert np.ptp(com(made['once'])[:, 1]) < 5
    assert np.linalg.norm(com(made['stand'])[0, :2]) < 2 and not hkx_motion(made['stand']).any()
