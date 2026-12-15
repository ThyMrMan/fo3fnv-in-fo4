"""Decimated copies of full-detail meshes, for distant objects.

Every solid shape is moved into one root space and simplified as ONE welded
triangle soup, then split back by the shape each triangle came from. Welding
keeps the mesh watertight: shapes simplified apart pick different vertices
along a shared rim and leave a hole. Collision, controllers, skin, vertex
colors and extra data are dropped.

See: docs/commentary/asset_convert_terrain.md#qem-decimation-tuning
"""

import io
import os
from pathlib import Path
from typing import List, Optional

import numpy as np


from asset_convert.game_paths import win_join
from asset_convert.nif.pyffi_monkey_patch import apply_patches
from asset_convert.texture.parallax import strip_alpha_to_bc1
apply_patches()
from pyffi.formats.nif import NifFormat
from asset_convert.lod.mesh_decimate import (compute_tangents,
                                             is_boundary_fraction,
                                             qem_decimate, vertex_normals,
                                             MAX_DEV_FRAC,
                                             TOPO_BOUNDARY_WEIGHT,
                                             WELD_EPS)


# ---------------------------------------------------------------------------
# Namespaced asset folders
# ---------------------------------------------------------------------------


def find_texture(tex_roots, rel) -> 'Path | None':
    """`rel` under the first of `tex_roots` holding it, else None.

    `tex_roots[0]` is the LOD mod's textures dir, the ONLY one the bake writes.
    """
    for root in tex_roots:
        p = win_join(root, rel)
        if p.exists():
            return p
    return None


_SKYRIM_VER = 0x14020007
_NIF_FLAGS  = 14

#: Share of source verts to keep; paired with the stitch ceiling bounding it.
_DECIMATE_RATIO = 0.080

#: Floor on a model's combined budget: small props must still read as themselves.
_MIN_TOTAL_TARGET = 96

#: The base tier is bounded by the ratio alone; only _far8/_far16 cap verts.
_NO_CAP = 1 << 30


# ---------------------------------------------------------------------------
# NIF in-place modification (per-shape)
# ---------------------------------------------------------------------------

def _strip_node(node) -> None:
    """Remove collision, controller, and extra data from a NIF node."""
    if hasattr(node, 'collision_object'):
        node.collision_object = None
    if hasattr(node, 'controller'):
        node.controller = None
    if hasattr(node, 'num_extra_data_list'):
        node.num_extra_data_list = 0
        if hasattr(node, 'extra_data_list'):
            node.extra_data_list.update_size()


