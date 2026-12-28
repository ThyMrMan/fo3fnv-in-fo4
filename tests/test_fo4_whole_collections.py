"""A static collection as small as a piece of furniture and packed with parts is placed whole, with one collision body;
every other one is placed as its parts.

See: docs/fork/fo4_pipeline.md#whole-collections
"""

import struct
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.nif import collision as CO
from fo4_import.nif.file import NifFile
from fo4_import.spike import cell, placement, scol
from record_convert.base.plugin_reader import subrecords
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


def _split(ref: dict) -> tuple:
    """([(FormID, flags, subrecords)] _part_refs writes for `ref` on a two-part collection, the distant objects)."""
    parts = scol.Parts(set())
    parts.parts = {0x20: [(0x55, (0, 0, 0, 0, 0, 0, 1)), (0x55, (9, 0, 0, 0, 0, 0, 1))]}
    far = []
    builder = SimpleNamespace(
        parts=parts, base=lambda fid: fid, counts=Counter(), ref_ids={'00000007': 0x7, '00001099': 0x1099},
        writer=SimpleNamespace(derive_formid=lambda _site, key: 0x900 + key[1]),
        object_lod=SimpleNamespace(add=lambda record, _flags: far.append(dict(subrecords(record[24:])))))
    data, out = cell._part_refs(builder, {'FormID': '00000007', 'NAME': '00000020', **ref}), []
    while data:
        size, flags, fid = struct.unpack_from('<3I', data, 4)
        out.append((fid, flags, dict(subrecords(data[24:24 + size]))))
        data = data[24 + size:]
    return out, far


#: Where the split reference stands.
AT = {f'{k}{axis}': '0' for k in ('Pos', 'Rot') for axis in 'XYZ'}


def test_a_split_reference_a_script_names_is_switched_by_its_marker(monkeypatch):
    """The disabled marker keeps the reference's FormID and enable parent; both parts follow the marker."""
    monkeypatch.setattr(placement, 'fields', lambda: {7: [(b'XESP', struct.pack('<2I', 0x1099, 1))]})
    (marker, *parts), far = _split({**AT, 'EditorID': 'NestREF', 'RecordFlags': str(0xC00)})
    assert marker[:2] == (7, 0xC00) and marker[2][b'NAME'] == struct.pack('<I', 0x3B)
    assert marker[2][b'XESP'] == struct.pack('<2I', 0x1099, 1)
    assert [(p[1], p[2][b'XESP']) for p in parts] == [(0xC00, struct.pack('<2I', 7, 0))] * 2
    assert len(far) == 2 and not any(b'XESP' in part for part in far)


@pytest.mark.parametrize('parent, kept', [(0x1099, struct.pack('<2I', 0x1099, 1)), (0x1098, None)])
def test_the_parts_of_an_unnamed_collection_keep_its_enable_parent(monkeypatch, parent, kept):
    """No marker; a parent not built is dropped."""
    monkeypatch.setattr(placement, 'fields', lambda: {7: [(b'XESP', struct.pack('<2I', parent, 1))]})
    monkeypatch.setattr(placement, '_scan', lambda: ({}, {}))
    parts, _ = _split({**AT, 'RecordFlags': '0'})
    assert [(p[0], p[2].get(b'XESP')) for p in parts] == [(0x900, kept), (0x901, kept)]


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
