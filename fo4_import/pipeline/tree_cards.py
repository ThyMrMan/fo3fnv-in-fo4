"""Distant trees of the LOD bake: every placed tree's distant mesh replaced by three crossed cards drawn from its built
FO4 model, one picture per plane, thinned where the cards together would hide more than the tree, each cut to its outline.

A row whose model lies in a `trees` folder is a tree. One generated from a
SpeedTree (root BSLeafAnimNode) under TREE_MIN_HEIGHT is a shrub, kept only
at the preset's shrub levels.

See: docs/fork/fo4_terrain_lod_plan.md#tree-cards
"""

import hashlib
import io
from types import SimpleNamespace

import numpy as np
from PIL import Image

from asset_convert import paths as data_paths
from fo4_import.base.ba2 import Archives
from fo4_import.base.dds_encode import BC3, encode
from fo4_import.base.whole_files import replace_with
from fo4_import.nif import file as F
from fo4_import.nif.blocks import NONE
from fo4_import.nif.convert_static import IDENTITY, NODE_FLAGS, PREFIX, Converted, emit, lit_material
from fo4_import.nif.leaf_cards import grown, outline
from fo4_import.pipeline.export_index import DRAWN
from fo4_import.pipeline.lod_atlas import SOLID, fnv_texture, keep_share
from fo4_import.pipeline.mesh_cache import mesh_files
from fo4_import.pipeline.object_lod import LOD_COLUMNS, master_file
from fo4_import.pipeline.work_cache import cached

#: Folder the cards' meshes and materials are kept in, laid out as a Data folder (object_lod.stage_masters reads it).
CARDS = data_paths.FO4_CACHE / 'object_lod' / 'cards'
#: The work-cache site of drawn cards, and the row column naming a reference's full model.
SITE, MODEL_COLUMN = 'tree_cards', 12
#: Per LOD preset (terrain_land.PRESETS): the levels shrubs are drawn at, a tree's largest sheet (height, width).
PRESET_CARDS = {'vanilla': ((), (128, 256)), 'high': ((4,), (128, 256)), 'ultra': ((4, 8), (256, 512))}
#: The largest picture sheet of a shrub.
SHRUB_SHEET = (64, 128)
#: Height under which a SpeedTree plant is a shrub.
TREE_MIN_HEIGHT = 250.0
#: Samples a side drawn per texel, and clear texels around a picture.
SAMPLES, MARGIN = 4, 2
#: How far under its origin a tree is still drawn, as a share of its height (roots reach further).
ROOTS = 0.1
#: A card's NiAlphaProperty: alpha test, as the source games' tree cards; its threshold is LODGen's.
CARD_ALPHA = SimpleNamespace(flags=0x12EC, threshold=SOLID)
#: NiAlphaProperty flag bit of the alpha test.
ALPHA_TEST = 0x200
#: The turn about Z (degrees) of each card of a tree; at 0 a card runs along X, seen toward +Y.
PLANES = (0, 60, 120)
#: The most a tree's crossed cards cover, as a share of what the tree does, over looks from every VIEW_STEP degrees.
MOST_COVER, VIEW_STEP = 1.05, 15
#: The least of a picture's solid texels thinned() keeps, and the halvings it takes to find how many.
LEAST_KEPT, HALVINGS = 0.5, 7
#: The cosine of a card's turn from the look under which it is seen edge on and covers nothing.
EDGE_ON = 0.02


def is_tree(model: str) -> bool:
    """Whether row model `model` lies in a `trees` folder."""
    return 'trees' in model.split('\\')[:-1]


def _diffuse(blocks: list, shader, cutoff: int) -> str:
    """The lowercase diffuse path shader block `shader` draws solid: a lit one's, an unlit one's cut out by the alpha
    test (`cutoff`; some leaves), '' for neither."""
    if isinstance(shader, bytes):
        return ''
    if shader.get('texture_set', -1) >= 0:
        return blocks[shader['texture_set']][1]['textures'][0].lower()
    return shader.get('source_texture', '').lower() if cutoff else ''


def solid_shapes(nif) -> list:
    """[(points, UVs, triangles, diffuse path, alpha cutoff)] of FO4 `nif`'s solid shapes (_diffuse); cutoff 0:
    opaque."""
    blocks, out = nif.blocks, []
    for kind, block in blocks:
        if kind != 'BSTriShape' or not block['triangles'] or block['shader'] < 0:
            continue
        alpha = blocks[block['alpha_property']][1] if block['alpha_property'] >= 0 else None
        cutoff = max(1, alpha['threshold']) if alpha and alpha['alpha_flags'] & ALPHA_TEST else 0
        diffuse = _diffuse(blocks, blocks[block['shader']][1], cutoff)
        if not diffuse:
            continue
        out.append((np.array([v['position'] for v in block['vertices']], float),
                    np.array([v['uv'] for v in block['vertices']], float), np.array(block['triangles'], int),
                    diffuse, cutoff))
    return out


