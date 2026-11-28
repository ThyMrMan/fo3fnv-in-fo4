"""Steps in FNV mesh collision marked with FO4 stairs materials, as vanilla marks its stairs.

FO4's character sticks on a plain 16-unit step and climbs taller risers on
stairs materials (its stairs mode); FNV climbs them all and marks only its
staircases. Treads are near-horizontal faces. Two treads form a step when
one lies within REACH beyond an edge of the other, more than RISER_MIN
(what FO4 climbs reliably) and at most RISER_MAX below it: FNV builds
steps as stacked blocks or floating plates, often with no riser face
between them, so treads alone decide. Both treads take the stairs variant
of their material (collision.STAIRS), the default stairs material where
FNV's has none, and an upright riser is added from the upper tread's edge
down to the lower: FO4's character snags on a floating plate's bare edge
but steps up a riser, as vanilla's plain stairs are built. The ground is
not in the mesh, so a step up from it is an upright face rising from the
mesh's lowest point to a tread (the saloon porch's skirt); any upright face
under a tread would take every board's front edge. Faces are judged in the
collision node's own frame. A flight (MIN_FLIGHT steps or more on one edge
span, each rising from the last) also gets a stair-helper ramp, as vanilla
puts under its staircases: a thin slab whose top face runs through the
first and last nosings down to the flight's foot, which only FO4's
character controller meets, so it walks up a slope instead of each step.
Some FNV staircases are collision ramps with no treads (Lucky 38's curved
stairs, Novac's motel, the vault halls): a face too steep to walk between
such a ramp and a level landing (or the ground) is a step, marked with the
ramp and landing it joins.

See: docs/fork/fo4_spikes.md#spike-4-exterior
"""

import numpy as np
from scipy.spatial import cKDTree

#: Tallest step (game units) marked, within TOUCH: vanilla's tallest stairs riser is 22; FNV kits use 24.
RISER_MAX = 24.0
#: Steps no taller than this are left plain (curbs, lips): FO4's player climbs them, but not 16 reliably.
RISER_MIN = 8.0
#: How far (game units) beyond a tread's edge the next tread may start: about the player's width.
REACH = 24.0
#: |normal z| at least this is a tread, at most VERTICAL an upright face.
FLAT, VERTICAL = 0.98, 0.17
#: |normal z| from which a face is walkable ground or ramp (50 degrees; Novac motel's stairs ramp is 38).
WALKABLE = 0.64
#: |normal z| from which a face is a built floor (2.6 degrees), not a sculpted surface's near-flat facet.
LEVEL = 0.999
#: Game units a point may sit off a face and still touch it.
TOUCH = 1.0
#: Fewest steps in a row that get a stair-helper ramp (vanilla's ramped flights have 7 to 15).
MIN_FLIGHT = 3
#: A two-step run gets one too when both rise at least this (FO4 refuses a plain 16): a catwalk turn's halves.
SHORT_RISE = 16.0
#: Game units a ramp slab reaches below its top face (vanilla bldbricksmstairs01's: about 4.7).
RAMP_THICK = 4.0


def faces(tris: list, unit: float) -> tuple:
    """(corners (n, 3, 3) in game units, |unit normal z| per face)."""
    corners = np.array(tris, dtype=float).reshape(-1, 3, 3) * unit
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    nz = np.divide(np.abs(normals[:, 2]), lengths, out=np.zeros(len(corners)), where=lengths > 1e-9)
    return corners, nz


