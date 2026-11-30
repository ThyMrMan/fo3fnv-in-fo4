"""The creature viewer's checks: what they flag, on made-up sessions and clips (fo4_import/app/creature)."""

from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.kf_decode import BoneTrack
from fo4_import.app.creature import figure as F
from fo4_import.app.creature import measure as M
from fo4_import.app.creature import report as R
from fo4_import.app.creature import session as S
from fo4_import.app.creature.trial import Sounds, Trial, unused


# ---------------------------------------------------------------------------
# Stand-ins
# ---------------------------------------------------------------------------

def _at(x: float = 0.0, y: float = 0.0, z: float = 0.0) -> np.ndarray:
    """A frame at a place, unturned."""
    out = np.eye(4)
    out[3, :3] = x, y, z
    return out


def _clip(frames: list, motion=None, keys: tuple = (), tracks: dict = None) -> SimpleNamespace:
    """A clip of `frames` ({bone: frame} each) a second long."""
    motion = np.zeros((len(frames), 4)) if motion is None else np.array(motion, float)
    return SimpleNamespace(frames=frames, count=len(frames), duration=1.0, motion=motion, keys=keys, tracks=tracks or {})


def _session(clips: dict, **trial) -> SimpleNamespace:
    """A session over {role: (our clip, FNV's)}, its one drawn bone `Head` under `Root`."""
    made = Trial('folder', 'FNVThing', {role: role + '.kf' for role in clips}, {}, **trial)
    nodes = {'Root': ('', np.eye(4)), 'Head': ('Root', _at(z=10.0))}
    theirs = SimpleNamespace(nodes=nodes, drawn=lambda: set(nodes))
    return SimpleNamespace(
        trial=made, theirs=theirs, sides=np.array([10.0, 10.0, 10.0]), clip=clips.get, rest=({'Root': _at(), 'Head': _at()},),
        ours=SimpleNamespace(frames=lambda clip, f: clip.frames[f]), travel=S.Session.travel,
        frames=lambda role, f: tuple(c.frames[f] for c in clips[role]),
        points=lambda role, f: tuple(np.array([c.frames[f]['Head'][3, :3]]) for c in clips[role]))


def _still(count: int = 3, head=0.0) -> list:
    """`count` frames of a head `head` to the side."""
    return [{'Root': _at(), 'Head': _at(x=head, z=10.0)}] * count


def _kinds(found: list) -> list:
    """The kinds of warnings `found`."""
    return [kind for kind, _, _ in found]


# ---------------------------------------------------------------------------
# Poses
# ---------------------------------------------------------------------------

def test_a_clip_posed_as_fnvs_has_no_warning():
    """The same frames on both sides pass every check."""
    assert M.warnings(_session({'Idle': (_clip(_still()), _clip(_still()))}), 'Idle') == []


def test_a_moved_bone_and_vertex_are_told():
    """A head two units low is a bone, a body and a floor warning."""
    low = [{'Root': _at(), 'Head': _at(z=8.0)}] * 3
    found = M.warnings(_session({'Idle': (_clip(low), _clip(_still()))}), 'Idle')
    assert _kinds(found) == ['bone', 'body', 'floor'] and found[0][1] == pytest.approx(2.0)


def test_a_turned_bone_is_told():
    """A bone in place but turned 90 degrees."""
    turned = _at(z=10.0)
    turned[:3, :3] = [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]
    found = M.bones(_session({'Idle': (_clip([{'Root': _at(), 'Head': turned}]), _clip(_still(1)))}), 'Idle')
    assert found[0][0] == 'bone' and found[0][1] == pytest.approx(90.0)


def test_a_loop_that_does_not_close_is_told_and_a_played_once_clip_is_not():
    """Still frames and a last one five units off."""
    frames = _still(5) + _still(1, 5.0)
    session = _session({'Idle': (_clip(frames), None), 'AttackLeft': (_clip(frames), None)})
    assert _kinds(M.loop(session, 'Idle')) == ['loop'] and M.loop(session, 'AttackLeft') == []


def test_a_hit_clip_is_compared_with_the_combat_idle():
    """It starts far from CombatIdle; Idle, where it starts, does not count."""
    far = (_clip(_still(2, 9.0)), _clip(_still(2, 9.0)))
    session = _session({'Idle': far, 'CombatIdle': (_clip(_still()), _clip(_still())), 'Hit_Head': far})
    assert _kinds(M.jump(session, 'Hit_Head')) == ['jump'] and M.jump(session, 'Idle') == []


def test_a_bone_without_a_track_off_the_idles_is_told():
    """The idle turns the head; the turn clip has no track for it, the rest pose shows."""
    half = np.tile((np.sqrt(0.5), 0.0, 0.0, np.sqrt(0.5)), (2, 1))
    idle = F.FnvClip.__new__(F.FnvClip)
    idle.count, idle.tracks = 2, {'Head': BoneTrack('Head', np.zeros((2, 3)), half)}
    bare = _clip(_still(), tracks={})
    session = _session({'Idle': (_clip(_still()), idle), 'TurnLeft': (bare, bare)})
    kind, size, words = M.held(session, 'TurnLeft')[0]
    assert kind == 'held' and size == pytest.approx(90.0) and 'Head' in words
    bare.tracks['Head'] = idle.tracks['Head']
    assert M.held(session, 'TurnLeft') == []