def _axes(turn: float) -> np.ndarray:
    """The unit vectors across a card at `turn` and through it (its normal)."""
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
    return np.array([[c, s, 0.0], [-s, c, 0.0]])


def _draw_triangle(corners: np.ndarray, uvs: np.ndarray, look: tuple, sheet: np.ndarray, depth: np.ndarray) -> None:
    """Draw one triangle, `corners` (x, y, depth) in samples, into `sheet` and `depth` where it is nearest and solid;
    `look`: its texture and alpha cutoff."""
    (texture, cutoff), (high, wide) = look, depth.shape
    x0, y0 = np.maximum(np.floor(corners[:, :2].min(axis=0)).astype(int), 0)
    x1, y1 = np.minimum(np.ceil(corners[:, :2].max(axis=0)).astype(int), (wide, high))
    (ax, ay), (bx, by), (cx, cy) = corners[:, :2]
    area = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if x0 >= x1 or y0 >= y1 or abs(area) < 1e-9:
        return
    gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    first = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / area
    second = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / area
    weights = np.stack([first, second, 1.0 - first - second], 2)
    near = weights @ corners[:, 2]
    shown = (weights >= 0).all(axis=2) & (near < depth[y0:y1, x0:x1])
    if not shown.any():
        return
    uv = weights[shown] @ uvs
    rows = (np.mod(uv[:, 1], 1.0) * texture.shape[0]).astype(int) % texture.shape[0]
    columns = (np.mod(uv[:, 0], 1.0) * texture.shape[1]).astype(int) % texture.shape[1]
    texels = texture[rows, columns]
    solid = texels[:, 3] >= cutoff
    ys, xs = (axis[solid] for axis in np.nonzero(shown))
    sheet[ys + y0, xs + x0, :3], sheet[ys + y0, xs + x0, 3] = texels[solid, :3], 255
    depth[ys + y0, xs + x0] = near[shown][solid]


