"""FNV vendors' stock on FO4: what a vendor's services show (vendor_stock) and the chest's filtered lists (Items.kept)."""

from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import vendor_stock as VS
from fo4_import.spike.items import Items

#: FNV records: a gun, armor, food, a chem, a key; a leveled list of the gun and the food, one of the food only.
RECORDS = {0x10: 'WEAP', 0x11: 'ARMO', 0x12: 'ALCH', 0x13: 'ALCH', 0x14: 'KEYM'}
MIXED, FOOD_ONLY = 0x20, 0x21


def _stock() -> VS.VendorStock:
    """A rule over food 0x12 (ETYP 12) and chem 0x13 (ETYP 10)."""
    builder = SimpleNamespace(consumables=SimpleNamespace(fnv={0x12: (12,), 0x13: (10,)}))
    return VS.VendorStock(builder)


def _leveled(fid: int, *entries: int) -> tuple:
    """An export LVLI `fid` of `entries`, each level 1 count 1."""
    rec = {'FormID': f'{fid:08X}', 'EditorID': f'List{fid:X}', 'LVLF.Flags': '0'}
    for i, entry in enumerate(entries):
        rec.update({f'Entry[{i}].Level': '1', f'Entry[{i}].FormID': f'{entry:08X}', f'Entry[{i}].Count': '1'})
    return 'LVLI', rec


def _items() -> Items:
    """Items over RECORDS and the two lists, each plain item made as its FNV FormID + 0x100."""
    records = {fid: (sig, {'FormID': f'{fid:08X}'}) for fid, sig in RECORDS.items()}
    records.update({MIXED: _leveled(MIXED, 0x10, 0x12), FOOD_ONLY: _leveled(FOOD_ONLY, 0x12)})
    writer = SimpleNamespace(derive_formid=lambda site, key: hash((site, key)) & 0xFFFFFF, add_record=lambda *a: None,
                             written=[])
    writer.add_record = lambda sig, body: writer.written.append(sig)
    builder = SimpleNamespace(writer=writer, counts=Counter(), fnv_id=lambda fid: int(fid, 16) + 0x100, globals={})
    maker = {sig: (lambda fnv, rec: fnv + 0x100) for sig in set(RECORDS.values())}
    return Items(builder, records, {}, maker)


def test_a_vendor_shows_only_what_its_services_bits_cover():
    """Food and chems by equipment type, guns by bit 0; keys never; caps and unlisted types always."""
    stock = _stock()
    food = VS.FOOD
    assert [stock.shown(food, fid, sig) for fid, sig in RECORDS.items()] == [False, False, True, False, False]
    assert stock.shown(VS.WEAPONS | VS.CHEMS, 0x10, 'WEAP') and stock.shown(VS.CHEMS, 0x13, 'ALCH')
    assert stock.shown(0, VS.CAPS, 'MISC') and stock.shown(0, 0x30, 'CCRD')


def test_a_chests_list_keeps_what_the_vendor_shows_as_a_copy_and_a_clean_list_as_itself():
    """The gun-and-food list becomes a food-only copy; the food list is itself; a list of nothing shown is None."""
    items, stock = _items(), _stock()
    keep = (lambda fid, sig: stock.shown(VS.FOOD, fid, sig)), 'Vendor10'
    copy = items.kept(MIXED, *keep)
    assert copy not in (None, items.item(MIXED)) and items.copies[MIXED, 'Vendor10'] == copy
    assert items.builder.counts['LVLI filtered copy (vendor stock)'] == 1
    assert items.kept(FOOD_ONLY, *keep) == items.item(FOOD_ONLY)
    assert items.kept(MIXED, lambda fid, sig: False, 'Vendor0') is None
    assert items.kept(0x11, *keep) is None and items.kept(0x12, *keep) == 0x112