# ---------------------------------------------------------------------------
# Movement and events
# ---------------------------------------------------------------------------

def test_lost_root_motion_and_a_run_no_faster_than_the_walk_are_told():
    """Ours stands while FNV's walks; a run at walking speed."""
    walk = [(0, 0, 0, 0), (0, 50, 0, 0), (0, 100, 0, 0)]
    moved, stood = _clip(_still(), walk), _clip(_still())
    assert _kinds(M.motion(_session({'WalkForward': (stood, moved)}), 'WalkForward')) == ['motion']
    assert M.motion(_session({'WalkForward': (moved, moved)}), 'WalkForward') == []
    assert 'speed' in _kinds(M.walking(_session({'WalkForward': (moved, moved), 'RunForward': (moved, moved)}), 'RunForward'))


def test_an_attack_lands_before_its_state_ends():
    """No Hit key, one too late, one in time; a gun fires on Hit."""
    attack = lambda keys: _session({'AttackLeft': (None, _clip(_still(), keys=keys))}, attacks=['AttackLeft'])
    assert _kinds(M.hits(attack(()), 'AttackLeft')) == ['hit']
    assert _kinds(M.hits(attack(((0.95, 'Hit'),)), 'AttackLeft')) == ['hit']
    assert M.hits(attack(((0.5, 'Hit'),)), 'AttackLeft') == []
    gun = lambda keys: _session({'RangedAttack': (None, _clip(_still(), keys=keys))}, guns=['RangedAttack'])
    assert _kinds(M.hits(gun(()), 'RangedAttack')) == ['hit'] and M.hits(gun(((0.5, 'Hit'),)), 'RangedAttack') == []


def test_a_clip_that_was_not_written_says_why():
    """The conversion's error is the warning."""
    session = _session({'Idle': None}, failed={'Idle': 'ValueError: x'})
    assert M.warnings(session, 'Idle') == [('unwritten', 1.0, 'not written: ValueError: x')]


def test_sound_keys_fnv_does_not_know():
    """A creature sound type and a SOUN record play; a misspelled one does not."""
    sounds = Sounds({'npcroar'})
    assert sounds.of('Enum: Attack') and sounds.of('Sound: NPCRoar')
    assert sounds.of('Enum: attack') is None and sounds.of('Sound: Gone') is None and sounds.of('Hit') is None


def test_unused_clips_by_group(tmp_path, monkeypatch):
    """Those no role plays, by animation group."""
    monkeypatch.setattr('fo4_import.app.creature.trial.clip_groups', lambda root: {
        'idle': [root / 'mtidle.kf'], 'death': [root / 'IdleAnims' / 'Death.kf']})
    assert unused(tmp_path, ['MTIdle.kf']) == {'death': ['idleanims\\death.kf']}


# ---------------------------------------------------------------------------
# The two sides
# ---------------------------------------------------------------------------

def test_fnv_weights_are_its_partitions_else_its_skin_datas():
    """Partition bones index the skin's; without partitions NiSkinData's are drawn."""
    held = [SimpleNamespace(vertex_weights=[SimpleNamespace(index=0, weight=1.0)]), SimpleNamespace(vertex_weights=[])]
    skin = SimpleNamespace(bones=[1, 2], data=SimpleNamespace(bone_list=held), skin_partition=None)
    assert F.partition_weights(skin, 1).tolist() == [[1.0, 0.0]]
    part = SimpleNamespace(vertex_map=[0], bones=[1, 0], bone_indices=[[0, 1]], vertex_weights=[[0.75, 0.25]])
    skin.skin_partition = SimpleNamespace(skin_partition_blocks=[part])
    assert F.partition_weights(skin, 1).tolist() == [[0.25, 0.75]]


def test_the_accumulation_root_without_a_track_is_unmoved_and_other_bones_rest():
    """Bip01 plays as identity, a track-less bone at its rest."""
    clip = F.FnvClip.__new__(F.FnvClip)
    clip.count, clip.tracks = 1, {}
    assert np.allclose(clip.local('Bip01', 0, _at(z=80.0)), np.eye(4))
    assert np.allclose(clip.local('Bip01 Head', 0, _at(z=5.0)), _at(z=5.0))


def test_shapes_pair_by_name_and_the_missing_are_told():
    """Two shapes of one name pair in order; one FNV draws that ours lacks is lost."""
    ours = [SimpleNamespace(part=SimpleNamespace(name='Body')), SimpleNamespace(part=SimpleNamespace(name='Body'))]
    own = [SimpleNamespace(name='Body'), SimpleNamespace(name='Body'), SimpleNamespace(name='Eyes')]
    session = S.Session.__new__(S.Session)
    session.ours, session.theirs = SimpleNamespace(skins=ours), SimpleNamespace(skins=own, dropped=['Hat'])
    assert session.matched() == [(ours[0], own[0]), (ours[1], own[1])] and session.lost() == ['Eyes', 'Hat']


def test_a_row_counts_clips_by_kind():
    """A clip with two warnings of a kind counts once; the rig's own row is not a clip."""
    found = [('', [('shape', 1, 'lost')]), ('Idle', [('body', 1, 'a'), ('body', 2, 'b')])]
    cells = dict(zip(R.HEADER, R.row('P', 'b.nif', found, 5)))
    assert (cells['clips'], cells['flagged'], cells['body'], cells['shape']) == (5, 1, 1, 1)
    assert cells['worst'] == 'rig: lost'
