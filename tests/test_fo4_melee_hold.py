"""fo4_import.app.hold.melee: the roll between two grips, which meshes show it, and what a melee hold is warned of."""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.app.hold import measure as M
from fo4_import.app.hold import melee
from fo4_import.app.hold import trial as T
from fo4_import.app.hold.session import Session
from fo4_import.havok.gun_clips import WEAPON

#: Skeleton indices of the bones a grip is read from.
INDEX = {WEAPON: 0, melee.GRIP[0]: 1, melee.GRIP[1]: 2}


def _world(wrist: tuple, finger: tuple, spin: float = 0.0) -> np.ndarray:
    """World matrices of INDEX's bones: `wrist` and `finger` in the weapon's frame, the whole turned `spin` about Z."""
    out = np.stack([np.eye(4)] * 3)
    out[1, 3, :3], out[2, 3, :3] = wrist, finger
    c, s = math.cos(spin), math.sin(spin)
    turn = np.eye(4)
    turn[:2, :2], turn[3, :3] = [[c, s], [-s, c]], (5.0, 6.0, 7.0)
    return out @ turn


def _hold(**changed) -> M.Hold:
    """A hold with both hands on the weapon, `changed` fields apart."""
    return M.Hold(**{**dict(left=1.0, right=1.0, target=2.0, pull=0.0, reach=0.8, depth=0.0, weapon=np.eye(4)), **changed})


def _session() -> Session:
    """A melee Session of an L-shaped weapon whose FO4 hand comes from +X, FNV's from -X."""
    out = Session.__new__(Session)
    out.melee, out.ready, out.trial = True, melee.READY, SimpleNamespace(grip=[0.0, 0.0])
    out.world, out.rig = _world((3.0, 0, 0), (0, 0.6, 0)), SimpleNamespace(skeleton=SimpleNamespace(index=INDEX))
    out.meshes = [(np.array([(0.0, y, 0) for y in range(20)] + [(x, 20.0, 0) for x in range(10)]), None)]
    return out


def test_a_grip_is_read_in_the_weapons_own_frame():
    """The hand's direction and place, however the world is turned."""
    for spin in (0.0, 1.3):
        assert melee.grip_of(_world((-3.0, 0, 0), (0, 0.6, 0), spin), INDEX) == pytest.approx((0.0, 0.6))
    assert melee.grip_of(_world((3.0, 0, 0), (0, 0.6, 0)), INDEX)[0] == pytest.approx(180.0)


def test_a_fists_hand_is_its_graphs_blend_clips_in_every_clip():
    """The bones the graph takes are held at the blend clip; a weapon on another graph plays its own."""
    clip = lambda x: SimpleNamespace(duration=1.0, tracks=[SimpleNamespace(rotations=[(x,)] * 3, translations=[(x,)] * 3)] * 2)
    out = Session.__new__(Session)
    out.clips, out.parsed = {k: [k, 'FO4', k] for k in ('sneak', melee.FIST_BLEND)}, {'sneak': clip(1), melee.FIST_BLEND: clip(9)}
    out.rig = SimpleNamespace(fist_bones={WEAPON}, skeleton=SimpleNamespace(names=['Pelvis', WEAPON]))
    out.graphs = ['Behaviors\\PowerFistWrappingBehavior.hkx', 'Behaviors\\MeleeBehavior.hkx']
    assert [t.rotations[0][0] for t in out.posed('sneak').tracks] == [1, 9]
    assert [t.rotations[0][0] for t in out.posed('sneak', vanilla=True).tracks] == [1, 1]


def test_a_roll_is_the_short_way_round():
    """Two grips 20 degrees apart across the turn's end are 20 apart."""
    assert melee.rolled((170.0, 0), (-170.0, 5)) == pytest.approx(20.0)
    assert melee.rolled((180.0, 0), (7.0, 0)) == pytest.approx(173.0)


def test_only_a_mesh_that_looks_different_rolled_is_warned_of():
    """A hook turned half round is; a round bar and a small roll are not."""
    angles = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    bar = np.array([(math.cos(a), y, math.sin(a)) for a in angles for y in range(5)])
    hook = np.concatenate([bar, [(x, 5.0, 0.0) for x in range(40)]])
    assert melee.roll_warning((180.0, 0), (0.0, 0), bar) == []
    assert melee.roll_warning((20.0, 0), (0.0, 0), hook) == []
    assert [k for k, _, _ in melee.roll_warning((180.0, 0), (0.0, 0), hook)] == [melee.TURNED]
    assert melee.unlike(np.zeros((0, 3)), 180.0) == 0.0


def test_a_melee_hold_is_warned_of_hands_torso_and_roll_only():
    """No target or jump warnings; the roll only in the ready clip, and only of FNV's own mesh."""
    session, far = _session(), _hold(pull=50.0, right=9.0, depth=9.0)
    kinds = [k for k, _, _ in session.warned('attack', far, _hold(), (_hold(), _hold()))]
    assert kinds == ['right', 'torso']
    assert [k for k, _, _ in session.warned('idle', _hold(), _hold(), (None, None))] == [melee.TURNED]
    session.trial.grip = []
    assert session.warned('idle', _hold(), _hold(), (None, None)) == []


def test_a_melee_weapon_has_no_left_hand_ik():
    """Whatever the graph says of a clip of that name."""
    assert Session.ik_on(_session(), 'idle', 0) is False


def test_converted_lists_the_kind_asked_for(monkeypatch):
    """Guns, melee or both."""
    monkeypatch.setattr(T, 'converted_guns', lambda export, names: ['gun'])
    monkeypatch.setattr(melee, 'weapons', lambda export, names: ['blade'])
    assert [T.converted(None, [], kind) for kind in T.KINDS] == [['gun', 'blade'], ['gun'], ['blade']]


def test_a_melee_trial_reads_its_grip_back(tmp_path):
    """load() gives the grip save() wrote."""
    made = T.Trial('Axe', '2hm', 'BaseballBat', 'fnv/axe.nif', ['bat.nif'], grip=[12.5, 3.0])
    made.save(tmp_path)
    assert T.Trial.load(tmp_path, 'Axe') == made
