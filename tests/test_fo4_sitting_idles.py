"""FNV's sitting idle tree, and the stool poses taken from it.

See: docs/fork/fo4_pipeline.md#stools
"""

import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from fo4_import.app.furniture.session import Session
from fo4_import.app.furniture.spots import Shop
from fo4_import.app.hold.figure import Trials
from fo4_import.base.install import FALLOUT4_ESM
from fo4_import.havok.anim_props import DRAW, LOAD, UNEQUIP
from fo4_import.havok.human_clip import (ENTER, EXIT, HELD, among, leaning, loops_within, piece_events,
                                         pose_clip, rooted)
from fo4_import.spike import furniture as F
from fo4_import.spike import furniture_poses as P
from fo4_import.spike import sitting_idles as S

EXPORT = Path(__file__).resolve().parents[1] / 'export' / 'FalloutNV.esm'
needs_data = pytest.mark.skipif(not (EXPORT / 'IDLE.txt').exists() or not FALLOUT4_ESM.exists(),
                                reason='needs the FalloutNV.esm export and Fallout4.esm')
#: FNV's plain stool, a slot machine's and a blackjack table's.
STOOL, SLOTS, BLACKJACK = 0x000157E5, 0x0015AB8C, 0x00151DCA


# ---------------------------------------------------------------------------
# The tree
# ---------------------------------------------------------------------------

def _cond(func: str, value: float, p1: int = 0, flags: int = 0) -> str:
    """A CTDA's hex for FNV function `func`."""
    return struct.pack('<B3xfIII8x', flags, value, S.C.FNV.index(func), p1, 0).hex()


def _idle(fid: int, parent: int, previous: int, model: str, *conds) -> dict:
    """An IDLE record; a group's model has no .kf."""
    out = {'FormID': f'{fid:08X}', 'EditorID': f'I{fid:X}', 'Model.MODL': model, 'ANAM.Parent': f'{parent:08X}',
           'ANAM.Previous': f'{previous:08X}', 'ConditionCount': str(len(conds))}
    return out | {f'Condition[{i}].Raw': c for i, c in enumerate(conds)}


def _tree(tmp_path, recs: list) -> S.SittingIdles:
    """The tree of `recs` under Sitting (1); form list 0x50 holds furniture 0x60."""
    (tmp_path / 'FLST.txt').write_text('---RECORD_BEGIN---\nSignature=FLST\nFormID=00000050\nLNAM[0]=00000060\n'
                                       '---RECORD_END---\n', encoding='utf-8')
    records, kids = {int(r['FormID'], 16): r for r in recs}, {}
    for fid, rec in records.items():
        kids.setdefault(int(rec['ANAM.Parent'], 16), []).append(fid)
    return S.SittingIdles(SimpleNamespace(records=records, kids=kids, names={'sitting': 1}), tmp_path)


def _played(tmp_path, recs: list, furniture: int = 0, **facts) -> list:
    """The EditorIDs of `recs` that may play on `furniture` with `facts`."""
    paths = _tree(tmp_path, recs).playing(15, furniture, S.SITS, **facts)
    return [path[-1]['EditorID'] for path in paths]


def test_an_idle_naming_an_actor_is_that_actors(tmp_path):
    """No one in particular plays neither; each actor plays theirs; the player is not one of the tree's actors."""
    recs = [_idle(2, 1, 0, 'a.kf', _cond('GetIsID', 1, 0x100C187)), _idle(3, 1, 2, 'b.kf', _cond('GetIsID', 1, 0x100C1C6)),
            _idle(4, 1, 3, 'c.kf', _cond('GetIsID', 1, 0x7))]
    assert _tree(tmp_path, recs).actors() == {0x100C187, 0x100C1C6}
    assert _played(tmp_path, recs) == []
    assert _played(tmp_path, recs, **{S.ACTOR: 0x100C1C6}) == ['I3']