def filled(sheet: np.ndarray) -> np.ndarray:
    """RGBA `sheet` with the color of its clear texels taken from the nearest drawn ones, coarser step by step."""
    color, weight = sheet[..., :3].astype(float), (sheet[..., 3:] > 0).astype(float)
    if weight.all() or not weight.any():
        return sheet
    if min(sheet.shape[:2]) < 2:
        color = np.where(weight > 0, color, (color * weight).sum(axis=(0, 1)) / weight.sum())
        return np.dstack([np.round(color).astype(np.uint8), sheet[..., 3]])
    high, wide = (n // 2 * 2 for n in sheet.shape[:2])
    halves = lambda a: a[:high, :wide].reshape(high // 2, 2, wide // 2, 2, -1).sum(axis=(1, 3))
    total = halves(weight)
    small = np.dstack([halves(color * weight) / np.maximum(total, 1), np.where(total > 0, 255, 0)])
    under = filled(np.round(small).astype(np.uint8))[..., :3]
    rows, columns = (np.minimum(np.arange(n) // 2, m - 1) for n, m in zip(sheet.shape[:2], under.shape[:2]))
    return np.dstack([np.where(weight > 0, color, under[rows][:, columns]).astype(np.uint8), sheet[..., 3]])


def picture(shapes: list, images: dict, turn: float, box: tuple, size: tuple) -> np.ndarray:
    """`shapes` with their diffuse `images` seen square onto the card at `turn`, as RGBA of `size` (width, height) over
    `box` (left, top, units a texel); its share of SOLID texels is what the shapes cover."""
    (across, away), (left, top, unit) = _axes(turn), box
    sheet = np.zeros((size[1] * SAMPLES, size[0] * SAMPLES, 4), np.uint8)
    depth, scale = np.full(sheet.shape[:2], np.inf), SAMPLES / unit
    for points, uvs, triangles, diffuse, cutoff in shapes:
        seen = np.column_stack([(points @ across - left) * scale, (top - points[:, 2]) * scale, points @ away])
        for triangle in triangles:
            _draw_triangle(seen[triangle], uvs[triangle], (images[diffuse], cutoff), sheet, depth)
    cells = sheet.reshape(size[1], SAMPLES, size[0], SAMPLES, 4).astype(float)
    covered = cells[..., 3].sum(axis=(1, 3)) / 255
    color = (cells[..., :3] * (cells[..., 3:] / 255)).sum(axis=(1, 3)) / np.maximum(covered, 1)[..., None]
    share = covered / SAMPLES ** 2
    alpha = keep_share(np.round(share * 255).astype(np.uint8), float(share.mean()))
    return np.dstack([np.round(color).astype(np.uint8), alpha])


def _spans(shapes: list) -> tuple:
    """(lowest drawn z, highest z, [(lowest, highest) across the card at each of PLANES]) of `shapes`."""
    points = np.concatenate([shape[0] for shape in shapes])
    low, high = float(points[:, 2].min()), float(points[:, 2].max())
    across = [points @ _axes(turn)[0] for turn in PLANES]
    return max(low, -ROOTS * high), high, [(float(a.min()), float(a.max())) for a in across]


def crossed(solids: list, lefts: list, turn: float) -> int:
    """Texels covered by the crossed cards seen along `turn`: `solids`, each card's solid texels, its left edge
    `lefts` texels from the tree's axis."""
    reach = max(max(abs(left), abs(left + solid.shape[1])) for left, solid in zip(lefts, solids))
    across = np.arange(-np.ceil(reach), np.ceil(reach)) + 0.5
    seen = np.zeros((len(solids[0]), len(across)), bool)
    for plane, solid, left in zip(PLANES, solids, lefts):
        facing = np.cos(np.radians(turn - plane))
        if abs(facing) < EDGE_ON:
            continue
        columns = np.floor(across / facing - left).astype(int)
        inside = (columns >= 0) & (columns < solid.shape[1])
        seen[:, inside] |= solid[:, columns[inside]]
    return int(seen.sum())


def thinned(pictures: list, lefts: list) -> list:
    """A tree's `pictures` (`lefts`: crossed) with the faintest texels of each cleared, the same share in all, until the
    crossed cards cover at most MOST_COVER of the tree's mean area in them: the cards fill each other's gaps.
    See: docs/fork/fo4_terrain_lod_plan.md#tree-card-cover
    """
    shares = [float((p[..., 3] >= SOLID).mean()) for p in pictures]
    most = MOST_COVER * np.mean([share * p[..., 3].size for share, p in zip(shares, pictures)])

    def kept(part: float) -> list:
        """The pictures with `part` of their solid texels."""
        return [np.dstack([p[..., :3], keep_share(p[..., 3], share * part)]) for p, share in zip(pictures, shares)]

    def fits(drawn: list) -> bool:
        """Whether the crossed cards of pictures `drawn` cover no more than `most`."""
        solids = [p[..., 3] >= SOLID for p in drawn]
        return np.mean([crossed(solids, lefts, turn) for turn in range(0, 180, VIEW_STEP)]) <= most
    if fits(pictures):
        return pictures
    low, high = LEAST_KEPT, 1.0
    for _ in range(HALVINGS):
        middle = (low + high) / 2
        low, high = (middle, high) if fits(kept(middle)) else (low, middle)
    return kept(low)


def draw(shapes: list, images: dict, limits: tuple) -> 'tuple | None':
    """(sheet DDS bytes, [(corner points, UVs, normal)] per card) of `shapes`: a picture for each of PLANES, side by
    side in a sheet of at most `limits` (height, width) texels; None when one shows nothing."""
    bottom, top, spans = _spans(shapes)
    tall, wide = top - bottom, sum(high - low for low, high in spans)
    unit = max(tall / (limits[0] - 2 * MARGIN - 1), wide / (limits[1] - len(PLANES) * (2 * MARGIN + 4)))
    cell = lambda length: int(np.ceil((length / unit + 2 * MARGIN) / 4)) * 4
    rim, pictures = MARGIN * unit, []
    for turn, (low, high) in zip(PLANES, spans):
        pictures.append(picture(shapes, images, turn, (low - rim, top + rim, unit), (cell(high - low), cell(tall))))
    pictures = thinned(pictures, [low / unit - MARGIN for low, _ in spans])
    sheet, planes, start = np.concatenate(pictures, axis=1), [], 0
    for turn, (low, _), drawn in zip(PLANES, spans, pictures):
        solid = drawn[..., 3] >= SOLID
        if not solid.any():
            return None
        corners, (across, normal) = outline(grown(solid)), _axes(turn)
        points = np.outer(low - rim + corners[:, 0] * unit, across)
        points[:, 2] = top + rim - corners[:, 1] * unit
        planes.append((points, (corners + (start, 0)) / sheet.shape[1::-1], normal))
        start += drawn.shape[1]
    return encode(filled(sheet), BC3), planes


def card(planes: list, texture: str) -> Converted:
    """The FO4 mesh of the crossed cards `planes` (draw) with diffuse `texture` (a source path)."""
    nif = F.NifFile()
    out, points, uvs, normals, triangles = Converted(nif), [], [], [], []
    for corners, uv, normal in planes:
        first = sum(map(len, points))
        triangles += [(first, first + i, first + i + 1) for i in range(1, len(corners) - 1)]
        points, uvs, normals = points + [corners], uvs + [uv], normals + [np.tile(normal, (len(corners), 1))]
    root = {'name': nif.string('TreeCard'), 'extra': [], 'controller': NONE, 'flags': NODE_FLAGS,
            'translation': (0.0, 0.0, 0.0), 'rotation': IDENTITY, 'scale': 1.0, 'collision': NONE, 'children': [1]}
    nif.blocks.append(('NiNode', root))
    emit(nif, 'TreeCard:0', (*map(np.concatenate, (points, uvs, normals)), None, None), np.array(triangles),
         lit_material([texture], {}, CARD_ALPHA, True, False, None), out)
    return out


class TreeCards:
    """The tree cards of one bake: each tree model drawn once, its files kept in CARDS and its picture in DRAWN."""

    def __init__(self, plugins: list, exports: dict, quality: str):
        """For `plugins` in load order, their `exports` and preset `quality`."""
        self.masters = [(d, Archives(d, '*.ba2')) for d in dict.fromkeys(p.parent for p in reversed(plugins))]
        self.exports = tuple(dict.fromkeys(exports[p] for p in reversed(plugins)))
        (self.shrubs, self.sheet), self.made = PRESET_CARDS[quality], {}

    def _drawn(self, model: str) -> tuple:
        """(card path under Data or None, whether a shrub) of row model `model`: None keeps the mesh its rows have."""
        raw = master_file(model, self.masters)
        nif = F.read(raw) if raw else None
        shapes = solid_shapes(nif) if nif else []
        if not shapes:
            return None, False
        shrub = nif.blocks[0][0] == 'BSLeafAnimNode' and _spans(shapes)[1] < TREE_MIN_HEIGHT
        files = {s[3]: fnv_texture(self.exports[-1], s[3], self.exports[:-1]) for s in shapes}
        shapes = [s for s in shapes if files[s[3]] is not None]
        textures = {name: path.read_bytes() for name, path in sorted(files.items()) if path is not None}
        limits = SHRUB_SHEET if shrub else self.sheet
        made = cached(SITE, __name__, (raw, tuple(textures.items()), limits),
                      lambda: draw(shapes, {n: np.asarray(Image.open(io.BytesIO(d)).convert('RGBA'))
                                            for n, d in textures.items()}, limits)) if shapes else None
        return (self._keep(model, *made) if made else None), shrub

    def _keep(self, model: str, dds: bytes, planes: list) -> str:
        """Keep a card's picture, mesh and material (module constants), named by the picture; the mesh's path."""
        name = f'card_{model[:-4].rsplit(chr(92), 1)[-1]}_{hashlib.sha1(dds).hexdigest()[:8]}'
        texture = f'textures\\trees\\billboards\\{name}.dds'
        files = mesh_files(card(planes, texture))
        rel = f'meshes\\{PREFIX}\\trees\\cards\\{name}.nif'
        for root, path, data in ((DRAWN, texture, dds), (CARDS, rel, files.nif),
                                 *((CARDS, path, data) for path, data in files.materials)):
            target = root / path.replace('\\', '/')
            if not target.is_file() or target.read_bytes() != data:
                target.parent.mkdir(parents=True, exist_ok=True)
                replace_with(target, data)
        return rel

    def swap(self, rows: list) -> list:
        """LODGen `rows` with every tree's distant meshes named as its card's, at the levels it had; a shrub's only at
        the shrub levels, its row gone when none is left."""
        out = []
        for row in rows:
            columns = row.split('\t')
            model = columns[MODEL_COLUMN]
            if not is_tree(model):
                out.append(row)
                continue
            if model not in self.made:
                self.made[model] = self._drawn(model)
            mesh, shrub = self.made[model]
            for level, at in zip((4, 8, 16, 32), range(LOD_COLUMNS.start, LOD_COLUMNS.stop)):
                columns[at] = '' if shrub and level not in self.shrubs else columns[at] and (mesh or columns[at])
            if any(columns[LOD_COLUMNS]):
                out.append('\t'.join(columns))
        return out
