"""What stands around a placed FNV furniture: the furniture's own mesh and the cell's objects near it, from FNV's NIFs, in
the furniture's frame (x right, y ahead, z up), and the surface under a point.

See: docs/fork/fo4_furniture_viewer.md#around
"""

import functools
import math
from collections import defaultdict

import numpy as np

from asset_convert.havok.clip_retarget import compose
from fo4_import.app.creature.figure import shown, unit
from fo4_import.app.preview.scene import Part, face_normals
from fo4_import.nif.convert_static import NifFormat
from fo4_import.pipeline.export_index import export_records

#: How far around a furniture's marker an object's box is drawn and felt, in units.
REACH = 70.0
#: The record types of objects a body can rest on.
SOLID = ('STAT', 'FURN', 'MSTT', 'ACTI', 'CONT', 'SCOL', 'DOOR', 'TERM')
#: A surface counts as under a point up to this far above it (the point may sink in).
SINK = 8.0
#: Half the width of the box around the marker what stands around is cut to when drawn, and its top over the marker.
BOX, TOP = 72.0, 90.0
#: How many of a cell's nearest objects are looked at, and how many shapes are kept.
NEAREST, MOST = 400, 80


def turn(rx: float, ry: float, rz: float) -> np.ndarray:
    """The row-vector rotation of a placed reference (radians, clockwise, Z first)."""
    (cx, sx), (cy, sy), (cz, sz) = ((math.cos(a), math.sin(a)) for a in (rx, ry, rz))
    x = np.array([(1, 0, 0), (0, cx, -sx), (0, sx, cx)])
    y = np.array([(cy, 0, sy), (0, 1, 0), (-sy, 0, cy)])
    z = np.array([(cz, -sz, 0), (sz, cz, 0), (0, 0, 1)])
    return x @ y @ z


def at_marker(mark: tuple) -> np.ndarray:
    """The frame of an actor standing at marker (x, y, z, heading)."""
    return compose(np.array(mark[:3], float), turn(0.0, 0.0, mark[3]))


def frame_of(ref: tuple) -> np.ndarray:
    """A kept reference's frame (Places)."""
    out = compose(np.array(ref[1:4]), turn(*ref[4:7]))
    out[:3, :3] *= ref[7]
    return out


class Places:
    """Every reference of an export by its cell, and its objects' models; read on first use."""

    def __init__(self, export):
        """References of `export`."""
        self.export, self.cells, self.by_base, self.models = export, None, defaultdict(list), {}

    def _read(self) -> None:
        """Read every reference's (base, place, turn, scale, FormID), and the models."""
        self.cells = defaultdict(list)
        for sig in SOLID:
            for rec in export_records(self.export, sig):
                self.models[int(rec['FormID'], 16)] = rec.get('Model.MODL', '').lower()
        for rec in export_records(self.export, 'REFR'):
            base = int(rec.get('NAME', '0') or '0', 16)
            numbers = [float(rec.get(k, 0) or 0) for k in ('PosX', 'PosY', 'PosZ', 'RotX', 'RotY', 'RotZ')]
            ref = (base, *numbers, float(rec.get('XSCL.Scale', 1) or 1), rec['FormID'])
            self.cells[rec.get('ParentCELL')].append(ref)
            self.by_base[base].append((rec.get('ParentCELL'), ref))

    def of(self, base: int) -> list:
        """[(cell FormID, reference)] of base `base`, in FormID order."""
        if self.cells is None:
            self._read()
        return sorted(self.by_base.get(base, ()), key=lambda found: found[1][8])

    def near(self, cell: str, ref: tuple) -> list:
        """[(model, frame in `ref`'s frame)] of the solid objects of `cell` but `ref`, nearest first."""
        back, out = np.linalg.inv(frame_of(ref)), []
        for other in self.cells[cell]:
            model = self.models.get(other[0])
            if model and other is not ref:
                frame = frame_of(other) @ back
                out.append((float(np.linalg.norm(frame[3, :3])), len(out), model, frame))
        return [(model, frame) for _, _, model, frame in sorted(out, key=lambda o: o[:2])]


def geometry(root) -> list:
    """[(points, triangles)] of the shapes FNV draws under NIF `root`, in its frame."""
    out = []
    for geom in root.tree():
        if not isinstance(geom, NifFormat.NiTriBasedGeom) or not geom.data or not shown(geom):
            continue
        points = np.array([(v.x, v.y, v.z, 1.0) for v in geom.data.vertices]).reshape(-1, 4)
        tris = np.array(geom.data.get_triangles(), np.uint32).reshape(-1, 3)
        if len(tris):
            out.append(((points @ np.array(geom.get_transform(root).as_list()))[:, :3], tris))
    return out


