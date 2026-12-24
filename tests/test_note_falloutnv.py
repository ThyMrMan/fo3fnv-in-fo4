"""FO3/FNV notes: exported whole, carried as books, and tested as items by converted scripts.

See: docs/commentary/fo3fnv_export_records.md#notes-are-items
"""
import struct

from fo3fnv_export.plugin_reader import Record, Subrecord
from fo3fnv_export.record_types.falloutnv import export_NOTE
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

TEXT, VOICE = 1, 3


def _export(kind, tnam):
    """export_NOTE over a Beagle's-journal-like NOTE, as a record dict."""
    subs = [('EDID', b'VMQ01BeagleJournalNote\0'), ('FULL', b"Deputy Beagle's Journal\0"),
            ('DATA', bytes([kind])), ('TNAM', tnam), ('ONAM', struct.pack('<I', 0x104C1C))]
    lines = export_NOTE(Record('NOTE', 0, 0, 0x1618BF, [Subrecord(t, d) for t, d in subs]))
    rec = dict(line.split('=', 1) for line in lines)
    return dict(rec, FormID='001618BF', RecordFlags='0'), lines


def test_a_text_note_exports_its_type_text_and_quest():
    """The note's type, text and quests all reach the export."""
    _rec, lines = _export(TEXT, b'Day 1. They came at night.\0')
    assert 'DATA.Type=1' in lines and 'TNAM.Text=Day 1. They came at night.' in lines
    assert 'Quest[0]=00104C1C' in lines


def test_note_commands_are_item_operations_on_the_player():
    """GetHasNote reads the player's count; AddNote and RemoveNote add and take the book."""
    src = ('scn T\nshort x\nbegin GameMode\n  if GetHasNote VMQ01BeagleJournalNote == 0\n'
           '    AddNote VMQ01BeagleJournalNote\n  endif\n  RemoveNote VMQ01BeagleJournalNote\nend\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Quest', 'T')
    assert 'Book Property VMQ01BeagleJournalNote Auto' in out
    assert 'If Game.GetPlayer().GetItemCount(VMQ01BeagleJournalNote) == 0' in out
    assert 'Game.GetPlayer().AddItem(VMQ01BeagleJournalNote, 1, False)' in out
    assert 'Game.GetPlayer().RemoveItem(VMQ01BeagleJournalNote, 1, True)' in out
