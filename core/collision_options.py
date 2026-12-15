"""Whether the render-mesh collision repair runs for a plugin.

`collision_winding.repair_inverted_floors` first turns every triangle that
contradicts its own stored normal, always. This switch is for the second half,
which takes each face's winding from the render face it copies: for plugins
whose exporter rewrote the normals to match a bad winding. FO3/FNV reach it
through `is_fallout_source()`, since their data stores no normal.

See: docs/commentary/asset_convert_collision.md
"""
import os

__all__ = [
    "WINDING_FIX_ENV_VAR",
    "WINDING_FIX_DEFAULT_PLUGINS",
    "default_for_plugin",
    "winding_fix_enabled",
]

WINDING_FIX_ENV_VAR = "TESCONV_COLLISION_WINDING_FIX"

#: Plugins needing the render-mesh repair, by stem, case-insensitively.
WINDING_FIX_DEFAULT_PLUGINS = frozenset({
    "morrowind_ob",
})

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def default_for_plugin(plugin: str) -> bool:
    """Whether the winding repair defaults to on for `plugin`.

    `plugin` may be a bare name, a filename with extension, or a full path.
    """
    if not plugin:
        return False
    stem = os.path.splitext(os.path.basename(str(plugin)))[0]
    return stem.lower() in WINDING_FIX_DEFAULT_PLUGINS


def winding_fix_enabled(plugin: str = None) -> bool:
    """Whether to run the collision winding repair.

    The ``TESCONV_COLLISION_WINDING_FIX`` env var wins if set to a recognised
    boolean; otherwise falls back to :func:`default_for_plugin`.  An
    unrecognised value is ignored rather than guessed at.
    """
    raw = os.environ.get(WINDING_FIX_ENV_VAR, "").strip().lower()
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    return default_for_plugin(plugin)