def cut(triangles: np.ndarray, low: np.ndarray, high: np.ndarray) -> np.ndarray:
    """`triangles` (n x 3 x 3) cut to the box from `low` to `high`, its left over pieces again triangles."""
    out = []
    for polygon in triangles[(triangles.max(1) >= low).all(1) & (triangles.min(1) <= high).all(1)]:
        for axis in range(3):
            for sign, edge in ((1.0, low[axis]), (-1.0, high[axis])):
                polygon = _cut_plane(polygon, sign * (polygon[:, axis] - edge)) if len(polygon) else polygon
        out += [polygon[[0, i, i + 1]] for i in range(1, len(polygon) - 1)]
    return np.array(out).reshape(-1, 3, 3)


def _cut_plane(polygon: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """`polygon`'s points where `inside` (a distance each) is not negative, with the crossings."""
    out = []
    for i, (p, d) in enumerate(zip(polygon, inside)):
        q, e = polygon[i - 1], inside[i - 1]
        if (d < 0) != (e < 0):
            out.append(q + (p - q) * e / (e - d))
        if d >= 0:
            out.append(p)
    return np.array(out).reshape(-1, 3)


class Around:
    """The shapes near one spot: Parts to draw and triangles to feel."""

    def __init__(self, shapes: list, center=(0.0, 0.0, 0.0)):
        """`shapes`: [(points, triangles)] in the furniture's frame; the marker at `center`."""
        low, high = np.array(center) - BOX, np.array(center) + (BOX, BOX, TOP)
        drawn = [cut(points[tris], low, high).reshape(-1, 3) for points, tris in shapes]
        self.parts = [_part(p, np.arange(len(p), dtype=np.uint32).reshape(-1, 3)) for p in drawn if len(p)]
        found = [points[tris] for points, tris in shapes]
        self.triangles = np.concatenate(found) if found else np.zeros((0, 3, 3))

    def under(self, points: np.ndarray) -> np.ndarray:
        """The height of the surface under each of `points` (up to SINK above it); -inf for none."""
        tris = self.triangles
        if not len(tris) or not len(points):
            return np.full(len(points), -np.inf)
        low, high = points[:, :2].min(0) - 1, points[:, :2].max(0) + 1
        tris = tris[(tris[:, :, :2].max(1) >= low).all(1) & (tris[:, :, :2].min(1) <= high).all(1)]
        a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
        det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
        a, b, c, det = (v[np.abs(det) > 1e-9] for v in (a, b, c, det))
        x, y, z = points[:, :1], points[:, 1:2], points[:, 2:]
        u = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / det
        v = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / det
        height = u * a[:, 2] + v * b[:, 2] + (1 - u - v) * c[:, 2]
        inside = (u >= 0) & (v >= 0) & (u + v <= 1) & (height <= z + SINK)
        return np.where(inside, height, -np.inf).max(1, initial=-np.inf)


def _part(points: np.ndarray, tris: np.ndarray) -> Part:
    """A preview Part of plain triangles."""
    normals = unit(face_normals(points, tris)).astype(np.float32)
    return Part('around', points.astype(np.float32), normals, np.zeros((len(points), 2), np.float32), tris)


class Scenery:
    """Builds Around objects for spots: the furniture's own mesh, and a placed one's cell."""

    def __init__(self, shop):
        """Meshes and places through `shop` (spots.Shop)."""
        self.shop, self.places = shop, Places(shop.export)
        self.shapes = functools.lru_cache(512)(self._shapes)

    def _shapes(self, model: str) -> list:
        """geometry() of FNV `model`."""
        root = self.shop.fnv_root(model)
        return geometry(root) if root is not None else []

    def around(self, spot, place: 'tuple | None') -> Around:
        """What is near `spot`'s marker: its own mesh, and the objects near its `place` (Places.of; None: none)."""
        shapes, center = list(self.shapes(spot.model)), np.array(spot.theirs[:3])
        for model, frame in (self.places.near(*place) if place else [])[:NEAREST]:
            for points, tris in self.shapes(model):
                moved = points @ frame[:3, :3] + frame[3, :3]
                if (moved.min(0) - REACH <= center).all() and (moved.max(0) + REACH >= center).all():
                    shapes.append((moved, tris))
        return Around(shapes[:MOST], center)
