"""Orthographic billboard renderer for FO3/FNV tree NIFs that ship no `_lod.nif` or `treetypes.lst` card.

Walks every NiTriShape and NiTriStrips with its accumulated node transform, rasterizes the front orthographic
projection (XZ plane) with alpha-tested diffuse sampling and a Z-buffer into a square RGBA image, bleeds edge
colours into transparent pixels so mipmaps and BC3 never halo dark, and encodes BC3 DDS (work-cached).

See: docs/fork/fo4_pipeline.md#tree-lod
"""

import io
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert import paths as data_paths
from asset_convert.nif.pyffi_monkey_patch import apply_patches
from fo4_import.base.dds_encode import BC3, encode
from fo4_import.pipeline.export_index import export_file
from fo4_import.pipeline.work_cache import cached

apply_patches()
from pyffi.formats.nif import NifFormat

#: Output square side (pixels) of a rendered tree billboard (fits well inside lod_atlas TILE_MAX=512).
BILLBOARD_SIZE = 256
#: Minimum tree height in world units to receive a rendered billboard (excludes tiny cacti/scrub/maize).
TREE_MIN_HEIGHT = 250.0
#: Path prefixes (under meshes, lowercase with backslashes) considered trees for automatic billboards.
TREE_PREFIXES = ('trees\\', 'landscape\\trees\\')
#: Alpha cutoff for leaf/frond texels (matches FO4 NiAlphaProperty threshold 128).
ALPHA_CUTOFF = 128
#: Work-cache site for rendered tree billboards, and folder staging generated billboards for lod_atlas.
SITE = 'tree_billboard'
BILLBOARD_ROOT = data_paths.FO4_CACHE / 'object_lod' / 'billboards'


def is_tree_model(rel: str) -> bool:
    """Whether model path `rel` (under meshes, lowercase) lies in a tree folder."""
    return rel.startswith(TREE_PREFIXES)


def _node_matrix(block) -> np.ndarray:
    """4x4 homogeneous transform matrix of NiAVObject `block`."""
    mat = np.eye(4, dtype=np.float64)
    rot, trans, scale = block.rotation, block.translation, float(block.scale)
    mat[:3, :3] = np.array([[rot.m_11, rot.m_12, rot.m_13],
                            [rot.m_21, rot.m_22, rot.m_23],
                            [rot.m_31, rot.m_32, rot.m_33]], dtype=np.float64) * scale
    mat[:3, 3] = (float(trans.x), float(trans.y), float(trans.z))
    return mat


def _diffuse_rel(shape) -> str:
    """Relative `textures\\...` path of `shape`'s diffuse texture, or ''."""
    for prop in shape.get_properties():
        if isinstance(prop, NifFormat.BSShaderPPLightingProperty) and prop.texture_set:
            raw = prop.texture_set.textures[0]
            if raw:
                return raw.decode('latin1', errors='replace').replace('/', '\\').lower()
        if isinstance(prop, NifFormat.BSShaderNoLightingProperty) and prop.file_name:
            return prop.file_name.decode('latin1', errors='replace').replace('/', '\\').lower()
        if isinstance(prop, NifFormat.NiTexturingProperty) and prop.has_base_texture and prop.base_texture.source:
            raw = prop.base_texture.source.file_name
            if raw:
                return raw.decode('latin1', errors='replace').replace('/', '\\').lower()
    return ''


def _shape_triangles(data) -> np.ndarray:
    """(M, 3) int triangle indices of NiTriShapeData or NiTriStripsData `data`."""
    if isinstance(data, NifFormat.NiTriStripsData):
        tris = list(data.get_triangles())
        return np.array(tris, dtype=np.int32).reshape(-1, 3) if tris else np.zeros((0, 3), np.int32)
    return np.array([(t.v_1, t.v_2, t.v_3) for t in data.triangles], dtype=np.int32).reshape(-1, 3)


