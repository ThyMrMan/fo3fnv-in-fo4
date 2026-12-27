"""Fallout 4's head laid onto FNV's: its own mesh, skinning and vertex order in the shape of an NPC's FNV head.

`wrapped` lays the face over FNV's average head once per sex, by the mesh and the way its surface faces, so a brow
lands on the brow and a lip on the lip. Every vertex then keeps its spot on FNV's head and goes where the NPC's own
FaceGen has it. The skull, the ears and the body seam stay Fallout 4's, so hats, hair and necks still fit. `heads`
does it to a whole FaceGeom NIF.

See: docs/fork/fo4_facegen_plan.md#wrapped-heads
"""

from dataclasses import dataclass

import numpy as np
from scipy.sparse import csc_matrix, identity
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

from fo4_import.face import bake, chargen, facegeom
from fo4_import.face.fnv_head import FnvHead
from fo4_import.face.memo import by_content
from fo4_import.face.reshape import relit, surface_normals, welded, whole
from fo4_import.nif import file as nif_file
from fo4_import.nif.skin_tight import Skin, over_skin

#: How stiffly the mesh holds together, loosened step by step, and the rounds of matching at each.
STIFFNESS, ROUNDS = (30.0, 10.0, 3.0, 1.0), 8
#: Head units a vertex may be from its match, the cosine their surfaces may differ by, and the samples tried.
REACH, ALIKE, TRIES = 1.2, 0.5, 24
#: Points this near (head units) on opposite sides (cosine) go together, as closed lips do, and how strongly.
BOTH_SIDES, OPPOSITE, TIE = 0.4, -0.3, 4
#: The pull (of a matched vertex's 1) of one with no match toward where it stands.
REST = 1e-4
#: Head units from the eyes the face is whole to, and where it ends: behind them, and above them.
BEHIND, ABOVE = (4.0, 6.5), (3.0, 6.0)
#: Head units off an eyeball within which a lid keeps its distance from it wholly, and where that ends.
LID = 0.25, 0.8
#: The expression morphs that close the eyes.
BLINK = ('luprliddn', 'ruprliddn')
#: Head units between two lid points that meet in a blink, and how far the lids about them give way with them.
MEET, GIVE = 0.15, 0.5
#: Head units the teeth and gums go deeper, behind cheeks flatter than Fallout 4's, so a smile hides them.
DEEPER = 0.3
#: HDPT types of hair and beards, and of the skin they lie on: the face, the head's rear.
HAIRS, SKIN = (3, 4), (1, 9)
#: Surface samples a part's vertex moves with.
NEAR = 6


# ---------------------------------------------------------------------------
# The face
# ---------------------------------------------------------------------------

def share(points: np.ndarray, eyes: np.ndarray) -> np.ndarray:
    """Per point, how much is face, not skull or ear, around eye center `eyes`."""
    behind, above = eyes[1] - points[:, 1], points[:, 2] - eyes[2]
    faded = ((end - away) / (end - begin) for away, (begin, end) in ((behind, BEHIND), (above, ABOVE)))
    return np.prod([np.clip(f, 0.0, 1.0) for f in faded], axis=0)


def tied(points: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """[pair, 2] the `points` that go together though no edge joins them (BOTH_SIDES)."""
    pairs = cKDTree(points).query_pairs(BOTH_SIDES, output_type='ndarray')
    return pairs[(normals[pairs[:, 0]] * normals[pairs[:, 1]]).sum(1) < OPPOSITE]


def _edges(points: np.ndarray, tris: np.ndarray, normals: np.ndarray) -> csc_matrix:
    """The [point, point] matrix summing each point's difference from its neighbors over the edges of `tris` and,
    TIE times, over tied()."""
    pairs = np.unique(np.sort(np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), 1), axis=0)
    pairs, count = np.vstack([pairs, np.repeat(tied(points, normals), TIE, axis=0)]), len(points)
    rows, ones = np.arange(len(pairs)), np.ones(len(pairs))
    ends = csc_matrix((np.r_[ones, -ones], (np.r_[rows, rows], pairs.T.ravel())), shape=(len(pairs), count))
    return (ends.T @ ends).tocsc()


def _matches(points: np.ndarray, normals: np.ndarray, target: tuple) -> tuple:
    """(each point's nearest sample of `target` = (samples, their normals) facing as it does, whether one is in
    REACH)."""
    samples, facing = target
    away, near = bake.point_tree(samples).query(points, k=TRIES)
    alike = ((facing[near] * normals[:, None]).sum(2) > ALIKE) & (away < REACH)
    return samples[near[np.arange(len(points)), alike.argmax(1)]], alike.any(1)


