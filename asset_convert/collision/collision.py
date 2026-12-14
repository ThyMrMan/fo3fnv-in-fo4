import math
from bisect import bisect_right
from itertools import accumulate, groupby

# Apply all PyFFI patches (time.clock fix, nif.xml condition fixes) before import
from asset_convert.nif.pyffi_monkey_patch import apply_patches
apply_patches()

from pyffi.formats.nif import NifFormat

from asset_convert.collision.collision_falloutnv import is_fallout_source
from asset_convert.collision.collision_material import OB_TO_SK_MATERIAL, get_havok_material
from asset_convert.collision.collision_winding import (
    INVERTED_FLOOR_FLIPS,
    RenderOracle,
    repair_inverted_floors,
    two_sided_floors,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_HAVOK_SCALE = 0.1

# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Triangle extraction from NiTriStripsData
# ---------------------------------------------------------------------------

def _triangulate_strips(strips_data):
    """Convert NiTriStripsData strip indices to a list of (a, b, c) triangles.

    Triangles indexing past the vertex array are dropped: some third-party
    meshes carry strip points beyond num_vertices, which would otherwise
    raise IndexError in every consumer.
    """
    triangles = []
    nv = len(strips_data.vertices)
    for strip in strips_data.points:
        pts = list(strip)
        flip = False
        for i in range(2, len(pts)):
            a, b, c = pts[i-2], pts[i-1], pts[i]
            if a != b and b != c and c != a and max(a, b, c) < nv:
                if not flip:
                    triangles.append((a, b, c))
                else:
                    triangles.append((a, c, b))
            flip = not flip
    return triangles


# ---------------------------------------------------------------------------
# Mesh collision rebuild (strips/packed → vanilla-style MOPP + CMS)
# ---------------------------------------------------------------------------

def shape_tri_groups(shape):
    """Triangle-count of each independent geometry group inside `shape`.

    A mesh shape can hold several self-contained pieces — one NiTriStripsData
    block per piece, or one packed sub-shape per piece — that happen to touch
    in space without being one surface.  _shape_tri_soup concatenates them in
    this order, so these counts partition its output.

    repair_inverted_floors needs the partition: it discovers surfaces by
    welding coincident vertices, and welding ACROSS a group boundary fuses
    two independent pieces into one component.  A single orientation is then
    forced on both, which is how the sign step inverted half of vanilla's
    SI bridges (dementiabridge01: 2 sub-shapes, 130/258 triangles flipped).
    """
    if isinstance(shape, NifFormat.bhkNiTriStripsShape):
        return [len(list(_triangulate_strips(sd)))
                for sd in shape.strips_data if sd is not None]

    if (isinstance(shape, NifFormat.bhkPackedNiTriStripsShape)
            and getattr(shape, 'data', None) is not None
            and len(getattr(shape, 'sub_shapes', None) or []) >= 2):
        return [len(list(run)) for _owner, run in groupby(_packed_tri_owners(shape))]

    return []


def _packed_tri_owners(shape):
    """Sub-shape index owning each non-degenerate triangle of a
    bhkPackedNiTriStripsShape, in _shape_tri_soup order.  Sub-shapes
    partition the VERTEX array; a triangle belongs to the sub-shape owning
    its first vertex (the last one past the end, 0 when there are none)."""
    bounds = list(accumulate(s.num_vertices for s in getattr(shape, 'sub_shapes', None) or []))
    last = max(len(bounds) - 1, 0)
    return [min(bisect_right(bounds, t.triangle.v_1), last)
            for t in shape.data.triangles
            if len({t.triangle.v_1, t.triangle.v_2, t.triangle.v_3}) == 3]


def _sk_material(hm):
    """Skyrim material CRC of HavokMaterial `hm`, mapping a TES4 enum index (<= 31)."""
    cur = get_havok_material(hm)
    return OB_TO_SK_MATERIAL.get(cur, 3741512247) if 0 <= cur <= 31 else cur


def _shape_tri_soup(shape):
    """Extract (triangles_hu, sk_materials) from a mesh collision shape:
    one Skyrim material CRC per triangle, from its own packed sub-shape.

    bhkNiTriStripsShape data is at game-unit scale (÷7 → Oblivion havok,
    ×_HAVOK_SCALE → Skyrim havok).  hkPackedNiTriStripsData is at 1/7
    game-unit scale already (×_HAVOK_SCALE only).  Returns None for
    non-mesh shapes (caller uses the primitive conversion path).
    See: docs/commentary/asset_convert_collision.md#stairs-material
    """
    if isinstance(shape, NifFormat.bhkNiTriStripsShape):
        scale = _HAVOK_SCALE / 7.0
        tris = []
        for sd in shape.strips_data:
            if sd is None:
                continue
            verts = [(v.x * scale, v.y * scale, v.z * scale)
                     for v in sd.vertices]
            tris.extend((verts[a], verts[b], verts[c])
                        for a, b, c in _triangulate_strips(sd))
        if not tris:
            return None
        return tris, [_sk_material(shape.material)] * len(tris)

    if isinstance(shape, NifFormat.bhkPackedNiTriStripsShape):
        data = getattr(shape, 'data', None)
        if data is None or data.num_triangles == 0:
            return None
        verts = [(v.x * _HAVOK_SCALE, v.y * _HAVOK_SCALE, v.z * _HAVOK_SCALE)
                 for v in data.vertices]
        tris = []
        for t in data.triangles:
            a, b, c = t.triangle.v_1, t.triangle.v_2, t.triangle.v_3
            if a == b or b == c or a == c:
                continue
            tris.append((verts[a], verts[b], verts[c]))
        if not tris:
            return None
        materials = [_sk_material(s.material) for s in shape.sub_shapes] or [3741512247]
        return tris, [materials[o] for o in _packed_tri_owners(shape)]

    return None


# Minimum length of an averaged per-vertex normal for it to describe THIS
# triangle.  bhkNiTriStripsShape stores normals per VERTEX, and a vertex on a
# smoothed edge carries the average of every face meeting there -- averaging
# three of those yields a short vector pointing at none of them
# (mageguilddesk01's desk edge: |n| = 0.31, and trusting it rewound 9 correct
# faces).  Near unit length is the proof that all three vertices agreed, i.e.
# the face is flat-shaded and its normal really is the face normal.
_AUTHORED_NORMAL_MIN_LEN = 0.95


def _shape_tri_normals(shape):
    """Authored per-triangle normals for `shape`, parallel to _shape_tri_soup.

    A collision triangle records the direction it is supposed to face
    INDEPENDENTLY of the winding that actually produces that facing:

        hkPackedNiTriStripsData.triangles[i].normal   -- one per triangle
        NiTriStripsData.normals[]                     -- one per vertex

    When an exporter flattens triangle strips and drops the alternating
    parity, the winding is reversed but this stored normal is carried through
    untouched -- so the two disagree, and the disagreement is the AUTHORED
    record of exactly which triangles were damaged.  No adjacency walk, no
    thresholds, no oracle mesh: the file says which faces are wrong.

    Entries are None where nothing can be trusted (no normals block, a
    zero-length normal, or a per-vertex average that did not survive the
    length test), and the caller leaves those triangles alone.  The order and
    the degenerate-triangle filtering MUST match _shape_tri_soup exactly or
    normals bind to the wrong faces; the two are edited together.

    Returns None when the shape carries no usable normals at all.
    """
    if isinstance(shape, NifFormat.bhkNiTriStripsShape):
        out = []
        any_real = False
        for sd in shape.strips_data:
            if sd is None:
                continue
            tri_iter = list(_triangulate_strips(sd))
            if not getattr(sd, 'has_normals', False) or not sd.normals:
                out.extend([None] * len(tri_iter))
                continue
            norms = [(n.x, n.y, n.z) for n in sd.normals]
            for a, b, c in tri_iter:
                try:
                    na, nb, nc = norms[a], norms[b], norms[c]
                except IndexError:
                    out.append(None)
                    continue
                avg = ((na[0] + nb[0] + nc[0]) / 3.0,
                       (na[1] + nb[1] + nc[1]) / 3.0,
                       (na[2] + nb[2] + nc[2]) / 3.0)
                if (math.sqrt(avg[0]**2 + avg[1]**2 + avg[2]**2)
                        < _AUTHORED_NORMAL_MIN_LEN):
                    out.append(None)      # smoothed edge -- not this face
                    continue
                out.append(avg)
                any_real = True
        return out if any_real else None

    if isinstance(shape, NifFormat.bhkPackedNiTriStripsShape):
        data = getattr(shape, 'data', None)
        if data is None or data.num_triangles == 0:
            return None
        out = []
        any_real = False
        for t in data.triangles:
            a, b, c = t.triangle.v_1, t.triangle.v_2, t.triangle.v_3
            if a == b or b == c or a == c:
                continue              # dropped by _shape_tri_soup too
            n = (t.normal.x, t.normal.y, t.normal.z)
            if n[0] == 0.0 and n[1] == 0.0 and n[2] == 0.0:
                out.append(None)
                continue
            out.append(n)
            any_real = True
        return out if any_real else None

    return None


# Minimum vertex count for the bulk path.  MEASURED, not assumed: there is no
# crossover -- numpy wins at every size tried, including n=4 (16 us vs 135 us,
# 8x), because the scalar loop pays three Python calls and several Vector3
# allocations PER VERTEX while the array round trip is paid once.  Kept at 2
# only so a degenerate 0/1-vertex shape takes the trivial path.
_VECTOR_XFORM_MIN = 2

_NUMPY = None


def _numpy():
    """numpy module, or None.  Imported lazily and cached (incl. failure).

    TESCONV_NO_FAST_VERT_XFORM=1 forces the scalar path, for A/B measurement.
    """
    global _NUMPY
    if _NUMPY is None:
        import os
        if os.environ.get('TESCONV_NO_FAST_VERT_XFORM'):
            _NUMPY = False
            return None
        try:
            import numpy
        except ImportError:
            _NUMPY = False
        else:
            _NUMPY = numpy
    return _NUMPY or None


def _transform_verts(vertices, m, scale):
    """[(x, y, z), ...] for `vertices` through Matrix44 `m`, times `scale`.

    Reproduces PyFFI's ``v * m`` exactly, in bulk.  That operator is
    ``v * m.get_matrix_33() + m.get_translation()`` -- a row-vector affine
    transform -- but PyFFI evaluates it one vertex at a time through
    ``Vector3.__mul__``, which recurses and allocates several Vector3 objects
    per vertex.  Measured on a 20-mesh sample it was 3.42 s of 18.27 s
    (18.7%) in 24,887 calls, ALL of them from _visual_tri_soup: the single
    largest item left in mesh conversion after Patch 12.

    The result is BIT-EXACT with that loop -- verified 52,159 of 52,159
    vertices across 168 real shapes, worst diff 0.  That is the contract, not
    a nicety: this soup is the oracle for repair_inverted_floors' nearest-face
    search, which compares against a trust radius, so a 1e-7 drift can flip a
    DIFFERENT triangle and change the collision we ship.

    Falls back to the scalar loop if numpy is unavailable or the vertex list
    is too short to be worth the array round trip.
    """
    n = len(vertices)
    if n >= _VECTOR_XFORM_MIN:
        np = _numpy()
        if np is not None:
            flat = np.fromiter(
                (c for vert in vertices for c in (vert.x, vert.y, vert.z)),
                dtype=np.float64, count=n * 3)
            vx = flat[0::3]
            vy = flat[1::3]
            vz = flat[2::3]
            # float64, NOT float32: PyFFI's Float holds a plain Python float,
            # so ``v * m`` is evaluated in double precision -- only the on-disk
            # representation is 32-bit.  Computing this in float32 left just
            # 0.47% of 52,159 sample vertices bit-exact (worst 9.5e-07).
            #
            # Row-vector convention, matching Vector3.__mul__(Matrix33):
            #   x' = v.x*m_11 + v.y*m_21 + v.z*m_31   (+ m_41 from translation)
            #
            # Written as explicit per-component mul/add in PyFFI's own
            # evaluation order rather than a matmul, so every intermediate
            # rounds exactly where the scalar loop rounds it.
            out_v = []
            for (c1, c2, c3, t) in ((m.m_11, m.m_21, m.m_31, m.m_41),
                                    (m.m_12, m.m_22, m.m_32, m.m_42),
                                    (m.m_13, m.m_23, m.m_33, m.m_43)):
                acc = vx * c1
                acc += vy * c2
                acc += vz * c3
                acc += t
                acc *= scale
                out_v.append(acc.tolist())
            return list(zip(*out_v))
    verts = []
    for vert in vertices:
        w = vert * m
        verts.append((w.x * scale, w.y * scale, w.z * scale))
    return verts


def _visual_tri_soup(root, max_tris=20000):
    """Render-mesh triangles under `root`, in Havok units to match collision.

    Used as the orientation oracle by repair_inverted_floors: the artist's
    visual winding is correct by construction, so a collision face pointing
    opposite a co-located visual face is reversed.  Returns [] when the node
    has no render geometry (collision-only markers), which makes the repair
    fall back to Signal A alone.

    The scale MUST match _shape_tri_soup's output or the oracle silently does
    nothing: render vertices are in game units, while the triangle soup is in
    Skyrim havok units built from data already at 1/7 game-unit scale — hence
    _HAVOK_SCALE / 7, not _HAVOK_SCALE.  (Getting this wrong put the visual
    geometry 7× too large, so no face ever fell inside the trust radius and
    every mesh came through unrepaired.)

    Capped at max_tris because the oracle is a nearest-face search: highly
    tessellated meshes would dominate conversion time for no extra accuracy.
    """
    scale = _HAVOK_SCALE / 7.0
    if root is None:
        return []
    out = []
    try:
        for blk in root.tree():
            if not isinstance(blk, NifFormat.NiTriBasedGeom):
                continue
            data = blk.data
            if data is None:
                continue
            try:
                m = blk.get_transform(root)
                verts = _transform_verts(data.vertices, m, scale)
                for (a, b, c) in data.get_triangles():
                    if a != b and b != c and a != c:
                        out.append((verts[a], verts[b], verts[c]))
            except Exception:
                continue
            if len(out) > max_tris:
                return []
    except Exception:
        return []
    return out


def visual_tri_soup_in(root, frame):
    """Render triangles under `root`, as _visual_tri_soup gives them, in node `frame`'s space."""
    inv = frame.get_transform(root).get_inverse()
    k = _HAVOK_SCALE / 7.0
    rows = [(inv.m_11, inv.m_12, inv.m_13), (inv.m_21, inv.m_22, inv.m_23), (inv.m_31, inv.m_32, inv.m_33)]
    move = (inv.m_41 * k, inv.m_42 * k, inv.m_43 * k)

    def placed(v):
        """One vertex in the frame."""
        return tuple(sum(v[i] * rows[i][j] for i in range(3)) + move[j] for j in range(3))

    return [tuple(placed(v) for v in t) for t in _visual_tri_soup(root)]


def _bake_body_transform_into_tris(rb, tris):
    """Fold a bhkRigidBodyT transform into the triangle soup (Skyrim hu).

    Vanilla Skyrim never pairs a transformed rigid body with MOPP/mesh
    collision (0 of 6341 vanilla CMS meshes contain bhkRigidBodyT): the
    engine's CMS/MOPP query path intermittently produces invalid shape keys
    (HK_INVALID_SHAPE_KEY → runaway hit scan → CTD) when one is present —
    every Collision Sentinel CULPRIT was a rotated-root mesh whose wrap
    pass produced bhkRigidBodyT + CMS.  So the body transform is applied to
    the vertices here and the body is demoted to a plain identity
    bhkRigidBody, exactly like vanilla static collision.

    rb.translation must already be in Skyrim havok units (the caller scales
    it before shape conversion).  Returns the transformed triangle list.
    """
    if not isinstance(rb, NifFormat.bhkRigidBodyT):
        return tris
    q = rb.rotation
    R = _m3_from_quat_xyzw(q.x, q.y, q.z, q.w)  # column-vector convention
    t = (rb.translation.x, rb.translation.y, rb.translation.z)

    def xf(v):
        return (
            R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2] + t[0],
            R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2] + t[1],
            R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2] + t[2],
        )

    tris = [(xf(a), xf(b), xf(c)) for a, b, c in tris]
    rb.__class__ = NifFormat.bhkRigidBody
    rb.rotation.x = rb.rotation.y = rb.rotation.z = 0.0
    rb.rotation.w = 1.0
    rb.translation.x = rb.translation.y = rb.translation.z = 0.0
    return tris