def _collect_shapes(block, parent_mat: np.ndarray, out: list) -> None:
    """Walk NIF scene graph from `block`, appending (world verts, uvs, tris, diffuse_rel) for each geometry."""
    mat = parent_mat @ _node_matrix(block)
    if isinstance(block, (NifFormat.NiTriShape, NifFormat.NiTriStrips)) and block.data and block.data.num_vertices:
        data = block.data
        verts = np.array([(v.x, v.y, v.z) for v in data.vertices], dtype=np.float64)
        world = verts @ mat[:3, :3].T + mat[:3, 3]
        uvs = (np.array([(t.u, t.v) for t in data.uv_sets[0]], dtype=np.float32)
               if data.num_uv_sets else np.zeros((len(verts), 2), np.float32))
        tris = _shape_triangles(data)
        if len(tris):
            out.append((world, uvs, tris, _diffuse_rel(block)))
    if isinstance(block, NifFormat.NiNode):
        for child in block.children:
            if child is not None:
                _collect_shapes(child, mat, out)


def _load_nif_shapes(nif_bytes: bytes) -> list:
    """Parse `nif_bytes` and return [(world verts, uvs, tris, diffuse_rel)] for all visible geometry."""
    data = NifFormat.Data()
    data.read(io.BytesIO(nif_bytes))
    out = []
    for root in data.roots:
        if root is not None:
            _collect_shapes(root, np.eye(4, dtype=np.float64), out)
    return out


def _resolve_texture(export_dir: Path, rel: str) -> 'Path | None':
    """Resolved file path of NIF texture `rel` under `export_dir`, or None."""
    if not rel:
        return None
    clean = rel.lstrip('\\')
    if not clean.startswith('textures\\'):
        clean = 'textures\\' + clean
    path = export_file(export_dir, clean.replace('\\', '/'))
    return path if path.is_file() else None


def _rasterize_tri(tri: tuple, proj: tuple, uvs: np.ndarray, tex: np.ndarray, box: tuple,
                   rgba: np.ndarray, zbuf: np.ndarray) -> None:
    """Rasterize one projected triangle `(a, b, c)` into `rgba` / `zbuf` over pixel box `(lx0, lx1, ly0, ly1)`."""
    a, b, c = tri
    sx, sy, depth = proj
    lx0, lx1, ly0, ly1 = box
    denom = (sy[b] - sy[c]) * (sx[a] - sx[c]) + (sx[c] - sx[b]) * (sy[a] - sy[c])
    if abs(denom) < 1e-6:
        return
    gx, gy = np.meshgrid(np.arange(lx0, lx1 + 1, dtype=np.float32), np.arange(ly0, ly1 + 1, dtype=np.float32))
    w0 = ((sy[b] - sy[c]) * (gx - sx[c]) + (sx[c] - sx[b]) * (gy - sy[c])) / denom
    w1 = ((sy[c] - sy[a]) * (gx - sx[c]) + (sx[a] - sx[c]) * (gy - sy[c])) / denom
    w2 = 1.0 - w0 - w1
    yy, xx = np.nonzero((w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4))
    if not len(yy):
        return
    py, px = yy + ly0, xx + lx0
    d = w0[yy, xx] * depth[a] + w1[yy, xx] * depth[b] + w2[yy, xx] * depth[c]
    near = d < zbuf[py, px]
    if not near.any():
        return
    py, px, d = py[near], px[near], d[near]
    bw0, bw1, bw2 = w0[yy[near], xx[near]], w1[yy[near], xx[near]], w2[yy[near], xx[near]]
    th, tw = tex.shape[:2]
    u = np.mod(bw0 * uvs[a, 0] + bw1 * uvs[b, 0] + bw2 * uvs[c, 0], 1.0)
    v = np.mod(bw0 * uvs[a, 1] + bw1 * uvs[b, 1] + bw2 * uvs[c, 1], 1.0)
    sample = tex[(v * (th - 1)).astype(np.int32), (u * (tw - 1)).astype(np.int32)]
    solid = sample[:, 3] >= ALPHA_CUTOFF
    if solid.any():
        rgba[py[solid], px[solid]] = sample[solid]
        zbuf[py[solid], px[solid]] = d[solid]


