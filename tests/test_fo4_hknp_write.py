"""Our convex hknp writer: polytope geometry, Elric's packed mass properties, and a written physics system.

See: docs/fork/fo4_hknp_writer.md#convex
"""

import struct

import numpy as np
import pytest

from fo4_import.havok import packfile, packfile_write
from fo4_import.nif import file as nif_file
from fo4_import.nif import elric, hknp_convex, hknp_hull, hknp_write
from fo4_import.nif.blocks import NONE
from fo4_import.nif.convert_static import IDENTITY
from fo4_import.nif.file import NifFile
from fo4_import.pipeline import elric_cache
from fo4_import.nif.hknp_write import DAMPING, FILTER, FRICTION, MASS, MAX_ANGULAR, MOTION, RESTITUTION
from tools.nif import hknp_compare

BOX = hknp_convex.box_planes((1.0, 2.0, 3.0))
CORNERS = hknp_convex.box_corners((1.0, 2.0, 3.0))


def _body(motion: int, mass: float) -> bytes:
    """A pre-Elric rigid body's bytes with the fields the writer reads."""
    raw = bytearray(220)
    struct.pack_into('<I', raw, FILTER, 0x2A)
    struct.pack_into('<f', raw, MASS, mass)
    struct.pack_into('<2f', raw, DAMPING, 0.1, 0.05)
    struct.pack_into('<f', raw, FRICTION, 0.5)
    struct.pack_into('<f', raw, RESTITUTION, 0.4)
    struct.pack_into('<f', raw, MAX_ANGULAR, 31.4)
    raw[MOTION] = motion
    return bytes(raw)


def _system(*motions) -> dict:
    """The root fields of a system holding one box body per (motion, mass)."""
    place = (np.array([1.0, 0.0, 0.0]), (0.0, 0.0, 0.0, 1.0))
    box = lambda name: hknp_convex.polytope(name, CORNERS, 0.0, 7)
    rows = [(i, _body(m, w), box, place) for i, (m, w) in enumerate(motions)]
    data = hknp_write.system(rows)
    assert struct.unpack_from('<I', data)[0] == len(data) - 4
    return packfile.read(data[4:]).objects[0]['fields']


def test_box_has_eight_corners_and_six_ccw_faces():
    """Each face loop is four corners, counter-clockwise seen along its outward normal."""
    verts, loops, planes = hknp_convex.faces(BOX, np.zeros(3))
    assert len(verts) == 8 and len(loops) == 6
    for loop, plane in zip(loops, planes):
        a, b, c = verts[loop[:3]]
        assert np.cross(b - a, c - b) @ plane[:3] > 0


def test_angle_byte_is_the_steepest_neighbour_rise():
    """Box faces rise at 90 degrees (128); a 45-degree bevel brings the faces beside it down to 64."""
    verts, loops, planes = hknp_convex.faces(BOX, np.zeros(3))
    assert hknp_convex.angle_bytes(verts, loops, planes) == [128] * 6
    bevel = np.vstack([BOX, [*(np.array([1.0, 0.0, 1.0]) / np.sqrt(2)), -3.5 / np.sqrt(2)]])
    verts, loops, planes = hknp_convex.faces(bevel, np.zeros(3))
    bytes_ = dict(zip(map(tuple, planes[:, :3].round(3)), hknp_convex.angle_bytes(verts, loops, planes)))
    assert bytes_[(1.0, 0.0, 0.0)] == 64 and bytes_[(0.0, 0.0, 1.0)] == 64


def test_faces_over_sixteen_corners_are_trimmed():
    """A 20-sided prism's caps keep 16 corners, lean 0 on the dropped ones, and the shape loses SMALL_FACES."""
    turns = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    sides = np.column_stack([np.cos(turns), np.sin(turns), np.zeros(20), -np.ones(20)])
    caps = np.array([[0.0, 0.0, 1.0, -1.0], [0.0, 0.0, -1.0, -1.0]])
    planes = np.vstack([sides, caps])
    verts, loops, planes = hknp_convex.faces(planes, np.zeros(3))
    kept = [hknp_convex.trim(verts, loop) for loop in loops]
    assert sorted(map(len, kept))[-2:] == [16, 16] and set(kept[-1]) <= set(loops[-1])
    assert sorted(hknp_convex.angle_bytes(verts, kept, planes))[:2] == [0, 0]
    objects, _ = hknp_convex.polytope('#s0', verts, 0.0, 0)
    assert objects[0]['fields']['flags'] == hknp_convex.SHAPE_FLAGS & ~hknp_convex.SMALL_FACES


