"""The furniture viewer's checks: what it feels under a body and what it flags, on made-up sessions."""

from types import SimpleNamespace

import numpy as np

from fo4_import.app.furniture import measure as M
from fo4_import.app.furniture import sequence as S
from fo4_import.app.furniture.around import Around, cut, frame_of
from fo4_import.app.furniture.session import held_frame
from fo4_import.app.furniture.spots import FURNITURE, IDLE, Spot
from fo4_import.spike.furniture_poses import PoseClip

#: A 20 x 20 table top 10 up.
TABLE = (np.array([(-10, -10, 10), (10, -10, 10), (10, 10, 10), (-10, 10, 10)], float), np.array([(0, 1, 2), (0, 2, 3)]))


def _at(x: float = 0.0, y: float = 0.0, z: float = 0.0) -> np.ndarray:
    """A frame at a place, unturned."""
    out = np.eye(4)
    out[3, :3] = x, y, z
    return out


def _skin(bones: dict) -> tuple:
    """(our skin, FNV's) of one vertex at each of `bones` {our bone: FNV's}."""
    ours = SimpleNamespace(names=list(bones), weights=np.ones((len(bones), 1)), bones=np.arange(len(bones))[:, None],
                           placed=lambda frames: np.array([frames[n][3, :3] for n in bones]))
    weights = {n: np.eye(len(bones))[i] for i, n in enumerate(bones.values())}
    theirs = SimpleNamespace(points=np.zeros((len(bones), 3)), weights=weights,
                             placed=lambda frames: np.array([frames[n][3, :3] for n in bones.values()]))
    return ours, theirs


BONES = {'LArm_Hand': 'Bip01 L Hand', 'RArm_Hand': 'Bip01 R Hand', 'LLeg_Foot': 'Bip01 L Foot',
         'RLeg_Foot': 'Bip01 R Foot', 'Pelvis': 'Bip01 Pelvis'}
REST = {'LArm_Hand': (-5, 0, 10), 'RArm_Hand': (5, 0, 10), 'LLeg_Foot': (-5, -30, 0), 'RLeg_Foot': (5, -30, 0),
        'Pelvis': (0, -30, 60)}


def _session(kind: str = FURNITURE, clips=('PoseA_Idle1',), **moved) -> SimpleNamespace:
    """A session at the table whose body rests as REST, our bones shifted by `moved`, ours and FNV's one frame."""
    ours, theirs = _skin(BONES)
    mine = {n: _at(*np.add(p, moved.get(n, (0, 0, 0)))) for n, p in REST.items()} | {'COM': _at(*REST['Pelvis'])}
    mine['COM'] = _at(*np.add(REST['Pelvis'], moved.get('COM', (0, 0, 0))))
    own = {BONES[n]: _at(*p) for n, p in REST.items()}
    spot = Spot(kind, 'spot', clips={c: c for c in clips})
    return SimpleNamespace(spot=spot, around=Around([TABLE]), ours=SimpleNamespace(skins=[ours]),
                           theirs=SimpleNamespace(skins=[theirs]), count=lambda name: 1,
                           clip=lambda name: (SimpleNamespace(count=1),) * 2,
                           frames=lambda name, frame: (mine, own))


def _kinds(session) -> list:
    """The kinds of warnings `session`'s clip has."""
    return [kind for kind, _, _ in M.warnings(session, 'PoseA_Idle1')]


def test_a_body_resting_as_fnvs_has_no_warning():
    """Hands on the table, feet on the floor, as FNV's."""
    assert _kinds(_session()) == []


def test_hands_floating_over_a_table_are_flagged():
    """The bar lean: a hand well over the table FNV's rests on; a small rise is not."""
    assert _kinds(_session(LArm_Hand=(0, 0, 5))) == ['hand']
    assert _kinds(_session(LArm_Hand=(0, 0, 1))) == []


def test_floating_feet_and_a_body_elsewhere_are_flagged():
    """Both feet off the floor; a COM away from FNV's pelvis."""
    assert _kinds(_session(LLeg_Foot=(0, 0, 9), RLeg_Foot=(0, 0, 9))) == ['foot']
    assert _kinds(_session(COM=(0, 40, 0))) == ['place']