@by_content
def laid(points: np.ndarray, tris: np.ndarray, onto: np.ndarray, onto_tris: np.ndarray, face: np.ndarray) -> np.ndarray:
    """`points` of the mesh `tris` laid on the surface `onto` / `onto_tris`, each pulled there by its `face` share,
    the mesh holding together (STIFFNESS); kept per process (memo)."""
    welds = welded(points)
    first = np.unique(welds, return_index=True)[1]
    start, pull, mesh = points[first], face[first], welds[tris]
    mesh = mesh[(mesh != np.roll(mesh, 1, axis=1)).all(1)]
    samples, owner, weights = bake.surface(onto, onto_tris)
    normals = surface_normals(onto, onto_tris, welded(onto))[onto_tris[owner]]
    target = samples, (weights[:, :, None] * normals).sum(1)
    now, alone = start, np.arange(len(start))
    edges = _edges(start, mesh, surface_normals(start, mesh, alone))
    for stiff in np.repeat(STIFFNESS, ROUNDS):
        goal, found = _matches(now, surface_normals(now, mesh, alone), target)
        held = pull * found
        solve = splu((identity(len(start)).multiply((held + REST)[:, None]) + edges * (stiff / 6)).tocsc())
        now = start + solve.solve(held[:, None] * (goal - start))
    return now[welds]


def wrapped(points: np.ndarray, tris: np.ndarray, eyes: np.ndarray, fnv: FnvHead) -> tuple:
    """(the FO4 face `points` on FNV's average head, the same on the NPC's), both in FO4's frame."""
    s, r, t = bake.align(points, fnv.mean, bake.mean_surface(fnv.mean, fnv.triangles))
    mean, own = (((p - t) @ r) / s for p in (fnv.mean, fnv.npc))
    face, corners = share(points, eyes), fnv.triangles.astype(np.int64)
    average = points + face[:, None] * (laid(points, tris, mean, corners, face) - points)
    samples, owner, weights = bake.mean_surface(mean, corners)
    spot = bake.point_tree(samples).query(average)[1]
    moved = (weights[spot][:, :, None] * (own - mean)[corners[owner[spot]]]).sum(1)
    return average, average + face[:, None] * moved


# ---------------------------------------------------------------------------
# The whole head
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Features:
    """What a head's other parts need: the shape names of its `eyes` and `mouth` (None without one), what closing
    both eyes adds to its face's vertices (`blink`, as many as its expressions list), and the shape names of its
    `hairs` (hair and beards, their extras too) and of the `skin` they lie on."""
    eyes: str
    mouth: 'str | None'
    blink: np.ndarray
    hairs: frozenset = frozenset()
    skin: frozenset = frozenset()

    @classmethod
    def of(cls, src: facegeom.Sources, npc: facegeom.Rec, race: facegeom.Rec, female: bool) -> 'Features':
        """The NPC's, from its head parts."""
        kinds = {facegeom.part_type(p): p for p in facegeom.head_parts(src, npc, race, female)}
        names = [facegeom.zstr(kinds[k].first(b'EDID')) if k in kinds else None
                 for k in (facegeom.EYES_PART, facegeom.TEETH_PART)]
        morphs = src.tri_morphs(chargen.part_tri(kinds[facegeom.FACE_PART], chargen.EXPRESSIONS))
        return cls(*names, sum(morphs[lid] for lid in BLINK), facegeom.part_names(src, npc, race, female, HAIRS),
                   facegeom.part_names(src, npc, race, female, SKIN))


def carried(points: np.ndarray, head: tuple, moves: np.ndarray) -> np.ndarray:
    """How far `points` go with the face `head` = (points, triangles) moved by `moves`: with the surface nearest."""
    samples, owner, weights = bake.mean_surface(*head)
    away, near = bake.point_tree(samples).query(points, k=NEAR)
    pull = 1.0 / np.maximum(away, 1e-3)
    each = (weights[near][..., None] * moves[head[1][owner[near]]]).sum(2)
    return (each * pull[:, :, None]).sum(1) / pull.sum(1)[:, None]


def shut(points: np.ndarray, moves: np.ndarray, blink: np.ndarray) -> np.ndarray:
    """Face `moves` with the lids still meeting when `blink` (the expression's deltas) is added: a point of the upper
    lid and the one it meets may come nearer each other than before, not part."""
    far = np.linalg.norm(blink, axis=1)
    upper = np.nonzero(far > 0.2 * far.max())[0]
    others = np.nonzero(far <= 0.2 * far.max())[0]
    away, met = cKDTree(points[others]).query((points + blink)[upper])
    upper, lower = upper[away < MEET], others[met[away < MEET]]
    apart, down = moves[upper] - moves[lower], blink[upper] / far[upper][:, None]
    apart = apart - np.maximum((apart * down).sum(1, keepdims=True), 0.0) * down
    out = moves.copy()
    for at, way in ((upper, -0.5), (lower, 0.5)):
        near = np.maximum(1 - np.linalg.norm(points[:, None] - points[at][None], axis=2) / GIVE, 0.0)
        out += near.max(1)[:, None] * (near @ (way * apart)) / np.maximum(near.sum(1), 1e-9)[:, None]
    return out