def _write_shape_geometry(shape, d_v: np.ndarray, d_t: np.ndarray,
                          d_uv: Optional[np.ndarray]) -> bool:
    """Write decimated geometry into `shape`, compacting unused vertices.

    Recomputes normals and tangents, strips vertex colors and clears the
    VertexColors SF2 bit.  Shared by the per-shape path and the whole-model
    welded path, which differ only in how the geometry was produced.
    """
    d = getattr(shape, 'data', None)
    if d is None or not isinstance(d, NifFormat.NiTriShapeData):
        return False
    if len(d_t) == 0:
        return False

    used  = np.unique(d_t)
    v_map = np.full(len(d_v), -1, dtype=np.int32)
    v_map[used] = np.arange(len(used), dtype=np.int32)
    f_v  = d_v[used]
    f_t  = v_map[d_t]
    f_uv = d_uv[used] if d_uv is not None else None
    f_n  = vertex_normals(f_v, f_t)

    nv = len(f_v)
    nt = len(f_t)

    # --- Write geometry ---
    d.num_vertices = nv
    d.has_vertices = True
    d.vertices.update_size()
    for i, (x, y, z) in enumerate(f_v):
        d.vertices[i].x = float(x)
        d.vertices[i].y = float(y)
        d.vertices[i].z = float(z)

    d.has_normals = True
    d.normals.update_size()
    for i, (nx, ny, nz) in enumerate(f_n):
        d.normals[i].x = float(nx)
        d.normals[i].y = float(ny)
        d.normals[i].z = float(nz)

    # UVs (_ListWrap has no update_size; resize via list primitives)
    if f_uv is not None:
        try:
            inner_uv = d.uv_sets[0]
            elem_type = inner_uv._elementType
            list.clear(inner_uv)
            list.extend(inner_uv, [elem_type() for _ in range(nv)])
            for i, (u, v) in enumerate(f_uv):
                d.uv_sets[0][i].u = float(u)
                d.uv_sets[0][i].v = float(v)
        except Exception:
            f_uv = None  # fall back: no UVs

    # Vertex colors â€” remove
    d.has_vertex_colors = False
    if hasattr(d, 'vertex_colors'):
        d.vertex_colors.update_size()

    # Tangents + bitangents
    has_tang = bool(getattr(d, 'extra_vectors_flags', 0) & 0x10)
    if has_tang:
        if f_uv is not None:
            try:
                f_tang, f_bita = compute_tangents(f_v, f_t, f_uv, f_n)
                d.tangents.update_size()
                for i, (tx, ty, tz) in enumerate(f_tang):
                    d.tangents[i].x = float(tx)
                    d.tangents[i].y = float(ty)
                    d.tangents[i].z = float(tz)
                d.bitangents.update_size()
                for i, (bx, by, bz) in enumerate(f_bita):
                    d.bitangents[i].x = float(bx)
                    d.bitangents[i].y = float(by)
                    d.bitangents[i].z = float(bz)
            except Exception:
                d.extra_vectors_flags = getattr(d, 'extra_vectors_flags', 0) & ~0x10
                if hasattr(d, 'tangents'):   d.tangents.update_size()
                if hasattr(d, 'bitangents'): d.bitangents.update_size()
        else:
            # No UVs â€” resize to new vert count with zero vectors
            if hasattr(d, 'tangents'):   d.tangents.update_size()
            if hasattr(d, 'bitangents'): d.bitangents.update_size()

    d.num_triangles       = nt
    d.num_triangle_points = nt * 3
    d.has_triangles       = True
    d.triangles.update_size()
    for i, (a, b, c) in enumerate(f_t):
        d.triangles[i].v_1 = int(a)
        d.triangles[i].v_2 = int(b)
        d.triangles[i].v_3 = int(c)

    d.consistency_flags = 0x4000  # CT_STATIC
    d.unknown_int_2     = 0

    # Remove VertexColors bit from SF2 since vertex colors are stripped
    for prop in getattr(shape, 'bs_properties', []):
        if prop is None:
            continue
        sf2 = getattr(prop, 'shader_flags_2', None)
        if sf2 is None:
            continue
        # SkyrimShaderPropertyFlags2 has no integer setter; use the named bit
        try:
            sf2.slsf_2_vertex_colors = 0
        except Exception:
            pass

    return True


def _collect_shapes(node, out: list) -> None:
    """Recursively collect all NiTriShapes in the NIF tree."""
    if node is None:
        return
    for child in getattr(node, 'children', []):
        if child is None:
            continue
        if isinstance(child, NifFormat.NiTriShape):
            out.append(child)
        elif isinstance(child, NifFormat.NiNode):
            _collect_shapes(child, out)


def _shape_world_transform(root, shape):
    """4x4 world transform of `shape` within `root`, or None if not found."""
    def walk(node, m):
        t = np.eye(4, dtype=np.float64)
        r = getattr(node, 'rotation', None)
        if r is not None:
            t[:3, :3] = [[r.m_11, r.m_12, r.m_13],
                         [r.m_21, r.m_22, r.m_23],
                         [r.m_31, r.m_32, r.m_33]]
        s = float(getattr(node, 'scale', 1.0) or 1.0)
        t[:3, :3] *= s
        tr = getattr(node, 'translation', None)
        if tr is not None:
            t[:3, 3] = [tr.x, tr.y, tr.z]
        m2 = m @ t
        if node is shape:
            return m2
        for c in getattr(node, 'children', []) or []:
            if c is None:
                continue
            got = walk(c, m2)
            if got is not None:
                return got
        return None
    return walk(root, np.eye(4, dtype=np.float64))


def _collect_decimatable(nif_data) -> List[tuple]:
    """Solid shapes worth decimating, as (shape, data, verts, tris, uvs, world).

    Skips skinned shapes and anything without real geometry; `world` is the
    shape's root-space transform, or None when no root reaches it.
    """
    all_shapes: list = []
    for root in nif_data.roots:
        _collect_shapes(root, all_shapes)

    valid: List[tuple] = []
    for shape in all_shapes:
        d = getattr(shape, 'data', None)
        if (d is None
                or not isinstance(d, NifFormat.NiTriShapeData)
                or d.num_vertices < 3
                or d.num_triangles < 1
                or getattr(shape, 'skin_instance', None) is not None):
            continue
        v = np.array([(p.x, p.y, p.z) for p in d.vertices], dtype=np.float64)
        t = np.array([(x.v_1, x.v_2, x.v_3) for x in d.triangles],
                     dtype=np.int32)
        if not len(t):
            continue
        uv = None
        try:
            if len(d.uv_sets) > 0 and len(d.uv_sets[0]) == d.num_vertices:
                uv = np.array([(u.u, u.v) for u in d.uv_sets[0]],
                              dtype=np.float32)
        except Exception:
            pass
        world = None
        for root in nif_data.roots:
            world = _shape_world_transform(root, shape)
            if world is not None:
                break
        valid.append((shape, d, v, t, uv, world))
    return valid