def test_the_first_sure_branch_in_fnvs_order_plays(tmp_path):
    """A form list's furniture takes its branch, any other the marker's."""
    recs = [_idle(3, 1, 2, 'idles', _cond('GetFurnitureMarkerID', 15)), _idle(4, 3, 0, 'b.kf'),
            _idle(2, 1, 0, 'idles', _cond('IsCurrentFurnitureObj', 1, 0x50)), _idle(5, 2, 0, 'a.kf')]
    assert (_played(tmp_path, recs, 0x60), _played(tmp_path, recs, 0x61)) == (['I5'], ['I4'])


def test_chance_lets_the_next_idle_play_too(tmp_path):
    """An idle behind chance may play, and so may the one after it."""
    recs = [_idle(2, 1, 0, 'a.kf', _cond('GetRandomPercent', 5, flags=0xA0)), _idle(3, 1, 2, 'b.kf'),
            _idle(4, 1, 3, 'c.kf')]
    assert _played(tmp_path, recs) == ['I2', 'I3']


def test_a_block_of_ors_ends_with_the_conditions(tmp_path):
    """A last condition still marked OR closes its block."""
    recs = [_idle(2, 1, 0, 'a.kf', _cond('IsLastIdlePlayed', 1, 7, 1), _cond('IsLastIdlePlayed', 1, 8, 1)),
            _idle(3, 1, 2, 'b.kf')]
    assert _played(tmp_path, recs) == ['I3']


def test_an_add_ons_first_idle_comes_before_its_masters(tmp_path):
    """The later file comes first, then the master and what follows it."""
    recs = [_idle(3, 1, 0, 'a.kf', _cond('GetRandomPercent', 0)), _idle(4, 1, 3, 'b.kf', _cond('GetRandomPercent', 0)),
            _idle(0x01000005, 1, 0, 'c.kf', _cond('GetRandomPercent', 0))]
    assert _played(tmp_path, recs) == ['I1000005', 'I3', 'I4']


# ---------------------------------------------------------------------------
# Clips
# ---------------------------------------------------------------------------

def _clip(travel: list, turn: float = 0.0) -> DecodedClip:
    """A decoded clip: Bip01 at `travel`, NonAccum turning to `turn` radians."""
    half = np.linspace(0.0, turn, len(travel)) / 2
    q = np.stack([np.cos(half), 0 * half, 0 * half, np.sin(half)], axis=1)
    return DecodedClip('c', 1.0, 0, 1.0, np.arange(len(travel)), [
        BoneTrack('Bip01', np.array(travel, float)), BoneTrack('Bip01 NonAccum', np.zeros((len(travel), 3)), q)])


def test_bip01s_travel_and_turn_become_root_motion():
    """The travel since the first frame and a turn to the nearest quarter; the body keeps what is left of it."""
    clip, motion = rooted(_clip([(5, 0, 0), (5, 10, 0), (5, 20, 0)], 3.0))
    assert [m[:3] for m in motion] == [(0, 0, 0), (0, 10, 0), (0, 20, 0)]
    assert [m[3] for m in motion] == pytest.approx([0.0, np.pi / 2, np.pi])
    (left,) = clip.tracks
    assert 2 * np.arctan2(left.rotations[-1][3], left.rotations[-1][0]) == pytest.approx(3.0 - np.pi)


def test_a_clip_whose_actor_stays_has_no_root_motion():
    """Bip01 standing still moves no actor, wherever it stands."""
    assert rooted(_clip([(5, 6, 0), (5, 6, 0)]))[1] is None


def test_a_clip_that_moves_no_actor_travels_in_its_body():
    """Bip01's travel since the first frame, unturned; a clip without Bip01 keeps its other tracks."""
    clip = leaning(_clip([(5, 0, 0), (5, 10, 0), (5, 0, 0)]))
    root = next(t for t in clip.tracks if t.bone == 'Bip01')
    assert root.translations.tolist() == [[0, 0, 0], [0, 10, 0], [0, 0, 0]]
    assert (root.rotations == (1, 0, 0, 0)).all()
    clip.tracks = [t for t in clip.tracks if t is not root]
    assert leaning(clip).tracks == clip.tracks