# Smallest AABB extent (havok units) a mesh collision hull may have.
#
# Havok's MOPP builder access-violates on hulls a few hundredths of a havok
# unit across; cms_builder now recovers those by building the MOPP in a
# scaled-up frame (exact, see the degenerate-scale retry there), so a small
# hull is NOT by itself a reason to discard collision -- vanilla Oblivion
# clutter genuinely ships them (paintbrush01 = 0.034 hu) and it must stay
# grabbable.
#
# This threshold therefore only catches hulls that are sub-viable in the
# engine regardless of MOPP: 0.01 hu is 0.07 game units, i.e. sub-millimetre,
# far below the smallest vanilla Skyrim hull (0.179 hu) and small enough that
# nothing can ever collide with it.  Morroblivion's inucaveuplant00 (0.0098 hu
# against a 73.5-game-unit visual mesh, ~1000x too small) is the case in
# point: its collision is meaningless, so it is dropped rather than shipped.
_MIN_HULL_EXTENT = 0.01

# Mesh collisions dropped as degenerate (list so process workers can mutate).
_DEGENERATE_HULLS_DROPPED = [0]


def mesh_soup(rb, materials_of=None, normals=False):
    """(tris, materials, groups, authored_normals) of `rb`'s finite mesh collision in Skyrim Havok units, as
    authored (winding unrepaired); authored_normals None unless `normals`.

    Materials are Skyrim CRCs, or `materials_of(shape, n)`'s values. A
    bhkRigidBodyT's transform is baked in (the body becomes an identity
    bhkRigidBody; its translation must already be in Skyrim Havok units).
    None when the shape is not a mesh, 'drop' for a sub-viable hull.
    """
    shape = rb.shape
    inner = shape.shape if isinstance(shape, NifFormat.bhkMoppBvTreeShape) else shape
    soup = _finite_soup(inner, materials_of, normals)
    if soup is None:
        return None
    tris, materials, groups, authored_normals = soup
    lo = [min(v[i] for t in tris for v in t) for i in range(3)]
    hi = [max(v[i] for t in tris for v in t) for i in range(3)]
    if max(hi[i] - lo[i] for i in range(3)) < _MIN_HULL_EXTENT:
        _DEGENERATE_HULLS_DROPPED[0] += 1
        return 'drop'
    authored_normals = _normals_in_body_frame(rb, authored_normals)
    return _bake_body_transform_into_tris(rb, tris), materials, groups, authored_normals


