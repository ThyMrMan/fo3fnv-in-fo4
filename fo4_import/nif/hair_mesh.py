"""An FNV hair or beard mesh, worn on FO4's head (nif.headgear), as an FO4 head part's mesh.

FNV draws a hair by its vertices as they stand, whatever its shapes' own
transforms say, so it is read that way (fnv_hair). A HAIR mesh has a NoHat
and a Hat shape, what FNV draws bareheaded and under a hat; FO4 has one shape
whose first sub-segment, slot 30, a hat hides. So both become one: the
triangles NoHat alone has are the top (30), Hat's the rest (31), those in both
once. A hair without the pair takes the split of the vanilla hair triangles
nearest its own (majority of FIELD_NEIGHBOURS centres, both sexes' hairs
pooled; 90.5% agreement leaving each vanilla hair out in turn). A beard is one
sub-segment in vanilla beards' slot. Locks take vanilla hair's commonest
NiAlphaProperty (alpha-tested). Hair painted on the skin (shaved, stubble), and
locks where they lie on it and fade out, are a mesh of their own (Edge) with
vanilla's for that, a blended decal, as vanilla's hairlines.

See: docs/fork/fo4_facegen_plan.md#own-hair
"""

import hashlib
import struct
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import Delaunay, cKDTree

from fo4_import.base.install import FALLOUT4_DIR, game_archives
from fo4_import.nif import file as nif_file
from fo4_import.nif import fnv_file
from fo4_import.nif.blocks import DESC_SKINNED_COLOR, NONE, Reader, pack_tri_shape, read_tri_shape, sphere_bound
from fo4_import.nif.convert_static import (DECAL_FLAGS, DOUBLE_SIDED, IDENTITY, NODE_FLAGS, SEEN_ALPHA, SOLID_ALPHA,
                                           VERTEX_COLORS, Converted, NifFormat, ShapeMaterial, emit, mostly_partial,
                                           texture_alpha)
from fo4_import.nif.headgear import HeadFit, above_hair_line, segments, shape_arrays, worn
from fo4_import.nif.skin_tight import Skin
from fo4_import.nif.weapon import HIDDEN
from fo4_import.pipeline.work_cache import cached

#: Vanilla hair meshes, and names marking ones that are no head hair (FaceBones copies, hairlines, beards).
HAIR_FOLDER = 'meshes\\actors\\character\\characterassets\\hair\\'
#: The game archive those meshes are in: its size is what fallout4_hat_field() is kept by.
HAIR_ARCHIVE = FALLOUT4_DIR / 'Data' / 'Fallout4 - Meshes.ba2'
NOT_HAIR = ('facebones', 'hairline', 'beard')
#: Slots of a hair's top (hidden under hats) and the rest; vanilla hair centres a converted triangle polls.
HAIR_TOP, HAIR_REST, FIELD_NEIGHBOURS = 30, 31, 25
#: NiAlphaProperty flags of vanilla hair locks (62 of its 92 shapes) and of hair painted on the skin.
HAIR_ALPHA, PAINTED_ALPHA = 4844, 4333
#: Shader flags vanilla hair has: flags1 Greyscale_To_PaletteColor and Cast_Shadows, flags2 Anisotropic_Lighting.
TO_PALETTE, CAST_SHADOWS, ANISOTROPIC = 0x10, 0x200, 0x200000
#: FNV hair's shapes drawn bareheaded and under a hat (lowercase); most vertices one shape indexes.
NO_HAT, HAT, MAX_VERTICES = 'nohat', 'hat', 0xFFFF
#: What a hair kept between builds calls its material.
MATERIAL = 'materials\\hair.bgsm'
#: Decimals of a corner's position by which a triangle of NoHat is one of Hat's.
SAME_PLACE = 3
#: How near FNV's skin (head units) a blended hair triangle comes, and how far off it one rises from it.
ON_SKIN, RAISED = 0.7, 0.1
#: Between which heights off that skin blended hair's cut copy goes from its SURE texels alone to all that locks show.
RISING, LOOSE, SURE, SHOWN = 0.5, 1.0, 235, 90
#: The least share of a triangle's texels that fade where hair does.
FADING = 0.02
#: The share of a sheet of fading triangles on the skin past which all of it is the soft edge.
WHOLE = 0.8
#: Barycentric points across a triangle its fading texels are counted at.
GRID = np.array([(i + 1 / 3, j + 1 / 3, 13 - i - j - 2 / 3) for i in range(13) for j in range(13 - i)]) / 13


@dataclass(frozen=True)
class Edge:
    """Which half of a hair a mesh is: what of its FNV `texture` is blended on the skin (`soft`), or what is cut."""
    texture: Path
    soft: bool


