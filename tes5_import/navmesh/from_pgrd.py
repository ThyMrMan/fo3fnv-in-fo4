"""The number of cells a navmesh's triangle grid has along a side."""


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# NavMeshGrid divisor is chosen per-navmesh from the bbox span so buckets stay
# roughly one "grid cell" (~512u) wide, matching vanilla (divisor 3..12).
GRID_TARGET_CELL = 600.0
GRID_DIVISOR_MIN = 2
GRID_DIVISOR_MAX = 12


# ---------------------------------------------------------------------------
# NVNM serialiser
# ---------------------------------------------------------------------------

def choose_divisor(span_x, span_y):
    """Pick a NavMeshGrid divisor so buckets are ~GRID_TARGET_CELL wide."""
    span = max(span_x, span_y)
    g = int(round(span / GRID_TARGET_CELL))
    return max(GRID_DIVISOR_MIN, min(GRID_DIVISOR_MAX, g))
