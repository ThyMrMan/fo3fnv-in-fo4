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


def test_chestless_barter_actors_get_vendor_factions_without_venc(tmp_path):
    """Barter actors without an XMRC chest still receive a general-store vendor FACT (omitting VENC)."""
    import struct
    from fo4_import.spike import vendors as VE
    from record_convert.base.plugin_reader import subrecords
    from record_convert.base.writer import pack_subrecord

    flst_body = pack_subrecord('EDID', b'VendorItemsMisc\0')
    flst_rec = struct.pack('<4sIIIII', b'FLST', len(flst_body), 0, 0x00012345, 0, 0) + flst_body
    fo4 = (struct.pack('<4sIIIII', b'TES4', 0, 0, 0, 0, 0)
           + struct.pack('<4sI4sIII', b'GRUP', 24 + len(flst_rec), b'FLST', 0, 0, 0) + flst_rec)
    (tmp_path / 'NPC_.txt').write_text(
        '---RECORD_BEGIN---\nSignature=NPC_\nFormID=00000100\nEditorID=ChestVendor\nAIDT.Services=1\n---RECORD_END---\n'
        '---RECORD_BEGIN---\nSignature=NPC_\nFormID=00000200\nEditorID=NoChestVendor\nAIDT.Services=16\n---RECORD_END---\n'
        '---RECORD_BEGIN---\nSignature=NPC_\nFormID=00000300\nEditorID=NotAVendor\nAIDT.Services=0\n---RECORD_END---\n',
        encoding='utf-8')
    (tmp_path / 'CREA.txt').write_text('', encoding='utf-8')
    written = []
    writer = SimpleNamespace(
        derive_formid=lambda site, key: 0x0B000000 | int(key, 16),
        add_record=lambda sig, rec: written.append((sig, rec)),
        from_master=lambda site, key: None)
    builder = SimpleNamespace(writer=writer, counts=Counter(), fo4=fo4, fnv_id=lambda f: 0x0B000000 | int(f, 16))
    sold = [({'FormID': '00000101', 'NAME': '00000100'}, {'FormID': '00000102'})]
    out = VE.write_vendors(builder, tmp_path, sold)
    assert set(out) == {0x100, 0x200} and builder.counts['vendor FACT'] == 1
    assert builder.counts['vendor FACT (no chest)'] == 1
    by_id = {struct.unpack_from('<I', rec, 12)[0]: dict(subrecords(rec[24:])) for _, rec in written}
    assert b'VENC' in by_id[out[0x100]] and b'VENC' not in by_id[out[0x200]]
    assert b'VEND' in by_id[out[0x200]] and b'VENV' in by_id[out[0x200]]