def _decimate_nif_inplace(nif_data, ratio: float,
                          cap: int = _NO_CAP,
                          max_dev_frac: float = MAX_DEV_FRAC,
                          floor: int = 0) -> bool:
    """Decimate all geometry in the NIF in-place as ONE welded topology.

    Shapes are welded into one soup, decimated together, then split back out by
    material tag.  The budget counts WELDED nodes, scales with the open-rim
    fraction, and is clamped to `floor` (0 uses `_MIN_TOTAL_TARGET`) and `cap`.

    Returns True if at least one shape survived.
    See: docs/commentary/asset_convert_terrain.md#qem-topology-budget
    """
    valid = _collect_decimatable(nif_data)
    if not valid:
        return False

    # ---- build one welded soup in root space ------------------------------
    # A shape with no UVs would otherwise force the whole model to lose UVs,
    # so give it zeros and let its own chart stay degenerate; every real LOD
    # mesh here is textured.
    any_uv = any(x[4] is not None for x in valid)
    V: list = []
    T: list = []
    U: list = []
    M: list = []
    base = 0
    for mi, (shape, d, v, t, uv, world) in enumerate(valid):
        if world is not None:
            vw = (world[:3, :3] @ v.T).T + world[:3, 3]
        else:
            vw = v
        V.append(vw)
        T.append(t + base)
        M.append(np.full(len(t), mi, dtype=np.int32))
        if any_uv:
            U.append(uv if uv is not None
                     else np.zeros((len(v), 2), dtype=np.float32))
        base += len(v)

    verts = np.concatenate(V).astype(np.float32)
    tris  = np.concatenate(T).astype(np.int32)
    mats  = np.concatenate(M).astype(np.int32)
    uvs   = np.concatenate(U).astype(np.float32) if any_uv else None

    weld_nodes = len(np.unique(np.round(verts / WELD_EPS).astype(np.int64),
                               axis=0))
    b_frac = float(is_boundary_fraction(verts, tris))
    topo_scale = 1.0 + TOPO_BOUNDARY_WEIGHT * b_frac
    total_target = min(max(floor or _MIN_TOTAL_TARGET,
                           int(weld_nodes * ratio * topo_scale)), cap)

    d_v, d_t, d_uv, d_m = qem_decimate(verts, tris, uvs, total_target,
                                        max_dev_frac, tri_mat=mats)
    if d_m is None or not len(d_t):
        return False

    # ---- split back out per material --------------------------------------
    survivors = 0
    kept_shapes = set()
    for mi, (shape, d, v, t, uv, world) in enumerate(valid):
        sel = d_t[d_m == mi]
        if len(sel) < 1:
            continue
        # Back to this shape's LOCAL space: the soup was welded in root space.
        s_v = d_v
        if world is not None:
            inv = np.linalg.inv(world)
            s_v = (inv[:3, :3] @ d_v.T.astype(np.float64)).T + inv[:3, 3]
            s_v = s_v.astype(np.float32)
        if _write_shape_geometry(shape, s_v, sel, d_uv):
            kept_shapes.add(id(shape))
            survivors += 1

    if not survivors:
        return False

    # ---- prune the tree to surviving shapes -------------------------------
    for root in nif_data.roots:
        if root is None:
            continue
        _strip_node(root)
        root.flags = _NIF_FLAGS
        _prune_to_kept(root, kept_shapes)
    return True


def _prune_to_kept(node, kept_shapes: set) -> int:
    """Keep only NiTriShapes in `kept_shapes`; drop empty NiNodes."""
    keep: list = []
    survivors = 0
    for child in getattr(node, 'children', []) or []:
        if child is None:
            continue
        if isinstance(child, NifFormat.NiTriShape):
            if id(child) in kept_shapes:
                keep.append(child)
                survivors += 1
        elif isinstance(child, NifFormat.NiNode):
            _strip_node(child)
            sub = _prune_to_kept(child, kept_shapes)
            if sub > 0:
                keep.append(child)
                survivors += sub
    node.num_children = len(keep)
    node.children.update_size()
    for i, c in enumerate(keep):
        node.children[i] = c
    return survivors


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

