"""The player's first-person view of a hold: the camera's frame and height, what of the weapon is on screen, the arms'
cut ends, the sights against the camera's axis.

See: docs/fork/fo4_gun_hold_viewer.md#first-person
"""

import math
import struct
from dataclasses import dataclass, field

import numpy as np

from fo4_import.havok.gun_clips import FO4_VIEW_FOV, VIEW_ASPECT, VIEWS, fnv_frames
from fo4_import.havok.gun_view import WIDE, homogeneous
from fo4_import.nif.gun import SIGHTING
from fo4_import.spike.gun_choice import PROP_ZOOM, properties
from fo4_import.spike.weapon_mods import ZOOM_Z
from record_convert.base.plugin_reader import first_sub, walk

#: The actor (trial.ACTORS) shown in first person.
FIRST = 'First person'
#: The camera bone.
CAMERA = VIEWS[0].camera[1]
#: Half the 16:9 screen's width and height a unit ahead of the camera.
ACROSS = math.tan(math.radians(FO4_VIEW_FOV / 2)) * WIDE
UPWARD = ACROSS * VIEW_ASPECT
#: The word in the names of clips played with the camera at the sights.
SIGHTED = 'sighted'
#: Warning kinds: the weapon off screen, an arm's cut end on it, the crosshair covered, the sights off the axis.
KINDS = OFF_SCREEN, CUT, COVERED, SIGHTS = 'screen', 'cut', 'covered', 'sights'
#: How far ahead of the camera the crosshair's ray goes.
RAY = 200.0
#: FO4 WEAP DNAM flag of a bolt-action gun (its WPNBoltCharge clips play).
BOLT_ACTION = 0x400000
#: A weapon this share on screen or more in FO4's clip is off it at under a quarter of that share in ours.
ON_SCREEN, LOST = 0.3, 0.25
#: More cut points of the arms in view than FO4's clip shows, and units the eye point may sit off the camera's axis.
CUTS, OFF_AXIS = 3, 1.0
#: How near its own end of a ray a triangle is the point's own.
OWN = 0.98


# ---------------------------------------------------------------------------
# The camera's height
# ---------------------------------------------------------------------------

def zoom_z(fo4: bytes, zoom: 'int | None') -> float:
    """How far up ZOOM `zoom` of Fallout4.esm moves the sighted camera."""
    gnam = next((first_sub(r.body, b'GNAM') for r, _ in walk(fo4, b'ZOOM') if r.form_id == zoom), None)
    return struct.unpack_from('<f', gnam, ZOOM_Z)[0] if gnam else 0.0


def rows(guns, combo: tuple) -> list:
    """properties() of every part of `combo`."""
    return [p for fid in combo for p in properties(dict(guns.mods.get(fid, [])).get(b'DATA', bytes(8)))]


def lifts(guns, rec: dict, choice, template: list, eye: 'float | None') -> list:
    """[our sighted camera's height over the camera bone, FO4's] of FNV gun `rec` on `choice` (`template`: its record's
    subrecords), `eye` its clips' lift: as the built records add up."""
    parts, wzmd, added = rows(guns, choice.includes), dict(template).get(b'WZMD'), guns.parts_lift(choice.includes)
    zooms = [struct.unpack('<I', v)[0] for _, _, prop, v in parts if prop == PROP_ZOOM] + ([struct.unpack('<I', wzmd)[0]] if wzmd else [])
    theirs = zoom_z(guns.builder.fo4, zooms[0] if zooms else None) + added
    scope_z = guns.fnv_scope(rec, choice.includes)[2]
    ours = theirs if scope_z is None else scope_z + added
    return [ours + (guns.clip_lift(eye, template, choice.includes, scope_z) if choice.receiver is not None else 0.0), theirs]


def unplayed(clip: str, automatic: bool, bolt: bool) -> bool:
    """Whether a gun never plays `clip`: automatic fire or a bolt it hasn't."""
    return not automatic and 'fireauto' in clip or not bolt and 'boltcharge' in clip


def eye_point(fnv_path, matrix: np.ndarray) -> list:
    """FNV mesh's ##SightingNode in the Weapon frame (`matrix`), [] for none."""
    frames = fnv_frames(fnv_path)
    return (frames[SIGHTING] @ matrix)[3, :3].tolist() if SIGHTING in frames else []


# ---------------------------------------------------------------------------
# The view
# ---------------------------------------------------------------------------

def raised(camera: np.ndarray, lift: float) -> np.ndarray:
    """Camera frame `camera` moved `lift` up its own up axis."""
    out = camera.copy()
    out[3, :3] += lift * camera[1, :3]
    return out


def seen(points: np.ndarray, camera: np.ndarray) -> np.ndarray:
    """`points` in the camera's frame: right, up, behind."""
    return (homogeneous(points) @ np.linalg.inv(camera))[:, :3]