def test_box_mass_is_its_volume_with_scaled_principal_inertia():
    """Density 1, Elric's 1.5x inertia, an identity frame packed as Elric packs it."""
    verts, _, planes = hknp_convex.corners(CORNERS)
    mass = hknp_convex.mass_properties(verts, planes, 0.0)
    assert mass.volume == pytest.approx(48.0)
    assert mass.inertia == pytest.approx(1.5 * 48 / 3 * np.array([13.0, 10.0, 5.0]))
    assert hknp_convex.pack_quaternion(mass.frame) == [-32768, -32768, -32768, -2768]


def test_packed_vector_shares_one_exponent():
    """The largest component sets the exponent word; the rest scale by it."""
    assert hknp_convex.pack_vector((1.0, 0.5, 0.0)) == [16384, 8192, 0, 97 << 7]


def test_half_keeps_the_top_bits_rounded():
    """hkHalf of 1.0 and of a value that rounds up."""
    assert hknp_write.half(1.0) == 0x3F80
    assert hknp_write.half(struct.unpack('<f', struct.pack('<I', 0x3F808000))[0]) == 0x3F81


def test_motions_follow_elric_per_motion_system():
    """Dynamic (thin box inertia too) and massive keyframed bodies get a full motion, massless keyframed the
    preset, fixed none."""
    root = _system((2, 10.0), (4, 50.0), (4, 0.0), (5, 0.0), (6, 1.0))
    bodies, motions = root['bodyCinfos'], root['motionCinfos']
    assert [b['flags'] for b in bodies] == [128, 0x10080, 0, 0, 128]
    assert [b['motionId'] for b in bodies] == [0, 1, 2, hknp_write.NO_ID, 3]
    assert motions[0]['inverseMass'] == pytest.approx(0.1) and motions[1]['inverseMass'] == pytest.approx(0.02)
    assert motions[2]['motionPropertiesId'] == hknp_write.PRESET
    assert motions[2]['centerOfMassWorld'] == bodies[2]['position']
    assert motions[2]['orientation'] == bodies[2]['orientation']
    assert len(root['motionProperties']) == 3 and bodies[0]['collisionFilterInfo'] == 0x2A


def test_a_quad_planar_on_the_grid_is_a_convex_shape_with_its_surface_mass():
    """Four points in one plane (z by y only): an hknpConvexShape of the points as given; the fan from the
    first point carries mass 2, so a crossed quad's centre of mass sits off its middle; volume area × radius.

    See: docs/fork/fo4_hknp_writer.md#flat
    """
    quad = np.array([[-1.0, -1.0, 0.5], [-1.0, 1.0, 0.5000001], [1.0, -1.0, 0.5], [1.0, 1.0, 0.5000001]])
    assert hknp_hull.planar(quad) and not hknp_hull.planar(quad + [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 1e-3]])
    objects, mass = hknp_convex.polytope('#s0', quad, 0.01, 7)
    assert objects[0]['class'] == 'hknpConvexShape' and objects[0]['fields']['flags'] == 1
    assert objects[0]['fields']['__tail__'][:12] == struct.pack('<3f', *quad[0])
    assert mass.com == pytest.approx((0, -1 / 3, 0.5), abs=1e-6) and mass.volume == pytest.approx(0.04)
    packed = objects[2]['fields']['compressedMassProperties']
    assert packed['mass'] == 2.0 and packed['volume'] == pytest.approx(0.04)


def test_a_card_thinner_than_a_micron_has_four_corner_faces():
    """Corners go to the planes that made them: a 1e-6 thick card has 4-corner faces."""
    verts, loops, _ = hknp_convex.faces(hknp_convex.box_planes((0.05, 0.08, 7e-7)), np.zeros(3))
    assert len(verts) == 8 and sorted(map(len, loops)) == [4] * 6


def test_grid_keeps_box_corners_and_rounds_others_to_a_step():
    """Box corners stay put; any point moves at most half a step (half size / 8191)."""
    assert np.allclose(hknp_hull.grid(CORNERS), CORNERS, atol=1e-6)
    points = np.random.default_rng(1).uniform(-1, 1, (50, 3))
    assert np.abs(hknp_hull.grid(points) - points).max() <= 0.5 / 8191 * 1.001