def test_a_piece_is_at_least_two_frames():
    """A clip without a loop section: its enter is its first two frames, its exit its last two, its hold all."""
    clip = _clip([(x, 0, 0) for x in range(6)])
    clip.times, clip.duration = np.arange(6) / 5, 1.0
    found = [pose_clip(clip, p) for p in (ENTER, HELD, EXIT)]
    assert [f.tracks[0].translations[:, 0].tolist() for f in found] == [[0, 1], [0, 1, 2, 3, 4, 5], [4, 5]]
    assert not loops_within(clip)
    clip.text_keys = [(0.2, 'StartLoop'), (0.8, 'EndLoop')]
    assert loops_within(clip)


def test_a_flavors_prop_replaces_the_held_one():
    """The held prop is put away first and comes back after the flavor's is put away."""
    held = SimpleNamespace(events=lambda keys, duration: [(0.0, LOAD + 'A'), (0.1, DRAW + 'A'), (duration, UNEQUIP)])
    found = among([(0.0, LOAD + 'B'), (1 / 30, DRAW + 'B'), (3.0, UNEQUIP)], (held,), 3.0)
    assert [e for _, e in sorted(found)] == [UNEQUIP, LOAD + 'B', DRAW + 'B', UNEQUIP, LOAD + 'A', DRAW + 'A']
    assert [t for t, e in found if e == UNEQUIP] == [0.0, pytest.approx(2.9)]
    assert [e for _, e in among([], (held,), 3.0)] == [UNEQUIP, UNEQUIP, LOAD + 'A', DRAW + 'A']


def test_a_meals_prop_comes_with_its_start_and_leaves_with_its_end():
    """Loaded and drawn in the enter, unequipped in the exit."""
    events = [(0.0, LOAD + 'Food'), (0.03, DRAW + 'Food'), (2.0, UNEQUIP)]
    assert [piece_events(events, p) for p in (ENTER, HELD, EXIT, None)] == [events[:2], [], events[2:], events]


# ---------------------------------------------------------------------------
# The poses
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def shop(tmp_path_factory):
    """FNV's spots."""
    return Shop(EXPORT, tmp_path_factory.mktemp('stools'))


@needs_data
def test_stools_take_fnvs_clips_for_them(shop):
    """A plain stool leans, talks and eats; a slot machine's plays its coin and has no meal; a blackjack one gambles."""
    poses = {fid: shop.poses.used[shop.poses.keyword(F.SIT_STOOL, fid)] for fid in (STOOL, SLOTS, BLACKJACK)}
    files = {fid: {name: c.kf.rsplit(chr(92), 1)[1] for name, c in pose.clips.items()} for fid, pose in poses.items()}
    assert files[STOOL]['PoseA_Idle1.hkx'] == 'dynamicidle_sitstool.kf' and files[STOOL]['EatIdle.hkx'] == 'sitstooleatb.kf'
    assert [files[STOOL][f'PoseA_Talk_{n}1.hkx'] for n in 'SML'] == ['sitstooltalk.kf', 'sitstooltalkb.kf',
                                                                     'sitstooltalkc.kf']
    assert files[SLOTS]['PoseA_Idle1.hkx'] == 'dynamicidle_nvsitstoolnolean.kf' and 'EatIdle.hkx' not in files[SLOTS]
    assert 'specialidle_nvinsertcoin.kf' in files[SLOTS].values()
    assert set(files[BLACKJACK]) == {*P.MOVES, 'PoseA_IdleFlavor1.hkx'}
    assert {pose.graph for pose in poses.values()} == {P.SEAT_GRAPH}


@needs_data
def test_captives_kneel_with_fnvs_hands_and_toes(shop):
    """The captive marker's own pose on the prisoner sit's graph: both hands and toes where FNV's are, the knees within
    2 of FNV's, through the hold and the turning enter."""
    key = next(k for k in shop.spots if k.startswith('furniture: FFCaptiveMarker'))
    word = shop.spots[key].words[0]
    assert shop.poses.used[word].graph == P.GRAPH and all(c.kneels for c in shop.poses.used[word].clips.values())
    session = Session(shop, Trials(shop.out, ()))
    session.pick(shop.spots[key])
    for name, frame in (('PoseA_Idle1', 0), ('EnterFromStand', 30), ('EnterFromStand', 90)):
        mine, own = session.frames(name, frame)
        apart = lambda a, b: np.linalg.norm(mine[a][3, :3] - own[b][3, :3])
        for side in 'LR':
            assert apart(f'{side}Arm_Hand', f'Bip01 {side} Hand') < 1.5
            assert apart(f'{side}Leg_Toe1', f'Bip01 {side} Toe0') < 0.5
            assert apart(f'{side}Leg_Calf', f'Bip01 {side} Calf') < 2.0


