"""What an FNV vendor shows from its merchant chest, as the chest's contents on Fallout 4.

FNV's barter menu hides a merchant-side item its AI services bits do not cover (IsFilteredFromBarter 0x72e6c0) and
filters nothing on the player's side; FO4's vendor list filters both sides (0xc68a40). So every vendor faction takes
the general list (vendors.py) and the container a vendor's merchant chest is made of holds only what its vendors'
bits show: weapons and ammo bit 0, armor 1, books 3, misc items and weapon mods 10, ingestibles by equipment type,
never keys or notes, always caps and every other type. A container vendors with different bits share holds what any
of them shows; one also placed as an ordinary container is left whole.

See: docs/fork/fo4_pipeline.md#vendors
"""

import collections
import functools
from pathlib import Path

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.vendors import merchant_chests, services

#: FNV AI services bits (wbServiceFlags) FNV's barter menu reads.
WEAPONS, ARMOR, ALCOHOL, BOOKS, FOOD, CHEMS, STIMPAKS, MISC = 0x1, 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x400
#: The bit each item type needs; ingestibles' by FNV equipment type (ETYP); types never shown.
NEEDS = {'WEAP': WEAPONS, 'AMMO': WEAPONS, 'ARMO': ARMOR, 'BOOK': BOOKS, 'MISC': MISC, 'IMOD': MISC}
INGESTIBLE, NEVER = {10: CHEMS, 11: STIMPAKS, 12: FOOD, 13: ALCOHOL}, frozenset({'KEYM', 'NOTE'})
#: FNV's bottle caps (an engine MISC): the vendor's money, not its stock.
CAPS = 0xF


def chest_masks(export_dir: Path) -> dict:
    """{FNV container: OR of the services of the vendors whose merchant chest it is}, but for one also placed as
    another reference."""
    npcs = {int(r['FormID'], 16): r for sig in ('NPC_', 'CREA') for r in export_records(export_dir, sig)}
    refs, chests = {int(r['FormID'], 16): r for r in export_records(export_dir, 'REFR')}, merchant_chests()
    masks = collections.defaultdict(int)
    for actor in (a for sig in ('ACHR', 'ACRE') for a in export_records(export_dir, sig)):
        chest, base = refs.get(chests.get(int(actor['FormID'], 16))), npcs.get(int(actor.get('NAME', '0'), 16))
        if chest and base:
            masks[int(chest['NAME'], 16)] |= services(npcs, base)
    held = set(chests.values())
    placed = {int(r['NAME'], 16) for fid, r in refs.items() if fid not in held and 'NAME' in r}
    return {base: mask for base, mask in masks.items() if base not in placed}


class VendorStock:
    """The vendor rule of one build's containers (Items.vendor_rule)."""

    def __init__(self, builder):
        """Rules from `builder`'s export, read on first use."""
        self.builder, self.masks = builder, None

    def rule(self, container: int) -> 'tuple | None':
        """(keep, key) for Items.kept of FNV `container` when vendors sell from it; None otherwise."""
        if self.masks is None:
            self.masks = chest_masks(self.builder.export_dir)
        mask = self.masks.get(container)
        return None if mask is None else (functools.partial(self.shown, mask), f'Vendor{mask:X}')

    def shown(self, mask: int, fnv: int, sig: str) -> bool:
        """Whether FNV lists item `fnv` of type `sig` on the side of a vendor with services `mask`."""
        if fnv == CAPS:
            return True
        if sig in NEVER:
            return False
        etyp = self.builder.consumables.fnv.get(fnv, (None,))[0] if sig == 'ALCH' else None
        need = INGESTIBLE.get(etyp) if sig == 'ALCH' else NEEDS.get(sig)
        return need is None or bool(mask & need)
