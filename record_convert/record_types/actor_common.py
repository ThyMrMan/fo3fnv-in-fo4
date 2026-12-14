"""An actor's Responsibility as a morality tier."""

from ..base.text_reader import get_int

# ---------------------------------------------------------------------------
#   Inventory and outfits
# ---------------------------------------------------------------------------


def morality(rec: dict) -> int:
    """TES5/FO4 Morality (any crime .. none) from Responsibility (0-100)."""
    resp = get_int(rec, 'AIDT.Responsibility')
    return 3 if resp >= 80 else (2 if resp >= 50 else (1 if resp >= 30 else 0))
