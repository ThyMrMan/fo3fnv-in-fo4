"""Whether the mesh being converted came from Fallout 3 or New Vegas, whose collision rules differ from Oblivion's.

See: docs/commentary/asset_convert_falloutnv.md#collision-rules
"""

from asset_convert.nif.pyffi_monkey_patch import apply_patches

apply_patches()


#: user_version_2 stamped on every FO3/FNV NIF.
FALLOUT_USER_VERSION_2 = 34

#: Whether the NIF now converting came from FO3/FNV; latched per NIF.
_SOURCE = [False]


def latch_source(data):
    """Record the source game of `data` before the Skyrim version is stamped."""
    _SOURCE[0] = int(getattr(data, 'user_version_2', 0)) == FALLOUT_USER_VERSION_2


def is_fallout_source() -> bool:
    """True while an FO3/FNV mesh is converting."""
    return _SOURCE[0]