def test_wall_leans_play_fnvs_own_lean(shop):
    """Arms down as FNV's, talking and listening clips of its own, its two flavors and no smoking (smokers only)."""
    key = next(k for k in shop.spots if k.startswith('furniture: WallMarker'))
    spot = shop.spots[key]
    clips = shop.poses.used[spot.words[0]].clips
    files = [clips[n].kf.split(chr(92))[-1] for n in ('PoseA_Idle1.hkx', 'PoseA_Talk_M1.hkx', 'PoseA_Listen1.hkx')]
    assert files == ['dynamicidle_walllean.kf', 'wallleanlegdowntalka.kf', 'wallleanlegdownlistena.kf']
    assert sum('Flavor' in n for n in clips) == 2 and not any('smok' in c.kf for c in clips.values())
    session = Session(shop, Trials(shop.out, ()))
    session.pick(spot)
    mine, own = session.frames('PoseA_Idle1', 50)
    for side in 'LR':
        assert np.linalg.norm(mine[f'{side}Arm_Hand'][3, :3] - own[f'Bip01 {side} Hand'][3, :3]) < 3.0


def test_floor_sits_lean_on_fnvs_hand_and_have_no_meal(shop):
    """The right hand where FNV's is, its own fast exit, and no meal clips on a graph without meals."""
    key = next(k for k in shop.spots if k.startswith('furniture: FloorSitMarker'))
    clips = shop.poses.used[shop.spots[key].words[0]].clips
    assert clips['QuickExitToStand.hkx'].kf.endswith('sitfloorexitfast.kf') and set(P.MEAL).isdisjoint(clips)
    session = Session(shop, Trials(shop.out, ()))
    session.pick(shop.spots[key])
    mine, own = session.frames('PoseA_Idle1', 50)
    assert np.linalg.norm(mine['RArm_Hand'][3, :3] - own['Bip01 R Hand'][3, :3]) < 1.0


def test_only_a_stool_with_a_meal_allows_eating(shop):
    """The own keyword for vanilla's; AnimFurnAllowEating where FNV eats."""
    spots = {s.base: s.words for k, s in shop.spots.items() if '(slot 15)' in k}
    assert 'AnimFurnBarStool' not in {w for words in spots.values() for w in words}
    assert F.EATING in spots[STOOL] and F.EATING not in spots[SLOTS]


@needs_data
def test_the_player_keeps_vanillas_first_person_stool(shop):
    """Its first-person entry is copied for the own keyword; none for another pose."""
    human = next(list(P.subrecords(r.body)) for r, _ in P.walk(shop.builder.fo4, b'RACE') if r.form_id == P.HUMAN_SUBGRAPHS)
    (entry,) = P.first_person(human, shop.builder.keywords['AnimFurnBarStool'], 0x123)
    assert entry['target'] == [0x123] and '_1stPerson' in entry['graph']
    assert P.first_person(human, None, 0x123) == []


@needs_data
def test_the_seated_body_is_where_fnvs_is(shop):
    """Through the enter, the hold, the exit and talk: the body within 2 of FNV's pelvis; the exit ends half turned."""
    session = Session(shop, Trials(shop.out, ()), 'Male')
    session.pick(next(s for k, s in shop.spots.items() if k.startswith('furniture: Stool01L#0')))
    for name in ('EnterFromStand', 'PoseA_Idle1', 'ExitToStand', 'PoseA_Talk_S1'):
        for frame in range(0, session.count(name), 20):
            mine, own = session.frames(name, frame)
            assert np.linalg.norm(mine['COM'][3, :3] - own['Bip01 Pelvis'][3, :3]) < 2.0, (name, frame)
    assert abs(session.clip('ExitToStand')[0].motion[-1][3]) == pytest.approx(np.pi, abs=1e-3)
