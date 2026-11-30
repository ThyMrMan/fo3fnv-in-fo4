"""fo4_import.app.hold: which entry and file a gun plays, the hand distances, the left-hand IK and the warnings."""

import struct
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.clip_retarget import compose
from fo4_import.app.hold import ik as I
from fo4_import.app.hold import measure as M
from fo4_import.app.hold import trial as T
from fo4_import.app.hold.figure import assembled, with_left_ik
from fo4_import.havok.gun_clips import IK_LEFT, LEFT_ARM, ROLE_WEAPON

B = chr(92)


def _entry(actor: list, target: list, paths: tuple = (), view: int = 0) -> dict:
    """A subgraph entry of the weapon role."""
    return {'actor': actor, 'target': target, 'paths': list(paths), 'graph': 'G', 'flags': struct.pack('<HH', ROLE_WEAPON, view)}


def _hold(**changed) -> M.Hold:
    """A hold with both hands on the gun, `changed` fields apart."""
    return M.Hold(**{**dict(left=1.0, right=1.0, target=2.0, pull=0.0, reach=0.8, depth=0.0, weapon=np.eye(4)), **changed})


def _kinds(*args) -> list:
    """The kinds warned of."""
    return [kind for kind, _, _ in M.warnings(*args)]


def test_the_most_actor_keywords_win_then_the_most_targets():
    """An entry for an actor or target the gun or actor lacks never plays; ours wins a tie by coming first."""
    ours, plain = _entry([], [1]), _entry([], [1])
    player, two, other = _entry([9], [1]), _entry([], [1, 2]), _entry([8], [1, 2])
    entries = [ours, plain, player, two, other]
    assert T.winner(entries, set(), {1}) is ours
    assert T.winner(entries, set(), {1, 2}) is two
    assert T.winner(entries, {9}, {1, 2}) is player
    assert T.winner([_entry([], [])], set(), {1}) is None


def test_a_clip_is_its_first_folders_file(tmp_path):
    """Our folder when it has the clip, else the game's; None when no folder has it."""
    (tmp_path / 'Meshes/Ours').mkdir(parents=True)
    (tmp_path / 'Meshes/Ours/wpnidle.hkx').write_bytes(b'x')
    entry, vanilla = _entry([], [1], ('Ours', 'Theirs')), {f'meshes{B}theirs{B}wpnrun.hkx'}
    assert T.found_in(entry, 'wpnidle', tmp_path, vanilla) == f'Ours{B}wpnidle.hkx'
    assert T.found_in(entry, 'wpnrun', tmp_path, vanilla) == f'Theirs{B}wpnrun.hkx'
    assert T.found_in(entry, 'wpnwalk', tmp_path, vanilla) is None


def test_a_trial_reads_back_as_saved(tmp_path):
    """load() gives what save() wrote; None for a gun without a trial."""
    made = T.Trial('Gun', '2hr', 'AssaultRifle', 'fnv/gun.nif', ['a.nif'], {'NPC': {'wpnidle': ['a', T.FNV, 'b']}}, {'NPC': ['g', 'h']})
    made.save(tmp_path)
    assert T.Trial.load(tmp_path, 'Gun') == made
    assert T.Trial.load(tmp_path, 'Other') is None


def test_the_gap_is_to_the_triangle_not_its_corners():
    """A point over a large triangle's middle is its height away; one beside it, the edge's distance."""
    points, tris = np.array([(0.0, 0, 0), (30, 0, 0), (0, 30, 0)]), np.array([(0, 1, 2)])
    assert M.surface_gap(points, tris, np.array([8.0, 8, 2])) == pytest.approx(2.0)
    assert M.surface_gap(points, tris, np.array([8.0, -3, 0])) == pytest.approx(3.0)
    assert M.surface_gap(points, np.zeros((0, 3), int), np.zeros(3)) == np.inf


def test_depth_counts_only_points_inside():
    """A point behind the nearest vertex's normal is that deep; others are out."""
    body = [SimpleNamespace(positions=np.array([(0.0, 0, 0)]), normals=np.array([(0.0, 0, 1)]))]
    assert M.depth_in(body, np.array([(0.0, 0, -2), (0, 0, 5)])) == pytest.approx(2.0)
    assert M.depth_in(body, np.array([(0.0, 0, -50)])) == 0.0


def test_left_ik_puts_the_hand_on_its_target():
    """The hand takes the target's frame, its fingers follow and the other bones stay."""
    names = ['Root', *LEFT_ARM, 'Finger', IK_LEFT]
    at = [(0, 0, 0), (0, 0, 100), (20, 0, 100), (35, 5, 100), (40, 5, 100), (15, 25, 95)]
    dst = SimpleNamespace(names=names, index={n: i for i, n in enumerate(names)}, parents=[-1, 0, 1, 2, 3, 0])
    world = [compose(np.array(p, float), np.eye(3)) for p in at]
    out = with_left_ik(world, dst)
    assert np.allclose(out[3], world[5], atol=1e-6)
    assert np.allclose(out[4][3, :3] - out[3][3, :3], (5, 0, 0), atol=1e-6)
    assert np.linalg.norm(out[2][3, :3] - out[1][3, :3]) == pytest.approx(20.0)
    assert np.allclose(out[0], world[0]) and np.allclose(out[1][3, :3], world[1][3, :3])


def test_the_guns_bones_and_fingers_come_from_the_assembly_pose():
    """Weapon, parts, targets and fingers are the pose's first frame; the body and hands the clip's."""
    names = ['LArm_Hand', 'Weapon', 'WeaponBolt', 'WeaponIKTargetL', 'RArm_Finger11', 'CamTarget']
    clip = lambda at, frames: SimpleNamespace(duration=1.0, tracks=[
        SimpleNamespace(rotations=[[0, 0, 0, 1]] * frames, translations=[[at + f, 0, 0] for f in range(frames)]) for _ in names])
    out = assembled(clip(10, 3), clip(50, 2), names)
    assert [t.translations[2][0] for t in out.tracks] == [12, 50, 50, 50, 50, 12]


