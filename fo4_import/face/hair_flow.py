"""The flow map of an FNV hair: which way each painted strand runs, for FO4's hair highlight to follow.

FNV has no flow maps, but its textures have the strands painted in, so their
line is read from the texture (strands). Which end of it is the root, and the
line where no strand shows, come from the meshes wearing it: strands run to a
root point on top of the head, the one of GOALS the painted ones point at best
(a whorl's crown, or the forehead of hair combed back). Curly hair and cropped
hair, whose strands keep no direction, have no flow map, as vanilla's have none.

See: docs/fork/fo4_hair_shading.md#flow
"""

import numpy as np
from scipy.ndimage import gaussian_filter, label, sobel, zoom

#: How far about a texel its strand's line is read, and the meshes' way to the root evened out, per texel of width.
FINE, WIDE = 4 / 512, 12 / 512
#: How far about a texel its neighbors turn its root end to theirs, in turn, per texel of width.
TURNED = (*(24 / 512,) * 4, *(12 / 512,) * 4, *(6 / 512,) * 6)
#: How much the meshes' way to the root counts beside a strand as plain as can be.
GUIDED = 0.12
#: The root points tried: how far forward in a hair's bounds, all at its top.
GOALS = np.linspace(0.1, 0.95, 18)
#: How alike strands within BROAD (per texel of width) run, 0 to 1, in a hair with a flow map; in a strip of one way.
STEADY, BROAD, STRIP = 0.55, 24 / 512, 0.8
#: The alpha of a seen texel.
SEEN = 90
#: How far a strand painted lighter than those about it leans out of the surface (spread, most), and how wide about is.
TILT, MOST, ABOUT = 0.1, 0.3, 6 / 512
#: Barycentric points across a triangle, its way to the root painted at each.
GRID = np.array([(i + 1 / 3, j + 1 / 3, 23 - i - j - 2 / 3) for i in range(23) for j in range(23 - i)]) / 23


def strands(texture: np.ndarray) -> np.ndarray:
    """Per texel of RGBA hair `texture`, the line of its strands: (cos, sin) of twice its angle from U to V, as long
    (0 to 1) as it is plain."""
    grey = texture[..., :3].astype(float).mean(-1) * (texture[..., 3] / 255)
    across, down = sobel(grey, 1), sobel(grey, 0)
    xx, yy, xy = (_even(v, FINE) for v in (across * across, down * down, across * down))
    return np.dstack([yy - xx, -2 * xy]) / np.maximum(xx + yy, 1e-6)[..., None]


