"""Pose check for skinned FO4 outfit NIFs: bend FO4's skeleton into set poses and measure how the outfit stretches
and how much of FO4's head and hands (drawn beside an outfit) shows through it.

    py -3.14 -m tools.nif.outfit_pose_check [--sex male|female] [--mod DIR] [--all] [--worst N] [mesh ...]

A mesh is a path in Fallout 4's archives, in --mod DIR's '* - Main.ba2', or a loose .nif. --all checks every worn
outfit under meshes\\fnv\\armor in --mod, one summary line each. Per pose: edge stretch against the rest pose (p99,
max, edges past TORN), and head and hand vertices that lay behind a cloth triangle at rest and stand in front of it.
FO4's helper bones (`_skin`, ribs) only follow their parents here, so compare against FO4's body and vanilla
outfits, not zero.

See: docs/fork/fo4_outfit_rework_plan.md#step-tool
"""

import argparse
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.face.hair import SHAPES
from fo4_import.nif import file as nif_file
from fo4_import.nif.blocks import Reader, read_tri_shape
from fo4_import.nif.headgear import FO4_HEADS, FO4_REARS
from fo4_import.nif.outfit import FO4_HANDS, FO4_SKELETON, bone_data, fo4_frames, shape_bones

#: An edge stretched past this many times its rest length counts as torn.
TORN = 2.0
#: Game units: skin within SHOW_REACH behind a cloth triangle is covered by it; past SHOW_MIN in front, through it.
SHOW_MIN, SHOW_REACH = 0.05, 2.0
#: Cloth triangles (nearest centres) tried per head or hand vertex.
NEAR_TRIS = 8
X_AXIS, Y_AXIS, Z_AXIS = np.eye(3)
#: Pose -> ((FO4 bone, world axis, degrees), ...), applied in order about each bone's current position.
POSES = {'arm up': (('LArm_UpperArm', Y_AXIS, 90.0),),
         'leg forward': (('RLeg_Thigh', X_AXIS, 45.0),),
         'sit': (('LLeg_Thigh', X_AXIS, 90.0), ('RLeg_Thigh', X_AXIS, 90.0), ('LLeg_Calf', X_AXIS, -90.0),
                 ('RLeg_Calf', X_AXIS, -90.0)),
         'head turn': (('Neck', Z_AXIS, 20.0), ('HEAD', Z_AXIS, 20.0)),
         'head down': (('Neck', X_AXIS, -25.0),)}
SEP = chr(92)
#: Folder of the converted outfits --all checks, and name parts that mark a mesh as no worn outfit.
OUTFITS, NOT_WORN = f'meshes{SEP}fnv{SEP}armor{SEP}', ('headgear', '1stperson', '_worn_')


def rotation(axis: np.ndarray, degrees: float) -> np.ndarray:
    """The rotation matrix of `degrees` about unit `axis` (right hand)."""
    a = np.radians(degrees)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k


def node_parents(nif) -> dict:
    """{node name: parent node name} of a NIF's NiNodes."""
    names = {i: nif.strings[b['name']] for i, (_, b) in enumerate(nif.blocks) if isinstance(b, dict) and 'children' in b}
    return {names[c]: names[i] for i in names for c in nif.blocks[i][1]['children'] if c in names}


def posed(frames: dict, parents: dict, pose: tuple) -> dict:
    """`frames` ({name: (world rotation, position)}) with each (bone, axis, degrees) of `pose` turned about the
    bone's current position, its descendants with it."""
    out = dict(frames)
    for bone, axis, degrees in pose:
        q, pivot = rotation(axis, degrees), out[bone][1]
        moved = [n for n in out if n == bone or _under(n, bone, parents)]
        for n in moved:
            rot, pos = out[n]
            out[n] = q @ rot, pivot + q @ (pos - pivot)
    return out