def ball(points: np.ndarray) -> tuple:
    """(center, radius) of the sphere nearest `points`."""
    fit = np.linalg.lstsq(np.column_stack([2 * points, np.ones(len(points))]), (points ** 2).sum(1), rcond=None)[0]
    return fit[:3], float(np.sqrt(fit[3] + fit[:3] @ fit[:3]))


def over_eyes(head: tuple, moves: np.ndarray, eyes: np.ndarray) -> tuple:
    """(face `moves` with the lids as far off the eyeballs as before, the moves of the eyeballs' points `eyes`): each
    ball goes as one with the face about it, and the lids slide over it, so a blink still covers it."""
    out, balls, left = moves.copy(), carried(eyes, head, moves), eyes[:, 0] > 0
    for side in (left, ~left):
        center, radius = ball(eyes[side])
        balls[side] = balls[side].mean(0)
        away = np.linalg.norm(head[0] - center, axis=1, keepdims=True)
        lid = np.clip((LID[1] - (away - radius)) / (LID[1] - LID[0]), 0.0, 1.0)
        line = head[0] + moves - center - balls[side][0]
        out += lid * line * (away / np.maximum(np.linalg.norm(line, axis=1, keepdims=True), 1e-9) - 1)
    return out, balls


def _reshaped(rest: bytes, moves: np.ndarray, features: Features) -> bytes:
    """FaceGeom NIF `rest` with its face moved by `moves` and every other part with it, less near the body seam."""
    nif = nif_file.read(rest)
    parts, face = bake.head_shapes(nif)
    raw = nif.blocks[face][1]
    head, seam = (bake.positions(raw), bake.triangles(raw).astype(np.int64)), bake.seam_tree(rest)
    eyes = next(i for i in parts if bake.shape_name(nif, i) == features.eyes)
    blink = np.zeros_like(moves)
    blink[:len(features.blink)] = features.blink[:len(blink)]
    moves, balls = over_eyes(head, shut(head[0], moves, blink), bake.positions(nif.blocks[eyes][1]))
    for i in parts:
        kind, raw = nif.blocks[i]
        points = bake.positions(raw)
        shift = {face: moves, eyes: balls}[i] if i in (face, eyes) else carried(points, head, moves)
        shift = shift - (0, DEEPER, 0) if bake.shape_name(nif, i) == features.mouth else shift
        shift = shift * np.clip(seam.query(points)[0] / bake.NECK_BLEND, 0.0, 1.0)[:, None]
        nif.blocks[i] = kind, bake.with_positions(raw, points + shift)
    return nif_file.write(nif)


def covered(rest: bytes, shaped: bytes, hairs: frozenset, skin: frozenset) -> bytes:
    """FaceGeom NIF `shaped` with its `hairs` (shape names) over its `skin` wherever they are on the head `rest`, all
    lifted as one, so parts that meet stay together. See: docs/fork/fo4_facegen_plan.md#hair-over-skin
    """
    was, nif = nif_file.read(rest), nif_file.read(shaped)
    named = {i: bake.shape_name(nif, i) for i in bake.part_shapes(nif)}
    worn, under = ([i for i, name in named.items() if name in names] for names in (hairs, skin))
    if not worn or not under:
        return shaped
    skins = tuple(Skin.of((points, tris, bake.surface(points, tris))) for points, tris in (whole(n, under) for n in (was, nif)))
    (there, tris), now = whole(was, worn), whole(nif, worn)[0]
    points, at = over_skin((there, bake.surface(there, tris), tris), now, skins, 1.0), 0
    for i in worn:
        kind, raw = nif.blocks[i]
        count = len(bake.positions(raw))
        nif.blocks[i], at = (kind, bake.with_positions(raw, points[at:at + count])), at + count
    return nif_file.write(nif)


def slid(src: facegeom.Sources, plugin: str, form_id: int) -> bytes:
    """The FaceGeom NIF of NPC `form_id` (local id) of `plugin`, its hair and beard as far over the skin as before its
    sliders moved both. See: docs/fork/fo4_facegen_plan.md#hair-over-skin
    """
    npc, race, female, _ = facegeom.npc_face(src, plugin, form_id)
    hairs, skin = (facegeom.part_names(src, npc, race, female, kinds) for kinds in (HAIRS, SKIN))
    rest, shaped = (facegeom.build(src, plugin, form_id, moved) for moved in (False, True))
    return covered(rest, shaped, hairs, skin)


def heads(rest: bytes, fnv: FnvHead, features: Features) -> tuple:
    """(FaceGeom NIF `rest`, a head no slider moved, on FNV's average head; the same on the NPC's FNV head, lit by
    its shape). A texture drawn on the first fits the second."""
    nif = nif_file.read(rest)
    points, _, tris = bake.face_shape(rest)
    average, own = wrapped(points, tris.astype(np.int64), bake.eye_centre(nif, features.eyes), fnv)
    first, second = (_reshaped(rest, to - points, features) for to in (average, own))
    return first, relit(covered(rest, second, features.hairs, features.skin), rest)