def test_a_hand_is_warned_of_only_beyond_fo4s_own():
    """A loose hand warns where FO4's is on its gun; never in a reload, nor where FO4's own hand is off."""
    assert _kinds('posea_idle1', _hold(left=6.7), _hold(left=2.4)) == ['left']
    assert _kinds('posea_idle1', _hold(left=3.0), _hold(left=2.4)) == []
    assert _kinds('posea_idle1', _hold(left=40.0), _hold(left=36.0)) == []
    assert _kinds('wpnreload', _hold(left=6.7), _hold(left=2.4)) == []


def test_a_target_off_the_hand_or_out_of_reach_warns():
    """Our moved target pulls the arm or lies beyond it, where FO4's is on its hand."""
    assert _kinds('wpnwalk', _hold(pull=33.0, reach=1.8), _hold()) == ['pull', 'reach']
    assert _kinds('wpnwalk', _hold(pull=33.0, reach=1.8), _hold(pull=20.0)) == []


def test_a_ready_clip_holding_the_gun_elsewhere_jumps():
    """A ready clip far from our idle's place warns unless FO4's own clip is as far from its idle."""
    far = compose(np.array((30.0, 0, 0)), np.eye(3))
    assert _kinds('wpnwalkbackwardready', _hold(weapon=far), _hold(), (_hold(), _hold())) == ['jump']
    assert _kinds('wpnwalkbackwardready', _hold(weapon=far), _hold(weapon=far), (_hold(), _hold())) == []
    assert _kinds('wpnwalkbackwardrelaxed', _hold(weapon=far), _hold(), (_hold(), _hold())) == []


def test_a_target_is_not_checked_with_the_ik_off():
    """No pull or reach warning where the game leaves the left-hand IK off."""
    assert _kinds('wpnwalkforwardrelaxed', _hold(pull=33.0, reach=1.8, ik=False), _hold(ik=False)) == []


def _graph(objects: dict, events: tuple = (), variables: tuple = ()) -> I.Graph:
    """A Graph of `objects` {#: (class, fields)}."""
    graph = I.Graph.__new__(I.Graph)
    graph.objects = {k: {'#': k, 'class': kind, 'fields': fields} for k, (kind, fields) in objects.items()}
    graph.events, graph.variables = list(events), list(variables)
    return graph


def _clip(name: str) -> tuple:
    """A clip generator's _graph object."""
    return 'hkbClipGenerator', {'animationName': f'Animations{B}{name}.hkx'}


def test_a_clips_places_follow_the_states_and_modifiers_above_it():
    """Under an inverted IK switch a clip is off, in a state sending the relaxed event relaxed, else on; a modifier
    only an event starts, and another machine's clips, don't count."""
    switch = ('BSIsActiveModifier', {'variableBindingSet': '#8', 'bIsActive0': 0, 'bInvertActive0': 1})
    bind = ('hkbVariableBindingSet', {'bindings': [{'memberPath': 'bIsActive0', 'variableIndex': 0, 'bindingType': 0}]})
    graph = _graph({
        '#0': ('hkbStateMachine', {'name': I.BODY, 'states': ['#1', '#2', '#3']}),
        '#1': ('hkbStateMachineStateInfo', {'enterNotifyEvents': '#9', 'generator': '#a'}),
        '#2': ('hkbModifierGenerator', {'modifier': '#7', 'generator': '#b', 'extra': '#a'}),
        '#3': ('hkbModifierGenerator', {'modifier': '#6', 'generator': '#c'}),
        '#6': ('hkbEventDrivenModifier', {'modifier': '#7', 'activeByDefault': 0}),
        '#7': switch, '#8': bind,
        '#9': ('hkbStateMachineEventPropertyArray', {'events': [{'id': 0}]}),
        '#a': _clip('WPNSprint'), '#b': _clip('WPNEquip'), '#c': _clip('WPNWalk'), '#d': _clip('Camera')},
        (I.RELAXED_EVENT,), (I.IK_ON,))
    assert graph.places() == {'wpnsprint': {I.RELAXED, I.OFF}, 'wpnequip': {I.OFF}, 'wpnwalk': {I.ON}}


def test_relaxed_turns_the_ik_off_only_under_its_wrapper():
    """Relaxed places count under the relaxed wrapper alone; the other wrapper is always off; an off-only clip always."""
    relaxed = f'Behaviors{B}NoHandIKRelaxedWeaponWrappingBehavior.hkx'
    assert I.starts_on({I.RELAXED}, 'WeaponBehavior.hkx') and not I.starts_on({I.RELAXED, I.ON}, relaxed)
    assert I.starts_on({I.RELAXED, I.ON}, relaxed, relaxes=False) and I.starts_on(set(), relaxed)
    assert I.starts_on({I.ON, I.OFF}, '') and not I.starts_on({I.OFF}, '')
    assert not I.starts_on({I.ON}, f'x{B}NoHandIKWeaponWrappingBehavior.hkx')


def test_a_clips_own_events_turn_the_ik_off_and_on():
    """From each event's time, whatever the case."""
    anim = SimpleNamespace(annotations=[SimpleNamespace(time=1.0, text='LeftHandIKActivate'),
                                        SimpleNamespace(time=0.0, text='lefthandikdeactivate')])
    assert [I.after_events(anim, t, True) for t in (0.0, 0.9, 1.0)] == [False, False, True]