def _under(name: str, bone: str, parents: dict) -> bool:
    """Whether node `name` lies below `bone` (`parents`: {name: parent})."""
    while name in parents:
        name = parents[name]
        if name == bone:
            return True
    return False


def moves(rest: dict, pose: dict) -> dict:
    """{bone: (A, c)} taking a rest world point x to A @ x + c as the bone moves from `rest` to `pose`."""
    out = {}
    for name, (rot, pos) in rest.items():
        prot, ppos = pose[name]
        a = prot @ np.linalg.inv(rot)
        out[name] = a, ppos - a @ pos
    return out


class Skeleton:
    """FO4's skeleton at rest: node frames and parents, and the poses' bone moves."""

    def __init__(self, archives: Archives):
        """Read FO4's skeleton from `archives`."""
        nif = nif_file.read(archives.read(FO4_SKELETON))
        self.frames, self.parents = fo4_frames(nif), node_parents(nif)
        self.moves = {name: moves(self.frames, posed(self.frames, self.parents, pose)) for name, pose in POSES.items()}

    def follow(self, bone: str, parents: dict) -> 'str | None':
        """The skeleton bone `bone` moves with: itself, else its nearest ancestor."""
        while bone not in self.frames and bone in parents:
            bone = parents[bone]
        return bone if bone in self.frames else None


def skinned(raw: bytes, skeleton: Skeleton) -> list:
    """[(name, rest world points, triangles, (N, 4) skeleton bone names, (N, 4) weights)] of a NIF's skinned shapes;
    a bone the skeleton lacks (an outfit's cloth bones) rests where the NIF puts it and moves with its ancestor."""
    nif = nif_file.read(raw)
    own, parents = fo4_frames(nif), node_parents(nif)
    out = []
    for kind, block in nif.blocks:
        shape = read_tri_shape(Reader(block)) if kind in SHAPES and isinstance(block, bytes) else None
        if not shape or shape['skin'] < 0 or not shape['vertices']:
            continue
        nodes, data = shape_bones(nif, shape)
        names = [nif.strings[nif.blocks[i][1]['name']] for i in nodes]
        frames = [skeleton.frames.get(n, own.get(n)) for n in names]
        binds = bone_data(nif.blocks[data][1])
        verts = shape['vertices']
        idx = np.array([list(v['bones']) + [0] * (4 - len(v['bones'])) for v in verts])
        w = np.array([list(v['weights']) + [0.0] * (4 - len(v['weights'])) for v in verts], float)
        local = np.array([v['position'] for v in verts], float)
        world = np.zeros_like(local)
        for k in range(4):
            for b in np.unique(idx[:, k]):
                sel = idx[:, k] == b
                (_, rot, t), (frot, fpos) = binds[b], frames[b]
                world[sel] += w[sel, k:k + 1] * ((local[sel] @ rot.T + t) @ frot.T + fpos)
        world /= np.maximum(w.sum(1, keepdims=True), 1e-9)
        follows = np.array([skeleton.follow(n, parents) or '' for n in names], object)
        out.append((nif.strings[shape['name']], world, np.array(shape['triangles']), follows[idx], w))
    return out


def pose_points(points: np.ndarray, bones: np.ndarray, weights: np.ndarray, bone_moves: dict) -> np.ndarray:
    """`points` moved by linear blend skinning: each the weighted sum of its bones' moves (a bone with none: still)."""
    out = np.zeros_like(points)
    total = np.zeros((len(points), 1))
    for name in np.unique(bones):
        if name not in bone_moves:
            continue
        a, c = bone_moves[name]
        w = np.where(bones == name, weights, 0.0).sum(1, keepdims=True)
        out += w * (points @ a.T + c)
        total += w
    return np.where(total > 1e-9, out / np.maximum(total, 1e-9), points)