def repaired_mesh_soup(rb, target_node, materials_of=None, visual=None):
    """(tris, materials) of `rb`'s mesh collision (mesh_soup), winding repaired.

    Materials are carried through the repair. `visual` replaces
    target_node's render triangles. None when the shape is not a mesh,
    'drop' for a sub-viable hull.
    See: docs/commentary/asset_convert_collision.md#inverted-collision-winding-i-fall
    """
    soup = mesh_soup(rb, materials_of, True)
    if soup is None or soup == 'drop':
        return soup
    tris, materials, groups, authored_normals = soup
    oracle = RenderOracle(_visual_tri_soup(target_node) if visual is None else visual)
    tris, n_flipped = repair_inverted_floors(tris, oracle, groups, authored_normals)
    if is_fallout_source():
        tris, materials = two_sided_floors(tris, materials, oracle)
    if n_flipped:
        INVERTED_FLOOR_FLIPS[0] += n_flipped
    return tris, materials


def _finite_soup(inner, materials_of=None, normals=True):
    """(tris, materials, groups, authored_normals) of mesh shape `inner` with
    every non-finite triangle removed and the parallel lists cut to match;
    None when it is not a mesh shape or nothing finite is left.  `groups`
    and `authored_normals` are [] / None when they do not line up with the soup.
    `materials_of(inner, n)` replaces the Skyrim materials (see repaired_mesh_soup).
    authored_normals are not read unless `normals`."""
    soup = _shape_tri_soup(inner)
    if soup is None:
        return None
    tris, materials = soup
    if materials_of is not None:
        materials = materials_of(inner, len(tris))
    groups = shape_tri_groups(inner)
    authored_normals = _shape_tri_normals(inner) if normals else None
    if authored_normals is not None and len(authored_normals) != len(tris):
        authored_normals = None
    keep = [all(math.isfinite(c) for v in t for c in v) for t in tris]
    if groups and sum(groups) == len(tris) and not all(keep):
        bounds = [0, *accumulate(groups)]
        groups = [sum(keep[bounds[g]:bounds[g + 1]]) for g in range(len(groups))]
    if authored_normals is not None:
        authored_normals = [n for n, k in zip(authored_normals, keep) if k]
    tris = [t for t, k in zip(tris, keep) if k]
    materials = [m for m, k in zip(materials, keep) if k]
    return (tris, materials, groups, authored_normals) if tris else None


