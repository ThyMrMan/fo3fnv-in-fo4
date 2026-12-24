"""FO3/FNV terminals: exported item by item, and planned as message pages the importer and scripts share.

See: docs/commentary/script_convert.md#terminals
"""
import struct

from fo3fnv_export.plugin_reader import Record, Subrecord
from fo3fnv_export.record_types.falloutnv import export_TERMINAL
from script_convert.terminal_plan import MAX_BUTTONS, menu_pages


def _overseer():
    """export_TERMINAL over a trimmed CG04 Overseer's terminal: a note item, then a scripted one with conditions."""
    subs = [('EDID', b'CG04OverseersTerminal\0'), ('DESC', b'Welcome, Overseer.\0'),
            ('PNAM', struct.pack('<I', 0x29859)), ('DNAM', b'\x00\x00\x05\x00'),
            ('ITXT', b'View External Contact Report\0'), ('RNAM', b'\0\0\0\0'), ('ANAM', b'\x01'),
            ('INAM', struct.pack('<I', 0xC2F1B)), ('SCHR', bytes(20)),
            ('ITXT', b"Open Overseer's Tunnel\0"), ('RNAM', b'Opening...\0'), ('ANAM', b'\x00'),
            ('SCHR', bytes(20)), ('SCTX', b'setstage CG04 120'), ('SCRO', struct.pack('<I', 0x57AE8)),
            ('SCRO', struct.pack('<I', 0x8AA2F)), ('CTDA', bytes(28)), ('CTDA', b'\x01' + bytes(27))]
    return export_TERMINAL(Record('TERM', 0, 0, 0x29853, [Subrecord(t, d) for t, d in subs]))


def test_each_menu_item_exports_its_fields_in_order():
    """Items split on ITXT; each keeps its note, script, numbered SCROs and conditions."""
    lines = _overseer()
    for line in ('DESC=Welcome, Overseer.', 'PNAM=00029859', 'DNAM.Difficulty=0', 'DNAM.Flags=0', 'ItemCount=2',
                 'Item[0].Text=View External Contact Report', 'Item[0].Flags=1', 'Item[0].Note=000C2F1B',
                 'Item[1].Result=Opening...', 'Item[1].Script=setstage CG04 120', 'Item[1].SCRO[1]=0008AA2F',
                 'Item[1].Condition[1].Raw=01' + '00' * 27):
        assert line in lines, line
    assert not any(line.startswith('Item[0].Script') for line in lines)


def _term(fid, count, subs=()):
    """A TERM record dict with `count` items; `subs` maps an item to the TERM it opens."""
    rec = {'FormID': fid, 'EditorID': f'T{fid}', 'ItemCount': str(count)}
    rec.update({f'Item[{i}].SubMenu': target for i, target in dict(subs).items()})
    return rec


def test_a_long_menu_pages_by_eight_with_more():
    """Nine items fit one page; seventeen take pages of eight, eight, one."""
    assert [p.items for p in menu_pages(_term('A', MAX_BUTTONS - 1))] == [tuple(range(9))]
    pages = menu_pages(_term('A', 17))
    assert [len(p.items) for p in pages] == [8, 8, 1] and [p.more for p in pages] == [True, True, False]