def cover_frame(tris: np.ndarray) -> tuple:
    """What covers_at needs of `tris` (n, 3, 3), worked out once: each edge's start and vector, how far (TOUCH)
    a point may sit outside it, which way the face winds in XY, and which faces have area."""
    a, b, c = tris[:, 0, :2], tris[:, 1, :2], tris[:, 2, :2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    edges = [(p, q - p) for p, q in ((a, b), (b, c), (c, a))]
    return ([(p, e, -TOUCH * np.linalg.norm(e, axis=1)) for p, e in edges], np.where(area >= 0, 1.0, -1.0),
            np.abs(area) > 1e-9)


def covers_at(frame: tuple, points: np.ndarray) -> np.ndarray:
    """(m, n) mask: which of cover_frame's faces cover each XY point of `points` (m, 2), within TOUCH."""
    edges, sign, ok = frame
    ok = np.broadcast_to(ok, (len(points), len(ok))).copy()
    x, y = points[:, 0:1], points[:, 1:2]
    for p, edge, limit in edges:
        ok &= sign * (edge[:, 0] * (y - p[:, 1]) - edge[:, 1] * (x - p[:, 0])) >= limit
    return ok


def _covers(tris: np.ndarray, point: np.ndarray) -> np.ndarray:
    """Which of `tris` (n, 3, 3) cover XY `point`, within TOUCH of their edges."""
    return covers_at(cover_frame(tris), np.asarray(point, dtype=float)[None, :2])[0]


def _planes(flat: np.ndarray) -> np.ndarray:
    """(n, 3) coefficients a, b, c of each face's plane z = a x + b y + c."""
    xy1 = np.concatenate([flat[:, :, :2], np.ones((len(flat), 3, 1))], axis=2)
    return (np.linalg.pinv(xy1) @ flat[:, :, 2, None])[:, :, 0]


def _beyond(walk: tuple, top: float, mid: np.ndarray, out: np.ndarray) -> tuple:
    """(mask of the walkable faces (`walk`: cover_frame, planes, which are treads) that are treads one step below
    edge height `top` beyond an edge (`mid`, outward `out`), their level); none when a walkable face at `top`
    continues past it or the drop is one FO4 climbs anyway. Heights are each face's plane at the probe point.
    See: docs/fork/fo4_pipeline.md#sloped-treads
    """
    frame, planes, tread = walk
    points = np.array([mid + out * reach for reach in (2 * TOUCH, REACH / 2, REACH)])
    heights = (planes[:, :2] @ points.T + planes[:, 2:]).T
    for hit, z in zip(covers_at(frame, points), heights):
        if (hit & (np.abs(z - top) <= TOUCH)).any():
            break
        lower = hit & tread & (z < top - TOUCH) & (z >= top - RISER_MAX - TOUCH)
        if lower.any():
            level = z[lower].max()
            return (lower & (z >= level - TOUCH) if top - level > RISER_MIN else lower & False), float(level)
    return np.zeros(len(planes), dtype=bool), 0.0


def _walk(corners: np.ndarray, nz: np.ndarray) -> tuple:
    """(walkable faces, _beyond's `walk` of them)."""
    walkable = np.nonzero(nz >= WALKABLE)[0]
    return walkable, (cover_frame(corners[walkable]), _planes(corners[walkable]), nz[walkable] >= FLAT)


def _edge_steps(corners: np.ndarray, treads: np.ndarray, walkable: np.ndarray, walk: tuple) -> tuple:
    """(treads in a step, risers): each riser is (upper tread, edge start, edge end, lower level, outward);
    `walkable` and `walk` as _walk gives them."""
    tops = corners[treads, :, 2].mean(axis=1)
    marked, risers, seen = set(), [], set()
    for k, i in enumerate(treads):
        tri = corners[i]
        centre = tri[:, :2].mean(axis=0)
        for p, q in (_ordered(tri[0], tri[1]), _ordered(tri[1], tri[2]), _ordered(tri[2], tri[0])):
            mid, along = (p[:2] + q[:2]) / 2, q[:2] - p[:2]
            out = np.array([along[1], -along[0]]) / (np.linalg.norm(along) or 1.0)
            out = out if np.dot(out, mid - centre) > 0 else -out
            below, level = _beyond(walk, (p[2] + q[2]) / 2, mid, out)
            if not below.any():
                continue
            marked.update([int(i), *(int(j) for j in walkable[below])])
            key = (round(tops[k]), *sorted((tuple(np.round(p[:2])), tuple(np.round(q[:2])))))
            if key not in seen:
                seen.add(key)
                risers.append((int(i), p, q, level, out))
    return marked, risers


def _ordered(p: np.ndarray, q: np.ndarray) -> tuple:
    """Edge p-q with its ends in coordinate order, so a riser never depends on winding."""
    return (p, q) if tuple(p) <= tuple(q) else (q, p)


def _ground_steps(corners: np.ndarray, nz: np.ndarray, treads: np.ndarray, ground: float) -> set:
    """Upright faces rising from `ground` (the mesh's lowest point) to a tread more than RISER_MIN and at most
    RISER_MAX above it (a step up from the ground the mesh stands on), with that tread."""
    tops = corners[treads, :, 2].mean(axis=1)
    marked = set()
    for i in np.nonzero(nz <= VERTICAL)[0]:
        high, low = corners[i, :, 2].max(), corners[i, :, 2].min()
        if low > ground + 2 * TOUCH or not RISER_MIN < high - low <= RISER_MAX + TOUCH:
            continue
        edge = corners[i][corners[i, :, 2] >= high - TOUCH].mean(axis=0)
        on = _covers(corners[treads], edge[:2]) & (np.abs(tops - high) <= TOUCH)
        if on.any():
            marked.update([int(i), *(int(j) for j in treads[on])])
    return marked


def _ramp_steps(corners: np.ndarray, nz: np.ndarray, ground: float) -> set:
    """Faces too steep to walk, SHORT_RISE to RISER_MAX tall, between a ramp face and a LEVEL one (or `ground`,
    below), both at least REACH square and the ramp rising more than RISER_MIN, with the faces their corners meet:
    an FNV collision ramp's lip onto its landing or its riser up from the floor.
    See: docs/fork/fo4_pipeline.md#ramp-lips
    """
    walk = np.nonzero(nz >= WALKABLE)[0]
    if not len(walk):
        return set()
    tree, marked = cKDTree(corners[walk].reshape(-1, 3)), set()
    sides = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    big = np.linalg.norm(sides, axis=1) >= 2 * REACH ** 2
    tread, ramp_face = big & (nz >= LEVEL), big & (nz < FLAT) & (np.ptp(corners[:, :, 2], axis=1) > RISER_MIN)
    for i in np.nonzero(nz < WALKABLE)[0]:
        z = corners[i, :, 2]
        if not SHORT_RISE - TOUCH <= z.max() - z.min() <= RISER_MAX + TOUCH:
            continue
        top = _met(tree, walk, corners[i][z >= z.max() - TOUCH])
        grounded = z.min() <= ground + TOUCH
        bottom = set() if grounded else _met(tree, walk, corners[i][z <= z.min() + TOUCH])
        on = [tread[list(top)].any(), grounded or tread[list(bottom)].any()]
        ramp = [ramp_face[list(side)].any() for side in (top, bottom)]
        if top and (grounded or bottom) and (ramp[0] and on[1] or on[0] and ramp[1]):
            marked.update([int(i), *top, *bottom])
    return marked


def _met(tree, walk: np.ndarray, points: np.ndarray) -> set:
    """Faces of `walk` that `points` meet within TOUCH; empty unless every point does."""
    near = tree.query_ball_point(points, TOUCH)
    return {int(walk[k // 3]) for hits in near for k in hits} if all(len(h) for h in near) else set()


def _riser_faces(p: np.ndarray, q: np.ndarray, low: float, out: np.ndarray) -> list:
    """Two triangles closing a step from edge p-q down to height `low`, facing `out`."""
    top_p, top_q = p.copy(), q.copy()
    low_p, low_q = np.array([p[0], p[1], low]), np.array([q[0], q[1], low])
    first, second = np.array([top_p, low_p, low_q]), np.array([top_p, low_q, top_q])
    normal = np.cross(first[1] - first[0], first[2] - first[0])[:2]
    if np.dot(normal, out) < 0:
        first, second = first[[0, 2, 1]], second[[0, 2, 1]]
    return [first, second]


def _flights(risers: list) -> list:
    """_edge_steps risers in flights, lowest step first: one outward direction and edge span (to the unit), each
    step's lower level the last one's top and its edge further along the climb; MIN_FLIGHT steps or more, or two
    each rising SHORT_RISE or more.
    See: docs/fork/fo4_pipeline.md#short-flights
    """
    groups = {}
    for riser in risers:
        _, p, q, _, out = riser
        side = np.array([-out[1], out[0]])
        span = tuple(sorted((round(float(p[:2] @ side)), round(float(q[:2] @ side)))))
        groups.setdefault((round(out[0], 1), round(out[1], 1), span), []).append(riser)
    flights = []
    for steps in groups.values():
        steps.sort(key=lambda r: r[1][2])
        flight = [steps[0]]
        for step in steps[1:]:
            last = flight[-1]
            advance = float((last[1][:2] - step[1][:2]) @ step[4])
            if abs(step[3] - last[1][2]) > TOUCH or not TOUCH < advance <= 2 * REACH:
                flights.append(flight)
                flight = []
            flight.append(step)
        flights.append(flight)
    return [f for f in flights if len(f) >= MIN_FLIGHT or len(f) == 2 and
            all(r[1][2] - r[3] >= SHORT_RISE - TOUCH for r in f)]


def _foot(flight: list, walk: tuple, ground: float) -> float:
    """The level `flight`'s helper slab starts from: the floor its first step's lower tread stands over, one step
    down, where that tread ends short of a probe beyond it (a walkable face's plane in `walk`, _edge_steps' tuple,
    or `ground`, more than RISER_MIN and at most RISER_MAX below); else that tread's level, so the slab never
    runs past the floor the flight rises from.
    See: docs/fork/fo4_pipeline.md#flight-foot
    """
    _, p, q, low, out = flight[0]
    frame, planes, _ = walk
    points = np.array([(p[:2] + q[:2]) / 2 + out * reach for reach in (1.5 * REACH, 2 * REACH)])
    heights = (planes[:, :2] @ points.T + planes[:, 2:]).T
    for hit, z in zip(covers_at(frame, points), heights):
        if (hit & (np.abs(z - low) <= TOUCH)).any():
            continue
        floors = [h for h in (*z[hit], ground) if low - RISER_MAX - TOUCH <= h < low - RISER_MIN]
        if floors:
            return float(max(floors))
    return low


def _ramp(flight: list, floor: float) -> 'np.ndarray | None':
    """The 8 corners of `flight`'s stair-helper slab: its top face at the flight's typical pitch (the median
    step's rise over run), raised so no nosing stands above it, from `floor` (_foot) up to the top nosing's
    height, as wide as the widest step edge; None if it does not climb.
    See: docs/fork/fo4_pipeline.md#stair-helper-pitch
    """
    out, low = flight[0][4], floor
    climb, side = -np.asarray(out), np.array([-out[1], out[0]])
    run = np.array([float(p[:2] @ climb) for _, p, _, _, _ in flight])
    rise = np.array([float(p[2]) for _, p, _, _, _ in flight])
    if run[-1] - run[0] <= TOUCH:
        return None
    steps = np.diff(run) > TOUCH
    slope = float(np.median(np.diff(rise)[steps] / np.diff(run)[steps]))
    if slope <= 0:
        return None
    lift = float((rise - slope * run).max())
    foot, end = (low - lift) / slope, (float(rise.max()) - lift) / slope
    edges = [float(v[:2] @ side) for _, p, q, _, _ in flight for v in (p, q)]
    corners = [(*(s * climb + t * side), slope * s + lift - drop) for s in (foot, end)
               for t in (min(edges), max(edges)) for drop in (0.0, RAMP_THICK)]
    return np.array(corners)


def stairs(tris: list, materials: list, unit: float, stairs_of) -> tuple:
    """(tris, materials, ramps) with each step's treads on `stairs_of(material)` and its missing riser added;
    ramps are each flight's stair-helper slab: (8 corners, its lowest tread's stairs material).

    `tris` and ramps are in units of `unit` game units. FNV's floating step
    plates leave no upright face between treads, and FO4's character snags on
    the bare edge; the riser runs from the upper tread's edge down to the lower.
    """
    if not tris:
        return tris, materials, []
    corners, nz = faces(tris, unit)
    ground = float(corners[:, :, 2].min())
    treads = np.nonzero(nz >= FLAT)[0]
    walkable, walk = _walk(corners, nz)
    marked, risers = _edge_steps(corners, treads, walkable, walk)
    marked |= _ground_steps(corners, nz, treads, ground) | _ramp_steps(corners, nz, ground)
    out_mats = [stairs_of(m) if i in marked else m for i, m in enumerate(materials)]
    added = [(tuple(tuple(c / unit) for c in face), stairs_of(materials[i]))
             for i, p, q, low, out in risers for face in _riser_faces(p, q, low, out)]
    ramps = [(ramp / unit, stairs_of(materials[flight[0][0]])) for flight in _flights(risers)
             if (ramp := _ramp(flight, _foot(flight, walk, ground))) is not None]
    return list(tris) + [t for t, _ in added], out_mats + [m for _, m in added], ramps