def flow(texture: np.ndarray, geometries: list, finer: np.ndarray = None) -> 'np.ndarray | None':
    """The flow map (RGBA uint8, opaque) of RGBA hair `texture` worn by `geometries` (hair_mesh.one_shape's), the size
    of `finer`, it drawn larger (hair_strands), when given; None for one whose strands keep no direction."""
    line, shape = strands(texture), texture.shape[:2]
    seen = texture[..., 3] >= SEEN
    worn = [_worn(geometry, shape) for geometry in geometries]
    shown = np.unique(np.concatenate([place.ravel() for place, _ in worn]))
    shown = shown[seen.ravel()[shown]]
    if not len(shown) or np.median(_steady(line, seen).ravel()[shown]) < STEADY:
        return None
    way = _roots(worn, line * seen[..., None])
    line = line + GUIDED * _doubled(way)
    angle = np.arctan2(line[..., 1], line[..., 0]) / 2
    run = np.dstack([np.cos(angle), np.sin(angle)])
    toward, weight = way, (texture[..., 3:] / 255 + 1e-3) * np.linalg.norm(line, axis=-1, keepdims=True)
    for size in TURNED:
        run = np.where((run * toward).sum(-1, keepdims=True) < 0, -run, run)
        toward = np.dstack([_even((run * weight)[..., k], size) for k in (0, 1)])
    run = np.where((run * toward).sum(-1, keepdims=True) < 0, -run, run)
    run = _one_way(run, way, seen)
    drawn = texture if finer is None else finer
    run = np.dstack([_enlarged(run, len(drawn) // len(run)), _tilt(drawn, drawn[..., 3] >= SEEN)])
    run /= np.linalg.norm(run, axis=-1, keepdims=True)
    return np.dstack([np.rint((run + 1) * 127.5), np.full(run.shape[:2], 255)]).astype(np.uint8)


def _enlarged(run: np.ndarray, by: int) -> np.ndarray:
    """Unit ways `run` `by` times larger: their lines evened out between texels, each texel's own root end."""
    if by == 1:
        return run
    line = [zoom(v, by, order=1, mode='grid-wrap', grid_mode=True) for v in np.moveaxis(_doubled(run), -1, 0)]
    angle = np.arctan2(line[1], line[0]) / 2
    large, own = np.dstack([np.cos(angle), np.sin(angle)]), run.repeat(by, 0).repeat(by, 1)
    return np.where((large * own).sum(-1, keepdims=True) < 0, -large, large)


def _worn(geometry: tuple, shape: tuple) -> tuple:
    """(the texels of a texture of `shape` at GRID's points of each triangle of hair `geometry`, [triangle, point];
    each triangle's way there to the root point at each of GOALS, [goal, triangle, (U, V)])."""
    points, uvs, _, tris = geometry
    low, high, size = points.min(0), points.max(0), np.array(shape[::-1])
    edges, turns = points[tris[:, 1:]] - points[tris[:, :1]], uvs[tris[:, 1:]] - uvs[tris[:, :1]]
    gram = np.einsum('tij,tkj->tik', edges, edges)
    solid = np.linalg.det(gram) > 1e-9
    goals = np.column_stack([np.full(len(GOALS), (low[0] + high[0]) / 2), low[1] + GOALS * (high[1] - low[1]),
                             np.full(len(GOALS), high[2])])
    ways = np.einsum('tij,gtj->gti', edges[solid], goals[:, None] - points[tris[solid]].mean(1))
    ways = np.einsum('tij,gti->gtj', turns[solid], np.einsum('tij,gtj->gti', np.linalg.inv(gram[solid]), ways)) * size
    at = np.floor(np.einsum('sk,tkd->tsd', GRID, uvs[tris[solid]]) % 1 * size).astype(int) % size
    return at[..., 1] * shape[1] + at[..., 0], _unit(ways)


def _roots(worn: list, line: np.ndarray) -> np.ndarray:
    """Per texel of a hair texture of strands `line`, the unit way (U, V) to the root on the meshes of `worn` (_worn's),
    each mesh's root point the one its strands run to best; evened out, up the texture where no mesh is."""
    shape, lines, painted = line.shape[:2], line.reshape(-1, 2), np.zeros((line.shape[0] * line.shape[1], 2))
    for place, ways in worn:
        way = ways[np.einsum('tk,gtk->g', lines[place].sum(1), _doubled(ways)).argmax()]
        for k in (0, 1):
            painted[:, k] += np.bincount(place.ravel(), np.repeat(way[:, k], len(GRID)), len(painted))
    painted = painted.reshape(*shape, 2)
    near, far = (np.dstack([_even(painted[..., k], size) for k in (0, 1)]) for size in (WIDE, 8 * WIDE))
    way = _unit(near + 1e-3 * far)
    return np.where(np.abs(way).max(-1, keepdims=True) > 0, way, (0.0, -1.0))


def _steady(line: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """Per texel, how alike the lines of the `seen` texels within BROAD run, 0 to 1."""
    one, share = _unit(line) * seen[..., None], np.maximum(_even(seen.astype(float), BROAD), 1e-3)
    return np.hypot(*(_even(one[..., k], BROAD) for k in (0, 1))) / share


def _one_way(run: np.ndarray, way: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """`run` with the root at one end of each strip: a patch of `seen` texels whose strands nearly all run alike goes
    the `way` most of it does."""
    of, count = label(seen)
    weights, lines = np.maximum(np.bincount(of.ravel(), minlength=count + 1), 1), _doubled(run)
    mean = np.column_stack([np.bincount(of.ravel(), lines[..., k].ravel(), count + 1) for k in (0, 1)]) / weights[:, None]
    angle = np.arctan2(mean[:, 1], mean[:, 0]) / 2
    axis = np.column_stack([np.cos(angle), np.sin(angle)])
    votes = np.bincount(of.ravel(), (axis[of] * way).sum(-1).ravel(), count + 1)
    axis *= np.where(votes < 0, -1, 1)[:, None]
    strip = np.hypot(*mean.T) > STRIP
    strip[0] = False
    return np.where((strip[of] & ((axis[of] * run).sum(-1) < 0))[..., None], -run, run)


def _tilt(texture: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """Per texel of RGBA hair `texture`, how far its strand leans out of the surface, which breaks the highlight up strand
    by strand: lighter than those about it out, darker in; measured over the `seen` texels."""
    grey = texture[..., :3].astype(float).mean(-1)
    share = np.maximum(_even(seen.astype(float), ABOUT), 1e-3)
    apart = np.where(seen, grey - _even(grey * seen, ABOUT) / share, 0)
    return np.clip(apart * TILT / max(float(apart[seen].std()), 1e-6), -MOST, MOST)


def _even(values: np.ndarray, size: float) -> np.ndarray:
    """`values` of a wrapping texture evened out over `size` of its width."""
    return gaussian_filter(values, size * values.shape[1], mode='wrap')


def _doubled(ways: np.ndarray) -> np.ndarray:
    """Unit `ways` (U, V) as lines: (cos, sin) of twice their angle."""
    u, v = ways[..., 0], ways[..., 1]
    return np.stack([u * u - v * v, 2 * u * v], -1)


def _unit(ways: np.ndarray) -> np.ndarray:
    """`ways` at length 1, those of none left."""
    length = np.linalg.norm(ways, axis=-1, keepdims=True)
    return np.divide(ways, length, out=np.zeros_like(ways), where=length > 1e-12)