def stretch(rest: np.ndarray, pose: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Per unique edge of `tris`: its length in `pose` over its length at `rest`."""
    edges = np.unique(np.sort(np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), 1), axis=0)
    before = np.linalg.norm(rest[edges[:, 0]] - rest[edges[:, 1]], axis=1)
    keep = before > 1e-6
    after = np.linalg.norm(pose[edges[keep, 0]] - pose[edges[keep, 1]], axis=1)
    return after / before[keep]


def depths(skin: np.ndarray, corners: np.ndarray) -> tuple:
    """(signed distance along each triangle's normal, whether the point lies over its face) of `skin` points
    against triangles `corners` (rows of candidates per point, (N, K, 3, 3))."""
    a, b, c = corners[:, :, 0], corners[:, :, 1], corners[:, :, 2]
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=2)
    n = n / np.maximum(area, 1e-12)[..., None]
    d = np.einsum('ijk,ijk->ij', skin[:, None] - a, n)
    q = skin[:, None] - d[..., None] * n
    bary = [np.einsum('ijk,ijk->ij', np.cross(v1 - q, v2 - q), n) / np.maximum(area, 1e-12)
            for v1, v2 in ((b, c), (c, a), (a, b))]
    return d, (bary[0] >= 0) & (bary[1] >= 0) & (bary[2] >= 0)


def covering(skin: np.ndarray, cloth: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Per `skin` point at rest, the `cloth` triangle it lies behind (within SHOW_REACH, over its face), else -1."""
    _, near = cKDTree(cloth[tris].mean(1)).query(skin, k=min(NEAR_TRIS, len(tris)))
    near = near.reshape(len(skin), -1)
    d, over = depths(skin, cloth[tris][near])
    behind = over & (d <= 0.0) & (d > -SHOW_REACH)
    pick = np.where(behind, -d, np.inf).argmin(1)
    rows = np.arange(len(skin))
    return np.where(behind[rows, pick], near[rows, pick], -1)


def pushed_through(skin: np.ndarray, cloth: np.ndarray, tris: np.ndarray, cover: np.ndarray) -> int:
    """How many posed `skin` points now stand SHOW_MIN to SHOW_REACH in front of the cloth triangle they lay
    behind at rest (`cover`, covering()), still over its face."""
    held = cover >= 0
    if not held.any():
        return 0
    d, over = depths(skin[held], cloth[tris[cover[held]]][:, None])
    return int((over[:, 0] & (d[:, 0] > SHOW_MIN) & (d[:, 0] < SHOW_REACH)).sum())


def skin_parts(game: Archives, skeleton: Skeleton, sex: str) -> dict:
    """{'head': shapes, 'hands': shapes}: FO4's head, rear head and hands."""
    return {'head': skinned(game.read(FO4_HEADS[sex]), skeleton) + skinned(game.read(FO4_REARS[sex]), skeleton),
            'hands': skinned(game.read(FO4_HANDS[sex]), skeleton)}


def merged(shapes: list, bone_moves: dict) -> tuple:
    """(points, triangles, edge stretches) of outfit `shapes` posed by `bone_moves` as one mesh."""
    points, tris, ratios, start = [], [], [], 0
    for _, rest, t, bones, w in shapes:
        now = pose_points(rest, bones, w, bone_moves)
        ratios.append(stretch(rest, now, t))
        points.append(now)
        tris.append(t + start)
        start += len(now)
    return np.vstack(points), np.vstack(tris), np.concatenate(ratios)


def check(shapes: list, skin: dict, skeleton: Skeleton) -> tuple:
    """({part: skin points behind the cloth at rest}, [(pose, stretch p99, max, torn edges, head through, hands
    through)]) of outfit `shapes`."""
    rest, tris, _ = merged(shapes, {})
    skin = {part: [(p, b, w) for _, p, _, b, w in parts] for part, parts in skin.items()}
    cover = {part: [covering(p, rest, tris) for p, _, _ in parts] for part, parts in skin.items()}
    rows = []
    for pose, bone_moves in skeleton.moves.items():
        cloth, _, ratios = merged(shapes, bone_moves)
        through = {part: sum(pushed_through(pose_points(p, b, w, bone_moves), cloth, tris, c)
                             for (p, b, w), c in zip(parts, cover[part])) for part, parts in skin.items()}
        rows.append((pose, float(np.percentile(ratios, 99)), float(ratios.max()), int((ratios > TORN).sum()),
                     through['head'], through['hands']))
    return {part: int(sum((c >= 0).sum() for c in cs)) for part, cs in cover.items()}, rows


def read_mesh(name: str, game: Archives, mod: 'Archives | None') -> bytes:
    """A loose .nif's bytes, else the mesh from --mod's archives, else from Fallout 4's."""
    if Path(name).is_file():
        return Path(name).read_bytes()
    if mod is not None and name.lower() in {n.lower() for n in mod.names(name.lower())}:
        return mod.read(name)
    return game.read(name)


def worn_outfits(mod: Archives, sex: str) -> list:
    """The worn outfit meshes of `sex` under OUTFITS in `mod`."""
    folder = f'{SEP}{sex[0]}{SEP}'
    return sorted(n for n in mod.names(OUTFITS) if n.lower().endswith('.nif') and folder in n.lower()
                  and not n.lower().endswith('go.nif') and not any(p in n.lower() for p in NOT_WORN))


def table(name: str, covered: dict, rows: list) -> str:
    """An outfit's check (check()) as a table."""
    lines = [f'{name}  (behind the cloth at rest: head {covered["head"]}, hands {covered["hands"]})',
             f'  {"pose":12} {"stretch p99":>11} {"max":>6} {"torn":>5} {"head through":>12} {"hands through":>13}']
    lines += [f'  {p:12} {p99:11.2f} {mx:6.2f} {torn:5d} {head:12d} {hands:13d}' for p, p99, mx, torn, head, hands in rows]
    return '\n'.join(lines)


def summary(name: str, rows: list) -> tuple:
    """(worst p99 stretch, line) of an outfit: its worst pose's p99, the max, torn edges and skin through."""
    worst = max(rows, key=lambda r: r[1])
    line = (f'{name:66} p99 {worst[1]:5.2f} ({worst[0]}) max {max(r[2] for r in rows):6.2f} '
            f'torn {sum(r[3] for r in rows):5d} head {max(r[4] for r in rows):4d} hands {max(r[5] for r in rows):4d}')
    return worst[1], line


def main(argv: list = None) -> int:
    """Check the meshes named (or --all in --mod) and print a table each, or summary lines with --all."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('meshes', nargs='*')
    ap.add_argument('--sex', choices=('male', 'female'), default='male')
    ap.add_argument('--mod', type=Path, help="an output mod folder whose '* - Main.ba2' holds converted meshes")
    ap.add_argument('--all', action='store_true', help='every worn outfit under meshes\\fnv\\armor in --mod')
    ap.add_argument('--worst', type=int, default=0, help='with --all, only the N worst by p99 stretch')
    args = ap.parse_args(argv)
    game = Archives(FALLOUT4_DIR / 'Data')
    mod = Archives(args.mod, '* - Main.ba2') if args.mod else None
    if args.all and mod is None:
        ap.error('--all needs --mod')
    skeleton = Skeleton(game)
    skin = skin_parts(game, skeleton, args.sex)
    names = args.meshes + (worn_outfits(mod, args.sex) if args.all else [])
    lines = []
    for name in names:
        shapes = skinned(read_mesh(name, game, mod), skeleton)
        if not shapes:
            print(f'{name}: no skinned shapes', flush=True)
            continue
        covered, rows = check(shapes, skin, skeleton)
        if args.all:
            lines.append(summary(name, rows))
            print(lines[-1][1], flush=True)
        else:
            print(table(name, covered, rows), flush=True)
    if args.worst:
        print(f'\n{args.worst} worst:')
        print('\n'.join(line for _, line in sorted(lines, reverse=True)[:args.worst]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