def on_screen(points: np.ndarray) -> np.ndarray:
    """Which seen() points a 16:9 screen shows."""
    ahead = -points[:, 2]
    return (ahead > 0) & (np.abs(points[:, 0]) < ahead * ACROSS) & (np.abs(points[:, 1]) < ahead * UPWARD)


def boundary(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """The vertices on the open edges of a mesh, vertices at one place taken as one."""
    _, first, same = np.unique(np.round(points, 2), axis=0, return_index=True, return_inverse=True)
    welded = same.reshape(-1)[tris]
    edges = np.sort(np.vstack([welded[:, [0, 1]], welded[:, [1, 2]], welded[:, [2, 0]]]), axis=1)
    each, counts = np.unique(edges, axis=0, return_counts=True)
    return first[np.unique(each[counts == 1])]


def hidden(point: np.ndarray, eye: np.ndarray, corners: tuple) -> bool:
    """Whether a triangle of `corners` (a, b, c arrays) lies between `eye` and `point`."""
    ray, (a, b, c) = point - eye, corners
    e1, e2 = b - a, c - a
    p = np.cross(ray, e2)
    det = np.einsum('ij,ij->i', e1, p)
    inv = 1.0 / np.where(np.abs(det) < 1e-12, np.inf, det)
    s = eye - a
    u = np.einsum('ij,ij->i', s, p) * inv
    q = np.cross(s, e1)
    v, t = (q @ ray) * inv, np.einsum('ij,ij->i', e2, q) * inv
    return bool(((u > 0) & (v > 0) & (u + v < 1) & (t > 0) & (t < OWN)).any())


def surface_share(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    """The share of triangles' surface (`a`, `b`, `c`: seen() corners) a screen shows."""
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    total = float(area.sum())
    return float(area[on_screen((a + b + c) / 3.0)].sum()) / total if total else 0.0


@dataclass
class Look:
    """What the player sees of one frame: the weapon's share on screen (of its surface), the arms' cut points in view,
    the nearest of either ahead of the camera, whether one covers the crosshair, the eye point's offset (right, up)
    from the axis where the sights are raised."""
    shown: float
    cut: int
    near: float
    covered: bool = False
    sight: list = field(default_factory=list)

    def lines(self) -> list:
        """The view in words."""
        out = [f'Weapon {self.shown:.0%} on screen, cut arm points in view {self.cut}, nearest {self.near:.1f}']
        out += ['The crosshair is covered'] if self.covered else []
        return out + ([f'Sights off the axis: right {self.sight[0]:.1f}, up {self.sight[1]:.1f}'] if self.sight else [])


def look(camera: np.ndarray, weapon: tuple, arms: tuple, cut: np.ndarray, eye: 'np.ndarray | None') -> Look:
    """The Look from `camera` at posed meshes `weapon` and `arms` (points, triangles); `cut`: boundary() of the arms'
    points, `eye` the eye point or None."""
    gun, body = seen(weapon[0], camera), seen(arms[0], camera)
    every = np.vstack([gun, body])
    inside, origin = on_screen(every), np.zeros(3)
    tris = np.vstack([weapon[1], arms[1] + len(gun)])
    corners = tuple(every[tris[:, k]] for k in range(3))
    ends = body[cut][on_screen(body[cut])]
    open_to = sum(not hidden(p, origin, corners) for p in ends)
    at = [] if eye is None else seen(eye[None], camera)[0, :2].tolist()
    return Look(surface_share(*(c[:len(weapon[1])] for c in corners)), open_to,
                float(-every[inside][:, 2].max()) if inside.any() else math.inf,
                hidden(np.array([0.0, 0.0, -RAY]), origin, corners), at)


def warnings(ours: Look, theirs: Look, sighted: bool = False) -> list:
    """The warnings (measure.warnings' form) of what our view shows worse than FO4's, sights raised (`sighted`) or not."""
    out = []
    if theirs.shown >= ON_SCREEN and ours.shown < LOST * theirs.shown:
        out.append((OFF_SCREEN, 100.0 * (theirs.shown - ours.shown),
                    f'weapon {ours.shown:.0%} on screen (FO4 {theirs.shown:.0%})'))
    if ours.cut >= theirs.cut + CUTS:
        out.append((CUT, float(ours.cut - theirs.cut), f'{ours.cut} cut arm points in view (FO4 {theirs.cut})'))
    if ours.covered and not theirs.covered and not sighted:
        out.append((COVERED, RAY / max(ours.near, 1.0), f'the crosshair is covered ({ours.near:.1f} ahead)'))
    off = math.hypot(*ours.sight) if ours.sight else 0.0
    if off > OFF_AXIS:
        out.append((SIGHTS, off, f'sights {off:.1f} off the axis (right {ours.sight[0]:.1f}, up {ours.sight[1]:.1f})'))
    return out