def test_a_bent_face_merges_back_into_one():
    """A box whose top is raised 0.002 at one corner gets its two top triangles merged: six faces."""
    points = CORNERS.copy()
    points[np.argmax(points.sum(1))] += (0.0, 0.0, 0.002)
    _, loops, _ = hknp_convex.corners(points)
    assert len(loops) == 6


def _bevelled(depth: float) -> np.ndarray:
    """CORNERS with the (1, 2, 3) corner cut `depth` deep along each edge."""
    cut = [(1.0, 2.0, 3.0 - depth), (1.0, 2.0 - depth, 3.0), (1.0 - depth, 2.0, 3.0)]
    return np.vstack([CORNERS[:-1], cut])


def test_a_small_bevel_collapses_away():
    """A corner cut 0.015 deep collapses back to eight corners."""
    verts, loops, _ = hknp_convex.corners(_bevelled(0.015))
    assert len(verts) == 8 and len(loops) == 6


def test_a_degenerate_hull_keeps_every_point():
    """A 0.002 cut is a degenerate triangle: both passes skip, the cut stays."""
    assert hknp_hull.degenerate(hknp_hull.snap(_bevelled(0.002)))
    verts, loops, _ = hknp_convex.corners(_bevelled(0.002))
    assert len(verts) == 10 and len(loops) == 7


def test_a_ramp_the_vertex_pass_flattens_keeps_its_corners():
    """A stair helper of Rivet City's hull: a slab 0.057 thick whose top and bottom corners would meet in a sheet.

    See: docs/fork/fo4_hknp_writer.md#flattened
    """
    foot, top = (52.89736, 3.2471051, 3.1899624), (52.418602, 3.8815682, 3.8244252)
    ramp = np.array([(x, y, z) for y, *heights in (foot, top) for x in (-27.85884, -29.598463) for z in heights])
    snapped = hknp_hull.snap(ramp)
    assert hknp_hull.planar(hknp_hull.snap(hknp_hull.collapse(snapped, hknp_hull.TOLERANCE)))
    verts, loops, planes = hknp_convex.corners(ramp)
    assert len(verts) == 8 and len(loops) == 6 and hknp_convex.closed(planes)


def _box_nif(*extra) -> bytes:
    """A pre-Elric NIF: a root node owning one dynamic box body, then `extra` (kind, bytes) blocks."""
    nif = NifFile()
    root = {'name': nif.string('Root'), 'extra': [], 'controller': NONE, 'flags': 0, 'translation': (0.0,) * 3,
            'rotation': IDENTITY, 'scale': 1.0, 'collision': 1, 'children': []}
    body = bytearray(_body(3, 5.0)) + bytes(30)
    struct.pack_into('<i', body, 0, 3)
    nif.blocks = [('NiNode', root), ('bhkCollisionObject', struct.pack('<iHi', 0, 0, 2)),
                  ('bhkRigidBody', bytes(body)), ('bhkBoxShape', struct.pack('<If8x3ff', 7, 0.01, 1, 2, 3, 0)),
                  *extra]
    return nif_file.write(nif)


def test_finish_writes_our_physics_and_leaves_a_mesh_we_do_not_cover_without_collision(tmp_path, monkeypatch):
    """finish(): a box body gets our physics; a constraint we do not write leaves its mesh without Havok, failed.

    See: docs/fork/fo4_hknp_writer.md#seam
    """
    monkeypatch.setattr(elric_cache.work_cache, 'CACHE', tmp_path / 'work')
    monkeypatch.setattr(elric_cache, 'MARKS', {})
    listed = _box_nif(('bhkStiffSpringConstraint', bytes(8)))
    meshes = {tmp_path / 'box.nif': _box_nif(), tmp_path / 'a.nif': listed}
    for path, data in meshes.items():
        path.write_bytes(data)
    assert elric_cache.finish(list(meshes)) == [tmp_path / 'a.nif']
    kinds = [k for k, _ in nif_file.read((tmp_path / 'box.nif').read_bytes()).blocks]
    assert kinds == ['NiNode', 'bhkPhysicsSystem', 'bhkNPCollisionObject']
    assert not elric.has_havok((tmp_path / 'a.nif').read_bytes())


def test_the_pool_finishes_meshes_as_one_process_does(tmp_path):
    """POOLED misses go to worker processes, each back with one process's bytes; every record, a worker's later
    meshes included, keeps the layout memo (packfile.classes) and holds no ragdoll or round-body code."""
    meshes = {tmp_path / f'{i}.nif': _box_nif() for i in range(elric_cache.POOLED)}
    alone = [elric_cache.finish_one(job) for job in meshes.items()]
    pooled = list(elric_cache.finished_each(meshes))
    assert [r[:3] for r in pooled] == [r[:3] for r in alone] and all(r[1] for r in pooled)
    for record in (r[3] for r in pooled):
        assert 'fo4_import/havok/packfile.py::classes' in record
        assert not [k for k in record if k.startswith(('fo4_import/nif/hknp_ragdoll', 'fo4_import/nif/hknp_round'))]