def test_a_spot_without_clips_and_an_idles_limbs_are_flagged():
    """Nothing to play where FNV plays something; an idle's hand away from FNV's, however high."""
    bare = _session(clips=())
    assert _kinds(bare) == []
    bare.spot.held = PoseClip('a.kf')
    assert _kinds(bare) == ['nothing']
    assert _kinds(_session(IDLE, RArm_Hand=(9, 0, 0))) == ['limb'] and _kinds(_session(IDLE)) == []


def test_under_finds_the_highest_surface_not_far_above():
    """A point over the table stands on it; beside it or well below it, on nothing."""
    points = np.array([(0.0, 0.0, 30.0), (0.0, 0.0, 5.0), (0.0, 0.0, -20.0), (50.0, 0.0, 30.0)])
    assert Around([TABLE]).under(points).tolist() == [10.0, 10.0, -np.inf, -np.inf]


def test_cut_keeps_what_is_inside_the_box():
    """A triangle over the box's edge is cut at it; one outside goes."""
    tris = np.array([[(0, 0, 0), (10, 0, 0), (0, 10, 0)], [(50, 0, 0), (60, 0, 0), (50, 10, 0)]], float)
    found = cut(tris, np.array((-1.0, -1.0, -1.0)), np.array((5.0, 20.0, 1.0)))
    assert len(found) and found[..., 0].max() == 5.0 and found[..., 0].min() == 0.0


def test_a_references_frame_turns_clockwise_and_scales():
    """A quarter turn about Z takes ahead to the right, scaled."""
    frame = frame_of((1, 100.0, 0.0, 0.0, 0.0, 0.0, np.pi / 2, 2.0, '00000001'))
    assert np.allclose((np.array((0, 1, 0, 1)) @ frame)[:3], (102.0, 0.0, 0.0))


def test_the_held_frame_is_an_enter_clips_last_and_a_loops_middle():
    """An enter animation ends at the seat; a looped idle is held halfway."""
    assert held_frame(SimpleNamespace(keys=[(0.0, 'start')], count=9)) == 8
    assert held_frame(SimpleNamespace(keys=[(0.0, 'StartLoop')], count=9)) == 4


#: A kneel: 10 frames, standing (pelvis 60 up) at frame 0, kneeling (30 up) from frame 2, FNV's loop frames 2 to 9.
KNEEL = SimpleNamespace(count=10, duration=0.9, keys=[(0.2, 'StartLoop'), (0.9, 'EndLoop')])


def _kneeling(name: str, frame: int, side: int) -> dict:
    """Pelvis and COM of KNEEL at `frame`, the same on both sides."""
    return {'COM': _at(z=60 if frame < 2 else 30), 'Bip01 Pelvis': _at(z=60 if frame < 2 else 30)}


def _sequence_session() -> SimpleNamespace:
    """A session whose one clip, 'kneel', is KNEEL on both sides."""
    spot = SimpleNamespace(fnv_clip=lambda name: PoseClip('kneel.kf'))
    return SimpleNamespace(spot=spot, borrow=lambda name: name, clip=lambda name: (KNEEL, KNEEL), local=_kneeling)


def test_a_sequence_parses_names_and_repeats():
    """Each name plays once unless it says *N."""
    assert S.parse('PoseA_Idle1*3 Exit') == [('PoseA_Idle1', 3), ('Exit', 1)]


def test_fnv_plays_its_start_once_and_its_loop_section_again():
    """Three plays: 0-8, 2-8, 2-9; a cut clip plays whole."""
    assert S.fnv_passes(KNEEL, PoseClip('kneel.kf'), 3) == [list(range(9)), list(range(2, 9)), list(range(2, 10))]
    assert S.fnv_passes(KNEEL, PoseClip('kneel.kf', piece='held'), 2) == [list(range(10))] * 2


def test_a_whole_clip_loop_that_stands_up_again_is_a_seam():
    """Ours replays the stand-up (30 units); FNV's loop stays kneeling."""
    run = S.Sequence(_sequence_session(), [('kneel', 2)])
    assert [(label, round(a), round(b)) for label, a, b in run.jumps()] == [('kneel again after 1 s', 30, 0)]
    assert [kind for kind, _, _ in run.warnings()] == ['seam']