def _rasterize_shape(verts: np.ndarray, uvs: np.ndarray, tris: np.ndarray, tex: np.ndarray,
                     bounds: tuple, rgba: np.ndarray, zbuf: np.ndarray) -> None:
    """Orthographically rasterize one shape onto XZ billboard `rgba` / `zbuf` using `tex` (H, W, 4 uint8)."""
    x0, x_span, z0, z_span = bounds
    size = rgba.shape[0]
    sx = (verts[:, 0] - x0) / x_span * (size - 1)
    sy = (1.0 - (verts[:, 2] - z0) / z_span) * (size - 1)
    proj = (sx, sy, verts[:, 1])
    p0, p1, p2 = tris[:, 0], tris[:, 1], tris[:, 2]
    min_x = np.maximum(0, np.floor(np.minimum(np.minimum(sx[p0], sx[p1]), sx[p2])).astype(np.int32))
    max_x = np.minimum(size - 1, np.ceil(np.maximum(np.maximum(sx[p0], sx[p1]), sx[p2])).astype(np.int32))
    min_y = np.maximum(0, np.floor(np.minimum(np.minimum(sy[p0], sy[p1]), sy[p2])).astype(np.int32))
    max_y = np.minimum(size - 1, np.ceil(np.maximum(np.maximum(sy[p0], sy[p1]), sy[p2])).astype(np.int32))
    for k in range(len(tris)):
        box = (int(min_x[k]), int(max_x[k]), int(min_y[k]), int(max_y[k]))
        if box[0] <= box[1] and box[2] <= box[3]:
            _rasterize_tri((int(p0[k]), int(p1[k]), int(p2[k])), proj, uvs, tex, box, rgba, zbuf)


def _bleed_rgb(rgba: np.ndarray, steps: int = 4) -> np.ndarray:
    """Dilate opaque RGB colours into transparent pixels so BC3/mipmaps never halo dark."""
    out = rgba.copy()
    mask = out[..., 3] >= ALPHA_CUTOFF
    for _ in range(steps):
        if mask.all():
            break
        acc = np.zeros(out.shape[:2] + (3,), np.float32)
        cnt = np.zeros(out.shape[:2], np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            shifted_m = np.roll(mask, (dy, dx), axis=(0, 1))
            shifted_rgb = np.roll(out[..., :3], (dy, dx), axis=(0, 1))
            acc += shifted_rgb * shifted_m[..., None]
            cnt += shifted_m
        fill = (~mask) & (cnt > 0)
        if not fill.any():
            break
        out[fill, :3] = np.round(acc[fill] / cnt[fill, None]).astype(np.uint8)
        mask |= fill
    return out


def _render_bytes(shapes: list, textures: dict, size: int) -> 'tuple | None':
    """Render `shapes` with decoded `textures` into (dds_bytes, (width, height)), or None if too short."""
    all_v = np.concatenate([v for v, *_ in shapes], axis=0)
    z0, z1 = max(0.0, float(all_v[:, 2].min())), float(all_v[:, 2].max())
    height = z1 - z0
    if height < TREE_MIN_HEIGHT:
        return None
    half_x = max(abs(float(all_v[:, 0].min())), abs(float(all_v[:, 0].max())),
                 abs(float(all_v[:, 1].min())), abs(float(all_v[:, 1].max())), height * 0.15)
    width = 2.0 * half_x
    rgba = np.zeros((size, size, 4), np.uint8)
    zbuf = np.full((size, size), np.inf, np.float32)
    bounds = (-half_x, width, z0, height)
    for verts, uvs, tris, rel in shapes:
        tex = textures.get(rel)
        if tex is not None:
            _rasterize_shape(verts, uvs, tris, tex, bounds, rgba, zbuf)
    if (rgba[..., 3] >= ALPHA_CUTOFF).sum() < 16:
        return None
    return encode(_bleed_rgb(rgba), BC3), (width, height)


def render(export_dir: Path, rel: str, size: int = BILLBOARD_SIZE) -> 'tuple | None':
    """Work-cached (billboard_dds_bytes, (card_width, card_height)) for tree NIF `rel`, or None if unreadable,
    shorter than TREE_MIN_HEIGHT, or blank."""
    source = export_file(export_dir, 'meshes', rel)
    if not source.is_file():
        return None
    nif_bytes = source.read_bytes()
    shapes = _load_nif_shapes(nif_bytes)
    if not shapes:
        return None
    tex_files = {r: p for r in {s[3] for s in shapes} if (p := _resolve_texture(export_dir, r)) is not None}
    if not tex_files:
        return None
    tex_bytes = {r: p.read_bytes() for r, p in sorted(tex_files.items())}
    key = (nif_bytes, tuple(tex_bytes.items()), size)

    def _make():
        """Decode textures and render the billboard DDS + card dimensions."""
        decoded = {r: np.asarray(Image.open(io.BytesIO(raw)).convert('RGBA')) for r, raw in tex_bytes.items()}
        return _render_bytes(shapes, decoded, size)

    return cached(SITE, __name__, key, _make)