def test_a_point_box_weighs_a_sphere_of_its_radius_and_a_one_point_hull_is_a_sphere():
    """A zero-size box keeps its 8 copies of the point, weighing a sphere of the convex radius there; a convex
    shape of one point is an hknpSphereShape.

    See: docs/fork/fo4_hknp_writer.md#flat
    """
    objects, mass = hknp_convex.flat('#s0', np.zeros((8, 3)), 0.01, 7)
    props = objects[2]['fields']['compressedMassProperties']
    assert objects[0]['class'] == 'hknpConvexShape' and objects[0]['fields']['vertices'][0] == 8
    assert props['mass'] == props['volume'] == pytest.approx(4.18879e-06, rel=1e-5)
    assert mass.inertia == pytest.approx([2.51327e-10] * 3, rel=1e-5)
    one = struct.pack('<If24xI4fI', 7, 0.01, 1, 0.5, 0.0, 0.0, 0.0, 0)
    maker = hknp_write.convex([('bhkConvexVerticesShape', one)], 0)
    assert maker('#s0')[0][0]['class'] == 'hknpSphereShape'


def test_a_flat_box_is_ours_when_fixed_and_refused_when_it_moves():
    """A box with no height is a flat convex shape; on a dynamic body (Elric's mass for that unread) it is refused.

    See: docs/fork/fo4_hknp_writer.md#flat
    """
    nif = nif_file.read(_box_nif())
    nif.blocks[3] = ('bhkBoxShape', struct.pack('<If8x3ff', 7, 0.01, 1, 2, 0, 0))
    assert hknp_write.physics(nif) is None
    body = bytearray(nif.blocks[2][1])
    body[MOTION] = hknp_write.FIXED
    nif.blocks[2] = ('bhkRigidBody', bytes(body))
    shapes = [o['class'] for o in packfile.read(hknp_write.physics(nif)[0][4:]).objects]
    assert 'hknpConvexShape' in shapes


def test_a_quad_off_its_plane_by_float_noise_is_a_two_faced_polytope_with_its_box_mass():
    """Four corners a few float steps off one plane: two faces holding every corner, two padding faces, and
    the mass of the corners' box grown by the convex radius.

    See: docs/fork/fo4_hknp_writer.md#flat
    """
    quad = np.array([[0.58, -0.0545903, -1.83], [0.58, -0.05459031, 0.56], [3.08, -0.05459042, -1.83],
                     [3.08, -0.05459036, 0.56]])
    assert not hknp_hull.planar(quad)
    objects, mass = hknp_convex.polytope('#s0', quad, 0.01, 7)
    faces = hknp_compare.hull(objects[0]['fields'])['faces']
    assert len(faces) == 4 and list(faces[:, 5]) == [4] * 4 and not faces[2:, :3].any()
    assert abs(faces[0, 1]) == pytest.approx(1) and not mass.solid
    assert mass.volume == pytest.approx(2.52 * 2.41 * 0.02, rel=1e-4)
    assert mass.com == pytest.approx((1.83, -0.05459, -0.635), abs=1e-4)


def test_bs_material_entries_sit_0x18_apart_as_elric_writes_them():
    """Bethesda's material table: entries from +0x20, 0x18 apart, filter then CRC after 16 zero bytes.

    See: docs/fork/fo4_hknp_writer.md#bs-material
    """
    rows = [(1, 0x064003D4), (0x2001, 0xDF02F237)]
    entries = [{'reserved': [0, 0], 'collisionFilterInfo': f, 'materialCrc': c} for f, c in rows]
    objects = [{'#': '#m', 'class': 'hknpBSMaterialProperties', 'fields': {'materials': entries}}]
    pf = packfile.read(packfile_write.write(objects, '#m'))
    assert pf.objects[0]['fields']['materials'] == entries
    at = pf.base + pf.virtual[0][0]
    for i, row in enumerate(rows):
        assert pf.data[at + 0x20 + i * 0x18:at + 0x30 + i * 0x18] == bytes(16)
        assert struct.unpack_from('<2I', pf.data, at + 0x30 + i * 0x18) == row
