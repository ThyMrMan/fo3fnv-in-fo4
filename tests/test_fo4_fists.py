"""FNV's fist weapons and turned melee meshes: the pose a mesh is converted in, the parts a fist has, its rigid mesh."""

import struct
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.gun_vocabulary_falloutnv import FNV_BACKPACK
from fo4_import.nif import collision, convert_static as C, fist, weapon
from fo4_import.spike import fists
from fo4_import.spike.equipment import DNAM_ANIM, DNAM_REACH, Equipment, melee_reach


def _shape(left: list) -> dict:
    """A skinned two-triangle shape, its vertices on bone `left`[i] (0 right, 1 left)."""
    corners = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (5, 0, 0), (6, 0, 0), (5, 1, 0)]
    made = C.vertices(np.array(corners, float), np.zeros((6, 2)), np.tile((0.0, 0.0, 1.0), (6, 1)), None,
                      np.array([(0, 1, 2), (3, 4, 5)]))
    return {'vertices': [dict(v, bones=[b], weights=[1.0]) for v, b in zip(made, left)],
            'triangles': [(0, 1, 2), (3, 4, 5)]}


def _skin() -> tuple:
    """Skin of an RArm_Hand and an LArm_Hand, both at the mesh's origin."""
    return ['RArm_Hand', 'LArm_Hand'], [(None, np.eye(3), (0.0, 0.0, 0.0))] * 2


@pytest.mark.parametrize('kind, flags, keys', [
    (0, 0, set()), (1, 0, {C.TURN}), (2, FNV_BACKPACK, {C.TURN, C.LEFT_OUT}), (13, 0, set())])
def test_a_melee_mesh_is_turned_and_its_backpack_left_out(kind, flags, keys):
    """Types 1 and 2 turn; Hide Backpack drops it; the held pose stays."""
    out = weapon.mesh_pose({'Bone': 1}, {'DNAM.FalloutAnimType': str(kind), 'DNAM.Flags1': str(flags)})
    assert out.pop('Bone') == 1 and set(out) == keys


def test_a_half_turned_body_counts_its_own_turn():
    """A plain body's own transform does not count and becomes the half turn; a T body's is turned by it."""
    turn = []
    for kind in (C.NifFormat.bhkRigidBody, C.NifFormat.bhkRigidBodyT):
        body = kind()
        body.rotation.x, body.rotation.y, body.rotation.z, body.rotation.w = 0.0, 0.0, 0.0, 1.0
        body.translation.x, body.translation.y, body.translation.z = 1.0, 2.0, 3.0
        collision.half_turned(SimpleNamespace(body=body))
        assert type(body) is C.NifFormat.bhkRigidBodyT
        assert [abs(v) for v in (body.rotation.x, body.rotation.y, body.rotation.z, body.rotation.w)] == [0, 1, 0, 0]
        turn.append((body.translation.x, body.translation.y, body.translation.z))
    assert turn == [(0.0, 0.0, 0.0), (-1.0, 2.0, -3.0)]


def test_posed_turns_children_and_drops_named_ones():
    """TURN moves a root's children half round; LEFT_OUT's nodes are gone."""
    root, kept, pack = (C.NifFormat.NiNode() for _ in range(3))
    kept.name, pack.name = b'Blade', b'Backpack'
    kept.scale, kept.translation.x, kept.translation.y = 1.0, 2.0, 3.0
    kept.rotation.set_identity()
    root.num_children = 2
    root.children.update_size()
    root.children[0], root.children[1] = kept, pack
    C.posed(root, {C.TURN: C.HALF_TURN, C.LEFT_OUT: ('Backpack',)})
    assert root.children[1] is None
    assert (kept.translation.x, kept.translation.y) == (-2.0, 3.0)


def test_a_fist_keeps_only_its_right_half_in_the_weapons_frame():
    """The left hand's triangles go, the rest moves with its bone's frame."""
    frame = np.eye(4)
    frame[3, :3] = (10.0, 0.0, 0.0)
    made = fist.rigid(_shape([0, 0, 0, 1, 1, 1]), _skin(), {'RArm_Hand': frame, 'LArm_Hand': np.eye(4)})
    assert len(made['triangles']) == 1 and len(made['vertices']) == 3
    assert made['skin'] == fist.NONE and made['bound'][0] == pytest.approx(10.5)
    assert fist.rigid(_shape([1] * 6), _skin(), {'RArm_Hand': frame, 'LArm_Hand': np.eye(4)}) is None


def test_a_fists_own_model_is_a_part_only_when_rigid(monkeypatch):
    """No addon: no fist. A skinned model is the glove again; a rigid one is the machine around it."""
    made = fists.Fists(None, None, None)
    made.models = {1: 'glove.nif'}
    monkeypatch.setattr(fists.Fists, '_path', lambda self, model: model)
    monkeypatch.setattr(fists, 'skinned', lambda path: path == 'left.nif')
    assert made.parts(2, {'Model.MODL': 'fist.nif'}) is None
    assert made.parts(1, {}) == ('glove.nif', '')
    assert made.parts(1, {'Model.MODL': 'left.nif'}) == ('glove.nif', '')
    assert made.parts(1, {'Model.MODL': 'fist.nif'}) == ('glove.nif', 'fist.nif')


@pytest.mark.parametrize('made, out', [(None, None), (('', None), {}), (('a.nif', (0,) * 6), {b'MODL', b'MOD4', b'OBND'})])
def test_a_weapon_without_a_mesh_of_its_own_takes_the_templates_route(made, out):
    """None falls back, a source fault keeps the template's model, a mesh replaces both models."""
    gear = Equipment.__new__(Equipment)
    gear._own_mesh = lambda fnv, rec: made
    got = gear._own_model(1, {})
    assert got == out if not out else set(got) == out


@pytest.mark.parametrize('anim, reach, out', [(4, '1.0', 0.5), (0, '0.75', 0.375), (4, '0', 0.8), (9, '1.0', 0.8)])
def test_melee_reach_is_fnvs_scaled_and_a_gun_or_reach_0_keeps_the_templates(anim, reach, out):
    """A melee weapon reaches FNV's reach times the scale; a gun or a reach of 0 keeps the template's 0.8."""
    dnam = bytearray(80)
    dnam[DNAM_ANIM] = anim
    struct.pack_into('<f', dnam, DNAM_REACH, 0.8)
    melee_reach(dnam, {'DATA.Reach': reach}, 0.5)
    assert struct.unpack_from('<f', dnam, DNAM_REACH)[0] == pytest.approx(out)
