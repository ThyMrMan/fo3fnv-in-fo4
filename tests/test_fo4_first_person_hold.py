"""fo4_import.app.hold in first person: the camera, what it sees, its warnings; and the lossless clip reader."""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.clip_retarget import compose
from fo4_import.app.hold import first as F
from fo4_import.app.hold import trial as T
from fo4_import.app.hold.session import Session
from fo4_import.app.preview import render
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok.gun_clips import HEAVY_STILL, VIEWS, WEAPON, fo4_skeleton, planned, vanilla_worlds
from fo4_import.havok.lossless import animation
from fo4_import.spike.guns import CAMERA_Z, Guns

#: A square facing the camera, 2 across, at depth 0 (its corners' order: around).
SQUARE, HALVES = np.array([(-1.0, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]), np.array([(0, 1, 2), (0, 2, 3)])


def _look(**changed) -> F.Look:
    """A view with the weapon half on screen, `changed` fields apart."""
    return F.Look(**{**dict(shown=0.5, cut=0, near=10.0), **changed})


def _kinds(*args) -> list:
    """The kinds warned of."""
    return [kind for kind, _, _ in F.warnings(*args)]


def test_the_open_edges_are_a_meshs_rim_not_its_seams():
    """A square's middle vertex is inside it; two halves split at a UV seam are one mesh."""
    points = np.vstack([SQUARE, [(0.0, 0, 0)]])
    tris = np.array([(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])
    assert sorted(points[F.boundary(points, tris)].tolist()) == sorted(SQUARE.tolist())
    split = np.vstack([SQUARE[[0, 1, 2]], SQUARE[[0, 2, 3]]])
    assert len(F.boundary(split, np.array([(0, 1, 2), (3, 4, 5)]))) == 4


def test_a_look_counts_what_the_screen_shows():
    """A weapon ahead covers the crosshair and is on screen; one behind is not; a cut end behind the weapon is hidden."""
    camera, off = np.eye(4), (0.1, 0.2, 0.0)
    ahead, behind = SQUARE + off + (0, 0, -10), SQUARE + off + (0, 0, 10)
    arms = SQUARE * 0.1 + (0.5, 0.1, -20), HALVES
    cut = np.arange(4)
    shown = F.look(camera, (ahead, HALVES), arms, cut, None)
    assert (shown.shown, shown.cut, shown.covered) == (1.0, 0, True) and shown.near == pytest.approx(10.0)
    away = F.look(camera, (behind, HALVES), arms, cut, np.array([0.5, 2.0, -5.0]))
    assert (away.shown, away.cut) == (0.0, 4) and away.sight == pytest.approx([0.5, 2.0])


def test_the_view_is_warned_of_only_beyond_fo4s_own():
    """Off screen, cut ends and a covered crosshair where FO4's clip has none; never the sights on it while raised."""
    assert _kinds(_look(shown=0.1), _look()) == [F.OFF_SCREEN] and _kinds(_look(shown=0.1), _look(shown=0.2)) == []
    assert _kinds(_look(cut=3), _look()) == [F.CUT] and _kinds(_look(cut=3), _look(cut=2)) == []
    assert _kinds(_look(covered=True), _look()) == [F.COVERED]
    assert _kinds(_look(covered=True), _look(covered=True)) == _kinds(_look(covered=True), _look(), True) == []
    assert _kinds(_look(sight=[0.8, 0.8]), _look()) == [F.SIGHTS] and _kinds(_look(sight=[0.5, 0.5]), _look()) == []


def test_the_camera_is_at_the_sights_only_in_a_sighted_clip():
    """Our camera moves up its own up axis by our lift, FO4's by its own."""
    out = Session.__new__(Session)
    out.world = [compose(np.zeros(3), np.array([(1.0, 0, 0), (0, 0, 1), (0, -1, 0)]))]
    out.rig = SimpleNamespace(skeleton=SimpleNamespace(index={F.CAMERA: 0}))
    out.trial = SimpleNamespace(lifts=[-2.0, 1.0])
    assert out.camera('wpnidleready')[3, 2] == 0.0
    assert (out.camera('wpnidlesighted')[3, 2], out.camera('wpnidlesighted', True)[3, 2]) == (-2.0, 1.0)


def test_the_sights_lift_leaves_out_what_the_template_parts_already_add():
    """A part adding 1.42 to the camera's height is taken off the lift, and the built camera ends at FNV's eye."""
    guns = Guns.__new__(Guns)
    added = bytes(4) + (1).to_bytes(4, 'little') + CAMERA_Z.pack(1, 2, 72, 1.42, 0, 0.0)
    guns.mods, guns.builder, guns.fnv_scope = {5: [(b'DATA', added)]}, SimpleNamespace(fo4=b''), lambda *_: (None, (), None)
    assert guns.clip_lift(-1.5, [], (5,)) == pytest.approx(-2.92) and guns.clip_lift(None, [], (5,)) == 0.0
    choice = SimpleNamespace(includes=(5,), receiver=5)
    assert F.lifts(guns, {}, choice, [], -1.5) == pytest.approx([-1.5, 1.42])


def test_an_eye_sees_its_axis_in_the_middle_and_its_height_at_the_top():
    """A point straight ahead projects to the middle; one `upward` up a unit ahead to the top edge."""
    frame = compose(np.array([5.0, 6, 7]), np.eye(3))
    mvp, eye, _ = render.matrices(np.zeros(3), 1.0, render.Camera(eye=frame, upward=0.5), 16 / 9)
    at = lambda p: (lambda c: c[:2] / c[3])(mvp @ np.append(p, 1.0))
    assert at((5, 6, -3)) == pytest.approx([0, 0]) and at((5, 11, -3)) == pytest.approx([0, 1])
    assert tuple(eye) == (5, 6, 7)


def test_automatic_fire_and_bolts_are_listed_only_for_guns_that_have_them():
    """A single shot plays no WPNFireAuto, a gun without a bolt no WPNBoltCharge."""
    assert F.unplayed('wpnfireautosighted', False, True) and not F.unplayed('wpnfireautosighted', True, False)
    assert F.unplayed('wpnboltchargeready', True, False) and not F.unplayed('wpnidleready', False, False)


def test_first_person_is_the_players_entry_of_that_view():
    """The first-person actor plays perspective 1's entries; every other perspective 0's."""
    assert [a for a in T.ACTORS if T.view_of(a)] == [F.FIRST]
    entry = lambda view: {'actor': [], 'target': [1], 'flags': bytes((1, 0, view, 0))}
    third, first = entry(0), entry(1)
    assert T.winner([third, first], set(), {1}) is third and T.winner([third, first], set(), {1}, 1) is first


def test_a_heavy_gun_is_held_at_fnvs_aim_where_fo4s_arm_cannot_reach(tmp_path):
    """First person's HEAVY_STILL clips are FNV's aim for 2hh and 2hl only."""
    names = {'attack': 'attackloop', 'letter': 'a', 'sights': True}
    held = lambda cls: [p for p in planned(tmp_path, cls, names, 1) if p[0] in HEAVY_STILL]
    for cls in ('2hh', '2hl'):
        assert held(cls) == [(name, cls + 'aim', 'still') for name in HEAVY_STILL]
    assert held('2ha') == []


@pytest.mark.skipif(not (FALLOUT4_DIR / 'Data').is_dir(), reason='needs Fallout 4')
def test_a_lossless_idle_starts_where_its_shot_does():
    """The Hunting Rifle's idle (lossless) and shot (spline) share a first pose; every rotation is a unit one."""
    read = Archives(FALLOUT4_DIR / 'Data').read
    skeleton = fo4_skeleton(read(VIEWS[0].skeleton))[0]
    base = 'meshes\\actors\\character\\_1stperson\\animations\\huntingrifle\\'
    idle, shot = (animation(read(base + name)) for name in ('wpnidleready.hkx', 'wpnfiresingleready.hkx'))
    assert idle.num_frames == len(idle.tracks[0].rotations) == 176
    assert all(math.isclose(sum(v * v for v in t.rotations[0]), 1.0, abs_tol=1e-3) for t in idle.tracks)
    ours, theirs = vanilla_worlds(idle, skeleton, 0), vanilla_worlds(shot, skeleton, 0)
    for bone in (WEAPON, F.CAMERA, 'LArm_Hand'):
        at = skeleton.index[bone]
        assert np.allclose(ours[at][3, :3], theirs[at][3, :3], atol=0.1)