# Bounded per-process error visibility: _far.nif generation runs across many
# worker processes and thousands of models, so an unbounded print per failure
# would flood the log -- but printing NOTHING (the previous behaviour) left
# "generated 0 (77 failed)" with no way to diagnose it. Same cap pattern as
# bsa_extract.py's own error reporting.
_far_nif_errors_reported = 0


def _report_far_nif_error(what: str, exc: Exception) -> None:
    global _far_nif_errors_reported
    if _far_nif_errors_reported >= 5:
        return
    _far_nif_errors_reported += 1
    print(f'    _far.nif error ({what}): {type(exc).__name__}: {exc}')


def generate_far_nif(src_path: Path, dst_path: Path,
                     decimate_ratio: float = _DECIMATE_RATIO,
                     cap: int = _NO_CAP,
                     max_dev_frac: float = MAX_DEV_FRAC,
                     tex_roots=None, overlays=None) -> bool:
    """Generate dst_path (_far.nif) by decimating each shape in src_path.

    Only processes v20.2.0.7 NIFs (Skyrim, Fallout 3 and New Vegas); their
    uncontrolled strips become shapes first (shapes_from_strips).
    Each shape retains its original shader property (correct flags
    and textures).  Returns True on success, False on skip/failure.

    A marker file <dst_path>.generated is written alongside the NIF so the
    pipeline knows this file was auto-generated (and may be overwritten on
    subsequent runs) rather than being a hand-crafted LOD mesh.
    """
    if not src_path.exists():
        return False

    nif_data = _read_skyrim_nif(src_path)
    if nif_data is None:
        return False
    shapes_from_strips(nif_data)
    return _decimate_and_write(nif_data, src_path.stem, dst_path,
                               decimate_ratio, cap, max_dev_frac,
                               tex_roots, overlays)


def shapes_from_strips(nif_data) -> int:
    """Replace each uncontrolled NiTriStrips child in the tree with its NiTriShape (the decimator reads only
    shapes); the count replaced."""
    done = 0
    for block in list(nif_data.blocks):
        if not isinstance(block, NifFormat.NiNode):
            continue
        for i, child in enumerate(block.children):
            if isinstance(child, NifFormat.NiTriStrips) and child.controller is None:
                block.children[i] = child.get_interchangeable_tri_shape()
                done += 1
    return done


def _read_skyrim_nif(src_path: Path):
    """Parse a Skyrim-version NIF, or None if unreadable/wrong version.

    PyFFI's reader is ~65% of all _far.nif generation time (it builds a Python
    object per struct field), so callers that need several outputs from one
    source should read ONCE and reuse the parsed tree.
    """
    nif_data = NifFormat.Data()
    try:
        with open(src_path, 'rb') as fh:
            nif_data.inspect(fh)
            if nif_data.version != _SKYRIM_VER:
                return None
            nif_data.read(fh)
    except Exception as exc:
        _report_far_nif_error(f'read {src_path}', exc)
        return None
    return nif_data


def strip_parallax(nif_data) -> int:
    """Clear the heightmap shader from a mesh about to be written as LOD.

    ðŸ”´ A distant-LOD mesh must never carry parallax, and this is the only place
    that can guarantee it. `_decimate_and_write` reduces the FULL model in
    place and copies its shader properties verbatim â€” so a parallax source
    hands its shader type 3, its `SLSF1_Parallax` flag and its slot-3 height
    map straight to the LOD tier, while the decimation rebuilds the geometry
    and drops the vertex colors that shader requires. The result renders
    unlit-black.

    Found by `parallax_check.py verify`: 60 malformed shapes, every one in a
    `_far`/`_far8`/`_far16` mesh, all reported "no vertex colors". Skipping
    parallax when CONVERTING a source `_far.nif` fixes only half of it; a tier
    DERIVED from a parallax full model needs this.

    It is also pointless work even when it renders: a per-pixel height offset
    at LOD distance resolves to nothing, and LODGen bakes these into `.bto`.
    """
    cleared = 0
    for block in nif_data.blocks:
        if not isinstance(block, NifFormat.BSLightingShaderProperty):
            continue
        touched = False
        if int(block.skyrim_shader_type) == 3:      # SHADER_TYPE_HEIGHTMAP
            block.skyrim_shader_type = 0            # back to Default
            touched = True
        if int(block.shader_flags_1.slsf_1_parallax):
            block.shader_flags_1.slsf_1_parallax = 0
            touched = True
        ts = block.texture_set
        if ts is not None and len(ts.textures) > 3 and bytes(ts.textures[3]):
            ts.textures[3] = b''
            touched = True
        cleared += bool(touched)
    return cleared


