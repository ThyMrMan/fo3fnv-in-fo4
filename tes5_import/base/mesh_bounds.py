"""Axis-aligned bounds (OBND) of converted meshes, read from the cache the mesh stage writes.

`asset_convert.collision.collision_extract.scan_mesh_data` writes the cache from the same NIF parse as the
collision. Keys are lowercase, forward slashes, relative to the mesh output folder.
"""

import json
import os
from typing import Dict, Tuple

OBNDTuple = Tuple[int, int, int, int, int, int]

# Module-level caches populated by load_mesh_bounds().
_MESH_BOUNDS: Dict[str, OBNDTuple] = {}
# Optional 7th element of a cache entry: physics flags from
# asset_convert.collision.collision_extract.physics_flags_from_data (bit 0 =
# constrained dynamic island -> the record must be MSTT, not STAT).
_MESH_PHYSICS: Dict[str, int] = {}


def _read_bounds_cache(path):
    """One cache file as {key: value}, minus the schema marker.

    '__schema__' carries the cache version, not a mesh (see
    collision_extract.BOUNDS_SCHEMA_VERSION): never a lookup key, and never
    a bounds entry either.
    """
    try:
        with open(path, encoding='utf-8') as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    return {k: v for k, v in raw.items() if k != '__schema__'}


def load_mesh_bounds(cache_path, quiet: bool = False) -> int:
    """Load computed bounds into the module cache; return the entry count.

    `cache_path` is one path or a MASTERS-FIRST iterable of them, so a child
    plugin sees its masters' meshes rather than falling back to type defaults
    for them.  The plugin's own entry wins a shared key.  quiet=True skips the
    prints, for the navmesh workers' pool initializer.
    """
    global _MESH_BOUNDS, _MESH_PHYSICS
    paths = [cache_path] if isinstance(cache_path, str) else list(cache_path)
    merged, found = {}, False
    for path in paths:
        if not os.path.exists(path):
            continue
        raw = _read_bounds_cache(path)
        if raw is None:
            continue
        merged.update(raw)
        found = True
    if not found:
        if not quiet:
            print(f"  Mesh bounds: no cache in {paths}, using type defaults")
        return 0
    _MESH_BOUNDS = {k: tuple(v[:6]) for k, v in merged.items()}
    _MESH_PHYSICS = {k: int(v[6]) for k, v in merged.items() if len(v) > 6}
    if not quiet:
        print(f"  Mesh bounds: loaded {len(_MESH_BOUNDS)} entries "
              f"from {len(paths)} cache(s)")
    return len(_MESH_BOUNDS)


def get_mesh_physics_flags(path_key: str) -> int:
    """Physics bits of a converted mesh (physics_flags_from_data), 0 if unknown."""
    return _MESH_PHYSICS.get(path_key, 0)
