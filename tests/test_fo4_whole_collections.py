"""A static collection as small as a piece of furniture and packed with parts is placed whole, with one collision body;
every other one is placed as its parts.

See: docs/fork/fo4_pipeline.md#whole-collections
"""

import struct
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.nif import collision as CO
from fo4_import.nif.file import NifFile
from fo4_import.spike import scol
from record_convert.base.writer import pack_subrecord

NifFormat = CO.NifFormat


def _collection(fid: int, bounds: tuple, parts: int):
    """A source SCOL of `parts` placements of one part in `bounds`."""
    body = pack_subrecord('OBND', struct.pack('<6h', *bounds)) + pack_subrecord('ONAM', struct.pack('<I', 0x55))
    body += pack_subrecord('DATA', b''.join(struct.pack('<7f', n, 0, 0, 0, 0, 0, 1) for n in range(parts)))
    return SimpleNamespace(form_id=fid, body=body), ()


@pytest.mark.parametrize('bounds, parts, split', [
    ((-52, -25, 0, 52, 25, 176), 92, False), ((-52, -25, 0, 52, 25, 176), 8, True),
    ((-111, -294, 0, 111, 294, 202), 51, True), ((0, 0, 0, 0, 0, 0), 166, True)])
def test_only_a_packed_piece_of_furniture_is_placed_whole(monkeypatch, bounds, parts, split):
    """A filled bookcase; not a sign, a maize field or one without bounds."""
    monkeypatch.setattr(scol, 'source_walk', lambda *_sigs: [_collection(7, bounds, parts)])
    assert {fid: len(placed) for fid, placed in scol.read_parts({7}).items()} == ({7: parts} if split else {})


def _box(at: float, scale: float, motion: int = 7):
    """A node at x `at` scaled by `scale` holding a 14-unit box its shape carries that scale of."""
    node, body, shape = NifFormat.NiNode(), NifFormat.bhkRigidBody(), NifFormat.bhkBoxShape()
    node.translation.x, node.scale = at, scale
    shape.dimensions.x = shape.dimensions.y = shape.dimensions.z = scale
    body.shape, body.motion_system = shape, motion
    node.collision_object = NifFormat.bhkCollisionObject()
    node.collision_object.body = body
    return node


def _mesh(count: int, scale: float = 1.0, motion: int = 7):
    """A root over `count` boxes 20 units apart."""
    root = NifFormat.NiNode()
    for n in range(count):
        root.add_child(_box(20.0 * n, scale, motion))
    return root


def test_a_crowded_collection_gets_one_body_its_boxes_scaled_once(monkeypatch):
    """50 boxes at scale 2 become one triangle mesh: from -14 to 14 units about each node, both sides."""
    root, made = _mesh(50, 2.0), {}
    monkeypatch.setattr(CO, 'mesh_collision', lambda _nif, target, tris, crcs, _template: made.update(
        target=target, tris=np.array(tris), crcs=crcs) or 9)
    assert CO.one_body(NifFile(), root, CO.rigid_bodies(root)) == 9 and made['target'] == 0
    points = made['tris'].reshape(-1, 3)
    assert points.min(0) == pytest.approx([-14, -14, -14]) and points.max(0) == pytest.approx([994, 14, 14])
    assert len(made['tris']) == len(made['crcs']) == 50 * 12 * 2


@pytest.mark.parametrize('path, count, motion, one', [
    ('meshes/SCOL/case.nif', 50, 7, True), ('meshes/scol/case.nif', 49, 7, False),
    ('meshes/vehicles/hulk.nif', 50, 7, False), ('meshes/scol/case.nif', 50, 4, False)])
def test_only_a_crowded_still_collection_is_one_piece(path, count, motion, one):
    """Not fewer bodies, another folder, or bodies that move."""
    assert CO.one_piece(path, CO.rigid_bodies(_mesh(count, 1.0, motion))) is one


def test_a_flat_hull_becomes_its_outline():
    """A sheet's hull (Broken Steel's rubble) is two triangles in its plane; a solid's covers all its sides."""
    sheet = np.array([(-5.0, -2.0, 0.2), (5.0, -2.0, 0.2), (5.0, 2.0, 0.2), (-5.0, 2.0, 0.2), (0.0, 0.0, 0.2)])
    faces = CO._hull_faces(sheet)
    assert faces.shape == (2, 3, 3) and (faces[..., 2] == 0.2).all()
    assert np.linalg.norm(np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]), axis=1).sum() / 2 == 40
    assert len(CO._hull_faces(np.vstack([sheet[:4], sheet[:4] + (0, 0, 1)]))) == 12