#: Suffix of a LOD tier's own opaque copy of a detail-overlay diffuse.
LOD_DIFFUSE_SUFFIX = '_lod.dds'

BS = chr(92)


def lod_diffuse_rel(diffuse_rel: str) -> str:
    """`a/rock.dds` -> `a/rock_lod.dds`: the LOD tier's own opaque copy."""
    stem = (diffuse_rel[:-4] if diffuse_rel.lower().endswith('.dds')
            else diffuse_rel)
    return stem + LOD_DIFFUSE_SUFFIX


def _write_opaque_copy(src: Path, dst: Path) -> bool:
    """Write `src` minus its alpha to `dst`; True if dst is usable after."""
    if dst.exists():
        return True
    try:
        data = src.read_bytes()
    except OSError:
        return False
    blob = strip_alpha_to_bc1(data)
    if blob is None:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix('.%d.tmp' % os.getpid())
    try:
        tmp.write_bytes(blob)
        os.replace(tmp, dst)
    except OSError:
        tmp.unlink(missing_ok=True)
        return False
    return True


def _shader_properties(nif_data):
    """Every BSLightingShaderProperty, from a read NIF or a built one.

    `Data.blocks` is filled by the READER, so a graph assembled in memory has
    an empty list; walking the roots covers both.
    """
    seen = set()
    for root in nif_data.roots:
        if root is None:
            continue
        for block in root.tree():
            if (isinstance(block, NifFormat.BSLightingShaderProperty)
                    and id(block) not in seen):
                seen.add(id(block))
                yield block


def redirect_overlay_diffuses(nif_data, tex_roots, overlays) -> int:
    """Point a LOD mesh at opaque copies of its detail-overlay diffuses.

    `overlays` is the AUTHORED APPLY_HILIGHT2 set mesh conversion recorded,
    whose diffuse alpha is a blend weight the LOD object shader would read as
    opacity. The copy takes its OWN `_lod.dds` name rather than shadowing the
    plugin's texture, which one-file-per-path would hand to full meshes too.
    The source is found through `find_texture`; the copy goes to `tex_roots[0]`.
    See: docs/commentary/asset_convert_shader.md#detail-overlay-diffuses
    """
    pre = 'textures' + BS
    done = 0
    for block in _shader_properties(nif_data):
        ts = block.texture_set
        if ts is None or not len(ts.textures):
            continue
        raw = bytes(ts.textures[0]).decode('latin-1', 'replace')
        key = raw.replace('/', BS).lower()
        if key.startswith(pre):
            key = key[len(pre):]
        if key.replace(BS, '/') not in overlays:
            continue
        lod_rel = lod_diffuse_rel(key)
        src = find_texture(tex_roots, key)
        if src and _write_opaque_copy(src, win_join(tex_roots[0], lod_rel)):
            ts.textures[0] = (pre + lod_rel).encode('latin-1')
            done += 1
    return done


def _decimate_and_write(nif_data, src_stem: str, dst_path: Path,
                        decimate_ratio: float, cap: int,
                        max_dev_frac: float, tex_roots=None,
                        overlays=None) -> bool:
    """Decimate an already-parsed NIF in place and write it to dst_path."""
    if not _decimate_nif_inplace(nif_data, decimate_ratio, cap, max_dev_frac):
        return False
    return _write_decimated(nif_data, src_stem, dst_path, tex_roots, overlays)


def _write_decimated(nif_data, src_stem: str, dst_path: Path, tex_roots=None,
                     overlays=None) -> bool:
    """Write an already-decimated NIF to dst_path (+ its .generated marker).

    Whatever this was derived from, it ships as LOD: never with parallax, and
    never reading a detail overlay's blend weight as opacity. Both live here
    rather than in `_decimate_and_write` so BOTH callers are covered -- the
    coarser `_far8`/`_far16` tiers are written straight through this.
    """
    strip_parallax(nif_data)
    if tex_roots and overlays:
        redirect_overlay_diffuses(nif_data, tex_roots, overlays)

    # Rename root to <stem>_far
    for root in nif_data.roots:
        if root is not None:
            root.name = ((src_stem + '_far').encode('latin1')
                         if not src_stem.endswith('_far')
                         else src_stem.encode('latin1'))

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    try:
        nif_data.write(buf)
    except Exception as exc:
        _report_far_nif_error(f'write {dst_path}', exc)
        return False

    with open(dst_path, 'wb') as fh:
        fh.write(buf.getvalue())

    # Write marker so regen passes know this is auto-generated
    marker = dst_path.with_suffix('.nif.generated')
    marker.write_text('generated by lod_far_gen\n', encoding='utf-8')
    return True
