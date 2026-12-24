"""The mesh bounds cache's schema, and whether a cache on disk was written at it."""

import json


# ---------------------------------------------------------------------------
# Per-NIF extraction
# ---------------------------------------------------------------------------


#: Bounds-cache entry schema; bump on any field change (docs/commentary/record_convert_pipeline.md).
BOUNDS_SCHEMA_VERSION = 4
_BOUNDS_SCHEMA_KEY = '__schema__'


def bounds_cache_is_current(bounds_cache: str) -> bool:
    """True if *bounds_cache* exists AND was written at the current schema.

    Callers gate the rescan on this instead of os.path.exists, so a cache
    predating a field addition is refreshed instead of silently serving
    incomplete entries.
    """
    try:
        with open(bounds_cache, encoding='utf-8') as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError, ValueError):
        return False
    entry = raw.get(_BOUNDS_SCHEMA_KEY)
    try:
        return int(entry[0]) >= BOUNDS_SCHEMA_VERSION
    except (TypeError, ValueError, IndexError):
        return False