def sub_segments(raw: bytes) -> tuple:
    """(shape, [(first triangle, triangles, slot)]) of a BSSubIndexTriShape block's sub-segments; [] when its
    shared data has cuts (not a plain head item)."""
    reader = Reader(raw)
    shape = read_tri_shape(reader)
    tail = raw[reader.pos:]
    _, n_segments, _ = struct.unpack_from('<3I', tail, 0)
    pos, subs = 12, []
    for _ in range(n_segments):
        n_sub = struct.unpack_from('<4I', tail, pos)[3]
        subs += [struct.unpack_from('<2I', tail, pos + 16 + 16 * i) for i in range(n_sub)]
        pos += 16 + 16 * n_sub
    n_shared, total = struct.unpack_from('<2I', tail, pos)
    data = [struct.unpack_from('<3I', tail, pos + 8 + 4 * n_shared + 12 * i) for i in range(total)]
    if any(cuts for _, _, cuts in data):
        return shape, []
    return shape, [(start // 3, count, slot) for (start, count), (slot, _, _) in zip(subs, data[n_shared:])]


@cache
def hat_field(archives) -> tuple:
    """(tree over vanilla hair triangle centres, whether each is in the hair top) of `archives`' split hairs."""
    centres, top = [], []
    for name in archives.names(HAIR_FOLDER):
        if not name.endswith('.nif') or any(word in name for word in NOT_HAIR):
            continue
        for kind, raw in nif_file.read(archives.read(name)).blocks:
            shape, subs = sub_segments(raw) if kind == 'BSSubIndexTriShape' else (None, [])
            if {slot for _, _, slot in subs} != {HAIR_TOP, HAIR_REST}:
                continue
            points, _, _, tris = shape_arrays(shape)
            flags = np.zeros(len(tris), bool)
            for first, count, slot in subs:
                flags[first:first + count] = slot == HAIR_TOP
            centres.append(points[tris].mean(1))
            top.append(flags)
    return cKDTree(np.vstack(centres)), np.concatenate(top)


def in_top(field: tuple, centres: np.ndarray) -> np.ndarray:
    """Whether each triangle centre is in the hair top: its vanilla neighbours' vote."""
    tree, top = field
    _, near = tree.query(centres, k=FIELD_NEIGHBOURS)
    return top[near].mean(1) > 0.5


@cache
def fallout4_hat_field() -> tuple:
    """(hat_field() of Fallout 4's own archives, kept between builds; its SHA-1)."""
    field = cached('hat_field', __name__, (HAIR_ARCHIVE.stat().st_size,),
                   lambda: hat_field.__wrapped__(game_archives()))
    return field, hashlib.sha1(np.asarray(field[0].data).tobytes() + field[1].tobytes()).hexdigest()


def sits_on_hair(points: np.ndarray, field: tuple) -> bool:
    """Whether a hat at FO4-frame `points` leaves the hair top showing: its footprint holds under half of `field`'s
    hair top, or it cannot be tipped to the hair line (headgear.above_hair_line).
    See: docs/fork/fo4_spikes.md#hat-above-hair
    """
    tree, top = field
    inside = Delaunay(points[:, :2]).find_simplex(tree.data[top][:, :2]) >= 0
    return bool(inside.mean() < 0.5) or above_hair_line(points)


def fnv_hair(path) -> dict:
    """{shape name, lowercase: (positions, UVs, normals, triangles)} of an FNV hair mesh's shapes not marked hidden,
    their vertices as they stand.
    See: docs/fork/fo4_facegen_plan.md#own-hair
    """
    out = {}
    for geom in (b for b in fnv_file.read(path).blocks if isinstance(b, NifFormat.NiTriBasedGeom) and not b.flags & HIDDEN):
        data = geom.data
        out.setdefault(geom.name.decode('cp1252').lower(), (
            np.array([(v.x, v.y, v.z) for v in data.vertices]), np.array([(c.u, c.v) for c in data.uv_sets[0]]),
            np.array([(n.x, n.y, n.z) for n in data.normals]), np.array(data.get_triangles())))
    return out


def two_sided(path) -> bool:
    """Whether FNV draws a hair mesh's triangles from behind too."""
    return any(isinstance(b, NifFormat.NiStencilProperty) for b in fnv_file.read(path).blocks)


def _corners(points: np.ndarray, tris: np.ndarray) -> list:
    """Each triangle by its corners' places, its winding kept."""
    out = []
    for t in np.round(points, SAME_PLACE)[tris].tolist():
        first = t.index(min(t))
        out.append((*t[first], *t[first - 2], *t[first - 1]))
    return out


def one_shape(shapes: dict) -> tuple:
    """((positions, UVs, normals, triangles) of fnv_hair `shapes` as one, how many of its first triangles are the
    top): NoHat's own triangles, then all of Hat's; None for the top of a hair without that pair.
    See: docs/fork/fo4_facegen_plan.md#own-hair-hat
    """
    bare, hat = shapes.get(NO_HAT), shapes.get(HAT)
    if bare is None or hat is None or len(bare[0]) + len(hat[0]) > MAX_VERTICES:
        return next((s for name, s in shapes.items() if name != HAT), hat), None
    kept = set(_corners(hat[0], hat[3]))
    top = np.array([c not in kept for c in _corners(bare[0], bare[3])])
    tris = np.vstack([bare[3][top], hat[3] + len(bare[0])])
    return (*(np.vstack([b, h]) for b, h in zip(bare[:3], hat[:3])), tris), int(top.sum())


def _sheets(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Per triangle, the number of the connected sheet it is of: those sharing a corner's place."""
    place = np.unique(np.round(points, SAME_PLACE), axis=0, return_inverse=True)[1].reshape(-1)[tris]
    count, corners = len(tris), place.max(initial=0) + 1
    joins = coo_matrix((np.ones(place.size), (np.repeat(np.arange(count), 3), count + place.ravel())), (count + corners,) * 2)
    return connected_components(joins, directed=False)[1][:count]


def halves(geometry: tuple, texture: Path, fit: HeadFit) -> tuple:
    """(whether each triangle of FNV hair `geometry` (one_shape's) is cut, whether it is blended, how loose each
    vertex is, 0 to 1). Blended: its texels in FNV `texture` fade out (all do in a mostly_partial one) and it, or WHOLE
    of its sheet, comes to the skin of FNV's own head in `fit`. Cut: the rest and, when any blended vertex is loose,
    each raised triangle that shows when cut.
    See: docs/fork/fo4_facegen_plan.md#loose-hair
    """
    (points, uvs, _, tris), alpha = geometry, texture_alpha(texture)
    if alpha is None:
        return np.ones(len(tris), bool), np.zeros(len(tris), bool), np.ones(len(points))
    at = np.einsum('sk,tkd->tsd', GRID, uvs[tris])
    (h, w), across = alpha.shape, np.floor(at)
    texels = alpha[((at - across)[..., 1] * h).astype(int), ((at - across)[..., 0] * w).astype(int)]
    fades = mostly_partial(alpha) | (((texels >= SEEN_ALPHA) & (texels < SOLID_ALPHA)).mean(1) > FADING)
    spots = np.einsum('sk,tkd->tsd', GRID[::6], points[tris])
    height = fit.skins[0].height(spots.reshape(-1, 3))[0].reshape(len(tris), -1) / fit.s
    low, high = height.min(1), height.max(1)
    soft = fades & (low < ON_SKIN)
    if soft.any():
        sheet = np.unique(_sheets(points, tris[fades]), return_inverse=True)[1]
        soft[fades] |= (np.bincount(sheet, soft[fades]) / np.bincount(sheet) > WHOLE)[sheet]
    loose = np.clip((fit.skins[0].height(points)[0] / fit.s - RISING) / (LOOSE - RISING), 0, 1)
    if not loose[tris[soft]].any():
        return ~soft, soft, np.ones(len(points))
    loose[tris[~soft | (high > LOOSE)]] = 1
    shows = texels.max(1) >= np.where(loose[tris].any(1), SHOWN, SURE)
    return ~soft | (shows & (high > RAISED)), soft, loose


def _faded(shape: dict, shader: dict, alpha: np.ndarray) -> None:
    """Give each corner of head part `shape`'s triangles the vertex `alpha` [triangle, corner], as vanilla hair has.
    See: docs/fork/fo4_facegen_plan.md#loose-hair
    """
    of = np.empty(len(shape['vertices']), int)
    of[np.array(shape['triangles'])] = np.rint(255 * alpha)
    shape['vertices'] = [{**v, 'color': (255, 255, 255, int(a))} for v, a in zip(shape['vertices'], of)]
    shape['vertex_desc'] = DESC_SKINNED_COLOR
    shader['flags2'] |= VERTEX_COLORS


def _only(shape: dict, kept: np.ndarray, top: 'int | None') -> 'int | None':
    """Leave head part `shape` the triangles `kept` and their vertices; how many are of its first `top`."""
    tris = np.array(shape['triangles'])[kept]
    used, place = np.unique(tris, return_inverse=True)
    shape['vertices'] = [shape['vertices'][i] for i in used]
    shape['triangles'] = [tuple(t) for t in place.reshape(-1, 3).tolist()]
    shape['bound'] = sphere_bound([v['position'] for v in shape['vertices']])
    return None if top is None else int(kept[:top].sum())


def _segmented(shape: dict, top: 'int | None', slot: 'int | None', skin: Skin) -> list:
    """The [(slot, triangles)] of head part `shape`: all in `slot` when given, else HAIR_REST then HAIR_TOP, which its
    first `top` triangles are, or those vanilla hair's vote gives it (in_top). Its triangles are put in that order,
    each slot's from `skin` outward. See: docs/fork/fo4_facegen_plan.md#own-hair-order
    """
    points, _, _, tris = shape_arrays(shape)
    centres, up = points[tris].mean(1), np.arange(len(tris)) < (top or 0)
    if slot is None and top is None:
        up = in_top(fallout4_hat_field()[0], centres)
    shape['triangles'] = [tuple(t) for t in tris[np.lexsort((skin.height(centres)[0], up))].tolist()]
    return [(s, n) for s, n in ((slot or HAIR_REST, int((~up).sum())), (HAIR_TOP, int(up.sum()))) if n]


def head_part(path, fit: HeadFit, material: tuple, slot: int = None, edge: Edge = None) -> 'bytes | None':
    """_head_part() on the material at `material`'s path (its path, its BGSM dict), kept between builds without that
    path or its maps', which name the plugin: a mod wears its game's hair as the game's build made it.
    See: docs/fork/fo4_facegen_plan.md#hair-over-skin
    """
    name, mat = material
    mat = {**mat, 'textures': {'envmap': mat['textures'].get('envmap', '')}}
    votes = fallout4_hat_field()[1] if slot is None else ''
    half = None if edge is None else (edge.texture.read_bytes(), edge.soft)
    made = cached('hair_part', __name__, (Path(path).read_bytes(), fit.digest, mat, slot, votes, half),
                  lambda: _head_part(path, fit, mat, slot, edge))
    if made is None:
        return None
    nif = nif_file.read(made)
    nif.strings[nif.strings.index(MATERIAL)] = name
    return nif_file.write(nif)


def _head_part(path, fit: HeadFit, mat: dict, slot: 'int | None', edge: 'Edge | None') -> 'bytes | None':
    """FNV hair or beard mesh `path` as a head part's NIF, placed by `fit`, on a material named MATERIAL of BGSM dict
    `mat` (painted hair when a decal); a beard's triangles all in `slot`; only the half `edge` names, None without it. Its
    shader doesn't say it has a flow map, as vanilla hair's don't.
    See: docs/fork/fo4_facegen_plan.md#own-hair
    """
    geometry, top = one_shape(fnv_hair(path))
    static = nif_file.NifFile(strings=['Hair'])
    static.blocks = [('NiNode', {'name': 0, 'extra': [], 'controller': NONE, 'flags': NODE_FLAGS, 'translation': (0.0,) * 3,
                                 'rotation': IDENTITY, 'scale': 1.0, 'collision': NONE, 'children': [1]})]
    alpha = PAINTED_ALPHA if mat['decal'] else HAIR_ALPHA, mat['alpha_test_ref']
    flags = TO_PALETTE | (DECAL_FLAGS if mat['decal'] else 0), ANISOTROPIC if mat['aniso_lighting'] else 0
    emit(static, 'Hair', (*geometry[:3], None, None), geometry[3],
         ShapeMaterial('lit', MATERIAL, {**mat, 'glowmap': False}, [], alpha, None, flags1=flags[0], flags2=flags[1]), Converted(static))
    nif = nif_file.read(worn(nif_file.write(static), fit, (HAIR_REST if slot is None else slot,), tight=True))
    at, raw = next((i, raw) for i, (kind, raw) in enumerate(nif.blocks) if kind == 'BSSubIndexTriShape')
    shape, _ = sub_segments(raw)
    shader = nif.blocks[shape['shader']][1]
    if edge is not None:
        *parted, loose = halves(geometry, edge.texture, fit)
        if not parted[edge.soft].any():
            return None
        if not edge.soft and loose.min() < 1:
            least = alpha[1] / SURE
            _faded(shape, shader, least + (1 - least) * loose[geometry[3]])
        top = _only(shape, parted[edge.soft], top)
    shader['flags1'] = shader['flags1'] & ~CAST_SHADOWS | (CAST_SHADOWS if mat['cast_shadows'] else 0)
    shader['flags2'] = shader['flags2'] & ~DOUBLE_SIDED | (DOUBLE_SIDED if mat['two_sided'] else 0)
    parts = _segmented(shape, top, slot, fit.skins[1])
    nif.blocks[at] = ('BSSubIndexTriShape', pack_tri_shape(shape) + segments(parts))
    return nif_file.write(nif)