def _normals_in_body_frame(rb, authored_normals):
    """`authored_normals` (shape frame) rotated by a bhkRigidBodyT's rotation,
    the same rotation _bake_body_transform_into_tris applies to the triangles,
    so both are compared in the node's frame.  A quaternion never mirrors, so
    the rotation never itself changes which way a triangle winds."""
    if not authored_normals or not isinstance(rb, NifFormat.bhkRigidBodyT):
        return authored_normals
    q = rb.rotation
    R = _m3_from_quat_xyzw(q.x, q.y, q.z, q.w)
    return [None if n is None else
            (R[0][0]*n[0] + R[0][1]*n[1] + R[0][2]*n[2],
             R[1][0]*n[0] + R[1][1]*n[1] + R[1][2]*n[2],
             R[2][0]*n[0] + R[2][1]*n[1] + R[2][2]*n[2])
            for n in authored_normals]


# ---------------------------------------------------------------------------
# Rigid body conversion
# ---------------------------------------------------------------------------

# Oblivion layer → Skyrim layer for the values whose meaning diverges.
# Layers 0-18 are identical in both enums (STATIC..PORTAL) and pass through.
# 19+ diverge: Oblivion 19-31 are stairs/pick layers that moved, 32 is
# OL_OTHER, and 33-56 are per-bone ragdoll layers (OL_HEAD..OL_WING) that
# Oblivion authors also used on constrained world props (cellchain01 anchor
# = OL_L_FOOT).  Skyrim reads those raw values as pick/zone layers with NO
# physical collision (42 = PATHPICK), so touching the object does nothing.
# Vanilla Skyrim constrained props (trapmace01 links) use 10 = PROPS.
_OB_TO_SKY_LAYER: dict[int, int] = {
    19: 31,   # OL_STAIRS          → SKYL_STAIRHELPER
    20: 30,   # OL_CHAR_CONTROLLER → SKYL_CHARCONTROLLER
    21: 34,   # OL_AVOID_BOX       → SKYL_AVOIDBOX
    22: 1,    # OL_UNKNOWN1        → STATIC (no equivalent)
    23: 1,    # OL_UNKNOWN2        → STATIC (no equivalent)
    24: 39,   # OL_CAMERA_PICK     → SKYL_CAMERAPICK
    25: 40,   # OL_ITEM_PICK       → SKYL_ITEMPICK
    26: 41,   # OL_LINE_OF_SIGHT   → SKYL_LINEOFSIGHT
    27: 42,   # OL_PATH_PICK       → SKYL_PATHPICK
    28: 43,   # OL_CUSTOM_PICK_1   → SKYL_CUSTOMPICK1
    29: 44,   # OL_CUSTOM_PICK_2   → SKYL_CUSTOMPICK2
    30: 45,   # OL_SPELL_EXPLOSION → SKYL_SPELLEXPLOSION
    31: 46,   # OL_DROPPING_PICK   → SKYL_DROPPINGPICK
    32: 4,    # OL_OTHER           → SKYL_CLUTTER
}
for _l in range(33, 58):   # OL_HEAD..OL_NULL (ragdoll bone layers)
    _OB_TO_SKY_LAYER[_l] = 10  # SKYL_PROPS (vanilla constrained-prop layer)


# ---------------------------------------------------------------------------
# Collision hoisting (child → root)
# ---------------------------------------------------------------------------


def _m3_from_quat_xyzw(x, y, z, w):
    """Unit quaternion (x,y,z,w) → 3x3 column-vector rotation matrix.

    Same formula as NifSkope's Matrix::fromQuat, which is how the engine
    interprets bhkRigidBodyT.rotation.
    """
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z),     2 * (x * z + w * y)],
        [2 * (x * y + w * z),     1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y),     2 * (y * z + w * x),     1 - 2 * (x * x + y * y)],
    ]
